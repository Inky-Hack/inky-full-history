import CoreGraphics
import Foundation

// MARK: - geometry

/// Where the notch is, in AppKit coordinates (bottom-left origin, y up).
public struct NotchMetrics: Equatable, Sendable {
    public var screen: CGRect
    public var notch: CGRect
    /// false: this screen has no camera housing and `notch` is a virtual one drawn by Inky.
    public var hardware: Bool
    public init(screen: CGRect, notch: CGRect, hardware: Bool) {
        self.screen = screen; self.notch = notch; self.hardware = hardware
    }
}

public enum NotchGeometry {
    /// The MacBook Air 15" M2 notch, measured: 185 x 33.5 pt on a 1710 x 1107 pt screen.
    public static let reference = CGSize(width: 185, height: 33.5)

    public static func snap(_ v: CGFloat, scale: CGFloat) -> CGFloat {
        let s = max(scale, 1)
        return (v * s).rounded() / s
    }

    /// From NSScreen's numbers. `auxLeft`/`auxRight` are auxiliaryTopLeftArea/RightArea (nil on
    /// screens without a notch); macOS reports them in the screen's own coordinates, which equal
    /// global ones on the primary screen, so both forms are accepted.
    public static func metrics(screen: CGRect, safeAreaTop: CGFloat, auxLeft: CGRect?, auxRight: CGRect?,
                               menuBarHeight: CGFloat = 24, scale: CGFloat = 2) -> NotchMetrics {
        if safeAreaTop > 0, var l = auxLeft, var r = auxRight, r.minX > l.maxX {
            let global = l.minX >= screen.minX - 0.5 && r.maxX <= screen.maxX + 0.5 && l.minY >= screen.minY - 0.5
            if !global {
                l = l.offsetBy(dx: screen.minX, dy: screen.minY)
                r = r.offsetBy(dx: screen.minX, dy: screen.minY)
            }
            let h = max(safeAreaTop, l.height, r.height)
            let x0 = snap(l.maxX, scale: scale), x1 = snap(r.minX, scale: scale)
            let n = CGRect(x: x0, y: screen.maxY - h, width: x1 - x0, height: h)
            return NotchMetrics(screen: screen, notch: n, hardware: true)
        }
        // No camera housing: a virtual notch with the same proportions, as tall as the menu bar.
        let h = max(22, menuBarHeight)
        let w = snap(h * reference.width / reference.height, scale: scale)
        let x = snap(screen.midX - w / 2, scale: scale)
        return NotchMetrics(screen: screen, notch: CGRect(x: x, y: screen.maxY - h, width: w, height: h), hardware: false)
    }

    /// The host panel: `size`, centred on the notch, top flush with the screen top, pixel-aligned,
    /// kept on screen.
    public static func panelFrame(for m: NotchMetrics, size: CGSize, scale: CGFloat = 2) -> CGRect {
        let w = min(size.width, m.screen.width), h = min(size.height, m.screen.height)
        var x = snap(m.notch.midX - w / 2, scale: scale)
        x = min(max(x, m.screen.minX), m.screen.maxX - w)
        return CGRect(x: x, y: m.screen.maxY - h, width: w, height: h)
    }

    /// AppKit point -> the panel's SwiftUI space (origin top-left, y down).
    public static func toLocal(_ p: CGPoint, panel: CGRect) -> CGPoint {
        CGPoint(x: p.x - panel.minX, y: panel.maxY - p.y)
    }

    /// AppKit rect -> panel-local rect (y down).
    public static func toLocal(_ r: CGRect, panel: CGRect) -> CGRect {
        CGRect(x: r.minX - panel.minX, y: panel.maxY - r.maxY, width: r.width, height: r.height)
    }

    /// Panel-local rect (y down) -> AppKit rect.
    public static func toScreen(_ r: CGRect, panel: CGRect) -> CGRect {
        CGRect(x: panel.minX + r.minX, y: panel.maxY - r.maxY, width: r.width, height: r.height)
    }

    /// Where the frontmost window is, seen from the notch: -1 far left ... 1 far right.
    public static func look(windowAX: CGRect?, primaryHeight: CGFloat, metrics m: NotchMetrics) -> Double {
        guard let w = windowAX else { return 0 }
        let r = Geometry.axToAppKit(w, primaryHeight: primaryHeight)
        let half = max(m.screen.width / 2, 1)
        return Double(max(-1, min(1, (r.midX - m.notch.midX) / (half * 0.6))))
    }
}

// MARK: - variants and modes

public enum NotchVariant: String, CaseIterable, Sendable {
    case island, ink, peek
    public var title: String {
        switch self {
        case .island: "Island"
        case .ink: "Ink spill"
        case .peek: "Peek"
        }
    }
    public init?(loose: String) {
        let k = loose.lowercased().replacingOccurrences(of: " ", with: "").replacingOccurrences(of: "-", with: "")
        switch k {
        case "island": self = .island
        case "ink", "inkspill", "spill": self = .ink
        case "peek": self = .peek
        default: return nil
        }
    }
}

/// What the notch is doing. Compact modes stay in the menu bar; expanded ones drop below it.
public enum NotchMode: String, CaseIterable, Sendable {
    case rest           // no session: the notch looks like the notch
    case offline        // the server can't be reached
    case calm           // focus, on task: eyes open, timer hairline
    case suspicious     // off task, grace running: eyes slide to the window
    case line           // a line (level 0-1): grows, Inky speaks, the line writes itself in
    case angry          // level 2: bigger, sharper, a shake
    case nuclear        // level 3: drops far down, the screen dims, ink everywhere
    case proud          // a clean stretch: a bounce and an emerald flourish
    case breakTime      // break: relaxed, the break clock
    case bargain        // quitting: "Why are you quitting?" and the 30 s ring
    case report         // the end-of-session card
    case listening      // ⌥Space held: the mic waveform
    case awaiting       // "What are we working on?"

    public var expanded: Bool {
        switch self {
        case .line, .angry, .nuclear, .bargain, .report, .awaiting: true
        default: false
        }
    }
}

public struct NotchScene: Equatable, Sendable {
    public var mode: NotchMode = .rest
    public var emotion: Emotion = .sleepy
    public var line: String = ""                 // the line on show ("" = none)
    public var lineID: Int = 0                   // bumps when a new line starts (restart the writing)
    public var lineStart: Double = 0             // when it started (the lips timeline)
    public var speaking = false                  // the mouth moves exactly while this is set
    public var lookX: Double = 0                 // -1 ... 1, where the off-task window is
    public var lookY: Double = 0                 // 1: looking down (a phone slip)
    public var level: Int = 0
    public var timerProgress: Double = 0         // of this Pomodoro / break, 0 ... 1 gone
    public var secondsLeft: Int = 0
    public var task: String = ""
    public var bargain: StateSnapshot.Bargain?
    public var report: StateSnapshot.Report?
    public var reportOpen = true                 // false: folded to a pill (hover or click opens it)
    public var dim: Bool { mode == .nuclear }
    public init() {}
}

/// Everything the notch needs from the world, once per poll (or showcase step).
public struct NotchInput: Sendable {
    public var state: StateSnapshot?
    public var serverDown = false
    public var listening = false
    public var lookX: Double = 0
    public var hover = false                     // the pointer is over the expanded notch
    public var now: Double
    public init(state: StateSnapshot?, serverDown: Bool = false, listening: Bool = false, lookX: Double = 0,
                hover: Bool = false, now: Double) {
        self.state = state; self.serverDown = serverDown; self.listening = listening; self.lookX = lookX
        self.hover = hover; self.now = now
    }
}

/// GET /state -> NotchScene. Holds the timing the server doesn't: a line stays up while it is
/// spoken and `linger` seconds after, level 3 holds until its line is said (NuclearTracker), the
/// report card folds to a pill after `reportOpenFor` seconds unless hovered.
public struct NotchDirector: Sendable {
    public var linger: Double = 2.5
    public var reportOpenFor: Double = 14
    public var voiceWait: Double = 2.5           // a line landed: how long to wait for its audio

    enum LineState: Equatable, Sendable {
        case none, waiting(until: Double), speaking, estimated(end: Double), ending(since: Double)
    }

    var emotions = EmotionDeriver()
    var nuclear = NuclearTracker()
    var started = false
    var prevLastLine = ""
    var line = ""
    var lineID = 0
    var lineStart: Double = 0
    var lineState: LineState = .none
    var pomoKey = ""
    var pomoMax = 0
    var reportSince: Double?
    var reportHold: Double = 0

    public init() {}

    public mutating func scene(_ input: NotchInput) -> NotchScene {
        let now = input.now
        var sc = NotchScene()
        sc.lookX = input.lookX
        if input.serverDown {
            sc.mode = input.listening ? .listening : .offline
            sc.emotion = input.listening ? .listening : .sleepy
            return sc
        }
        guard let s = input.state else { return sc }
        trackLine(s, hover: input.hover, now: now)
        let lineOn = lineState != .none
        let speakingNow: Bool = switch lineState {
        case .speaking: true
        case .estimated(let end): now < end
        default: false
        }
        if lineOn {
            sc.line = line
            sc.lineID = lineID
            sc.lineStart = lineStart
            sc.speaking = speakingNow
        }
        sc.emotion = emotions.emotion(for: s, listening: input.listening, now: now)
        sc.level = s.phase == "focus" ? max(0, min(3, s.level)) : 0
        sc.task = s.task
        sc.secondsLeft = s.secondsLeft
        sc.timerProgress = progress(s)
        sc.bargain = s.bargain
        sc.report = s.report
        if s.activity?.device == "phone", s.offTask { sc.lookY = 1 }

        let device = s.activity?.device ?? "laptop"
        let laptopSlip = s.phase == "focus" && s.offTask && device != "phone"
        let nuclearOn = nuclear.update(active: laptopSlip && sc.level >= 3, line: s.lastLine,
                                       speaking: s.speaking, now: now)

        if s.phase == "report" {
            if reportSince == nil { reportSince = now }
            if input.hover { reportHold = now + 3 }
            sc.reportOpen = now < max(reportSince! + reportOpenFor, reportHold)
        } else {
            reportSince = nil
            reportHold = 0
        }

        if input.listening { sc.mode = .listening; return sc }
        switch s.phase {
        case "idle": sc.mode = .rest
        case "awaiting_task": sc.mode = .awaiting
        case "bargain": sc.mode = .bargain
        case "report": sc.mode = .report
        case "break": sc.mode = lineOn ? .line : .breakTime
        case "focus":
            let off = s.offTask || s.watching
            if nuclearOn { sc.mode = .nuclear }
            else if lineOn && s.offTask && sc.level >= 2 { sc.mode = .angry }
            else if lineOn { sc.mode = sc.emotion == .proud ? .proud : .line }
            else if sc.emotion == .proud { sc.mode = .proud }
            else if off && sc.level == 0 { sc.mode = .suspicious }
            else { sc.mode = .calm }
        default: sc.mode = .rest
        }
        if sc.mode == .rest { sc.line = ""; sc.speaking = false }
        return sc
    }

    private mutating func startLine(_ text: String, now: Double) {
        line = text
        lineID += 1
        lineStart = now
    }

    private mutating func trackLine(_ s: StateSnapshot, hover: Bool, now: Double) {
        let spoken = s.speaking.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.flatMap { $0.isEmpty ? nil : $0 }
        let landed = started && s.lastLine != prevLastLine && !s.lastLine.isEmpty
        if !started { started = true }
        prevLastLine = s.lastLine
        if let sp = spoken {
            if sp != line || lineState == .none { startLine(sp, now: now) }
            lineState = .speaking
            return
        }
        if landed {
            if s.lastLine != line || lineState == .none { startLine(s.lastLine, now: now) }
            lineState = s.hasSpeakingKey ? .waiting(until: now + voiceWait)
                                         : .estimated(end: now + Lips.estimate(s.lastLine))
            return
        }
        switch lineState {
        case .none: break
        case .speaking: lineState = .ending(since: now)
        case .waiting(let until):
            if now >= until {
                let end = lineStart + Lips.estimate(line)
                lineState = now < end ? .estimated(end: end) : .ending(since: now)
            }
        case .estimated(let end):
            if now >= end { lineState = .ending(since: end) }
        case .ending(let since):
            if hover { lineState = .ending(since: now) }
            else if now - since >= linger { lineState = .none; line = "" }
        }
    }

    private mutating func progress(_ s: StateSnapshot) -> Double {
        guard ["focus", "break", "bargain"].contains(s.phase) else { pomoKey = ""; pomoMax = 0; return 0 }
        let key = (s.phase == "break" ? "b" : "f") + "\(s.pomodoroIndex)"
        if key != pomoKey { pomoKey = key; pomoMax = 0 }
        pomoMax = max(pomoMax, s.secondsLeft)
        guard pomoMax > 0 else { return 0 }
        return max(0, min(1, 1 - Double(s.secondsLeft) / Double(pomoMax)))
    }
}

// MARK: - the main black shape per variant and mode

/// The main black body: its size below/around the notch (top edge flush with the bezel),
/// the bottom corner radius, and the concave flare where it meets the top edge.
public struct NotchShapeSpec: Equatable, Sendable {
    public var width: CGFloat
    public var height: CGFloat
    public var radius: CGFloat
    public var flare: CGFloat
    public init(width: CGFloat, height: CGFloat, radius: CGFloat, flare: CGFloat) {
        self.width = width; self.height = height; self.radius = radius; self.flare = flare
    }
}

public enum NotchShapes {
    /// The bottom-corner radius of the camera housing (close to Apple's).
    public static let restRadius: CGFloat = 10

    /// `textHeight`: the height the line needs at the variant's type size (0 if none).
    public static func spec(_ v: NotchVariant, _ mode: NotchMode, notch n: CGSize, textHeight: CGFloat = 0,
                            reportOpen: Bool = true) -> NotchShapeSpec {
        let rest = NotchShapeSpec(width: n.width, height: n.height, radius: restRadius, flare: 0)
        func compact(_ wing: CGFloat, chin: CGFloat = 6, flare: CGFloat = 6) -> NotchShapeSpec {
            NotchShapeSpec(width: n.width + 2 * wing, height: n.height + chin, radius: 13, flare: flare)
        }
        switch v {
        case .island:
            switch mode {
            case .rest: return rest
            case .offline: return compact(34, chin: 0, flare: 5)
            case .calm, .suspicious, .breakTime: return compact(46)
            case .proud: return compact(62)
            case .listening: return compact(84)
            case .line, .awaiting:
                return NotchShapeSpec(width: max(440, n.width + 240), height: n.height + max(66, textHeight + 34),
                                      radius: 26, flare: 8)
            case .angry:
                return NotchShapeSpec(width: max(500, n.width + 300), height: n.height + max(82, textHeight + 40),
                                      radius: 18, flare: 7)
            case .bargain:
                return NotchShapeSpec(width: max(500, n.width + 300), height: n.height + 104, radius: 28, flare: 8)
            case .report:
                return reportOpen ? NotchShapeSpec(width: max(540, n.width + 340), height: n.height + 178, radius: 32, flare: 8)
                                  : compact(62)
            case .nuclear:
                return NotchShapeSpec(width: max(660, n.width + 460), height: n.height + 236, radius: 40, flare: 10)
            }
        case .ink:
            // The ink pool that spills out of the notch (Inky hangs from it as a separate drop).
            switch mode {
            case .rest: return rest
            case .offline, .calm, .suspicious, .breakTime, .proud, .listening:
                return NotchShapeSpec(width: n.width, height: n.height + 8, radius: 9, flare: 6)
            case .line, .awaiting:
                return NotchShapeSpec(width: max(420, n.width + 230), height: n.height + max(60, textHeight + 34),
                                      radius: 30, flare: 18)
            case .angry:
                return NotchShapeSpec(width: max(480, n.width + 290), height: n.height + max(74, textHeight + 40),
                                      radius: 30, flare: 14)
            case .bargain:
                return NotchShapeSpec(width: max(480, n.width + 290), height: n.height + 96, radius: 32, flare: 12)
            case .report:
                return reportOpen ? NotchShapeSpec(width: max(520, n.width + 330), height: n.height + 170, radius: 34, flare: 14)
                                  : NotchShapeSpec(width: n.width, height: n.height + 8, radius: 9, flare: 6)
            case .nuclear:     // the notch empties: all the ink went into the drop
                return NotchShapeSpec(width: n.width, height: n.height + 8, radius: 9, flare: 6)
            }
        case .peek:
            // The card Inky unfolds; compact modes keep the notch itself.
            switch mode {
            case .rest, .offline, .calm, .suspicious, .breakTime, .proud, .listening: return rest
            case .line, .awaiting:
                return NotchShapeSpec(width: 380, height: max(44, textHeight + 24), radius: 16, flare: 0)
            case .angry:
                return NotchShapeSpec(width: 430, height: max(52, textHeight + 28), radius: 12, flare: 0)
            case .bargain:
                return NotchShapeSpec(width: 440, height: 96, radius: 20, flare: 0)
            case .report:
                return reportOpen ? NotchShapeSpec(width: 500, height: 172, radius: 24, flare: 0) : rest
            case .nuclear:
                return NotchShapeSpec(width: 580, height: 196, radius: 30, flare: 0)
            }
        }
    }
}
