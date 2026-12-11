import AppKit
import InkyCore

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    /// `Inky --showcase [variant]`: play the scripted notch preview and quit. No server, watcher or polling.
    nonisolated(unsafe) static var showcaseOnly: NotchVariant?

    let settings: InkySettings
    private let notch: NotchController
    private let server: ServerManager
    private let watcher: Watcher
    private let enforce: EnforceServer
    private let overlay: OverlayController
    private let ptt: PushToTalk
    private let full: FullWindow
    private var statusItem: NSStatusItem?
    private var pollTimer: Timer?
    private var polling = false
    private var state: StateSnapshot?
    private var failures = 0
    private var lastFace: (Glyph.Face, Int)?
    private var reportOpenedFor: String?
    private var signalSources: [DispatchSourceSignal] = []
    private let api: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 2
        return URLSession(configuration: c)
    }()

    // menu items that change
    private let menu = NSMenu()
    private let headerItem = NSMenuItem()
    private let toggleItem = NSMenuItem(title: "Start session", action: #selector(toggleSession), keyEquivalent: "")
    private let demoItem = NSMenuItem(title: "Demo timings", action: #selector(toggleDemo), keyEquivalent: "")
    private let openItem = NSMenuItem(title: "Open Inky window", action: #selector(openFull), keyEquivalent: "o")
    private let overlayItem = NSMenuItem(title: "Floating Inky (classic)", action: #selector(toggleOverlay), keyEquivalent: "")
    private let notchItem = NSMenuItem(title: "Show Inky in the notch", action: #selector(toggleNotch), keyEquivalent: "")
    private let styleItem = NSMenuItem(title: "Notch style", action: nil, keyEquivalent: "")
    private let previewItem = NSMenuItem(title: "Preview states", action: nil, keyEquivalent: "")
    private let muteItem = NSMenuItem(title: "Mute voice", action: nil, keyEquivalent: "")
    private let pttItem = NSMenuItem(title: "Hold ⌥Space to talk", action: nil, keyEquivalent: "")
    private let accessItem = NSMenuItem(title: "Grant Accessibility…", action: #selector(openAccessibility), keyEquivalent: "")
    private let serverItem = NSMenuItem(title: "Server: checking…", action: nil, keyEquivalent: "")
    private let restartItem = NSMenuItem(title: "Restart server", action: #selector(restartServer), keyEquivalent: "")

    override init() {
        let bundleRepo = Bundle.main.object(forInfoDictionaryKey: "InkyRepoPath") as? String
        settings = InkySettings.resolve(env: ProcessInfo.processInfo.environment,
                                        defaultsRepo: UserDefaults.standard.string(forKey: "RepoPath"),
                                        plistRepo: bundleRepo, bundleURL: Bundle.main.bundleURL,
                                        isRepo: InkySettings.looksLikeRepo)
        server = ServerManager(settings: settings)
        watcher = Watcher(settings: settings)
        enforce = EnforceServer(port: settings.enforcePort)
        let showcase = Self.showcaseOnly != nil
        // the notch is Inky's home now; the floating overlay is still there, off unless chosen
        let overlayOn = !settings.headless && !showcase
            && (UserDefaults.standard.object(forKey: "OverlayEnabled") as? Bool ?? false)
        overlay = OverlayController(baseURL: settings.baseURL, enabled: overlayOn)
        NotchType.registerFonts(repo: settings.repo)
        let notchOn = !settings.headless && (showcase || (UserDefaults.standard.object(forKey: "NotchEnabled") as? Bool ?? true))
        notch = NotchController(variant: Self.showcaseOnly ?? NotchController.savedVariant(), enabled: notchOn)
        ptt = PushToTalk(baseURL: settings.baseURL)
        full = FullWindow(url: settings.baseURL)
        super.init()
    }

    // MARK: lifecycle

    func applicationDidFinishLaunching(_ notification: Notification) {
        Log.info("Inky.app \(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "dev") "
                 + "pid \(getpid()), repo \(settings.repo?.path ?? "not found"), server :\(settings.serverPort), "
                 + "enforce :\(settings.enforcePort)\(settings.headless ? ", headless" : "")")
        installSignalHandlers()
        if Self.showcaseOnly != nil {
            notch.onShowcaseEnd = { NSApp.terminate(nil) }
            notch.startShowcase()
            return
        }
        if !settings.headless { buildStatusItem() }
        notch.micSource = { [weak self] in self?.ptt.micLevel ?? 0 }
        notch.onClick = { [weak self] mode in
            if mode == .report || mode == .bargain { self?.full.show() }
        }
        notch.onShowcaseEnd = { [weak self] in self?.refreshMenu() }

        server.onChange = { [weak self] in self?.serverChanged() }
        Task { await server.start() }

        watcher.onTrustChange = { [weak self] _ in self?.refreshMenu() }
        watcher.start()
        enforce.start()

        if !settings.headless {
            ptt.onState = { [weak self] st in self?.pttChanged(st) }
            ptt.onResult = { [weak self] heard, reply in
                self?.overlay.send(event: "inky:heard", detail: ["heard": heard, "reply": reply])
            }
            ptt.start()
        }
        if !AXReader.trusted && !settings.noPrompt {
            AXReader.promptForTrust()
        }

        let t = Timer(timeInterval: 0.3, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.pollState() }
        }
        t.tolerance = 0.05
        RunLoop.main.add(t, forMode: .common)           // keeps running while the menu is open
        pollTimer = t
        refreshMenu()
    }

    func applicationWillTerminate(_ notification: Notification) {
        notch.teardown()
        if Self.showcaseOnly != nil { Log.info("Inky.app showcase done"); return }
        pollTimer?.invalidate()
        watcher.stop()
        enforce.stop()
        ptt.stop()
        server.stop()
        Log.info("Inky.app quit")
    }

    private func installSignalHandlers() {
        for sig in [SIGTERM, SIGINT, SIGHUP] {
            signal(sig, SIG_IGN)
            let src = DispatchSource.makeSignalSource(signal: sig, queue: .main)
            src.setEventHandler {
                MainActor.assumeIsolated { NSApp.terminate(nil) }
            }
            src.resume()
            signalSources.append(src)
        }
    }

    // MARK: /state

    private func pollState() {
        guard !polling else { return }
        polling = true
        let url = settings.baseURL.appendingPathComponent("state")
        Task {
            defer { polling = false }
            var snap: StateSnapshot?
            if let (data, resp) = try? await api.data(from: url), (resp as? HTTPURLResponse)?.statusCode == 200 {
                snap = StateSnapshot.parse(data)
            }
            apply(snap)
        }
    }

    private func apply(_ snap: StateSnapshot?) {
        if snap == nil {
            failures += 1
            if failures < 4 { return }                  // ride out a blip
        } else {
            if failures >= 4 { overlay.reload() }       // back after an outage
            failures = 0
        }
        let changed = snap != state
        state = snap
        overlay.update(state: snap, frontWindowAX: watcher.lastRealFrameAX)
        notch.update(state: snap, serverDown: failures >= 4, listening: ptt.state == .listening,
                     frontWindowAX: watcher.lastRealFrameAX)
        updateIcon()
        if changed { refreshMenu() }
        // with the notch on, the report shows as a card there first; a click opens the full window
        if let s = snap, s.phase == "report", s.hasReport, !notch.enabled {
            let key = s.task + "|" + s.lastLine
            if reportOpenedFor != key && !settings.headless {
                reportOpenedFor = key
                full.show()
            }
        }
    }

    // MARK: status item

    private func buildStatusItem() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = Glyph.menuBarImage(face: .asleep, dot: 0)
        item.button?.toolTip = "Inky"
        menu.delegate = self
        menu.autoenablesItems = false

        headerItem.isEnabled = false
        menu.addItem(headerItem)
        menu.addItem(.separator())
        for (item, symbol) in [(toggleItem, "play.fill"), (demoItem, "hare")] {
            item.target = self
            item.image = symbolImage(symbol)
            menu.addItem(item)
        }
        menu.addItem(.separator())
        for (item, symbol) in [(openItem, "macwindow"), (notchItem, "rectangle.topthird.inset.filled")] {
            item.target = self
            item.image = symbolImage(symbol)
            menu.addItem(item)
        }
        let styles = NSMenu()
        let previews = NSMenu()
        for v in NotchVariant.allCases {
            let s = NSMenuItem(title: v.title, action: #selector(pickStyle(_:)), keyEquivalent: "")
            s.target = self
            s.representedObject = v.rawValue
            styles.addItem(s)
            let p = NSMenuItem(title: v.title, action: #selector(preview(_:)), keyEquivalent: "")
            p.target = self
            p.representedObject = v.rawValue
            previews.addItem(p)
        }
        previews.addItem(.separator())
        let stop = NSMenuItem(title: "Stop preview", action: #selector(stopPreview), keyEquivalent: "")
        stop.target = self
        previews.addItem(stop)
        styleItem.submenu = styles
        styleItem.image = symbolImage("paintpalette")
        previewItem.submenu = previews
        previewItem.image = symbolImage("play.rectangle")
        menu.addItem(styleItem)
        menu.addItem(previewItem)
        for (item, symbol) in [(overlayItem, "drop"), (muteItem, "speaker.slash"), (pttItem, "mic")] {
            item.target = self
            item.image = symbolImage(symbol)
            menu.addItem(item)
        }
        muteItem.isEnabled = false
        muteItem.toolTip = "The server has no mute switch yet (needs POST /mute)."
        menu.addItem(.separator())
        accessItem.target = self
        accessItem.image = symbolImage("lock.shield")
        menu.addItem(accessItem)
        serverItem.isEnabled = false
        serverItem.image = symbolImage("server.rack")
        menu.addItem(serverItem)
        restartItem.target = self
        restartItem.image = symbolImage("arrow.clockwise")
        menu.addItem(restartItem)
        let logs = NSMenuItem(title: "Open logs", action: #selector(openLogs), keyEquivalent: "")
        logs.target = self
        logs.image = symbolImage("doc.text")
        menu.addItem(logs)
        menu.addItem(.separator())
        let quit = NSMenuItem(title: "Quit Inky", action: #selector(quit), keyEquivalent: "q")
        quit.target = self
        menu.addItem(quit)
        item.menu = menu
        statusItem = item
    }

    private func symbolImage(_ name: String) -> NSImage? {
        let img = NSImage(systemSymbolName: name, accessibilityDescription: nil)
        return img?.withSymbolConfiguration(.init(pointSize: 13, weight: .regular))
    }

    private func face() -> (Glyph.Face, Int) {
        if ptt.state == .listening { return (.listening, 0) }
        guard let s = state else { return failures >= 4 ? (.offline, 0) : (.asleep, 0) }
        switch s.phase {
        case "idle": return (.asleep, 0)
        case "focus":
            let level = max(0, min(3, s.level))
            if s.offTask && level >= 3 { return (.furious, 2) }
            if s.offTask && level >= 1 { return (.annoyed, 2) }
            if level >= 1 { return (.calm, 2) }
            if s.offTask || s.watching { return (.watching, 1) }
            return (.calm, 0)
        default: return (.calm, 0)
        }
    }

    private func updateIcon() {
        guard let button = statusItem?.button else { return }
        let f = face()
        if let last = lastFace, last == f { return }
        lastFace = f
        button.image = Glyph.menuBarImage(face: f.0, dot: f.1)
    }

    // MARK: menu

    func menuNeedsUpdate(_ menu: NSMenu) { refreshMenu() }

    private func refreshMenu() {
        guard statusItem != nil else { return }
        headerItem.attributedTitle = header()
        let phase = state?.phase ?? "idle"
        let (title, symbol): (String, String) = switch phase {
        case "focus", "break": ("End session", "stop.fill")
        case "bargain": ("Quit for real", "stop.fill")
        case "awaiting_task": ("Cancel", "xmark")
        default: ("Start session", "play.fill")
        }
        toggleItem.title = title
        toggleItem.image = symbolImage(symbol)
        toggleItem.isEnabled = state != nil
        demoItem.state = state?.demo == true ? .on : .off
        demoItem.isEnabled = state != nil
        overlayItem.state = overlay.enabled ? .on : .off
        notchItem.state = notch.enabled ? .on : .off
        for i in styleItem.submenu?.items ?? [] {
            i.state = (i.representedObject as? String) == notch.variant.rawValue ? .on : .off
        }
        for i in previewItem.submenu?.items ?? [] where i.representedObject != nil {
            i.state = notch.showcaseRunning && (i.representedObject as? String) == notch.variant.rawValue ? .on : .off
        }
        previewItem.submenu?.items.last?.isEnabled = notch.showcaseRunning
        if let muted = state?.muted {
            muteItem.isEnabled = true
            muteItem.action = #selector(toggleMute)
            muteItem.state = muted ? .on : .off
            muteItem.toolTip = nil
        } else {
            muteItem.isEnabled = false
            muteItem.action = nil
        }
        switch ptt.state {
        case .unavailable:
            pttItem.title = "Push-to-talk: hotkey taken"; pttItem.isEnabled = false; pttItem.action = nil
        case .denied:
            pttItem.title = "Allow microphone for push-to-talk…"; pttItem.isEnabled = true
            pttItem.action = #selector(openMicrophone)
        case .listening:
            pttItem.title = "Listening…"; pttItem.isEnabled = false; pttItem.action = nil
        case .sending:
            pttItem.title = "Inky is thinking…"; pttItem.isEnabled = false; pttItem.action = nil
        default:
            let heard = ptt.lastHeard.isEmpty ? "" : "  (last: “\(ptt.lastHeard.prefix(30))”)"
            pttItem.title = "Hold \(ptt.hotKey.display.isEmpty ? "⌥Space" : ptt.hotKey.display) to talk\(heard)"
            pttItem.isEnabled = false; pttItem.action = nil
        }
        accessItem.isHidden = watcher.trusted
        serverItem.title = server.statusText
        restartItem.isHidden = !server.ownsServer && !{ if case .failed = server.status { return true }; return false }()
    }

    private func header() -> NSAttributedString {
        let out = NSMutableAttributedString()
        let names = ["idle": "Asleep", "awaiting_task": "What are we working on?", "focus": "Focus",
                     "break": "Break", "bargain": "Bargain", "report": "Session over"]
        let title: String
        if let s = state { title = names[s.phase] ?? s.phase.capitalized } else {
            title = failures >= 4 ? "Can't reach the server" : "Waking up…"
        }
        out.append(NSAttributedString(string: "Inky  ", attributes: [.font: NSFont.systemFont(ofSize: 13, weight: .semibold)]))
        out.append(NSAttributedString(string: title, attributes: [.font: NSFont.systemFont(ofSize: 13),
                                                                   .foregroundColor: NSColor.secondaryLabelColor]))
        guard let s = state else { return out }
        var details: [String] = []
        if !s.task.isEmpty { details.append(s.task) }
        if s.sessionRunning && s.secondsLeft > 0 {
            details.append(String(format: "%d:%02d left", s.secondsLeft / 60, s.secondsLeft % 60))
        }
        if s.phase == "focus" && s.level > 0 { details.append("level \(s.level)") }
        let small: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 11),
                                                     .foregroundColor: NSColor.secondaryLabelColor]
        if !details.isEmpty { out.append(NSAttributedString(string: "\n" + details.joined(separator: "  ·  "), attributes: small)) }
        if let a = s.activity, s.phase == "focus" {
            let label = ["on_task": "on task", "off_task": "off task", "neutral": "neutral"][a.label] ?? a.label
            let what = a.title.isEmpty ? a.app : "\(a.app): \(a.title)"
            out.append(NSAttributedString(string: "\n\(String(what.prefix(46)))  ·  \(label)", attributes: small))
        }
        if !s.lastLine.isEmpty {
            let line = s.lastLine.count > 64 ? String(s.lastLine.prefix(63)) + "…" : s.lastLine
            out.append(NSAttributedString(string: "\n“\(line)”", attributes: [
                .font: NSFontManager.shared.convert(NSFont.systemFont(ofSize: 11), toHaveTrait: .italicFontMask),
                .foregroundColor: NSColor.labelColor]))
        }
        return out
    }

    private func serverChanged() {
        refreshMenu()
        if case .running = server.status { overlay.reload() }
    }

    private func pttChanged(_ st: PushToTalk.State) {
        updateIcon()
        refreshMenu()
        overlay.send(event: "inky:listening", detail: ["on": st == .listening])
        if st == .needsPermission { Log.info("ptt: asking for microphone access") }
    }

    // MARK: actions

    private func call(_ path: String, query: [String: String] = [:]) async -> [String: Any]? {
        var c = URLComponents(url: settings.baseURL.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
        if !query.isEmpty { c.queryItems = query.map { URLQueryItem(name: $0.key, value: $0.value) } }
        var req = URLRequest(url: c.url!)
        req.httpMethod = "POST"
        req.timeoutInterval = 10
        guard let (data, _) = try? await api.data(for: req) else { return nil }
        return try? JSONSerialization.jsonObject(with: data) as? [String: Any]
    }

    @objc private func toggleSession() {
        Task { _ = await call("toggle"); pollState() }
    }

    @objc private func toggleDemo() {
        let on = !(state?.demo ?? false)
        Task { _ = await call("demo", query: ["on": on ? "1" : "0"]); pollState() }
    }

    @objc private func toggleMute() {
        let on = !(state?.muted ?? false)
        Task { _ = await call("mute", query: ["on": on ? "1" : "0"]); pollState() }
    }

    @objc private func openFull() { full.show() }

    @objc private func toggleOverlay() {
        let on = !overlay.enabled
        UserDefaults.standard.set(on, forKey: "OverlayEnabled")
        overlay.setEnabled(on)
        if on { overlay.update(state: state, frontWindowAX: watcher.lastRealFrameAX) }
        refreshMenu()
    }

    @objc private func toggleNotch() {
        let on = !notch.enabled
        UserDefaults.standard.set(on, forKey: "NotchEnabled")
        notch.setEnabled(on)
        if on {
            notch.update(state: state, serverDown: failures >= 4, listening: ptt.state == .listening,
                         frontWindowAX: watcher.lastRealFrameAX)
        }
        refreshMenu()
    }

    @objc private func pickStyle(_ sender: NSMenuItem) {
        guard let raw = sender.representedObject as? String, let v = NotchVariant(rawValue: raw) else { return }
        notch.variant = v
        refreshMenu()
    }

    /// Runs the scripted tour of every state (no server needed) in the chosen style.
    @objc private func preview(_ sender: NSMenuItem) {
        guard let raw = sender.representedObject as? String, let v = NotchVariant(rawValue: raw) else { return }
        notch.variant = v
        notch.startShowcase()
        refreshMenu()
    }

    @objc private func stopPreview() {
        notch.stopShowcase()
        refreshMenu()
    }

    @objc private func openAccessibility() {
        AXReader.promptForTrust()
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")!)
    }

    @objc private func openMicrophone() {
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone")!)
    }

    @objc private func restartServer() {
        Task { await server.restart() }
    }

    @objc private func openLogs() { NSWorkspace.shared.open(Log.dir) }

    @objc private func quit() { NSApp.terminate(nil) }
}
