import AppKit
import InkyCore
import QuartzCore
import WebKit

/// A borderless panel that never becomes key: click-through, joins every Space, floats over
/// full-screen apps.
final class InkyPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

/// Inky on the desktop: a transparent WKWebView of /?overlay=1 in a click-through panel that
/// moves with the session: corner when calm, perched on the off-task window when you slip,
/// big and centred over a dimmed screen at level 3, centre-bottom for a phone slip.
@MainActor
final class OverlayController: NSObject, WKNavigationDelegate {
    private let url: URL
    private var panel: InkyPanel?
    private var dimWindow: NSWindow?
    private var webView: WKWebView?
    private var director = OverlayDirector()
    private var current: OverlayPlan?
    private var dimShown = false
    private var retry: Timer?
    private(set) var enabled: Bool

    init(baseURL: URL, enabled: Bool) {
        var c = URLComponents(url: baseURL, resolvingAgainstBaseURL: false)!
        c.path = "/"
        c.queryItems = [URLQueryItem(name: "overlay", value: "1")]
        url = c.url!
        self.enabled = enabled
        super.init()
    }

    // MARK: windows

    private func makePanel() -> InkyPanel {
        let p = InkyPanel(contentRect: CGRect(x: 0, y: 0, width: 140, height: 170),
                          styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        p.isFloatingPanel = true
        p.level = NSWindow.Level(rawValue: NSWindow.Level.floating.rawValue + 1)
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        p.backgroundColor = .clear
        p.isOpaque = false
        p.hasShadow = false
        p.ignoresMouseEvents = true
        p.hidesOnDeactivate = false
        p.becomesKeyOnlyIfNeeded = true
        p.isReleasedWhenClosed = false
        p.animationBehavior = .none
        p.title = "Inky overlay"

        let config = WKWebViewConfiguration()
        config.mediaTypesRequiringUserActionForPlayback = []
        config.suppressesIncrementalRendering = true
        // Tell the page it lives inside the app (it can hide its own controls), and give it
        // hooks the app calls: window.dispatchEvent(new CustomEvent('inky:listening' | 'inky:heard')).
        config.userContentController.addUserScript(WKUserScript(
            source: "window.__INKY_NATIVE__ = true; document.documentElement.classList.add('inky-native');",
            injectionTime: .atDocumentStart, forMainFrameOnly: true))
        let wv = WKWebView(frame: p.contentView!.bounds, configuration: config)
        wv.autoresizingMask = [.width, .height]
        wv.setValue(false, forKey: "drawsBackground")       // transparent page background
        wv.underPageBackgroundColor = .clear
        wv.navigationDelegate = self
        p.contentView = wv
        webView = wv
        wv.load(URLRequest(url: url))
        return p
    }

    private func makeDim() -> NSWindow {
        let w = NSWindow(contentRect: .zero, styleMask: [.borderless], backing: .buffered, defer: false)
        w.level = .floating
        w.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        w.backgroundColor = .black
        w.isOpaque = false
        w.hasShadow = false
        w.ignoresMouseEvents = true
        w.alphaValue = 0
        w.isReleasedWhenClosed = false
        w.animationBehavior = .none
        return w
    }

    func setEnabled(_ on: Bool) {
        enabled = on
        if !on {
            panel?.orderOut(nil)
            hideDim(animated: false)
            // Free the WebContent process (8 GB machine); rebuilt when switched back on.
            webView?.navigationDelegate = nil
            panel?.contentView = nil
            webView = nil
            panel = nil
            current = nil
        }
    }

    /// The server just came up (or back): reload so the page isn't stuck on an error.
    func reload() { webView?.load(URLRequest(url: url)) }

    // MARK: placement

    func update(state: StateSnapshot?, frontWindowAX: CGRect?) {
        guard enabled else { return }
        let screens = NSScreen.screens.map { ScreenInfo(frame: $0.frame, visible: $0.visibleFrame) }
        let mainIndex = NSScreen.main.flatMap { m in NSScreen.screens.firstIndex(of: m) } ?? 0
        let plan = director.plan(state: state, frontWindowAX: frontWindowAX, screens: screens,
                                 mainScreen: mainIndex, now: ProcessInfo.processInfo.systemUptime)
        apply(plan)
    }

    private func apply(_ plan: OverlayPlan) {
        let p = panel ?? makePanel()
        panel = p
        let first = current == nil
        let modeChanged = current?.mode != plan.mode
        let moved = current.map { !close($0.frame, plan.frame) } ?? true
        current = plan

        if plan.dim != nil { showDim(on: plan.dim!) } else { hideDim(animated: true) }

        if first {
            p.setFrame(plan.frame, display: true)
            p.alphaValue = 0
            p.orderFrontRegardless()
            NSAnimationContext.runAnimationGroup { ctx in
                ctx.duration = 0.5
                p.animator().alphaValue = 1
            }
            return
        }
        if !p.isVisible { p.orderFrontRegardless() }
        guard moved else { return }
        NSAnimationContext.runAnimationGroup { ctx in
            if modeChanged {
                // A hop: quick, with a little overshoot, like a drop landing.
                ctx.duration = plan.mode == .nuclear ? 0.55 : 0.48
                ctx.timingFunction = CAMediaTimingFunction(controlPoints: 0.34, 1.32, 0.64, 1)
            } else {
                ctx.duration = 0.22                       // re-anchoring to a moving window
                ctx.timingFunction = CAMediaTimingFunction(name: .easeOut)
            }
            ctx.allowsImplicitAnimation = true
            p.animator().setFrame(plan.frame, display: true)
        }
    }

    private func close(_ a: CGRect, _ b: CGRect) -> Bool {
        abs(a.minX - b.minX) < 1 && abs(a.minY - b.minY) < 1 && abs(a.width - b.width) < 1 && abs(a.height - b.height) < 1
    }

    private func showDim(on frame: CGRect) {
        let d = dimWindow ?? makeDim()
        dimWindow = d
        if d.frame != frame { d.setFrame(frame, display: false) }
        if !dimShown {
            dimShown = true
            d.orderFrontRegardless()
            panel?.orderFrontRegardless()                 // Inky above the dim
            NSAnimationContext.runAnimationGroup { ctx in
                ctx.duration = 0.6
                d.animator().alphaValue = 0.35
            }
        }
    }

    private func hideDim(animated: Bool) {
        guard dimShown, let d = dimWindow else { return }
        dimShown = false
        if !animated { d.alphaValue = 0; d.orderOut(nil); return }
        NSAnimationContext.runAnimationGroup({ ctx in
            ctx.duration = 0.5
            d.animator().alphaValue = 0
        }, completionHandler: {
            Task { @MainActor [weak self] in
                if self?.dimShown == false { d.orderOut(nil) }
            }
        })
    }

    // MARK: page hooks

    func send(event: String, detail: [String: Any]) {
        guard let wv = webView,
              let json = try? JSONSerialization.data(withJSONObject: detail),
              let s = String(data: json, encoding: .utf8) else { return }
        wv.evaluateJavaScript("window.dispatchEvent(new CustomEvent('\(event)', {detail: \(s)}))", completionHandler: nil)
    }

    // MARK: WKNavigationDelegate: keep retrying while the server is down

    nonisolated func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        MainActor.assumeIsolated { scheduleRetry() }
    }

    nonisolated func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        MainActor.assumeIsolated { scheduleRetry() }
    }

    nonisolated func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        MainActor.assumeIsolated { reload() }
    }

    private func scheduleRetry() {
        retry?.invalidate()
        retry = Timer.scheduledTimer(withTimeInterval: 2, repeats: false) { [weak self] _ in
            MainActor.assumeIsolated { self?.reload() }
        }
    }
}
