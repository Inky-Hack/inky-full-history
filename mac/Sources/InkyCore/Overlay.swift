import CoreGraphics
import Foundation

/// The parts of GET /state the app reads. Tolerant: unknown or missing keys are fine.
public struct StateSnapshot: Equatable, Sendable {
    public struct Act: Equatable, Sendable {
        public var device: String
        public var app: String
        public var title: String
        public var label: String
    }

    public var phase: String = "idle"
    public var task: String = ""
    public var level: Int = 0
    public var mood: String = "calm"
    public var activity: Act?
    public var watching: Bool = false
    public var speaking: String?
    public var hasSpeakingKey = false        // false on servers that don't report it yet
    public var lastLine: String = ""
    public var demo: Bool = false
    public var muted: Bool?                  // nil: the server has no mute switch
    public var secondsLeft: Int = 0
    public var pomodoroIndex: Int = 0
    public var pomodoroTotal: Int = 0
    public var hasReport = false
    public var supportive = false
    public var lastIntent: String?
    public var bargain: Bargain?
    public var report: Report?
    public var quitDeal: QuitDeal?

    /// state.bargain: quitting early is a conversation (asking -> guilt -> released).
    public struct Bargain: Equatable, Sendable {
        public var step: String = "asking"
        public var reason: String?
        public var verdict: String?
        public var secondsLeft: Int = 0
        public var judging = false
        public init(step: String = "asking", reason: String? = nil, verdict: String? = nil, secondsLeft: Int = 0,
                    judging: Bool = false) {
            self.step = step; self.reason = reason; self.verdict = verdict
            self.secondsLeft = secondsLeft; self.judging = judging
        }
    }

    /// state.report: the end-of-session card.
    public struct Report: Equatable, Sendable {
        public var task: String = ""
        public var focusMinutes: Int = 0
        public var slips: Int = 0
        public var worstApp: String?
        public var bestExcuse: String?
        public var quitReason: String?
        public var quitVerdict: String?
        public var supportive = false
        public init(task: String = "", focusMinutes: Int = 0, slips: Int = 0, worstApp: String? = nil,
                    bestExcuse: String? = nil, quitReason: String? = nil, quitVerdict: String? = nil,
                    supportive: Bool = false) {
            self.task = task; self.focusMinutes = focusMinutes; self.slips = slips; self.worstApp = worstApp
            self.bestExcuse = bestExcuse; self.quitReason = quitReason; self.quitVerdict = quitVerdict
            self.supportive = supportive
        }
    }

    /// state.quit_deal: "five more minutes and I'll stop asking".
    public struct QuitDeal: Equatable, Sendable {
        public var secondsLeft: Int = 0
        public var free = false
        public init(secondsLeft: Int = 0, free: Bool = false) { self.secondsLeft = secondsLeft; self.free = free }
    }

    public init() {}

    public static func parse(_ data: Data) -> StateSnapshot? {
        guard let o = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        var s = StateSnapshot()
        s.phase = o["phase"] as? String ?? "idle"
        s.task = o["task"] as? String ?? ""
        s.level = (o["level"] as? NSNumber)?.intValue ?? 0
        s.mood = o["mood"] as? String ?? "calm"
        if let a = o["activity"] as? [String: Any] {
            s.activity = Act(device: a["device"] as? String ?? "laptop", app: a["app"] as? String ?? "",
                             title: a["title"] as? String ?? "", label: a["label"] as? String ?? "neutral")
        }
        s.watching = (o["watching"] as? NSNumber)?.boolValue ?? false
        s.hasSpeakingKey = o.keys.contains("speaking")
        if let sp = o["speaking"] as? String, !sp.isEmpty { s.speaking = sp }
        s.lastLine = o["last_line"] as? String ?? ""
        s.demo = (o["demo"] as? NSNumber)?.boolValue ?? false
        s.muted = (o["muted"] as? NSNumber)?.boolValue
        if let p = o["pomodoro"] as? [String: Any] {
            s.secondsLeft = (p["seconds_left"] as? NSNumber)?.intValue ?? 0
            s.pomodoroIndex = (p["index"] as? NSNumber)?.intValue ?? 0
            s.pomodoroTotal = (p["total"] as? NSNumber)?.intValue ?? 0
        }
        s.hasReport = o["report"] is [String: Any]
        s.supportive = (o["supportive"] as? NSNumber)?.boolValue ?? false
        if let i = o["last_intent"] as? String, !i.isEmpty { s.lastIntent = i }
        if let b = o["bargain"] as? [String: Any] {
            s.bargain = Bargain(step: b["step"] as? String ?? "asking", reason: b["reason"] as? String,
                                verdict: b["verdict"] as? String,
                                secondsLeft: (b["seconds_left"] as? NSNumber)?.intValue ?? 0,
                                judging: (b["judging"] as? NSNumber)?.boolValue ?? false)
        }
        if let r = o["report"] as? [String: Any] {
            s.report = Report(task: r["task"] as? String ?? "", focusMinutes: (r["focus_minutes"] as? NSNumber)?.intValue ?? 0,
                              slips: (r["slips"] as? NSNumber)?.intValue ?? 0, worstApp: r["worst_app"] as? String,
                              bestExcuse: r["best_excuse"] as? String, quitReason: r["quit_reason"] as? String,
                              quitVerdict: r["quit_verdict"] as? String,
                              supportive: (r["supportive"] as? NSNumber)?.boolValue ?? false)
        }
        if let q = o["quit_deal"] as? [String: Any] {
            s.quitDeal = QuitDeal(secondsLeft: (q["seconds_left"] as? NSNumber)?.intValue ?? 0,
                                  free: (q["free"] as? NSNumber)?.boolValue ?? false)
        }
        return s
    }

    public var offTask: Bool { activity?.label == "off_task" }
    public var sessionRunning: Bool { ["focus", "break", "bargain"].contains(phase) }
}

/// A display in AppKit coordinates (bottom-left origin; the primary screen's origin is 0,0).
public struct ScreenInfo: Equatable, Sendable {
    public var frame: CGRect
    public var visible: CGRect
    public init(frame: CGRect, visible: CGRect) { self.frame = frame; self.visible = visible }
}

public enum Geometry {
    /// Accessibility rect (top-left origin at the primary screen's top-left, y down)
    /// -> AppKit rect (bottom-left origin, y up). `primaryHeight` is screens[0].frame.height.
    public static func axToAppKit(_ r: CGRect, primaryHeight: CGFloat) -> CGRect {
        CGRect(x: r.minX, y: primaryHeight - r.minY - r.height, width: r.width, height: r.height)
    }

    /// The screen showing most of `r`; if none overlaps, the one whose centre is nearest.
    public static func screen(for r: CGRect, in screens: [ScreenInfo]) -> ScreenInfo? {
        guard !screens.isEmpty else { return nil }
        var best: ScreenInfo?
        var bestArea: CGFloat = 0
        for s in screens {
            let i = s.frame.intersection(r)
            let area = i.isNull ? 0 : i.width * i.height
            if area > bestArea { bestArea = area; best = s }
        }
        if let best { return best }
        let c = CGPoint(x: r.midX, y: r.midY)
        return screens.min { a, b in dist2(c, a.frame) < dist2(c, b.frame) }
    }

    static func dist2(_ p: CGPoint, _ r: CGRect) -> CGFloat {
        let dx = max(r.minX - p.x, 0, p.x - r.maxX)
        let dy = max(r.minY - p.y, 0, p.y - r.maxY)
        return dx * dx + dy * dy
    }

    /// Move `r` (not resize, unless it is bigger) so it lies inside `bounds`.
    public static func clamp(_ r: CGRect, into bounds: CGRect) -> CGRect {
        var o = r
        o.size.width = min(o.width, bounds.width)
        o.size.height = min(o.height, bounds.height)
        o.origin.x = min(max(o.minX, bounds.minX), bounds.maxX - o.width)
        o.origin.y = min(max(o.minY, bounds.minY), bounds.maxY - o.height)
        return o
    }
}

/// Where Inky's overlay panel goes, given /state and the frontmost real window.
public struct OverlayPlan: Equatable, Sendable {
    public enum Mode: String, Sendable {
        case corner        // idle / calm: small, bottom-right above the Dock
        case cornerMedium  // break, bargain, report, awaiting task: room for the caption
        case perch         // sits on the off-task window's title bar
        case nuclear       // big and centred, the screen dimmed behind him
        case phone         // centre-bottom: the slip is on the phone
    }

    public var mode: Mode
    public var frame: CGRect          // AppKit coordinates
    public var dim: CGRect?           // full frame of the screen to dim, when nuclear
}

public enum OverlaySizes {
    public static let small = CGSize(width: 140, height: 170)
    public static let medium = CGSize(width: 200, height: 240)
    public static let perch = CGSize(width: 180, height: 220)
    public static let phone = CGSize(width: 260, height: 300)
    public static let nuclear = CGSize(width: 520, height: 560)
    public static let margin: CGFloat = 24
    public static let perchOverlap: CGFloat = 12
}

/// Holds the level-3 "nuclear" moment: big Inky until his line has been spoken and ~3 s
/// passed (or a fallback timeout if the server doesn't report speech), then back to perching.
/// One moment per line: the same last_line never triggers it twice.
public struct NuclearTracker: Sendable {
    public var afterSpeech: Double = 3
    public var noSpeechTimeout: Double = 9
    var key: String?
    var enteredAt: Double = 0
    var sawSpeech = false
    var silentSince: Double?
    var finishedKey: String?

    public init() {}

    public mutating func update(active: Bool, line: String, speaking: String?, now: Double) -> Bool {
        guard active else { key = nil; return false }
        if line == finishedKey { return false }
        if key != line {
            key = line; enteredAt = now; sawSpeech = false; silentSince = nil
        }
        if speaking != nil {
            sawSpeech = true; silentSince = nil
        } else if sawSpeech {
            if silentSince == nil { silentSince = now }
            if now - silentSince! >= afterSpeech { finishedKey = line; return false }
        } else if now - enteredAt >= noSpeechTimeout {
            finishedKey = line; return false
        }
        return true
    }
}

public struct OverlayDirector: Sendable {
    public var nuclear = NuclearTracker()
    public init() {}

    /// - frontWindowAX: the frontmost real (not Inky, not system UI) window, AX coordinates.
    /// - mainScreen: index into `screens` of NSScreen.main (used when no window is known).
    public mutating func plan(state: StateSnapshot?, frontWindowAX: CGRect?, screens: [ScreenInfo],
                              mainScreen: Int = 0, now: Double) -> OverlayPlan {
        let fallback = ScreenInfo(frame: CGRect(x: 0, y: 0, width: 1440, height: 900),
                                  visible: CGRect(x: 0, y: 0, width: 1440, height: 875))
        let primaryHeight = screens.first?.frame.height ?? fallback.frame.height
        let window = frontWindowAX.map { Geometry.axToAppKit($0, primaryHeight: primaryHeight) }
        let main = screens.indices.contains(mainScreen) ? screens[mainScreen] : (screens.first ?? fallback)
        let active = window.flatMap { Geometry.screen(for: $0, in: screens) } ?? main

        func corner(_ size: CGSize, _ mode: OverlayPlan.Mode) -> OverlayPlan {
            let v = active.visible
            let r = CGRect(x: v.maxX - OverlaySizes.margin - size.width, y: v.minY + OverlaySizes.margin,
                           width: size.width, height: size.height)
            return OverlayPlan(mode: mode, frame: Geometry.clamp(r, into: v), dim: nil)
        }

        guard let s = state else {
            _ = nuclear.update(active: false, line: "", speaking: nil, now: now)
            return corner(OverlaySizes.small, .corner)
        }
        let device = s.activity?.device ?? "laptop"
        let level = s.phase == "focus" ? max(0, min(3, s.level)) : 0
        let laptopSlip = s.phase == "focus" && s.offTask && device != "phone"
        let nuclearOn = nuclear.update(active: laptopSlip && level >= 3, line: s.lastLine,
                                       speaking: s.speaking, now: now)

        switch s.phase {
        case "break", "bargain", "report", "awaiting_task":
            return corner(OverlaySizes.medium, .cornerMedium)
        case "focus":
            break
        default:
            return corner(OverlaySizes.small, .corner)
        }
        guard s.offTask else { return corner(OverlaySizes.small, .corner) }

        if device == "phone" {
            if s.watching { return corner(OverlaySizes.small, .corner) }      // phone grace: eyes only
            let v = main.visible
            let size = OverlaySizes.phone
            let r = CGRect(x: v.midX - size.width / 2, y: v.minY + OverlaySizes.margin,
                           width: size.width, height: size.height)
            return OverlayPlan(mode: .phone, frame: Geometry.clamp(r, into: v), dim: nil)
        }
        if nuclearOn {
            let size = OverlaySizes.nuclear
            let v = active.visible
            let r = CGRect(x: v.midX - size.width / 2, y: v.midY - size.height / 2,
                           width: size.width, height: size.height)
            return OverlayPlan(mode: .nuclear, frame: Geometry.clamp(r, into: v), dim: active.frame)
        }
        if level >= 1, let w = window {
            return OverlayPlan(mode: .perch, frame: Self.perch(on: w, screens: screens) , dim: nil)
        }
        if level >= 1 { return corner(OverlaySizes.medium, .cornerMedium) }
        return corner(OverlaySizes.small, .corner)                            // suspicious: eyes only
    }

    /// Centred on the window's top edge, the panel's bottom overlapping the title bar, clamped
    /// to the visible part of the window's screen.
    public static func perch(on window: CGRect, screens: [ScreenInfo]) -> CGRect {
        let size = OverlaySizes.perch
        let r = CGRect(x: window.midX - size.width / 2, y: window.maxY - OverlaySizes.perchOverlap,
                       width: size.width, height: size.height)
        guard let s = Geometry.screen(for: window, in: screens) else { return r }
        return Geometry.clamp(r, into: s.visible)
    }
}
