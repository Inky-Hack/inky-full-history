"""minimise_foreground() (A2). The server calls it at level 2 and on new off-task windows at level 3.

    minimise_foreground()                               # whatever is in front (old behaviour)
    minimise_foreground("Chrome", "Moneyball (2011) - Netflix")   # only if THAT is still in front

The live front window goes through the watcher's own observe() (same exe lookup, same
clean_title / friendly_app), so it is compared like for like with the event the server
judged. If the user already switched away, nothing happens and it returns False.

macOS (the demo machine): asks Inky.app first (POST 127.0.0.1:8765/minimise with
expect_app/expect_title; it watches windows natively and answers {"minimised": bool}).
If Inky.app isn't running, falls back to osascript: System Events sets AXMinimized on the
front window, after the same matching check. Needs Accessibility for whatever runs the
server (Terminal/iTerm). GREMLIN_ENFORCE=0 turns enforcement off (prints only).
Windows: pywin32 ShowWindow(SW_MINIMIZE), unchanged.

Never raises. Never minimises Inky's own windows, the desktop, the taskbar, the Dock or
Alt-Tab. Imports fine on any OS; elsewhere it is a no-op that prints.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time

try:
    from watcher.laptop import (MAC_FRONT_WINDOW, SELF_RE, MacBackend, WindowsBackend, clean_title,
                                friendly_app, observe)
except ImportError:  # run from inside watcher/
    from laptop import (MAC_FRONT_WINDOW, SELF_RE, MacBackend, WindowsBackend, clean_title,  # type: ignore
                        friendly_app, observe)

try:
    import win32con
    import win32gui
    _WIN = True
except Exception:  # not Windows, or pywin32 missing
    _WIN = False

MIN_PREFIX = 10          # a truncated title must keep at least this many characters to count as a match

_backend = None


def _windows_backend():
    global _backend
    if _backend is None:
        _backend = WindowsBackend()          # cheap: imports only, keeps the pid -> exe cache
    return _backend


# --------------------------------------------------------------------------------------
# Matching: is the live window still the one the server judged?
# --------------------------------------------------------------------------------------

_COUNT = re.compile(r"^\(\d+\+?\)\s*")       # "(3) YouTube": notification counts come and go
_ELLIPSIS = re.compile(r"(?:\.\.\.|…)\s*$")


def _norm(title: str) -> str:
    t = " ".join((title or "").split()).casefold()
    t = _COUNT.sub("", t)
    return _ELLIPSIS.sub("", t).strip()


def titles_match(live: str, expected: str) -> bool:
    """Equal after normalising, or one is a truncation of the other (at least MIN_PREFIX chars)."""
    a, b = _norm(live), _norm(expected)
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= MIN_PREFIX and long_.startswith(short)


def matches(obs: tuple[str, str] | None, expect_app: str | None, expect_title: str | None) -> bool:
    """obs is observe()'s (friendly app, clean title). None expectations are not checked."""
    if obs is None:
        return False
    app, title = obs
    if expect_app is not None and friendly_app(expect_app).casefold() != app.casefold():
        return False
    if expect_title is not None and not titles_match(title, clean_title(expect_title, expect_app or app)):
        return False
    return True


def _decide(raw, expect_app, expect_title) -> tuple[bool, str]:
    """-> (go, what to print). Refuses ignored windows (Inky page, desktop, taskbar, Alt-Tab)."""
    obs = observe(raw)
    if obs is None:
        shown = (raw[1] or raw[2] or raw[0]) if raw else "nothing"
        return False, f"enforce: skipped {shown!r} (ignored window)"
    if not matches(obs, expect_app, expect_title):
        return False, (f"enforce: front is {obs[0]} | {obs[1][:60]!r}, expected "
                       f"{expect_app} | {(expect_title or '')[:60]!r}: left alone")
    return True, f"{obs[0]} | {obs[1][:80]!r}"


# --------------------------------------------------------------------------------------
# Windows
# --------------------------------------------------------------------------------------

def _read_foreground_windows():
    """-> (hwnd, (exe, raw title, class)) of the live front window."""
    hwnd = win32gui.GetForegroundWindow()
    return hwnd, (_windows_backend().read_hwnd(hwnd) if hwnd else None)


def _minimise_hwnd(hwnd) -> bool:
    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    if not win32gui.IsIconic(hwnd):
        # Some windows (fullscreen video, other integrity levels) ignore ShowWindow; ask politely.
        win32gui.PostMessage(hwnd, win32con.WM_SYSCOMMAND, win32con.SC_MINIMIZE, 0)
        for _ in range(3):                       # PostMessage is async: give it up to 0.3 s
            time.sleep(0.1)
            if win32gui.IsIconic(hwnd):
                return True
        return False
    return True


def _minimise_windows(expect_app, expect_title) -> bool:
    hwnd, raw = _read_foreground_windows()
    if not hwnd or raw is None:
        print("enforce: no foreground window")
        return False
    go, msg = _decide(raw, expect_app, expect_title)
    if not go:
        print(msg)
        return False
    done = _minimise_hwnd(hwnd)
    print(f"enforce: minimised {msg}" if done else f"enforce: could not minimise {msg}")
    return done


# --------------------------------------------------------------------------------------
# macOS (the demo machine)
#   1. Inky.app (mac/): POST /minimise on 127.0.0.1:8765. It watches windows natively with
#      the Accessibility API and owns the one Accessibility grant, so it goes first.
#   2. Inky.app not running: osascript, System Events sets AXMinimized on the front window,
#      only after the same observe()/matches() check the Windows path uses.
# --------------------------------------------------------------------------------------

INKY_APP_URL = os.environ.get("GREMLIN_INKY_APP_URL", "http://127.0.0.1:8765")
INKY_APP_TIMEOUT = 1.5         # seconds for the whole call; the app answers in milliseconds

_NOT_RUNNING = object()        # Inky.app didn't take the connection: use the osascript fallback


def _is_inky(app: str | None, title: str | None) -> bool:
    """Inky's own windows (Inky.app, the Inky page, its terminals): never minimised."""
    return bool(SELF_RE.search(app or "") or SELF_RE.search(title or "") or
                (app or "").strip().casefold() in ("inky", "inky.app"))


def _ask_inky_app(expect_app, expect_title):
    """-> True / False from Inky.app, or _NOT_RUNNING if nothing listens on its port.

    A connect failure means the app isn't running, so the caller falls back. A slow or odd
    answer from a running app counts as "not minimised" (no fallback): the app may still act
    on it, and two minimisers racing on one window is worse than one missed minimise.
    """
    import httpx
    try:
        r = httpx.post(INKY_APP_URL.rstrip("/") + "/minimise",
                       json={"expect_app": expect_app, "expect_title": expect_title},
                       timeout=httpx.Timeout(INKY_APP_TIMEOUT, connect=min(0.5, INKY_APP_TIMEOUT)))
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return _NOT_RUNNING
    except httpx.HTTPError as e:
        print(f"enforce: Inky.app did not answer ({e.__class__.__name__}): left alone")
        return False
    if r.status_code == 404:
        return _NOT_RUNNING                      # something else on the port, not Inky.app
    try:
        r.raise_for_status()
        done = r.json().get("minimised")
    except Exception as e:
        print(f"enforce: Inky.app answered oddly ({e.__class__.__name__}): left alone")
        return False
    return done is True


def _read_foreground_mac():
    return MacBackend().read()


# Minimise the front window only if it is still the one that was checked: same process,
# same raw title. Both come in as argv, so no quoting problems. Prints ok / moved /
# refused / err:<message>.
_MAC_MINIMISE = """
on run argv
    set wantProc to item 1 of argv
    set wantTitle to item 2 of argv
    try
        tell application "System Events"
            set p to first application process whose frontmost is true
            if (name of p) is not wantProc then return "moved"
""" + MAC_FRONT_WINDOW + """
            if w is missing value then return "moved"
            set t to ""
            try
                set t to value of attribute "AXTitle" of w
            end try
            if t is missing value then set t to ""
            if (t as text) is not wantTitle then return "moved"
            set value of attribute "AXMinimized" of w to true
            repeat 5 times
                if (value of attribute "AXMinimized" of w) is true then return "ok"
                delay 0.1
            end repeat
            return "refused"
        end tell
    on error e
        return "err:" & e
    end try
end run
"""


def _minimise_front_mac(proc: str, raw_title: str) -> bool:
    r = subprocess.run(["osascript", "-e", _MAC_MINIMISE, proc, raw_title],
                       capture_output=True, text=True, timeout=3)
    out = (r.stdout or "").strip() or (r.stderr or "").strip()
    if out != "ok":
        print(f"enforce: osascript said {out[:120]!r}")
    return r.returncode == 0 and out == "ok"


def _minimise_mac_osascript(expect_app, expect_title) -> bool:
    raw = _read_foreground_mac()
    if raw is not None and _is_inky(raw[0], raw[1]):
        print("enforce: Inky's own window is in front: left alone")
        return False
    go, msg = _decide(raw, expect_app, expect_title)
    if not go:
        print(msg)
        return False
    done = _minimise_front_mac(raw[0], raw[1])   # process name + raw title, exactly as read
    print(f"enforce: minimised {msg}" if done else f"enforce: could not minimise {msg}")
    return done


def _minimise_mac(expect_app, expect_title) -> bool:
    if _is_inky(expect_app, expect_title):
        print("enforce: asked to minimise Inky itself: refused")
        return False
    res = _ask_inky_app(expect_app, expect_title)
    if res is not _NOT_RUNNING:
        print(f"enforce: Inky.app {'minimised' if res else 'left alone'} "
              f"{expect_app} | {(expect_title or '')[:60]!r}")
        return bool(res)
    return _minimise_mac_osascript(expect_app, expect_title)


def _mac_enforce_on() -> bool:
    """On by default on a Mac. GREMLIN_ENFORCE=0 (or the older GREMLIN_ENFORCE_MAC=0) turns it off."""
    return os.environ.get("GREMLIN_ENFORCE", "1") != "0" and os.environ.get("GREMLIN_ENFORCE_MAC", "1") != "0"


# --------------------------------------------------------------------------------------

def minimise_foreground(expect_app: str | None = None, expect_title: str | None = None) -> bool:
    """Minimise the front window, if it is still (expect_app, expect_title) when those are given.

    Returns True only if a window was actually minimised. Never raises.
    """
    try:
        if _WIN:
            return _minimise_windows(expect_app, expect_title)
        if sys.platform == "darwin" and _mac_enforce_on():
            return _minimise_mac(expect_app, expect_title)
        print("minimise" + (f" (expected {expect_app} | {expect_title!r})" if expect_app or expect_title else ""))
        return False
    except Exception as e:
        print(f"enforce: failed ({e.__class__.__name__}: {e})")
        return False


if __name__ == "__main__":
    print("Minimising the front window in 3 s. Switch to the window to test.")
    time.sleep(3)
    minimise_foreground()
