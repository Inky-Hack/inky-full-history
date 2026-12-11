import Foundation

/// A compiled, immutable regular expression. NSRegularExpression is thread-safe once built.
struct Rx: @unchecked Sendable {
    let re: NSRegularExpression

    init(_ pattern: String, caseInsensitive: Bool = true) {
        // Patterns are compile-time constants; a bad one is a programming error.
        re = try! NSRegularExpression(pattern: pattern, options: caseInsensitive ? [.caseInsensitive] : [])
    }

    private func whole(_ s: String) -> NSRange { NSRange(s.startIndex..., in: s) }

    func sub(_ s: String, _ template: String = "") -> String {
        re.stringByReplacingMatches(in: s, options: [], range: whole(s), withTemplate: template)
    }

    func test(_ s: String) -> Bool { re.firstMatch(in: s, options: [], range: whole(s)) != nil }

    /// Capture group `n` of the first match, or nil.
    func group(_ s: String, _ n: Int) -> String? {
        guard let m = re.firstMatch(in: s, options: [], range: whole(s)),
              let r = Range(m.range(at: n), in: s) else { return nil }
        return String(s[r])
    }
}

/// Port of the pure parts of watcher/laptop.py: clean_title, friendly_app, is_ignored,
/// is_self, is_transient, observe. Same inputs give the same outputs (see the parity tests,
/// which reuse tests/test_watcher.py's cases), so the judge sees the same titles whichever
/// watcher posted them.
public enum TitleRules {
    // Our own page. Whole words only, so "Pinky" or "Gremlins (1984) - Netflix" still count.
    static let selfRe = Rx(#"\b(?:inky|gremlin)\b"#)

    // Invisible characters titles carry (Edge writes "Microsoft\u{200B} Edge").
    // U+200D (zero-width joiner) is kept: emoji sequences need it.
    static let invisible: Set<Unicode.Scalar> = ["\u{200B}", "\u{200E}", "\u{200F}", "\u{2060}", "\u{FEFF}"]

    static let dash = #"\s+[-–—]\s+"#
    static let strong = #"(?:Google\s+Chrome|Chromium|Microsoft\s+Edge(?:\s+(?:Beta|Dev|Canary))?|Mozilla\s+Firefox|Firefox\s+Developer\s+Edition)"#
    static let weak = #"(?:Brave|Opera|Vivaldi|Arc|Yandex|Waterfox|LibreWolf|Zen\s+Browser|Tor\s+Browser|Firefox)"#
    static let privateMode = #"(?:\s*\((?:Incognito|InPrivate|Private(?:\s+Browsing)?)\)|\s+Private\s+Browsing)?"#
    static let tail = "(?:" + dash + "[^-–—]{1,40})?"
    static let strongRe = Rx(dash + strong + privateMode + tail + #"\s*$"#)
    static let weakRe = Rx(dash + weak + privateMode + tail + #"\s*$"#)
    static let bareRe = Rx(#"^\s*(?:"# + strong + "|" + weak + ")" + privateMode + tail + #"\s*$"#)
    static let morePagesRe = Rx(#"^(.*?)\s+and\s+\d+\s+more\s+(?:pages?|tabs?)(?:"# + dash + ".*)?$")

    static let profileRe: Rx = {
        var profiles = ["Personal", "Work", "School", "Default", "Guest", #"Profile\s*\d+"#, #"\[?InPrivate\]?"#,
                        "Incognito", #"Private(?:\s+Browsing)?"#]
        let env = ProcessInfo.processInfo.environment
        for key in ["GREMLIN_BROWSER_PROFILES", "INKY_BROWSER_PROFILES"] {
            for p in (env[key] ?? "").split(separator: ",") {
                let t = p.trimmingCharacters(in: .whitespaces)
                if !t.isEmpty { profiles.append(NSRegularExpression.escapedPattern(for: t)) }
            }
        }
        return Rx(dash + "(?:" + profiles.joined(separator: "|") + #")\s*$"#)
    }()

    static let stateRe = Rx(dash + #"(?:Audio\s+playing|Audio\s+muted|Camera\s+or\s+microphone\s+recording|"#
        + #"Camera\s+recording|Microphone\s+recording|Sharing\s+(?:this\s+tab|your\s+screen)|"#
        + #"Network\s+error|Crashed|Bluetooth\s+device\s+connected|Pinned)\s*$"#)

    public static let browserApps: Set<String> = [
        "Chrome", "Edge", "Firefox", "Brave", "Opera", "Vivaldi", "Arc", "Safari", "Chromium",
        "Yandex", "Waterfox", "LibreWolf", "Zen", "Tor Browser",
    ]

    /// Python's `" ".join(s.split())`: collapse every whitespace run, trim the ends.
    static func normaliseSpaces(_ s: String) -> String {
        s.split(whereSeparator: { $0.isWhitespace }).joined(separator: " ")
    }

    static func stripInvisible(_ s: String) -> String {
        var out = String.UnicodeScalarView()
        out.append(contentsOf: s.unicodeScalars.filter { !invisible.contains($0) })
        return String(out)
    }

    static func strip(_ s: String) -> String { s.trimmingCharacters(in: .whitespacesAndNewlines) }

    // MARK: clean_title

    /// Window title -> the "Page - Site" form the judge was trained on.
    /// `app` (exe or friendly name) is optional; if given and not a browser, the title is only normalised.
    public static func cleanTitle(_ raw: String?, app: String? = nil) -> String {
        let t = normaliseSpaces(stripInvisible(raw ?? ""))
        if t.isEmpty { return "" }
        if let app, !app.isEmpty, !browserApps.contains(friendlyApp(app)) {
            return t
        }
        if bareRe.test(t) { return "New Tab" }
        var cut = strongRe.sub(t)
        if cut == t { cut = weakRe.sub(t) }
        if cut == t { return t }
        if let g = morePagesRe.group(cut, 1) { cut = g }
        for _ in 0..<3 {
            let next = stateRe.sub(profileRe.sub(cut))
            if next == cut { break }
            cut = next
        }
        let out = strip(cut)
        return out.isEmpty ? "New Tab" : out
    }

    // MARK: friendly_app

    public static let names: [String: String] = [
        // browsers
        "chrome": "Chrome", "google chrome": "Chrome", "chromium": "Chromium", "msedge": "Edge",
        "microsoft edge": "Edge", "firefox": "Firefox", "brave": "Brave", "brave browser": "Brave",
        "opera": "Opera", "opera gx": "Opera", "launcher": "Opera", "vivaldi": "Vivaldi", "arc": "Arc",
        "safari": "Safari", "browser": "Yandex", "zen": "Zen", "waterfox": "Waterfox", "librewolf": "LibreWolf",
        // work
        "code": "Code", "code - insiders": "Code", "visual studio code": "Code", "cursor": "Cursor",
        "devenv": "Visual Studio", "idea64": "IntelliJ IDEA", "pycharm64": "PyCharm", "pycharm": "PyCharm",
        "webstorm64": "WebStorm", "clion64": "CLion", "sublime_text": "Sublime Text", "notepad++": "Notepad++",
        "notepad": "Notepad", "textedit": "TextEdit", "rstudio": "RStudio", "matlab": "MATLAB",
        "stata": "Stata", "statamp-64": "Stata", "stata-64": "Stata", "spss": "SPSS", "stats": "SPSS",
        "jupyter-lab": "JupyterLab", "python": "Python", "pythonw": "Python",
        "winword": "Word", "microsoft word": "Word", "powerpnt": "PowerPoint", "microsoft powerpoint": "PowerPoint",
        "excel": "Excel", "microsoft excel": "Excel", "onenote": "OneNote", "microsoft onenote": "OneNote",
        "outlook": "Outlook", "olk": "Outlook", "microsoft outlook": "Outlook", "hxoutlook": "Mail",
        "ms-teams": "Teams", "msteams": "Teams", "teams": "Teams", "microsoft teams": "Teams",
        "figma": "Figma", "notion": "Notion", "obsidian": "Obsidian", "zotero": "Zotero", "mendeley": "Mendeley",
        "kindle": "Kindle", "acrord32": "Acrobat", "acrobat": "Acrobat", "foxitpdfreader": "Foxit Reader",
        "sumatrapdf": "SumatraPDF", "preview": "Preview", "pages": "Pages", "keynote": "Keynote", "numbers": "Numbers",
        "anki": "Anki", "zoom": "Zoom", "zoom.us": "Zoom", "chatgpt": "ChatGPT", "claude": "Claude",
        "photoshop": "Photoshop", "illustrator": "Illustrator", "blender": "Blender", "obs64": "OBS",
        "mspaint": "Paint", "paint": "Paint", "snippingtool": "Snipping Tool",
        // terminals
        "windowsterminal": "Terminal", "wt": "Terminal", "cmd": "Terminal", "powershell": "Terminal",
        "pwsh": "Terminal", "conhost": "Terminal", "openconsole": "Terminal", "terminal": "Terminal",
        "iterm2": "Terminal", "ghostty": "Terminal", "warp": "Terminal", "alacritty": "Terminal",
        "wezterm-gui": "Terminal", "kitty": "Terminal",
        // system
        "explorer": "File Explorer", "finder": "Finder", "systemsettings": "Settings",
        "applicationframehost": "Settings", "system settings": "Settings", "system preferences": "Settings",
        "taskmgr": "Task Manager", "calculatorapp": "Calculator", "calculator": "Calculator",
        "microsoft.photos": "Photos", "photos": "Photos", "calendar": "Calendar", "hxcalendarappimm": "Calendar",
        // fun and chat
        "spotify": "Spotify", "music": "Music", "vlc": "VLC", "netflix": "Netflix", "wwahost": "Netflix",
        "primevideo": "Prime Video", "disney+": "Disney+", "discord": "Discord", "slack": "Slack",
        "whatsapp": "WhatsApp", "whatsapp.root": "WhatsApp", "telegram": "Telegram", "signal": "Signal",
        "messenger": "Messenger", "messages": "Messages", "skype": "Skype", "steam": "Steam",
        "steamwebhelper": "Steam", "epicgameslauncher": "Epic Games", "battle.net": "Battle.net",
        "leagueclientux": "League of Legends", "leagueclient": "League of Legends",
        "league of legends": "League of Legends", "riotclientux": "Riot Client", "robloxplayerbeta": "Roblox",
        "minecraft": "Minecraft", "minecraftlauncher": "Minecraft", "twitch": "Twitch",
    ]
    static let friendlyValues = Set(names.values)

    /// "chrome.exe" -> "Chrome", "Google Chrome" -> "Chrome", "Obsidian.exe" -> "Obsidian".
    public static func friendlyApp(_ exe: String?) -> String {
        var name = strip(exe ?? "")
        if name.lowercased().hasSuffix(".exe") { name = String(name.dropLast(4)) }
        if name.isEmpty { return "Unknown" }
        if let hit = names[name.lowercased()] { return hit }
        if friendlyValues.contains(name) { return name }
        if name.contains(where: { $0.isUppercase }) { return name }
        return name.prefix(1).uppercased() + name.dropFirst()
    }

    // MARK: ignore rules

    static let ignoreTitles: Set<String> = Set([
        "", "Program Manager", "Task Switching", "Task View", "Start", "Search", "Cortana",
        "Action center", "Notification Center", "Quick settings", "New notification", "Snap Assist",
        "Windows Shell Experience Host", "Windows Default Lock Screen", "Windows Input Experience",
        "System tray overflow window.", "Volume Control", "DesktopWindowXamlSource", "Shell Handwriting Canvas",
        // macOS
        "Dock", "Spotlight", "Control Center", "Notification Centre", "Window Server", "loginwindow",
    ].map { $0.lowercased() })

    static let ignoreExes: Set<String> = [
        "searchhost.exe", "searchapp.exe", "searchui.exe", "startmenuexperiencehost.exe",
        "shellexperiencehost.exe", "shellhost.exe", "lockapp.exe", "textinputhost.exe",
        "screenclippinghost.exe", "lockscreen.exe", "dwm.exe",
        // macOS process names
        "dock", "spotlight", "loginwindow", "screensaverengine", "control center", "controlcenter",
        "notification center", "notificationcenter", "systemuiserver", "window server",
    ]

    static let ignoreClasses: Set<String> = [
        "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "MultitaskingViewFrame",
        "TaskSwitcherWnd", "TaskSwitcherOverlayWnd", "XamlExplorerHostIslandWindow", "ForegroundStaging",
        "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland", "Windows.UI.Core.CoreWindow",
        "#32768", "SysShadow", "tooltips_class32",
    ]

    /// macOS-only addition (localised names vary, bundle ids don't): transient system UI.
    public static let ignoreBundleIDs: Set<String> = [
        "com.apple.dock", "com.apple.Spotlight", "com.apple.controlcenter", "com.apple.notificationcenterui",
        "com.apple.loginwindow", "com.apple.systemuiserver", "com.apple.ScreenSaver.Engine",
        "com.apple.WindowManager", "com.apple.UserNotificationCenter", "com.apple.screencaptureui",
        "com.apple.SecurityAgent", "com.apple.coreservices.uiagent", "com.apple.accessibility.universalAccessAuthWarn",
    ]

    /// True for windows that must never become an event (or be minimised).
    public static func isIgnored(title: String, exe: String = "", cls: String = "") -> Bool {
        let t = strip(title)
        if ignoreTitles.contains(t.lowercased()) { return true }
        if selfRe.test(t) { return true }
        if ignoreExes.contains(strip(exe).lowercased()) { return true }
        return ignoreClasses.contains(cls)
    }

    /// Inky's own page in front: the user is looking at Inky, not working. Shell hosts are never "self".
    public static func isSelf(exe: String, title: String, cls: String = "") -> Bool {
        if ignoreExes.contains(strip(exe).lowercased()) || ignoreClasses.contains(cls) { return false }
        return selfRe.test(title)
    }

    /// Titles a page shows for a moment while loading.
    public static func isTransient(_ title: String) -> Bool {
        var t = strip(title).lowercased()
        while let last = t.last, last == "." || last == "…" { t.removeLast() }
        if ["loading", "untitled", "about:blank", "new tab", "youtube", "connecting"].contains(t) { return true }
        return t.hasPrefix("http://") || t.hasPrefix("https://") || t.hasPrefix("www.")
    }

    /// Raw reading -> (friendly app, clean title), or nil if it's not activity.
    public static func observe(exe: String, title: String, cls: String = "") -> Activity? {
        if isIgnored(title: title, exe: exe, cls: cls) { return nil }
        let app = friendlyApp(exe)
        let clean = cleanTitle(title, app: exe)
        if isIgnored(title: clean, exe: exe, cls: cls) { return nil }
        return Activity(app: app, title: clean)
    }
}

/// One laptop activity as posted to /event.
public struct Activity: Hashable, Sendable, CustomStringConvertible {
    public let app: String
    public let title: String
    public init(app: String, title: String) { self.app = app; self.title = title }
    public var description: String { "\(app) | \(title)" }
}
