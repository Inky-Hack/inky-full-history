"""Foreground-window watcher (A1). Posts one Activity event per real window change.

    python watcher/laptop.py                          # posts to http://127.0.0.1:8000/event
    python watcher/laptop.py --server http://127.0.0.1:8105 --dry-run

Polls the front window every 500 ms. An event is posted when the app OR the title
changes and the new (app, title) has been stable for two polls, so tab-switch flicker
and "Loading..." don't spam the judge. macOS backend: osascript (System Events); on the
demo Mac, Inky.app watches windows natively and this script is the fallback for when
the app isn't running. Windows backend: pywin32 + psutil. The pure parts (clean_title,
friendly_app, is_ignored, Debouncer) carry no OS imports and are unit-tested in
tests/test_watcher.py.

Event contract (docs/PLAN.md "Activity event"):
    {"device": "laptop", "app": "Chrome", "title": "Page - Site", "ts": "2026-12-11T14:12:03"}
When Inky's own page (or another window titled Inky/Gremlin) holds the front for two polls,
one "away" event is posted for that stretch; the server treats it as neutral:
    {"device": "laptop", "app": "Inky", "title": "", "away": true, "ts": "..."}

127.0.0.1, not localhost: on Windows "localhost" tries ::1 first, uvicorn on 0.0.0.0 is
IPv4-only, and every new connection pays 1-2 s of refused-then-retry before IPv4 answers.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass

DEFAULT_SERVER = os.environ.get("GREMLIN_SERVER", "http://127.0.0.1:8000")
POLL_S = 0.5
STABLE_POLLS = 2            # ~1 s: seen on two consecutive polls
TRANSIENT_POLLS = 4         # "Loading..." and friends must hold ~2 s before they count

# Our own page. Whole words only, so "Pinky" or "Gremlins (1984) - Netflix" still count.
SELF_RE = re.compile(r"\b(?:inky|gremlin)\b", re.IGNORECASE)

# --------------------------------------------------------------------------------------
# clean_title: strip the browser's suffix so titles match the training data ("Page - Site")
# --------------------------------------------------------------------------------------

# Invisible characters Windows titles carry (Edge writes "Microsoft​ Edge").
# U+200D (zero-width joiner) is kept: emoji sequences need it.
_INVISIBLE = dict.fromkeys(map(ord, "​‎‏⁠﻿"), None)
_DASH = r"\s+[-–—]\s+"                     # " - ", " – ", " — "

# Browser names that never end a real page title: always stripped.
_STRONG = r"(?:Google\s+Chrome|Chromium|Microsoft\s+Edge(?:\s+(?:Beta|Dev|Canary))?|Mozilla\s+Firefox|Firefox\s+Developer\s+Edition)"
# Short names that could end a real page title: stripped only when the window belongs to
# a browser (or the caller doesn't say which app it is).
_WEAK = r"(?:Brave|Opera|Vivaldi|Arc|Yandex|Waterfox|LibreWolf|Zen\s+Browser|Tor\s+Browser|Firefox)"
_PRIVATE = r"(?:\s*\((?:Incognito|InPrivate|Private(?:\s+Browsing)?)\)|\s+Private\s+Browsing)?"
# After the browser name, Chrome can append the profile (" - Work"); nothing there is page content.
_TAIL = r"(?:" + _DASH + r"[^-–—]{1,40})?"
_STRONG_RE = re.compile(_DASH + _STRONG + _PRIVATE + _TAIL + r"\s*$", re.IGNORECASE)
_WEAK_RE = re.compile(_DASH + _WEAK + _PRIVATE + _TAIL + r"\s*$", re.IGNORECASE)
_BARE_RE = re.compile(r"^\s*(?:" + _STRONG + "|" + _WEAK + r")" + _PRIVATE + _TAIL + r"\s*$", re.IGNORECASE)

# Edge: "Page and 3 more pages - Personal - Microsoft Edge" (window with several tabs).
_MORE_PAGES_RE = re.compile(r"^(.*?)\s+and\s+\d+\s+more\s+(?:pages?|tabs?)(?:" + _DASH + r".*)?$", re.IGNORECASE)

# Profile / private-mode segments Edge and Chrome put between the page and the browser name.
_PROFILES = ["Personal", "Work", "School", "Default", "Guest", r"Profile\s*\d+", r"\[?InPrivate\]?",
             "Incognito", r"Private(?:\s+Browsing)?"]
_PROFILES += [re.escape(p.strip()) for p in os.environ.get("GREMLIN_BROWSER_PROFILES", "").split(",") if p.strip()]
_PROFILE_RE = re.compile(_DASH + r"(?:" + "|".join(_PROFILES) + r")\s*$", re.IGNORECASE)

# Chrome tab-state markers that can sneak into the window title.
_STATE_RE = re.compile(_DASH + r"(?:Audio\s+playing|Audio\s+muted|Camera\s+or\s+microphone\s+recording|"
                       r"Camera\s+recording|Microphone\s+recording|Sharing\s+(?:this\s+tab|your\s+screen)|"
                       r"Network\s+error|Crashed|Bluetooth\s+device\s+connected|Pinned)\s*$", re.IGNORECASE)

BROWSER_APPS = {"Chrome", "Edge", "Firefox", "Brave", "Opera", "Vivaldi", "Arc", "Safari", "Chromium",
                "Yandex", "Waterfox", "LibreWolf", "Zen", "Tor Browser"}


def clean_title(raw: str | None, app: str | None = None) -> str:
    """Window title -> the "Page - Site" form the judge was trained on.

    `app` (exe name or friendly name) is optional. If given and it isn't a browser, the
    title is only normalised, never cut.
    """
    t = " ".join((raw or "").translate(_INVISIBLE).split())
    if not t:
        return ""
    browser = None if not app else friendly_app(app) in BROWSER_APPS
    if browser is False:
        return t
    if _BARE_RE.match(t):                    # "Mozilla Firefox", "New Tab"-less empty window
        return "New Tab"
    cut = _STRONG_RE.sub("", t)
    if cut == t:
        cut = _WEAK_RE.sub("", t)
    if cut == t:
        return t                             # no browser suffix: leave it exactly as it was
    m = _MORE_PAGES_RE.match(cut)
    if m:
        cut = m.group(1)
    for _ in range(3):                       # "Page - Audio playing - Work" etc.
        nxt = _STATE_RE.sub("", _PROFILE_RE.sub("", cut))
        if nxt == cut:
            break
        cut = nxt
    return cut.strip() or "New Tab"


# --------------------------------------------------------------------------------------
# friendly_app: "chrome.exe" -> "Chrome" (Windows exe names and macOS process names)
# --------------------------------------------------------------------------------------

NAMES = {
    # browsers
    "chrome": "Chrome", "google chrome": "Chrome", "chromium": "Chromium", "msedge": "Edge",
    "microsoft edge": "Edge", "firefox": "Firefox", "brave": "Brave", "brave browser": "Brave",
    "opera": "Opera", "opera gx": "Opera", "launcher": "Opera", "vivaldi": "Vivaldi", "arc": "Arc",
    "safari": "Safari", "browser": "Yandex", "zen": "Zen", "waterfox": "Waterfox", "librewolf": "LibreWolf",
    # work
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
    # terminals
    "windowsterminal": "Terminal", "wt": "Terminal", "cmd": "Terminal", "powershell": "Terminal",
    "pwsh": "Terminal", "conhost": "Terminal", "openconsole": "Terminal", "terminal": "Terminal",
    "iterm2": "Terminal", "ghostty": "Terminal", "warp": "Terminal", "alacritty": "Terminal",
    "wezterm-gui": "Terminal", "kitty": "Terminal",
    # system
    "explorer": "File Explorer", "finder": "Finder", "systemsettings": "Settings",
    "applicationframehost": "Settings", "system settings": "Settings", "system preferences": "Settings",
    "taskmgr": "Task Manager", "calculatorapp": "Calculator", "calculator": "Calculator",
    "microsoft.photos": "Photos", "photos": "Photos", "calendar": "Calendar", "hxcalendarappimm": "Calendar",
    # fun and chat
    "spotify": "Spotify", "music": "Music", "vlc": "VLC", "netflix": "Netflix", "wwahost": "Netflix",
    "primevideo": "Prime Video", "disney+": "Disney+", "discord": "Discord", "slack": "Slack",
    "whatsapp": "WhatsApp", "whatsapp.root": "WhatsApp", "telegram": "Telegram", "signal": "Signal",
    "messenger": "Messenger", "messages": "Messages", "skype": "Skype", "steam": "Steam",
    "steamwebhelper": "Steam", "epicgameslauncher": "Epic Games", "battle.net": "Battle.net",
    "leagueclientux": "League of Legends", "leagueclient": "League of Legends",
    "league of legends": "League of Legends", "riotclientux": "Riot Client", "robloxplayerbeta": "Roblox",
    "minecraft": "Minecraft", "minecraftlauncher": "Minecraft", "twitch": "Twitch",
}


def friendly_app(exe: str | None) -> str:
    """'chrome.exe' -> 'Chrome', 'Google Chrome' -> 'Chrome', 'Obsidian.exe' -> 'Obsidian'."""
    name = (exe or "").strip()
    if name.lower().endswith(".exe"):
        name = name[:-4]
    if not name:
        return "Unknown"
    hit = NAMES.get(name.lower())
    if hit:
        return hit
    if name in NAMES.values():
        return name
    return name if any(c.isupper() for c in name) else name[:1].upper() + name[1:]


# --------------------------------------------------------------------------------------
# is_ignored: windows that are never activity (desktop, taskbar, Alt-Tab, our own page)
# --------------------------------------------------------------------------------------

IGNORE_TITLES = {t.casefold() for t in (
    "", "Program Manager", "Task Switching", "Task View", "Start", "Search", "Cortana",
    "Action center", "Notification Center", "Quick settings", "New notification", "Snap Assist",
    "Windows Shell Experience Host", "Windows Default Lock Screen", "Windows Input Experience",
    "System tray overflow window.", "Volume Control", "DesktopWindowXamlSource", "Shell Handwriting Canvas",
    # macOS
    "Dock", "Spotlight", "Control Center", "Notification Centre", "Window Server", "loginwindow",
)}
IGNORE_EXES = {
    "searchhost.exe", "searchapp.exe", "searchui.exe", "startmenuexperiencehost.exe",
    "shellexperiencehost.exe", "shellhost.exe", "lockapp.exe", "textinputhost.exe",
    "screenclippinghost.exe", "lockscreen.exe", "dwm.exe",
    # macOS process names
    "dock", "spotlight", "loginwindow", "screensaverengine", "control center", "controlcenter",
    "notification center", "notificationcenter", "systemuiserver", "window server",
}
IGNORE_CLASSES = {
    "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "MultitaskingViewFrame",
    "TaskSwitcherWnd", "TaskSwitcherOverlayWnd", "XamlExplorerHostIslandWindow", "ForegroundStaging",
    "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland", "Windows.UI.Core.CoreWindow",
    "#32768", "SysShadow", "tooltips_class32",
}


def is_ignored(title: str, exe: str = "", cls: str = "") -> bool:
    """True for windows that must never become an event (or be minimised)."""
    t = (title or "").strip()
    if t.casefold() in IGNORE_TITLES:
        return True
    if SELF_RE.search(t):
        return True
    if (exe or "").strip().lower() in IGNORE_EXES:
        return True
    return (cls or "") in IGNORE_CLASSES


def is_self(raw: tuple[str, str, str] | None) -> bool:
    """Inky's own page (or its terminals) in front: the user is looking at Inky, not working.

    Shell hosts (taskbar, Alt-Tab, desktop) are never "self", even if their title names Inky
    because the Alt-Tab switcher is hovering over Inky's window.
    """
    if raw is None:
        return False
    exe, title, cls = raw
    if (exe or "").strip().lower() in IGNORE_EXES or (cls or "") in IGNORE_CLASSES:
        return False
    return bool(SELF_RE.search(title or ""))


def fast_local(url: str) -> str:
    """http://localhost:8000 -> http://127.0.0.1:8000 (see the module docstring)."""
    return re.sub(r"^(https?://)localhost(?=[:/]|$)", r"\g<1>127.0.0.1", (url or "").strip(), flags=re.I)


def is_transient(title: str) -> bool:
    """Titles a page shows for a moment while loading."""
    t = (title or "").strip().casefold().rstrip(".…")
    return t in {"loading", "untitled", "about:blank", "new tab", "youtube", "connecting"} or \
        t.startswith(("http://", "https://", "www."))


# --------------------------------------------------------------------------------------
# Debouncer: pure state machine, one call per poll
# --------------------------------------------------------------------------------------

AWAY = ("Inky", "")         # Debouncer.feed returns this when Inky's own page has held the front


@dataclass
class Debouncer:
    """Emit an (app, title) key once it has been seen on `stable` consecutive polls.

    feed(None) is an ignored window (taskbar, Alt-Tab, desktop, Inky's own page). It resets
    the candidate AND what was last sent, so coming back to the same window posts it again:
    the server may have relabelled it meanwhile (a minimised window turns neutral), and a
    duplicate post is harmless. feed(None, away=True) is Inky's own page: after `stable`
    such polls in a row it returns AWAY, once per away stretch (until a real window posts).
    """
    stable: int = STABLE_POLLS
    transient: int = TRANSIENT_POLLS
    pending: tuple | None = None
    count: int = 0
    sent: tuple | None = None
    away_count: int = 0
    away_sent: bool = False

    def feed(self, key: tuple | None, away: bool = False) -> tuple | None:
        if key is None:
            self.pending, self.count, self.sent = None, 0, None
            self.away_count = self.away_count + 1 if away else 0
            if away and self.away_count >= self.stable and not self.away_sent:
                self.away_sent = True
                return AWAY
            return None
        self.away_count = 0
        if key == self.pending:
            self.count += 1
        else:
            self.pending, self.count = key, 1
        need = self.transient if is_transient(key[-1]) else self.stable
        if self.count >= need and key != self.sent:
            self.sent, self.away_sent = key, False
            return key
        return None


# --------------------------------------------------------------------------------------
# Backends: read the raw front window -> (exe_or_app_name, raw_title, window_class)
# --------------------------------------------------------------------------------------

class WindowsBackend:
    def __init__(self) -> None:
        import psutil  # noqa: F401
        import win32gui  # noqa: F401
        import win32process  # noqa: F401
        self._exe_cache: dict[int, str] = {}

    def _exe(self, pid: int) -> str:
        import psutil
        if pid in self._exe_cache:
            return self._exe_cache[pid]
        try:
            name = psutil.Process(pid).name()
        except (psutil.Error, OSError, ValueError):
            name = ""                                    # AccessDenied / gone: caller falls back
        if len(self._exe_cache) > 512:
            self._exe_cache.clear()
        if name:
            self._exe_cache[pid] = name
        return name

    def _uwp_child_exe(self, hwnd: int, host_pid: int) -> str:
        """Store apps live in ApplicationFrameHost; the real exe owns a child window."""
        import win32gui
        import win32process
        pids: list[int] = []

        def cb(child, _):
            try:
                _, cpid = win32process.GetWindowThreadProcessId(child)
                if cpid and cpid != host_pid:
                    pids.append(cpid)
            except Exception:
                pass
            return True                                  # returning False makes pywin32 raise

        try:
            win32gui.EnumChildWindows(hwnd, cb, None)
        except Exception:
            return ""
        for p in pids:
            exe = self._exe(p)
            if exe:
                return exe
        return ""

    def read(self) -> tuple[str, str, str] | None:
        import win32gui
        return self.read_hwnd(win32gui.GetForegroundWindow())

    def read_hwnd(self, hwnd: int) -> tuple[str, str, str] | None:
        """(exe, raw title, window class) of one window; the enforcer reads the same way."""
        import win32gui
        import win32process
        if not hwnd:
            return None
        title = win32gui.GetWindowText(hwnd) or ""
        try:
            cls = win32gui.GetClassName(hwnd) or ""
        except Exception:
            cls = ""
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        exe = self._exe(pid)
        if exe.lower() == "applicationframehost.exe":
            exe = self._uwp_child_exe(hwnd, pid) or (title + ".exe" if title else exe)
        return exe, title, cls


# The front window on macOS: the frontmost process and its focused window's title
# (window 1 if the app doesn't report a focused window). watcher/enforce.py's osascript
# fallback picks the window the same way, so what it checks is what the watcher saw.
# Window titles need Accessibility permission for whatever runs this (Terminal, iTerm,
# Inky.app's Python child); without it the title comes back "".
MAC_FRONT_WINDOW = """
    set w to missing value
    try
        set w to value of attribute "AXFocusedWindow" of p
    end try
    if w is missing value then
        try
            set w to window 1 of p
        end try
    end if
"""
_MAC_FRONT = """
tell application "System Events"
    set p to first application process whose frontmost is true
    set n to name of p
    set t to ""
""" + MAC_FRONT_WINDOW + """
    if w is not missing value then
        try
            set t to value of attribute "AXTitle" of w
        end try
    end if
end tell
if t is missing value then set t to ""
return n & linefeed & (t as text)
"""
_MAC_AX_ON = 'tell application "System Events" to return UI elements enabled'
_MAC_TAB = {  # only asked when System Events gave no title (no Accessibility permission)
    "Google Chrome": 'tell application "Google Chrome" to return title of active tab of front window',
    "Brave Browser": 'tell application "Brave Browser" to return title of active tab of front window',
    "Microsoft Edge": 'tell application "Microsoft Edge" to return title of active tab of front window',
    "Arc": 'tell application "Arc" to return title of active tab of front window',
    "Safari": 'tell application "Safari" to return name of current tab of front window',
}
AX_HINT = ("watcher: no window titles, so Inky only sees app names. Give the app running this "
           "(Terminal, iTerm or Inky.app) Accessibility access: System Settings > Privacy & Security "
           "> Accessibility, switch it on, then restart it.")


class MacBackend:
    """macOS: front app + window title through osascript (System Events).

    The fallback watcher when Inky.app (which watches natively) isn't running.
    """

    def __init__(self) -> None:
        self._warned = False

    @staticmethod
    def _osa(script: str) -> str:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or "osascript failed")
        return r.stdout.rstrip("\n")

    def _check_access(self) -> None:
        """Print the Accessibility hint once, if System Events says UI scripting is off."""
        if self._warned:
            return
        self._warned = True
        try:
            on = self._osa(_MAC_AX_ON).strip().lower() == "true"
        except Exception:
            on = False
        if not on:
            print(AX_HINT, flush=True)

    def read(self) -> tuple[str, str, str] | None:
        out = self._osa(_MAC_FRONT)
        app, _, title = out.partition("\n")
        app, title = app.strip(), title.strip()
        if not title and app in _MAC_TAB:
            try:
                title = self._osa(_MAC_TAB[app]).strip()
            except Exception:
                pass
        if not title and app and app.lower() not in IGNORE_EXES:
            self._check_access()
        if app and SELF_RE.search(app) and not SELF_RE.search(title):
            title = "Inky"          # Inky.app's own window (or its menu) in front: that's "away", never activity
        return app, title, ""


def make_backend():
    return WindowsBackend() if sys.platform == "win32" else MacBackend()


# --------------------------------------------------------------------------------------
# Poster: one background thread, always sends the newest event, retries quietly
# --------------------------------------------------------------------------------------

class Poster:
    def __init__(self, server: str, dry_run: bool = False) -> None:
        self.url = fast_local(server).rstrip("/") + "/event"
        self.dry_run = dry_run
        self._latest: dict | None = None
        self._cv = threading.Condition()
        self._down = False
        if not dry_run:
            threading.Thread(target=self._run, name="poster", daemon=True).start()

    def submit(self, app: str, title: str, away: bool = False) -> None:
        ev = {"device": "laptop", "app": app, "title": title}
        if away:
            ev["away"] = True
        if self.dry_run:
            ev["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            _line(ev, "dry-run")
            return
        with self._cv:
            self._latest = ev                            # a newer window replaces an unsent one
            self._cv.notify()

    def _run(self) -> None:
        import httpx
        # One client for the whole run: keep-alive, so each post reuses the open connection.
        client = httpx.Client(timeout=httpx.Timeout(15.0, connect=2.0),
                              limits=httpx.Limits(max_keepalive_connections=1, keepalive_expiry=60.0))
        while True:
            with self._cv:
                while self._latest is None:
                    self._cv.wait()
                ev = self._latest
            ev = {**ev, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
            try:
                r = client.post(self.url, json=ev)
                r.raise_for_status()
                try:
                    label = r.json().get("label", "?")
                except Exception:
                    label = "?"
                if self._down:
                    print(f"watcher: connected to {self.url}", flush=True)
                    self._down = False
                _line(ev, label)
                self._done(ev)
            except (httpx.TransportError, OSError):
                if not self._down:
                    print(f"watcher: server not reachable at {self.url}, retrying quietly...", flush=True)
                    self._down = True
                time.sleep(1.0)                          # keep the newest event, try again
            except Exception as e:                       # HTTP 4xx/5xx or anything odd: drop it
                print(f"watcher: post failed ({e.__class__.__name__}: {str(e)[:120]})", flush=True)
                self._done(ev)

    def _done(self, ev: dict) -> None:
        with self._cv:
            if self._latest is not None and all(self._latest.get(k) == ev.get(k) for k in ("app", "title", "away")):
                self._latest = None


def _line(ev: dict, label: str) -> None:
    title = ev["title"] if len(ev["title"]) <= 90 else ev["title"][:89] + "…"
    if ev.get("away"):
        title = "(Inky's page in front: away)"
    try:
        print(f"{ev['ts'][11:]}  {ev['app']:<14} | {title}  -> {label}", flush=True)
    except Exception:
        pass


# --------------------------------------------------------------------------------------
# Main loop
# --------------------------------------------------------------------------------------

def observe(raw: tuple[str, str, str] | None) -> tuple[str, str] | None:
    """Raw backend reading -> (friendly app, clean title), or None if it's not activity."""
    if raw is None:
        return None
    exe, title, cls = raw
    if is_ignored(title, exe, cls):
        return None
    app = friendly_app(exe)
    clean = clean_title(title, exe)
    if is_ignored(clean, exe, cls):
        return None
    return app, clean


def run(server: str, dry_run: bool = False, interval: float = POLL_S, stable: int = STABLE_POLLS,
        duration: float = 0.0, verbose: bool = False) -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")        # emoji titles on a cp1252 console
        except Exception:
            pass
    backend = make_backend()
    poster = Poster(server, dry_run)
    deb = Debouncer(stable=stable, transient=max(stable * 2, TRANSIENT_POLLS))
    print(f"watcher: {'dry run' if dry_run else 'posting to ' + poster.url}, "
          f"{type(backend).__name__}, every {interval:.1f}s. Ctrl+C to stop.", flush=True)
    end = time.monotonic() + duration if duration > 0 else None
    last_err = ""
    while end is None or time.monotonic() < end:
        t0 = time.monotonic()
        try:
            raw = backend.read()
            key = deb.feed(observe(raw), away=is_self(raw))
            if key is AWAY:
                poster.submit(*AWAY, away=True)
            elif key:
                poster.submit(*key)
            last_err = ""
        except Exception as e:                           # never let one bad poll kill the loop
            msg = f"{e.__class__.__name__}: {e}"
            if verbose or msg != last_err:
                print(f"watcher: {msg[:160]}", flush=True)
            last_err = msg
        time.sleep(max(0.05, interval - (time.monotonic() - t0)))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Inky laptop watcher: posts the front window to the server.")
    ap.add_argument("--server", default=DEFAULT_SERVER, help="server base URL (env GREMLIN_SERVER)")
    ap.add_argument("--dry-run", action="store_true", help="print events, don't post")
    ap.add_argument("--interval", type=float, default=POLL_S, help="seconds between polls (0.5)")
    ap.add_argument("--stable", type=int, default=STABLE_POLLS, help="polls a title must hold before posting (2)")
    ap.add_argument("--duration", type=float, default=0.0, help="stop after N seconds (0 = run forever)")
    ap.add_argument("--verbose", action="store_true", help="print every poll error")
    a = ap.parse_args(argv)
    try:
        run(a.server, a.dry_run, a.interval, max(1, a.stable), a.duration, a.verbose)
    except KeyboardInterrupt:
        print("\nwatcher: stopped")


if __name__ == "__main__":
    main()
