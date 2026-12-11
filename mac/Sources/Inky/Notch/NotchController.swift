import AppKit
import InkyCore
import QuartzCore
import SwiftUI

/// The borderless panel that sits exactly on the notch.
final class NotchPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

/// Clicks land here only while the pointer is over Inky's visible shape (see hover polling).
final class NotchHostingView: NSHostingView<NotchLiveView> {
    var onClick: (() -> Void)?
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { onClick?() }
    override func rightMouseDown(with event: NSEvent) {}
}

/// Inky's home: the notch. One host panel over the notch and the room below it, a separate
/// full-screen click-through dim layer for level 3, a display link that runs only while
/// something moves, and the variant chosen in the menu.
@MainActor
final class NotchController: NSObject {
    static let panelSize = CGSize(width: 1120, height: 540)
    static let level = NSWindow.Level(rawValue: NSWindow.Level.mainMenu.rawValue + 2)   // over the menu bar, under menus and alerts

    private(set) var enabled: Bool
    private(set) var showcaseRunning = false
    var variant: NotchVariant {
        didSet {
            UserDefaults.standard.set(variant.rawValue, forKey: "NotchStyle")
            model.variant = variant
            wake()
        }
    }
    var onClick: ((NotchMode) -> Void)?
    var onShowcaseEnd: (() -> Void)?
    /// Live microphone level 0...1 while listening (push-to-talk), sampled once per frame.
    var micSource: (() -> Double)?

    private let model: NotchModel
    private var director = NotchDirector()
    private var panel: NotchPanel?
    private var host: NotchHostingView?
    private var dim: NSWindow?
    private var link: CADisplayLink?
    private var lastStamp: CFTimeInterval = 0
    private var metrics: NotchMetrics
    private var panelFrame: CGRect = .zero
    private var showcase: (driver: ShowcaseDriver, start: CFTimeInterval)?
    private var hoverTimer: Timer?
    private var hovering = false
    private var lastInput: NotchInput?
    private var observers: [NSObjectProtocol] = []
    private var currentRate = 0

    static func savedVariant() -> NotchVariant {
        UserDefaults.standard.string(forKey: "NotchStyle").flatMap(NotchVariant.init(rawValue:)) ?? .ink
    }

    init(variant: NotchVariant, enabled: Bool) {
        self.variant = variant
        self.enabled = enabled
        metrics = Self.currentMetrics()
        let pf = NotchGeometry.panelFrame(for: metrics, size: Self.panelSize, scale: Self.scale())
        model = NotchModel(variant: variant, notch: NotchGeometry.toLocal(metrics.notch, panel: pf), panel: pf.size,
                           hardware: metrics.hardware)
        panelFrame = pf
        super.init()
        model.reduceMotion = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        let nc = NotificationCenter.default
        observers.append(nc.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil,
                                        queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.screensChanged() }
        })
        observers.append(NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated {
                self?.model.reduceMotion = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
                self?.wake()
            }
        })
        if enabled { show() }
    }

    // MARK: screens

    /// The built-in display if it has a notch, else the primary (menu-bar) screen.
    static func targetScreen() -> NSScreen? {
        let screens = NSScreen.screens
        let builtin = screens.first { s in
            guard let id = s.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? CGDirectDisplayID else { return false }
            return CGDisplayIsBuiltin(id) != 0
        }
        if let b = builtin, b.safeAreaInsets.top > 0 { return b }
        return screens.first { $0.safeAreaInsets.top > 0 } ?? screens.first
    }

    static func scale() -> CGFloat { targetScreen()?.backingScaleFactor ?? 2 }

    static func currentMetrics() -> NotchMetrics {
        guard let s = targetScreen() else {
            return NotchRender.metrics
        }
        let menuBar = s.frame.maxY - s.visibleFrame.maxY
        return NotchGeometry.metrics(screen: s.frame, safeAreaTop: s.safeAreaInsets.top, auxLeft: s.auxiliaryTopLeftArea,
                                     auxRight: s.auxiliaryTopRightArea,
                                     menuBarHeight: menuBar > 0 ? menuBar : NSStatusBar.system.thickness,
                                     scale: s.backingScaleFactor)
    }

    private func screensChanged() {
        metrics = Self.currentMetrics()
        let pf = NotchGeometry.panelFrame(for: metrics, size: Self.panelSize, scale: Self.scale())
        panelFrame = pf
        model.setGeometry(notch: NotchGeometry.toLocal(metrics.notch, panel: pf), panel: pf.size, hardware: metrics.hardware)
        panel?.setFrame(pf, display: true)
        dim?.setFrame(metrics.screen, display: false)
        Log.info("notch: \(metrics.hardware ? "hardware" : "virtual") \(metrics.notch) on \(metrics.screen), panel \(pf)")
        wake()
    }

    // MARK: windows

    private func show() {
        if panel == nil { build() }
        panel?.orderFrontRegardless()
        wake()
    }

    private func build() {
        let p = NotchPanel(contentRect: panelFrame, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        p.level = Self.level
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        p.backgroundColor = .clear
        p.isOpaque = false
        p.hasShadow = false
        p.ignoresMouseEvents = true
        p.hidesOnDeactivate = false
        p.isReleasedWhenClosed = false
        p.animationBehavior = .none
        p.isMovable = false
        p.title = "Inky notch"
        let h = NotchHostingView(rootView: NotchLiveView(model: model))
        h.sizingOptions = []
        h.frame = CGRect(origin: .zero, size: panelFrame.size)
        h.autoresizingMask = [.width, .height]
        h.wantsLayer = true
        h.layer?.backgroundColor = .clear
        h.onClick = { [weak self] in self?.clicked() }
        p.contentView = h
        p.setFrame(panelFrame, display: false)
        panel = p
        host = h
        Log.info("notch: \(metrics.hardware ? "hardware" : "virtual") notch \(metrics.notch), panel \(panelFrame), \(variant.title)")

        let d = NSWindow(contentRect: metrics.screen, styleMask: [.borderless], backing: .buffered, defer: false)
        d.level = NSWindow.Level(rawValue: Self.level.rawValue - 1)
        d.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        d.backgroundColor = .black
        d.isOpaque = false
        d.hasShadow = false
        d.ignoresMouseEvents = true
        d.alphaValue = 0
        d.isReleasedWhenClosed = false
        d.animationBehavior = .none
        dim = d

        let l = h.displayLink(target: self, selector: #selector(step(_:)))
        l.add(to: .main, forMode: .common)
        l.isPaused = true
        link = l
    }

    func setEnabled(_ on: Bool) {
        enabled = on
        if on { show() } else {
            link?.isPaused = true
            panel?.orderOut(nil)
            dim?.orderOut(nil)
            hoverTimer?.invalidate()
            hoverTimer = nil
        }
    }

    func teardown() {
        link?.invalidate()
        link = nil
        hoverTimer?.invalidate()
        panel?.orderOut(nil)
        dim?.orderOut(nil)
        for o in observers {
            NotificationCenter.default.removeObserver(o)
            NSWorkspace.shared.notificationCenter.removeObserver(o)
        }
        observers = []
    }

    // MARK: input

    /// From the /state poller.
    func update(state: StateSnapshot?, serverDown: Bool, listening: Bool, frontWindowAX: CGRect?) {
        guard showcase == nil else { return }
        let primaryHeight = NSScreen.screens.first?.frame.height ?? metrics.screen.height
        let look = NotchGeometry.look(windowAX: frontWindowAX, primaryHeight: primaryHeight, metrics: metrics)
        let input = NotchInput(state: state, serverDown: serverDown, listening: listening, lookX: look, hover: hovering,
                               now: ProcessInfo.processInfo.systemUptime)
        lastInput = input
        model.apply(director.scene(input))
        wake()
    }

    func setMic(_ level: Double) {
        model.micLevel = level
    }

    // MARK: showcase

    func startShowcase() {
        if !enabled { show() }
        showcase = (ShowcaseDriver(), CACurrentMediaTime())
        showcaseRunning = true
        director = NotchDirector()
        Log.info("notch: showcase (\(variant.title))")
        wake()
    }

    func stopShowcase() {
        guard showcase != nil else { return }
        showcase = nil
        showcaseRunning = false
        director = NotchDirector()
        if let i = lastInput {
            model.apply(director.scene(NotchInput(state: i.state, serverDown: i.serverDown, listening: i.listening,
                                                  lookX: i.lookX, now: ProcessInfo.processInfo.systemUptime)))
        } else {
            model.apply(NotchScene())
        }
        if !enabled { setEnabled(false) }
        onShowcaseEnd?()
        wake()
    }

    // MARK: frames

    func wake() {
        guard let l = link, panel?.isVisible == true || showcase != nil else { return }
        if l.isPaused {
            lastStamp = 0
            l.isPaused = false
        }
        setRate(120)
    }

    private func setRate(_ r: Int) {
        guard r != currentRate, let l = link else { return }
        currentRate = r
        switch r {
        case 0: l.isPaused = true
        case ..<20: l.preferredFrameRateRange = CAFrameRateRange(minimum: 8, maximum: Float(r), preferred: Float(r))
        case ..<70: l.preferredFrameRateRange = CAFrameRateRange(minimum: 30, maximum: 60, preferred: 60)
        default: l.preferredFrameRateRange = CAFrameRateRange(minimum: 60, maximum: 120, preferred: 120)
        }
    }

    @objc private func step(_ l: CADisplayLink) {
        let now = l.timestamp
        let dt = lastStamp == 0 ? 1.0 / 60 : now - lastStamp
        lastStamp = now
        if let sc = showcase {
            let t = now - sc.start
            if t > Showcase.duration { stopShowcase(); return }
            sc.driver.update(model, at: t, hover: hovering)
        }
        if showcase == nil, let src = micSource, model.frame.scene.mode == .listening { model.micLevel = src() }
        var rate = model.tick(dt)
        if showcase != nil { rate = max(rate, 60) }
        let f = model.frame
        if let d = dim {
            let a = Double(f["dim"])
            if a > 0.002 {
                if !d.isVisible { d.orderFrontRegardless(); panel?.orderFrontRegardless() }
                if abs(d.alphaValue - a) > 0.002 { d.alphaValue = a }
            } else if d.isVisible {
                d.alphaValue = 0
                d.orderOut(nil)
            }
        }
        updateHoverPolling(f)
        if rate == 0 {
            currentRate = 0
            l.isPaused = true
        } else {
            setRate(rate)
        }
    }

    // MARK: pointer

    /// The pointer over Inky's visible shape: take clicks there and hold the line open.
    private func updateHoverPolling(_ f: NotchFrame) {
        let interactive = f.scene.mode.expanded || f.scene.mode == .report
        if interactive && hoverTimer == nil {
            let t = Timer(timeInterval: 1.0 / 12, repeats: true) { [weak self] _ in
                MainActor.assumeIsolated { self?.pollPointer() }
            }
            RunLoop.main.add(t, forMode: .common)
            hoverTimer = t
        } else if !interactive, let t = hoverTimer {
            t.invalidate()
            hoverTimer = nil
            setHover(false)
        }
    }

    private func pollPointer() {
        guard let p = panel else { return }
        let f = model.frame
        guard let local = NotchHit.rect(f) else { setHover(false); return }
        let r = NotchGeometry.toScreen(local, panel: p.frame)
        setHover(r.contains(NSEvent.mouseLocation))
    }

    private func setHover(_ on: Bool) {
        guard on != hovering else { return }
        hovering = on
        panel?.ignoresMouseEvents = !on
        if let i = lastInput, showcase == nil {
            let input = NotchInput(state: i.state, serverDown: i.serverDown, listening: i.listening, lookX: i.lookX,
                                   hover: on, now: ProcessInfo.processInfo.systemUptime)
            model.apply(director.scene(input))
            wake()
        }
    }

    private func clicked() {
        onClick?(model.frame.scene.mode)
    }
}

/// The clickable part of each variant: its visible shape's bounds, panel-local.
enum NotchHit {
    static func rect(_ f: NotchFrame) -> CGRect? {
        switch f.variant {
        case .island, .ink:
            let w = f["w"], h = f["h"]
            guard h > f.nh + 4 else { return nil }
            return CGRect(x: f.cx - w / 2, y: 0, width: w, height: h + (f.variant == .ink ? 70 : 0))
        case .peek:
            let w = f["cardW"], h = f["cardH"]
            guard w > 20, h > 20 else { return nil }
            return CGRect(x: f["cardX"], y: f["cardY"], width: w, height: h).insetBy(dx: -30, dy: -30)
        }
    }
}
