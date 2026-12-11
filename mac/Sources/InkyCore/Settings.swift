import Foundation

/// Where things are, from the environment and the bundle. Pure: every input is passed in.
public struct InkySettings: Sendable, Equatable {
    public var repo: URL?
    public var serverPort: Int
    public var serverHost: String          // what a server Inky starts binds to
    public var enforcePort: Int
    public var headless: Bool              // tests: no overlay, prompts, hotkey or status item
    public var noPrompt: Bool              // never show the Accessibility prompt

    public var baseURL: URL { URL(string: "http://127.0.0.1:\(serverPort)")! }

    /// Repo precedence: INKY_REPO, then the `RepoPath` default, then the Info.plist `InkyRepoPath`
    /// (baked in by build.sh), then the parent of the mac/ folder the app sits in.
    public static func resolve(env: [String: String], defaultsRepo: String?, plistRepo: String?,
                               bundleURL: URL, isRepo: (URL) -> Bool) -> InkySettings {
        func port(_ key: String, _ def: Int) -> Int {
            guard let v = env[key].flatMap({ Int($0) }), (1...65535).contains(v) else { return def }
            return v
        }
        func flag(_ key: String) -> Bool { ["1", "true", "yes"].contains((env[key] ?? "").lowercased()) }

        var candidates: [URL] = []
        for p in [env["INKY_REPO"], defaultsRepo, plistRepo] {
            if let p, !p.isEmpty { candidates.append(URL(fileURLWithPath: (p as NSString).expandingTildeInPath)) }
        }
        var dir = bundleURL.deletingLastPathComponent()
        for _ in 0..<6 {
            if dir.lastPathComponent == "mac" { candidates.append(dir.deletingLastPathComponent()) }
            candidates.append(dir)
            let up = dir.deletingLastPathComponent()
            if up.path == dir.path { break }
            dir = up
        }
        let repo = candidates.first(where: isRepo)
        let host = env["INKY_SERVER_HOST"].flatMap { $0.isEmpty ? nil : $0 } ?? "0.0.0.0"
        return InkySettings(repo: repo?.standardizedFileURL, serverPort: port("INKY_SERVER_PORT", 8000),
                            serverHost: host, enforcePort: port("INKY_ENFORCE_PORT", 8765),
                            headless: flag("INKY_HEADLESS"), noPrompt: flag("INKY_NO_PROMPT") || flag("INKY_HEADLESS"))
    }

    /// A folder is the repo if it has server/main.py.
    public static func looksLikeRepo(_ url: URL) -> Bool {
        FileManager.default.fileExists(atPath: url.appendingPathComponent("server/main.py").path)
    }
}
