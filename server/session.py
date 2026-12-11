"""Inky's session: state machine, timers, escalation, allowlist, memory (B3).

Phases: idle -> awaiting_task -> focus <-> break, plus bargain and report.
Follows "Behaviour rules" in docs/PLAN.md. Every timing is read through
config.t() at the moment it's used, so demo mode switches live.

Design notes (for the other lanes):
- Time is injectable (`Session(clock=...)`), and so is the way background work
  starts (`spawn=...`), so tests run instantly and deterministically.
- The RLock guards all state. Model calls (judge, write_roast, talk_back, line)
  never run while it's held: state changes are decided under the lock, then
  side effects (speak, minimise, background threads) run after it's released.
- Clocks are integrated in `_advance(now)`: grace, off-task and clean time only
  run in the focus phase and outside a deal; `neutral` simply doesn't add time,
  which is how it "pauses the off-task clock".
- Laptop slips are counted by tick() when the grace expires. Phone slips are
  counted only in phone_verdict(), once per open, so one open = at most one slip.
- Time-based escalation (level 1->2, 2->3) only follows the laptop: a phone whose
  "Is Closed" automation never fired must not keep escalating forever.
- Escalation timing: both time-based steps count off-task time from the START of
  the off-task episode (the first off_task after on_task; neutral pauses it), so
  level 1->2 = grace + level2_after_s (demo: 4 + 15 = 19 s, normal 8 + 60 = 68 s)
  and level 2->3 = level3_after_s (demo 30 s, normal 3 min). The first slip (the
  level-1 roast) comes at the grace (demo 4 s). A 2nd / 3rd slip raises the level
  at once, as before. One reference point, so switching windows mid-episode can't
  stretch one step and not the other.
- Holding: a device's activity can be "held" (`_Dev.hold`): "away" when the
  watcher reports Inky's own page or an ignored window in front, "minimised" once
  minimise_foreground() really hid the offending window. A held device counts as
  neutral for every clock (its `label` is "neutral"), but its last real activity
  is kept so talk-back still argues about the MrBeast video behind Inky's page.
  The next real event for the device clears the hold.
- Late lines: a roast written in the background is only spoken if, at that
  moment, the device is still off task in the same episode (see `_say_later`'s
  guard and `_arm`'s writer). Neutral and away cancel a pending roast but keep
  the slip.
- Phone: its activity is dropped PHONE_STALE_S after the verdict (or after the
  grace + PHONE_STALE_S with no verdict), and at once after a bounce, so a missed
  "Is Closed" can't hold the session off task. It's never carried into a new session.
- Quitting early is a conversation (the "bargain"): a tap (or "I want to stop") in focus/break asks
  for a reason (step "asking", BARGAIN_REASON_S to answer). /talk answers: a fair reason ends it
  warmly; a weak one gets a guilt trip plus "five more minutes and I'll stop asking" (step "guilt").
  Then "fine" = the five-minute quit deal (back to focus; once it's served the next tap ends it, no
  questions), insisting or tapping = it ends with a guilt line. Tapping without any reason ends it
  too ("No reason? Bold."). Silence = keep going. The report records quit_reason / quit_verdict.
- report: stays on screen until the next toggle (which starts a new session) or
  REPORT_HOLD_S, then idle. /talk while idle or in report starts a session with
  that sentence as the task.
"""
from __future__ import annotations

import importlib
import logging
import math
import re
import threading
import time
from collections import Counter
from typing import Callable

from server import config

log = logging.getLogger("inky.session")

PHONE = "phone"
LAPTOP = "laptop"
WORKING = ("awaiting_task", "focus", "break", "bargain")
INTENTS = ("excuse", "allow", "deal", "rough_day", "chat")

# Fixed lines: used when prompts.line()/write_roast() fail or return nothing.
PHONE_STALE_S = 25.0      # phone activity is forgotten this long after its verdict ("Is Closed" may never fire)
TOGGLE_DEBOUNCE_S = 1.5   # NFC tags double-fire: a second /toggle within this window is ignored
# Quitting early asks for a reason out loud; answering takes longer than the old 20 s tap window.
# Same in normal and demo mode. Lives here because config.py belongs to another lane: a
# `bargain_reason_s` on config.t() or config (or config.BARGAIN_REASON_S) wins if one appears.
BARGAIN_REASON_S = 30.0
BARGAIN_JUDGE_GRACE_S = 15.0   # a reason still being judged holds the window open this much longer
QUIT_DEAL_MINUTES = 5          # "Five more minutes and I'll stop asking" (an asked-for number, at most this)
LAST_SLIP_TALK_S = 90.0        # talk-back may name the app you slipped to this long after (you closed it since)

FALLBACK = {
    "greeting": "What are we working on?",
    "task_ack": "{task}. {pomodoros} Pomodoro{plural}. I'll be watching.",
    "praise": "There it is. Actual work.",
    "bargain": "Quitting at minute {minute}? Five more minutes and I'll leave you alone.",
    "bargain_kept": "Good call. Back to {task}.",
    "break_start": "Break. Step away from the screen.",
    "break_over": "Break's over. Back to {task}.",
    "break_overrun": "That break ended {over_minutes} minutes ago. {task} is waiting.",
    "deal_over": "Deal's done. {app} can wait. {task} can't.",
    "report": "{focus_minutes} focus minutes, {slips} slips. {worst_line}",
    "roast": "{app}? Really?",
    "deal_refused": "You already had your deal at {clock}. Not twice. Back to {task}.",
    "cancelled": "Fine. Another time.",
    "no_task": "I didn't catch the task. What are we working on?",
    "talk_fail": "Nice try.",
    "bargain_ask": "Quitting at minute {minute}? Give me one good reason.",
    "quit_fair": "Fair enough. Go. I'll keep your seat warm.",
    "quit_guilt": "That's not a reason, that's a mood. Five more minutes and I'll stop asking.",
    "quit_final": "Noted. I'll remember this.",
    "quit_no_reason": "No reason? Bold. Fine.",
    "bargain_silence": "Silence. I'll take that as 'keep going'.",
    "quit_deal": "Deal. Five minutes, then I'll stop asking.",
    "quit_deal_done": "That's your extra time. Deal kept. Tap if you still want out. I won't ask.",
    "quit_deal_broken": "We had a deal. Tap again if you're breaking it.",
    "quit_free": "You kept your end. Go on, then.",
}
BARGAIN_INTENTS = ("bargain_ask", "bargain_fair", "bargain_weak", "bargain_keep", "bargain_quit")


def _bargain_window() -> float:
    for v in (getattr(config.t(), "bargain_reason_s", None), getattr(config, "bargain_reason_s", None),
              getattr(config, "BARGAIN_REASON_S", None)):
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return float(v)
    return BARGAIN_REASON_S


def _fmt(template: str, ctx: dict) -> str:
    try:
        return template.format(**ctx)
    except Exception:
        return re.sub(r"\{[^}]*\}", "", template).strip()


def _call(module: str, fn: str, *args, default=None):
    """Call module.fn(*args); any failure (import error mid-edit, model down) -> default."""
    try:
        f = getattr(importlib.import_module(module), fn, None)
        if f is None:
            return default
        return f(*args)
    except Exception as e:
        log.warning("%s.%s failed: %r", module, fn, e)
        return default


def _judge(task: str, device: str, app: str, title: str, minute: int) -> str:
    label = _call("server.judge", "judge", task, device, app, title, minute, default="neutral")
    return label if label in config.LABELS else "neutral"


def _line(kind: str, ctx: dict) -> str:
    text = _call("server.prompts", "line", kind, ctx, default="")
    if isinstance(text, str) and text.strip():
        return text.strip()
    if kind == "report":
        worst = ctx.get("worst_app")
        ctx = {**ctx, "worst_line": f"Worst offender: {worst}." if worst else "Not one slip. Suspicious."}
    return _fmt(FALLBACK.get(kind, ""), ctx)


def _roast(ctx: dict) -> str:
    text = _call("server.prompts", "write_roast", ctx, default="")
    if isinstance(text, str) and text.strip():
        return text.strip()
    return _quick_roast(ctx)


def _talk_back(ctx: dict, said: str) -> dict:
    res = _call("server.prompts", "talk_back", ctx, said, default=None)
    if not isinstance(res, dict) or not isinstance(res.get("reply"), str) or not res["reply"].strip():
        return {"reply": FALLBACK["talk_fail"], "intent": "chat", "deal_minutes": None}
    intent = res.get("intent") if res.get("intent") in INTENTS else "chat"
    mins = res.get("deal_minutes")
    try:
        mins = int(mins) if mins is not None else None
    except (TypeError, ValueError):
        mins = None
    return {"reply": res["reply"].strip(), "intent": intent, "deal_minutes": mins}


def _judge_quit(ctx: dict, reason: str) -> dict:
    """prompts.judge_quit_reason, validated; on any failure the reason counts as weak."""
    res = _call("server.prompts", "judge_quit_reason", ctx, reason, default=None)
    if (not isinstance(res, dict) or res.get("verdict") not in ("fair", "weak")
            or not isinstance(res.get("reply"), str) or not res["reply"].strip()):
        return {"verdict": "weak", "reply": _fixed("quit_guilt"), "category": "unsure"}
    return {"verdict": res["verdict"], "reply": res["reply"].strip(), "category": res.get("category")}


def _quit_precheck(said: str) -> dict | None:
    res = _call("server.prompts", "quit_precheck", said, default=None)
    return res if isinstance(res, dict) else None


def _speak(text: str) -> None:
    if text:
        _call("server.voice", "speak", text)


# --- the pre-recorded voice (config.VOICE_SOURCE == "library") ----------------------
# prompts.line / write_roast / talk_back / judge_quit_reason already answer with clip texts in library
# mode; these cover the few lines the session writes itself, so no line ever falls outside the library.
_LIB_KIND = {"no_task": "ask_task", "quit_guilt": "quit_unsure"}


def _library() -> bool:
    return getattr(config, "VOICE_SOURCE", "tts") == "library"


def _fixed(kind: str, ctx: dict | None = None) -> str:
    """A session-written fixed line: the library clip in library mode, else the FALLBACK template."""
    ctx = dict(ctx or {})
    if _library():
        text = _call("server.library", "line", _LIB_KIND.get(kind, kind), ctx, default="")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return _fmt(FALLBACK.get(kind, ""), ctx)


def _quick_roast(act: dict | None) -> str:
    """"{app}? Really?": the instant line when the written roast isn't ready."""
    act = act or {}
    if _library():
        text = _call("server.library", "quick_roast", act.get("app", ""), act.get("title", ""),
                     act.get("device") or LAPTOP, default="")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return _fmt(FALLBACK["roast"], {"app": act.get("app", "")})


def _voice_new_session() -> None:
    """A new session: the library may use every clip again (no repeats within one session)."""
    if _library():
        _call("server.library", "new_session")


def _minimise(app: str, title: str) -> bool:
    """minimise_foreground(expect_app, expect_title): True only if it really hid that window.

    Older builds of watcher.enforce take no arguments; those are called bare, and a
    None result counts as "not minimised". Never raises.
    """
    try:
        f = getattr(importlib.import_module("watcher.enforce"), "minimise_foreground", None)
        if f is None:
            return False
        try:
            res = f(expect_app=app or None, expect_title=title or None)
        except TypeError:
            if _accepts_expect(f):
                raise          # the TypeError came from inside: don't hit an unchecked window
            res = f()
        return bool(res) if res is not None else False
    except Exception as e:
        log.warning("watcher.enforce.minimise_foreground failed: %r", e)
        return False


def _accepts_expect(f) -> bool:
    try:
        import inspect
        params = inspect.signature(f).parameters
    except (TypeError, ValueError):
        return False
    return "expect_app" in params or any(p.kind == p.VAR_KEYWORD for p in params.values())


def _warmup() -> None:
    for mod in ("server.judge", "server.voice", "server.prompts"):
        _call(mod, "warmup")
    # Fixed lines are rendered to WAV up front so they play instantly (PLAN C5).
    try:
        lines = getattr(importlib.import_module("server.prompts"), "FIXED_LINES", None)
    except Exception:
        lines = None
    if lines:
        _call("server.voice", "prerender", list(lines))


def _prerender_task(task: str) -> None:
    lines = _call("server.prompts", "session_lines", task, default=None)
    if lines:
        _call("server.voice", "prerender", list(lines))


# --- task sentence parsing -------------------------------------------------------
_NUMS = {"a": 1, "an": 1, "one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_POMO_RE = re.compile(
    r"[\s,;:.\-–—]*(?:\b(?:and|for|with|do|in)\s+)?"
    r"\b(\d+|a|an|one|single|two|three|four|five|six|seven|eight|nine|ten)\s+"
    r"(?:pomodoro|pomodori|pomo|pom)(?:'?s|es)?\b[\s,;:.!\-–—]*",
    re.IGNORECASE,
)
_FILLER_RE = re.compile(
    r"^\s*(?:(?:um+|uh+|so|okay|ok|well|right|hey|hi|inky)\b[\s,]*)*"
    r"(?:(?:i'?m|i am|we'?re|we are|i'?ll be|i will be|i'?m gonna be|i'?m going to be|"
    r"i want to|i need to|i have to|i'?ll|i will|let'?s|today i'?m|today i'?ll)\s+)?"
    r"(?:(?:be\s+)?(?:working on|work on|doing|do)\s+|(?:my|the)\s+task\s+is\s+|task\s*[:\-]\s*|"
    r"it'?s\s+)?",
    re.IGNORECASE,
)


def parse_task(said: str, default_count: int) -> tuple[str, int]:
    """"Stats assignment, two Pomodoros" -> ("Stats assignment", 2)."""
    text = said.strip()
    count = default_count
    m = _POMO_RE.search(text)
    if m:
        word = m.group(1).lower()
        count = int(word) if word.isdigit() else _NUMS.get(word, default_count)
        text = (text[: m.start()] + " " + text[m.end():]).strip()
    text = _FILLER_RE.sub("", text, count=1)
    text = re.sub(r"\s+", " ", text).strip(" ,.;:!-–—\"'")
    if text.lower().endswith(" please"):
        text = text[:-7].rstrip(" ,")
    if text:
        text = text[0].upper() + text[1:]
    return text, max(1, min(config.MAX_POMODOROS, count))


# Bargain answers. Checked in order: explicit keep (negation-aware), then a clear quit,
# then a plain "okay/fine/deal" (accepting the offer). Anything else -> talk-back.
_NEG = r"(?:not|never|don'?t|do not|won'?t|will not|didn'?t|isn'?t|ain'?t)"
_KEEP_RE = re.compile(
    r"\b(?:keep (?:going|working|at it)|i'?ll keep|carry on|continu\w*|let me finish|i'?ll finish|"
    r"finish (?:this|it|up|the)|back to (?:work|it)|five more|one more|more minutes|"
    r"(?:i'?m|i am) " + _NEG + r" (?:done|finished|quitting|stopping)|" + _NEG + r" (?:done|finished)|"
    r"" + _NEG + r" (?:\w+ ){0,3}(?:quit|stop|give up)|you win)\b",
    re.I)
_QUIT_RE = re.compile(
    r"\b(?:quit(?:ting)?|stop(?:ping)?|(?:i'?m|i am|we'?re|we are) (?:done|finished|out)|end (?:it|this|the session|session)|"
    r"let me go|no deal|give up|i give up|that'?s it|enough)\b",
    re.I)
_ACCEPT_RE = re.compile(r"\b(?:ok|okay|fine|alright|all right|deal|go on|you'?re right)\b", re.I)


def bargain_answer(said: str) -> str | None:
    """"keep", "quit", or None when it isn't clear (then it's talk-back's turn)."""
    if _KEEP_RE.search(said):
        return "keep"
    if _QUIT_RE.search(said):
        return "quit"
    if _ACCEPT_RE.search(said):
        return "keep"
    return None


# Quitting early. After the guilt trip: insisting ends it, accepting takes the five-minute deal.
_INSIST_RE = re.compile(
    r"\b(?:anyway|still|no|nope|nah|don'?t care|bye|goodbye|not interested|i said|whatever|"
    r"quit(?:ting)?|stop(?:ping)?|end (?:it|this|the session|session)|no deal|let me go|give up|"
    r"(?:i'?m|i am) (?:done|finished|out|off|leaving|going))\b", re.I)
_GUILT_ACCEPT_RE = re.compile(r"\b(?:ok|okay|fine|alright|all right|deal|go on|you'?re right|yes|yeah|yep|sure|"
                              r"fair|five|go on then|you win)\b", re.I)
# Saying you want to stop, during focus, opens the same bargain a tap does.
_QUIT_ASK_RE = re.compile(
    r"\b(?:i\s+(?:want|need|have|wanna|gotta|'d like|would like)\s+to\s+(?:quit|stop|end (?:the |this )?session|"
    r"go home|leave|be done|call it)|can i (?:quit|stop|go|leave)|let me (?:quit|stop|leave)|"
    r"(?:i'?m|i am)\s+(?:quitting|stopping|leaving|done for (?:today|the day|now|tonight))|"
    r"end (?:the |this )?session|i quit)\b", re.I)
_BECAUSE_RE = re.compile(r"\b(?:because|'?cause|cos|coz|since)\b", re.I)
_FILLER_WORDS_RE = re.compile(
    r"\b(?:no|yes|yeah|just|please|now|really|seriously|i|want|wanna|to|the|session|it|this|inky|so|well|um+|"
    r"uh+|actually|already|anyway|let|me|go|i'?m|am|for real|today|right|mate|ok|okay|oh|come on|i said|i do)\b",
    re.I)


def _bare(said: str, *patterns: re.Pattern) -> bool:
    """True when `said` is nothing but these phrases and filler: "okay, I quit" has no reason in it."""
    s = said
    for rx in patterns:
        s = rx.sub(" ", s)
    s = _FILLER_WORDS_RE.sub(" ", s)
    return not re.sub(r"[\W_]+", "", s)


class _Dev:
    """One device's current activity and its off-task episode."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.activity: dict | None = None   # {device, app, title, label}
        self.updated = 0.0
        self.seq = 0                        # newest event wins when judge calls overlap
        self.key: tuple | None = None       # (app, title) of the off-task run the grace clock follows
        self.grace_s = 0.0                  # off-task time on `key` (neutral pauses it)
        self.episode_off_s = 0.0            # off-task time since the episode started (escalation clock)
        self.slipped = False
        self.slipped_keys: set = set()
        self.gen = 0                        # roast generation; bumping it cancels the pending roast
        self.roast: dict | None = None
        self.open_id = 0                    # phone: one id per open
        self.open_at = 0.0                  # phone: when the current open arrived
        self.verdict: dict | None = None    # phone: the answer for the current open
        self.hold: str | None = None        # "away" | "minimised": counts as neutral, activity kept as context
        self.enforced_gen = -1              # the gen whose window minimise_foreground() hid

    @property
    def label(self) -> str | None:
        """The label the clocks see: a held device is neutral."""
        if self.hold and self.activity:
            return "neutral"
        return (self.activity or {}).get("label")

    def end_episode(self) -> bool:
        had = self.slipped
        self.key = None
        self.grace_s = self.episode_off_s = 0.0
        self.slipped = False
        self.slipped_keys = set()
        self.gen += 1
        self.roast = None
        return had


class Session:
    def __init__(self, clock: Callable[[], float] | None = None,
                 wall: Callable[[], float] | None = None,
                 spawn: Callable[[Callable[[], None]], None] | None = None,
                 sleep: Callable[[float], None] | None = None) -> None:
        self.lock = threading.RLock()
        self.clock = clock or time.monotonic
        self.wall = wall or time.time
        self.spawn = spawn or (lambda fn: threading.Thread(target=fn, daemon=True).start())
        self.sleep = sleep or time.sleep
        self._last_toggle = -math.inf
        self.devs = {LAPTOP: _Dev(LAPTOP), PHONE: _Dev(PHONE)}
        self.phase = "idle"
        self.last_line = ""
        self.report: dict | None = None
        self._say_seq = 0
        self._said_seq = 0
        self._bargain_ids = 0
        self._last = self.clock()
        self._reset_session()

    # --- memory ---------------------------------------------------------------
    def _reset_session(self) -> None:
        """Wipe everything a session remembers (the report is kept separately)."""
        self.task = ""
        self.total = 0
        self.index = 0
        self.phase_elapsed = 0.0
        self.session_start = self.clock()
        self.level = 0
        self.slips = 0
        self.slips_pomo = 0
        self.app_slips: Counter = Counter()
        self.slip_order: list[str] = []
        self.excuses: list[dict] = []
        self.allow: set = set()
        self.supportive = False
        self.deal_until: float | None = None
        self.deal_pomo: dict | None = None   # the deal taken in this Pomodoro
        self.last_deal: dict | None = None
        self.focus_s = 0.0
        self.clean_s = 0.0
        self.pomos_done = 0
        self.clean_pomo = False
        self.praise_due = False
        self.last_praise: float | None = None
        self.proud_until = 0.0
        self.bargain_at = 0.0
        self.bargain_from = "focus"
        self.bargain: dict | None = None      # {id, step: asking|guilt, reason, verdict, at, heard}
        self.quit_deal: dict | None = None    # {until, minutes, reason}: "five more minutes and I'll stop asking"
        self.quit_free = False                # the quit deal was kept: the next tap ends it, no questions
        self.report_at = 0.0
        self.overrun_since: float | None = None
        self.last_intent: str | None = None
        self.last_intent_at = 0.0
        self.last_slip: dict | None = None     # {device, app, title, at}: what a "but it's for research" defends
        for d in self.devs.values():
            d.end_episode()
            d.verdict = None
            if d.name == PHONE:
                d.seq += 1          # a judge call still running must not bring it back
                d.activity = None   # a phone open from before the session is stale
                d.hold = None
            elif d.activity:
                d.activity = {**d.activity, "label": "neutral"}

    # --- small helpers (call with the lock held) --------------------------------
    def _now(self) -> float:
        now = self.clock()
        self._advance(now)
        return now

    def _deal_active(self, now: float) -> bool:
        return self.deal_until is not None and now < self.deal_until

    def _any(self, label: str) -> bool:
        return any(d.label == label for d in self.devs.values())

    def _advance(self, now: float) -> None:
        dt = now - self._last
        self._last = max(self._last, now)
        if dt <= 0:
            return
        if self.phase in ("focus", "break"):
            self.phase_elapsed += dt
        if self.phase == "focus":
            off = self._any("off_task")
            if not off:
                self.focus_s += dt
            self.clean_s = 0.0 if off else self.clean_s + dt
            if not self._deal_active(now - dt):
                for d in self.devs.values():
                    if d.label == "off_task" and d.key is not None:
                        d.grace_s += dt
                        d.episode_off_s += dt
        elif self.phase == "break":
            self.clean_s += dt

    def _minute(self, now: float) -> int:
        if self.phase in ("idle", "awaiting_task", "report"):
            return 0
        return int(max(0.0, now - self.session_start) // 60)

    def _seconds_left(self) -> int:
        t = config.t()
        phase = self.bargain_from if self.phase == "bargain" else self.phase
        if phase == "focus":
            return max(0, math.ceil(t.pomodoro_s - self.phase_elapsed))
        if phase == "break":
            return max(0, math.ceil(t.break_s - self.phase_elapsed))
        return 0

    def _minutes_left(self) -> int:
        return math.ceil(self._seconds_left() / 60)

    def _clock_str(self) -> str:
        return time.strftime("%H:%M", time.localtime(self.wall()))

    def _allowed(self, device: str, app: str, title: str) -> bool:
        if device == PHONE:
            return ("phone_app", app.lower()) in self.allow
        if title:
            return ("title", title.lower()) in self.allow
        return ("app", app.lower()) in self.allow

    def _focus_dev(self) -> _Dev | None:
        """The device talk-back and the UI care about: an off-task one first, else the newest."""
        devs = [d for d in self.devs.values() if d.activity]
        if not devs:
            return None
        off = [d for d in devs if d.label == "off_task"]
        return max(off or devs, key=lambda d: d.updated)

    def _focus_activity(self) -> dict | None:
        """For talk-back: the real activity, even when it's held (MrBeast behind Inky's page)."""
        d = self._focus_dev()
        return dict(d.activity) if d else None

    def _shown_activity(self) -> dict | None:
        """For the UI: what the clocks see. A held activity shows as neutral, with why."""
        d = self._focus_dev()
        if not d:
            return None
        act = dict(d.activity)
        if d.hold:
            act["label"] = "neutral"
            act["held"] = d.hold
        return act

    # --- speaking -------------------------------------------------------------
    def _commit(self, text: str, post: list) -> None:
        """Show and speak a line that's already written (lock held)."""
        if not text:
            return
        self._say_seq += 1
        self._said_seq = self._say_seq
        self.last_line = text
        post.append(lambda: _speak(text))

    def _say_later(self, make: Callable[[], str], post: list,
                   guard: Callable[[], bool] | None = None) -> None:
        """Write a line in the background, then show and speak it unless something newer was said.

        `guard` is checked under the lock right before speaking: False drops the line
        (a roast that finished writing after you went back on task)."""
        self._say_seq += 1
        seq = self._say_seq

        def run() -> None:
            text = make()
            with self.lock:
                if not text or seq < self._said_seq:
                    return
                if guard is not None and not guard():
                    log.info("dropped a late line: %r", text[:60])
                    return
                self._said_seq = seq
                self.last_line = text
            _speak(text)

        post.append(lambda: self.spawn(run))

    def _line_later(self, kind: str, ctx: dict, post: list) -> None:
        self._say_later(lambda: _line(kind, ctx), post)

    def _run(self, post: list) -> None:
        for fn in post:
            try:
                fn()
            except Exception as e:
                log.warning("side effect failed: %r", e)

    # --- roasts ---------------------------------------------------------------
    def _roast_ctx(self, d: _Dev, now: float, level: int | None = None) -> dict:
        act = d.activity or {}
        app = act.get("app", "")
        last = self.excuses[-1]["excuse"] if self.excuses else None
        return {
            "task": self.task, "device": d.name, "app": app, "title": act.get("title", ""),
            "minute": self._minute(now), "minutes_left": self._minutes_left(),
            "level": level if level is not None else min(config.MAX_LEVEL, max(self.level + 1, self.slips_pomo + 1)),
            "slips_today": self.slips + 1, "same_app_slips": self.app_slips[app] + 1,
            "last_excuse": last, "supportive": self.supportive,
        }

    def _arm(self, d: _Dev, now: float, post: list) -> None:
        """Start the grace period for d's off-task activity and write the roast now."""
        d.gen += 1
        gen = d.gen
        ctx = self._roast_ctx(d, now)
        d.roast = {"gen": gen, "text": None, "wanted": False, "spoken": False,
                   "deadline": None, "ready": threading.Event(), "ctx": ctx}
        roast = d.roast

        def write() -> None:
            text = _roast(ctx)
            out: list = []
            with self.lock:
                roast["text"] = text
                roast["ready"].set()
                if (d.gen == gen and roast["wanted"] and not roast["spoken"]
                        and d.label == "off_task" and self.phase == "focus"):
                    roast["spoken"] = True
                    self._commit(text, out)
            self._run(out)

        post.append(lambda: self.spawn(write))

    def _count_slip(self, d: _Dev, now: float) -> int:
        app = (d.activity or {}).get("app", "")
        self.slips += 1
        self.slips_pomo += 1
        self.app_slips[app] += 1
        self.slip_order.append(app)
        self.level = min(config.MAX_LEVEL, max(self.level + 1, self.slips_pomo))
        d.slipped = True
        if d.key is not None:
            d.slipped_keys.add(d.key)
        self.clean_s = 0.0
        self.last_slip = {"device": d.name, "app": app, "title": (d.activity or {}).get("title", ""), "at": now}
        log.info("slip %s %s -> level %d", d.name, app, self.level)
        return self.level

    def _laptop_slip(self, d: _Dev, now: float, post: list) -> None:
        level = self._count_slip(d, now)
        r = d.roast
        if r and r["gen"] == d.gen and r["text"]:
            r["spoken"] = True
            self._commit(r["text"], post)
        elif r and r["gen"] == d.gen:
            r["wanted"] = True
            r["deadline"] = now + config.ROAST_WAIT_S
        else:
            self._commit(_quick_roast(d.activity), post)
        if level >= 2:
            self._enforce(d, post)

    def _escalate(self, d: _Dev, now: float, post: list) -> None:
        self.level = min(config.MAX_LEVEL, self.level + 1)
        log.info("escalate %s -> level %d", d.name, self.level)
        ctx = self._roast_ctx(d, now, level=self.level)
        gen = d.gen

        def still_off() -> bool:
            if self.phase != "focus" or self._deal_active(self.clock()):
                return False
            if d.gen == gen and d.label == "off_task":
                return True
            # Its window was minimised with this roast in flight: the line explains why,
            # unless you've already gone back on task.
            return d.enforced_gen == gen and d.label != "on_task"

        self._say_later(lambda: _roast(ctx), post, guard=still_off)
        if d.name != PHONE and self.level >= 2:
            self._enforce(d, post)

    # --- enforcement ------------------------------------------------------------
    def _enforce(self, d: _Dev, post: list) -> None:
        """Minimise d's offending window (after the lock is released). Only that window:
        the watcher checks the live foreground against app/title and skips anything else."""
        act = d.activity or {}
        app, title = act.get("app", ""), act.get("title", "")

        def run() -> None:
            if not _minimise(app, title):
                return
            out: list = []
            with self.lock:
                self._minimised(d, app, title, out)
            self._run(out)

        post.append(run)

    def _minimised(self, d: _Dev, app: str, title: str, post: list) -> None:
        """The window really went: it's no longer in front, so stop judging it (lock held).

        The activity stays (talk-back context) but is held as neutral; the off-task
        episode ends without praise (being minimised isn't going back on task)."""
        a = d.activity
        if not a or (a.get("app"), a.get("title")) != (app, title) or a.get("label") != "off_task":
            return          # a newer real event already replaced it
        r = d.roast
        if r and r["gen"] == d.gen and r["wanted"] and not r["spoken"]:
            r["spoken"] = True   # the slip's line is still due: say it now, with the minimise
            self._commit(r["text"] or _quick_roast(a), post)
        d.hold = "minimised"
        d.enforced_gen = d.gen
        d.end_episode()
        log.info("minimised %s | %s -> neutral", app, title)

    # --- applying a judged activity ----------------------------------------------
    def _apply(self, d: _Dev, act: dict, now: float, post: list) -> None:
        # The same window posted twice (the watcher re-posts after a one-poll gap) is harmless:
        # off_task keeps its key (no new grace, no re-arm, no level-3 minimise), on_task finds
        # the episode already ended (no praise), neutral has no roast left to cancel.
        d.activity = act
        d.hold = None
        d.updated = now
        label = act["label"]
        key = (act["app"], act["title"])
        focus = self.phase == "focus"
        if label == "off_task":
            if d.key != key:
                d.key = key
                d.grace_s = 0.0
                if focus:
                    self._arm(d, now, post)
                    if (d.name != PHONE and self.level >= config.MAX_LEVEL
                            and not self._deal_active(now)):
                        self._enforce(d, post)   # level 3: every new off-task window goes
        elif label == "on_task":
            if d.end_episode():
                self.praise_due = True
            if d.name == PHONE:
                d.verdict = None
            self._maybe_praise(now, post)
        else:
            self._pause(d)

    def _pause(self, d: _Dev) -> None:
        """Neutral (or away): the grace clock pauses because _advance only counts off_task.
        The slip count stays, but a roast still waiting to be said is cancelled."""
        if d.roast:
            d.roast["wanted"] = False

    def _maybe_praise(self, now: float, post: list) -> None:
        if not self.praise_due or self.phase != "focus":
            return
        if self._any("off_task") or not self._any("on_task"):
            return
        self.praise_due = False
        if self.last_praise is not None and now - self.last_praise < config.t().praise_every_s:
            return
        self.last_praise = now
        self.proud_until = now + config.PROUD_S
        act = self._focus_activity() or {}
        ctx = {"task": self.task, "app": act.get("app", ""), "minute": self._minute(now),
               "supportive": self.supportive}
        self._line_later("praise", ctx, post)

    def _rearm(self, now: float, post: list) -> None:
        """Entering focus: every off-task activity gets a fresh grace period."""
        for d in self.devs.values():
            d.key = None
            d.grace_s = 0.0
            d.roast = None
            d.gen += 1
            if d.label == "off_task" and d.activity:
                d.key = (d.activity["app"], d.activity["title"])
                if d.name != PHONE:
                    self._arm(d, now, post)

    def _judge_now(self, device: str, app: str, title: str) -> tuple[_Dev, int, str]:
        """Allowlist, then the judge (outside the lock). Returns (dev, seq, label)."""
        with self.lock:
            now = self._now()
            d = self.devs.setdefault(device, _Dev(device))
            d.seq += 1
            seq = d.seq
            task = self.task if self.phase in ("focus", "break", "bargain") else ""
            allowed = self._allowed(device, app, title)
            minute = self._minute(now)
        if allowed:
            return d, seq, "on_task"
        if not task:
            return d, seq, "neutral"
        return d, seq, _judge(task, device, app, title, minute)

    # --- endpoints --------------------------------------------------------------
    def on_event(self, ev: dict) -> str:
        device = str(ev.get("device") or LAPTOP).lower()
        if device not in (LAPTOP, PHONE):   # never create devices from request data
            return "neutral"
        app = str(ev.get("app") or "")
        title = str(ev.get("title") or "")
        if ev.get("away"):
            return self._away(device, app, title)
        d, seq, label = self._judge_now(device, app, title)
        post: list = []
        with self.lock:
            now = self._now()
            if d.seq == seq:   # a newer event for this device already landed: drop this one
                self._apply(d, {"device": device, "app": app, "title": title, "label": label}, now, post)
        self._run(post)
        return label

    def _away(self, device: str, app: str, title: str) -> str:
        """Inky's own page (or a window the watcher ignores) is in front: neutral for the
        clocks, but the last real activity stays as talk-back context."""
        with self.lock:
            now = self._now()
            d = self.devs.setdefault(device, _Dev(device))
            d.seq += 1             # a judge call still running for the previous window is stale
            d.updated = now
            if d.activity is None:
                d.activity = {"device": device, "app": app, "title": title, "label": "neutral"}
            elif not d.hold:
                d.hold = "away"
            self._pause(d)
        return "neutral"

    def _rejudge(self, device: str) -> str | None:
        with self.lock:
            d = self.devs.get(device)
            act = dict(d.activity) if d and d.activity else None
            held = bool(d and d.hold)
        if not act:
            return None
        if not held:
            return self.on_event(act)
        # Held (behind Inky's page / minimised): update the label for talk-back, keep the hold.
        d, seq, label = self._judge_now(device, act["app"], act["title"])
        with self.lock:
            if d.seq == seq and d.hold and d.activity:
                d.activity = {**d.activity, "label": label}
        return "neutral"

    def toggle(self) -> dict:
        post: list = []
        with self.lock:
            now = self._now()
            phase = self.phase
            if now - self._last_toggle < TOGGLE_DEBOUNCE_S:
                log.info("toggle ignored (double fire)")
                return {"focus": "on" if phase in WORKING else "off", "say": ""}
            self._last_toggle = now
            if phase in ("idle", "report"):
                self._reset_session()
                self.report = None
                self.phase = "awaiting_task"
                _voice_new_session()
                post.append(lambda: self.spawn(_warmup))
                kind, ctx = "greeting", {}
            elif phase == "awaiting_task":
                self.phase = "idle"
                self._commit(_fixed("cancelled"), post)
                kind = None
            elif phase == "bargain":
                parts = self._quit_by_tap(now)
                kind = "parts"
            else:   # focus or break: ending early is a conversation now
                parts = self._open_bargain(now)
                kind = "parts"
            if kind == "parts":   # after _end_session, which wipes the session's memory
                self.last_intent = "bargain_ask" if self.phase == "bargain" else "bargain_quit"
                self.last_intent_at = now
            focus = "on" if self.phase in WORKING else "off"
            log.info("toggle %s -> %s", phase, self.phase)
        self._run(post)
        if kind is None:
            return {"focus": focus, "say": self.last_line}
        text = self._say_parts(parts) if kind == "parts" else _line(kind, ctx)
        if kind != "parts":
            with self.lock:
                post = []
                self._commit(text, post)
            self._run(post)
        return {"focus": focus, "say": text}

    # --- quitting early: ask for a reason, release or guilt-trip ---------------------------
    def _bargain_ctx(self, now: float) -> dict:
        last = self.excuses[-1]["excuse"] if self.excuses else None
        return {"task": self.task, "minute": max(1, self._minute(now)), "minutes_left": self._minutes_left(),
                "slips": self.slips, "last_excuse": last, "supportive": self.supportive,
                "activity": self._focus_activity()}

    def _enter_bargain(self, now: float, step: str = "asking", reason: str | None = None,
                       verdict: str | None = None) -> None:
        if self.phase != "bargain":
            self.bargain_from = self.phase
        self.phase = "bargain"
        self.bargain_at = now
        self._bargain_ids += 1
        self.bargain = {"id": self._bargain_ids, "step": step, "reason": reason, "verdict": verdict,
                        "at": now, "heard": None}

    def _quit_deal_live(self, now: float) -> bool:
        return bool(self.quit_deal) and not self.quit_free and now < self.quit_deal["until"]

    def _open_bargain(self, now: float) -> list:
        """A tap (or "I want to stop") in focus or break. -> parts to say (lock held)."""
        if self.quit_free:              # the five-minute deal was kept: no questions
            reason = (self.quit_deal or {}).get("reason")
            return [("quit_free", {"task": self.task}), *self._end_parts(now, reason, "deal")]
        if self._quit_deal_live(now):   # tapping mid-deal: one warning, then it's a broken deal
            self._enter_bargain(now, "guilt", self.quit_deal.get("reason"), "weak")
            return [("quit_deal_broken", {"task": self.task, "deal_left": (self.quit_deal["until"] - now) / 60})]
        ctx = self._bargain_ctx(now)
        self._enter_bargain(now)
        return [("bargain_ask", {k: ctx[k] for k in ("task", "minute", "minutes_left", "supportive")})]

    def _quit_by_tap(self, now: float) -> list:
        """A tap during the bargain ends the session, with a line that fits how it went (lock held)."""
        b = self.bargain or {}
        if self.quit_free:
            return [("quit_free", {"task": self.task}),
                    *self._end_parts(now, (self.quit_deal or {}).get("reason"), "deal")]
        reason = b.get("reason") if b.get("step") == "guilt" else b.get("heard")
        if reason:                                  # guilt-tripped (or still being judged): insisting
            return [("quit_final", {"reason": reason}), *self._end_parts(now, reason, "weak")]
        supportive = self.supportive
        return [("quit_no_reason", {"supportive": supportive}),
                *self._end_parts(now, None, "fair" if supportive else "weak")]

    def _end_parts(self, now: float, reason: str | None, verdict: str) -> list:
        report = self._end_session(now, quit_reason=reason, quit_verdict=verdict)
        return [("report", report)]

    def _say_parts(self, parts: list) -> str:
        """Render (kind, ctx) parts or ready strings outside the lock; show and speak them as one line
        (two quick speak() calls could drop the first). -> the text."""
        text = " ".join(t for t in ((p if isinstance(p, str) else _line(*p)) for p in parts) if t).strip()
        post: list = []
        with self.lock:
            self._commit(text, post)
        self._run(post)
        return text

    def _bargain_talk(self, said: str, opened: bool = False) -> dict | None:
        """/talk during the bargain. None if the bargain is already over (caller treats it as normal talk)."""
        post: list = []
        with self.lock:
            now = self._now()
            b = self.bargain
            if self.phase != "bargain" or not b:
                return None
            step, bid = b["step"], b["id"]
            b["at"] = now                       # they answered: the window restarts while Inky thinks
            pre = None if _KEEP_RE.search(said) else _quit_precheck(said)
            fair = bool(pre and pre.get("verdict") == "fair")
            if _KEEP_RE.search(said):
                decision = "keep" if step == "asking" else "deal"
            elif fair:
                decision = "judge"
            elif step == "asking":
                if _QUIT_RE.search(said) and _bare(said, _QUIT_RE, _ACCEPT_RE):
                    decision = "no_reason"
                elif _ACCEPT_RE.search(said) and _bare(said, _ACCEPT_RE):
                    decision = "keep"
                else:
                    decision = "judge"
            elif _INSIST_RE.search(said):
                decision = "insist"
            elif _GUILT_ACCEPT_RE.search(said):
                decision = "deal"
            else:
                decision = "judge"
            parts: list = []
            intent = None
            if decision == "keep":
                kind = self._keep_going(now, post)
                parts, intent = [(kind, {"task": self.task})], "bargain_keep"
            elif decision == "deal":
                parts, intent = [self._take_quit_deal(now, said, post)], "bargain_keep"
            elif decision == "no_reason":
                parts, intent = [("quit_no_reason", {"supportive": self.supportive}),
                                 *self._end_parts(now, None, "fair" if self.supportive else "weak")], "bargain_quit"
            elif decision == "insist":
                reason = b.get("reason") or said
                parts, intent = [("quit_final", {"reason": reason}),
                                 *self._end_parts(now, reason, "weak")], "bargain_quit"
            else:
                b["heard"] = said
                ctx = self._bargain_ctx(now)
            if intent:
                self.last_intent, self.last_intent_at = intent, now
        self._run(post)
        if decision != "judge":
            return {"heard": said, "reply": self._say_parts(parts), "intent": intent}

        res = _judge_quit(ctx, said)            # the model, outside the lock (rules answer instantly)
        with self.lock:
            now = self._now()
            b = self.bargain
            if self.phase != "bargain" or not b or b["id"] != bid:
                log.info("quit verdict dropped: the bargain moved on")
                return {"heard": said, "reply": "", "intent": None}
            b["heard"] = None
            log.info("quit reason %r -> %s (%s)", said, res["verdict"], res.get("category"))
            if res["verdict"] == "fair":
                if res.get("category") == "rough":
                    self.supportive = True      # the report card is gentle too
                parts, intent = [res["reply"], *self._end_parts(now, said, "fair")], "bargain_fair"
            elif step == "asking":
                b.update(step="guilt", reason=said, verdict="weak", at=now)
                parts, intent = [res["reply"]], "bargain_weak"
            else:                               # guilt-tripped, and another weak reason: that's insisting
                reason = b.get("reason") or said
                parts, intent = [("quit_final", {"reason": reason}),
                                 *self._end_parts(now, reason, "weak")], "bargain_quit"
            self.last_intent, self.last_intent_at = intent, now
        return {"heard": said, "reply": self._say_parts(parts), "intent": intent}

    def _take_quit_deal(self, now: float, said: str, post: list) -> tuple:
        """Accepted the offer after the guilt trip: back to work; after the deal the next tap ends it, no questions."""
        if self._quit_deal_live(now):           # re-bargained mid-deal and backed down: the old deal stands
            self._keep_going(now, post)
            return ("bargain_kept", {"task": self.task})
        else:
            asked = _call("server.prompts", "asked_minutes", said, default=None)
            mins = asked if isinstance(asked, int) and not isinstance(asked, bool) else QUIT_DEAL_MINUTES
            mins = max(1, min(QUIT_DEAL_MINUTES, mins))
            self.quit_deal = {"until": now + mins * 60, "minutes": mins, "reason": (self.bargain or {}).get("reason")}
            self.quit_free = False
        self._keep_going(now, post)
        log.info("quit deal: %d more minutes", mins)
        return ("quit_deal", {"task": self.task, "deal_minutes": mins})

    def _end_session(self, now: float, quit_reason: str | None = None, quit_verdict: str | None = None) -> dict:
        """-> report; wipes memory except the report (lock held).
        quit_verdict: None (ended naturally) | "fair" | "weak" | "deal" (left after the five-minute deal)."""
        if self.phase == "focus" or (self.phase == "bargain" and self.bargain_from == "focus"):
            if self.phase_elapsed >= config.t().pomodoro_s:
                self.pomos_done += 1
        worst = None
        if self.app_slips:
            top = max(self.app_slips.values())
            worst = next(a for a in reversed(self.slip_order) if self.app_slips[a] == top)
        pool = [e for e in self.excuses if e.get("intent") == "excuse"] or self.excuses
        best = None
        if pool:
            best = max(reversed(pool), key=lambda e: len(e["excuse"]))["excuse"]
        self.report = {
            "task": self.task,
            "focus_minutes": round(self.focus_s / 60),
            "slips": self.slips,
            "worst_app": worst or None,
            "best_excuse": best,
            "pomodoros_done": self.pomos_done,
            "supportive": self.supportive,
            "quit_reason": quit_reason,
            "quit_verdict": quit_verdict,
        }
        report = dict(self.report)
        self._reset_session()
        _call("server.judge", "clear_cache")
        self.phase = "report"
        self.report_at = now
        log.info("report %s", report)
        return report

    def _start_session(self, task: str, count: int, now: float, post: list) -> None:
        self._reset_session()
        self.report = None
        self.task = task
        self.total = count
        self.session_start = now
        self._start_pomodoro(1, now, post)
        # Activities seen before the task was known were labelled neutral: judge them now.
        # (Not the phone: _reset_session dropped it; its next open is judged fresh.)
        for name, d in self.devs.items():
            if d.activity and name != PHONE:
                post.append(lambda n=name: self.spawn(lambda: self._rejudge(n)))

    def _start_pomodoro(self, index: int, now: float, post: list) -> None:
        self.phase = "focus"
        self.index = index
        self.phase_elapsed = 0.0
        self.slips_pomo = 0
        self.deal_pomo = None
        self.deal_until = None
        self._rearm(now, post)
        log.info("pomodoro %d/%d", index, self.total)

    def _keep_going(self, now: float, post: list) -> str:
        """Bargain kept: back to where we were. -> the line (lock held)."""
        self.phase = self.bargain_from
        self.bargain = None
        if self.phase == "focus":
            self._rearm(now, post)
        return "bargain_kept"

    def talk(self, said: str) -> dict:
        said = (said or "").strip()
        if not said:
            return {"heard": "", "reply": "", "intent": None}
        post: list = []
        with self.lock:
            now = self._now()
            phase = self.phase
            if phase in ("idle", "report", "awaiting_task"):
                task, count = parse_task(said, config.t().default_pomodoros)
                if not task:
                    if phase != "awaiting_task":
                        return {"heard": said, "reply": "", "intent": None}
                    reply = _fixed("no_task")
                    self._commit(reply, post)
                    kind = None
                else:
                    if phase != "awaiting_task":
                        post.append(lambda: self.spawn(_warmup))
                        _voice_new_session()
                    self._start_session(task, count, now, post)
                    post.append(lambda t=task: self.spawn(lambda: _prerender_task(t)))
                    kind, ctx = "task_ack", {"task": task, "pomodoros": count,
                                             "plural": "" if count == 1 else "s"}
            elif phase == "bargain":
                kind = "bargain"
            elif (phase in ("focus", "break") and _QUIT_ASK_RE.search(said) and not _KEEP_RE.search(said)):
                # "I want to stop" = the tap. With a reason in the same breath, it's judged at once.
                pre = _quit_precheck(said)
                has_reason = bool(_BECAUSE_RE.search(said)) or bool(pre and pre.get("category") != "shrug")
                parts = self._open_bargain(now)
                asking = self.phase == "bargain" and bool(self.bargain) and self.bargain["step"] == "asking"
                kind = "bargain" if has_reason and asking else "opened"
                if kind == "opened":
                    intent = "bargain_ask" if self.phase == "bargain" else "bargain_quit"
                    self.last_intent, self.last_intent_at = intent, now
            else:
                kind = "talk_back"
                act = self._focus_activity()
                ctx = {
                    "task": self.task,
                    "activity": act,
                    "excuses": [{k: e[k] for k in ("minute", "clock", "app", "excuse")} for e in self.excuses[-3:]],
                    "level": self.level,
                    "minute": self._minute(now),
                    "minutes_left": self._minutes_left(),
                    "last_deal": dict(self.last_deal) if self.last_deal else None,
                    "supportive": self.supportive,
                    # The slip they were just roasted for, even if it's closed now (the clip names it).
                    "last_slip": ({k: self.last_slip[k] for k in ("device", "app", "title")}
                                  if self.last_slip and now - self.last_slip["at"] <= LAST_SLIP_TALK_S else None),
                }
        self._run(post)
        post = []
        if kind is None:
            return {"heard": said, "reply": reply, "intent": "task"}
        if kind == "opened":
            return {"heard": said, "reply": self._say_parts(parts), "intent": intent}
        if kind == "bargain":
            res = self._bargain_talk(said)
            return res if res is not None else {"heard": said, "reply": "", "intent": None}   # it ended meanwhile
        if kind != "talk_back":
            reply = _line(kind, ctx)
            with self.lock:
                self._commit(reply, post)
            self._run(post)
            return {"heard": said, "reply": reply, "intent": "task" if kind == "task_ack" else "bargain"}

        res = _talk_back(ctx, said)
        reply = res["reply"]
        with self.lock:
            now = self._now()
            act = ctx["activity"]
            self.excuses.append({"minute": self._minute(now), "clock": self._clock_str(),
                                 "app": act.get("app") if act else None, "excuse": said,
                                 "intent": res["intent"]})
            in_session = self.phase in ("focus", "break", "bargain")
            intent = res["intent"]
            self.last_intent, self.last_intent_at = intent, now
            if in_session and intent == "allow" and act:
                self._allow(act, now)
            elif intent == "deal" and self.phase == "bargain":
                self._keep_going(now, post)        # "fine, five more minutes" = the bargain's deal
            elif in_session and intent == "deal" and self.phase == "focus":
                if self.deal_pomo:
                    reply = _fixed("deal_refused", {**self.deal_pomo, "task": self.task})
                    intent = self.last_intent = "excuse"   # refused: it was just an excuse
                else:
                    mins = res["deal_minutes"] or config.DEAL_DEFAULT_MINUTES
                    mins = max(1, min(config.DEAL_MAX_MINUTES, mins))
                    self.deal_until = now + mins * 60
                    self.deal_pomo = self.last_deal = {"minute": self._minute(now), "clock": self._clock_str(),
                                                       "minutes": mins}
                    for d in self.devs.values():   # a slip in progress is forgiven for the deal
                        if d.roast:
                            d.roast["wanted"] = False
                    log.info("deal %d min", mins)
            elif in_session and intent == "rough_day":
                self.supportive = True
            self._commit(reply, post)
        self._run(post)
        return {"heard": said, "reply": reply, "intent": intent}

    def _allow(self, act: dict, now: float) -> None:
        if act["device"] == PHONE:
            self.allow.add(("phone_app", act["app"].lower()))
        elif act.get("title"):
            self.allow.add(("title", act["title"].lower()))
        else:
            self.allow.add(("app", act["app"].lower()))
        d = self.devs.get(act["device"])
        if d and d.activity and (d.activity["app"], d.activity["title"]) == (act["app"], act["title"]):
            d.activity = {**d.activity, "label": "on_task"}
            d.hold = None
            d.end_episode()   # no praise: the reply was the answer
        log.info("allow %s", act)

    # --- phone ----------------------------------------------------------------
    def phone_open(self, app: str) -> dict:
        with self.lock:
            d = self.devs[PHONE]
            d.open_id += 1
            d.open_at = self.clock()
            d.verdict = None
            d.key = None          # every open is its own grace period and its own roast
            d.roast = None
            d.gen += 1
        self.on_event({"device": PHONE, "app": app, "title": ""})
        return {"wait": config.t().phone_grace_s}

    def phone_close(self, app: str) -> dict:
        post: list = []
        with self.lock:
            now = self._now()
            d = self.devs[PHONE]
            if d.activity is None or d.activity["app"].lower() == (app or "").lower() or not app:
                d.seq += 1          # a judge call still running for the open must not resurrect it
                d.activity = None
                d.verdict = None
                d.updated = now
                if d.end_episode():
                    self.praise_due = True
                self._maybe_praise(now, post)
        self._run(post)
        return {"ok": True}

    def phone_verdict(self, app: str) -> dict:
        """The Shortcut asks after its Wait. Blocks this request thread (never the lock)
        until the grace has really passed since the open, then for the roast."""
        none = {"say": "", "action": "none"}
        d = self.devs[PHONE]

        def live() -> bool:
            return (self.phase == "focus" and d.activity is not None
                    and d.activity["app"].lower() == (app or "").lower()
                    and d.label == "off_task" and not self._deal_active(self.clock()))

        def cached() -> dict | None:
            v = d.verdict
            if v and v["open_id"] == d.open_id and v["app"].lower() == (app or "").lower():
                return {"say": v["say"], "action": v["action"]}
            return None

        with self.lock:
            self._now()
            if (hit := cached()) is not None:
                return hit
            if not live():
                return none
            grace = float(config.t().phone_grace_s)
            early = min(grace, max(0.0, grace - (self.clock() - d.open_at)))
        if early > 0:   # the Shortcut asked before the grace was over: wait it out here
            self.sleep(early)
        with self.lock:
            self._now()
            if (hit := cached()) is not None:
                return hit
            if not live():
                return none
            r = d.roast
            ready = r["ready"] if r and r["gen"] == d.gen else None
        if ready is not None:
            ready.wait(config.PHONE_ROAST_WAIT_S)
        post: list = []
        with self.lock:
            now = self._now()
            if (hit := cached()) is not None:
                return hit
            if not live():
                return none
            level = self._count_slip(d, now)
            r = d.roast
            text = r["text"] if r and r["gen"] == d.gen and r["text"] else _quick_roast(d.activity)
            if r:
                r["spoken"] = True
            action = "bounce" if level >= 2 else "none"
            d.verdict = {"open_id": d.open_id, "app": d.activity["app"], "say": text, "action": action, "at": now}
            self._commit(text, post)   # the laptop says the same line at the same moment
            if action == "bounce":
                self._clear_phone(d, now)   # the Shortcut sends the phone to Inky's page: it left the app
        self._run(post)
        return {"say": text, "action": action}

    def _clear_phone(self, d: _Dev, now: float) -> None:
        """Forget the phone's activity without praise; its verdict stays for retries (lock held)."""
        d.seq += 1
        d.activity = None
        d.hold = None
        d.updated = now
        d.end_episode()

    def _expire_phone(self, now: float, t) -> None:
        """"Is Closed" may never fire: drop a phone activity that has outlived its verdict."""
        d = self.devs.get(PHONE)
        if not d or d.activity is None:
            return
        v = d.verdict if d.verdict and d.verdict["open_id"] == d.open_id else None
        since = (now - v["at"]) if v else (now - d.open_at - t.phone_grace_s)
        if since >= PHONE_STALE_S:
            log.info("phone %s expired", d.activity.get("app"))
            self._clear_phone(d, now)

    # --- the clock --------------------------------------------------------------
    def tick(self) -> None:
        post: list = []
        with self.lock:
            now = self._now()
            t = config.t()
            self._expire_phone(now, t)
            phase = self.phase
            if (self.quit_deal and not self.quit_free and now >= self.quit_deal["until"]
                    and phase in ("focus", "break", "bargain")):
                self.quit_free = True           # deal kept: the next tap ends it without questions
                if phase == "focus":
                    self._line_later("quit_deal_done", {"task": self.task,
                                                        "deal_minutes": self.quit_deal["minutes"]}, post)
            if phase == "bargain":
                b = self.bargain or {"at": self.bargain_at}
                window = _bargain_window() + (BARGAIN_JUDGE_GRACE_S if b.get("heard") else 0.0)
                if now - b["at"] >= window:     # no answer: silence counts as "keep going"
                    supportive = self.supportive
                    self._keep_going(now, post)
                    self._line_later("bargain_silence", {"task": self.task, "supportive": supportive}, post)
            elif phase == "report":
                if now - self.report_at >= config.REPORT_HOLD_S:
                    self.phase = "idle"
            elif phase == "break":
                if self.phase_elapsed >= t.break_s:
                    self._start_pomodoro(self.index + 1, now, post)
                    self.overrun_since = now
                    self._line_later("break_over", {"task": self.task}, post)
            elif phase == "focus":
                self._tick_focus(now, t, post)
        self._run(post)

    def _tick_focus(self, now: float, t, post: list) -> None:
        if self.deal_until is not None and now >= self.deal_until:
            self.deal_until = None
            for d in self.devs.values():
                if (d.activity or {}).get("label") == "off_task":   # held ones too
                    d.key = None   # re-judged below; still off task -> a fresh grace period
            post.append(lambda: self.spawn(self._after_deal))
        if self.phase_elapsed >= t.pomodoro_s:
            self._end_pomodoro(now, post)
            return
        deal = self._deal_active(now)
        for d in self.devs.values():
            r = d.roast
            if (r and r["wanted"] and not r["spoken"] and r["deadline"] is not None and now >= r["deadline"]
                    and r["gen"] == d.gen and d.label == "off_task"):
                r["spoken"] = True
                self._commit(_quick_roast(d.activity), post)
            if deal or d.name == PHONE or d.label != "off_task" or d.key is None:
                continue
            if d.key not in d.slipped_keys and d.grace_s >= t.laptop_grace_s:
                self._laptop_slip(d, now, post)
            # Both steps count from the episode start (see the module notes): 19 s / 30 s in demo.
            elif d.slipped and self.level == 1 and d.episode_off_s >= t.laptop_grace_s + t.level2_after_s:
                self._escalate(d, now, post)
            elif d.slipped and self.level == 2 and d.episode_off_s >= t.level3_after_s:
                self._escalate(d, now, post)
        self._maybe_praise(now, post)
        if self.level and not self._any("off_task") and self.clean_s >= t.level_reset_s:
            self.level = 0
            log.info("level reset")
        if self.overrun_since is not None:
            if self._any("on_task"):
                self.overrun_since = None
            elif now - self.overrun_since >= t.break_overrun_s:
                over = max(1, round((now - self.overrun_since) / 60))
                self.overrun_since = None
                self._line_later("break_overrun", {"task": self.task, "over_minutes": over}, post)

    def _end_pomodoro(self, now: float, post: list) -> None:
        clean = self.slips_pomo == 0
        if self.index < self.total:
            self.pomos_done += 1
            self.phase = "break"
            self.phase_elapsed = 0.0
            self.clean_pomo = clean
            self.deal_until = None
            self.overrun_since = None
            for d in self.devs.values():   # nothing is judged on a break
                d.key = None
                d.roast = None
                d.gen += 1
            self._line_later("break_start", {"index": self.index, "total": self.total, "clean": clean}, post)
            log.info("break after %d/%d (clean=%s)", self.index, self.total, clean)
        else:
            report = self._end_session(now)   # counts this finished Pomodoro
            self._line_later("report", report, post)

    def _after_deal(self) -> None:
        offs = []
        for name in list(self.devs):
            if self._rejudge(name) == "off_task":
                offs.append(name)
        if not offs:
            return
        post: list = []
        with self.lock:
            if self.phase != "focus":
                return
            act = self.devs[offs[0]].activity or {}
            self._line_later("deal_over", {"task": self.task, "app": act.get("app", "")}, post)
        self._run(post)

    # --- what the UI sees -----------------------------------------------------------
    def state(self) -> dict:
        with self.lock:
            now = self._now()
            return {
                "phase": self.phase,
                "task": self.task if self.phase != "report" else (self.report or {}).get("task", ""),
                "pomodoro": {"index": self.index, "total": self.total, "seconds_left": self._seconds_left()},
                "activity": self._shown_activity(),
                "level": self.level,
                "mood": self._mood(now),
                "last_line": self.last_line,
                "supportive": self.supportive,
                "report": dict(self.report) if self.phase == "report" and self.report else None,
                "watching": self._watching(now),
                "last_intent": self.last_intent if now - self.last_intent_at < config.INTENT_SHOW_S else None,
                "bargain": self._bargain_state(now),
                "quit_deal": self._quit_deal_state(now),
            }

    def _bargain_state(self, now: float) -> dict | None:
        """asking -> (guilt) -> released. "released" shows on the report card when the bargain ended it."""
        b = self.bargain
        if self.phase == "bargain" and b:
            left = _bargain_window() - (now - b["at"])
            return {"step": b["step"], "reason": b["reason"] or b.get("heard"), "verdict": b["verdict"],
                    "seconds_left": max(0, math.ceil(left)), "judging": bool(b.get("heard"))}
        rep = self.report
        if self.phase == "report" and rep and rep.get("quit_verdict"):
            return {"step": "released", "reason": rep.get("quit_reason"), "verdict": rep.get("quit_verdict"),
                    "seconds_left": 0, "judging": False}
        return None

    def _quit_deal_state(self, now: float) -> dict | None:
        """The "five more minutes and I'll stop asking" deal: time left, or free (the next tap ends it)."""
        d = self.quit_deal
        if not d or self.phase in ("idle", "awaiting_task", "report"):
            return None
        return {"seconds_left": max(0, math.ceil(d["until"] - now)), "free": self.quit_free}

    def _watching(self, now: float) -> bool:
        """True while an off-task grace period is running: a slip is about to happen."""
        if self.phase != "focus" or self._deal_active(now):
            return False
        for d in self.devs.values():
            if d.label != "off_task" or d.key is None:
                continue
            if d.name == PHONE:
                if not (d.verdict and d.verdict["open_id"] == d.open_id):
                    return True
            elif d.key not in d.slipped_keys:
                return True
        return False

    def _mood(self, now: float) -> str:
        if self.phase == "report":
            return "proud" if self.report and not self.report["slips"] else "calm"
        if now < self.proud_until or (self.phase == "break" and self.clean_pomo):
            return "proud"
        if self.level >= 2:
            return "furious"
        if self.level == 1:
            return "grumpy"
        return "calm"


session = Session()
