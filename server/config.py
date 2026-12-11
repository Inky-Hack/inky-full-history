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

# Inky's voice (founder's pick, 2026-12-11): ElevenLabs "Posh Josh", model eleven_v4 with emotion tags.
# Lines are pre-generated into a library; Kokoro above stays the offline fallback for anything unscripted.
ELEVEN_VOICE_ID = os.environ.get("INKY_ELEVEN_VOICE_ID", "NXaTw4ifg0LAguvKuIwZ")   # Posh Josh
ELEVEN_MODEL = os.environ.get("INKY_ELEVEN_MODEL", "eleven_v4")

# Where Inky's spoken lines come from (read at call time, so tests and scripts can switch it):
#   "library": the pre-rendered Posh Josh clips (server/library.py picks one, voice.py plays the mp3).
#              Every subtitle is exactly a clip's text; a line with no mp3 on disk is shown silently.
#   "tts":     the old path: the roast model writes the line, Kokoro speaks it.
# Never both at once: one voice per session.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE_SOURCE = os.environ.get("INKY_VOICE_SOURCE", os.environ.get("GREMLIN_VOICE_SOURCE", "library")).strip().lower()
VOICE_LIBRARY_DIR = os.environ.get("INKY_VOICE_DIR", os.path.join(_ROOT, "assets", "voice", "posh_josh"))
VOICE_LINES = os.environ.get("INKY_VOICE_LINES", os.path.join(_ROOT, "tools", "voice_library", "lines.json"))
# Focus minutes and slip counts are on the report card and in the subtitle; by default they are not
# spoken (the report's audio is intro, worst offender, excuse, verdict, sign-off). 1 = speak them too.
REPORT_NUMBERS_AUDIO = os.environ.get("INKY_REPORT_NUMBERS_AUDIO", "0") == "1"

# --- Judge --------------------------------------------------------------------
# "prompted" (Qwen3.5-4B in Lemonade) | "gremlin" (our trained model) | "rules" (keyword baseline)
JUDGE = os.environ.get("GREMLIN_JUDGE", "gremlin")   # trained Gremlin-Judge; "prompted" = Qwen3.5-4B fallback

# Gremlin-Judge (B5). Filled in at the 15:00 decision from the model card.
# GGUF on disk in ~/inky/models, with `lemonade config set extra_models_dir=$HOME/inky/models`
# -> its Lemonade name is "extra.<filename without .gguf>".
GREMLIN_JUDGE_MODEL = os.environ.get("GREMLIN_JUDGE_MODEL", "gremlin-judge")   # id as Lemonade 2026.50 lists it (no "extra." prefix)
# Exact prompt the model was trained on. {input} is the input JSON (task, device, app, title, minute).
# Exact system prompt Gremlin-Judge was trained on (training/PROMPT_TEMPLATE.md, section 1).
_GREMLIN_JUDGE_SYSTEM_DEFAULT = "Classify whether the user's current activity fits their stated task. Input is a JSON object with keys task, device, app, title, minute. Reply with EXACTLY ONE label and nothing else: on_task, off_task, or neutral.\nApply rules in order:\n1. Unclear/generic/empty title on laptop (New Tab, Loading..., Untitled, YouTube, (3) YouTube, Google, ChatGPT, Notion, Sign in) -> neutral. When torn between off_task and neutral, choose neutral.\n2. System utilities (Settings, Finder, File Explorer, Authenticator, Calendar, Clock, Calculator), email inboxes (Inbox - Gmail), and messaging apps (WhatsApp, Messages, Slack/Discord #general) -> neutral, unless the title clearly shows the conversation is about the task (on_task) or clearly entertainment like #memes (off_task).\n3. Background music and ambient audio (Spotify, Apple Music, lofi beats, rain/brown noise, classical study playlists on any platform including YouTube) -> neutral.\n4. Relevance beats platform: judge what the activity is ABOUT, not the site/app (YouTube, Google, Reddit, ChatGPT, LinkedIn, Amazon can each be on_task or off_task; LinkedIn Feed is off_task).\n5. Productive procrastination (unrelated legitimate work like personal website during thesis, Duolingo during stats, reorganising Notion before a pitch) -> off_task.\n6. Meta-productivity (study tips, how to study 12 hours, Notion setup, r/productivity) -> off_task.\n7. Thin pretext (loosely related movies/shows like Moneyball during stats, rabbit holes like author net worth, day-in-the-life vlogs, memes) -> off_task.\n8. On phone (title is always empty): social/entertainment apps (TikTok, Instagram, YouTube, Reddit, X, Snapchat, Twitch, Netflix) -> off_task; Duolingo is on_task ONLY for language practice (else off_task), Anki is on_task ONLY for flashcards/studying/language (else off_task), Kindle is on_task ONLY for reading (else off_task); messaging and utilities (WhatsApp, Messages, Authenticator, Calendar, Clock, Notes, Settings, Spotify, Discord, Slack) -> neutral.\n9. Ignore minute completely."
GREMLIN_JUDGE_SYSTEM = os.environ.get("GREMLIN_JUDGE_SYSTEM", _GREMLIN_JUDGE_SYSTEM_DEFAULT)
GREMLIN_JUDGE_TEMPLATE = os.environ.get("GREMLIN_JUDGE_TEMPLATE", "{input}")

LABELS = ("on_task", "off_task", "neutral")
JUDGE_TIMEOUT = 8.0               # seconds; a slower answer counts as neutral (cached when it arrives)
JUDGE_WARMUP_TIMEOUT = 120.0
JUDGE_CACHE_SIZE = 512
JUDGE_PREFILTER = True            # "New Tab", "Loading…", empty laptop titles -> neutral without the model
PROMPTED_JUDGE_MAX_TOKENS = 4
GREMLIN_JUDGE_MAX_TOKENS = 4          # as trained (PROMPT_TEMPLATE.md section 4)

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
