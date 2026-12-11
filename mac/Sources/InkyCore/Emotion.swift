import Foundation

/// Inky's 13 faces, the same set ui/app.js draws (EMOTIONS).
public enum Emotion: String, CaseIterable, Sendable {
    case sleepy, listening, content, suspicious, annoyed, angry, furious, proud, smug, skeptical, relaxed,
         pleading, caring
}

/// GET /state -> Emotion, a port of ui/app.js deriveEmo(). `last_intent` is remembered for
/// INTENT_HOLD (9 s) from the moment it changes, exactly like noteIntent()/currentIntent().
public struct EmotionDeriver: Sendable {
    public static let intentHold: Double = 9
    private var prevIntent: String??          // .none: no state seen yet
    private var intent: (kind: String, at: Double)?

    public init() {}

    /// Feed every snapshot (in order). `listening`: push-to-talk is held.
    public mutating func emotion(for s: StateSnapshot, listening: Bool = false, now: Double) -> Emotion {
        if prevIntent == nil {
            prevIntent = .some(s.lastIntent)          // a stale intent from before we started doesn't count
        } else if prevIntent! != s.lastIntent {
            if let k = s.lastIntent { intent = (k, now) }
            prevIntent = .some(s.lastIntent)
        }
        return Self.derive(s, intent: currentIntent(now), listening: listening)
    }

    /// Note an intent the app learned another way (a /talk reply).
    public mutating func note(intent kind: String, now: Double) { intent = (kind, now) }

    func currentIntent(_ now: Double) -> String? {
        guard let i = intent else { return nil }
        let age = now - i.at
        if age > Self.intentHold { return nil }
        if i.kind == "excuse" || i.kind == "bargain_weak" { return age < 3.8 ? "skeptical" : "smug" }
        let map = ["bargain_ask": "pleading", "bargain": "pleading", "bargain_fair": "caring",
                   "bargain_keep": "proud", "bargain_quit": "pleading"]
        return map[i.kind] ?? i.kind
    }

    public static func derive(_ s: StateSnapshot, intent it: String?, listening: Bool) -> Emotion {
        if listening { return .listening }
        let p = s.phase
        if p == "idle" { return .sleepy }
        if p == "awaiting_task" { return .listening }
        if p == "bargain" {
            let b = s.bargain ?? .init()
            if b.judging { return .skeptical }
            if b.step == "guilt" { return it == "skeptical" ? .skeptical : .smug }
            if s.supportive { return .caring }
            return .pleading
        }
        if p == "report" {
            let r = s.report ?? .init()
            if it == "pleading" { return .pleading }
            if it == "caring" { return .caring }
            if r.quitVerdict == "fair" { return .caring }
            if r.quitVerdict == "weak" { return r.supportive ? .caring : .smug }
            return r.slips <= 1 ? .proud : .smug
        }
        if p == "break" { return s.supportive ? .caring : .relaxed }
        if s.mood == "proud" { return .proud }
        if s.supportive { return .caring }
        let level = s.level
        if it == "allow" { return .content }
        if it == "rough_day" || it == "caring" { return .caring }
        if it == "proud" && level < 2 { return .proud }
        let offNow = s.watching || s.offTask
        if it == "pleading" && !offNow { return .pleading }
        if let it, level < 3 {
            if it == "deal" || it == "smug" { return .smug }
            if it == "skeptical" { return .skeptical }
        }
        if offNow {
            if level >= 3 { return .furious }
            if level == 2 { return .angry }
            if level == 1 { return .annoyed }
            return .suspicious
        }
        if level >= 2 { return .annoyed }
        return .content
    }
}

/// Lip-sync from the letters of the line, a port of ui/overlay.js lips()/mouthAt(): open on
/// vowels, shut on m/b/p, rest on commas and full stops.
public struct Lips: Sendable, Equatable {
    public struct Frame: Sendable, Equatable { public var t: Double; public var open: Double; public var wide: Double }
    public static let msPerChar: Double = 62
    public let frames: [Frame]
    public let total: Double               // ms

    public init(_ text: String, msPerChar: Double = Lips.msPerChar) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        let t = Array(trimmed.isEmpty ? "mm" : trimmed)
        var out: [Frame] = []
        var at = 0.0
        for (i, ch) in t.enumerated() {
            let (open, wide, w) = Self.shape(ch, i)
            at += w * msPerChar
            out.append(Frame(t: at, open: open, wide: wide))
        }
        at += 3 * msPerChar
        out.append(Frame(t: at, open: 0, wide: 0.6))
        frames = out
        total = at
    }

    static func shape(_ ch: Character, _ i: Int) -> (Double, Double, Double) {
        let c = Character(ch.lowercased())
        let pause: [Character: Double] = [".": 5, "!": 5, "?": 5, ",": 2.6, ";": 2.6, ":": 2.6, "—": 2.6, "–": 2.6, "…": 5]
        if let p = pause[c] { return (0, 0.6, p) }
        if c == " " || c == "\n" { return (0.22, 0.7, 0.7) }
        if c.isNumber { return (0.6, 0.85, 2.2) }
        let shapes: [Character: (Double, Double)] = [
            "a": (1, 0.92), "e": (0.62, 1), "i": (0.5, 1), "o": (0.92, 0.55), "u": (0.72, 0.45), "y": (0.55, 0.9),
            "m": (0.03, 0.7), "b": (0.03, 0.7), "p": (0.03, 0.7), "f": (0.18, 0.85), "v": (0.18, 0.85),
            "w": (0.45, 0.42), "r": (0.4, 0.6), "l": (0.42, 0.8)]
        let s = shapes[c] ?? (c.isLetter ? (0.38, 0.75) : (0.2, 0.7))
        let jitter = 0.86 + 0.14 * (Double((i * 37) % 7) / 6)
        return (s.0 * jitter, s.1, 1)
    }

    /// The mouth at `ms` into the line (loops past the end, for audio that outlasts the estimate).
    public func at(_ ms: Double) -> (open: Double, wide: Double) {
        guard !frames.isEmpty, total > 0 else { return (0, 0.6) }
        var x = ms.truncatingRemainder(dividingBy: total)
        if x < 0 { x += total }
        var lo = 0, hi = frames.count - 1
        while lo < hi {
            let mid = (lo + hi) / 2
            if frames[mid].t <= x { lo = mid + 1 } else { hi = mid }
        }
        return (frames[lo].open, frames[lo].wide)
    }

    /// How long the line takes to say without timing from the server (ui: estimateMs).
    public static func estimate(_ text: String) -> Double {
        max(1.1, min(9, Double(text.count) * 0.060))
    }
}
