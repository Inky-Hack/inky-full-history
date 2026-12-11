import Foundation
import Testing
@testable import InkyCore

private let YT = Activity(app: "Chrome", title: "Linear regression explained in 10 minutes - YouTube")
private let MB = Activity(app: "Chrome", title: "MrBeast: I Survived 7 Days In An Abandoned City - YouTube")
private let WORD = Activity(app: "Word", title: "regression_report.docx - Word")

private func feedAll(_ d: inout Debouncer, _ keys: [Activity?]) -> [Debouncer.Emit?] {
    keys.map { d.feed($0) }
}

private func away(_ d: inout Debouncer, _ n: Int) -> [Debouncer.Emit?] {
    (0..<n).map { _ in d.feed(nil, away: true) }
}

@Test func debounceNeedsTwoPolls() {
    var d = Debouncer()
    #expect(feedAll(&d, [YT, YT, YT]) == [nil, .post(YT), nil])
}

@Test func debounceFlickerIsDropped() {
    var d = Debouncer()
    #expect(feedAll(&d, [YT, YT, MB, WORD, WORD]) == [nil, .post(YT), nil, nil, .post(WORD)])
}

@Test func debounceTitleChangeSameAppPosts() {
    var d = Debouncer()
    #expect(feedAll(&d, [YT, YT, MB, MB]) == [nil, .post(YT), nil, .post(MB)])
}

@Test func debounceIgnoredWindowInBetweenReposts() {
    var d = Debouncer()
    #expect(feedAll(&d, [YT, YT, nil, nil, YT, YT]) == [nil, .post(YT), nil, nil, nil, .post(YT)])
    #expect(feedAll(&d, [nil, WORD, WORD]) == [nil, nil, .post(WORD)])
}

@Test func debounceMinimisedThenRestoredReposts() {
    var d = Debouncer()
    #expect(feedAll(&d, [MB, MB]) == [nil, .post(MB)])
    #expect(d.feed(nil) == nil)
    #expect(feedAll(&d, [MB, MB]) == [nil, .post(MB)])
}

@Test func debounceAwayOncePerStretch() {
    var d = Debouncer()
    #expect(feedAll(&d, [YT, YT]) == [nil, .post(YT)])
    #expect(away(&d, 5) == [nil, .away, nil, nil, nil])
    #expect(d.feed(nil) == nil)
    #expect(d.feed(nil, away: true) == nil)
    #expect(d.feed(nil, away: true) == nil)
    #expect(feedAll(&d, [YT, YT]) == [nil, .post(YT)])
    #expect(away(&d, 3) == [nil, .away, nil])
}

@Test func debounceAwayNeedsTwoPolls() {
    var d = Debouncer()
    #expect(feedAll(&d, [YT, YT]) == [nil, .post(YT)])
    #expect(d.feed(nil, away: true) == nil)
    #expect(feedAll(&d, [YT, YT]) == [nil, .post(YT)])
    #expect(d.feed(nil, away: true) == nil)
    #expect(d.feed(nil) == nil)
    #expect(d.feed(nil, away: true) == nil)
}

@Test func debounceBackToPreviousWindowPostsAgain() {
    var d = Debouncer()
    #expect(feedAll(&d, [YT, YT, MB, MB, YT, YT]) == [nil, .post(YT), nil, .post(MB), nil, .post(YT)])
}

@Test func debounceLoadingWaitsLonger() {
    var d = Debouncer()
    let loading = Activity(app: "Chrome", title: "Loading…")
    #expect(feedAll(&d, [loading, loading, loading]) == [nil, nil, nil])
    #expect(d.feed(loading) == .post(loading))
    d = Debouncer()
    #expect(feedAll(&d, [loading, loading, MB, MB]) == [nil, nil, nil, .post(MB)])
}

// --- enforcement matching (watcher/enforce.py titles_match / matches / _decide) ---------

private let longTitle = "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"

@Test func titleCompareIsTolerant() {
    let live = TitleRules.observe(exe: "Google Chrome", title: "(3) " + longTitle)
    #expect(WindowMatch.matches(live, expectApp: "chrome.exe", expectTitle: longTitle))
    #expect(WindowMatch.matches(live, expectApp: "Chrome", expectTitle: String(longTitle.prefix(30)) + "…"))
    #expect(WindowMatch.matches(live, expectApp: "Chrome", expectTitle: longTitle.uppercased() + " - Google Chrome"))
    #expect(!WindowMatch.matches(live, expectApp: "Chrome", expectTitle: "MrBeast"))
}

@Test func enforceLeavesADifferentWindowAlone() {
    let want = (app: "Chrome", title: "Moneyball (2011) - Netflix")
    func front(_ app: String, _ title: String) -> EnforceDecision.Front { .init(app: app, title: title) }
    #expect(EnforceDecision.decide(front("Google Chrome", "Moneyball (2011) - Netflix"),
                                   expectApp: want.app, expectTitle: want.title).go)
    #expect(!EnforceDecision.decide(front("Code", "regression_hw.R - AmdHack"),
                                    expectApp: want.app, expectTitle: want.title).go)
    #expect(!EnforceDecision.decide(front("Google Chrome", "Linear regression explained in 10 minutes - YouTube"),
                                    expectApp: want.app, expectTitle: want.title).go)
    #expect(!EnforceDecision.decide(front("Microsoft Edge", "Moneyball (2011) - Netflix"),
                                    expectApp: want.app, expectTitle: want.title).go)
    // no expectations: whatever real window is in front
    #expect(EnforceDecision.decide(front("Google Chrome", "Moneyball (2011) - Netflix"), expectApp: nil, expectTitle: nil).go)
}

@Test func enforceRefusesInkyDesktopAndSystemUI() {
    let cases: [EnforceDecision.Front?] = [
        nil,
        .init(app: "Google Chrome", title: "Inky"),
        .init(app: "Inky", bundleID: "ai.formzo.inky", title: "Inky", isOwn: true),
        .init(app: "Inky", bundleID: "ai.formzo.inky", title: "Settings", isOwn: true),
        .init(app: "Finder", bundleID: "com.apple.finder", title: ""),
        .init(app: "Finder", bundleID: "com.apple.finder", title: "Desktop", hasWindow: false),
        .init(app: "Dock", bundleID: "com.apple.dock", title: "Dock"),
        .init(app: "Control Centre", bundleID: "com.apple.controlcenter", title: "Control Centre"),
    ]
    for f in cases {
        #expect(!EnforceDecision.decide(f, expectApp: nil, expectTitle: nil).go, "\(String(describing: f))")
        #expect(!EnforceDecision.decide(f, expectApp: "Chrome", expectTitle: "Inky").go)
    }
    // a real Finder window is fair game
    #expect(EnforceDecision.decide(.init(app: "Finder", bundleID: "com.apple.finder", title: "Downloads"),
                                   expectApp: nil, expectTitle: nil).go)
}
