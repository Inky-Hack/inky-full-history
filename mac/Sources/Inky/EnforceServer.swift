import AppKit
import InkyCore
import Network

/// Tiny local HTTP endpoint the Python enforcer (watcher/enforce.py) calls on macOS:
///   POST /minimise {"expect_app": str|null, "expect_title": str|null} -> {"minimised": bool, "reason"?: str}
///   GET  /frontmost -> {"app", "title", "frame": [x, y, w, h]}   (AX coordinates, top-left origin)
///   GET  /ping -> {"ok": true, "app": "Inky", "trusted": bool}
/// Bound to 127.0.0.1 only; refuses requests from web pages (HTTP.refusal). Network.framework, no dependencies.
final class EnforceServer: @unchecked Sendable {
    private let port: UInt16
    private let queue = DispatchQueue(label: "ai.formzo.inky.enforce")
    private var listener: NWListener?
    private let ownPID = getpid()

    init(port: Int) { self.port = UInt16(port) }

    func start() {
        do {
            let params = NWParameters.tcp
            params.allowLocalEndpointReuse = true
            params.requiredLocalEndpoint = NWEndpoint.hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!)
            let l = try NWListener(using: params)
            l.stateUpdateHandler = { [port] state in
                switch state {
                case .ready: Log.info("enforce: listening on 127.0.0.1:\(port)")
                case .failed(let e): Log.info("enforce: listener failed: \(e)")
                default: break
                }
            }
            l.newConnectionHandler = { [weak self] conn in self?.accept(conn) }
            l.start(queue: queue)
            listener = l
        } catch {
            Log.info("enforce: could not listen on \(port): \(error)")
        }
    }

    func stop() {
        listener?.cancel()
        listener = nil
    }

    private func accept(_ conn: NWConnection) {
        conn.start(queue: queue)
        receive(conn, Data())
        // Never hold a connection open for long.
        queue.asyncAfter(deadline: .now() + 5) { if conn.state != .cancelled { conn.cancel() } }
    }

    private func receive(_ conn: NWConnection, _ buffer: Data) {
        conn.receive(minimumIncompleteLength: 1, maximumLength: 16 * 1024) { [weak self] data, _, done, error in
            guard let self else { conn.cancel(); return }
            var buf = buffer
            if let data { buf.append(data) }
            switch HTTP.parse(buf) {
            case .incomplete:
                if done || error != nil { conn.cancel() } else { self.receive(conn, buf) }
            case .bad(let why):
                self.reply(conn, 400, ["error": why])
            case .request(let req):
                if let why = HTTP.refusal(req) { return self.reply(conn, 403, ["error": why]) }
                self.route(req) { status, json in self.reply(conn, status, json) }
            }
        }
    }

    private func reply(_ conn: NWConnection, _ status: Int, _ json: [String: Any]) {
        conn.send(content: HTTP.response(status: status, json: json), completion: .contentProcessed { _ in conn.cancel() })
    }

    private func route(_ req: HTTPRequest, _ done: @escaping @Sendable (Int, [String: Any]) -> Void) {
        switch (req.method, req.path) {
        case ("GET", "/ping"):
            done(200, ["ok": true, "app": "Inky", "trusted": AXReader.trusted])
        case ("GET", "/frontmost"):
            withFrontApp { app in
                guard let app else { return done(200, ["app": NSNull(), "title": "", "frame": NSNull()]) }
                guard AXReader.trusted else {
                    return done(403, ["error": "accessibility_not_granted", "app": TitleRules.friendlyApp(app.name),
                                      "title": "", "frame": NSNull()])
                }
                let w = AXReader.read(app)
                let frame: Any = w.frameAX.map { [$0.minX, $0.minY, $0.width, $0.height] } ?? NSNull()
                done(200, ["app": TitleRules.friendlyApp(w.app), "title": TitleRules.cleanTitle(w.title, app: w.app),
                           "raw_app": w.app, "frame": frame, "own": w.pid == self.ownPID])
            }
        case ("POST", "/minimise"), ("POST", "/minimize"):
            let body = req.json
            let expectApp = body["expect_app"] as? String
            let expectTitle = body["expect_title"] as? String
            withFrontApp { app in
                guard AXReader.trusted else {
                    return done(200, ["minimised": false, "reason": "accessibility_not_granted"])
                }
                guard let app else { return done(200, ["minimised": false, "reason": "nothing focused"]) }
                let w = AXReader.read(app)
                let front = EnforceDecision.Front(app: w.app, bundleID: w.bundleID, title: w.title,
                                                  isOwn: w.pid == self.ownPID, hasWindow: w.hasWindow)
                let (go, reason) = EnforceDecision.decide(front, expectApp: expectApp, expectTitle: expectTitle)
                guard go else {
                    Log.info("enforce: left alone: \(reason)")
                    return done(200, ["minimised": false, "reason": reason])
                }
                switch AXReader.minimise(pid: w.pid, expectRawTitle: w.title) {
                case .minimised:
                    Log.info("enforce: minimised \(reason)")
                    done(200, ["minimised": true])
                case .hidden:
                    Log.info("enforce: hid \(reason) (window would not minimise)")
                    done(200, ["minimised": true, "how": "hidden"])
                case .refused(let why):
                    Log.info("enforce: could not minimise \(reason): \(why)")
                    done(200, ["minimised": false, "reason": why])
                }
            }
        case (_, "/minimise"), (_, "/minimize"), (_, "/frontmost"), (_, "/ping"):
            done(405, ["error": "method not allowed"])
        default:
            done(404, ["error": "not found"])
        }
    }

    /// The live frontmost app (read on the main thread), then the work on the AX queue.
    private func withFrontApp(_ work: @escaping @Sendable (FrontApp?) -> Void) {
        Task { @MainActor in
            let app = FrontApp.current()
            AXReader.queue.async { work(app) }
        }
    }
}
