"""Every number and name Gremlin depends on. Behaviour rules from docs/PLAN.md.

Demo mode swaps the timing set so the whole demo fits in 3 minutes.
Read timings through `t()` at the moment you need them, never cache them,
so `POST /demo?on=1` takes effect immediately.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

# --- Lemonade -----------------------------------------------------------------
LEMONADE_URL = os.environ.get("GREMLIN_LEMONADE_URL", "http://localhost:13305/api/v1")
LEMONADE_TIMEOUT = 30.0

ROAST_MODEL = "Qwen3.5-4B-GGUF"          # roast writer + talk-back + prompted judge
PROMPTED_JUDGE_MODEL = "Qwen3.5-4B-GGUF"
STT_MODEL = "Whisper-Base"               # accepts WAV only
TTS_MODEL = "kokoro-v1"
VOICE = os.environ.get("GREMLIN_VOICE", "am_echo")   # pick by ear: am_echo, am_michael, bm_george, af_sky
VOICE_SPEED = 1.1

# --- Judge --------------------------------------------------------------------
# "prompted" (Qwen3.5-4B in Lemonade) | "gremlin" (our trained model) | "rules" (keyword baseline)
JUDGE = os.environ.get("GREMLIN_JUDGE", "prompted")

# Gremlin-Judge (B5). Filled in at the 15:00 decision from the model card.
# File on disk in C:\gremlin\models -> name is "extra.<filename without .gguf>".
GREMLIN_JUDGE_MODEL = os.environ.get("GREMLIN_JUDGE_MODEL", "extra.gremlin-judge")
# Exact prompt the model was trained on. {input} is the input JSON (task, device, app, title, minute).
GREMLIN_JUDGE_SYSTEM = os.environ.get("GREMLIN_JUDGE_SYSTEM", "")
GREMLIN_JUDGE_TEMPLATE = os.environ.get("GREMLIN_JUDGE_TEMPLATE", "{input}")

LABELS = ("on_task", "off_task", "neutral")

# --- Server -------------------------------------------------------------------
PORT = 8000
TICK_SECONDS = 0.25


# --- Behaviour rules (the numbers) ---------------------------------------------
@dataclass(frozen=True)
class Timings:
    pomodoro_s: int            # length of one Pomodoro
    break_s: int               # length of one break
    laptop_grace_s: float      # off_task this long before Gremlin reacts (laptop)
    phone_grace_s: int         # the Shortcut's Wait; returned by /phone?event=open
    level2_after_s: float      # still off task this long after a slip -> level 2
    level3_after_s: float      # off task this long in total -> level 3
    level_reset_s: float       # clean time on task before the level drops back to 0
    praise_every_s: float      # praise at most this often
    bargain_s: float           # tap again within this window to really quit
    break_overrun_s: float     # break this far over -> Gremlin calls you back
    default_pomodoros: int     # when the task doesn't say how many


NORMAL = Timings(
    pomodoro_s=25 * 60,
    break_s=5 * 60,
    laptop_grace_s=8,
    phone_grace_s=10,
    level2_after_s=60,
    level3_after_s=3 * 60,
    level_reset_s=5 * 60,
    praise_every_s=60,
    bargain_s=20,
    break_overrun_s=2 * 60,
    default_pomodoros=2,
)

DEMO = Timings(
    pomodoro_s=3 * 60,
    break_s=1 * 60,
    laptop_grace_s=4,
    phone_grace_s=5,
    level2_after_s=15,
    level3_after_s=30,
    level_reset_s=1 * 60,
    praise_every_s=60,
    bargain_s=20,
    break_overrun_s=2 * 60,
    default_pomodoros=1,
)

MAX_LEVEL = 3
DEAL_MAX_MINUTES = 5          # talk-back deals: at most this many minutes, once per Pomodoro

_demo = os.environ.get("GREMLIN_DEMO", "0") == "1"


def demo() -> bool:
    return _demo


def set_demo(on: bool) -> None:
    global _demo
    _demo = bool(on)


def t() -> Timings:
    """The timing set in force right now."""
    return DEMO if _demo else NORMAL
