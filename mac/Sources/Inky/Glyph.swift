import AppKit

/// Inky's silhouette, from the same path the web UI draws (ui/app.js DROP):
///   M100 6 C118 46 178 92 178 152 a78 78 0 0 1 -156 0 C22 92 82 46 100 6 Z
/// SVG units, y down, spanning x 22...178, y 6...230.
enum Glyph {
    enum Face: String, CaseIterable, Sendable {
        case asleep, calm, watching, annoyed, furious, listening, offline
    }

    /// Map SVG units into `rect` (AppKit, y up), keeping the aspect ratio.
    struct Space {
        let rect: CGRect
        let s: CGFloat
        init(_ rect: CGRect) {
            self.rect = rect
            s = min(rect.width / 156, rect.height / 224)
        }
        func p(_ x: CGFloat, _ y: CGFloat) -> CGPoint {
            CGPoint(x: rect.midX + (x - 100) * s, y: rect.midY + (118 - y) * s)
        }
        func len(_ v: CGFloat) -> CGFloat { v * s }
    }

    static func drop(_ sp: Space) -> NSBezierPath {
        let path = NSBezierPath()
        path.move(to: sp.p(100, 6))
        path.curve(to: sp.p(178, 152), controlPoint1: sp.p(118, 46), controlPoint2: sp.p(178, 92))
        path.appendArc(withCenter: sp.p(100, 152), radius: sp.len(78), startAngle: 0, endAngle: 180, clockwise: true)
        path.curve(to: sp.p(100, 6), controlPoint1: sp.p(22, 92), controlPoint2: sp.p(82, 46))
        path.close()
        return path
    }

    // MARK: menu-bar glyph (template image: the system tints it for light/dark menu bars)

    /// `dot`: 0 none, 1 ring (watching), 2 filled (slipping).
    static func menuBarImage(face: Face, dot: Int) -> NSImage {
        let img = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { bounds in
            draw(face: face, dot: dot, in: bounds)
            return true
        }
        img.isTemplate = true
        img.accessibilityDescription = "Inky"
        return img
    }

    static func draw(face: Face, dot: Int, in bounds: CGRect) {
        guard let ctx = NSGraphicsContext.current else { return }
        let sp = Space(CGRect(x: bounds.minX + 1, y: bounds.minY + 0.5, width: 16, height: 17))
        NSColor.black.withAlphaComponent(face == .offline ? 0.45 : 1).setFill()
        drop(sp).fill()

        ctx.saveGraphicsState()
        ctx.compositingOperation = .destinationOut
        NSColor.black.set()
        let eyes: [CGFloat] = [76, 124]
        switch face {
        case .asleep, .offline:
            for x in [70.0, 130.0] as [CGFloat] {  // closed: two small separate lids
                let a = NSBezierPath()
                a.move(to: sp.p(x - 12, 158))
                a.curve(to: sp.p(x + 12, 158), controlPoint1: sp.p(x - 6, 166), controlPoint2: sp.p(x + 6, 166))
                a.lineWidth = 1.2
                a.lineCapStyle = .round
                a.stroke()
            }
        case .calm:
            for x in eyes { oval(sp, x, 158, 17, 19).fill() }
        case .watching:                            // side-eye
            for x in eyes { oval(sp, x + 13, 160, 16, 16).fill() }
        case .listening:                           // wide, looking up
            for x in eyes { oval(sp, x, 150, 21, 23).fill() }
        case .annoyed:                             // half-lidded
            for x in eyes {
                ctx.saveGraphicsState()
                NSBezierPath(rect: CGRect(x: sp.p(x - 30, 0).x, y: sp.p(0, 230).y,
                                          width: sp.len(60), height: sp.p(0, 157).y - sp.p(0, 230).y)).addClip()
                oval(sp, x, 157, 18, 18).fill()
                ctx.restoreGraphicsState()
            }
        case .furious:                             // slanted slits
            for (i, x) in ([70.0, 130.0] as [CGFloat]).enumerated() {
                // angry eyes: a half-moon under a slanted brow-cut, kept apart so they never
                // read as one mouth
                let inward: CGFloat = i == 0 ? -1 : 1     // brows dip toward the middle
                ctx.saveGraphicsState()
                let lid = NSBezierPath()
                lid.move(to: sp.p(x - 30, 230))
                lid.line(to: sp.p(x - 30, 156 + 10 * inward))
                lid.line(to: sp.p(x + 30, 156 - 10 * inward))
                lid.line(to: sp.p(x + 30, 230))
                lid.close()
                lid.addClip()
                oval(sp, x, 162, 16, 16).fill()
                ctx.restoreGraphicsState()
            }
        }
        ctx.restoreGraphicsState()

        if dot > 0 {
            let c = CGPoint(x: bounds.maxX - 2.6, y: bounds.maxY - 3.2)
            let r: CGFloat = 2.3
            // a clear moat so the dot reads against the drop's shoulder
            ctx.saveGraphicsState()
            ctx.compositingOperation = .destinationOut
            NSBezierPath(ovalIn: CGRect(x: c.x - r - 1, y: c.y - r - 1, width: 2 * r + 2, height: 2 * r + 2)).fill()
            ctx.restoreGraphicsState()
            NSColor.black.set()
            let d = NSBezierPath(ovalIn: CGRect(x: c.x - r, y: c.y - r, width: 2 * r, height: 2 * r))
            if dot >= 2 {
                d.fill()
            } else {
                let ring = NSBezierPath(ovalIn: CGRect(x: c.x - r + 0.5, y: c.y - r + 0.5, width: 2 * r - 1, height: 2 * r - 1))
                ring.lineWidth = 1
                ring.stroke()
            }
        }
    }

    static func oval(_ sp: Space, _ cx: CGFloat, _ cy: CGFloat, _ rx: CGFloat, _ ry: CGFloat) -> NSBezierPath {
        let c = sp.p(cx, cy)
        return NSBezierPath(ovalIn: CGRect(x: c.x - sp.len(rx), y: c.y - sp.len(ry), width: sp.len(2 * rx), height: sp.len(2 * ry)))
    }

    // MARK: app icon

    static let emerald = NSColor(srgbRed: 15 / 255, green: 90 / 255, blue: 62 / 255, alpha: 1)
    static let ink = NSColor(srgbRed: 11 / 255, green: 11 / 255, blue: 15 / 255, alpha: 1)

    /// The 1024-pt icon: paper squircle, Inky in ink, his emerald tick (the mark he draws when proud).
    static func drawIcon(in b: CGRect) {
        let u = b.width / 1024
        let tile = CGRect(x: b.minX + 100 * u, y: b.minY + 100 * u, width: 824 * u, height: 824 * u)
        let squircle = NSBezierPath(roundedRect: tile, xRadius: 185 * u, yRadius: 185 * u)

        // soft drop shadow under the tile
        if let ctx = NSGraphicsContext.current {
            ctx.saveGraphicsState()
            let sh = NSShadow()
            sh.shadowColor = NSColor.black.withAlphaComponent(0.28)
            sh.shadowBlurRadius = 28 * u
            sh.shadowOffset = NSSize(width: 0, height: -12 * u)
            sh.set()
            NSColor.white.setFill()
            squircle.fill()
            ctx.restoreGraphicsState()
        }
        NSGradient(colors: [NSColor(srgbRed: 1, green: 1, blue: 1, alpha: 1),
                            NSColor(srgbRed: 0.925, green: 0.925, blue: 0.937, alpha: 1)])?
            .draw(in: squircle, angle: -90)

        // a faint emerald glow behind him, the page's signature
        NSGraphicsContext.current?.saveGraphicsState()
        squircle.addClip()
        let glowRect = CGRect(x: tile.midX - 330 * u, y: tile.minY + 150 * u, width: 660 * u, height: 520 * u)
        NSGradient(colorsAndLocations: (emerald.withAlphaComponent(0.13), 0), (emerald.withAlphaComponent(0.05), 0.4),
                   (emerald.withAlphaComponent(0), 0.68))?
            .draw(in: NSBezierPath(ovalIn: glowRect), relativeCenterPosition: .zero)
        NSGraphicsContext.current?.restoreGraphicsState()

        let sp = Space(CGRect(x: tile.midX - 210 * u, y: tile.minY + 150 * u, width: 420 * u, height: 560 * u))
        // ground shadow
        let gs = sp.p(100, 244)
        NSGradient(colorsAndLocations: (NSColor.black.withAlphaComponent(0.2), 0), (NSColor.black.withAlphaComponent(0), 0.7))?
            .draw(in: NSBezierPath(ovalIn: CGRect(x: gs.x - sp.len(80), y: gs.y - sp.len(11), width: sp.len(160), height: sp.len(22))),
                  relativeCenterPosition: .zero)

        let body = drop(sp)
        ink.setFill()
        body.fill()
        // a quiet sheen on the upper left
        NSGraphicsContext.current?.saveGraphicsState()
        body.addClip()
        let sheen = sp.p(70, 110)
        NSGradient(colorsAndLocations: (NSColor.white.withAlphaComponent(0.12), 0), (NSColor.white.withAlphaComponent(0), 0.66))?
            .draw(in: NSBezierPath(ovalIn: CGRect(x: sheen.x - sp.len(55), y: sheen.y - sp.len(75),
                                                   width: sp.len(110), height: sp.len(150))),
                  relativeCenterPosition: NSPoint(x: -0.3, y: 0.3))
        NSGraphicsContext.current?.restoreGraphicsState()

        NSColor.white.setFill()
        oval(sp, 84, 160, 11, 12).fill()
        oval(sp, 116, 160, 11, 12).fill()

        // the emerald tick, top right (ui/app.js .mark: M182 62 l11 11 24-28)
        let tick = NSBezierPath()
        tick.move(to: sp.p(176, 60))
        tick.line(to: sp.p(189, 73))
        tick.line(to: sp.p(216, 41))
        tick.lineWidth = sp.len(11)
        tick.lineCapStyle = .round
        tick.lineJoinStyle = .round
        emerald.setStroke()
        tick.stroke()
    }

    static func png(pixels: Int, draw: (CGRect) -> Void) -> Data? {
        guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
                                         bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                         colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { return nil }
        rep.size = NSSize(width: pixels, height: pixels)
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        NSGraphicsContext.current?.imageInterpolation = .high
        draw(CGRect(x: 0, y: 0, width: pixels, height: pixels))
        NSGraphicsContext.restoreGraphicsState()
        return rep.representation(using: .png, properties: [:])
    }

    static func writeIconset(to dir: URL) {
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        for base in [16, 32, 128, 256, 512] {
            for scale in [1, 2] {
                let name = scale == 1 ? "icon_\(base)x\(base).png" : "icon_\(base)x\(base)@2x.png"
                if let d = png(pixels: base * scale, draw: drawIcon) {
                    try? d.write(to: dir.appendingPathComponent(name))
                }
            }
        }
    }

    /// Every menu-bar state at 8x on a light and a dark strip, for review.
    static func writeGlyphSheet(to dir: URL) {
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let states: [(Face, Int)] = [(.asleep, 0), (.calm, 0), (.watching, 1), (.annoyed, 2), (.furious, 2),
                                     (.listening, 0), (.offline, 0)]
        let cell = 18 * 8, pad = 24
        let w = states.count * (cell + pad) + pad, h = 2 * (cell + pad) + pad
        guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h, bitsPerSample: 8,
                                         samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                         colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { return }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        for (row, bg, fg) in [(1, NSColor(white: 0.93, alpha: 1), NSColor(white: 0.1, alpha: 1)),
                              (0, NSColor(white: 0.12, alpha: 1), NSColor(white: 0.95, alpha: 1))] {
            bg.setFill()
            NSRect(x: 0, y: row * (cell + pad) + pad / 2, width: w, height: cell + pad).fill()
            for (i, st) in states.enumerated() {
                let r = CGRect(x: pad + i * (cell + pad), y: row * (cell + pad) + pad, width: cell, height: cell)
                let img = menuBarImage(face: st.0, dot: st.1)
                // tint the template like the menu bar does
                let tinted = NSImage(size: r.size, flipped: false) { b in
                    img.draw(in: b)
                    fg.set()
                    b.fill(using: .sourceAtop)
                    return true
                }
                tinted.draw(in: r)
            }
        }
        NSGraphicsContext.restoreGraphicsState()
        if let d = rep.representation(using: .png, properties: [:]) {
            try? d.write(to: dir.appendingPathComponent("glyphs.png"))
        }
        if let d = png(pixels: 1024, draw: drawIcon) {
            try? d.write(to: dir.appendingPathComponent("icon-1024.png"))
        }
    }
}
