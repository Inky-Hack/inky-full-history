"""Session state machine, timers, escalation, allowlist, memory (B3). STUB."""
from __future__ import annotations

import threading

from server import config


class Session:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.phase = "idle"
        self.task = ""
        self.activity = None
        self.last_line = ""

    # --- endpoints -----------------------------------------------------------
    def state(self) -> dict:
        return {
            "phase": self.phase,
            "task": self.task,
            "pomodoro": {"index": 0, "total": 0, "seconds_left": 0},
            "activity": self.activity,
            "level": 0,
            "mood": "calm",
            "last_line": self.last_line,
            "supportive": False,
            "report": None,
        }

    def toggle(self) -> dict:
        self.phase = "awaiting_task" if self.phase == "idle" else "idle"
        return {"focus": "on" if self.phase != "idle" else "off", "say": ""}

    def on_event(self, ev: dict) -> str:
        self.activity = {**ev, "label": "neutral"}
        return "neutral"

    def phone_open(self, app: str) -> dict:
        return {"wait": config.t().phone_grace_s}

    def phone_close(self, app: str) -> dict:
        return {"ok": True}

    def phone_verdict(self, app: str) -> dict:
        return {"say": "", "action": "none"}

    def talk(self, said: str) -> dict:
        return {"heard": said, "reply": "Nice try."}

    def tick(self) -> None:
        pass


session = Session()
