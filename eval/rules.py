"""Keyword baseline a normal site blocker would use (B4).

This is the "before" in the comparison: what Cold Turkey / Freedom / Screen Time style
blocking does. It looks at names, never at what the page is about or what the task is.

1. off_task if the app or the title contains a blocked keyword (youtube, netflix, tiktok,
   instagram, reddit, twitch, steam, snapchat, facebook), or the app is "X".
2. neutral if the app is a messaging or system app (list below).
3. on_task otherwise.

Judgment calls, decided the way a typical blocker ships, not tuned on the held-out set:
- Discord is NOT blocked. The plan's keyword list doesn't contain it, and blockers treat it
  as a chat app (people use it for study groups), so it falls under messaging -> neutral.
- Email (Mail, Outlook) is messaging -> neutral. Webmail in a browser (Gmail in Chrome) is
  just a website, so it falls through to on_task, as a domain blocker would let it through.
- The neutral list matches the app name only; a blocker decides per app, not per title.
"""
from __future__ import annotations

OFF_KEYWORDS = ("youtube", "netflix", "tiktok", "instagram", "reddit", "twitch", "steam", "snapchat", "facebook")
OFF_APPS = {"x"}

MESSAGING_APPS = {
    "whatsapp", "messages", "imessage", "telegram", "signal", "slack", "discord", "teams",
    "microsoft teams", "messenger", "mail", "outlook", "zoom",
}
SYSTEM_APPS = {
    "settings", "system settings", "system preferences", "finder", "file explorer", "explorer",
    "calendar", "clock", "authenticator", "task manager", "control panel", "app store", "camera",
    "photos", "calculator", "weather", "phone", "contacts",
}
NEUTRAL_APPS = MESSAGING_APPS | SYSTEM_APPS


def judge_rules(task: str, device: str, app: str, title: str, minute: int) -> str:
    a = (app or "").strip().lower()
    t = (title or "").strip().lower()
    if a in OFF_APPS or any(k in a or k in t for k in OFF_KEYWORDS):
        return "off_task"
    if a in NEUTRAL_APPS:
        return "neutral"
    return "on_task"
