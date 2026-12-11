import AppKit
import InkyCore

/// Native replacement for watcher/laptop.py on this Mac: front app on activation + the
/// focused window's title every 0.5 s via Accessibility, same rules, same debounce, same
/// /event contract (incl. the one "away" event when Inky's own window holds the front).
@MainActor
final class Watcher {
    let settings: InkySettings
    private var timer: Timer?
    private var observer: NSObjectProtocol?
    private var debouncer = Debouncer()
    private var inFlight = false
    private let poster: EventPoster

    /// The last real (not Inky, not system UI) front window, for the overlay's perch.
    private(set) var lastRealFrameAX: CGRect?
    private(set) var lastRealPID: pid_t?
    private(set) var lastPosted: Activity?
    private(set) var trusted = AXReader.trusted
    var onTrustChange: ((Bool) -> Void)?

    init(settings: InkySettings) {
        self.settings = settings
        poster = EventPoster(url: settings.baseURL.appendingPathComponent("event"))
    }

    func start() {
        observer = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated { self?.poll() }
        }
        timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.poll() }
        }
        timer?.tolerance = 0.05
        poll()
    }

    func stop() {
        timer?.invalidate()
        timer = nil
        if let observer { NSWorkspace.shared.notificationCenter.removeObserver(observer) }
        observer = nil
    }

    private func poll() {
        guard !inFlight, let app = FrontApp.current() else { return }
        inFlight = true
        AXReader.queue.async {
            let w = AXReader.read(app)
            Task { @MainActor [weak self] in
                self?.inFlight = false
                self?.handle(w)
            }
        }
    }

    private func handle(_ w: FrontWindow) {
        if w.trusted != trusted {
            trusted = w.trusted
            onTrustChange?(trusted)
            Log.info("accessibility: \(trusted ? "granted" : "not granted")")
        }
        let own = w.pid == getpid()
        let systemUI = TitleRules.ignoreBundleIDs.contains(w.bundleID)
        let away = own || (!systemUI && TitleRules.isSelf(exe: w.app, title: w.title))
        let obs: Activity? = (own || systemUI) ? nil : TitleRules.observe(exe: w.app, title: w.title)
        if obs != nil, let f = w.frameAX {
            lastRealFrameAX = f
            lastRealPID = w.pid
        } else if obs != nil {
            lastRealFrameAX = nil
        }
        switch debouncer.feed(obs, away: away) {
        case .post(let a)?:
            lastPosted = a
            poster.submit(app: a.app, title: a.title, away: false)
        case .away?:
            poster.submit(app: "Inky", title: "", away: true)
        case nil:
            break
        }
    }
}

/// One request at a time; a newer event replaces an unsent one; retries quietly while the
/// server is down (watcher/laptop.py's Poster).
@MainActor
final class EventPoster {
    private let url: URL
    private var latest: [String: Any]?
    private var sending = false
    private var down = false
    private let session: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 15
        c.httpMaximumConnectionsPerHost = 1
        return URLSession(configuration: c)
    }()

    init(url: URL) { self.url = url }

    func submit(app: String, title: String, away: Bool) {
        var ev: [String: Any] = ["device": "laptop", "app": app, "title": title]
        if away { ev["away"] = true }
        latest = ev
        if !sending { Task { await drain() } }
    }

    private static func stamp() -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        return f.string(from: Date())
    }

    private func drain() async {
        sending = true
        defer { sending = false }
        while var ev = latest {
            ev["ts"] = Self.stamp()
            var req = URLRequest(url: url)
            req.httpMethod = "POST"
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try? JSONSerialization.data(withJSONObject: ev)
            do {
                let (data, resp) = try await session.data(for: req)
                let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
                let label = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["label"] as? String ?? "?"
                if down { Log.info("watcher: connected to \(url.absoluteString)"); down = false }
                let shown = (ev["away"] as? Bool) == true ? "(Inky in front: away)" : String((ev["title"] as? String ?? "").prefix(90))
                Log.info("event: \(ev["app"] ?? "") | \(shown) -> \(code == 200 ? label : "HTTP \(code)")")
                if same(latest, ev) { latest = nil }
            } catch {
                if !down { Log.info("watcher: server not reachable at \(url.absoluteString), retrying quietly"); down = true }
                try? await Task.sleep(for: .seconds(1))
            }
        }
    }

    private func same(_ a: [String: Any]?, _ b: [String: Any]) -> Bool {
        guard let a else { return false }
        return (a["app"] as? String) == (b["app"] as? String) && (a["title"] as? String) == (b["title"] as? String)
            && ((a["away"] as? Bool) ?? false) == ((b["away"] as? Bool) ?? false)
    }
}
