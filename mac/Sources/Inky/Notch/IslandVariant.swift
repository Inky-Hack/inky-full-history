import AppKit
import InkyCore
import SwiftUI

// Island: the Dynamic Island language. Pure black, a crisp continuous-corner shape that springs
// wider and taller out of the notch; Inky lives in the black on the left, his line on the right.

@MainActor
enum IslandLayout: NotchLayout {
    static var lineFont: NSFont { NSFont.systemFont(ofSize: 15, weight: .medium) }

    /// The shape mode: a proud moment with a line is laid out like a line.
    static func shapeMode(_ c: LayoutContext) -> NotchMode {
        c.scene.mode == .proud && c.hasLine ? .line : c.scene.mode
    }

    static func inkySize(_ m: NotchMode) -> CGFloat {
        switch m {
        case .rest: 14
        case .offline: 17
        case .calm, .suspicious, .breakTime, .proud, .listening: 24
        case .line, .awaiting: 46
        case .angry: 54
        case .bargain: 54
        case .report: 60
        case .nuclear: 150
        }
    }

    static func lineWidth(_ c: LayoutContext) -> CGFloat {
        let m = shapeMode(c)
        let spec = NotchShapes.spec(.island, m, notch: c.notch.size, textHeight: 0)
        let s = inkySize(m)
        return spec.width - (26 + s * 0.72 + 18) - 26
    }

    static func targets(_ c: LayoutContext) -> [String: Target] {
        let m = shapeMode(c)
        let mode = c.scene.mode
        let spec = NotchShapes.spec(.island, m, notch: c.notch.size, textHeight: c.textHeight, reportOpen: c.scene.reportOpen)
        let expanded = m.expanded && !(m == .report && !c.scene.reportOpen)
        let grow: SpringSpec = m == .nuclear ? .thud : (expanded ? .morph : .collapse)
        var t: [String: Target] = [
            "w": Target(spec.width, grow), "h": Target(spec.height, grow),
            "r": Target(spec.radius, .snappy), "fl": Target(spec.flare, .snappy),
            "ox": Target(mode == .suspicious ? c.side * 5 : 0, .gentle),
            "shake": Target(0, SpringSpec(response: 0.11, damping: 0.16)),
        ]
        let s = inkySize(expanded ? m : (mode == .report ? .proud : m))
        t["inkyS"] = Target(s, expanded ? .morph : .collapse)
        if mode == .rest {
            t["inkyX"] = Target(c.cx, .collapse); t["inkyY"] = Target(c.nh / 2, .collapse)
            t["inkyA"] = Target(0, .snappy)
        } else if expanded {
            t["inkyX"] = Target(c.cx - spec.width / 2 + 26 + s * 0.36, .morph)
            let below = spec.height - c.nh
            t["inkyY"] = Target(m == .nuclear ? c.nh + below * 0.46 : c.nh * 0.3 + spec.height / 2, .morph)
            t["inkyA"] = Target(1, .snappy)
        } else {
            let wing = (spec.width - c.nw) / 2
            t["inkyX"] = Target(c.cx - c.nw / 2 - wing / 2 + 3, .collapse)
            t["inkyY"] = Target(spec.height / 2 + 1, .collapse)
            t["inkyA"] = Target(1, .snappy, delay: c.prev == .rest ? 0.08 : 0)
        }
        t["content"] = expanded ? Target(1, .soft, delay: c.expanding ? 0.1 : 0.04) : Target(0, .snappy)
        if expanded {
            // content geometry only follows expanded layouts, so a folding card doesn't reflow
            t["cw"] = Target(spec.width, .snappy); t["ch"] = Target(spec.height, .snappy)
        }
        t["wing"] = (!expanded && mode != .rest) ? Target(1, .soft, delay: 0.12) : Target(0, .snappy)
        t["hair"] = Target(c.scene.timerProgress, .gentle)
        t["hairA"] = Target([.calm, .suspicious, .breakTime].contains(mode) ? 1 : 0, .soft)
        t["dim"] = Target(mode == .nuclear ? 0.42 : 0, .soft)
        t["tint"] = Target(mode == .nuclear ? 1 : (mode == .angry ? 0.75 : 0), .soft)
        t["splat"] = Target(mode == .nuclear ? 1 : 0, mode == .nuclear ? .soft : .collapse)
        t["flourish"] = Target(mode == .proud ? 1 : 0, mode == .proud ? SpringSpec(response: 1.1, damping: 1) : .snappy,
                               delay: mode == .proud ? 0.25 : 0)
        t["grey"] = Target(mode == .offline ? 1 : 0, .soft)
        return t
    }

    static func transition(_ c: LayoutContext, bank: inout MotionBank) {
        let m = c.scene.mode
        if c.expanding {
            bank.kick("w", -170)                                    // anticipation: a breath in, then out
            bank.kick("h", -40)
        }
        if m == .angry { bank.kick("shake", 430) }
        if !m.expanded && c.prev.expanded { bank.kick("h", 30) }    // a soft settle as it folds
        if m == .proud { bank.kick("inkyY", -60) }
    }
}

enum Ember { static let color = Color(red: 1, green: 0.33, blue: 0.24) }

struct IslandView: View {
    let f: NotchFrame

    var body: some View {
        let cx = f.cx + f["ox"] + f["shake"] + nuclearShake
        let shape = NotchShape(cx: cx, width: f["w"], height: f["h"], radius: f["r"], flare: f["fl"])
        ZStack(alignment: .topLeading) {
            if f["splat"] > 0.01 {
                Canvas { ctx, _ in
                    let box = CGRect(x: f.cx - f["w"] / 2, y: 0, width: f["w"], height: f["h"])
                    let sp = Splats.make(seed: 7, count: 9, around: box, spread: 70)
                    Splats.draw(sp, age: f.scene.mode == .nuclear ? f.modeAge - 0.28 : 2, fade: Double(f["splat"]), in: &ctx)
                }
            }
            shape.fill(Color.black)
            // anger: an ember of red inside the rim
            if f["tint"] > 0.01 {
                shape.stroke(LinearGradient(colors: [Color(red: 1, green: 0.27, blue: 0.2).opacity(0.0),
                                                     Color(red: 1, green: 0.27, blue: 0.2).opacity(0.85)],
                                            startPoint: .top, endPoint: .bottom), lineWidth: 2.5)
                    .blur(radius: 3)
                    .clipShape(shape)
                    .opacity(Double(f["tint"]))
            }
            hairline(cx: cx)
            ZStack(alignment: .topLeading) {
                ember
                wings(cx: cx)
                expandedContent(cx: cx)
                inky
            }
            .clipShape(shape)
        }
        .frame(width: f.panel.width, height: f.panel.height, alignment: .topLeading)
    }

    // level 3: heat under Inky, and along the bottom edge
    @ViewBuilder private var ember: some View {
        let a = Double(f["tint"]) * (f.scene.mode == .nuclear || f.prevMode == .nuclear ? 1 : 0.5)
        if a > 0.01 {
            RadialGradient(colors: [Ember.color.opacity(0.32), Ember.color.opacity(0)], center: .center, startRadius: 0,
                           endRadius: f["inkyS"] * 0.9)
                .frame(width: f["inkyS"] * 2, height: f["inkyS"] * 2)
                .position(x: f["inkyX"], y: f["inkyY"] + f["inkyS"] * 0.25)
                .opacity(a * (0.85 + 0.15 * sin(f.t * 3.1)))
            LinearGradient(colors: [Ember.color.opacity(0), Ember.color.opacity(0.22)], startPoint: .top, endPoint: .bottom)
                .frame(width: f["w"], height: 70)
                .position(x: f.cx, y: f["h"] - 35)
                .opacity(a)
        }
    }

    private var nuclearShake: CGFloat {
        guard f.scene.mode == .nuclear, !f.reduce else { return 0 }
        return CGFloat(7 * Ease.shake(f.modeAge - 0.3, dur: 0.6, cycles: 3.5))
    }

    private var inky: some View {
        let s = f["inkyS"]
        return InkyCharacterView(emotion: f.emotion, speaking: f.scene.speaking, mouthPhase: f.mouth,
                                 lookAt: CGPoint(x: f.scene.mode == .suspicious ? f.scene.lookX : 0, y: f.scene.lookY),
                                 size: max(s, 1), pose: f.pose, time: f.t, blink: f.blink, reaction: f.reaction,
                                 surface: .onBlack, eyeColor: f["grey"] > 0.5 ? Color(white: 0.5) : .white,
                                 mic: f.scene.mode == .listening ? (f.mic.last ?? 0) : 0)
            .opacity(Double(f["inkyA"]))
            .position(x: f["inkyX"] + f["ox"] + f["shake"] + nuclearShake, y: f["inkyY"])
    }

    // the Pomodoro, as an emerald hairline in the chin under the camera
    @ViewBuilder private func hairline(cx: CGFloat) -> some View {
        if f["hairA"] > 0.01 {
            let span = max(0, f["w"] - 2 * f["r"] - 8)
            let y = f.nh + max(0, f["h"] - f.nh) / 2
            ZStack(alignment: .leading) {
                Capsule().fill(Color.white.opacity(0.10)).frame(width: span, height: 1.5)
                Capsule().fill(InkyPalette.emerald).frame(width: span * Ease.clamp(Double(f["hair"])), height: 1.5)
                    .shadow(color: InkyPalette.emerald.opacity(0.7), radius: 2)
            }
            .frame(width: span, height: 2)
            .position(x: cx, y: y)
            .opacity(Double(f["hairA"]))
        }
    }

    // compact: the right wing (the left holds Inky)
    @ViewBuilder private func wings(cx: CGFloat) -> some View {
        let wing = max(0, (f["w"] - f.nw) / 2)
        let rx = cx + f.nw / 2 + wing / 2 - 3
        let y = (f.nh) / 2 + 1
        let mode = f.scene.mode
        Group {
            switch mode {
            case .calm, .suspicious:
                Text(Clock.minutes(f.scene.secondsLeft))
                    .font(Font(NotchType.rounded(12, .semibold))).monospacedDigit()
                    .foregroundStyle(.white.opacity(0.82))
                    .position(x: rx, y: y)
            case .breakTime:
                HStack(spacing: 3) {
                    Image(systemName: "cup.and.saucer.fill").font(.system(size: 9, weight: .semibold))
                        .foregroundStyle(InkyPalette.emerald)
                    Text(Clock.mss(f.scene.secondsLeft)).font(Font(NotchType.rounded(12, .semibold))).monospacedDigit()
                        .foregroundStyle(.white.opacity(0.86))
                }
                .fixedSize()
                .position(x: rx - 2, y: y)
            case .proud, .report:
                ZStack {
                    DrawnCheck(progress: Double(f["flourish"]) * 1.4)
                        .stroke(InkyPalette.emerald, style: StrokeStyle(lineWidth: 2.4, lineCap: .round, lineJoin: .round))
                        .frame(width: 15, height: 11)
                        .shadow(color: InkyPalette.emerald.opacity(0.6), radius: 3)
                    Sparkle().fill(InkyPalette.emerald)
                        .frame(width: 7, height: 7)
                        .scaleEffect(CGFloat(max(0, sin(f.t * 2.6)) * Ease.clamp(Double(f["flourish"]) * 2 - 1)))
                        .offset(x: 11, y: -7)
                }
                .position(x: rx, y: y)
            case .listening:
                MicWave(levels: f.mic, bars: 13, height: 16)
                    .frame(width: max(10, wing - 22))
                    .position(x: rx, y: y)
            case .offline:
                Image(systemName: "bolt.horizontal.circle")
                    .font(.system(size: 11, weight: .medium))
                    .foregroundStyle(Color(white: 0.5))
                    .position(x: rx, y: y)
            default:
                EmptyView()
            }
        }
        .opacity(Double(f["wing"]))
    }

    // expanded: line, bargain, report, awaiting, nuclear
    @ViewBuilder private func expandedContent(cx: CGFloat) -> some View {
        let a = Double(f["content"])
        if a > 0.005 {
            let kind = f.scene.mode.expanded || (f.scene.mode == .proud && !f.line.isEmpty) ? f.scene.mode : f.prevMode
            let cw = f["cw"], ch = f["ch"]
            let left = cx - cw / 2
            let s = IslandLayout.inkySize(kind == .proud ? .line : kind)
            let x0 = left + 26 + s * 0.72 + 18
            let tw = max(40, cw - (x0 - left) - 26)
            let mid = f.nh + (ch - f.nh) / 2 - 2
            Group {
                switch kind {
                case .bargain:
                    bargain(x0: x0, tw: tw, mid: mid)
                case .report:
                    report(x0: x0, tw: tw, top: f.nh + 10, bottom: ch - 16)
                case .awaiting where f.line.isEmpty:
                    VStack(alignment: .leading, spacing: 4) {
                        Text("What are we working on?").font(.system(size: 17, weight: .semibold)).foregroundStyle(.white)
                        Text("Hold ⌥Space and tell me.").font(.system(size: 12.5)).foregroundStyle(.white.opacity(0.55))
                    }
                    .frame(width: tw, alignment: .leading)
                    .position(x: x0 + tw / 2, y: mid)
                case .nuclear:
                    VStack(alignment: .leading, spacing: 10) {
                        HStack(spacing: 6) {
                            Circle().fill(Ember.color).frame(width: 6, height: 6)
                                .opacity(0.55 + 0.45 * sin(f.t * 5))
                            Text("OFF TASK · LEVEL 3").font(.system(size: 11, weight: .heavy)).tracking(1.3)
                                .foregroundStyle(Ember.color)
                        }
                        WritingText(text: f.line, font: NotchType.nuclearFont(.island), revealed: f.typed, style: .crisp)
                    }
                    .frame(width: tw, alignment: .leading)
                    .position(x: x0 + tw / 2, y: mid)
                default:
                    WritingText(text: f.line, font: IslandLayout.lineFont, revealed: f.typed, style: .crisp,
                                color: .white.opacity(0.94))
                        .frame(width: tw, alignment: .leading)
                        .position(x: x0 + tw / 2, y: mid)
                    if kind == .proud {
                        Sparkle().fill(InkyPalette.emerald).frame(width: 9, height: 9)
                            .scaleEffect(CGFloat(Ease.clamp(Double(f["flourish"]) * 1.5)))
                            .position(x: left + 24 + s * 0.9, y: mid - s * 0.45)
                    }
                }
            }
            .opacity(a)
            .blur(radius: f.reduce ? 0 : CGFloat(1 - a) * 5)
            .scaleEffect(0.94 + 0.06 * CGFloat(a), anchor: .top)
        }
    }

    private func bargain(x0: CGFloat, tw: CGFloat, mid: CGFloat) -> some View {
        let b = f.bargain ?? .init()
        let (title, sub): (String, String) = {
            if b.judging { return ("Inky is thinking…", b.reason.map { "“\($0)”" } ?? "Weighing it up.") }
            if b.step == "guilt" { return ("Five more minutes?", b.reason.map { "“\($0)” didn't convince him." } ?? "Take the deal.") }
            return ("Why are you quitting?", "One good reason and you can go. Silence means you stay.")
        }()
        let ringW: CGFloat = 44
        return HStack(alignment: .center, spacing: 16) {
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.system(size: 17, weight: .semibold)).foregroundStyle(.white)
                Text(sub).font(.system(size: 12.5)).foregroundStyle(.white.opacity(0.58)).lineLimit(2)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            CountdownRing(secondsLeft: f.ringValue, size: ringW)
        }
        .frame(width: tw)
        .position(x: x0 + tw / 2, y: mid)
    }

    private func report(x0: CGFloat, tw: CGFloat, top: CGFloat, bottom: CGFloat) -> some View {
        let r = f.report ?? .init()
        return VStack(alignment: .leading, spacing: 0) {
            HStack {
                Text("SESSION OVER").font(.system(size: 10.5, weight: .semibold)).tracking(0.9)
                    .foregroundStyle(.white.opacity(0.45))
                Spacer()
                HStack(spacing: 3) {
                    Text("Full report")
                    Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold))
                }
                .font(.system(size: 11.5, weight: .medium)).foregroundStyle(InkyPalette.emerald)
            }
            Text(r.task.isEmpty ? "Your session" : r.task)
                .font(.system(size: 17, weight: .semibold)).foregroundStyle(.white)
                .lineLimit(1).padding(.top, 5)
            HStack(alignment: .firstTextBaseline, spacing: 26) {
                stat("\(r.focusMinutes)", "focus min")
                stat("\(r.slips)", r.slips == 1 ? "slip" : "slips")
                stat(r.worstApp ?? "None", "worst app")
            }
            .padding(.top, 12)
            if let q = r.quitReason, !q.isEmpty {
                Text("Left early: “\(q)”").font(.system(size: 12)).foregroundStyle(.white.opacity(0.55))
                    .lineLimit(1).padding(.top, 10)
            }
        }
        .frame(width: tw, alignment: .leading)
        .position(x: x0 + tw / 2, y: (top + bottom) / 2)
    }

    private func stat(_ v: String, _ label: String) -> some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(v).font(Font(NotchType.rounded(24, .semibold))).monospacedDigit().foregroundStyle(.white)
                .lineLimit(1)
            Text(label).font(.system(size: 11, weight: .medium)).foregroundStyle(.white.opacity(0.5))
        }
    }
}
