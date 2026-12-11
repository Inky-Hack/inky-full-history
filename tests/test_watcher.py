"""Pure parts of the laptop watcher and the enforcer. Runs on any OS.

    .venv/bin/python -m pytest tests/test_watcher.py -q
"""
import importlib
import json
from pathlib import Path

import pytest

from watcher.laptop import AWAY, Debouncer, clean_title, fast_local, friendly_app, is_ignored, is_self, observe

ZW = "​"


# --- clean_title ----------------------------------------------------------------------

@pytest.mark.parametrize("raw, want", [
    ("MrBeast: I Survived 7 Days In An Abandoned City - YouTube - Google Chrome",
     "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"),
    ("Linear regression explained in 10 minutes - YouTube - Microsoft" + ZW + " Edge",
     "Linear regression explained in 10 minutes - YouTube"),
    ("Linear regression explained in 10 minutes - YouTube - Microsoft Edge",
     "Linear regression explained in 10 minutes - YouTube"),
    ("Moneyball (2011) - Netflix — Mozilla Firefox", "Moneyball (2011) - Netflix"),
    ("Moneyball (2011) - Netflix - Mozilla Firefox", "Moneyball (2011) - Netflix"),
    ("Moneyball (2011) - Netflix — Mozilla Firefox Private Browsing", "Moneyball (2011) - Netflix"),
    ("70. Climbing Stairs - LeetCode - Brave", "70. Climbing Stairs - LeetCode"),
    ("70. Climbing Stairs - LeetCode - Opera", "70. Climbing Stairs - LeetCode"),
    ("70. Climbing Stairs - LeetCode - Vivaldi", "70. Climbing Stairs - LeetCode"),
    # Chrome profile / incognito variants
    ("Inbox (34) - Gmail - Google Chrome - Work", "Inbox (34) - Gmail"),
    ("Inbox (34) - Gmail - Google Chrome (Incognito)", "Inbox (34) - Gmail"),
    # Edge: several tabs, profiles, InPrivate
    ("Linear regression explained in 10 minutes - YouTube and 3 more pages - Profile 1 - Microsoft" + ZW + " Edge",
     "Linear regression explained in 10 minutes - YouTube"),
    ("New Tab and 1 more page - Personal - Microsoft" + ZW + " Edge", "New Tab"),
    ("Explain p-values like I'm five - ChatGPT - Work - Microsoft" + ZW + " Edge",
     "Explain p-values like I'm five - ChatGPT"),
    ("Explain p-values like I'm five - ChatGPT - [InPrivate] - Microsoft" + ZW + " Edge",
     "Explain p-values like I'm five - ChatGPT"),
    ("Explain p-values like I'm five - ChatGPT - Personal - Microsoft Edge Beta",
     "Explain p-values like I'm five - ChatGPT"),
    # " - " inside the page name is kept
    ("Dynamic Programming - Full Course for Beginners - YouTube - Google Chrome",
     "Dynamic Programming - Full Course for Beginners - YouTube"),
    ("#memes - Gaming Hub - Discord", "#memes - Gaming Hub - Discord"),
    # emoji and notification counts survive
    ("lofi hip hop radio \U0001F4DA beats to study to - YouTube - Google Chrome",
     "lofi hip hop radio \U0001F4DA beats to study to - YouTube"),
    ("(3) YouTube - Google Chrome", "(3) YouTube"),
    ("family \U0001F468‍\U0001F469‍\U0001F467 vlog - YouTube - Google Chrome",
     "family \U0001F468‍\U0001F469‍\U0001F467 vlog - YouTube"),
    # tab-state marker and a bare browser window
    ("Lofi Girl - YouTube - Audio playing - Google Chrome", "Lofi Girl - YouTube"),
    ("New Tab - Google Chrome", "New Tab"),
    ("Mozilla Firefox", "New Tab"),
    # no browser suffix: untouched (whitespace normalised)
    ("Thesis_Chapter2_draft.docx - Word", "Thesis_Chapter2_draft.docx - Word"),
    ("  index.html - personal-website - Visual Studio Code ", "index.html - personal-website - Visual Studio Code"),
    ("", ""),
    (None, ""),
])
def test_clean_title(raw, want):
    assert clean_title(raw) == want


def test_clean_title_with_app():
    # a browser exe: suffix stripped
    assert clean_title("Steam - Store - Google Chrome", "chrome.exe") == "Steam - Store"
    # weak names only cut for browsers: a Word doc called "... - Opera" stays whole
    assert clean_title("La Traviata notes - Opera", "WINWORD.EXE") == "La Traviata notes - Opera"
    assert clean_title("La Traviata notes - Opera", "opera.exe") == "La Traviata notes"
    # macOS process names
    assert clean_title("(3) YouTube", "Google Chrome") == "(3) YouTube"


def test_clean_titles_match_training_style():
    """Every browser title in the seeds, wrapped in each browser's suffix, cleans back to itself."""
    root = Path(__file__).resolve().parent.parent / "training" / "seed_examples.jsonl"
    titles = {json.loads(l)["title"] for l in root.read_text().splitlines() if l.strip()}
    titles = {t for t in titles if t}
    assert titles
    suffixes = [" - Google Chrome", " - Microsoft" + ZW + " Edge", " — Mozilla Firefox",
                " and 2 more pages - Personal - Microsoft" + ZW + " Edge", " - Brave"]
    for t in titles:
        assert clean_title(t) == t, t                          # already-clean titles are untouched
        for s in suffixes:
            assert clean_title(t + s) == t, (t, s)


# --- friendly_app ---------------------------------------------------------------------

@pytest.mark.parametrize("exe, want", [
    ("chrome.exe", "Chrome"), ("msedge.exe", "Edge"), ("firefox.exe", "Firefox"), ("Code.exe", "Code"),
    ("WINWORD.EXE", "Word"), ("POWERPNT.EXE", "PowerPoint"), ("EXCEL.EXE", "Excel"), ("OUTLOOK.EXE", "Outlook"),
    ("Spotify.exe", "Spotify"), ("Discord.exe", "Discord"), ("slack.exe", "Slack"), ("steam.exe", "Steam"),
    ("explorer.exe", "File Explorer"), ("notepad.exe", "Notepad"), ("WindowsTerminal.exe", "Terminal"),
    ("wt.exe", "Terminal"), ("rstudio.exe", "RStudio"), ("Figma.exe", "Figma"), ("Notion.exe", "Notion"),
    ("zotero.exe", "Zotero"), ("Kindle.exe", "Kindle"), ("Obsidian.exe", "Obsidian"), ("ms-teams.exe", "Teams"),
    ("AcroRd32.exe", "Acrobat"), ("Acrobat.exe", "Acrobat"), ("vlc.exe", "VLC"), ("Netflix.exe", "Netflix"),
    ("WhatsApp.exe", "WhatsApp"), ("Telegram.exe", "Telegram"), ("SystemSettings.exe", "Settings"),
    ("ApplicationFrameHost.exe", "Settings"),
    # macOS process names
    ("Google Chrome", "Chrome"), ("Microsoft Word", "Word"), ("Code", "Code"), ("iTerm2", "Terminal"),
    ("System Settings", "Settings"), ("Finder", "Finder"), ("Safari", "Safari"),
    # unknown: keep the exe's own casing, capitalise all-lowercase
    ("MyStudyApp.exe", "MyStudyApp"), ("someapp.exe", "Someapp"), ("", "Unknown"), (None, "Unknown"),
])
def test_friendly_app(exe, want):
    assert friendly_app(exe) == want


# --- ignore rules ---------------------------------------------------------------------

@pytest.mark.parametrize("title, exe, cls", [
    ("", "chrome.exe", ""),
    ("Program Manager", "explorer.exe", "Progman"),
    ("Task Switching", "explorer.exe", ""),
    ("Task View", "explorer.exe", ""),
    ("", "explorer.exe", "Shell_TrayWnd"),
    ("Search", "SearchHost.exe", ""),
    ("Start", "StartMenuExperienceHost.exe", ""),
    ("anything", "explorer.exe", "XamlExplorerHostIslandWindow"),   # Win11 Alt-Tab
    ("Inky", "chrome.exe", ""),
    ("Inky - Google Chrome", "chrome.exe", ""),
    ("Inky watcher", "WindowsTerminal.exe", ""),
    ("Gremlin server", "WindowsTerminal.exe", ""),
    ("Dock", "Dock", ""),
])
def test_ignored(title, exe, cls):
    assert is_ignored(title, exe, cls)


@pytest.mark.parametrize("title, exe", [
    ("MrBeast: I Survived 7 Days In An Abandoned City - YouTube", "chrome.exe"),
    ("Pinky and the Brain full episode - YouTube", "chrome.exe"),     # "inky" inside a word
    ("Gremlins (1984) - Netflix", "chrome.exe"),
    ("Documents", "explorer.exe"),
    ("Wi-Fi - Settings", "SystemSettings.exe"),
])
def test_not_ignored(title, exe):
    assert not is_ignored(title, exe, "Chrome_WidgetWin_1")


def test_observe_end_to_end():
    assert observe(("chrome.exe", "Moneyball (2011) - Netflix - Google Chrome", "Chrome_WidgetWin_1")) == \
        ("Chrome", "Moneyball (2011) - Netflix")
    assert observe(("msedge.exe", "Inky - Personal - Microsoft" + ZW + " Edge", "")) is None
    assert observe(("explorer.exe", "Program Manager", "Progman")) is None
    assert observe(None) is None


# --- debounce -------------------------------------------------------------------------

YT = ("Chrome", "Linear regression explained in 10 minutes - YouTube")
MB = ("Chrome", "MrBeast: I Survived 7 Days In An Abandoned City - YouTube")
WORD = ("Word", "regression_report.docx - Word")


def feed_all(d, keys):
    return [d.feed(k) for k in keys]


def test_debounce_needs_two_polls():
    d = Debouncer()
    assert feed_all(d, [YT, YT, YT]) == [None, YT, None]        # once, after 2 polls, never again


def test_debounce_flicker_is_dropped():
    d = Debouncer()
    out = feed_all(d, [YT, YT, MB, WORD, WORD])                 # MB seen once: tab-switch flicker
    assert out == [None, YT, None, None, WORD]


def test_debounce_title_change_same_app_posts():
    d = Debouncer()
    assert feed_all(d, [YT, YT, MB, MB]) == [None, YT, None, MB]


def test_debounce_ignored_window_in_between_reposts():
    """YouTube -> desktop/Alt-Tab/Inky page -> YouTube posts YouTube again: meanwhile the server
    may have relabelled it (a minimised window turns neutral), so it must hear it's back."""
    d = Debouncer()
    out = feed_all(d, [YT, YT, None, None, YT, YT])
    assert out == [None, YT, None, None, None, YT]
    out = feed_all(d, [None, WORD, WORD])
    assert out == [None, None, WORD]


def test_debounce_minimised_then_restored_reposts():
    d = Debouncer()
    assert feed_all(d, [MB, MB]) == [None, MB]
    assert d.feed(None) is None                                  # minimised: desktop in front
    assert feed_all(d, [MB, MB]) == [None, MB]                   # restored from the taskbar


def test_debounce_away_once_per_stretch():
    d = Debouncer()
    assert feed_all(d, [YT, YT]) == [None, YT]
    out = [d.feed(None, away=True) for _ in range(5)]            # Inky's page in front for 2.5 s
    assert out == [None, AWAY, None, None, None]
    assert d.feed(None) is None and d.feed(None, away=True) is None   # Alt-Tab over it: same stretch
    assert d.feed(None, away=True) is None
    assert feed_all(d, [YT, YT]) == [None, YT]                   # back to work: posted again
    assert [d.feed(None, away=True) for _ in range(3)] == [None, AWAY, None]   # a new stretch


def test_debounce_away_needs_two_polls():
    d = Debouncer()
    assert feed_all(d, [YT, YT]) == [None, YT]
    assert d.feed(None, away=True) is None                       # one poll: a glance
    assert feed_all(d, [YT, YT]) == [None, YT]
    assert d.feed(None, away=True) is None and d.feed(None) is None and d.feed(None, away=True) is None


def test_is_self():
    assert is_self(("chrome.exe", "Inky - Google Chrome", "Chrome_WidgetWin_1"))
    assert is_self(("msedge.exe", "Inky - Personal - Microsoft" + ZW + " Edge", ""))
    assert is_self(("WindowsTerminal.exe", "Inky watcher", "CASCADIA_HOSTING_WINDOW_CLASS"))
    assert is_self(("Google Chrome", "Inky", ""))                                       # macOS
    assert not is_self(("explorer.exe", "Inky - Google Chrome", "XamlExplorerHostIslandWindow"))  # Alt-Tab
    assert not is_self(("explorer.exe", "", "Shell_TrayWnd"))
    assert not is_self(("explorer.exe", "Program Manager", "Progman"))
    assert not is_self(("chrome.exe", "Pinky and the Brain - YouTube - Google Chrome", ""))
    assert not is_self(None)


def test_fast_local():
    assert fast_local("http://localhost:8000") == "http://127.0.0.1:8000"
    assert fast_local("http://localhost:8000/") == "http://127.0.0.1:8000/"
    assert fast_local("http://192.168.137.1:8000") == "http://192.168.137.1:8000"
    assert fast_local("http://localhost.lan:8000") == "http://localhost.lan:8000"


def test_default_server_is_ipv4_loopback():
    import os
    import watcher.laptop as laptop
    import watcher.replay as replay
    if "GREMLIN_SERVER" not in os.environ:
        assert laptop.DEFAULT_SERVER == replay.DEFAULT_SERVER == "http://127.0.0.1:8000"
    assert replay.Gremlin("http://localhost:8000").base == "http://127.0.0.1:8000"
    from watcher.laptop import Poster
    assert Poster("http://localhost:8000", dry_run=True).url == "http://127.0.0.1:8000/event"


def test_poster_away_event(capsys):
    from watcher.laptop import Poster
    p = Poster("http://127.0.0.1:1", dry_run=True)
    p.submit(*AWAY, away=True)
    assert "away" in capsys.readouterr().out
    p._latest = {"device": "laptop", "app": "Inky", "title": "", "away": True}
    p._done({"device": "laptop", "app": "Inky", "title": "", "away": True, "ts": "x"})
    assert p._latest is None


def test_run_loop_posts_away_once(monkeypatch):
    """The loop feeds is_self() into the debouncer and posts one away event."""
    import watcher.laptop as laptop
    frames = iter([("chrome.exe", "Notes - Google Chrome", "")] * 2 + [("chrome.exe", "Inky - Google Chrome", "")] * 4)
    posted = []

    class Done(BaseException):
        pass

    class FakeBackend:
        def read(self):
            try:
                return next(frames)
            except StopIteration:
                raise Done from None

    class FakePoster:
        def __init__(self, server, dry_run=False):
            self.url = server

        def submit(self, app, title, away=False):
            posted.append((app, title, away))

    monkeypatch.setattr(laptop, "make_backend", FakeBackend)
    monkeypatch.setattr(laptop, "Poster", FakePoster)
    monkeypatch.setattr(laptop.time, "sleep", lambda s: None)
    with pytest.raises(Done):
        laptop.run("http://x", interval=0.0)
    assert posted == [("Chrome", "Notes", False), ("Inky", "", True)]


def test_debounce_back_to_previous_window_posts_again():
    d = Debouncer()
    assert feed_all(d, [YT, YT, MB, MB, YT, YT]) == [None, YT, None, MB, None, YT]


def test_debounce_loading_waits_longer():
    d = Debouncer()
    loading = ("Chrome", "Loading…")
    assert feed_all(d, [loading, loading, loading]) == [None, None, None]
    assert d.feed(loading) == loading                           # 4 polls = ~2 s
    d = Debouncer()
    assert feed_all(d, [loading, loading, MB, MB]) == [None, None, None, MB]


# --- enforce --------------------------------------------------------------------------

def test_enforce_imports_and_never_raises(capsys, monkeypatch):
    monkeypatch.setenv("GREMLIN_ENFORCE", "0")          # never touch a real window on the dev Mac
    enforce = importlib.import_module("watcher.enforce")
    if not enforce._WIN:
        assert enforce.minimise_foreground() is False
        assert "minimise" in capsys.readouterr().out
        assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False


class FakeWin:
    """Stand-in for win32gui + win32con: one foreground window that may refuse to minimise."""
    SW_MINIMIZE, WM_SYSCOMMAND, SC_MINIMIZE = 6, 0x112, 0xF020

    def __init__(self, obeys=True):
        self.obeys, self.iconic, self.calls = obeys, False, []

    def ShowWindow(self, hwnd, cmd):
        self.calls.append(("show", hwnd))
        self.iconic = self.obeys

    def IsIconic(self, hwnd):
        return self.iconic

    def PostMessage(self, *a):
        self.calls.append(("post",) + a)


@pytest.fixture
def win(monkeypatch):
    """Drive the Windows path of minimise_foreground on any OS."""
    enforce = importlib.import_module("watcher.enforce")
    fake = FakeWin()
    state = {"raw": ("chrome.exe", "Moneyball (2011) - Netflix - Google Chrome", "Chrome_WidgetWin_1")}
    monkeypatch.setattr(enforce, "_WIN", True)
    monkeypatch.setattr(enforce, "win32gui", fake, raising=False)
    monkeypatch.setattr(enforce, "win32con", fake, raising=False)
    monkeypatch.setattr(enforce, "_read_foreground_windows", lambda: (4242, state["raw"]))
    monkeypatch.setattr(enforce.time, "sleep", lambda s: None)
    return enforce, fake, state


def test_enforce_minimises_matching_window(win):
    enforce, fake, _ = win
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is True
    assert ("show", 4242) in fake.calls


def test_enforce_no_args_still_minimises(win):
    enforce, fake, _ = win
    assert enforce.minimise_foreground() is True and fake.calls


def test_enforce_leaves_a_different_window_alone(win):
    enforce, fake, state = win
    state["raw"] = ("Code.exe", "regression_hw.R - Visual Studio Code", "Chrome_WidgetWin_1")
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False
    state["raw"] = ("chrome.exe", "Linear regression explained in 10 minutes - YouTube - Google Chrome", "")
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False   # same app, other tab
    state["raw"] = ("msedge.exe", "Moneyball (2011) - Netflix - Microsoft Edge", "")
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False   # other app
    assert fake.calls == []


def test_enforce_refuses_inky_desktop_taskbar(win):
    enforce, fake, state = win
    for raw in [("chrome.exe", "Inky - Google Chrome", ""), ("explorer.exe", "Program Manager", "Progman"),
                ("explorer.exe", "", "Shell_TrayWnd"), ("explorer.exe", "x", "XamlExplorerHostIslandWindow")]:
        state["raw"] = raw
        assert enforce.minimise_foreground() is False
        assert enforce.minimise_foreground("Chrome", "Inky") is False
    assert fake.calls == []


def test_enforce_title_compare_is_tolerant(win):
    enforce, _, state = win
    long_title = "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"
    state["raw"] = ("chrome.exe", "(3) " + long_title + " - Google Chrome", "")
    assert enforce.minimise_foreground("chrome.exe", long_title) is True                  # count + exe name
    assert enforce.minimise_foreground("Chrome", long_title[:30] + "…") is True          # truncated by the server
    assert enforce.minimise_foreground("Chrome", long_title.upper() + " - Google Chrome") is True
    assert enforce.minimise_foreground("Chrome", "MrBeast") is False                      # too short to trust


def test_enforce_false_when_window_refuses(win):
    enforce, fake, _ = win
    fake.obeys = False
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False
    assert any(c[0] == "post" for c in fake.calls)


def test_enforce_never_raises(win, monkeypatch):
    enforce, _, _ = win

    def boom():
        raise OSError("access denied")
    monkeypatch.setattr(enforce, "_read_foreground_windows", boom)
    assert enforce.minimise_foreground("Chrome", "x") is False


# --- enforce on macOS: Inky.app first, osascript fallback ---------------------------------

class FakeResp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeOsa:
    """Stand-in for subprocess.run(["osascript", ...]): records argv, answers like the script."""

    def __init__(self, out="ok"):
        self.out, self.calls = out, []

    def __call__(self, argv, **kw):
        import subprocess
        self.calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=self.out + "\n", stderr="")


@pytest.fixture
def mac(monkeypatch):
    """Drive the macOS path of minimise_foreground on any OS, with no network and no osascript."""
    import httpx
    enforce = importlib.import_module("watcher.enforce")
    state = {"raw": ("Google Chrome", "Moneyball (2011) - Netflix", ""), "app": FakeResp(200, {"minimised": True}),
             "posts": []}

    def post(url, json=None, timeout=None):
        state["posts"].append((url, json))
        a = state["app"]
        if isinstance(a, Exception):
            raise a
        return a

    osa = FakeOsa()
    monkeypatch.setattr(enforce, "_WIN", False)
    monkeypatch.setattr(enforce.sys, "platform", "darwin")
    monkeypatch.delenv("GREMLIN_ENFORCE", raising=False)
    monkeypatch.delenv("GREMLIN_ENFORCE_MAC", raising=False)
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(enforce, "_read_foreground_mac", lambda: state["raw"])
    monkeypatch.setattr(enforce.subprocess, "run", osa)
    state["osa"] = osa
    return enforce, state


def test_mac_asks_inky_app_first(mac):
    enforce, st = mac
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is True
    url, body = st["posts"][0]
    assert url == "http://127.0.0.1:8765/minimise"
    assert body == {"expect_app": "Chrome", "expect_title": "Moneyball (2011) - Netflix"}
    assert st["osa"].calls == []                       # the app answered: no osascript


def test_mac_inky_app_says_no(mac):
    enforce, st = mac
    st["app"] = FakeResp(200, {"minimised": False})
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False
    assert st["osa"].calls == []                       # the app's "no" is final: no fallback


def test_mac_inky_app_odd_answers_are_false_without_fallback(mac):
    import httpx
    enforce, st = mac
    for bad in (FakeResp(500, {}), FakeResp(200, ValueError("not json")), FakeResp(200, {"minimised": "yes"}),
                httpx.ReadTimeout("slow")):
        st["app"] = bad
        assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False
    assert st["osa"].calls == []


def test_mac_falls_back_to_osascript_when_app_not_running(mac):
    import httpx
    enforce, st = mac
    for down in (httpx.ConnectError("refused"), httpx.ConnectTimeout("no route"), FakeResp(404, {})):
        st["app"] = down
        st["osa"].calls.clear()
        assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is True
        argv = st["osa"].calls[0]
        assert argv[0] == "osascript" and "AXMinimized" in argv[2]
        assert argv[3:] == ["Google Chrome", "Moneyball (2011) - Netflix"]   # process name + raw title, as read


def test_mac_fallback_true_only_if_really_minimised(mac):
    import httpx
    enforce, st = mac
    st["app"] = httpx.ConnectError("refused")
    for said in ("refused", "moved", "err:System Events got an error: osascript is not allowed assistive access."):
        st["osa"].out = said
        assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False


def test_mac_fallback_checks_the_window_first(mac):
    import httpx
    enforce, st = mac
    st["app"] = httpx.ConnectError("refused")
    st["raw"] = ("Code", "regression_hw.R — AmdHack", "")
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False
    st["raw"] = ("Google Chrome", "Linear regression explained in 10 minutes - YouTube", "")
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False   # same app, other tab
    st["raw"] = ("Dock", "", "")
    assert enforce.minimise_foreground() is False
    assert st["osa"].calls == []


def test_mac_never_minimises_inky(mac):
    import httpx
    enforce, st = mac
    assert enforce.minimise_foreground("Inky", "") is False                 # refused before asking anyone
    assert enforce.minimise_foreground("Chrome", "Inky - Statistics assignment") is False
    assert st["posts"] == []
    st["app"] = httpx.ConnectError("refused")
    for raw in [("Inky", "", ""), ("Inky", "Inky", ""), ("Google Chrome", "Inky", ""),
                ("Terminal", "Inky server — python", "")]:
        st["raw"] = raw
        assert enforce.minimise_foreground() is False
    assert st["osa"].calls == []


def test_mac_gremlins_film_is_not_inky(mac):
    enforce, st = mac
    assert enforce.minimise_foreground("Netflix", "Gremlins (1984) - Netflix") is True


def test_mac_enforce_can_be_switched_off(mac, monkeypatch, capsys):
    enforce, st = mac
    monkeypatch.setenv("GREMLIN_ENFORCE", "0")
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False
    assert st["posts"] == [] and st["osa"].calls == [] and "minimise" in capsys.readouterr().out


def test_mac_never_raises(mac, monkeypatch):
    import httpx
    enforce, st = mac
    st["app"] = httpx.ConnectError("refused")

    def boom(*a, **kw):
        raise OSError("osascript missing")
    monkeypatch.setattr(enforce.subprocess, "run", boom)
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False
    monkeypatch.setattr(enforce, "_ask_inky_app", boom)
    assert enforce.minimise_foreground("Chrome", "Moneyball (2011) - Netflix") is False


def test_mac_backend_marks_inky_app_as_self(monkeypatch):
    from watcher.laptop import MacBackend
    b = MacBackend()
    monkeypatch.setattr(MacBackend, "_osa", staticmethod(lambda script: "Inky\n"))
    raw = b.read()
    assert is_self(raw) and observe(raw) is None


def test_mac_backend_reads_app_and_title(monkeypatch):
    from watcher.laptop import MacBackend
    monkeypatch.setattr(MacBackend, "_osa", staticmethod(lambda script: "Google Chrome\nMrBeast: I Survived - YouTube"))
    raw = MacBackend().read()
    assert observe(raw) == ("Chrome", "MrBeast: I Survived - YouTube")


def test_mac_backend_hints_accessibility_once(monkeypatch, capsys):
    from watcher.laptop import MacBackend

    def osa(script):
        if "UI elements enabled" in script:
            return "false"
        return "Google Chrome\n" if "frontmost" in script else ""
    monkeypatch.setattr(MacBackend, "_osa", staticmethod(osa))
    b = MacBackend()
    b.read()
    b.read()
    assert capsys.readouterr().out.count("watcher: no window titles") == 1


def test_server_imports_enforce():
    """The server must still import with the enforcer on a machine without pywin32."""
    from watcher.enforce import minimise_foreground
    assert callable(minimise_foreground)
