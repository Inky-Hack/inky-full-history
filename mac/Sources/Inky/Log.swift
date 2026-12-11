import Foundation
import os

/// One line per event to ~/Library/Logs/Inky/inky.log (and the unified log).
enum Log {
    static let dir: URL = {
        let d = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Inky")
        try? FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        return d
    }()
    static let appLog = dir.appendingPathComponent("inky.log")
    static let serverLog = dir.appendingPathComponent("server.log")
    private static let logger = Logger(subsystem: "ai.formzo.inky", category: "app")
    private static let queue = DispatchQueue(label: "ai.formzo.inky.log")

    static func info(_ msg: String) {
        logger.info("\(msg, privacy: .public)")
        let line = "\(stamp()) \(msg)\n"
        queue.async {
            guard let data = line.data(using: .utf8) else { return }
            if let h = try? FileHandle(forWritingTo: appLog) {
                defer { try? h.close() }
                _ = try? h.seekToEnd()
                try? h.write(contentsOf: data)
            } else {
                try? data.write(to: appLog)
            }
        }
    }

    private static func stamp() -> String {
        let f = DateFormatter()
        f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f.string(from: Date())
    }
}
