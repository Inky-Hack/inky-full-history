import AppKit
import ApplicationServices
import InkyCore

/// What the Accessibility API says about an app's focused window. Plain values only, so it
/// can cross threads; AXUIElements never leave AXReader.
struct FrontWindow: Sendable, Equatable {
    var pid: pid_t
    var app: String
    var bundleID: String
    var title: String
    var frameAX: CGRect?          // top-left origin, global
    var hasWindow: Bool
    var trusted: Bool
}

/// The frontmost app as NSWorkspace sees it (main thread), handed to the AX queue.
struct FrontApp: Sendable {
    var pid: pid_t
    var name: String
    var bundleID: String

    @MainActor static func current() -> FrontApp? {
        guard let a = NSWorkspace.shared.frontmostApplication else { return nil }
        return FrontApp(pid: a.processIdentifier, name: a.localizedName ?? "", bundleID: a.bundleIdentifier ?? "")
    }
}

enum AXReader {
    /// All AX calls happen here, so a hung app can never stall the UI.
    static let queue = DispatchQueue(label: "ai.formzo.inky.ax", qos: .userInitiated)

    static var trusted: Bool { AXIsProcessTrusted() }

    /// Show the system "allow Accessibility" prompt (only if not trusted yet).
    static func promptForTrust() {
        let opts = ["AXTrustedCheckOptionPrompt": true] as CFDictionary
        _ = AXIsProcessTrustedWithOptions(opts)
    }

    private static func attr(_ el: AXUIElement, _ name: String) -> CFTypeRef? {
        var v: CFTypeRef?
        return AXUIElementCopyAttributeValue(el, name as CFString, &v) == .success ? v : nil
    }

    private static func element(_ v: CFTypeRef?) -> AXUIElement? {
        guard let v, CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
        return (v as! AXUIElement)
    }

    /// The focused window of `pid` (its main window, else its first window).
    static func focusedWindowElement(pid: pid_t) -> AXUIElement? {
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 0.25)
        if let w = element(attr(app, kAXFocusedWindowAttribute)) { return w }
        if let w = element(attr(app, kAXMainWindowAttribute)) { return w }
        if let list = attr(app, kAXWindowsAttribute) as? [AnyObject], let first = list.first {
            return element(first)
        }
        return nil
    }

    static func frame(of w: AXUIElement) -> CGRect? {
        guard let pv = attr(w, kAXPositionAttribute), let sv = attr(w, kAXSizeAttribute),
              CFGetTypeID(pv) == AXValueGetTypeID(), CFGetTypeID(sv) == AXValueGetTypeID() else { return nil }
        var pt = CGPoint.zero, sz = CGSize.zero
        guard AXValueGetValue(pv as! AXValue, .cgPoint, &pt), AXValueGetValue(sv as! AXValue, .cgSize, &sz) else { return nil }
        return CGRect(origin: pt, size: sz)
    }

    static func read(_ app: FrontApp) -> FrontWindow {
        var out = FrontWindow(pid: app.pid, app: app.name, bundleID: app.bundleID, title: "", frameAX: nil,
                              hasWindow: false, trusted: trusted)
        guard out.trusted, let w = focusedWindowElement(pid: app.pid) else { return out }
        out.hasWindow = true
        if let minimised = attr(w, kAXMinimizedAttribute) as? Bool, minimised { out.hasWindow = false }
        out.title = (attr(w, kAXTitleAttribute) as? String) ?? ""
        out.frameAX = frame(of: w)
        return out
    }

    enum MinimiseResult: Sendable { case minimised, hidden, refused(String) }

    /// Minimise the focused window of `pid`, but only if its title is still `expectRawTitle`
    /// (the check and the act read the same element). Falls back to hiding the app when the
    /// window won't minimise (full-screen windows refuse).
    static func minimise(pid: pid_t, expectRawTitle: String) -> MinimiseResult {
        guard let w = focusedWindowElement(pid: pid) else { return .refused("nothing focused") }
        let title = (attr(w, kAXTitleAttribute) as? String) ?? ""
        if title != expectRawTitle { return .refused("front window changed") }
        let err = AXUIElementSetAttributeValue(w, kAXMinimizedAttribute as CFString, kCFBooleanTrue)
        for _ in 0..<5 {
            if (attr(w, kAXMinimizedAttribute) as? Bool) == true { return .minimised }
            usleep(60_000)
        }
        if let running = NSRunningApplication(processIdentifier: pid), running.hide() {
            return .hidden
        }
        return .refused("window refused to minimise (AXError \(err.rawValue))")
    }
}
