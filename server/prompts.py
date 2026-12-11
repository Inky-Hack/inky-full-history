"""Roast and talk-back prompts (C3, C4). STUB."""
from __future__ import annotations


def write_roast(ctx: dict) -> str:
    return f"{ctx['app']}? Really?"


def talk_back(ctx: dict, said: str) -> dict:
    """-> {"reply": str, "intent": "excuse"|"allow"|"deal"|"rough_day"|"chat", "deal_minutes": int|None}"""
    return {"reply": "Nice try.", "intent": "chat", "deal_minutes": None}


def line(kind: str, ctx: dict | None = None) -> str:
    """Fixed and short lines: greeting, task_ack, praise, bargain, break_start, break_over,
    break_overrun, pomodoro_done, report, deal_over."""
    return {
        "greeting": "What are we working on?",
        "praise": "Look at you. Actual work.",
        "bargain": "Quitting already? Five more minutes and I'll shut up.",
        "break_start": "Break. Go touch grass.",
        "break_over": "Break's over. Back to it.",
    }.get(kind, "")
