"""Every number and name Inky depends on. Behaviour rules from docs/PLAN.md.

Demo mode swaps the timing set so the whole demo fits in 3 minutes.
Read timings through `t()` at the moment you need them, never cache them,
so `POST /demo?on=1` takes effect immediately.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

# --- Lemonade -----------------------------------------------------------------
# 127.0.0.1, not localhost: "localhost" may try ::1 first (Windows always does) and an IPv4-only
# listener then costs 1-2 s per new connection. lemonade.py falls back to localhost once if 127.0.0.1 refuses.
LEMONADE_URL = os.environ.get("GREMLIN_LEMONADE_URL", "http://127.0.0.1:13305/api/v1")
LEMONADE_TIMEOUT = 30.0

# Lemonade model names, as `lemonade list` shows them on macOS (Apple Silicon: llama.cpp,
# whisper.cpp and Kokoro all on Metal). On an 8 GB Mac the 4B is the tight part; the lighter
# fallback is GREMLIN_ROAST_MODEL=Qwen3.5-2B-GGUF (2.0 GB instead of 3.6 GB).
ROAST_MODEL = os.environ.get("GREMLIN_ROAST_MODEL", "Qwen3.5-4B-GGUF")   # roast writer + talk-back
# The prompted judge follows the roast model unless set on its own, so one LLM stays loaded.
PROMPTED_JUDGE_MODEL = os.environ.get("GREMLIN_PROMPTED_JUDGE_MODEL", ROAST_MODEL)
STT_MODEL = os.environ.get("GREMLIN_STT_MODEL", "Whisper-Base")          # accepts WAV only
TTS_MODEL = os.environ.get("GREMLIN_TTS_MODEL", "kokoro-v1")
VOICE = os.environ.get("GREMLIN_VOICE", "bm_fable")  # Inky: young, British, unhurried
VOICE_SPEED = 1.1

# --- Judge --------------------------------------------------------------------
# "prompted" (Qwen3.5-4B in Lemonade) | "gremlin" (our trained model) | "rules" (keyword baseline)
JUDGE = os.environ.get("GREMLIN_JUDGE", "prompted")

# Gremlin-Judge (B5). Filled in at the 15:00 decision from the model card.
# GGUF on disk in ~/inky/models, with `lemonade config set extra_models_dir=$HOME/inky/models`
# -> its Lemonade name is "extra.<filename without .gguf>".
GREMLIN_JUDGE_MODEL = os.environ.get("GREMLIN_JUDGE_MODEL", "extra.gremlin-judge")
# Exact prompt the model was trained on. {input} is the input JSON (task, device, app, title, minute).
GREMLIN_JUDGE_SYSTEM = os.environ.get("GREMLIN_JUDGE_SYSTEM", "")
GREMLIN_JUDGE_TEMPLATE = os.environ.get("GREMLIN_JUDGE_TEMPLATE", "{input}")

LABELS = ("on_task", "off_task", "neutral")
JUDGE_TIMEOUT = 8.0               # seconds; a slower answer counts as neutral (cached when it arrives)
JUDGE_WARMUP_TIMEOUT = 120.0
JUDGE_CACHE_SIZE = 512
JUDGE_PREFILTER = True            # "New Tab", "Loading…", empty laptop titles -> neutral without the model
PROMPTED_JUDGE_MAX_TOKENS = 4
GREMLIN_JUDGE_MAX_TOKENS = 6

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
DEAL_DEFAULT_MINUTES = 2      # a deal where the model didn't say how long
ROAST_WAIT_S = 1.5            # laptop slip: wait this long for the prepared roast, then use "{app}? Really?"
PHONE_ROAST_WAIT_S = 2.5      # /phone/verdict: same, while the Shortcut waits for the answer
PROUD_S = 5.0                 # mood stays "proud" this long after praise
REPORT_HOLD_S = 600.0         # report card stays up this long (or until the next toggle), then idle
INTENT_SHOW_S = 8.0           # /state last_intent clears after this long
MAX_POMODOROS = 8             # cap on "N Pomodoros" in the task sentence

_demo = os.environ.get("GREMLIN_DEMO", "0") == "1"


def demo() -> bool:
    return _demo


def set_demo(on: bool) -> None:
    global _demo
    _demo = bool(on)


def t() -> Timings:
    """The timing set in force right now."""
    return DEMO if _demo else NORMAL
