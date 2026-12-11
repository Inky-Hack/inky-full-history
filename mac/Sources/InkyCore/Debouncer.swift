import Foundation

/// Port of watcher/laptop.py `Debouncer`: emit an activity once it has been seen on `stable`
/// consecutive polls ("Loading…" and friends need `transient`).
///
/// feed(nil) is an ignored window (Dock, desktop, Inky's own window). It resets the candidate
/// AND what was last sent, so coming back to the same window posts it again (the server may
/// have relabelled it meanwhile). feed(nil, away: true) is Inky's own window: after `stable`
/// such polls in a row it returns `.away`, once per away stretch.
public struct Debouncer: Sendable {
    public enum Emit: Equatable, Sendable {
        case post(Activity)
        case away
    }

    public static let stablePolls = 2
    public static let transientPolls = 4

    public var stable: Int
    public var transient: Int
    var pending: Activity?
    var count = 0
    var sent: Activity?
    var awayCount = 0
    var awaySent = false

    public init(stable: Int = Debouncer.stablePolls, transient: Int = Debouncer.transientPolls) {
        self.stable = stable
        self.transient = transient
    }

    public mutating func feed(_ key: Activity?, away: Bool = false) -> Emit? {
        guard let key else {
            pending = nil; count = 0; sent = nil
            awayCount = away ? awayCount + 1 : 0
            if away && awayCount >= stable && !awaySent {
                awaySent = true
                return .away
            }
            return nil
        }
        awayCount = 0
        if key == pending {
            count += 1
        } else {
            pending = key; count = 1
        }
        let need = TitleRules.isTransient(key.title) ? transient : stable
        if count >= need && key != sent {
            sent = key; awaySent = false
            return .post(key)
        }
        return nil
    }
}

/// Port of watcher/enforce.py's matching: is the live window still the one the server judged?
public enum WindowMatch {
    public static let minPrefix = 10
    static let countRe = Rx(#"^\(\d+\+?\)\s*"#)
    static let ellipsisRe = Rx(#"(?:\.\.\.|…)\s*$"#)

    static func norm(_ title: String) -> String {
        var t = TitleRules.normaliseSpaces(title).lowercased()
        t = countRe.sub(t)
        return TitleRules.strip(ellipsisRe.sub(t))
    }

    /// Equal after normalising, or one is a truncation of the other (at least minPrefix chars).
    public static func titlesMatch(_ live: String, _ expected: String) -> Bool {
        let a = norm(live), b = norm(expected)
        if a == b { return true }
        let (short, long) = a.count <= b.count ? (a, b) : (b, a)
        return short.count >= minPrefix && long.hasPrefix(short)
    }

    /// `obs` is observe()'s (friendly app, clean title). nil expectations are not checked.
    public static func matches(_ obs: Activity?, expectApp: String?, expectTitle: String?) -> Bool {
        guard let obs else { return false }
        if let expectApp, TitleRules.friendlyApp(expectApp).lowercased() != obs.app.lowercased() { return false }
        if let expectTitle,
           !titlesMatch(obs.title, TitleRules.cleanTitle(expectTitle, app: expectApp ?? obs.app)) { return false }
        return true
    }
}

/// The /minimise decision, without touching any window: may we minimise what is in front?
public enum EnforceDecision {
    public struct Front: Sendable {
        public var app: String          // localizedName / process name
        public var bundleID: String
        public var title: String        // raw AX title
        public var isOwn: Bool          // a window of Inky.app itself
        public var hasWindow: Bool
        public init(app: String, bundleID: String = "", title: String, isOwn: Bool = false, hasWindow: Bool = true) {
            self.app = app; self.bundleID = bundleID; self.title = title; self.isOwn = isOwn; self.hasWindow = hasWindow
        }
    }

    /// -> (go, reason). Refuses nothing-focused, Inky's own windows, the Finder desktop, system UI,
    /// and a front window that isn't the expected one.
    public static func decide(_ front: Front?, expectApp: String?, expectTitle: String?) -> (go: Bool, reason: String) {
        guard let front, front.hasWindow else { return (false, "nothing focused") }
        if front.isOwn || TitleRules.isSelf(exe: front.app, title: front.title)
            || TitleRules.selfRe.test(front.app) {
            return (false, "inky's own window")
        }
        if TitleRules.ignoreBundleIDs.contains(front.bundleID) { return (false, "system ui") }
        if front.bundleID == "com.apple.finder" && TitleRules.strip(front.title).isEmpty {
            return (false, "finder desktop")
        }
        guard let obs = TitleRules.observe(exe: front.app, title: front.title) else {
            return (false, "ignored window")
        }
        if !WindowMatch.matches(obs, expectApp: expectApp, expectTitle: expectTitle) {
            let want = "\(expectApp ?? "*") | \(String((expectTitle ?? "*").prefix(60)))"
            return (false, "front is \(obs.app) | \(String(obs.title.prefix(60))), expected \(want)")
        }
        return (true, "\(obs.app) | \(String(obs.title.prefix(80)))")
    }
}
