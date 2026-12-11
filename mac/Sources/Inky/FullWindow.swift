import AppKit
import WebKit

/// The full Inky page in a normal, resizable window. The web view is torn down on close so
/// its WebContent process doesn't sit in memory.
@MainActor
final class FullWindow: NSObject, NSWindowDelegate, WKUIDelegate {
    private let url: URL
    private var window: NSWindow?

    init(url: URL) { self.url = url }

    var isOpen: Bool { window?.isVisible == true }

    func show() {
        let w = window ?? make()
        window = w
        if !(w.contentView is WKWebView) { w.contentView = makeWebView() }
        NSApp.activate()
        w.makeKeyAndOrderFront(nil)
    }

    private func make() -> NSWindow {
        let w = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 1120, height: 760),
                         styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                         backing: .buffered, defer: false)
        w.title = "Inky"
        w.titlebarAppearsTransparent = true
        w.minSize = NSSize(width: 380, height: 520)
        w.isReleasedWhenClosed = false
        w.collectionBehavior = [.fullScreenPrimary]
        w.backgroundColor = NSColor(srgbRed: 0.98, green: 0.98, blue: 0.98, alpha: 1)
        w.setFrameAutosaveName("InkyFullWindow")
        if !w.setFrameUsingName("InkyFullWindow") { w.center() }
        w.delegate = self
        return w
    }

    private func makeWebView() -> WKWebView {
        let config = WKWebViewConfiguration()
        config.mediaTypesRequiringUserActionForPlayback = []
        config.userContentController.addUserScript(WKUserScript(
            source: "window.__INKY_NATIVE__ = true; document.documentElement.classList.add('inky-native');",
            injectionTime: .atDocumentStart, forMainFrameOnly: true))
        let wv = WKWebView(frame: .zero, configuration: config)
        wv.uiDelegate = self
        wv.load(URLRequest(url: url))
        return wv
    }

    /// The page's own push-to-talk button: grant the mic to the local Inky page without a
    /// second WebKit prompt (macOS still asks once for Inky.app itself).
    nonisolated func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                             initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                             decisionHandler: @escaping @MainActor @Sendable (WKPermissionDecision) -> Void) {
        MainActor.assumeIsolated {
            let local = ["127.0.0.1", "localhost"].contains(origin.host)
            decisionHandler(local ? .grant : .prompt)
        }
    }

    func windowWillClose(_ notification: Notification) {
        window?.contentView = NSView()
    }
}
