import AppKit
import InkyCore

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

if args.count >= 3, args[1] == "--render-notch" {     // review aid: every notch state and three transitions, offscreen
    let code = MainActor.assumeIsolated { NotchRender.run(args: Array(args.dropFirst(2))) }
    exit(code)
}

if args.count >= 3, args[1] == "--selftest-talk" {    // POST a synthetic 1.2 s, 48 kHz clip to <base>/talk
    exit(PushToTalk.selfTest(baseURL: URL(string: args[2])!) ? 0 : 1)
}

if args.count >= 2, args[1] == "--showcase" {          // the scripted notch tour, then quit; never touches the server
    AppDelegate.showcaseOnly = args.count >= 3 ? (NotchVariant(loose: args[2]) ?? .ink) : MainActor.assumeIsolated {
        NotchController.savedVariant()
    }
}

MainActor.assumeIsolated {
    let app = NSApplication.shared
    let delegate = AppDelegate()
    app.delegate = delegate
    app.setActivationPolicy(.accessory)
    withExtendedLifetime(delegate) { app.run() }
}
