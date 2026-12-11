import CoreGraphics
import Foundation
import Testing
@testable import InkyCore

// --- WAV ----------------------------------------------------------------------------------

private func u32(_ d: Data, _ at: Int) -> UInt32 {
    d.subdata(in: at..<at + 4).withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) }.littleEndian
}
private func u16(_ d: Data, _ at: Int) -> UInt16 {
    d.subdata(in: at..<at + 2).withUnsafeBytes { $0.loadUnaligned(as: UInt16.self) }.littleEndian
}
private func ascii(_ d: Data, _ at: Int) -> String { String(decoding: d.subdata(in: at..<at + 4), as: UTF8.self) }

@Test func wavHeaderIs16kMono16bit() {
    let samples: [Int16] = [0, 1, -1, 32767, -32768]
    let d = WAV.encode(pcm16: samples)
    #expect(d.count == 44 + samples.count * 2)
    #expect(ascii(d, 0) == "RIFF")
    #expect(u32(d, 4) == UInt32(36 + samples.count * 2))
    #expect(ascii(d, 8) == "WAVE")
    #expect(ascii(d, 12) == "fmt ")
    #expect(u32(d, 16) == 16)
    #expect(u16(d, 20) == 1)          // PCM
    #expect(u16(d, 22) == 1)          // mono
    #expect(u32(d, 24) == 16_000)
    #expect(u32(d, 28) == 32_000)     // byte rate
    #expect(u16(d, 32) == 2)          // block align
    #expect(u16(d, 34) == 16)         // bits
    #expect(ascii(d, 36) == "data")
    #expect(u32(d, 40) == UInt32(samples.count * 2))
    #expect(Int16(bitPattern: u16(d, 44 + 6)) == 32767)
    #expect(Int16(bitPattern: u16(d, 44 + 8)) == -32768)
}

@Test func pcmClipsAndScales() {
    #expect(WAV.pcm16([0, 1, -1, 2, -2, 0.5, .nan]) == [0, 32767, -32767, 32767, -32767, 16384, 0])
}

@Test func resampleLengthAndDC() {
    let x = [Float](repeating: 0.25, count: 48_000)
    let y = WAV.resample(x, from: 48_000, to: 16_000)
    #expect(y.count == 16_000)
    #expect(y.allSatisfy { abs($0 - 0.25) < 1e-4 })
    #expect(WAV.resample(x, from: 16_000, to: 16_000).count == 48_000)
    #expect(WAV.resample([], from: 48_000, to: 16_000).isEmpty)
}

@Test func multipartBody() {
    let b = Multipart.body(field: "audio", filename: "audio.wav", contentType: "audio/wav", data: Data([1, 2, 3]),
                           boundary: "XYZ")
    let s = String(decoding: b, as: UTF8.self)
    #expect(s.hasPrefix("--XYZ\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"audio.wav\"\r\n"))
    #expect(s.contains("Content-Type: audio/wav\r\n\r\n\u{1}\u{2}\u{3}\r\n--XYZ--\r\n"))
}

// --- HTTP ---------------------------------------------------------------------------------

@Test func httpParsesPostWithBody() throws {
    let body = #"{"expect_app": "Chrome", "expect_title": null}"#
    let raw = "POST /minimise?x=1 HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
        + "Content-Length: \(body.utf8.count)\r\n\r\n" + body
    guard case .request(let r) = HTTP.parse(Data(raw.utf8)) else { Issue.record("not parsed"); return }
    #expect(r.method == "POST")
    #expect(r.path == "/minimise")
    #expect(r.query["x"] == "1")
    #expect(r.json["expect_app"] as? String == "Chrome")
    #expect(r.json["expect_title"] is NSNull)
}

@Test func httpWaitsForTheWholeBody() {
    let raw = "POST /minimise HTTP/1.1\r\nContent-Length: 10\r\n\r\n{\"a\":"
    #expect(HTTP.parse(Data(raw.utf8)) == .incomplete)
    #expect(HTTP.parse(Data("GET /frontmost HTTP/1.1\r\nHost: x\r\n".utf8)) == .incomplete)
    guard case .request(let r) = HTTP.parse(Data("GET /frontmost HTTP/1.1\r\n\r\n".utf8)) else {
        Issue.record("not parsed"); return
    }
    #expect(r.method == "GET" && r.path == "/frontmost" && r.json.isEmpty)
    if case .bad = HTTP.parse(Data("NONSENSE\r\n\r\n".utf8)) {} else { Issue.record("should be bad") }
}

@Test func httpResponseHasLengthAndJSON() {
    let d = HTTP.response(status: 200, json: ["minimised": true])
    let s = String(decoding: d, as: UTF8.self)
    #expect(s.hasPrefix("HTTP/1.1 200 OK\r\n"))
    #expect(s.contains("Content-Length: 18\r\n"))
    #expect(s.hasSuffix("\r\n\r\n{\"minimised\":true}"))
    #expect(!s.contains("Access-Control-Allow-Origin"))   // web pages must not read /frontmost
}

@Test func httpRefusesWebPages() {
    func refusal(_ head: String) -> String? {
        guard case .request(let r) = HTTP.parse(Data((head + "\r\n\r\n").utf8)) else {
            Issue.record("not parsed"); return "not parsed"
        }
        return HTTP.refusal(r)
    }
    #expect(refusal("POST /minimise HTTP/1.1\r\nHost: 127.0.0.1:8765") == nil)   // watcher/enforce.py
    #expect(refusal("GET /ping HTTP/1.1\r\nHost: localhost:8765") == nil)
    #expect(refusal("POST /minimise HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nOrigin: https://evil.example") != nil)
    #expect(refusal("GET /frontmost HTTP/1.1\r\nHost: evil.example:8765") != nil)   // DNS rebinding
}

// --- /state -------------------------------------------------------------------------------

@Test func stateParses() throws {
    let json = #"""
    {"phase":"focus","task":"Stats","pomodoro":{"index":1,"total":2,"seconds_left":1234},
     "activity":{"device":"laptop","app":"Chrome","title":"MrBeast","label":"off_task"},
     "level":2,"mood":"furious","last_line":"MrBeast is not on the syllabus.","supportive":false,
     "report":null,"watching":false,"last_intent":null,"demo":true,"speaking":"MrBeast is not on the syllabus."}
    """#
    let s = try #require(StateSnapshot.parse(Data(json.utf8)))
    #expect(s.phase == "focus" && s.level == 2 && s.offTask && s.demo)
    #expect(s.activity?.device == "laptop")
    #expect(s.speaking == "MrBeast is not on the syllabus." && s.hasSpeakingKey)
    #expect(s.secondsLeft == 1234 && s.pomodoroTotal == 2)
    #expect(s.muted == nil && !s.hasReport)
    let idle = try #require(StateSnapshot.parse(Data(#"{"phase":"idle","activity":null,"speaking":null}"#.utf8)))
    #expect(idle.activity == nil && idle.speaking == nil && idle.hasSpeakingKey)
    #expect(StateSnapshot.parse(Data("nope".utf8)) == nil)
}

// --- overlay geometry ---------------------------------------------------------------------

// One 1440x900 screen: menu bar 25 pt on top, Dock 70 pt at the bottom.
private let laptop = ScreenInfo(frame: CGRect(x: 0, y: 0, width: 1440, height: 900),
                                visible: CGRect(x: 0, y: 70, width: 1440, height: 805))
// A 1920x1080 display to the left and 180 pt higher (AppKit: y grows up).
private let left = ScreenInfo(frame: CGRect(x: -1920, y: 180, width: 1920, height: 1080),
                              visible: CGRect(x: -1920, y: 180, width: 1920, height: 1055))

@Test func axToAppKitFlipsY() {
    // A window 100 pt below the top of the primary screen, 400 tall.
    let r = Geometry.axToAppKit(CGRect(x: 200, y: 100, width: 800, height: 400), primaryHeight: 900)
    #expect(r == CGRect(x: 200, y: 400, width: 800, height: 400))
    // On the left display: AX y is negative above the primary's top edge.
    let w = Geometry.axToAppKit(CGRect(x: -1500, y: -150, width: 600, height: 300), primaryHeight: 900)
    #expect(w == CGRect(x: -1500, y: 750, width: 600, height: 300))
    #expect(Geometry.screen(for: w, in: [laptop, left]) == left)
}

@Test func clampKeepsInside() {
    let v = laptop.visible
    #expect(Geometry.clamp(CGRect(x: 1400, y: 860, width: 180, height: 220), into: v)
            == CGRect(x: 1260, y: 655, width: 180, height: 220))
    #expect(Geometry.clamp(CGRect(x: -50, y: 0, width: 180, height: 220), into: v)
            == CGRect(x: 0, y: 70, width: 180, height: 220))
}

private func state(_ phase: String, level: Int = 0, label: String? = nil, device: String = "laptop",
                   watching: Bool = false, line: String = "", speaking: String? = nil) -> StateSnapshot {
    var s = StateSnapshot()
    s.phase = phase; s.level = level; s.watching = watching; s.lastLine = line; s.speaking = speaking
    s.hasSpeakingKey = true
    if let label { s.activity = .init(device: device, app: "Chrome", title: "MrBeast", label: label) }
    return s
}

@Test func idleSitsInTheCorner() {
    var d = OverlayDirector()
    let p = d.plan(state: state("idle"), frontWindowAX: nil, screens: [laptop], now: 0)
    #expect(p.mode == .corner)
    #expect(p.frame == CGRect(x: 1440 - 24 - 140, y: 70 + 24, width: 140, height: 170))
    #expect(d.plan(state: nil, frontWindowAX: nil, screens: [laptop], now: 0).mode == .corner)
    #expect(d.plan(state: state("break"), frontWindowAX: nil, screens: [laptop], now: 0).mode == .cornerMedium)
    #expect(d.plan(state: state("focus", label: "on_task"), frontWindowAX: nil, screens: [laptop], now: 0).mode == .corner)
    #expect(d.plan(state: state("focus", label: "off_task", watching: true), frontWindowAX: nil, screens: [laptop],
                   now: 0).mode == .corner)
}

@Test func slipPerchesOnTheWindow() {
    var d = OverlayDirector()
    let win = CGRect(x: 200, y: 300, width: 800, height: 400)            // AX: 300 pt below the top
    let p = d.plan(state: state("focus", level: 1, label: "off_task"), frontWindowAX: win, screens: [laptop], now: 0)
    #expect(p.mode == .perch)
    // window top in AppKit = 900 - 300 = 600; panel bottom 12 below it, centred on x = 600
    #expect(p.frame == CGRect(x: 600 - 90, y: 600 - 12, width: 180, height: 220))
    // near the top there is no room above: clamped under the menu bar, still centred
    let high = d.plan(state: state("focus", level: 1, label: "off_task"),
                      frontWindowAX: CGRect(x: 200, y: 100, width: 800, height: 400), screens: [laptop], now: 0)
    #expect(high.frame == CGRect(x: 510, y: 875 - 220, width: 180, height: 220))
}

@Test func perchClampsUnderTheMenuBarAndOnOtherDisplays() {
    // A maximised window: its top is the visible top, so Inky is pushed down onto the window.
    let maxed = CGRect(x: 0, y: 25, width: 1440, height: 805)
    let p = OverlayDirector.perch(on: Geometry.axToAppKit(maxed, primaryHeight: 900), screens: [laptop])
    #expect(p.maxY == laptop.visible.maxY)
    #expect(p.midX == 720)
    // A window hanging off the left edge of the left display.
    let w = Geometry.axToAppKit(CGRect(x: -2100, y: -150, width: 300, height: 300), primaryHeight: 900)
    let q = OverlayDirector.perch(on: w, screens: [laptop, left])
    #expect(q.minX == -1920)                                             // clamped to that display
    #expect(left.visible.contains(q))
}

@Test func phoneSlipGoesCentreBottom() {
    var d = OverlayDirector()
    let p = d.plan(state: state("focus", level: 1, label: "off_task", device: "phone"), frontWindowAX: nil,
                   screens: [laptop], now: 0)
    #expect(p.mode == .phone)
    #expect(p.frame.midX == 720 && p.frame.minY == 70 + 24)
}

@Test func nuclearHoldsUntilTheLineIsSpokenThenPerches() {
    var d = OverlayDirector()
    let win = CGRect(x: 200, y: 100, width: 800, height: 400)
    func plan(_ t: Double, speaking: String?, label: String = "off_task", line: String = "Third time.") -> OverlayPlan {
        d.plan(state: state("focus", level: 3, label: label, line: line, speaking: speaking),
               frontWindowAX: win, screens: [laptop], now: t)
    }
    let p0 = plan(0, speaking: nil)
    #expect(p0.mode == .nuclear && p0.dim == laptop.frame)
    #expect(p0.frame.size == CGSize(width: 520, height: 560))
    #expect(plan(1, speaking: "Third time.").mode == .nuclear)
    #expect(plan(4, speaking: nil).mode == .nuclear)                     // silence starts at 4
    #expect(plan(6.9, speaking: nil).mode == .nuclear)
    #expect(plan(7.1, speaking: nil).mode == .perch)                     // 3 s after the line
    #expect(plan(30, speaking: nil).mode == .perch)                      // same line: once only
    #expect(plan(31, speaking: nil, line: "Closing it myself.").mode == .nuclear)   // a new line
    #expect(plan(32, speaking: nil, label: "on_task", line: "Closing it myself.").mode == .corner)
}

@Test func nuclearFallsBackWhenSpeechIsNeverReported() {
    var d = OverlayDirector()
    let s = state("focus", level: 3, label: "off_task", line: "Third time.")
    #expect(d.plan(state: s, frontWindowAX: nil, screens: [laptop], now: 0).mode == .nuclear)
    #expect(d.plan(state: s, frontWindowAX: nil, screens: [laptop], now: 8).mode == .nuclear)
    #expect(d.plan(state: s, frontWindowAX: nil, screens: [laptop], now: 9.5).mode == .cornerMedium)  // no window known
}

// --- settings -----------------------------------------------------------------------------

@Test func settingsResolveRepoAndPorts() {
    let bundle = URL(fileURLWithPath: "/Users/x/AmdHack/mac/build/Inky.app")
    let s = InkySettings.resolve(env: ["INKY_SERVER_PORT": "8141"], defaultsRepo: nil, plistRepo: nil,
                                 bundleURL: bundle, isRepo: { $0.path == "/Users/x/AmdHack" })
    #expect(s.repo?.path == "/Users/x/AmdHack")
    #expect(s.serverPort == 8141 && s.enforcePort == 8765 && s.serverHost == "0.0.0.0" && !s.headless)
    #expect(s.baseURL.absoluteString == "http://127.0.0.1:8141")
    let e = InkySettings.resolve(env: ["INKY_REPO": "/elsewhere", "INKY_SERVER_PORT": "nope", "INKY_HEADLESS": "1"],
                                 defaultsRepo: nil, plistRepo: "/Users/x/AmdHack", bundleURL: bundle,
                                 isRepo: { ["/elsewhere", "/Users/x/AmdHack"].contains($0.path) })
    #expect(e.repo?.path == "/elsewhere" && e.serverPort == 8000 && e.headless && e.noPrompt)
}
