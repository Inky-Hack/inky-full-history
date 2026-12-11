"""Pure parts of the laptop watcher and the enforcer. Runs on any OS.

    .venv/bin/python -m pytest tests/test_watcher.py -q
"""
import importlib
import json
from pathlib import Path

import pytest

from watcher.laptop import Debouncer, clean_title, friendly_app, is_ignored, observe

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


def test_debounce_ignored_window_in_between():
    d = Debouncer()
    out = feed_all(d, [YT, YT, None, None, YT, YT])             # YouTube -> Alt-Tab -> YouTube
    assert out == [None, YT, None, None, None, None]
    out = feed_all(d, [None, WORD, WORD])
    assert out == [None, None, WORD]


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
    monkeypatch.delenv("GREMLIN_ENFORCE_MAC", raising=False)
    enforce = importlib.import_module("watcher.enforce")
    if not enforce._WIN:
        assert enforce.minimise_foreground() is False
        assert "minimise" in capsys.readouterr().out


def test_server_imports_enforce():
    """The server must still import with the enforcer on a machine without pywin32."""
    from watcher.enforce import minimise_foreground
    assert callable(minimise_foreground)
