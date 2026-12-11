import Darwin
import Foundation
import InkyCore

/// Starts the Python brain as a child process when nothing answers /ping, so the one
/// Accessibility grant to Inky.app covers it too. A server that was already running is
/// left alone: never started, never stopped.
@MainActor
final class ServerManager {
    enum Status: Equatable {
        case checking
        case external                 // someone else's server answered /ping
        case starting(pid: Int32)
        case running(pid: Int32)      // ours
        case failed(String)
        case stopped
    }

    let settings: InkySettings
    private(set) var status: Status = .checking { didSet { if status != oldValue { onChange?() } } }
    var onChange: (() -> Void)?
    private var child: Process?
    private var quitting = false
    private let session: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 1.5
        c.waitsForConnectivity = false
        return URLSession(configuration: c)
    }()

    init(settings: InkySettings) { self.settings = settings }

    var ownsServer: Bool { child?.isRunning == true }

    var statusText: String {
        switch status {
        case .checking: return "Server: checking…"
        case .external: return "Server: running (started elsewhere)"
        case .starting: return "Server: starting…"
        case .running(let pid): return "Server: running (pid \(pid))"
        case .failed(let why): return "Server: \(why)"
        case .stopped: return "Server: stopped"
        }
    }

    func ping() async -> Bool {
        var req = URLRequest(url: settings.baseURL.appendingPathComponent("ping"))
        req.timeoutInterval = 1.5
        guard let (data, resp) = try? await session.data(for: req),
              (resp as? HTTPURLResponse)?.statusCode == 200 else { return false }
        return String(decoding: data, as: UTF8.self).contains("ok")
    }

    func start() async {
        status = .checking
        if await ping() {
            status = .external
            Log.info("server already answers on :\(settings.serverPort): not starting one")
            return
        }
        launch()
        guard case .starting = status else { return }
        let deadline = Date().addingTimeInterval(45)
        while Date() < deadline, child?.isRunning == true {
            if await ping() {
                if let pid = child?.processIdentifier { status = .running(pid: pid) }
                Log.info("server up on :\(settings.serverPort)")
                return
            }
            try? await Task.sleep(for: .milliseconds(400))
        }
        if child?.isRunning == true {
            status = .failed("not answering (see server.log)")
        }
    }

    private func launch() {
        guard let repo = settings.repo else {
            status = .failed("repo not found (set INKY_REPO)")
            Log.info("server: repo not found")
            return
        }
        let python = repo.appendingPathComponent(".venv/bin/python")
        guard FileManager.default.isExecutableFile(atPath: python.path) else {
            status = .failed("no .venv/bin/python in \(repo.path)")
            Log.info("server: missing \(python.path)")
            return
        }
        let p = Process()
        p.executableURL = python
        p.arguments = ["-m", "uvicorn", "server.main:app", "--host", settings.serverHost,
                       "--port", String(settings.serverPort)]
        p.currentDirectoryURL = repo
        // The child inherits Inky's environment (GREMLIN_* settings pass straight through).
        var env = ProcessInfo.processInfo.environment
        env["PYTHONUNBUFFERED"] = "1"
        p.environment = env
        let log = Log.serverLog
        if !FileManager.default.fileExists(atPath: log.path) {
            FileManager.default.createFile(atPath: log.path, contents: nil)
        }
        if let h = try? FileHandle(forWritingTo: log) {
            _ = try? h.seekToEnd()
            let stamp = ISO8601DateFormatter().string(from: Date())
            try? h.write(contentsOf: Data("\n--- \(stamp) Inky.app starts the server on \(settings.serverHost):\(settings.serverPort) ---\n".utf8))
            p.standardOutput = h
            p.standardError = h
        }
        p.standardInput = FileHandle.nullDevice
        p.terminationHandler = { proc in
            let code = proc.terminationStatus
            Task { @MainActor [weak self] in self?.childExited(code: code) }
        }
        do {
            try p.run()
            child = p
            status = .starting(pid: p.processIdentifier)
            Log.info("server: started pid \(p.processIdentifier) (\(python.path) -m uvicorn … --port \(settings.serverPort))")
        } catch {
            status = .failed("could not start: \(error.localizedDescription)")
            Log.info("server: launch failed \(error)")
        }
    }

    private func childExited(code: Int32) {
        Log.info("server: child exited with \(code)")
        child = nil
        if quitting { status = .stopped; return }
        status = .failed("exited (\(code)); see server.log")
    }

    func restart() async {
        stop()
        quitting = false
        await start()
    }

    /// SIGTERM, up to 3 s grace, then SIGKILL. Only ever our own child.
    func stop() {
        quitting = true
        guard let p = child, p.isRunning else { child = nil; return }
        let pid = p.processIdentifier
        Log.info("server: stopping pid \(pid)")
        p.terminate()
        let deadline = Date().addingTimeInterval(3)
        while p.isRunning && Date() < deadline { usleep(50_000) }
        if p.isRunning {
            kill(pid, SIGKILL)
            Log.info("server: pid \(pid) killed")
        }
        child = nil
        status = .stopped
    }
}
