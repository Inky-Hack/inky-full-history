import InkyCore
import SwiftUI

// Inky himself. The notch talks to him only through InkyCharacterView and these small types,
// so a new character design replaces this one file. Geometry is the web UI's SVG
// (ui/app.js DROP, eyes, lids, mouth) and the poses are ui/style.css [data-emo] variables.

/// The mouth while a line is spoken: how open (0 shut) and how wide (0 narrow ... 1 wide).
struct InkyMouth: Equatable, Sendable {
    var open: Double = 0
    var wide: Double = 0.6
    static let closed = InkyMouth()
}

/// A one-shot body reaction when a line lands (ui/app.js react()).
struct InkyReaction: Equatable, Sendable {
    enum Kind: Sendable { case hop, shake, thud }
    var kind: Kind
    var age: Double                       // seconds since it started

    static func `for`(_ e: Emotion) -> Kind? {
        switch e {
        case .furious: .thud
        case .angry: .shake
        case .sleepy: nil
        default: .hop
        }
    }
}

enum InkyFraming: Sendable { case full, eyes }

/// The continuous pose an emotion maps to. Springs move between poses, so a change of mood is
/// a glide, never a snap.
struct InkyPose: Equatable, Sendable {
    var ls = 1.0, rs = 1.0            // eye scale
    var lh = 1.0, rh = 1.0            // eye height factor (sleepy: 0.1)
    var lu = 0.0, ru = 0.0            // upper lid drop (SVG units)
    var lur = 0.0, rur = 0.0          // upper lid tilt (degrees)
    var ld = 0.0, rd = 0.0            // lower lid raise
    var gx = 0.0, gy = 0.0            // gaze offset
    var lean = 0.0                    // body tilt (degrees)
    var lx = 0.0, ly = 0.0            // body offset
    var sx = 1.0, sy = 1.0            // body squash and stretch
    var arc = 0.0                     // happy arcs instead of eyes (proud)
    var mx = 1.0, my = 1.0            // mouth scale

    static let keys = ["ls", "rs", "lh", "rh", "lu", "ru", "lur", "rur", "ld", "rd", "gx", "gy", "lean", "lx", "ly",
                       "sx", "sy", "arc", "mx", "my"]

    var vector: [Double] { [ls, rs, lh, rh, lu, ru, lur, rur, ld, rd, gx, gy, lean, lx, ly, sx, sy, arc, mx, my] }

    init() {}
    init(vector v: [Double]) {
        (ls, rs, lh, rh, lu, ru, lur, rur, ld, rd) = (v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9])
        (gx, gy, lean, lx, ly, sx, sy, arc, mx, my) = (v[10], v[11], v[12], v[13], v[14], v[15], v[16], v[17], v[18], v[19])
    }

    static func of(_ e: Emotion) -> InkyPose {
        var p = InkyPose()
        switch e {
        case .sleepy:
            p.lh = 0.1; p.rh = 0.1; p.ly = 6; p.sx = 1.03; p.sy = 0.96; p.gy = 3; p.mx = 0.75; p.my = 0.75
        case .listening:
            p.ls = 1.24; p.rs = 1.24; p.lu = -4; p.ru = -4; p.ld = -4; p.rd = -4; p.lean = -4; p.sx = 1.03; p.sy = 1.03
            p.ly = -4; p.gy = -2
        case .content: break
        case .suspicious:
            p.lu = 7.5; p.lur = 6; p.ru = 1; p.rs = 1.08; p.gx = 9; p.gy = -1; p.lean = 4; p.sx = 0.98; p.sy = 1.02
        case .annoyed:
            p.lu = 6.5; p.ru = 6.5; p.ld = 3; p.rd = 3; p.ly = 4; p.sx = 1.04; p.sy = 0.96
        case .angry:
            p.lu = 6; p.ru = 6; p.lur = 17; p.rur = -17; p.ld = 1.5; p.rd = 1.5; p.sx = 0.95; p.sy = 1.07
            p.mx = 1.3; p.my = 0.75
        case .furious:
            p.lu = 6.5; p.ru = 6.5; p.lur = 22; p.rur = -22; p.ld = 3.6; p.rd = 3.6; p.ls = 1.12; p.rs = 1.12
            p.sx = 1.06; p.sy = 1.04; p.mx = 1.6; p.my = 0.8
        case .proud:
            p.ls = 0; p.rs = 0; p.arc = 1
        case .smug:
            p.lu = 9; p.ld = 2; p.ru = 2; p.rd = 3.5; p.lean = -7; p.gx = -3; p.sx = 1.02; p.sy = 0.99
        case .skeptical:
            p.lu = 6.5; p.ld = 3; p.rs = 1.3; p.ru = -4; p.rd = -4; p.lean = 6; p.gx = 2
        case .relaxed:
            p.lu = 8.5; p.ru = 8.5; p.sx = 1.14; p.sy = 0.86; p.ly = 4; p.gy = 2
        case .pleading:
            p.ls = 1.36; p.rs = 1.36; p.lu = -1; p.ru = -1; p.lur = -20; p.rur = 20; p.ld = -5; p.rd = -5
            p.sx = 1.05; p.sy = 0.92; p.ly = 8; p.gy = -3; p.mx = 0.75; p.my = 0.75
        case .caring:
            p.ls = 1.16; p.rs = 1.16; p.lu = -2; p.ru = -2; p.lur = -9; p.rur = 9; p.ld = 4.5; p.rd = 4.5; p.gy = 1
            p.lean = 5; p.sx = 1.05; p.sy = 1.04; p.ly = -2
        }
        return p
    }

    static func breath(_ e: Emotion) -> Double {
        switch e {
        case .sleepy: 6.5
        case .listening: 3.2
        case .proud: 2.4
        case .relaxed: 6
        case .pleading: 3.6
        case .caring: 5.4
        default: 4.6
        }
    }
}

/// What Inky is drawn on: on the notch's black he gets a rim of light so his shape reads.
enum InkySurface: Sendable { case onBlack, onScreen }

enum InkyPalette {
    static let ink = Color(red: 11 / 255, green: 11 / 255, blue: 15 / 255)
    static let emerald = Color(red: 0.30, green: 0.84, blue: 0.58)
    static let emeraldDeep = Color(red: 0.06, green: 0.45, blue: 0.30)
}

struct InkyCharacterView: View {
    var emotion: Emotion
    var speaking: Bool
    var mouthPhase: InkyMouth
    var lookAt: CGPoint                   // -1 ... 1 on each axis
    var size: CGFloat                     // the drop's height in points; the view is 1.5 x size square
    var pose: InkyPose? = nil             // an in-between pose; nil: the emotion's own
    var time: Double = 0                  // seconds, drives breathing and loops
    var blink: Double = 0                 // 0 open ... 1 shut
    var reaction: InkyReaction? = nil
    var framing: InkyFraming = .full
    var surface: InkySurface = .onBlack
    var eyeColor: Color = .white
    var mic: Double = 0
    var bodyColor: Color = InkyPalette.ink

    /// The frame side for a given drop height.
    static func box(_ size: CGFloat) -> CGFloat { size * 1.5 }

    var body: some View {
        Canvas(rendersAsynchronously: false) { ctx, sz in
            InkyDrawing(input: self).draw(in: &ctx, size: sz)
        }
        .frame(width: Self.box(size), height: Self.box(size))
        .allowsHitTesting(false)
    }
}

/// The drop outline in SVG units (x 22...178, y 6...230).
enum InkyPaths {
    static let drop: Path = {
        var p = Path()
        p.move(to: CGPoint(x: 100, y: 6))
        p.addCurve(to: CGPoint(x: 178, y: 152), control1: CGPoint(x: 118, y: 46), control2: CGPoint(x: 178, y: 92))
        p.addArc(center: CGPoint(x: 100, y: 152), radius: 78, startAngle: .degrees(0), endAngle: .degrees(180), clockwise: false)
        p.addCurve(to: CGPoint(x: 100, y: 6), control1: CGPoint(x: 22, y: 92), control2: CGPoint(x: 82, y: 46))
        p.closeSubpath()
        return p
    }()

    static let boil: [(CGFloat, CGFloat, CGFloat)] = [(124.8, 43.8, 8), (145.8, 71.5, 11), (164.6, 101.6, 12),
        (176.3, 134.4, 10), (75.2, 43.8, 8), (54.2, 71.5, 11), (35.4, 101.6, 12), (23.7, 134.4, 10), (100, 14, 5)]

    /// A small teardrop pointing up, centred at (x, y), height h.
    static func droplet(_ x: CGFloat, _ y: CGFloat, _ h: CGFloat) -> Path {
        let s = h / 224
        return drop.applying(CGAffineTransform(translationX: x, y: y).scaledBy(x: s, y: s).translatedBy(x: -100, y: -118))
    }
}

private struct InkyDrawing {
    let input: InkyCharacterView

    func draw(in ctx: inout GraphicsContext, size sz: CGSize) {
        let i = input
        let p = i.pose ?? InkyPose.of(i.emotion)
        let s = i.size / 224
        let t = i.time

        // SVG units, drop centre (100, 118) at the middle of the box.
        ctx.translateBy(x: sz.width / 2, y: sz.height / 2)
        ctx.scaleBy(x: s, y: s)
        ctx.translateBy(x: -100, y: -118)

        // Body transform: loops and one-shots on top of the pose's lean, about the bottom centre.
        var body = CGAffineTransform.identity
        var bx = 0.0, by = 0.0, rot = 0.0, ssx = 1.0, ssy = 1.0
        let breath = InkyPose.breath(i.emotion)
        let b = (1 - cos(t / breath * 2 * .pi)) / 2
        ssx *= 1 - 0.012 * b
        ssy *= 1 + 0.024 * b
        switch i.emotion {
        case .annoyed:
            let x = (t / 1.5).truncatingRemainder(dividingBy: 1)
            if x > 0.55 && x < 0.66 { let k = Ease.smooth((x - 0.55) / 0.11); by += 2 * k; ssx *= 1 + 0.035 * k; ssy *= 1 - 0.045 * k }
            else if x >= 0.66 && x < 0.78 { let k = Ease.smooth((x - 0.66) / 0.12); by += 2 + (-5) * k; ssx *= 1.035 - 0.045 * k; ssy *= 0.955 + 0.06 * k }
            else if x >= 0.78 && x < 0.88 { let k = Ease.smooth((x - 0.78) / 0.1); by += -3 * (1 - k); ssx *= 0.99 + 0.01 * k; ssy *= 1.015 - 0.015 * k }
        case .angry:
            bx += 0.7 * sin(t * 2 * .pi / 0.22); rot += 0.4 * sin(t * 2 * .pi / 0.22)
        case .furious:
            bx += 1.5 * sin(t * 57.1) * cos(t * 23.3); by += 0.8 * sin(t * 41.7); rot += 0.8 * sin(t * 49.3)
        case .proud:
            let x = (t / 2.4).truncatingRemainder(dividingBy: 1)
            let (ty, kx, ky) = Self.hop(x / 0.46)
            by += ty * 18 / 14; ssx *= kx; ssy *= ky
        default: break
        }
        if let r = i.reaction {
            switch r.kind {
            case .hop:
                let (ty, kx, ky) = Self.hop(r.age / 0.62)
                by += ty; ssx *= kx; ssy *= ky
            case .shake:
                rot += 6 * Ease.shake(r.age, dur: 0.5, cycles: 2.2)
            case .thud:
                let x = r.age / 0.75
                if x < 1 {
                    let keys: [(Double, Double, Double, Double)] = [(0, 0, 1, 1), (0.28, -26, 0.92, 1.1), (0.44, 0, 1.24, 0.74),
                                                                    (0.6, 0, 0.94, 1.07), (0.78, 0, 1.03, 0.97), (1, 0, 1, 1)]
                    let v = Self.keyframe(keys, x)
                    by += v.0; ssx *= v.1; ssy *= v.2
                }
            }
        }
        ssx *= 1 + i.mic * 0.07
        ssy *= 1 + i.mic * 0.1
        body = body.translatedBy(x: 100, y: 230)
            .translatedBy(x: p.lx + bx, y: p.ly + by)
            .rotated(by: (p.lean + rot) * .pi / 180)
            .scaledBy(x: p.sx * ssx, y: p.sy * ssy)
            .translatedBy(x: -100, y: -230)
        ctx.concatenate(body)

        let ink = GraphicsContext.Shading.color(i.bodyColor)
        let onBlack = i.surface == .onBlack

        if i.framing == .full {
            // boiling bulges (furious)
            if i.emotion == .furious {
                for (k, c) in InkyPaths.boil.enumerated() {
                    let ph = (t / 0.9 + Double(k) * 0.255).truncatingRemainder(dividingBy: 1)
                    let sc = 0.25 + 0.6 * (1 - cos(ph * 2 * .pi)) / 2
                    let r = c.2 * sc
                    ctx.fill(Path(ellipseIn: CGRect(x: c.0 - r, y: c.1 - r, width: 2 * r, height: 2 * r)), with: ink)
                }
            }
            ctx.fill(InkyPaths.drop, with: ink)
            // Gloss: a soft specular on the upper left, and on black a rim of light.
            ctx.drawLayer { g in
                g.clip(to: InkyPaths.drop)
                g.addFilter(.blur(radius: 9))
                g.fill(Path(ellipseIn: CGRect(x: 44, y: 74, width: 34, height: 70)).applying(
                    CGAffineTransform(translationX: 61, y: 109).rotated(by: 0.32).translatedBy(x: -61, y: -109)),
                       with: .color(.white.opacity(onBlack ? 0.16 : 0.12)))
            }
            if onBlack {
                ctx.drawLayer { g in
                    g.clip(to: InkyPaths.drop)
                    g.stroke(InkyPaths.drop, with: .linearGradient(
                        Gradient(stops: [.init(color: .white.opacity(0.42), location: 0),
                                         .init(color: .white.opacity(0.10), location: 0.45),
                                         .init(color: .white.opacity(0.0), location: 0.7),
                                         .init(color: .white.opacity(0.08), location: 1)]),
                        startPoint: CGPoint(x: 40, y: 40), endPoint: CGPoint(x: 170, y: 230)),
                        lineWidth: max(2.2, 2.4 / s))
                }
            }
            // drip (furious, pleading)
            if i.emotion == .furious || i.emotion == .pleading {
                let per = i.emotion == .furious ? 1.6 : 3.8
                let x = (t / per).truncatingRemainder(dividingBy: 1)
                let sc = x < 0.3 ? Ease.smooth(x / 0.3) : (x < 0.88 ? 1 : 1 - (x - 0.88) / 0.12)
                let dy = x < 0.6 ? 0 : Ease.inCubic((x - 0.6) / 0.4) * 32
                if sc > 0.02 {
                    let d = InkyPaths.droplet(150, 214 + dy, 16 * sc)
                    ctx.fill(d, with: ink)
                }
            }
        }

        // Eyes (they ride the gaze; lids are ink that covers the white).
        let gx = p.gx + Double(i.lookAt.x) * 10
        let gy = p.gy + Double(i.lookAt.y) * 6
        let blinkK = 1 - 0.92 * Ease.clamp(i.blink)
        // Small Inkys get bigger eyes, or at notch sizes they'd read as dust.
        let boost = max(1, min(1.6, pow(70 / max(Double(i.size), 1), 0.38)))
        for (side, cx) in [(0, 84.0), (1, 116.0)] {
            var e = ctx
            e.translateBy(x: gx, y: gy)
            e.translateBy(x: cx, y: 160)
            e.scaleBy(x: boost, y: boost)
            e.translateBy(x: -cx, y: -160)
            let es = side == 0 ? p.ls : p.rs
            let eh = side == 0 ? p.lh : p.rh
            let rx = 8.5 * es, ry = 8.5 * es * eh * blinkK
            let lx = side == 0 ? 68.0 : 100.0
            let u = side == 0 ? p.lu : p.ru
            let ur = side == 0 ? p.lur : p.rur
            let d = side == 0 ? p.ld : p.rd
            if rx > 0.05 && ry > 0.05 {
                // the lids cut the white away (they don't paint ink), so eyes work on any surface
                e.drawLayer { l in
                    l.fill(Path(ellipseIn: CGRect(x: cx - rx, y: 160 - ry, width: 2 * rx, height: 2 * ry)), with: .color(i.eyeColor))
                    l.blendMode = .destinationOut
                    var lid = l
                    lid.translateBy(x: lx + 16, y: 151.5 + u)
                    lid.rotate(by: .degrees(ur))
                    lid.fill(Path(CGRect(x: -16 - 8, y: -30, width: 48, height: 30)), with: .color(.black))
                    l.fill(Path(CGRect(x: lx - 8, y: 168.5 - d, width: 48, height: 26)), with: .color(.black))
                }
            }
            // happy arc (proud)
            if p.arc > 0.01 {
                var a = Path()
                a.move(to: CGPoint(x: cx - 10, y: 164))
                a.addQuadCurve(to: CGPoint(x: cx + 10, y: 164), control: CGPoint(x: cx, y: 151))
                e.stroke(a, with: .color(i.eyeColor.opacity(p.arc)), style: StrokeStyle(lineWidth: 5.5, lineCap: .round))
            }
            // tears (pleading)
            if i.emotion == .pleading {
                let x = ((t + (side == 0 ? 0 : 1.4)) / 3.2).truncatingRemainder(dividingBy: 1)
                let op = x < 0.25 ? x / 0.25 : (x < 0.7 ? 1 : 1 - (x - 0.7) / 0.3)
                let ty = x < 0.25 ? 0 : (x - 0.25) / 0.75 * 20
                let tx = side == 0 ? 76.0 : 124.0
                e.fill(InkyPaths.droplet(tx, 172 + ty, 9 * min(1, 0.2 + x * 4)), with: .color(i.eyeColor.opacity(op * 0.9)))
            }
        }

        // Mouth: only while speaking, the ink parts into a small white mouth.
        if i.speaking || i.mouthPhase.open > 0.02 {
            let open = max(0.0, i.mouthPhase.open)
            if open > 0.02 {
                let w = 10 * (0.42 + 0.58 * i.mouthPhase.wide) * p.mx
                let h = 6.5 * open * p.my
                ctx.fill(Path(ellipseIn: CGRect(x: 100 - w, y: 191 - h, width: 2 * w, height: 2 * h)), with: .color(i.eyeColor))
            }
        }
    }

    /// hop keyframes (ui: @keyframes hop / proud-hop): returns (translateY, scaleX, scaleY).
    static func hop(_ x: Double) -> (Double, Double, Double) {
        guard x >= 0, x < 1 else { return (0, 1, 1) }
        let keys: [(Double, Double, Double, Double)] = [(0, 0, 1, 1), (0.22, 0, 1.07, 0.9), (0.52, -14, 0.95, 1.07),
                                                        (0.78, 0, 1.03, 0.97), (1, 0, 1, 1)]
        return keyframe(keys, x)
    }

    static func keyframe(_ keys: [(Double, Double, Double, Double)], _ x: Double) -> (Double, Double, Double) {
        for k in 1..<keys.count where x <= keys[k].0 {
            let a = keys[k - 1], b = keys[k]
            let u = Ease.smooth((x - a.0) / max(b.0 - a.0, 1e-6))
            return (a.1 + (b.1 - a.1) * u, a.2 + (b.2 - a.2) * u, a.3 + (b.3 - a.3) * u)
        }
        return (keys.last!.1, keys.last!.2, keys.last!.3)
    }
}
