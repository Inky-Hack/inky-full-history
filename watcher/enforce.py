"""minimise_foreground() (A2). The server calls it at level 2 and on new off-task windows at level 3.

Never raises. Never minimises the Inky page, the desktop, the taskbar or Alt-Tab.
Imports fine on any OS: off Windows it is a no-op that prints, unless
GREMLIN_ENFORCE_MAC=1, which hides the frontmost app on a Mac (dev only).
"""
from __future__ import annotations

import os
import subprocess
import sys

try:
    from watcher.laptop import is_ignored
except ImportError:  # run from inside watcher/
    from laptop import is_ignored  # type: ignore

try:
    import win32con
    import win32gui
    _WIN = True
except Exception:  # not Windows, or pywin32 missing
    _WIN = False


def _minimise_windows() -> bool:
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        print("enforce: no foreground window")
        return False
    title = win32gui.GetWindowText(hwnd) or ""
    try:
        cls = win32gui.GetClassName(hwnd) or ""
    except Exception:
        cls = ""
    if is_ignored(title, "", cls):
        print(f"enforce: skipped {title or cls!r}")
        return False
    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    if not win32gui.IsIconic(hwnd):
        # Some windows (fullscreen video, other integrity levels) ignore ShowWindow; ask politely.
        win32gui.PostMessage(hwnd, win32con.WM_SYSCOMMAND, win32con.SC_MINIMIZE, 0)
    print(f"enforce: minimised {title[:80]!r}")
    return True


_MAC_HIDE = """
tell application "System Events"
    set p to first application process whose frontmost is true
    set t to ""
    try
        set t to name of window 1 of p
    end try
    return (name of p) & linefeed & t
end tell
"""


def _hide_mac() -> bool:
    r = subprocess.run(["osascript", "-e", _MAC_HIDE], capture_output=True, text=True, timeout=3)
    app, _, title = r.stdout.rstrip("\n").partition("\n")
    if r.returncode != 0 or is_ignored(title, app):
        print(f"enforce: skipped {app!r}")
        return False
    subprocess.run(["osascript", "-e",
                    f'tell application "System Events" to set visible of application process "{app}" to false'],
                   capture_output=True, timeout=3)
    print(f"enforce: hid {app!r}")
    return True


def minimise_foreground() -> bool:
    """Minimise the front window. Returns True if something was minimised. Never raises."""
    try:
        if _WIN:
            return _minimise_windows()
        if sys.platform == "darwin" and os.environ.get("GREMLIN_ENFORCE_MAC") == "1":
            return _hide_mac()
        print("minimise")
        return False
    except Exception as e:
        print(f"enforce: failed ({e.__class__.__name__}: {e})")
        return False


if __name__ == "__main__":
    import time
    print("Minimising the front window in 3 s. Switch to the window to test.")
    time.sleep(3)
    minimise_foreground()
