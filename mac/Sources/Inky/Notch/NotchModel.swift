import AppKit
import InkyCore
import Observation
import SwiftUI

/// One target for one spring, optionally after a delay (content fades in after the shape grows).
struct Target {
    var value: Double
    var spec: SpringSpec
    var delay: Double = 0
    init(_ v: Double, _ spec: SpringSpec = .morph, delay: Double = 0) { value = v; self.spec = spec; self.delay = delay }
}

/// What a variant's layout sees.
struct LayoutContext {
    var scene: NotchScene
    var prev: NotchMode
    var notch: CGRect                 // panel-local, y down
    var panel: CGSize
    var textHeight: CGFloat           // the line at this variant's type, wrapped to its width
    var reduce: Bool
    var expanding: Bool { scene.mode.expanded && !prev.expanded }
    var hasLine: Bool { !scene.line.isEmpty }
    var cx: CGFloat { notch.midX }
    var nh: CGFloat { notch.height }
    var nw: CGFloat { notch.width }
    /// Which way the off-task window is: -1 left, 1 right.
    var side: CGFloat { scene.lookX < -0.15 ? -1 : 1 }
}

/// A variant: the targets for every spring given the scene, its type, and what happens on a
/// mode change (anticipation, shake, thud). The view draws a NotchFrame.
@MainActor
protocol NotchLayout {
    static var lineFont: NSFont { get }
    static func lineWidth(_ c: LayoutContext) -> CGFloat
    static func targets(_ c: LayoutContext) -> [String: Target]
    static func transition(_ c: LayoutContext, bank: inout MotionBank)
}

/// Everything a variant view needs to draw one frame. A value: the live panel and the offscreen
/// renderer draw the same thing.
struct NotchFrame {
    var variant: NotchVariant
    var scene: NotchScene
    var panel: CGSize
    var notch: CGRect
    var hardware: Bool
    var t: Double
    var modeAge: Double                // seconds since the mode changed
    var prevMode: NotchMode
    var v: [String: Double]
    var pose: InkyPose
    var mouth: InkyMouth
    var blink: Double
    var typed: Double                  // glyphs of the line written so far
    var line: String                   // the line on show (kept while it folds away)
    var lineAge: Double                // seconds since the line started
    var reaction: InkyReaction?
    var mic: [Double]                  // recent levels, oldest first
    var reduce: Bool
    var bargain: StateSnapshot.Bargain?
    var report: StateSnapshot.Report?
    var ringValue: Double              // smooth seconds left in the bargain

    subscript(_ k: String) -> CGFloat { CGFloat(v[k] ?? 0) }
    var cx: CGFloat { notch.midX }
    var nh: CGFloat { notch.height }
    var nw: CGFloat { notch.width }
    var emotion: Emotion { scene.emotion }
}

/// The notch's brain on the app side: takes NotchScenes, runs the springs and the little
/// clocks (blink, mouth, writing), and publishes a NotchFrame. Ticked by the display link live,
/// or by a fixed step offscreen.
@MainActor
@Observable
final class NotchModel {
    private(set) var frame: NotchFrame
    var variant: NotchVariant { didSet { if variant != oldValue { relayout(reset: true) } } }
    var reduceMotion = false
    var micLevel: Double = 0

    private var scene = NotchScene()
    private var prevMode: NotchMode = .rest
    private var bank = MotionBank()
    private var pending: [(key: String, target: Double, spec: SpringSpec, at: Double)] = []
    private var t: Double = 0
    private var modeAt: Double = 0
    private var notch: CGRect
    private var panel: CGSize
    private var hardware: Bool
    private var line = ""
    private var lineID = 0
    private var lineAt: Double = 0
    private var typed: Double = 0
    private var lips = Lips("")
    private var mouth = InkyMouth.closed
    private var reaction: InkyReaction?
    private var reactionAt: Double = -10
    private var blinkAt: Double = 2
    private var blink: Double = 0
    private var blinkN = 0
    private var mic: [Double] = Array(repeating: 0, count: 24)
    private var micAcc: Double = 0
    private var bargain: StateSnapshot.Bargain?
    private var report: StateSnapshot.Report?
    private var ring: Double = 30
    private var ringTarget: Double = 30
    private var textHeights: [String: CGFloat] = [:]

    init(variant: NotchVariant, notch: CGRect, panel: CGSize, hardware: Bool) {
        self.variant = variant
        self.notch = notch
        self.panel = panel
        self.hardware = hardware
        frame = NotchFrame(variant: variant, scene: NotchScene(), panel: panel, notch: notch, hardware: hardware, t: 0,
                           modeAge: 10, prevMode: .rest, v: [:], pose: InkyPose.of(.sleepy), mouth: .closed, blink: 0,
                           typed: 0, line: "", lineAge: 0, reaction: nil, mic: [], reduce: false, bargain: nil,
                           report: nil, ringValue: 30)
        relayout(reset: true)
        publish()
    }

    var layout: NotchLayout.Type {
        switch variant {
        case .island: IslandLayout.self
        case .ink: InkLayout.self
        case .peek: PeekLayout.self
        }
    }

    func setGeometry(notch: CGRect, panel: CGSize, hardware: Bool) {
        guard notch != self.notch || panel != self.panel || hardware != self.hardware else { return }
        self.notch = notch
        self.panel = panel
        self.hardware = hardware
        relayout(reset: true)
        publish()
    }

    // MARK: scene in

    func apply(_ s: NotchScene) {
        let old = scene
        scene = s
        if s.lineID != lineID, !s.line.isEmpty {
            lineID = s.lineID
            line = s.line
            lineAt = t
            typed = 0
            lips = Lips(s.line)
            if let k = InkyReaction.for(s.emotion), !reduceMotion { reaction = InkyReaction(kind: k, age: 0); reactionAt = t }
        }
        if let b = s.bargain {
            if bargain == nil || bargain?.step != b.step { ring = Double(b.secondsLeft) }
            bargain = b
            ringTarget = Double(b.secondsLeft)
        }
        if let r = s.report { report = r }
        if old.mode != s.mode || old.emotion != s.emotion || old.line != s.line || old.reportOpen != s.reportOpen
            || old.lookX != s.lookX || old.timerProgress != s.timerProgress || old.level != s.level
            || old.bargain != s.bargain || old.lookY != s.lookY {
            relayout(reset: false)
        }
    }

    private func textHeight(_ c: LayoutContext) -> CGFloat {
        guard !c.scene.line.isEmpty else { return 0 }
        let w = layout.lineWidth(c)
        let key = "\(variant.rawValue)|\(c.scene.mode.rawValue)|\(Int(w))|\(c.scene.line)"
        if let h = textHeights[key] { return h }
        let font = c.scene.mode == .nuclear ? NotchType.nuclearFont(variant) : layout.lineFont
        let h = NotchType.height(c.scene.line, font: font, width: w)
        if textHeights.count > 64 { textHeights.removeAll() }
        textHeights[key] = h
        return h
    }

    private func relayout(reset: Bool) {
        let modeChanged = scene.mode != frame.scene.mode || reset
        var c = LayoutContext(scene: scene, prev: modeChanged ? frame.scene.mode : prevMode, notch: notch, panel: panel,
                              textHeight: 0, reduce: reduceMotion)
        c.textHeight = textHeight(c)
        if modeChanged && !reset {
            prevMode = frame.scene.mode
            c.prev = prevMode
            modeAt = t
        }
        let targets = layout.targets(c)
        if reset {
            bank = MotionBank()
            pending.removeAll()
            for (k, tg) in targets { bank.set(k, tg.value, tg.spec) }
        } else {
            for (k, tg) in targets {
                let spec = reduceMotion ? SpringSpec.reduced : tg.spec
                if tg.delay > 0 && !reduceMotion {
                    // already heading there, or already scheduled to: keep the original timing
                    if let p = pending.first(where: { $0.key == k }), p.target == tg.value { continue }
                    pending.removeAll { $0.key == k }
                    if bank.springs[k] != nil && bank.target(k) == tg.value { continue }
                    pending.append((k, tg.value, spec, t + tg.delay))
                } else {
                    pending.removeAll { $0.key == k }
                    bank.set(k, tg.value, spec)
                }
            }
            if modeChanged && !reduceMotion { layout.transition(c, bank: &bank) }
        }
        let pose = InkyPose.of(scene.emotion).vector
        for (i, k) in InkyPose.keys.enumerated() {
            bank.set("p." + k, pose[i], reduceMotion ? .reduced : SpringSpec(response: 0.42, damping: 0.82))
        }
        frame.scene = scene
        frame.prevMode = prevMode
    }

    // MARK: clock

    /// Advance `dt` seconds. Returns how fast frames are needed next: 0 none, 15 slow
    /// (breathing only), 120 full.
    @discardableResult
    func tick(_ dt: Double) -> Int {
        let dt = max(0, min(dt, 0.1))
        t += dt
        for p in pending where p.at <= t { bank.set(p.key, p.target, p.spec) }
        pending.removeAll { $0.at <= t }
        bank.step(dt)

        // the line writes itself in about as fast as it is said; after the voice, it finishes quickly
        let count = Double(line.count)
        if !line.isEmpty && typed < count {
            let rate = scene.speaking ? 1000 / Lips.msPerChar * 1.05 : 70
            typed = min(count, typed + dt * (reduceMotion ? 400 : rate))
        }

        // mouth: shaped by the letters while speaking, eased ~40 ms
        let target = scene.speaking ? lips.at((t - lineAt) * 1000) : (0.0, 0.6)
        let k = 1 - exp(-dt / 0.038)
        mouth.open += (target.0 - mouth.open) * k
        mouth.wide += (target.1 - mouth.wide) * k
        if !scene.speaking && mouth.open < 0.01 { mouth.open = 0 }

        if let r = reaction {
            let age = t - reactionAt
            reaction = age > 1.2 ? nil : InkyReaction(kind: r.kind, age: age)
        }

        // blinks: every 2.2-6 s, now and then a double
        blink = 0
        let canBlink = ![.sleepy, .proud, .furious].contains(scene.emotion) && scene.mode != .rest && scene.mode != .offline
        if t >= blinkAt {
            let x = t - blinkAt
            let dur = 0.17
            if x < dur { blink = sin(x / dur * .pi) }
            else if Ease.hash(blinkN * 7 + 3) > 0.64, x > 0.26, x < 0.26 + 0.14 { blink = sin((x - 0.26) / 0.14 * .pi) }
            else if x > 0.45 {
                blinkN += 1
                blinkAt = t + 2.2 + 3.8 * (Ease.hash(blinkN) + 1) / 2
            }
        }
        if !canBlink { blink = 0 }

        // mic history at 30 Hz
        micAcc += dt
        if micAcc >= 1.0 / 30 {
            micAcc = 0
            mic.removeFirst()
            mic.append(scene.mode == .listening ? micLevel : 0)
        }

        // bargain ring: glides between whole seconds
        if bargain != nil {
            ring = max(ringTarget, ring - dt)
            if ring - ringTarget > 1.5 { ring = ringTarget + 1 }
        }

        publish()

        let busy = !bank.settled || !pending.isEmpty || scene.speaking || mouth.open > 0.01 || blink > 0
            || (t - blinkAt > -0.05 && canBlink && t - blinkAt < 0.5) || reaction != nil
            || (!line.isEmpty && typed < count) || scene.mode == .listening || (scene.mode == .bargain)
            || (t - modeAt < 3.5 && scene.mode.expanded)
        if busy { return 120 }
        let loops: Set<Emotion> = [.angry, .furious, .annoyed, .proud, .pleading]
        if loops.contains(scene.emotion) && scene.mode != .rest { return 60 }
        if scene.mode == .rest || scene.mode == .offline { return scene.mode == .rest ? 10 : 0 }
        return 15
    }

    /// Seconds until the next blink starts (so an idle display link can wake for it).
    var nextBlinkIn: Double { max(0, blinkAt - t) }

    private func publish() {
        let v = bank.values
        var pv = [Double]()
        for k in InkyPose.keys { pv.append(bank["p." + k]) }
        // the line stays drawn while its container folds away, then goes
        if scene.line.isEmpty && !line.isEmpty && (v["content"] ?? 0) < 0.02 && (v["text"] ?? 0) < 0.02 {
            line = ""
            typed = 0
        }
        frame = NotchFrame(variant: variant, scene: scene, panel: panel, notch: notch, hardware: hardware, t: t,
                           modeAge: t - modeAt, prevMode: prevMode, v: v, pose: InkyPose(vector: pv), mouth: mouth,
                           blink: blink, typed: typed, line: line, lineAge: t - lineAt, reaction: reaction, mic: mic,
                           reduce: reduceMotion, bargain: bargain, report: report, ringValue: ring)
    }
}

// MARK: - type

enum NotchType {
    static let serifName = "SourceSerif4Roman-Regular"
    @MainActor private static var registered = false

    /// Source Serif 4 (the web UI's serif) for Inky's written line. From the app bundle, else the repo.
    @MainActor static func registerFonts(repo: URL?) {
        guard !registered else { return }
        registered = true
        var urls: [URL] = []
        if let u = Bundle.main.url(forResource: "source-serif-4-latin", withExtension: "woff2") { urls.append(u) }
        if let r = repo { urls.append(r.appendingPathComponent("ui/assets/fonts/source-serif-4-latin.woff2")) }
        let here = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
            .appendingPathComponent("../../../../ui/assets/fonts/source-serif-4-latin.woff2").standardizedFileURL
        urls.append(here)
        for u in urls where FileManager.default.fileExists(atPath: u.path) {
            if CTFontManagerRegisterFontsForURL(u as CFURL, .process, nil) { return }
        }
    }

    static func serif(_ size: CGFloat, weight: NSFont.Weight = .regular) -> NSFont {
        let name = weight == .regular ? serifName : (weight == .medium ? "SourceSerif4Roman-Medium" : "SourceSerif4Roman-SemiBold")
        return NSFont(name: name, size: size) ?? NSFont(name: serifName, size: size)
            ?? NSFont.systemFont(ofSize: size)
    }

    static func rounded(_ size: CGFloat, _ weight: NSFont.Weight) -> NSFont {
        let base = NSFont.systemFont(ofSize: size, weight: weight)
        if let d = base.fontDescriptor.withDesign(.rounded), let f = NSFont(descriptor: d, size: size) { return f }
        return base
    }

    static func nuclearFont(_ v: NotchVariant) -> NSFont {
        switch v {
        case .island: NSFont.systemFont(ofSize: 24, weight: .bold)
        case .ink: serif(28, weight: .medium)
        case .peek: rounded(24, .bold)
        }
    }

    static func lineSpacing(_ font: NSFont) -> CGFloat { round(font.pointSize * 0.18) }

    static func height(_ text: String, font: NSFont, width: CGFloat) -> CGFloat {
        let p = NSMutableParagraphStyle()
        p.lineSpacing = lineSpacing(font)
        let s = NSAttributedString(string: text, attributes: [.font: font, .paragraphStyle: p])
        let r = s.boundingRect(with: CGSize(width: width, height: 10_000), options: [.usesLineFragmentOrigin, .usesFontLeading])
        return ceil(r.height)
    }
}
