import AppKit
import InkyCore
import SwiftUI

/// The notch silhouette: top flush with the bezel, continuous (squircle) bottom corners, and
/// concave flares where the sides meet the top edge, so a grown shape still reads as poured out
/// of the hardware notch. At rest it is exactly the notch.
struct NotchShape: Shape {
    var cx: CGFloat
    var width: CGFloat
    var height: CGFloat
    var radius: CGFloat
    var flare: CGFloat
    var top: CGFloat = 0

    func path(in _: CGRect) -> Path {
        let w = max(width, 1), h = max(height, 1)
        let L = cx - w / 2, R = cx + w / 2, B = top + h
        let r = max(0, min(radius, min(w / 2, h) / 1.53))
        let f = max(0, min(flare, h * 0.45))
        var p = Path()
        p.move(to: CGPoint(x: L - f, y: top - 1))
        p.addLine(to: CGPoint(x: R + f, y: top - 1))
        p.addLine(to: CGPoint(x: R + f, y: top))
        if f > 0.01 {
            p.addCurve(to: CGPoint(x: R, y: top + f), control1: CGPoint(x: R + f - 0.5523 * f, y: top),
                       control2: CGPoint(x: R, y: top + f - 0.5523 * f))
        }
        // bottom-right continuous corner (Apple's squircle approximation)
        p.addLine(to: CGPoint(x: R, y: B - 1.52866 * r))
        p.addCurve(to: CGPoint(x: R - 0.07491 * r, y: B - 0.63149 * r),
                   control1: CGPoint(x: R, y: B - 1.08849 * r), control2: CGPoint(x: R, y: B - 0.86841 * r))
        p.addCurve(to: CGPoint(x: R - 0.63149 * r, y: B - 0.07491 * r),
                   control1: CGPoint(x: R - 0.16906 * r, y: B - 0.37282 * r), control2: CGPoint(x: R - 0.37282 * r, y: B - 0.16906 * r))
        p.addCurve(to: CGPoint(x: R - 1.52866 * r, y: B),
                   control1: CGPoint(x: R - 0.86841 * r, y: B), control2: CGPoint(x: R - 1.08849 * r, y: B))
        // bottom-left
        p.addLine(to: CGPoint(x: L + 1.52866 * r, y: B))
        p.addCurve(to: CGPoint(x: L + 0.63149 * r, y: B - 0.07491 * r),
                   control1: CGPoint(x: L + 1.08849 * r, y: B), control2: CGPoint(x: L + 0.86841 * r, y: B))
        p.addCurve(to: CGPoint(x: L + 0.07491 * r, y: B - 0.63149 * r),
                   control1: CGPoint(x: L + 0.37282 * r, y: B - 0.16906 * r), control2: CGPoint(x: L + 0.16906 * r, y: B - 0.37282 * r))
        p.addCurve(to: CGPoint(x: L, y: B - 1.52866 * r),
                   control1: CGPoint(x: L, y: B - 0.86841 * r), control2: CGPoint(x: L, y: B - 1.08849 * r))
        p.addLine(to: CGPoint(x: L, y: top + f))
        if f > 0.01 {
            p.addCurve(to: CGPoint(x: L - f, y: top), control1: CGPoint(x: L, y: top + f - 0.5523 * f),
                       control2: CGPoint(x: L - f + 0.5523 * f, y: top))
        }
        p.closeSubpath()
        return p
    }
}

/// A free-standing continuous rounded rect (cards).
struct Squircle: Shape {
    var radius: CGFloat
    func path(in rect: CGRect) -> Path {
        Path(roundedRect: rect, cornerRadius: min(radius, min(rect.width, rect.height) / 2), style: .continuous)
    }
}

// MARK: - the line, written in

enum WriteStyle: Sendable { case ink, crisp }

/// Per-glyph writing: glyphs before `revealed` are shown; the newest are still "wet" (soft,
/// slightly bigger, brighter) and dry over the next few glyphs. Ink style for the Ink spill,
/// a cleaner fade-up for the Island and Peek.
@available(macOS 15.0, *)
struct WritingRenderer: TextRenderer {
    var revealed: Double
    var style: WriteStyle
    var animatableData: Double {
        get { revealed }
        set { revealed = newValue }
    }

    func draw(layout: Text.Layout, in ctx: inout GraphicsContext) {
        var i = 0
        for line in layout {
            for run in line {
                for glyph in run {
                    let age = revealed - Double(i)
                    i += 1
                    if age <= 0 { continue }
                    var c = ctx
                    switch style {
                    case .ink:
                        let a = Ease.clamp(age / 1.6)
                        let wet = 1 - Ease.clamp(age / 7)
                        c.opacity = a
                        if wet > 0.02 {
                            c.addFilter(.blur(radius: wet * 1.4))
                            let b = glyph.typographicBounds.rect
                            let k = 1 + 0.12 * wet
                            c.translateBy(x: b.midX, y: b.midY)
                            c.scaleBy(x: k, y: k)
                            c.translateBy(x: -b.midX, y: -b.midY)
                        }
                    case .crisp:
                        let a = Ease.outCubic(age / 2.2)
                        c.opacity = a
                        c.translateBy(x: 0, y: (1 - a) * 3)
                        if a < 0.98 { c.addFilter(.blur(radius: (1 - a) * 2.2)) }
                    }
                    c.draw(glyph)
                }
            }
        }
    }
}

struct WritingText: View {
    var text: String
    var font: NSFont
    var revealed: Double
    var style: WriteStyle
    var color: Color = .white
    var alignment: TextAlignment = .leading

    var body: some View {
        let t = Text(text).font(Font(font)).foregroundStyle(color)
        Group {
            if #available(macOS 15.0, *) {
                t.textRenderer(WritingRenderer(revealed: revealed, style: style))
            } else {
                let n = max(Double(text.count), 1)
                t.mask(alignment: .leading) {
                    LinearGradient(stops: [.init(color: .black, location: Ease.clamp(revealed / n)),
                                           .init(color: .clear, location: Ease.clamp(revealed / n + 0.06))],
                                   startPoint: .leading, endPoint: .trailing)
                }
            }
        }
        .lineSpacing(NotchType.lineSpacing(font))
        .multilineTextAlignment(alignment)
        .fixedSize(horizontal: false, vertical: true)
    }
}

// MARK: - small instruments

/// The bargain countdown: a thin ring that empties over the answer window.
struct CountdownRing: View {
    var secondsLeft: Double
    var total: Double = 30
    var size: CGFloat = 40
    var color: Color = .white

    var body: some View {
        let frac = Ease.clamp(secondsLeft / max(total, 1))
        let urgent = secondsLeft <= 10
        let tint = urgent ? Color(red: 1, green: 0.42, blue: 0.36) : color
        ZStack {
            Circle().stroke(Color.white.opacity(0.13), lineWidth: 3)
            Circle().trim(from: 0, to: frac)
                .stroke(tint, style: StrokeStyle(lineWidth: 3, lineCap: .round))
                .rotationEffect(.degrees(-90))
            Text("\(Int(ceil(secondsLeft)))")
                .font(Font(NotchType.rounded(size * 0.36, .semibold)))
                .monospacedDigit()
                .foregroundStyle(.white)
        }
        .frame(width: size, height: size)
    }
}

/// A live mic level as bars, newest on the right, mirrored around the middle.
struct MicWave: View {
    var levels: [Double]
    var bars: Int = 14
    var height: CGFloat = 16
    var color: Color = InkyPalette.emerald

    var body: some View {
        Canvas { ctx, sz in
            let n = bars
            let gap: CGFloat = 2.2
            let bw = max(1.5, (sz.width - gap * CGFloat(n - 1)) / CGFloat(n))
            let src = levels.suffix(n)
            let arr = Array(src)
            for i in 0..<n {
                let lv = i < arr.count ? arr[i] : 0
                let shape = 0.55 + 0.45 * sin(Double(i) * 1.7 + 0.6)
                let h = max(bw, CGFloat(min(1, lv * 1.25) * shape) * sz.height)
                let x = CGFloat(i) * (bw + gap)
                let r = CGRect(x: x, y: (sz.height - h) / 2, width: bw, height: h)
                ctx.fill(Path(roundedRect: r, cornerRadius: bw / 2), with: .color(color.opacity(0.55 + 0.45 * Double(i) / Double(n))))
            }
        }
        .frame(height: height)
    }
}

// MARK: - ink splats (level 3)

/// Irregular ink blots with satellite drops, a port of ui/app.js makeSplat(), seeded.
enum Splats {
    struct Splat { var center: CGPoint; var scale: CGFloat; var rotation: Double; var path: Path; var delay: Double }

    static func make(seed: Int, count: Int, around box: CGRect, spread: CGFloat) -> [Splat] {
        var out: [Splat] = []
        for n in 0..<count {
            var k = seed &* 31 &+ n &* 977
            func rnd() -> Double { k = k &+ 1; return (Ease.hash(k) + 1) / 2 }
            var path = Path()
            let pts = 9 + Int(rnd() * 4)
            let R = 16 + rnd() * 10
            var ring: [CGPoint] = []
            for i in 0..<pts {
                let a = Double(i) / Double(pts) * 2 * .pi
                let r = R * (0.72 + rnd() * 0.5)
                ring.append(CGPoint(x: cos(a) * r, y: sin(a) * r))
            }
            func mid(_ p: CGPoint, _ q: CGPoint) -> CGPoint { CGPoint(x: (p.x + q.x) / 2, y: (p.y + q.y) / 2) }
            path.move(to: mid(ring[pts - 1], ring[0]))
            for i in 0..<pts { path.addQuadCurve(to: mid(ring[i], ring[(i + 1) % pts]), control: ring[i]) }
            path.closeSubpath()
            for _ in 0..<(4 + Int(rnd() * 5)) {
                let a = rnd() * 2 * .pi, d = R * (1.25 + rnd() * 1.1), r = 1.5 + rnd() * 4.5
                path.addEllipse(in: CGRect(x: cos(a) * d - r, y: sin(a) * d - r, width: 2 * r, height: 2 * r))
            }
            for _ in 0..<(2 + Int(rnd() * 3)) {
                let a = rnd() * 2 * .pi, d = R * (1.9 + rnd() * 0.9), len = 3 + rnd() * 5
                let e = Path(ellipseIn: CGRect(x: d - len, y: -len * 0.42, width: 2 * len, height: len * 0.84))
                path.addPath(e, transform: CGAffineTransform(rotationAngle: a))
            }
            // around the box, never on it: left or right side, a little above or below the middle
            let side: Double = n % 2 == 0 ? -1 : 1
            let ang = (side < 0 ? Double.pi : 0) + (rnd() - 0.5) * .pi * 0.9
            let rx = box.width / 2 + spread * (0.2 + rnd() * 0.9)
            let ry = box.height / 2 + spread * (0.1 + rnd() * 0.6)
            let c = CGPoint(x: box.midX + cos(ang) * rx, y: box.midY + sin(ang) * ry)
            out.append(Splat(center: c, scale: 0.55 + rnd() * 0.9, rotation: rnd() * 360, path: path,
                             delay: Double(n) * 0.045 + rnd() * 0.05))
        }
        return out
    }

    /// Draw them, each popping in with an overshoot `age` seconds after its delay.
    static func draw(_ splats: [Splat], age: Double, fade: Double, in ctx: inout GraphicsContext, gloss: Bool = false) {
        for s in splats {
            let a = age - s.delay
            guard a > 0 else { continue }
            let p = Ease.clamp(a / 0.45)
            let pop = 1 + 0.25 * sin(p * .pi) * (1 - p)
            let sc = s.scale * CGFloat(Ease.outCubic(p) * pop)
            guard sc > 0.01 else { continue }
            var c = ctx
            c.opacity = fade
            c.translateBy(x: s.center.x, y: s.center.y)
            c.rotate(by: .degrees(s.rotation))
            c.scaleBy(x: sc, y: sc)
            c.fill(s.path, with: .color(InkyPalette.ink))
            if gloss {
                c.stroke(s.path, with: .color(.white.opacity(0.07)), lineWidth: 0.8 / max(sc, 0.3))
            }
        }
    }
}

/// The emerald check Inky draws when he is proud (ui: .mark), with a progress 0...1.
struct DrawnCheck: Shape {
    var progress: Double
    func path(in r: CGRect) -> Path {
        var p = Path()
        p.move(to: CGPoint(x: r.minX, y: r.midY + r.height * 0.05))
        p.addLine(to: CGPoint(x: r.minX + r.width * 0.36, y: r.maxY - r.height * 0.1))
        p.addLine(to: CGPoint(x: r.maxX, y: r.minY + r.height * 0.08))
        return p.trimmedPath(from: 0, to: Ease.clamp(progress))
    }
}

/// A four-point sparkle.
struct Sparkle: Shape {
    func path(in r: CGRect) -> Path {
        var p = Path()
        let c = CGPoint(x: r.midX, y: r.midY), a = r.width / 2, b = r.width * 0.12
        p.move(to: CGPoint(x: c.x, y: c.y - a))
        p.addQuadCurve(to: CGPoint(x: c.x + a, y: c.y), control: CGPoint(x: c.x + b, y: c.y - b))
        p.addQuadCurve(to: CGPoint(x: c.x, y: c.y + a), control: CGPoint(x: c.x + b, y: c.y + b))
        p.addQuadCurve(to: CGPoint(x: c.x - a, y: c.y), control: CGPoint(x: c.x - b, y: c.y + b))
        p.addQuadCurve(to: CGPoint(x: c.x, y: c.y - a), control: CGPoint(x: c.x - b, y: c.y - b))
        return p
    }
}

/// Formats seconds as m:ss, or "18m" for the compact focus clock.
enum Clock {
    static func mss(_ s: Int) -> String { String(format: "%d:%02d", max(0, s) / 60, max(0, s) % 60) }
    static func minutes(_ s: Int) -> String { "\(max(0, (s + 59) / 60))m" }
}

extension View {
    /// Position a view's centre at a panel-local point.
    func at(_ x: CGFloat, _ y: CGFloat) -> some View { position(x: x, y: y) }
}
