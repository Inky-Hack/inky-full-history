import CoreGraphics
import Foundation
import Testing
@testable import InkyCore

// --- geometry: the measured MacBook Air 15" M2 (Mac14,15) -------------------------------------

private let air = CGRect(x: 0, y: 0, width: 1710, height: 1107)
private let airLeft = CGRect(x: 0, y: 1073.5, width: 762.5, height: 33.5)
private let airRight = CGRect(x: 947.5, y: 1073.5, width: 762.5, height: 33.5)

@Test func notchFromMeasuredScreen() {
    let m = NotchGeometry.metrics(screen: air, safeAreaTop: 33.5, auxLeft: airLeft, auxRight: airRight)
    #expect(m.hardware)
    #expect(m.notch == CGRect(x: 762.5, y: 1073.5, width: 185, height: 33.5))
    #expect(m.notch.maxY == air.maxY)                    // flush with the bezel
}

@Test func notchAuxAreasInScreenLocalCoordinates() {
    // the same laptop panel as a secondary screen to the right, reported in its own coordinates
    let screen = CGRect(x: 1920, y: -27, width: 1710, height: 1107)
    let m = NotchGeometry.metrics(screen: screen, safeAreaTop: 33.5, auxLeft: airLeft, auxRight: airRight)
    #expect(m.hardware)
    #expect(m.notch == CGRect(x: 1920 + 762.5, y: screen.maxY - 33.5, width: 185, height: 33.5))
}

@Test func virtualNotchKeepsProportionsAndCentres() {
    let screen = CGRect(x: -1920, y: 180, width: 1920, height: 1080)
    let m = NotchGeometry.metrics(screen: screen, safeAreaTop: 0, auxLeft: nil, auxRight: nil, menuBarHeight: 24)
    #expect(!m.hardware)
    #expect(m.notch.height == 24)
    #expect(abs(m.notch.width / m.notch.height - 185 / 33.5) < 0.02)
    #expect(abs(m.notch.midX - screen.midX) <= 0.5)
    #expect(m.notch.maxY == screen.maxY)
    // pixel-aligned at 2x
    #expect((m.notch.minX * 2).rounded() == m.notch.minX * 2)
}

@Test func panelSitsOnTheNotch() {
    let m = NotchGeometry.metrics(screen: air, safeAreaTop: 33.5, auxLeft: airLeft, auxRight: airRight)
    let p = NotchGeometry.panelFrame(for: m, size: CGSize(width: 1120, height: 540))
    #expect(p.maxY == air.maxY)
    #expect(p.contains(m.notch))
    #expect(abs(p.midX - m.notch.midX) <= 0.5)
    #expect((p.minX * 2).rounded() == p.minX * 2)
    // in the panel's SwiftUI space the notch is at the top, centred
    let local = NotchGeometry.toLocal(m.notch, panel: p)
    #expect(local == CGRect(x: 467.5, y: 0, width: 185, height: 33.5))
    #expect(NotchGeometry.toScreen(local, panel: p) == m.notch)
    // a panel wider than a small screen stays on it
    let small = NotchGeometry.metrics(screen: CGRect(x: 0, y: 0, width: 1000, height: 700), safeAreaTop: 0,
                                      auxLeft: nil, auxRight: nil)
    let sp = NotchGeometry.panelFrame(for: small, size: CGSize(width: 1120, height: 540))
    #expect(sp.minX >= 0 && sp.maxX <= 1000)
}

@Test func coordinateConversionRoundTrips() {
    let panel = CGRect(x: 295, y: 567, width: 1120, height: 540)
    let pt = CGPoint(x: 400, y: 1000)
    let local = NotchGeometry.toLocal(pt, panel: panel)
    #expect(local == CGPoint(x: 105, y: 107))
    let r = CGRect(x: 10, y: 20, width: 30, height: 40)
    #expect(NotchGeometry.toLocal(NotchGeometry.toScreen(r, panel: panel), panel: panel) == r)
}

@Test func lookFollowsTheWindow() {
    let m = NotchGeometry.metrics(screen: air, safeAreaTop: 33.5, auxLeft: airLeft, auxRight: airRight)
    // AX: top-left origin. A window on the right half, one on the left.
    #expect(NotchGeometry.look(windowAX: CGRect(x: 1100, y: 100, width: 500, height: 400), primaryHeight: 1107, metrics: m) > 0.5)
    #expect(NotchGeometry.look(windowAX: CGRect(x: 40, y: 100, width: 500, height: 400), primaryHeight: 1107, metrics: m) < -0.5)
    #expect(NotchGeometry.look(windowAX: nil, primaryHeight: 1107, metrics: m) == 0)
}

// --- state -> emotion ----------------------------------------------------------------------

private func snap(_ phase: String, level: Int = 0, label: String? = nil, mood: String = "calm",
                  watching: Bool = false) -> StateSnapshot {
    var s = StateSnapshot()
    s.phase = phase; s.level = level; s.mood = mood; s.watching = watching; s.hasSpeakingKey = true
    if let label { s.activity = .init(device: "laptop", app: "Chrome", title: "x", label: label) }
    return s
}

@Test func emotionsMatchTheWebUI() {
    #expect(EmotionDeriver.derive(snap("idle"), intent: nil, listening: false) == .sleepy)
    #expect(EmotionDeriver.derive(snap("idle"), intent: nil, listening: true) == .listening)
    #expect(EmotionDeriver.derive(snap("awaiting_task"), intent: nil, listening: false) == .listening)
    #expect(EmotionDeriver.derive(snap("focus", label: "on_task"), intent: nil, listening: false) == .content)
    #expect(EmotionDeriver.derive(snap("focus", label: "off_task", watching: true), intent: nil, listening: false) == .suspicious)
    #expect(EmotionDeriver.derive(snap("focus", level: 1, label: "off_task"), intent: nil, listening: false) == .annoyed)
    #expect(EmotionDeriver.derive(snap("focus", level: 2, label: "off_task"), intent: nil, listening: false) == .angry)
    #expect(EmotionDeriver.derive(snap("focus", level: 3, label: "off_task"), intent: nil, listening: false) == .furious)
    #expect(EmotionDeriver.derive(snap("focus", level: 2, label: "on_task"), intent: nil, listening: false) == .annoyed)
    #expect(EmotionDeriver.derive(snap("focus", mood: "proud"), intent: nil, listening: false) == .proud)
    #expect(EmotionDeriver.derive(snap("break"), intent: nil, listening: false) == .relaxed)
    var b = snap("bargain"); b.bargain = .init(step: "asking", judging: true)
    #expect(EmotionDeriver.derive(b, intent: nil, listening: false) == .skeptical)
    b.bargain = .init(step: "asking")
    #expect(EmotionDeriver.derive(b, intent: nil, listening: false) == .pleading)
    var r = snap("report"); r.report = .init(slips: 0)
    #expect(EmotionDeriver.derive(r, intent: nil, listening: false) == .proud)
    r.report = .init(slips: 4)
    #expect(EmotionDeriver.derive(r, intent: nil, listening: false) == .smug)
    r.report = .init(slips: 4, quitVerdict: "fair")
    #expect(EmotionDeriver.derive(r, intent: nil, listening: false) == .caring)
}

@Test func excuseIntentIsSkepticalThenSmug() {
    var d = EmotionDeriver()
    var s = snap("focus", level: 1, label: "off_task")
    _ = d.emotion(for: s, now: 0)                     // first state: no stale intent
    s.lastIntent = "excuse"
    #expect(d.emotion(for: s, now: 1) == .skeptical)
    #expect(d.emotion(for: s, now: 5.5) == .smug)
    #expect(d.emotion(for: s, now: 11) == .annoyed)   // held 9 s, then the level shows again
}

// --- state -> mode (the director) ----------------------------------------------------------

@Test func directorModes() {
    var d = NotchDirector()
    #expect(d.scene(NotchInput(state: snap("idle"), now: 0)).mode == .rest)
    #expect(d.scene(NotchInput(state: snap("focus", label: "on_task"), now: 1)).mode == .calm)
    #expect(d.scene(NotchInput(state: snap("focus", label: "off_task", watching: true), now: 2)).mode == .suspicious)
    #expect(d.scene(NotchInput(state: snap("break"), now: 3)).mode == .breakTime)
    #expect(d.scene(NotchInput(state: snap("bargain"), now: 4)).mode == .bargain)
    #expect(d.scene(NotchInput(state: snap("focus"), serverDown: true, now: 5)).mode == .offline)
    #expect(d.scene(NotchInput(state: snap("focus"), listening: true, now: 6)).mode == .listening)
    #expect(d.scene(NotchInput(state: snap("awaiting_task"), now: 7)).mode == .awaiting)
}

@Test func lineShowsWhileSpokenThenLingers() {
    var d = NotchDirector()
    var s = snap("focus", level: 1, label: "off_task")
    s.lastLine = "old line"
    _ = d.scene(NotchInput(state: s, now: 0))         // a line from before we started is not replayed
    #expect(d.scene(NotchInput(state: s, now: 0.25)).line.isEmpty)
    s.lastLine = "MrBeast is not on the syllabus."
    s.speaking = s.lastLine
    let a = d.scene(NotchInput(state: s, now: 1))
    #expect(a.mode == .line && a.speaking && a.emotion == .annoyed && a.line == s.lastLine)
    s.speaking = nil
    let b = d.scene(NotchInput(state: s, now: 3))
    #expect(b.mode == .line && !b.speaking)            // lingering
    #expect(d.scene(NotchInput(state: s, now: 5.4)).mode == .line)
    let c = d.scene(NotchInput(state: s, now: 5.6))
    #expect(c.mode == .calm && c.line.isEmpty)         // folded ~2.5 s after the voice stopped
    // level 2 is the angry layout
    s.level = 2; s.lastLine = "Again?"; s.speaking = "Again?"
    #expect(d.scene(NotchInput(state: s, now: 6)).mode == .angry)
}

@Test func lineWithoutSpeakingKeyUsesAnEstimate() {
    var d = NotchDirector()
    var s = snap("focus", level: 1, label: "off_task")
    s.hasSpeakingKey = false
    _ = d.scene(NotchInput(state: s, now: 0))
    s.lastLine = "Phone down."
    let a = d.scene(NotchInput(state: s, now: 1))
    #expect(a.mode == .line && a.speaking)
    #expect(!d.scene(NotchInput(state: s, now: 1 + Lips.estimate("Phone down.") + 0.1)).speaking)
}

@Test func levelThreeHoldsThenReleases() {
    var d = NotchDirector()
    var s = snap("focus", level: 3, label: "off_task")
    _ = d.scene(NotchInput(state: s, now: 0))
    s.lastLine = "Third time."
    s.speaking = s.lastLine
    let a = d.scene(NotchInput(state: s, now: 1))
    #expect(a.mode == .nuclear && a.dim && a.emotion == .furious)
    s.speaking = nil
    #expect(d.scene(NotchInput(state: s, now: 3)).mode == .nuclear)         // the voice stopped
    #expect(d.scene(NotchInput(state: s, now: 5.9)).mode == .nuclear)
    #expect(d.scene(NotchInput(state: s, now: 6.1)).mode != .nuclear)       // 3 s after the voice
}

@Test func reportFoldsUnlessHovered() {
    var d = NotchDirector()
    var s = snap("report")
    s.report = .init(task: "Stats", focusMinutes: 51, slips: 3, worstApp: "TikTok")
    #expect(d.scene(NotchInput(state: s, now: 0)).reportOpen)
    #expect(d.scene(NotchInput(state: s, now: 13)).reportOpen)
    #expect(!d.scene(NotchInput(state: s, now: 15)).reportOpen)
    #expect(d.scene(NotchInput(state: s, hover: true, now: 16)).reportOpen)
    #expect(d.scene(NotchInput(state: s, now: 18)).reportOpen)
    #expect(!d.scene(NotchInput(state: s, now: 19.5)).reportOpen)
}

@Test func timerProgressFromSecondsLeft() {
    var d = NotchDirector()
    var s = snap("focus", label: "on_task")
    s.secondsLeft = 1500
    #expect(d.scene(NotchInput(state: s, now: 0)).timerProgress == 0)
    s.secondsLeft = 750
    #expect(abs(d.scene(NotchInput(state: s, now: 1)).timerProgress - 0.5) < 1e-9)
}

// --- mode -> shape -------------------------------------------------------------------------

@Test func shapesStartExactlyAsTheNotch() {
    let n = CGSize(width: 185, height: 33.5)
    for v in NotchVariant.allCases {
        let rest = NotchShapes.spec(v, .rest, notch: n)
        #expect(rest.width == 185 && rest.height == 33.5 && rest.flare == 0, "\(v)")
        #expect(rest.radius >= 8 && rest.radius <= 12)
    }
}

@Test func shapesGrowWithTheDrama() {
    let n = CGSize(width: 185, height: 33.5)
    let calm = NotchShapes.spec(.island, .calm, notch: n)
    let line = NotchShapes.spec(.island, .line, notch: n, textHeight: 20)
    let angry = NotchShapes.spec(.island, .angry, notch: n, textHeight: 20)
    let nuclear = NotchShapes.spec(.island, .nuclear, notch: n, textHeight: 20)
    #expect(calm.width > n.width && calm.height >= n.height)
    #expect(line.width > calm.width && line.height > calm.height)
    #expect(angry.width > line.width && angry.height > line.height)
    #expect(angry.radius < line.radius)                    // sharper when angry
    #expect(nuclear.height > angry.height && nuclear.width > angry.width)
    // longer lines get a taller shape
    #expect(NotchShapes.spec(.island, .line, notch: n, textHeight: 80).height > line.height)
    // a folded report is compact again
    #expect(NotchShapes.spec(.island, .report, notch: n, reportOpen: false).height < NotchShapes.spec(.island, .report, notch: n).height)
    for v in NotchVariant.allCases {
        for m in NotchMode.allCases where m.expanded {
            let s = NotchShapes.spec(v, m, notch: n, textHeight: 20)
            #expect(s.width > n.width || v == .ink && m == .nuclear, "\(v) \(m)")
        }
    }
}

@Test func variantNamesParse() {
    #expect(NotchVariant(loose: "Ink spill") == .ink)
    #expect(NotchVariant(loose: "island") == .island)
    #expect(NotchVariant(loose: "PEEK") == .peek)
    #expect(NotchVariant(loose: "nope") == nil)
}

// --- lips, the showcase, and parsing -------------------------------------------------------

@Test func lipsShapeTheLetters() {
    let l = Lips("ma")
    #expect(l.at(1).open < 0.1)                           // m: shut
    #expect(l.at(Lips.msPerChar + 1).open > 0.8)          // a: open
    #expect(Lips.estimate("") >= 1.1 && Lips.estimate(String(repeating: "x", count: 500)) <= 9)
}

@Test func showcaseHitsEveryState() {
    var d = NotchDirector()
    var seen: [String: NotchMode] = [:]
    var t = 0.0
    var stills = Showcase.stills
    while t <= Showcase.duration {
        let m = Showcase.moment(at: t)
        let sc = d.scene(NotchInput(state: m.state, serverDown: m.serverDown, listening: m.listening, lookX: m.lookX, now: t))
        if let s = stills.first, t >= s.t { seen[s.name] = sc.mode; stills.removeFirst() }
        t += 0.25
    }
    #expect(seen["rest"] == .rest)
    #expect(seen["calm"] == .calm)
    #expect(seen["suspicious"] == .suspicious)
    #expect(seen["l1 speaking"] == .line)
    #expect(seen["l2"] == .angry)
    #expect(seen["l3"] == .nuclear)
    #expect(seen["proud"] == .proud)
    #expect(seen["break"] == .breakTime)
    #expect(seen["listening"] == .listening)
    #expect(seen["bargain"] == .bargain)
    #expect(seen["report"] == .report)
    #expect(seen["offline"] == .offline)
}

@Test func stateParsesBargainAndReport() throws {
    let json = #"""
    {"phase":"bargain","last_intent":"bargain_ask","bargain":{"step":"guilt","reason":"I'm bored","verdict":"weak",
     "seconds_left":27,"judging":false},"quit_deal":{"seconds_left":192,"free":false},
     "report":{"task":"Stats","focus_minutes":51,"slips":3,"worst_app":"TikTok","best_excuse":null,
               "quit_reason":"I'm bored","quit_verdict":"weak","supportive":false}}
    """#
    let s = try #require(StateSnapshot.parse(Data(json.utf8)))
    #expect(s.lastIntent == "bargain_ask")
    #expect(s.bargain == .init(step: "guilt", reason: "I'm bored", verdict: "weak", secondsLeft: 27))
    #expect(s.quitDeal == .init(secondsLeft: 192))
    #expect(s.report?.focusMinutes == 51 && s.report?.worstApp == "TikTok" && s.report?.quitVerdict == "weak")
}
