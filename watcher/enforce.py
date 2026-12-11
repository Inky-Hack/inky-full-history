"""minimise_foreground() (A2). The server calls it at level 2 and on new off-task windows at level 3.

    minimise_foreground()                               # whatever is in front (old behaviour)
    minimise_foreground("Chrome", "Moneyball (2011) - Netflix")   # only if THAT is still in front

The live front window goes through the watcher's own observe() (same exe lookup, same
clean_title / friendly_app), so it is compared like for like with the event the server
judged. If the user already switched away, nothing happens and it returns False.

Never raises. Never minimises the Inky page, the desktop, the taskbar or Alt-Tab.
Imports fine on any OS: off Windows it is a no-op that prints, unless
GREMLIN_ENFORCE_MAC=1, which hides the frontmost app on a Mac (dev only).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time

try:
    from watcher.laptop import MacBackend, WindowsBackend, clean_title, friendly_app, observe
except ImportError:  # run from inside watcher/
    from laptop import MacBackend, WindowsBackend, clean_title, friendly_app, observe  # type: ignore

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
# macOS (dev only)
# --------------------------------------------------------------------------------------

def _read_foreground_mac():
    return MacBackend().read()


def _hide_app_mac(app: str) -> bool:
    name = app.replace("\\", "\\\\").replace('"', '\\"')
    r = subprocess.run(["osascript", "-e",
                        f'tell application "System Events" to set visible of application process "{name}" to false'],
                       capture_output=True, timeout=3)
    return r.returncode == 0


def _hide_mac(expect_app, expect_title) -> bool:
    raw = _read_foreground_mac()
    go, msg = _decide(raw, expect_app, expect_title)
    if not go:
        print(msg)
        return False
    done = _hide_app_mac(raw[0])                 # the process name, not the friendly name
    print(f"enforce: hid {msg}" if done else f"enforce: could not hide {msg}")
    return done


# --------------------------------------------------------------------------------------

def minimise_foreground(expect_app: str | None = None, expect_title: str | None = None) -> bool:
    """Minimise the front window, if it is still (expect_app, expect_title) when those are given.

    Returns True only if a window was actually minimised. Never raises.
    """
    try:
        if _WIN:
            return _minimise_windows(expect_app, expect_title)
        if sys.platform == "darwin" and os.environ.get("GREMLIN_ENFORCE_MAC") == "1":
            return _hide_mac(expect_app, expect_title)
        print("minimise" + (f" (expected {expect_app} | {expect_title!r})" if expect_app or expect_title else ""))
        return False
    except Exception as e:
        print(f"enforce: failed ({e.__class__.__name__}: {e})")
        return False


if __name__ == "__main__":
    print("Minimising the front window in 3 s. Switch to the window to test.")
    time.sleep(3)
    minimise_foreground()
