import Foundation
import Testing
@testable import InkyCore

// Cases copied from tests/test_watcher.py so the native watcher and watcher/laptop.py agree.

private let ZW = "\u{200B}"

struct CleanTitleCase: CustomTestStringConvertible, Sendable {
    let raw: String?
    let want: String
    var testDescription: String { raw ?? "nil" }
}

private let cleanCases: [CleanTitleCase] = [
    .init(raw: "MrBeast: I Survived 7 Days In An Abandoned City - YouTube - Google Chrome",
          want: "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"),
    .init(raw: "Linear regression explained in 10 minutes - YouTube - Microsoft" + ZW + " Edge",
          want: "Linear regression explained in 10 minutes - YouTube"),
    .init(raw: "Linear regression explained in 10 minutes - YouTube - Microsoft Edge",
          want: "Linear regression explained in 10 minutes - YouTube"),
    .init(raw: "Moneyball (2011) - Netflix — Mozilla Firefox", want: "Moneyball (2011) - Netflix"),
    .init(raw: "Moneyball (2011) - Netflix - Mozilla Firefox", want: "Moneyball (2011) - Netflix"),
    .init(raw: "Moneyball (2011) - Netflix — Mozilla Firefox Private Browsing", want: "Moneyball (2011) - Netflix"),
    .init(raw: "70. Climbing Stairs - LeetCode - Brave", want: "70. Climbing Stairs - LeetCode"),
    .init(raw: "70. Climbing Stairs - LeetCode - Opera", want: "70. Climbing Stairs - LeetCode"),
    .init(raw: "70. Climbing Stairs - LeetCode - Vivaldi", want: "70. Climbing Stairs - LeetCode"),
    .init(raw: "Inbox (34) - Gmail - Google Chrome - Work", want: "Inbox (34) - Gmail"),
    .init(raw: "Inbox (34) - Gmail - Google Chrome (Incognito)", want: "Inbox (34) - Gmail"),
    .init(raw: "Linear regression explained in 10 minutes - YouTube and 3 more pages - Profile 1 - Microsoft" + ZW + " Edge",
          want: "Linear regression explained in 10 minutes - YouTube"),
    .init(raw: "New Tab and 1 more page - Personal - Microsoft" + ZW + " Edge", want: "New Tab"),
    .init(raw: "Explain p-values like I'm five - ChatGPT - Work - Microsoft" + ZW + " Edge",
          want: "Explain p-values like I'm five - ChatGPT"),
    .init(raw: "Explain p-values like I'm five - ChatGPT - [InPrivate] - Microsoft" + ZW + " Edge",
          want: "Explain p-values like I'm five - ChatGPT"),
    .init(raw: "Explain p-values like I'm five - ChatGPT - Personal - Microsoft Edge Beta",
          want: "Explain p-values like I'm five - ChatGPT"),
    .init(raw: "Dynamic Programming - Full Course for Beginners - YouTube - Google Chrome",
          want: "Dynamic Programming - Full Course for Beginners - YouTube"),
    .init(raw: "#memes - Gaming Hub - Discord", want: "#memes - Gaming Hub - Discord"),
    .init(raw: "lofi hip hop radio \u{1F4DA} beats to study to - YouTube - Google Chrome",
          want: "lofi hip hop radio \u{1F4DA} beats to study to - YouTube"),
    .init(raw: "(3) YouTube - Google Chrome", want: "(3) YouTube"),
    .init(raw: "family \u{1F468}\u{200D}\u{1F469}\u{200D}\u{1F467} vlog - YouTube - Google Chrome",
          want: "family \u{1F468}\u{200D}\u{1F469}\u{200D}\u{1F467} vlog - YouTube"),
    .init(raw: "Lofi Girl - YouTube - Audio playing - Google Chrome", want: "Lofi Girl - YouTube"),
    .init(raw: "New Tab - Google Chrome", want: "New Tab"),
    .init(raw: "Mozilla Firefox", want: "New Tab"),
    .init(raw: "Thesis_Chapter2_draft.docx - Word", want: "Thesis_Chapter2_draft.docx - Word"),
    .init(raw: "  index.html - personal-website - Visual Studio Code ",
          want: "index.html - personal-website - Visual Studio Code"),
    .init(raw: "", want: ""),
    .init(raw: nil, want: ""),
]

@Test(arguments: cleanCases)
func cleanTitle(_ c: CleanTitleCase) {
    #expect(TitleRules.cleanTitle(c.raw) == c.want)
}

@Test func cleanTitleWithApp() {
    #expect(TitleRules.cleanTitle("Steam - Store - Google Chrome", app: "chrome.exe") == "Steam - Store")
    #expect(TitleRules.cleanTitle("La Traviata notes - Opera", app: "WINWORD.EXE") == "La Traviata notes - Opera")
    #expect(TitleRules.cleanTitle("La Traviata notes - Opera", app: "opera.exe") == "La Traviata notes")
    #expect(TitleRules.cleanTitle("(3) YouTube", app: "Google Chrome") == "(3) YouTube")
}

/// Every browser title in the training seeds, wrapped in each browser's suffix, cleans back to itself.
@Test func cleanTitlesMatchTrainingStyle() throws {
    let seeds = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().appendingPathComponent("training/seed_examples.jsonl")
    let text = try String(contentsOf: seeds, encoding: .utf8)
    var titles = Set<String>()
    for line in text.split(separator: "\n") where !line.trimmingCharacters(in: .whitespaces).isEmpty {
        let o = try JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any]
        if let t = o?["title"] as? String, !t.isEmpty { titles.insert(t) }
    }
    #expect(!titles.isEmpty)
    let suffixes = [" - Google Chrome", " - Microsoft" + ZW + " Edge", " — Mozilla Firefox",
                    " and 2 more pages - Personal - Microsoft" + ZW + " Edge", " - Brave"]
    for t in titles {
        #expect(TitleRules.cleanTitle(t) == t, "\(t)")
        for s in suffixes {
            #expect(TitleRules.cleanTitle(t + s) == t, "\(t) + \(s)")
        }
    }
}

@Test(arguments: [
    ("chrome.exe", "Chrome"), ("msedge.exe", "Edge"), ("firefox.exe", "Firefox"), ("Code.exe", "Code"),
    ("WINWORD.EXE", "Word"), ("POWERPNT.EXE", "PowerPoint"), ("EXCEL.EXE", "Excel"), ("OUTLOOK.EXE", "Outlook"),
    ("Spotify.exe", "Spotify"), ("Discord.exe", "Discord"), ("slack.exe", "Slack"), ("steam.exe", "Steam"),
    ("explorer.exe", "File Explorer"), ("notepad.exe", "Notepad"), ("WindowsTerminal.exe", "Terminal"),
    ("wt.exe", "Terminal"), ("rstudio.exe", "RStudio"), ("Figma.exe", "Figma"), ("Notion.exe", "Notion"),
    ("zotero.exe", "Zotero"), ("Kindle.exe", "Kindle"), ("Obsidian.exe", "Obsidian"), ("ms-teams.exe", "Teams"),
    ("AcroRd32.exe", "Acrobat"), ("Acrobat.exe", "Acrobat"), ("vlc.exe", "VLC"), ("Netflix.exe", "Netflix"),
    ("WhatsApp.exe", "WhatsApp"), ("Telegram.exe", "Telegram"), ("SystemSettings.exe", "Settings"),
    ("ApplicationFrameHost.exe", "Settings"),
    // macOS names (NSRunningApplication.localizedName)
    ("Google Chrome", "Chrome"), ("Microsoft Word", "Word"), ("Code", "Code"), ("iTerm2", "Terminal"),
    ("System Settings", "Settings"), ("Finder", "Finder"), ("Safari", "Safari"),
    ("Microsoft Edge", "Edge"), ("Visual Studio Code", "Code"), ("Brave Browser", "Brave"),
    // unknown: keep the casing, capitalise all-lowercase
    ("MyStudyApp.exe", "MyStudyApp"), ("someapp.exe", "Someapp"), ("", "Unknown"),
])
func friendlyApp(_ exe: String, _ want: String) {
    #expect(TitleRules.friendlyApp(exe) == want)
}

@Test func friendlyAppNil() { #expect(TitleRules.friendlyApp(nil) == "Unknown") }

@Test(arguments: [
    ("", "chrome.exe", ""),
    ("Program Manager", "explorer.exe", "Progman"),
    ("Task Switching", "explorer.exe", ""),
    ("Task View", "explorer.exe", ""),
    ("", "explorer.exe", "Shell_TrayWnd"),
    ("Search", "SearchHost.exe", ""),
    ("Start", "StartMenuExperienceHost.exe", ""),
    ("anything", "explorer.exe", "XamlExplorerHostIslandWindow"),
    ("Inky", "chrome.exe", ""),
    ("Inky - Google Chrome", "chrome.exe", ""),
    ("Inky watcher", "WindowsTerminal.exe", ""),
    ("Gremlin server", "WindowsTerminal.exe", ""),
    ("Dock", "Dock", ""),
])
func ignored(_ title: String, _ exe: String, _ cls: String) {
    #expect(TitleRules.isIgnored(title: title, exe: exe, cls: cls))
}

@Test(arguments: [
    ("MrBeast: I Survived 7 Days In An Abandoned City - YouTube", "chrome.exe"),
    ("Pinky and the Brain full episode - YouTube", "chrome.exe"),
    ("Gremlins (1984) - Netflix", "chrome.exe"),
    ("Documents", "explorer.exe"),
    ("Wi-Fi - Settings", "SystemSettings.exe"),
])
func notIgnored(_ title: String, _ exe: String) {
    #expect(!TitleRules.isIgnored(title: title, exe: exe, cls: "Chrome_WidgetWin_1"))
}

@Test func observeEndToEnd() {
    #expect(TitleRules.observe(exe: "chrome.exe", title: "Moneyball (2011) - Netflix - Google Chrome", cls: "Chrome_WidgetWin_1")
            == Activity(app: "Chrome", title: "Moneyball (2011) - Netflix"))
    #expect(TitleRules.observe(exe: "msedge.exe", title: "Inky - Personal - Microsoft" + ZW + " Edge") == nil)
    #expect(TitleRules.observe(exe: "explorer.exe", title: "Program Manager", cls: "Progman") == nil)
    // macOS: Chrome's AX title is already the page title
    #expect(TitleRules.observe(exe: "Google Chrome", title: "(3) YouTube") == Activity(app: "Chrome", title: "(3) YouTube"))
    #expect(TitleRules.observe(exe: "Code", title: "main.py - AmdHack") == Activity(app: "Code", title: "main.py - AmdHack"))
}

@Test func isSelf() {
    #expect(TitleRules.isSelf(exe: "chrome.exe", title: "Inky - Google Chrome", cls: "Chrome_WidgetWin_1"))
    #expect(TitleRules.isSelf(exe: "msedge.exe", title: "Inky - Personal - Microsoft" + ZW + " Edge"))
    #expect(TitleRules.isSelf(exe: "WindowsTerminal.exe", title: "Inky watcher", cls: "CASCADIA_HOSTING_WINDOW_CLASS"))
    #expect(TitleRules.isSelf(exe: "Google Chrome", title: "Inky"))
    #expect(!TitleRules.isSelf(exe: "explorer.exe", title: "Inky - Google Chrome", cls: "XamlExplorerHostIslandWindow"))
    #expect(!TitleRules.isSelf(exe: "explorer.exe", title: "", cls: "Shell_TrayWnd"))
    #expect(!TitleRules.isSelf(exe: "explorer.exe", title: "Program Manager", cls: "Progman"))
    #expect(!TitleRules.isSelf(exe: "chrome.exe", title: "Pinky and the Brain - YouTube - Google Chrome"))
}

@Test func transient() {
    #expect(TitleRules.isTransient("Loading…"))
    #expect(TitleRules.isTransient("Loading..."))
    #expect(TitleRules.isTransient("https://example.com"))
    #expect(TitleRules.isTransient("YouTube"))
    #expect(!TitleRules.isTransient("(3) YouTube"))
}
