import Foundation

/// Just enough HTTP/1.1 for the local enforcement endpoint (one request per connection).
public struct HTTPRequest: Sendable, Equatable {
    public var method: String
    public var path: String
    public var query: [String: String]
    public var headers: [String: String]    // lower-cased names
    public var body: Data

    /// The body as a JSON object ([:] for an empty or non-object body).
    public var json: [String: Any] {
        guard !body.isEmpty, let o = try? JSONSerialization.jsonObject(with: body) as? [String: Any] else { return [:] }
        return o
    }
}

public enum HTTPParse: Equatable, Sendable {
    case incomplete
    case bad(String)
    case request(HTTPRequest)
}

public enum HTTP {
    public static let maxBytes = 64 * 1024

    public static func parse(_ data: Data) -> HTTPParse {
        if data.count > maxBytes { return .bad("too large") }
        let sep = Data("\r\n\r\n".utf8)
        guard let headEnd = data.range(of: sep) else { return .incomplete }
        guard let head = String(data: data[data.startIndex..<headEnd.lowerBound], encoding: .utf8) else {
            return .bad("head not utf-8")
        }
        var lines = head.components(separatedBy: "\r\n")
        let first = lines.removeFirst().split(separator: " ", omittingEmptySubsequences: true)
        guard first.count >= 2 else { return .bad("bad request line") }
        var headers: [String: String] = [:]
        for l in lines {
            guard let c = l.firstIndex(of: ":") else { continue }
            headers[l[..<c].trimmingCharacters(in: .whitespaces).lowercased()] =
                l[l.index(after: c)...].trimmingCharacters(in: .whitespaces)
        }
        let length = Int(headers["content-length"] ?? "0") ?? -1
        if length < 0 { return .bad("bad content-length") }
        let bodyStart = headEnd.upperBound
        if data.count - (bodyStart - data.startIndex) < length { return .incomplete }
        let body = data.subdata(in: bodyStart..<(bodyStart + length))
        let target = String(first[1])
        var comps = URLComponents(string: target)
        if comps == nil { comps = URLComponents(string: "/") }
        var query: [String: String] = [:]
        for item in comps?.queryItems ?? [] { query[item.name] = item.value ?? "" }
        let path = comps?.path.isEmpty == false ? comps!.path : "/"
        return .request(HTTPRequest(method: String(first[0]).uppercased(), path: path, query: query,
                                    headers: headers, body: body))
    }

    /// Why a request must be refused, or nil. Only local programs (watcher/enforce.py) call this
    /// endpoint. Browsers send Origin on every cross-site request, and a DNS-rebinding page arrives
    /// with its own name in Host, so either one means a web page is calling.
    public static func refusal(_ req: HTTPRequest) -> String? {
        if req.headers["origin"] != nil { return "browser requests are not allowed" }
        if let host = req.headers["host"] {
            let name = host.split(separator: ":").first.map { $0.lowercased() } ?? ""
            if name != "127.0.0.1" && name != "localhost" { return "unexpected host" }
        }
        return nil
    }

    static let reasons = [200: "OK", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                          405: "Method Not Allowed", 413: "Payload Too Large", 500: "Internal Server Error",
                          503: "Service Unavailable"]

    public static func response(status: Int, json: Any) -> Data {
        let body = (try? JSONSerialization.data(withJSONObject: json, options: [.sortedKeys])) ?? Data("{}".utf8)
        var head = "HTTP/1.1 \(status) \(reasons[status] ?? "Status")\r\n"
        head += "Content-Type: application/json\r\n"
        head += "Content-Length: \(body.count)\r\n"
        head += "Connection: close\r\n\r\n"
        return Data(head.utf8) + body
    }
}
