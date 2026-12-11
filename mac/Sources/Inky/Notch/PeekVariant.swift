import AppKit
import InkyCore
import SwiftUI

// Peek: Inky lives behind the notch. Calm, his eyes show under its edge; suspicious, he peeks
// round its side toward the window; a slip, he slides out along the menu bar and his line
// unfolds beside him; level 3, he drops down below onto a big card.

@MainActor
enum PeekLayout: NotchLayout {
    static var lineFont: NSFont { NotchType.rounded(15, .semibold) }

    static func shapeMode(_ c: LayoutContext) -> NotchMode {
        c.scene.mode == .proud && c.hasLine ? .line : c.scene.mode
    }

    static func lineWidth(_ c: LayoutContext) -> CGFloat {
        let m = shapeMode(c)
        if m == .nuclear { return 330 }
        let spec = NotchShapes.spec(.peek, m, notch: c.notch.size, textHeight: 0)
        return spec.width - 48 - 22
    }

    static func targets(_ c: LayoutContext) -> [String: Target] {
        let m = shapeMode(c)
        let mode = c.scene.mode
        let folded = mode == .report && !c.scene.reportOpen
        let expanded = m.expanded && !folded
        let spec = NotchShapes.spec(.peek, m, notch: c.notch.size, textHeight: c.textHeight, reportOpen: c.scene.reportOpen)
        let side = c.side
        let cx = c.cx, nh = c.nh, nw = c.nw
        let slide = SpringSpec(response: 0.55, damping: 0.68)
        var t: [String: Target] = [
            "shake": Target(0, SpringSpec(response: 0.11, damping: 0.18)),
        ]
        var ix = cx, iy = nh * 0.45, iS: CGFloat = 28
        var card = CGRect(x: cx, y: nh, width: 0, height: 0)
        var iSpec = slide
        switch m {
        case .rest:
            ix = cx; iy = nh * 0.42; iS = 26; iSpec = .collapse
        case .calm, .offline, .breakTime, .listening:
            iS = 40; ix = cx; iy = nh - 4
        case .suspicious:
            iS = 34; ix = cx + side * (nw / 2 + 3); iy = nh * 0.5 + 1; iSpec = SpringSpec(response: 0.85, damping: 0.72)
        case .proud:
            iS = 40; ix = cx; iy = nh + 10
        case .line, .awaiting, .angry:
            iS = m == .angry ? 54 : 46
            ix = cx + side * (nw / 2 + 32 + (m == .angry ? 4 : 0)); iy = iS * 0.55 + 4
            let x0 = side > 0 ? ix - 6 : ix + 6 - spec.width
            card = CGRect(x: x0, y: 10, width: spec.width, height: spec.height)
        case .bargain:
            iS = 46; ix = cx; iy = nh + 18
            card = CGRect(x: cx - spec.width / 2, y: nh + 34, width: spec.width, height: spec.height)
        case .report:
            if expanded {
                card = CGRect(x: cx - spec.width / 2, y: nh + 22, width: spec.width, height: spec.height)
                iS = 52; ix = card.minX + 46; iy = card.minY + 6
            } else { iS = 40; ix = cx; iy = nh + 10 }
        case .nuclear:
            card = CGRect(x: cx - spec.width / 2, y: nh + 86, width: spec.width, height: spec.height)
            iS = 124; ix = card.minX + 88; iy = card.minY + 58; iSpec = .thud
        }
        t["ix"] = Target(ix, iSpec)
        t["iy"] = Target(iy, iSpec)
        t["iS"] = Target(iS, slide)
        if expanded {
            t["cardX"] = Target(card.minX, .morph)
            t["cardY"] = Target(card.minY, m == .nuclear ? .thud : .morph, delay: m == .nuclear ? 0.18 : 0)
            t["cardH"] = Target(card.height, .morph)
            t["cardW"] = Target(card.width, SpringSpec(response: 0.55, damping: 0.78), delay: c.expanding ? 0.12 : 0)
            t["cardR"] = Target(NotchShapes.spec(.peek, m, notch: c.notch.size).radius, .snappy)
            t["side"] = Target(side, .snappy)
            t["cardWT"] = Target(card.width, SpringSpec(response: 0.05, damping: 1))
        } else {
            t["cardW"] = Target(0, .collapse)
            t["cardH"] = Target(card.height, .collapse)
        }
        t["content"] = expanded ? Target(1, .soft, delay: c.expanding ? 0.3 : 0.05) : Target(0, .snappy)
        t["tabR"] = Target(mode == .breakTime ? 66 : (mode == .listening ? 92 : 0), .morph)
        t["tabL"] = Target(mode == .listening ? 30 : 0, .morph)
        t["hair"] = Target(c.scene.timerProgress, .gentle)
        t["hairA"] = Target([.calm, .suspicious].contains(mode) ? 1 : 0, .soft)
        t["dim"] = Target(m == .nuclear ? 0.42 : 0, .soft)
        t["splat"] = Target(m == .nuclear ? 1 : 0, m == .nuclear ? .soft : .collapse)
        t["flourish"] = Target(mode == .proud ? 1 : 0, mode == .proud ? SpringSpec(response: 1.1, damping: 1) : .snappy,
                               delay: mode == .proud ? 0.25 : 0)
        t["grey"] = Target(mode == .offline ? 1 : 0, .soft)
        t["inkyA"] = Target(1, .snappy)
        return t
    }

    static func transition(_ c: LayoutContext, bank: inout MotionBank) {
        let m = c.scene.mode
        if m == .angry { bank.kick("shake", 460) }
        if m == .nuclear { bank.kick("iy", -500) }                 // a hop up before the drop
        if m == .proud || (m == .calm && c.prev == .rest) { bank.kick("iy", m == .proud ? -160 : 40) }
        if m == .suspicious { bank.kick("iy", -30) }
    }
}

struct PeekView: View {
    let f: NotchFrame

    var body: some View {
        let shake = f["shake"] + nuclearShake
        let side = f["side"] < 0 ? -1.0 : 1.0
        ZStack(alignment: .topLeading) {
            if f["splat"] > 0.01 {
                Canvas { ctx, _ in
                    let box = CGRect(x: f["cardX"], y: f["cardY"], width: max(f["cardW"], 200), height: f["cardH"])
                    Splats.draw(Splats.make(seed: 23, count: 9, around: box, spread: 64),
                                age: f.scene.mode == .nuclear ? f.modeAge - 0.45 : 3, fade: Double(f["splat"]), in: &ctx,
                                gloss: false)
                }
            }
            // the tabs that grow out of the notch's sides (break clock, listening)
            if f["tabR"] > 0.5 || f["tabL"] > 0.5 {
                let w = f.nw + f["tabR"] + f["tabL"]
                NotchShape(cx: f.cx + (f["tabR"] - f["tabL"]) / 2, width: w, height: f.nh, radius: 10, flare: 5)
                    .fill(Color.black)
                tabContent
            }
            card(side: side).offset(x: shake)
            // Inky, then the notch over him: he is behind it
            InkyCharacterView(emotion: f.emotion, speaking: f.scene.speaking, mouthPhase: f.mouth,
                              lookAt: CGPoint(x: look, y: f.scene.lookY), size: max(1, f["iS"]), pose: f.pose, time: f.t,
                              blink: f.blink, reaction: f.reaction, surface: .onBlack,
                              eyeColor: f["grey"] > 0.5 ? Color(white: 0.5) : .white)
                .position(x: f["ix"] + shake, y: f["iy"])
            NotchShape(cx: f.cx, width: f.nw, height: f.nh, radius: NotchShapes.restRadius, flare: 0).fill(Color.black)
            hairline
            flourish
        }
        .frame(width: f.panel.width, height: f.panel.height, alignment: .topLeading)
    }

    private var look: CGFloat {
        switch f.scene.mode {
        case .suspicious: f.scene.lookX < -0.15 ? -1 : 1
        case .calm: 0
        default: 0
        }
    }

    private var nuclearShake: CGFloat {
        guard f.scene.mode == .nuclear, !f.reduce else { return 0 }
        return CGFloat(6 * Ease.shake(f.modeAge - 0.42, dur: 0.55, cycles: 3.2))
    }

    @ViewBuilder private var tabContent: some View {
        let y = f.nh / 2 + 0.5
        if f["tabR"] > 30 {
            let x = f.cx + f.nw / 2 + f["tabR"] / 2 - 2
            Group {
                if f.scene.mode == .listening || f.prevMode == .listening && f.scene.mode != .breakTime {
                    MicWave(levels: f.mic, bars: 12, height: 15).frame(width: f["tabR"] - 26)
                } else {
                    HStack(spacing: 3) {
                        Image(systemName: "cup.and.saucer.fill").font(.system(size: 9, weight: .semibold))
                            .foregroundStyle(InkyPalette.emerald)
                        Text(Clock.mss(f.scene.secondsLeft)).font(Font(NotchType.rounded(12, .semibold))).monospacedDigit()
                            .foregroundStyle(.white.opacity(0.88))
                    }
                    .fixedSize()
                }
            }
            .position(x: x, y: y)
            .opacity(Double(Ease.clamp(Double(f["tabR"] - 30) / 30)))
        }
    }

    @ViewBuilder private var hairline: some View {
        if f["hairA"] > 0.01 {
            let span = f.nw - 24
            ZStack(alignment: .leading) {
                Capsule().fill(Color.white.opacity(0.14)).frame(width: span, height: 1.5)
                Capsule().fill(InkyPalette.emerald).frame(width: span * Ease.clamp(Double(f["hair"])), height: 1.5)
                    .shadow(color: InkyPalette.emerald.opacity(0.6), radius: 2)
            }
            .frame(width: span)
            .position(x: f.cx, y: f.nh - 3)
            .opacity(Double(f["hairA"]))
        }
    }

    @ViewBuilder private var flourish: some View {
        if f["flourish"] > 0.01 && f.line.isEmpty {
            let p = Double(f["flourish"])
            Circle().trim(from: 0.08, to: 0.08 + 0.62 * Ease.clamp(p))
                .stroke(InkyPalette.emerald, style: StrokeStyle(lineWidth: 2, lineCap: .round))
                .frame(width: 58, height: 58)
                .rotationEffect(.degrees(-20))
                .position(x: f["ix"], y: f["iy"] + 4)
            Sparkle().fill(InkyPalette.emerald).frame(width: 9, height: 9)
                .scaleEffect(CGFloat(max(0, sin(f.t * 2.5))) * CGFloat(Ease.clamp(p * 2 - 1)))
                .position(x: f["ix"] + 30, y: f["iy"] - 10)
        }
    }

    @ViewBuilder private func card(side: Double) -> some View {
        let w = f["cardW"], h = f["cardH"]
        if w > 2 && h > 2 {
            let kind = f.scene.mode.expanded || (f.scene.mode == .proud && !f.line.isEmpty) ? f.scene.mode : f.prevMode
            let fullW = max(w, 1)
            // unfolds from Inky's side
            let x = f["cardX"]
            let r = min(f["cardR"], h / 2)
            ZStack(alignment: .topLeading) {
                Squircle(radius: r).fill(Color.black)
                    .shadow(color: .black.opacity(0.4), radius: 18, y: 10)
                Squircle(radius: r)
                    .stroke(LinearGradient(colors: [.white.opacity(0.16), .white.opacity(0.02)], startPoint: .top,
                                           endPoint: .bottom), lineWidth: 0.75)
                if kind == .nuclear || kind == .angry {
                    Squircle(radius: r).stroke(Color(red: 1, green: 0.3, blue: 0.22).opacity(kind == .nuclear ? 0.55 : 0.35),
                                               lineWidth: 1.2).blur(radius: 2)
                }
                cardContent(kind: kind, side: side)
                    .frame(width: max(fullW, 1), height: h, alignment: .topLeading)
                    .opacity(Double(f["content"]))
            }
            .frame(width: fullW, height: h)
            .clipShape(Squircle(radius: r))
            .position(x: side < 0 && !(kind == .bargain || kind == .report || kind == .nuclear)
                      ? f["cardX"] + f["cardWT"] - fullW / 2 : x + fullW / 2,
                      y: f["cardY"] + h / 2)
        }
    }

    @ViewBuilder private func cardContent(kind: NotchMode, side: Double) -> some View {
        let w = f["cardWT"] > 0 ? f["cardWT"] : f["cardW"]
        let h = f["cardH"]
        switch kind {
        case .bargain:
            let b = f.bargain ?? .init()
            let (title, sub): (String, String) = b.judging ? ("Hmm. Thinking…", b.reason.map { "“\($0)”" } ?? "")
                : b.step == "guilt" ? ("Five more minutes?", b.reason.map { "“\($0)” didn't convince him." } ?? "")
                : ("Why are you quitting?", "One good reason and you can go. Silence means you stay.")
            HStack(spacing: 14) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(Font(NotchType.rounded(18, .bold))).foregroundStyle(.white)
                    Text(sub).font(.system(size: 12.5)).foregroundStyle(.white.opacity(0.58)).lineLimit(2)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                CountdownRing(secondsLeft: f.ringValue, size: 44)
            }
            .padding(.horizontal, 22).padding(.top, 26)
            .frame(width: w, height: h, alignment: .topLeading)
        case .report:
            let r = f.report ?? .init()
            VStack(alignment: .leading, spacing: 0) {
                HStack {
                    Text("SESSION OVER").font(.system(size: 10.5, weight: .semibold)).tracking(0.9).foregroundStyle(.white.opacity(0.45))
                    Spacer()
                    HStack(spacing: 3) { Text("Full report"); Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold)) }
                        .font(.system(size: 11.5, weight: .medium)).foregroundStyle(InkyPalette.emerald)
                }
                Text(r.task.isEmpty ? "Your session" : r.task).font(Font(NotchType.rounded(19, .bold))).foregroundStyle(.white)
                    .padding(.top, 4)
                HStack(alignment: .firstTextBaseline, spacing: 26) {
                    stat("\(r.focusMinutes)", "focus min"); stat("\(r.slips)", r.slips == 1 ? "slip" : "slips")
                    stat(r.worstApp ?? "None", "worst app")
                }
                .padding(.top, 12)
                if let q = r.quitReason, !q.isEmpty {
                    Text("Left early: “\(q)”").font(.system(size: 12)).foregroundStyle(.white.opacity(0.55)).padding(.top, 10)
                }
            }
            .padding(.leading, 96).padding(.trailing, 22).padding(.top, 20)
            .frame(width: w, height: h, alignment: .topLeading)
        case .nuclear:
            VStack(alignment: .leading, spacing: 8) {
                Text("LEVEL 3").font(.system(size: 11, weight: .heavy)).tracking(1.4)
                    .foregroundStyle(Color(red: 1, green: 0.36, blue: 0.3))
                WritingText(text: f.line, font: NotchType.nuclearFont(.peek), revealed: f.typed, style: .crisp)
            }
            .padding(.leading, 176).padding(.trailing, 28)
            .frame(width: w, height: h, alignment: .leading)
        case .awaiting where f.line.isEmpty:
            VStack(alignment: .leading, spacing: 3) {
                Text("What are we working on?").font(Font(NotchType.rounded(16, .bold))).foregroundStyle(.white)
                Text("Hold ⌥Space and tell me.").font(.system(size: 12)).foregroundStyle(.white.opacity(0.55))
            }
            .padding(.leading, side > 0 ? 48 : 22).padding(.trailing, side > 0 ? 22 : 48)
            .frame(width: w, height: h, alignment: .leading)
        default:
            WritingText(text: f.line, font: PeekLayout.lineFont, revealed: f.typed, style: .crisp, color: .white.opacity(0.95))
                .padding(.leading, side > 0 ? 48 : 22).padding(.trailing, side > 0 ? 22 : 48)
                .frame(width: w, height: h, alignment: .leading)
        }
    }

    private func stat(_ v: String, _ l: String) -> some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(v).font(Font(NotchType.rounded(24, .bold))).monospacedDigit().foregroundStyle(.white).lineLimit(1)
            Text(l).font(.system(size: 11, weight: .medium)).foregroundStyle(.white.opacity(0.5))
        }
    }
}
