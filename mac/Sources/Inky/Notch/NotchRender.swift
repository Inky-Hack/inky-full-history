import AppKit
import InkyCore
import SwiftUI

/// `Inky --render-notch <dir> [island|ink|peek ...] [--no-video] [--fps N]`
///
/// Plays the showcase offscreen through the real director, model and views, and writes, per
/// variant: a still per key state at 2x on a mock top-of-screen (wallpaper, menu bar, a browser
/// window, the hardware notch drawn on top as pure black, so anything Inky draws inside the
/// camera housing disappears exactly as on the real screen), a contact sheet, and three
/// transition clips as MP4 (ffmpeg) or, without ffmpeg, contact-sheet PNGs of their frames.
@MainActor
enum NotchRender {
    // The measured MacBook Air 15" (Mac14,15).
    static let screen = CGRect(x: 0, y: 0, width: 1710, height: 1107)
    static let metrics = NotchGeometry.metrics(screen: screen, safeAreaTop: 33.5,
                                               auxLeft: CGRect(x: 0, y: 1073.5, width: 762.5, height: 33.5),
                                               auxRight: CGRect(x: 947.5, y: 1073.5, width: 762.5, height: 33.5))

    static func run(args: [String]) -> Int32 {
        guard let dirArg = args.first else { print("usage: --render-notch <dir> [variants] [--no-video]"); return 2 }
        let dir = URL(fileURLWithPath: dirArg)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        var variants = args.dropFirst().compactMap { NotchVariant(loose: $0) }
        if variants.isEmpty { variants = NotchVariant.allCases }
        let video = !args.contains("--no-video")
        let fps = args.firstIndex(of: "--fps").flatMap { i in args.count > i + 1 ? Double(args[i + 1]) : nil } ?? 60
        let onlyStills = args.contains("--stills")
        NotchType.registerFonts(repo: nil)
        let ffmpeg = ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"]
            .first { FileManager.default.isExecutableFile(atPath: $0) }
        for v in variants {
            let t0 = Date()
            render(variant: v, dir: dir, video: video && !onlyStills, fps: fps, ffmpeg: ffmpeg)
            print(String(format: "%@: %.1f s", v.title, Date().timeIntervalSince(t0)))
        }
        return 0
    }

    static let panelSize = NotchController.panelSize

    static func render(variant: NotchVariant, dir: URL, video: Bool, fps: Double, ffmpeg: String?) {
        let panel = NotchGeometry.panelFrame(for: metrics, size: panelSize)
        let notch = NotchGeometry.toLocal(metrics.notch, panel: panel)
        let model = NotchModel(variant: variant, notch: notch, panel: panel.size, hardware: true)
        let driver = ShowcaseDriver()
        let name = variant.rawValue
        let dt = 1 / fps
        var stills: [(String, CGImage)] = []
        var pendingStills = Showcase.stills
        let clips = video ? Showcase.clips : []
        var writers = [ClipWriter?](repeating: nil, count: clips.count)
        var frame = 0
        let total = Int(Showcase.duration * fps)
        while frame <= total {
            let t = Double(frame) * dt
            var shared: CGImage?
            driver.update(model, at: t)
            model.tick(frame == 0 ? 0 : dt)
            if let s = pendingStills.first, t >= s.t {
                pendingStills.removeFirst()
                if ProcessInfo.processInfo.environment["INKY_NOTCH_DEBUG"] != nil {
                    let f = model.frame
                    print(s.name, f.scene.mode, f.emotion, "line=\(f.line.prefix(20))", "typed=\(f.typed)",
                          f.v.filter { ["content", "cardW", "cardWT", "cardH", "w", "h", "text"].contains($0.key) })
                }
                if let img = image(model.frame, panel: panel, scale: 2) {
                    stills.append((s.name, img))
                    write(img, to: dir.appendingPathComponent("\(name)-\(s.name.replacingOccurrences(of: " ", with: "-")).png"))
                }
            }
            for (i, c) in clips.enumerated() where t >= c.from && t <= c.to + dt / 2 {
                if writers[i] == nil {
                    writers[i] = ClipWriter(url: dir.appendingPathComponent("\(name)-\(c.name)"), ffmpeg: ffmpeg, fps: fps)
                }
                if let img = shared ?? image(model.frame, panel: panel, scale: 2) {
                    shared = img
                    writers[i]?.add(img)
                }
            }
            for (i, c) in clips.enumerated() where t > c.to + dt / 2 && writers[i] != nil {
                writers[i]?.finish()
                writers[i] = nil
            }
            frame += 1
        }
        for w in writers { w?.finish() }
        if let sheet = contactSheet(stills, title: "Inky in the notch · \(variant.title)") {
            write(sheet, to: dir.appendingPathComponent("sheet-\(name).png"))
        }
    }

    // MARK: composition

    static func image(_ f: NotchFrame, panel: CGRect, scale: CGFloat) -> CGImage? {
        let view = Composite(f: f, panel: panel, metrics: metrics)
        let r = ImageRenderer(content: view)
        r.scale = scale
        r.isOpaque = true
        return r.cgImage
    }

    struct Composite: View {
        let f: NotchFrame
        let panel: CGRect
        let metrics: NotchMetrics

        var body: some View {
            let pl = panel.minX - metrics.screen.minX
            ZStack(alignment: .topLeading) {
                MockDesktop(width: metrics.screen.width, height: panel.height, menuBar: metrics.notch.height,
                            lookRight: f.scene.lookX >= 0)
                    .offset(x: -pl)
                Color.black.opacity(Double(f["dim"]))
                NotchRootView(f: f)
                // the camera housing: no pixels there, so draw it on top
                NotchShape(cx: f.cx, width: f.nw, height: f.nh, radius: NotchShapes.restRadius, flare: 0).fill(Color.black)
            }
            .frame(width: panel.width, height: panel.height, alignment: .topLeading)
            .clipped()
        }
    }

    /// A believable top of the screen: a soft wallpaper, a browser window, the menu bar.
    struct MockDesktop: View {
        let width: CGFloat
        let height: CGFloat
        let menuBar: CGFloat
        let lookRight: Bool

        var body: some View {
            ZStack(alignment: .topLeading) {
                ZStack {
                    Color(red: 0.16, green: 0.17, blue: 0.27)
                    RadialGradient(colors: [Color(red: 0.96, green: 0.65, blue: 0.35), .clear], center: UnitPoint(x: 0.08, y: 0),
                                   startRadius: 0, endRadius: width * 0.5)
                    RadialGradient(colors: [Color(red: 0.48, green: 0.36, blue: 0.84), .clear], center: UnitPoint(x: 0.95, y: 0.1),
                                   startRadius: 0, endRadius: width * 0.45)
                    RadialGradient(colors: [Color(red: 0.07, green: 0.5, blue: 0.48), .clear], center: UnitPoint(x: 0.42, y: 1.4),
                                   startRadius: 0, endRadius: width * 0.5)
                }
                .frame(width: width, height: height)
                // the off-task window
                let wx: CGFloat = lookRight ? width * 0.56 : width * 0.04
                VStack(spacing: 0) {
                    HStack(spacing: 7) {
                        Circle().fill(Color(red: 1, green: 0.37, blue: 0.34)).frame(width: 11)
                        Circle().fill(Color(red: 1, green: 0.74, blue: 0.18)).frame(width: 11)
                        Circle().fill(Color(red: 0.16, green: 0.78, blue: 0.25)).frame(width: 11)
                        Text("MrBeast: I Survived 7 Days In An Abandoned City - YouTube")
                            .font(.system(size: 12, weight: .medium)).foregroundStyle(Color(white: 0.3)).lineLimit(1)
                            .padding(.leading, 10)
                        Spacer()
                    }
                    .padding(.horizontal, 12).frame(height: 34).background(Color(white: 0.93))
                    ZStack {
                        Color(white: 0.08)
                        RoundedRectangle(cornerRadius: 10).fill(Color(red: 0.75, green: 0.2, blue: 0.2).opacity(0.5))
                            .frame(width: 300, height: 170).offset(y: -20)
                    }
                }
                .frame(width: width * 0.4, height: 560)
                .clipShape(RoundedRectangle(cornerRadius: 11, style: .continuous))
                .shadow(color: .black.opacity(0.45), radius: 24, y: 14)
                .offset(x: wx, y: menuBar + 52)
                // menu bar
                ZStack(alignment: .topLeading) {
                    Rectangle().fill(.black.opacity(0.22)).frame(width: width, height: menuBar)
                    HStack(spacing: 20) {
                        Image(systemName: "applelogo").font(.system(size: 14, weight: .medium))
                        Text("Safari").font(.system(size: 13.5, weight: .bold))
                        ForEach(["File", "Edit", "View", "History", "Bookmarks", "Window", "Help"], id: \.self) {
                            Text($0).font(.system(size: 13.5))
                        }
                    }
                    .foregroundStyle(.white)
                    .padding(.leading, 22)
                    .frame(height: menuBar)
                    HStack(spacing: 18) {
                        Image(systemName: "drop.fill").font(.system(size: 13))
                        Image(systemName: "wifi").font(.system(size: 13, weight: .semibold))
                        Image(systemName: "battery.75percent").font(.system(size: 15))
                        Image(systemName: "magnifyingglass").font(.system(size: 13, weight: .semibold))
                        Image(systemName: "switch.2").font(.system(size: 13, weight: .semibold))
                        Text("Fri 11 Dec  14:07").font(.system(size: 13.5))
                    }
                    .foregroundStyle(.white)
                    .frame(height: menuBar)
                    .offset(x: width - 380)
                }
            }
            .frame(width: width, height: height, alignment: .topLeading)
        }
    }

    // MARK: sheets and files

    static func contactSheet(_ stills: [(String, CGImage)], title: String) -> CGImage? {
        guard !stills.isEmpty else { return nil }
        let tileW: CGFloat = 560, tileH = tileW * CGFloat(stills[0].1.height) / CGFloat(stills[0].1.width)
        let cols = 3
        let view = VStack(alignment: .leading, spacing: 14) {
            Text(title).font(.system(size: 22, weight: .semibold)).foregroundStyle(.white)
            let rows = stride(from: 0, to: stills.count, by: cols).map { Array(stills[$0..<min($0 + cols, stills.count)]) }
            ForEach(Array(rows.enumerated()), id: \.offset) { _, row in
                HStack(spacing: 14) {
                    ForEach(Array(row.enumerated()), id: \.offset) { _, s in
                        VStack(alignment: .leading, spacing: 6) {
                            Image(decorative: s.1, scale: 2).resizable().frame(width: tileW, height: tileH)
                                .clipShape(RoundedRectangle(cornerRadius: 6))
                            Text(s.0).font(.system(size: 13, weight: .medium)).foregroundStyle(.white.opacity(0.75))
                        }
                    }
                }
            }
        }
        .padding(24)
        .background(Color(white: 0.07))
        let r = ImageRenderer(content: view)
        r.scale = 2
        return r.cgImage
    }

    static func write(_ img: CGImage, to url: URL) {
        let rep = NSBitmapImageRep(cgImage: img)
        try? rep.representation(using: .png, properties: [:])?.write(to: url)
    }

    /// Frames -> MP4 through an ffmpeg pipe (raw RGBA), or a frame contact sheet without ffmpeg.
    @MainActor final class ClipWriter {
        let url: URL
        let fps: Double
        private var proc: Process?
        private var pipe: Pipe?
        private var size: (Int, Int)?
        private var thumbs: [CGImage] = []
        private var n = 0
        private let ffmpeg: String?

        init(url: URL, ffmpeg: String?, fps: Double) { self.url = url; self.ffmpeg = ffmpeg; self.fps = fps }

        func add(_ img: CGImage) {
            n += 1
            guard let ff = ffmpeg else {
                if n % Int(max(1, fps / 6)) == 0 { thumbs.append(img) }
                return
            }
            if proc == nil {
                size = (img.width, img.height)
                let p = Process()
                p.executableURL = URL(fileURLWithPath: ff)
                p.arguments = ["-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "\(img.width)x\(img.height)",
                               "-r", "\(Int(fps))", "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                               "-pix_fmt", "yuv420p", "-movflags", "+faststart", url.path + ".mp4"]
                let pp = Pipe()
                p.standardInput = pp
                try? p.run()
                proc = p
                pipe = pp
            }
            guard let (w, h) = size, img.width == w, img.height == h else { return }
            var data = Data(count: w * h * 4)
            data.withUnsafeMutableBytes { buf in
                guard let ctx = CGContext(data: buf.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                          space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                          bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return }
                ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
            }
            pipe?.fileHandleForWriting.write(data)
        }

        func finish() {
            if let p = proc {
                try? pipe?.fileHandleForWriting.close()
                p.waitUntilExit()
                proc = nil
                return
            }
            if !thumbs.isEmpty {
                let stills = thumbs.enumerated().map { (String(format: "%.2f s", Double($0.offset) / 6), $0.element) }
                if let s = NotchRender.contactSheet(stills, title: url.lastPathComponent) {
                    NotchRender.write(s, to: url.appendingPathExtension("png"))
                }
                thumbs = []
            }
        }
    }
}
