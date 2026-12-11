import AppKit

// `Inky --render-icon <dir>` writes the app icon's .iconset PNGs (build.sh) and exits.
let args = CommandLine.arguments
if args.count >= 3, args[1] == "--render-icon" {
    MainActor.assumeIsolated {
        Glyph.writeIconset(to: URL(fileURLWithPath: args[2]))
    }
    exit(0)
}
if args.count >= 3, args[1] == "--render-glyphs" {     // review aid: every menu-bar state as PNG
    MainActor.assumeIsolated {
        Glyph.writeGlyphSheet(to: URL(fileURLWithPath: args[2]))
    }
    exit(0)
}

if args.count >= 3, args[1] == "--selftest-talk" {    // POST a synthetic 1.2 s, 48 kHz clip to <base>/talk
    exit(PushToTalk.selfTest(baseURL: URL(string: args[2])!) ? 0 : 1)
}

MainActor.assumeIsolated {
    let app = NSApplication.shared
    let delegate = AppDelegate()
    app.delegate = delegate
    app.setActivationPolicy(.accessory)
    withExtendedLifetime(delegate) { app.run() }
}
