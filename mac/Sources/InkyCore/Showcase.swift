import Foundation

/// A scripted run through every notch state, without a server: Preview states, `--showcase`,
/// and the offscreen renders all play this same timeline through the real NotchDirector.
public enum Showcase {
    public struct Beat: Sendable {
        public var name: String
        public var start: Double
        public var end: Double
    }

    public struct Moment: Sendable {
        public var state: StateSnapshot?
        public var serverDown = false
        public var listening = false
        public var lookX: Double = 0.75
        public var mic: Double = 0
    }

    public static let beats: [Beat] = [
        Beat(name: "rest", start: 0, end: 3),
        Beat(name: "calm", start: 3, end: 7),
        Beat(name: "suspicious", start: 7, end: 11),
        Beat(name: "l1", start: 11, end: 17.5),
        Beat(name: "l2", start: 17.5, end: 24.5),
        Beat(name: "l3", start: 24.5, end: 34),
        Beat(name: "proud", start: 34, end: 39.5),
        Beat(name: "break", start: 39.5, end: 43),
        Beat(name: "listening", start: 43, end: 46.5),
        Beat(name: "bargain", start: 46.5, end: 58),
        Beat(name: "report", start: 58, end: 66),
        Beat(name: "offline", start: 66, end: 69),
        Beat(name: "rest", start: 69, end: 71),
    ]
    public static var duration: Double { beats.last!.end }

    /// One still per key state, at a moment where it is fully formed.
    public static let stills: [(name: String, t: Double)] = [
        ("rest", 2.6), ("calm", 6.6), ("suspicious", 10.6), ("l1 speaking", 12.9), ("l2", 20.2),
        ("l3", 27.0), ("proud", 36.0), ("break", 42.6), ("listening", 45.6), ("bargain", 49.6),
        ("report", 61.5), ("offline", 68.6),
    ]

    /// Three transitions worth watching, per variant.
    public static let clips: [(name: String, from: Double, to: Double)] = [
        ("1-wake-calm-suspicious", 1.8, 11.0),
        ("2-slip-speak-collapse", 10.2, 17.5),
        ("3-level3-drop-recover", 23.8, 34.0),
    ]

    public static let lines = [
        "l1": "MrBeast is not on the syllabus.",
        "l2": "MrBeast again? Minute fourteen. Stats is due Friday.",
        "l3": "Third time. I'm closing it myself.",
        "proud": "Look at you. Actual work. I'm proud and a little scared.",
        "break": "Five minutes. Stretch. I am timing you.",
        "bargain": "Quitting at minute twelve? Give me one good reason.",
        "guilt": "Bored isn't a reason, it's a mood. Five more minutes?",
        "report": "Fifty-one minutes. Three slips. TikTok, we need to talk.",
    ]

    static func act(_ label: String, app: String = "Chrome", title: String, device: String = "laptop") -> StateSnapshot.Act {
        StateSnapshot.Act(device: device, app: app, title: title, label: label)
    }

    public static func moment(at t: Double) -> Moment {
        var m = Moment()
        var s = StateSnapshot()
        s.hasSpeakingKey = true
        s.task = "Statistics assignment"
        s.pomodoroIndex = 1
        s.pomodoroTotal = 2
        let onTask = act("on_task", title: "Linear regression explained - YouTube")
        let offTask = act("off_task", title: "MrBeast: I Survived 7 Days In An Abandoned City - YouTube")
        func speak(_ key: String, at a: Double, _ b: Double) {
            let line = lines[key]!
            if t >= a { s.lastLine = line }
            if t >= a + 0.35 && t < b { s.speaking = line }
        }
        func focus(_ left0: Double, from t0: Double) {
            s.phase = "focus"
            s.secondsLeft = max(0, Int(left0 - (t - t0) * 110))
        }
        switch t {
        case ..<3:
            s.phase = "idle"
        case ..<7:
            focus(1500, from: 3); s.activity = onTask
        case ..<11:
            focus(1500, from: 3); s.activity = offTask; s.watching = true
        case ..<17.5:
            focus(1500, from: 3); s.activity = offTask; s.level = 1; s.mood = "grumpy"
            speak("l1", at: 11.2, 13.6)
        case ..<24.5:
            focus(1500, from: 3); s.activity = offTask; s.level = 2; s.mood = "grumpy"
            s.lastLine = lines["l1"]!
            speak("l2", at: 17.7, 21.2)
        case ..<34:
            focus(1500, from: 3)
            s.lastLine = lines["l2"]!
            if t < 31.6 { s.activity = offTask; s.level = 3; s.mood = "furious" } else { s.activity = onTask }
            speak("l3", at: 24.8, 27.2)
        case ..<39.5:
            focus(1500, from: 3); s.activity = onTask; s.mood = "proud"
            s.lastLine = lines["l3"]!
            speak("proud", at: 34.3, 37.4)
        case ..<43:
            s.phase = "break"; s.secondsLeft = max(0, Int(300 - (t - 39.5) * 3)); s.activity = onTask
            s.lastLine = lines["proud"]!
        case ..<46.5:
            focus(1100, from: 43); s.activity = onTask
            s.lastLine = lines["proud"]!
            m.listening = true
            let x = t - 43
            m.mic = max(0, 0.55 + 0.35 * sin(x * 9.1) * sin(x * 2.3 + 1) + 0.12 * sin(x * 31))
                * min(1, x / 0.3) * min(1, max(0, (3.4 - x) / 0.3))
        case ..<58:
            s.phase = "bargain"; s.activity = onTask
            s.lastLine = lines["proud"]!
            let x = t - 46.5
            if x < 6.5 {
                s.bargain = .init(step: "asking", secondsLeft: max(0, 30 - Int(x)))
                s.lastIntent = "bargain_ask"
                speak("bargain", at: 46.7, 49.6)
            } else if x < 8.5 {
                s.lastLine = lines["bargain"]!
                s.bargain = .init(step: "asking", reason: "I'm bored", secondsLeft: max(0, 30 - Int(x)), judging: true)
                s.lastIntent = "bargain_ask"
            } else {
                s.lastLine = lines["bargain"]!
                s.bargain = .init(step: "guilt", reason: "I'm bored", verdict: "weak", secondsLeft: max(0, 30 - Int(x - 8.5)))
                s.lastIntent = "bargain_weak"
                speak("guilt", at: 55.2, 57.6)
            }
        case ..<66:
            s.phase = "report"
            s.lastLine = lines["guilt"]!
            s.report = .init(task: "Statistics assignment", focusMinutes: 51, slips: 3, worstApp: "TikTok",
                             bestExcuse: "It's for research", quitReason: "I'm bored", quitVerdict: "deal")
            speak("report", at: 58.4, 61.6)
        case ..<69:
            m.serverDown = true
            return m
        default:
            s.phase = "idle"
        }
        m.state = s
        return m
    }
}
