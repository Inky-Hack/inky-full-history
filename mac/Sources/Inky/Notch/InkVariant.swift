import AppKit
import InkyCore
import SwiftUI

// Ink spill, the signature: the notch is ink. A metaball field (blur, then a steep alpha curve
// that keeps the edge anti-aliased) lets ink bead under the notch, neck and drip into Inky
// hanging from it, and spread into a pool where his line writes itself like wet ink drying.
// Folding pulls it all back up. Level 3: a drop falls, splashes into a puddle and stains.

@MainActor
enum InkLayout: NotchLayout {
    static var lineFont: NSFont { NotchType.serif(17.5) }

    static func shapeMode(_ c: LayoutContext) -> NotchMode {
        c.scene.mode == .proud && c.hasLine ? .line : c.scene.mode
    }

    static func dropSize(_ m: NotchMode) -> CGFloat {
        switch m {
        case .line, .awaiting: 62
        case .angry: 70
        case .bargain: 64
        case .report: 66
        case .nuclear: 120
        default: 20
        }
    }

    /// The landing line for the level-3 fall.
    static func landing(_ nh: CGFloat) -> CGFloat { nh + 262 }

    static func lineWidth(_ c: LayoutContext) -> CGFloat {
        let m = shapeMode(c)
        if m == .nuclear { return 400 }
        let spec = NotchShapes.spec(.ink, m, notch: c.notch.size, textHeight: 0)
        return spec.width - 56
    }

    static func targets(_ c: LayoutContext) -> [String: Target] {
        let m = shapeMode(c)
        let mode = c.scene.mode
        let reportFolded = mode == .report && !c.scene.reportOpen
        let expanded = m.expanded && !reportFolded
        let spec = NotchShapes.spec(.ink, m, notch: c.notch.size, textHeight: c.textHeight, reportOpen: c.scene.reportOpen)
        let grow: SpringSpec = expanded ? SpringSpec(response: 0.62, damping: 0.66) : SpringSpec(response: 0.5, damping: 0.86)
        var t: [String: Target] = [
            "w": Target(spec.width, grow), "h": Target(spec.height, grow),
            "r": Target(spec.radius, .snappy), "fl": Target(spec.flare, .snappy),
            "shake": Target(0, SpringSpec(response: 0.12, damping: 0.2)),
        ]
        // the bead under the notch (compact modes), Inky's eyes in it
        let compact = !expanded && mode != .rest
        let beadR: CGFloat = switch mode {
        case .offline: 12
        case .listening: 12
        case .breakTime: 13
        case .rest: 0
        default: expanded ? 6 : 15
        }
        t["beadR"] = Target(compact ? beadR : (expanded ? 8 : 0), compact ? SpringSpec(response: 0.55, damping: 0.6) : .collapse)
        t["beadX"] = Target(mode == .suspicious ? c.side * (c.nw / 2 - 22) : 0, SpringSpec(response: 0.9, damping: 0.62))
        t["beadY"] = Target(compact ? c.nh + 9 : c.nh - 6, compact ? SpringSpec(response: 0.55, damping: 0.55) : .collapse)
        t["beadW"] = Target(mode == .breakTime ? 60 : 0, .morph)
        t["eyesA"] = Target(compact ? 1 : 0, compact ? Target(1, .soft).spec : .snappy, delay: compact ? 0.18 : 0)

        // Inky, the drop hanging from the pool
        let ds = dropSize(m)
        if expanded && m != .nuclear {
            let left = c.cx - spec.width / 2
            t["dropX"] = Target(left + 58, grow)
            t["dropY"] = Target(spec.height + 10 + ds * 0.5, SpringSpec(response: 0.7, damping: 0.55))
            t["dropS"] = Target(ds, grow)
            t["neck"] = Target(1, .soft)
        } else if m == .nuclear {
            t["dropX"] = Target(c.cx - 150, SpringSpec(response: 0.4, damping: 1))
            t["dropY"] = Target(landing(c.nh) - 62, SpringSpec(response: 0.05, damping: 1), delay: 0.74)
            t["dropS"] = Target(ds, SpringSpec(response: 0.35, damping: 0.7))
            t["neck"] = Target(0, .snappy, delay: 0.3)
        } else {
            t["dropX"] = Target(c.cx, SpringSpec(response: 0.55, damping: 0.85))
            t["dropY"] = Target(c.nh * 0.3, SpringSpec(response: 0.5, damping: 0.85))
            t["dropS"] = Target(8, .collapse)
            t["neck"] = Target(1, .soft)
        }
        t["pud"] = Target(m == .nuclear ? 1 : 0, m == .nuclear ? .thud : SpringSpec(response: 0.55, damping: 0.9),
                          delay: m == .nuclear ? 0.72 : 0)
        t["splat"] = Target(m == .nuclear ? 1 : 0, m == .nuclear ? .soft : SpringSpec(response: 0.6, damping: 1))
        t["dim"] = Target(m == .nuclear ? 0.42 : 0, .soft, delay: m == .nuclear ? 0.5 : 0)
        t["content"] = expanded ? Target(1, .soft, delay: m == .nuclear ? 1.0 : (c.expanding ? 0.22 : 0.05)) : Target(0, .snappy)
        if expanded {
            t["cw"] = Target(spec.width, .snappy); t["ch"] = Target(spec.height, .snappy)
        }
        t["drip"] = Target(expanded && m != .nuclear ? 1 : 0, expanded ? SpringSpec(response: 1.6, damping: 0.7) : .collapse,
                           delay: expanded ? 0.5 : 0)
        t["hair"] = Target(c.scene.timerProgress, .gentle)
        t["hairA"] = Target([.calm, .suspicious].contains(mode) ? 1 : 0, .soft)
        t["wave"] = Target(mode == .listening ? 1 : 0, .soft)
        t["flourish"] = Target(mode == .proud ? 1 : 0, mode == .proud ? SpringSpec(response: 1.2, damping: 1) : .snappy,
                               delay: mode == .proud ? 0.3 : 0)
        t["grey"] = Target(mode == .offline ? 1 : 0, .soft)
        return t
    }

    static func transition(_ c: LayoutContext, bank: inout MotionBank) {
        let m = c.scene.mode
        if c.expanding && m != .nuclear {
            bank.kick("beadY", 120)                                 // the bead swells and drops first
            bank.kick("h", -60)
        }
        if m == .angry { bank.kick("shake", 420) }
        if m == .nuclear { bank.jump("dropY", to: c.nh + 30) }
        if m == .proud && !c.hasLine { bank.kick("beadY", -90) }
        if !m.expanded && c.prev.expanded { bank.kick("beadY", -40) }
    }
}

struct InkView: View {
    let f: NotchFrame

    // the level-3 fall: hang, let go, fall with gravity, land
    private var fall: (y: CGFloat, landed: Double)? {
        guard f.scene.mode == .nuclear else { return nil }
        let a = f.modeAge
        let hang = f.nh + 40, land = InkLayout.landing(f.nh) - 62
        if a < 0.34 { return (hang + CGFloat(Ease.outCubic(a / 0.34)) * 8, -1) }
        if a < 0.74 {
            let x = (a - 0.34) / 0.4
            return (hang + 8 + CGFloat(x * x) * (land - hang - 8), -1)
        }
        return (f["dropY"], a - 0.74)
    }

    private var dropPos: CGPoint {
        if let fl = fall { return CGPoint(x: f["dropX"], y: fl.y) }
        return CGPoint(x: f["dropX"], y: f["dropY"])
    }

    var body: some View {
        let shake = f["shake"]
        ZStack(alignment: .topLeading) {
            if f["splat"] > 0.01 {
                Canvas { ctx, _ in
                    let land = InkLayout.landing(f.nh)
                    let box = CGRect(x: f.cx - 270, y: land - 70, width: 540, height: 190)
                    let sp = Splats.make(seed: 11, count: 10, around: box, spread: 60)
                    let age = f.scene.mode == .nuclear ? f.modeAge - 0.78 : 3
                    Splats.draw(sp, age: age, fade: Double(f["splat"]), in: &ctx, gloss: false)
                }
            }
            Canvas { ctx, size in
                drawInk(&ctx, size: size)
            }
            .offset(x: shake)
            overlays.offset(x: shake)
        }
        .frame(width: f.panel.width, height: f.panel.height, alignment: .topLeading)
    }

    // MARK: the ink field

    private func drawInk(_ ctx: inout GraphicsContext, size: CGSize) {
        var m = ColorMatrix()
        m.r1 = 0; m.g2 = 0; m.b3 = 0
        m.a4 = 15; m.a5 = -7
        ctx.addFilter(.colorMatrix(m))
        ctx.addFilter(.blur(radius: 6.5))
        let black = GraphicsContext.Shading.color(.black)
        let cx = f.cx, nh = f.nh, w = f["w"], h = f["h"]
        ctx.drawLayer { l in
            // the notch itself, and the pool that spills out of it
            l.fill(Path(CGRect(x: cx - f.nw / 2, y: -40, width: f.nw, height: nh + 40)), with: black)
            l.fill(NotchShape(cx: cx, width: w, height: h, radius: f["r"], flare: f["fl"], top: -12).path(in: .zero), with: black)
            // a living lower edge: soft bulges that breathe, so the pool reads as poured, not cut
            if h > nh + 24 && w > f.nw + 40 {
                let left = cx - w / 2
                let amp = Ease.clamp(Double(h - nh - 24) / 30)
                for (k, fx) in [0.16, 0.38, 0.6, 0.82].enumerated() {
                    let r = CGFloat(16 + 6 * Ease.hash(k * 17 + 1)) * CGFloat(amp)
                    let wob = CGFloat(sin(f.t * 0.9 + Double(k) * 1.7)) * 2.2
                    l.fill(Path(ellipseIn: CGRect(x: left + w * fx - r * 1.4, y: h - r * 1.05 + wob, width: r * 2.8,
                                                  height: r * 1.6)), with: black)
                }
            }

            // drips along the pool's lower edge
            let drip = Double(f["drip"])
            if drip > 0.01 && h > nh + 20 {
                let left = cx - w / 2
                for (k, fx) in [0.64, 0.86, 0.34].enumerated() {
                    let ph = f.t * 0.6 + Double(k) * 2.1
                    let grow = CGFloat(drip) * CGFloat(0.75 + 0.25 * sin(ph))
                    let r = (k == 2 ? 4.5 : 6.5) * grow
                    let x = left + w * fx
                    l.fill(Path(ellipseIn: CGRect(x: x - r, y: h - 2 + 5 * grow - r, width: 2 * r, height: 2 * r * 1.15)), with: black)
                }
            }

            // the bead under the notch (compact)
            let br = f["beadR"]
            if br > 0.5 {
                let bx = cx + f["beadX"], by = f["beadY"], bw = f["beadW"]
                l.fill(Path(roundedRect: CGRect(x: bx - br - bw / 2, y: by - br, width: 2 * br + bw, height: 2 * br),
                            cornerRadius: br), with: black)
                l.fill(Path(CGRect(x: bx - br * 0.6 - bw / 2, y: nh - 4, width: br * 1.2 + bw, height: max(0, by - nh + 4))), with: black)
            }

            // listening: a liquid waveform hanging from the lip
            let wave = Double(f["wave"])
            if wave > 0.01 {
                // drops hang off the lip either side of the eyes, longer as the voice gets louder
                for i in 0..<10 {
                    let side: CGFloat = i < 5 ? -1 : 1
                    let j = i % 5
                    let lv = f.mic[max(0, f.mic.count - 1 - j * 3)]
                    let len = CGFloat(wave) * (4 + CGFloat(lv) * 22 * CGFloat(0.65 + 0.35 * sin(Double(i) * 2.3)))
                    let x = cx + side * (30 + CGFloat(j) * 13)
                    let r: CGFloat = 4.2
                    l.fill(Path(roundedRect: CGRect(x: x - r, y: nh - 2, width: 2 * r, height: len + 2 * r), cornerRadius: r),
                           with: black)
                }
            }

            // Inky: neck, then the drop body (pose applied), all one liquid
            let ds = f["dropS"]
            if ds > 9 {
                let p = dropPos
                let neck = Double(f["neck"])
                let top = p.y - ds / 2
                let attach = min(h, top)
                if neck > 0.02 && top > attach - 1 {
                    let len = max(0, top - attach + 8)
                    let steps = max(2, Int(len / 5))
                    for i in 0...steps {
                        let k = CGFloat(i) / CGFloat(steps)
                        let pinch = 1 - 0.55 * sin(k * .pi)
                        let r = (3.5 + 3.5 * pinch) * CGFloat(neck)
                        let y = attach - 6 + len * k
                        l.fill(Path(ellipseIn: CGRect(x: p.x - r, y: y - r, width: 2 * r, height: 2 * r)), with: black)
                    }
                }
                l.fill(dropPath(at: p, size: ds), with: black)
            }

            // level 3: the puddle he lands in
            let pud = f["pud"]
            if pud > 0.01 {
                let land = InkLayout.landing(nh)
                let pw = 560 * pud, ph = 176 * pud
                // it spreads out from where he hit, then settles centred under the notch
                let mid = f["dropX"] + (cx - f["dropX"]) * min(1, max(0, pud))
                let rect = CGRect(x: mid - pw / 2, y: land - ph * 0.36, width: pw, height: ph)
                l.fill(Path(roundedRect: rect, cornerRadius: min(70, ph / 2), style: .continuous), with: black)
                for k in 0..<13 {
                    let a = Double(k) / 13 * 2 * .pi + 0.4
                    let rr = (12 + 16 * (Ease.hash(k * 13) + 1)) * pud
                    let x = rect.midX + cos(a) * (rect.width / 2 - rr * 0.6)
                    let y = rect.midY + sin(a) * (rect.height / 2 - rr * 0.5)
                    l.fill(Path(ellipseIn: CGRect(x: x - rr, y: y - rr, width: 2 * rr, height: 2 * rr)), with: black)
                }
                // the splash ring, flung out on impact
                if let fl = fall, fl.landed >= 0 {
                    let s = fl.landed
                    if s < 0.9 {
                        for k in 0..<12 {
                            let a = Double(k) / 12 * 2 * .pi + Ease.hash(k) * 0.3
                            let d = CGFloat(Ease.outCubic(s / 0.6)) * (150 + 60 * CGFloat(Ease.hash(k * 3)))
                            let rr = CGFloat(max(0, 1 - s / 0.9)) * (5 + 4 * CGFloat(Ease.hash(k * 5) + 1))
                            let x = f["dropX"] + cos(a) * d, y = land + sin(a) * d * 0.45 - CGFloat(sin(min(1, s / 0.5) * .pi)) * 30
                            l.fill(Path(ellipseIn: CGRect(x: x - rr, y: y - rr, width: 2 * rr, height: 2 * rr)), with: black)
                        }
                    }
                }
            }
        }
    }

    /// Inky's drop with the pose's squash, lean and offset, about the bottom centre.
    private func dropPath(at p: CGPoint, size ds: CGFloat) -> Path {
        let s = ds / 224
        var sx = f.pose.sx, sy = f.pose.sy
        if let fl = fall {
            if fl.landed < 0 && f.modeAge > 0.34 { sx *= 0.9; sy *= 1.14 }        // stretched as he falls
            else if fl.landed >= 0 && fl.landed < 0.5 {
                let k = sin(min(1, fl.landed / 0.5) * .pi) * (1 - fl.landed)
                sx *= 1 + 0.3 * k; sy *= 1 - 0.26 * k
            }
        }
        let tr = CGAffineTransform(translationX: p.x, y: p.y)
            .scaledBy(x: s, y: s)
            .translatedBy(x: 0, y: 112)
            .translatedBy(x: f.pose.lx, y: f.pose.ly)
            .rotated(by: f.pose.lean * .pi / 180)
            .scaledBy(x: sx, y: sy)
            .translatedBy(x: -100, y: -230)
        return InkyPaths.drop.applying(tr)
    }

    // MARK: eyes, gloss, words

    @ViewBuilder private var overlays: some View {
        let ds = f["dropS"]
        let grey = f["grey"] > 0.5
        // compact: eyes in the bead
        if f["eyesA"] > 0.01 && f["beadR"] > 4 {
            let es: CGFloat = 54
            let bx = f.cx + f["beadX"] - f["beadW"] / 2 + (f["beadW"] > 2 ? 2 : 0)
            InkyCharacterView(emotion: f.emotion, speaking: false, mouthPhase: .closed,
                              lookAt: CGPoint(x: f.scene.mode == .suspicious ? f.scene.lookX : 0, y: f.scene.lookY),
                              size: es, pose: f.pose, time: f.t, blink: f.blink, framing: .eyes, surface: .onScreen,
                              eyeColor: grey ? Color(white: 0.45) : .white, bodyColor: .black)
                .opacity(Double(f["eyesA"]))
                .position(x: bx, y: f["beadY"] + 1 - 42 * es / 224 - 1)
            if f.scene.mode == .breakTime || f["beadW"] > 2 {
                Text(Clock.mss(f.scene.secondsLeft))
                    .font(Font(NotchType.rounded(10.5, .semibold))).monospacedDigit()
                    .foregroundStyle(.white.opacity(0.9))
                    .fixedSize()
                    .position(x: f.cx + f["beadX"] + f["beadW"] / 2 - 2, y: f["beadY"] + 1)
                    .opacity(Double(Ease.clamp(Double(f["beadW"]) / 30)))
            }
        }
        // the timer: an emerald hairline in the lip
        if f["hairA"] > 0.01 {
            let span = f.nw - 26
            ZStack(alignment: .leading) {
                Capsule().fill(Color.white.opacity(0.12)).frame(width: span, height: 1.2)
                Capsule().fill(InkyPalette.emerald).frame(width: span * Ease.clamp(Double(f["hair"])), height: 1.2)
            }
            .frame(width: span)
            .position(x: f.cx, y: f.nh + 2.2)
            .opacity(Double(f["hairA"]))
        }
        // proud: an emerald swash he writes under himself
        if f["flourish"] > 0.01 && f.line.isEmpty {
            Swash(progress: Double(f["flourish"]))
                .stroke(InkyPalette.emerald, style: StrokeStyle(lineWidth: 2.2, lineCap: .round))
                .frame(width: 70, height: 14)
                .position(x: f.cx, y: f.nh + 27)
            Sparkle().fill(InkyPalette.emerald).frame(width: 8, height: 8)
                .scaleEffect(CGFloat(max(0, sin(f.t * 2.4))) * CGFloat(Ease.clamp(Double(f["flourish"]) * 2 - 1)))
                .position(x: f.cx + 30, y: f.nh + 6)
        }
        // expanded: Inky's eyes and gloss on the drop
        if ds > 24 {
            let p = dropPos
            let gloss = Ease.clamp(Double(ds - 24) / 20)
            Ellipse().fill(Color.white.opacity(0.13))
                .frame(width: ds * 0.15, height: ds * 0.3)
                .rotationEffect(.degrees(18))
                .blur(radius: ds * 0.035)
                .position(x: p.x - ds * 0.18, y: p.y + ds * 0.02)
                .opacity(gloss)
            InkyCharacterView(emotion: f.emotion, speaking: f.scene.speaking, mouthPhase: f.mouth, lookAt: .zero,
                              size: ds, pose: f.pose, time: f.t, blink: f.blink, reaction: nil, framing: .eyes,
                              surface: .onScreen, eyeColor: grey ? Color(white: 0.45) : .white, bodyColor: .black)
                .opacity(gloss)
                .position(x: p.x, y: p.y)
        }
        content
    }

    @ViewBuilder private var content: some View {
        let a = Double(f["content"])
        if a > 0.005 {
            let kind = f.scene.mode.expanded || (f.scene.mode == .proud && !f.line.isEmpty) ? f.scene.mode : f.prevMode
            let cw = f["cw"], ch = f["ch"]
            let left = f.cx - cw / 2
            let x0 = left + 28, tw = cw - 56
            let mid = f.nh + (ch - f.nh) / 2 - 1
            let paper = Color(red: 0.97, green: 0.95, blue: 0.91)
            Group {
                switch kind {
                case .nuclear:
                    let land = InkLayout.landing(f.nh)
                    WritingText(text: f.line, font: NotchType.nuclearFont(.ink), revealed: f.typed, style: .ink, color: paper)
                        .frame(width: 330, alignment: .leading)
                        .position(x: f.cx + 95, y: land + 22)
                case .bargain:
                    let b = f.bargain ?? .init()
                    let (title, sub): (String, String) = b.judging ? ("Hmm.", b.reason.map { "“\($0)”" } ?? "Weighing it up.")
                        : b.step == "guilt" ? ("Five more minutes?", b.reason.map { "“\($0)” didn't convince him." } ?? "Take the deal.")
                        : ("Why are you quitting?", "One good reason and you can go. Silence means you stay.")
                    HStack(spacing: 16) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(title).font(Font(NotchType.serif(21, weight: .medium))).foregroundStyle(paper)
                            Text(sub).font(.system(size: 12.5)).foregroundStyle(.white.opacity(0.56))
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        CountdownRing(secondsLeft: f.ringValue, size: 44)
                    }
                    .frame(width: tw - 70)
                    .position(x: x0 + 70 + (tw - 70) / 2, y: mid)
                case .report:
                    InkReport(r: f.report ?? .init(), paper: paper)
                        .frame(width: tw - 76, alignment: .leading)
                        .position(x: x0 + 76 + (tw - 76) / 2, y: mid + 2)
                case .awaiting where f.line.isEmpty:
                    VStack(alignment: .leading, spacing: 3) {
                        Text("What are we working on?").font(Font(NotchType.serif(21, weight: .medium))).foregroundStyle(paper)
                        Text("Hold ⌥Space and tell me.").font(.system(size: 12.5)).foregroundStyle(.white.opacity(0.55))
                    }
                    .frame(width: tw - 70, alignment: .leading)
                    .position(x: x0 + 70 + (tw - 70) / 2, y: mid)
                default:
                    let indent: CGFloat = 70
                    WritingText(text: f.line, font: InkLayout.lineFont, revealed: f.typed, style: .ink, color: paper)
                        .frame(width: tw - indent, alignment: .leading)
                        .position(x: x0 + indent + (tw - indent) / 2, y: mid)
                    if kind == .proud {
                        Swash(progress: Double(f["flourish"]) * 1.2)
                            .stroke(InkyPalette.emerald, style: StrokeStyle(lineWidth: 2, lineCap: .round))
                            .frame(width: 90, height: 12)
                            .position(x: x0 + indent + 45,
                                      y: mid + NotchType.height(f.line, font: InkLayout.lineFont, width: tw - indent) / 2 + 9)
                    }
                }
            }
            .opacity(a)
        }
    }
}

/// The report, set in the serif.
private struct InkReport: View {
    let r: StateSnapshot.Report
    let paper: Color
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .firstTextBaseline) {
                Text(r.task.isEmpty ? "Your session" : r.task).font(Font(NotchType.serif(20, weight: .medium)))
                    .foregroundStyle(paper).lineLimit(1)
                Spacer()
                HStack(spacing: 3) { Text("Full report"); Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold)) }
                    .font(.system(size: 11.5, weight: .medium)).foregroundStyle(InkyPalette.emerald)
            }
            HStack(alignment: .firstTextBaseline, spacing: 28) {
                stat("\(r.focusMinutes)", "focus minutes")
                stat("\(r.slips)", r.slips == 1 ? "slip" : "slips")
                stat(r.worstApp ?? "None", "worst app")
            }
            .padding(.top, 12)
            if let q = r.quitReason, !q.isEmpty {
                Text("Left early: “\(q)”").font(Font(NotchType.serif(13))).italic().foregroundStyle(.white.opacity(0.55))
                    .lineLimit(1).padding(.top, 10)
            }
        }
    }
    func stat(_ v: String, _ l: String) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(v).font(Font(NotchType.serif(28, weight: .medium))).foregroundStyle(paper).lineLimit(1)
            Text(l).font(.system(size: 11, weight: .medium)).foregroundStyle(.white.opacity(0.5))
        }
    }
}

/// A calligraphic underline, drawn in over `progress`.
struct Swash: Shape {
    var progress: Double
    func path(in r: CGRect) -> Path {
        var p = Path()
        p.move(to: CGPoint(x: r.minX, y: r.midY + r.height * 0.2))
        p.addCurve(to: CGPoint(x: r.maxX, y: r.midY - r.height * 0.1),
                   control1: CGPoint(x: r.minX + r.width * 0.35, y: r.maxY + r.height * 0.3),
                   control2: CGPoint(x: r.minX + r.width * 0.6, y: r.minY - r.height * 0.4))
        p.addQuadCurve(to: CGPoint(x: r.maxX - r.width * 0.12, y: r.midY + r.height * 0.15),
                       control: CGPoint(x: r.maxX + r.width * 0.04, y: r.midY + r.height * 0.2))
        return p.trimmedPath(from: 0, to: Ease.clamp(progress))
    }
}
