"""Inky's words: the roast (C3), talk-back (C4) and every fixed line.

Inky is a drop of ink: the smart friend one year ahead of you at uni. Warm, dry, British,
unhurried, always on your side. The joke lands through understatement, never volume.
He mocks the choice, never the person.

Everything here is safe to call from the state machine: no function raises.
- write_roast(ctx)      model line, cleaned; canned line on any failure
- talk_back(ctx, said)  model JSON, validated; "Nice try." on bad JSON
- line(kind, ctx)       instant templates (praise too); report may use the model (4 s max)
- FIXED_LINES           exact strings worth pre-rendering at startup
- session_lines(task)   task-specific lines worth pre-rendering once the task is known
"""
from __future__ import annotations

import json
import os
import re
import string
import sys
import time
import unicodedata

from server import config, lemonade

# --- knobs (C lane) ----------------------------------------------------------------
ROAST_TIMEOUT = 8.0          # s; the roast is written during the grace period
TALK_TIMEOUT = 8.0           # s; push-to-talk reply
REPORT_TIMEOUT = 4.0         # s; report card via the model, else the template
ROAST_MAX_WORDS = 18         # what the prompt asks for
ROAST_HARD_CAP = 22          # what we let through
REPLY_HARD_CAP = 25
REPORT_MAX_WORDS = 45
# The report card closes the demo. The template reads every number right and ends on a joke; a 2B model
# was blander. Set GREMLIN_REPORT_MODEL=1 to let the model write it (4 s budget, template on any miss).
REPORT_USE_MODEL = os.environ.get("GREMLIN_REPORT_MODEL", "0") == "1"
INTENTS = ("excuse", "allow", "deal", "rough_day", "chat")
DEAL_MAX = getattr(config, "DEAL_MAX_MINUTES", 5)
# Phone apps that no excuse can unlock (phone titles are empty, so there's nothing to check the excuse against).
NEVER_ALLOW = {"tiktok", "instagram", "snapchat", "netflix", "steam", "reddit", "x", "twitter", "facebook",
               "twitch", "youtube shorts", "bereal", "candy crush"}
BROWSERS = {"chrome", "google chrome", "edge", "microsoft edge", "firefox", "safari", "brave", "opera", "arc", "vivaldi"}

NICE_TRY = {"reply": "Nice try.", "intent": "chat", "deal_minutes": None}


def _log(msg: str) -> None:
    print(f"PROMPTS: {msg}", file=sys.stderr, flush=True)


# =====================================================================================
# Small helpers: task as a noun phrase, what's on screen, numbers, cleaning model text
# =====================================================================================
_GERUND = {
    "write": "writing", "do": "doing", "apply": "applying", "study": "studying", "practise": "practising",
    "practice": "practising", "read": "reading", "revise": "revising", "learn": "learning", "prepare": "preparing",
    "finish": "finishing", "fix": "fixing", "make": "making", "build": "building", "code": "coding",
    "work": "working", "plan": "planning", "review": "reviewing", "edit": "editing", "draft": "drafting",
    "solve": "solving", "research": "researching", "clean": "cleaning", "update": "updating", "send": "sending",
    "file": "filing", "submit": "submitting", "translate": "translating", "memorise": "memorising",
    "memorize": "memorizing", "outline": "outlining", "analyse": "analysing", "analyze": "analyzing",
    "finalise": "finalising", "finalize": "finalizing", "debug": "debugging", "design": "designing",
    "answer": "answering", "complete": "completing", "start": "starting", "proofread": "proofreading",
}
_DETERMINERS = {"the", "a", "an", "your", "our", "this", "that", "some"}
_TRAILING_JUNK = {"of", "on", "for", "the", "and", "to", "a", "an", "my", "your", "in", "about", "with", "at", "by", "from"}
_PRONOUNS = {"my": "your", "i": "you", "me": "you", "mine": "yours", "i'm": "you're", "myself": "yourself"}


def task_phrase(task) -> str:
    """'Statistics assignment: linear regression' -> 'the Statistics assignment';
    'Write chapter 2 of my thesis on urban heat islands' -> 'writing chapter 2 of your thesis'.
    Reads naturally after 'back to', 'bold choice for', or as a sentence of its own."""
    t = str(task or "").strip()
    t = re.split(r"\s*[:;,(]\s*|\s+-\s+|\.\s", t)[0].strip(" .!?\"'")
    words = t.split()
    if not words:
        return "the task"
    words = [_PRONOUNS.get(w.lower(), w) for w in words]
    first = words[0].lower()
    if first in _GERUND:
        words[0] = _GERUND[first]
    elif first in _DETERMINERS:
        words[0] = first
    else:
        words.insert(0, "the")
    words = words[:6]
    while len(words) > 2 and words[-1].lower() in _TRAILING_JUNK:
        words.pop()
    return " ".join(words)


def task_topic(task) -> str:
    """Short barked form for level 3: 'Statistics assignment: linear regression' -> 'Statistics'."""
    t = re.split(r"\s*[:;,(]\s*|\s+-\s+|\.\s", str(task or "").strip())[0].strip(" .!?\"'")
    words = t.split()
    if not words:
        return "the task"
    if words[0].lower() in _GERUND or words[0].lower() in _DETERMINERS or words[0].lower() in _PRONOUNS:
        return task_phrase(task)
    if len(words) >= 2 and words[1].lower() in {"assignment", "homework", "essay", "exam", "revision", "coursework",
                                                "practice", "project", "report", "problem", "problems", "notes"}:
        return words[0]
    return " ".join(words[:3])


def on_screen(app, title, device: str = "laptop") -> str:
    """The thing to name: 'MrBeast' for a YouTube title, 'TikTok' on the phone, 'Steam' for the app."""
    app = str(app or "").strip()
    title = str(title or "").strip()
    if not title or device == "phone" or app.lower() not in BROWSERS:
        return app or "that"
    parts = [p.strip() for p in re.split(r"\s+[-|–—]\s+|\s+:\s+", title) if p.strip()]
    site = parts[-1] if len(parts) > 1 else ""
    head = parts[0] if parts else title
    head = re.split(r"[:|]", head)[0].strip().lstrip("#").strip()
    head = " ".join(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", head).split())   # "Moneyball (2011)" -> "Moneyball"
    if site.lower().startswith("r/"):
        return site                                  # a subreddit says it better than a question title
    if head and len(head.split()) <= 4:
        return head
    return site or app or "that"


_NUM = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "eleven", "twelve"]


def _num(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return str(n)
    return _NUM[n] if 0 <= n < len(_NUM) else str(n)


def _minutes(n) -> str:
    """Spoken duration: 'a minute', '3 minutes'."""
    try:
        n = max(0, int(round(float(n))))
    except (TypeError, ValueError):
        return "a few minutes"
    return "a minute" if n == 1 else f"{n} minutes"


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


_THINK = re.compile(r"<think>.*?(</think>|$)", re.S | re.I)
_PREFIX = re.compile(r"^\s*(inky|gremlin|line|reply|answer|output|assistant)\s*[:\-]\s*", re.I)
_SMART = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": ",", "—": ",",
                        "…": "..."})
# Hard safety net on model output. The prompt already forbids all of this; this catches the misses.
_BANNED = re.compile(
    r"\b(idiot|stupid|dumb|moron|imbecile|retard\w*|ugly|fat|loser|pathetic|worthless|useless|lazy|"
    r"adhd|autis\w*|depress\w*|anxiety|bipolar|psycho|crazy|insane|kill\s+yourself|kys|die|suicid\w*|"
    r"fuck\w*|shit\w*|bitch\w*|cunt|bastard|dick|slut|whore|fag\w*|nigg\w*|"
    r"damn|hell|crap|bloody)\b", re.I)


def _strip_symbols(s: str) -> str:
    out = []
    for ch in s:
        cat = unicodedata.category(ch)
        if cat in ("So", "Sk", "Cs", "Co", "Cn") or ch in "‍️*_`#~<>[]{}":
            continue
        out.append(ch)
    return "".join(out)


def clean_line(text, max_words: int = ROAST_MAX_WORDS, hard_cap: int = ROAST_HARD_CAP) -> str:
    """Model text -> one speakable line: no quotes, emoji, markdown or name prefix; short."""
    s = _THINK.sub("", str(text or "")).translate(_SMART)
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    s = lines[0] if lines else ""
    for _ in range(2):
        s = _PREFIX.sub("", s).strip()
        s = s.strip(" \"'")
    s = _strip_symbols(s).replace("!", ".")
    s = re.sub(r"\.{2,}", ".", s)
    s = re.sub(r"\s+([,.?])", r"\1", s)
    s = " ".join(s.split()).strip(" \"'")
    words = s.split()
    if len(words) > max_words:
        sentences = re.findall(r"[^.?]+[.?]?", s)
        kept: list[str] = []
        count = 0
        for sent in sentences:
            n = len(sent.split())
            if kept and count + n > max_words:
                break
            kept.append(sent.strip())
            count += n
        s = " ".join(kept)
        words = s.split()
        if len(words) > hard_cap:
            s = " ".join(words[:hard_cap]).rstrip(",;:") + "."
    return s.strip()


def is_safe(text: str) -> bool:
    return not _BANNED.search(text or "")


# =====================================================================================
# Templates with rotation
# =====================================================================================
_FMT = string.Formatter()
_turn: dict[str, int] = {}


def _fields(template: str) -> set[str]:
    return {f for _, f, _, _ in _FMT.parse(template) if f}


def _pick(key: str, variants: list[str], vals: dict) -> str:
    """Next variant (rotating) whose placeholders are all available, filled in."""
    usable = [v for v in variants if _fields(v) <= vals.keys()]
    if not usable:
        return ""
    i = _turn.get(key, 0)
    _turn[key] = i + 1
    return usable[i % len(usable)].format(**vals)


def _vals(ctx: dict | None) -> dict:
    """Every placeholder a template may use, only when the value is really there."""
    c = dict(ctx or {})
    v: dict = {}
    if c.get("task"):
        v["task"] = task_phrase(c["task"])
        v["Task"] = _cap(v["task"])
        v["Topic"] = _cap(task_topic(c["task"]))
        said = re.split(r"\s*[:;(]\s*", str(c["task"]).strip())[0].strip(" .!?\"'")
        if said and len(said.split()) <= 8:
            v["Said"] = _cap(said)
    thing = c.get("thing") or (on_screen(c.get("app"), c.get("title"), c.get("device") or "laptop")
                               if c.get("app") else "")
    if thing and thing != "that":
        v["thing"] = thing
        v["Thing"] = _cap(thing)
    if c.get("app"):
        v["app"] = str(c["app"])
        v["App"] = _cap(v["app"])
    for k in ("minute", "index", "total", "slips", "focus_minutes"):
        if isinstance(c.get(k), (int, float)) and not isinstance(c.get(k), bool):
            v[k] = int(c[k])
    if v.get("minute", 1) < 1:
        del v["minute"]   # "Minute 0" sounds broken; templates that need it are skipped
    if isinstance(c.get("minutes_left"), (int, float)) and c["minutes_left"] > 0:
        v["left"] = _minutes(c["minutes_left"])
    if isinstance(c.get("over_minutes"), (int, float)) and c["over_minutes"] > 0:
        v["over"] = _minutes(c["over_minutes"])
        v["Over"] = _cap(v["over"])
    if isinstance(c.get("pomodoros"), int) and c["pomodoros"] > 0:
        n = c["pomodoros"]
        v["n"] = _num(n)
        v["N"] = _cap(v["n"])
        v["s"] = "" if n == 1 else "s"
    excuse = str(c.get("last_excuse") or "").strip().strip(".!?\"' ")
    if excuse and len(excuse.split()) <= 8:
        v["excuse"] = excuse
        v["Excuse"] = _cap(excuse)
    return v


# --- Fixed and latency-critical lines (instant, pre-renderable) -----------------------------
GREETING = "What are we working on?"

TEMPLATES: dict[str, list[str]] = {
    "greeting": [GREETING],
    "task_ack": [
        "{Said}, {n} Pomodoro{s}. Right. I'll be watching, quietly.",
        "{Said}. {N} Pomodoro{s}. Phone face down, if you don't mind.",
        "Got it. {Said}, {n} round{s}. I'll keep the distractions honest.",
        "{Said}, {n} Pomodoro{s}. Lovely. Off you go.",
        "{Said}. Noted, in ink. Off you go.",
        "Right. Let's begin. I'll be watching, quietly.",
    ],
    "praise": [
        "Look at that. Actual work. I'm almost moved.",
        "And we're back. {Task} suits you.",
        "There it is. Quietly impressive.",
        "Back on {task}. I knew you'd come round.",
        "Minute {minute}, back at it. I'll pretend I wasn't worried.",
        "Good. That's the version of you I like working with.",
        "Welcome back. {Thing} didn't deserve you anyway.",
    ],
    "praise_supportive": [
        "That's it. Nice and steady.",
        "You came back. That counts for a lot.",
        "Good. One small bit at a time is still progress.",
        "There you are. No rush. You're doing fine.",
    ],
    "bargain": [
        "Quitting at minute {minute}? Five more minutes and I'll leave you alone.",
        "Leaving with {left} to go? Tap again if you mean it.",
        "Minute {minute}. Bit early to call it, isn't it? Tap again to stop.",
        "Stopping {task} already? Tap again and it goes in the report.",
        "Leaving already? Five more minutes and I'll leave you alone.",
    ],
    "bargain_kept": [
        "Good call. I'll pretend that never happened.",
        "Right. Back to {task}. Nobody saw anything.",
        "Wise. Future you just sent a thank-you note.",
        "Lovely. Where were we? {Task}.",
    ],
    "break_start": [
        "That's Pomodoro {index} of {total}. Take a break. Stand up, drink some water.",
        "Break time. Go and look at something that isn't a screen.",
        "Pomodoro {index} done. Rest your eyes. I'll keep the seat warm.",
        "Nicely done. Break. The phone isn't a break, for the record.",
    ],
    "pomodoro_done": [
        "That's Pomodoro {index} of {total}. Well earned.",
        "Pomodoro done. Not a bad bit of work, that.",
    ],
    "break_over": [
        "Break's over. {Task}, whenever you're ready. Which is now.",
        "Right, that's the break. Back to {task}.",
        "Time's up. {Task} has been very patient.",
        "Break over. Kettle off, back to the desk.",
    ],
    "break_overrun": [
        "Your break ended {over} ago. {Task} is starting to wonder.",
        "That's {over} over. At this point it's less a break, more a career change.",
        "{Over} past the break. I'm not saying anything. I'm just counting.",
        "Hello? Break finished {over} ago. Back to {task}, please.",
        "The break's over. Has been for a while. Back to the desk, please.",
    ],
    "deal_over": [
        "Time's up. Close {app}. A deal's a deal.",
        "Deal's done. {App} goes, {task} comes back.",
        "Those were your minutes. I kept my side. Your turn.",
        "Time. I trust you to close {app} yourself. Don't make me check.",
    ],
}

# Roast fallbacks: still name the thing and the task, in Inky's voice. Rotate per level.
ROAST_FALLBACKS: dict[str, list[str]] = {
    "1": [  # annoyed: a raised eyebrow
        "{Thing}. Bold choice for {task}.",
        "{Thing}. I don't remember that being part of {task}.",
        "Ah, {thing}. Is that for {task}? It isn't, is it.",
        "{Thing}. Fascinating. {Task} is just over here, when you're ready.",
        "Interesting tab. Not the one we agreed on, though.",
    ],
    "2": [  # irritated and personal
        "{Thing} again. Minute {minute}. {Task} hasn't moved since you left.",
        "Minute {minute}, and it's {thing}. {Left} left on {task}. Brilliant.",
        "'{Excuse}', you said. And yet, here we are. {Thing}.",
        "{Thing}, twice now. I'm starting to take this personally.",
        "Again. Really. {Task} is still waiting, and so am I.",
    ],
    "3": [  # exasperated, theatrical, firm
        "Right. That's it. {Thing} is closed. {Topic}. Now.",
        "{Thing}. Again. I can't watch this. {Topic}. Now.",
        "No. Absolutely not. Close {thing}. {Topic}, this minute.",
        "That's three. I'm done negotiating. {Topic}. Now.",
        "Right. Enough. Back to work. Now.",
    ],
    "supportive": [
        "{Thing} can wait. One small bit of {task}, then we'll see how you feel.",
        "No rush. Come back to {task} when you can. I'm right here.",
        "Let's leave {thing} for later. Five quiet minutes on {task}?",
        "Gently now. Back to the work, one small step.",
    ],
}

ROUGH_DAY_REPLIES = [
    "Thanks for telling me. Gentle mode for the rest of today. One small piece at a time.",
    "Okay. No more teasing today. Small steps, and I'm right here.",
    "Right, kinder me from now on. Start with the easiest bit. That's enough.",
]
DIDNT_CATCH = "Sorry, didn't catch that. Once more, a bit closer?"

FIXED_LINES: list[str] = []


def _collect_fixed() -> list[str]:
    out: list[str] = []
    pools = list(TEMPLATES.values()) + list(ROAST_FALLBACKS.values()) + [ROUGH_DAY_REPLIES, [DIDNT_CATCH, NICE_TRY["reply"]]]
    for pool in pools:
        for v in pool:
            if not _fields(v) and v not in out:
                out.append(v)
    return out


FIXED_LINES = _collect_fixed()


def session_lines(task: str) -> list[str]:
    """Task-specific template lines worth pre-rendering once the task is known (session start)."""
    v = _vals({"task": task})
    out: list[str] = []
    for kind in ("bargain_kept", "break_over", "praise"):
        for t in TEMPLATES[kind]:
            if _fields(t) and _fields(t) <= v.keys():
                s = t.format(**v)
                if s not in out:
                    out.append(s)
    return out


# =====================================================================================
# C3: the roast
# =====================================================================================
ROAST_SYSTEM = """You are Inky, a small drop of ink who lives in the user's laptop: the smart friend one year ahead of them at uni. Warm, dry, British, unhurried, always on their side. The user said they'd work on a task and has just drifted to something else. You get a short brief. Write ONE line Inky says out loud.

How Inky sounds: dry British wit. He never swears, never insults the person, uses no capital letters for emphasis and no exclamation marks, and no slang like "yo" or "dude". His patience runs out level by level:
- Level 1: annoyed, a raised eyebrow. Light, dry understatement.
- Level 2: properly irritated and personal. Bring in the minute, the time left, the repeat slips or their last excuse.
- Level 3: genuinely exasperated and theatrical. Short, punchy sentences, a bit of drama, then a firm order back to the task. Still dry underneath.

Rules:
- At most 18 words.
- Name what's on screen and the user's task. Use only facts and numbers from the brief.
- Mock the choice, never the person. Nothing about identity, body, looks, intelligence or mental health.
- If supportive mode is on, ignore the level: gentle and kind, no teasing at all, but still steer them back to the task.
- An ink or writing image is allowed now and then, never forced.
- Output only the line. No quotes, no emoji, no name.

Examples of the voice (other users, other tasks; never reuse their words):
Level 1, task statistics assignment, on screen MrBeast -> MrBeast. Bold choice for a stats assignment.
Level 1, task history essay, on screen a cat video -> Ah, cats. I don't recall them in the Tudors.
Level 2, task biology revision, on screen Netflix, minute 9, second time -> Netflix again, minute nine. The cell cycle isn't going to revise itself.
Level 3, task piano theory homework, on screen Twitch, third time -> Right. That's it. Twitch is closed. Scales. Now.
Supportive, task physics problem set, on screen Instagram -> Instagram can wait. One small problem first, then we'll see how you feel."""

_ROAST_KEYS = ("task", "device", "app", "title", "minute", "minutes_left", "level", "slips_today",
               "same_app_slips", "last_excuse", "supportive")
_LEVEL_WORD = {1: "annoyed", 2: "irritated", 3: "exasperated"}
# Words from the prompt's examples: if one shows up in a roast but not in the brief, the model copied an example.
_EXAMPLE_TERMS = ("mrbeast", "stats", "cat", "cats", "tudors", "netflix", "cell cycle", "biology", "piano",
                  "twitch", "scales", "physics", "instagram", "thesis", "regression")
_META = re.compile(r"\b(field|brief|level|same[ _]app|slips?[ _]today|supportive|on screen|minutes_left|json)\b", re.I)


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _minute(ctx: dict) -> int | None:
    """The session minute worth saying out loud: None before minute 1 ("minute 0" sounds broken)."""
    m = ctx.get("minute")
    if isinstance(m, bool):
        return None
    m = _int(m)
    return m if m is not None and m >= 1 else None


# "minute 0", "minute zero", "minute nought": never spoken, whatever the model writes.
_MINUTE_ZERO = re.compile(r"\bminute\s+(?:0+|zero|nought|nil)\b", re.I)


def roast_brief(ctx: dict) -> str:
    """Plain-English brief for the roast model (raw JSON keys leak into small models' lines)."""
    device = ctx.get("device") or "laptop"
    app = str(ctx.get("app") or "something")
    title = str(ctx.get("title") or "")
    thing = on_screen(app, title, device)
    if device == "phone":
        where = f"{app}, opened on their phone"
    elif title and thing != app:
        where = f'{thing} ("{title}" in {app})'
    elif title:
        where = f'{app} ("{title}")'
    else:
        where = app
    lines = [f"Task: {ctx.get('task') or 'their work'}", f"On screen: {where}"]
    minute, left = _minute(ctx), _int(ctx.get("minutes_left"))
    clock = ([f"Minute {minute} of the session."] if minute else []) + \
        ([f"{left} minutes left in this Pomodoro."] if left and left > 0 else [])
    if clock:
        lines.append(" ".join(clock))
    if ctx.get("supportive"):
        lines.append("Supportive mode: on. Be gentle.")
    else:
        lvl = min(3, max(1, _int(ctx.get("level")) or 1))
        lines.append(f"Level {lvl} ({_LEVEL_WORD[lvl]}).")
    same = _int(ctx.get("same_app_slips")) or 0
    if same >= 1:
        lines.append(f"Earlier slips to the same app today: {same}.")
    if ctx.get("last_excuse"):
        lines.append(f'Their last excuse: "{ctx["last_excuse"]}"')
    return "\n".join(lines)


_WORDNUM = {w: i for i, w in enumerate(_NUM)}
_WORDNUM.update({"thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
                 "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "hour": 60})


def _numbers_ok(low: str, ctx: dict) -> bool:
    """Every number in the line must come from the brief (small models invent 'an hour and twelve left')."""
    allowed = {1}
    minute = _minute(ctx)
    if minute is not None:
        allowed.add(minute)
    for k in ("minutes_left", "same_app_slips", "slips_today", "level"):
        n = _int(ctx.get(k))
        if n is not None and n > 0:
            allowed.add(n)
    for k in ("task", "title"):
        allowed.update(int(d) for d in re.findall(r"\d+", str(ctx.get(k) or "")))
    found = [int(d) for d in re.findall(r"\d+", low)]
    found += [_WORDNUM[w] for w in re.findall(r"[a-z]+", low) if w in _WORDNUM and w not in ("one", "zero")]
    return all(n in allowed for n in found)


def roast_ok(line: str, ctx: dict) -> bool:
    """Reject empty, unsafe, meta ("the watching field..."), copied-example, or off-target lines."""
    if len(line.split()) < 2 or not is_safe(line) or _META.search(line) or _MINUTE_ZERO.search(line):
        return False
    low = line.lower()
    source = " ".join(str(ctx.get(k) or "") for k in ("task", "app", "title", "last_excuse")).lower()
    for term in _EXAMPLE_TERMS:
        if re.search(rf"\b{re.escape(term)}\b", low) and term not in source and not (term == "stats" and "stat" in source):
            return False
    if not _numbers_ok(low, ctx):
        return False
    app = str(ctx.get("app") or "").lower()
    thing = on_screen(ctx.get("app"), ctx.get("title"), ctx.get("device") or "laptop").lower()
    names = {n for n in (app, thing, thing.replace("r/", ""), (thing.split() or [""])[0]) if len(n) >= 3}
    return not names or any(n in low for n in names)


def _roast_fallback(ctx: dict) -> str:
    level = ctx.get("level") or 1
    try:
        level = min(3, max(1, int(level)))
    except (TypeError, ValueError):
        level = 1
    key = "supportive" if ctx.get("supportive") else str(level)
    return _pick("roast_" + key, ROAST_FALLBACKS[key], _vals(ctx)) or "Back to work, please."


def write_roast(ctx: dict) -> str:
    """One spoken line for a slip. Never raises."""
    ctx = dict(ctx or {})
    try:
        raw = lemonade.chat(
            config.ROAST_MODEL,
            [{"role": "system", "content": ROAST_SYSTEM},
             {"role": "user", "content": roast_brief(ctx)}],
            temperature=0.9, max_tokens=50, timeout=ROAST_TIMEOUT,
        )
        out = clean_line(raw)
        if roast_ok(out, ctx):
            return out
        _log(f"roast rejected: {raw!r}")
    except Exception as e:  # noqa: BLE001
        _log(f"roast failed: {e}")
    try:
        return _roast_fallback(ctx)
    except Exception:  # noqa: BLE001
        return "Back to work, please."


# =====================================================================================
# C4: talk-back
# =====================================================================================
TALK_SYSTEM = """You are Inky, a small drop of ink who lives in the user's laptop: the smart friend one year ahead of them at uni. Warm, dry, British, deadpan, always on their side. The user is in a focus session and just said something to you out loud. Work out what they mean and answer.

Return ONLY a JSON object: {"reply": "...", "intent": "...", "deal_minutes": null}

intent, exactly one of:
- "allow": they give a believable reason the CURRENT activity is needed for the task, AND the activity's title really fits that reason (a lecture video for a stats task, documentation for coding). Grant it in the reply, dryly, with one condition. If the title doesn't match the reason, or the activity is a social or entertainment app, it is NOT allow.
- "deal": they ask for more time ("two more minutes", "let me finish this video"). deal_minutes = the minutes they asked for, at most 5 (2 if unclear). If last_deal is given, start the reply with "You said that at <its clock>." Then state the deal.
- "excuse": they defend the distraction but it doesn't hold up. Repeat their excuse back with deadpan disbelief, naming the app, and the minute only if "minute" is given.
- "rough_day": they say they're struggling, stressed, sad, or having a bad day. Reply kindly and calmly, no teasing.
- "chat": anything else. A short dry answer that steers back to the task.

reply: at most 20 words, spoken English, no emoji, no exclamation marks, no swearing. Mock the excuse, never the person. If supportive is true, be gentle whatever the intent.
deal_minutes: a number only when intent is "deal", otherwise null.
Never make up facts you weren't given, such as the time, the minute or a deadline.

Examples:
activity TikTok on the phone, minute 4, said "It's for research." -> {"reply": "Research. On TikTok. At minute 4. Sure.", "intent": "excuse", "deal_minutes": null}
activity Instagram on the phone, no minute given, said "It's for research." -> {"reply": "Research. On Instagram. Sure.", "intent": "excuse", "deal_minutes": null}
activity YouTube "Linear regression explained in 10 minutes", task statistics, said "I need YouTube for the lecture." -> {"reply": "Fine, that video's allowed. If I catch Shorts, we're done.", "intent": "allow", "deal_minutes": null}
activity YouTube "MrBeast: I Survived 7 Days...", task statistics, said "It's for the lecture." -> {"reply": "A lecture. By MrBeast. Interesting syllabus.", "intent": "excuse", "deal_minutes": null}
last_deal at 14:02, said "Two more minutes." -> {"reply": "You said that at 14:02. Deal: two minutes, then back.", "intent": "deal", "deal_minutes": 2}"""

_ROUGH = re.compile(
    r"\b(rough|bad|hard|terrible|awful|horrible|shit|crap)\s+(day|week|time|night)\b"
    r"|\bnot\s+(ok|okay|alright|doing (well|great|good))\b"
    r"|\b(anxious|overwhelmed|burn(t|ed)\s+out|panicking|panic attack|can'?t cope|struggling|"
    r"stressed out|so stressed|really stressed|depressed|exhausted|falling apart|want to cry|feel(ing)? (awful|terrible|down|low|sad))\b",
    re.I)

_WORD_NUM = {"one": 1, "a": 1, "an": 1, "two": 2, "couple": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "few": 3, "fifteen": 15, "twenty": 20}


def is_rough_day(said: str) -> bool:
    return bool(_ROUGH.search(said or ""))


def asked_minutes(said: str) -> int | None:
    """'two more minutes' -> 2, '5 min' -> 5, 'a minute' -> 1."""
    m = re.search(r"\b(\d{1,3}|[a-z]+)\s+(?:more\s+|extra\s+|of\s+)?min(?:ute)?s?\b", (said or "").lower())
    if not m:
        return None
    tok = m.group(1)
    if tok.isdigit():
        return int(tok)
    return _WORD_NUM.get(tok)


def _spoken_minutes(n: int) -> str:
    return f"{_num(n)} minute{'s' if n != 1 else ''}"


def _parse_json(raw: str):
    s = _THINK.sub("", raw or "").strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I).strip()
    try:
        return json.loads(s)
    except Exception:  # noqa: BLE001
        m = re.search(r"\{.*\}", s, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def _as_minutes(v) -> int | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, str) and v.strip().isdigit():
        v = int(v.strip())
    return v if isinstance(v, int) else None


def talk_back(ctx: dict, said: str) -> dict:
    """-> {"reply": str, "intent": "excuse"|"allow"|"deal"|"rough_day"|"chat", "deal_minutes": int|None}.
    Never raises."""
    ctx = dict(ctx or {})
    said = " ".join(str(said or "").split())
    if not said:
        return {"reply": DIDNT_CATCH, "intent": "chat", "deal_minutes": None}
    # Supportive mode must never depend on the model.
    if is_rough_day(said):
        return {"reply": _pick("rough", ROUGH_DAY_REPLIES, {}), "intent": "rough_day", "deal_minutes": None}

    activity = ctx.get("activity") or None
    try:
        payload = {
            "task": ctx.get("task"),
            "activity": ({k: activity.get(k) for k in ("device", "app", "title")} if activity else None),
            "minute": _minute(ctx),
            "minutes_left": ctx.get("minutes_left"),
            "level": ctx.get("level"),
            "excuses_so_far": [{k: e.get(k) for k in ("minute", "clock", "app", "excuse")
                                if k != "minute" or _minute(e) is not None}
                               for e in (ctx.get("excuses") or [])[-3:] if isinstance(e, dict)],
            "last_deal": ctx.get("last_deal"),
            "supportive": bool(ctx.get("supportive")),
            "now": time.strftime("%H:%M"),
            "said": said,
        }
        if payload["minute"] is None:
            del payload["minute"]             # before minute 1: no minute at all, so none gets spoken
        raw = lemonade.chat(
            config.ROAST_MODEL,
            [{"role": "system", "content": TALK_SYSTEM},
             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            temperature=0.7, max_tokens=90, response_format={"type": "json_object"}, timeout=TALK_TIMEOUT,
        )
        data = _parse_json(raw)
    except Exception as e:  # noqa: BLE001
        _log(f"talk_back failed: {e}")
        return dict(NICE_TRY)
    return validate_talk(data, ctx, said)


_GENERIC = {"youtube", "google", "search", "video", "videos", "explained", "minutes", "minute", "watch", "official",
            "channel", "with", "from", "your", "about", "what", "this", "that", "into", "assignment", "homework",
            "practice", "task", "work", "chapter", "part", "my", "the", "and", "for", "how", "best", "new", "chat",
            "chatgpt", "reddit", "wikipedia", "online", "free", "full", "guide", "help", "page", "home", "feed"}
_NEED = re.compile(r"\b(need|needs|needed|lecture|class|course|module|tutorial|seminar|reading|docs|documentation|"
                   r"reference|source|sources|research|studying|for (the|my|this|a) \w+|it'?s for)\b", re.I)
_ASKS_TIME = re.compile(r"\b(min|mins|minute|minutes|more time|extra time|sec|secs|second|seconds|moment|finish|"
                        r"let me|wait|until|till|after this|one more|quick|hour|bit longer|longer|five|ten)\b", re.I)
SUPPORTIVE_NO = "Let's leave that one for later. One small step on the task first."
ALLOW_REPLIES = [
    "Fine, that one's allowed. If I catch Shorts, we're done.",
    "Fair enough. That one stays. Don't make me regret it.",
    "Allowed. On the strict understanding it's actually for the work.",
]


def _content_words(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", str(text or "").lower())
    return {w[:6] for w in words if len(w) >= 4 and w not in _GENERIC}


def title_overlap(task, title) -> set[str]:
    """Content words (6-letter stems) the window title shares with the task. Empty = unrelated."""
    return _content_words(task) & _content_words(title)


def _excuse_reply(said: str, thing: str, minute) -> str:
    parts = [_cap(said.rstrip(".!? ")) + "."]
    if thing:
        parts.append(f"On {thing}.")
    if isinstance(minute, int) and not isinstance(minute, bool) and minute >= 1:
        parts.append(f"At minute {minute}.")
    parts.append("Sure.")
    return " ".join(parts)


def _minute_free_reply(intent: str, said: str, ctx: dict, minutes) -> str:
    """Deterministic reply for an intent, used when the model's own reply can't be spoken."""
    activity = ctx.get("activity") or None
    if intent == "excuse":
        if ctx.get("supportive"):
            return SUPPORTIVE_NO
        thing = on_screen((activity or {}).get("app"), (activity or {}).get("title"),
                          (activity or {}).get("device") or "laptop") if activity else ""
        return _excuse_reply(said, thing if thing != "that" else "", None)
    if intent == "allow":
        return _pick("allow", ALLOW_REPLIES, {})
    if intent == "deal" and minutes:
        return f"Deal. {_cap(_spoken_minutes(minutes))}, then back to it."
    if intent == "rough_day":
        return ROUGH_DAY_REPLIES[0]
    return NICE_TRY["reply"]


def validate_talk(data, ctx: dict, said: str) -> dict:
    """Strict check of the model's JSON, plus the deterministic guarantees the demo relies on."""
    if not isinstance(data, dict):
        return dict(NICE_TRY)
    intent = data.get("intent")
    reply = data.get("reply")
    if intent not in INTENTS or not isinstance(reply, str):
        return dict(NICE_TRY)
    reply = clean_line(reply, max_words=REPLY_HARD_CAP, hard_cap=REPLY_HARD_CAP)
    if not reply:
        return dict(NICE_TRY)

    activity = ctx.get("activity") or None
    app = str((activity or {}).get("app") or "")
    minutes = None
    if intent == "deal" and not _ASKS_TIME.search(said):
        intent = "excuse"          # a "deal" nobody asked for: judge it as a claim instead (may become allow below)
        reply = _excuse_reply(said, on_screen(app, (activity or {}).get("title"),
                                               (activity or {}).get("device") or "laptop") if activity else "",
                              ctx.get("minute"))
    if intent == "deal":
        raw = _as_minutes(data.get("deal_minutes"))
        if raw is None:
            raw = asked_minutes(said) or 2
        minutes = min(DEAL_MAX, max(1, raw))
        if raw > DEAL_MAX:  # they asked for (or the model granted) too much: say the real number
            reply = f"{_cap(_spoken_minutes(DEAL_MAX))}. Not {_spoken_minutes(raw)}. Clock's running."
        last = ctx.get("last_deal") or {}
        clock = str(last.get("clock") or "") if isinstance(last, dict) else ""
        if clock and clock not in reply:
            reply = f"You said that at {clock}. {reply}"
    if intent in ("allow", "excuse", "chat"):
        # The model is a coin flip on allow-vs-excuse; the allowlist lasts all session, so check it here.
        title = str((activity or {}).get("title") or "")
        device = (activity or {}).get("device") or "laptop"
        thing = on_screen(app, title, device) if activity else ""
        related = bool(title) and bool(title_overlap(ctx.get("task"), title))
        if intent == "allow":
            unrelated_title = bool(title) and not related
            unlockable = activity and not (not title and app.lower() in NEVER_ALLOW)
            if not unlockable or unrelated_title:
                intent = "excuse"
                reply = (SUPPORTIVE_NO if ctx.get("supportive") else _excuse_reply(said, thing, ctx.get("minute")))
        elif related and _NEED.search(said):
            intent = "allow"
            reply = _pick("allow", ALLOW_REPLIES, {})

    if _MINUTE_ZERO.search(reply):            # the model invented "minute 0": say it without the clock
        reply = _minute_free_reply(intent, said, ctx, minutes)
    if not is_safe(reply):
        reply = "Nice try." if intent != "rough_day" else ROUGH_DAY_REPLIES[0]
    words = reply.split()
    if len(words) > REPLY_HARD_CAP:
        reply = " ".join(words[:REPLY_HARD_CAP]).rstrip(",;:") + "."
    return {"reply": reply, "intent": intent, "deal_minutes": minutes}


# =====================================================================================
# line(kind, ctx)
# =====================================================================================
REPORT_SYSTEM = """You are Inky, a drop of ink who lives in the user's laptop: the smart friend one year ahead at uni. Warm, dry, British, deadpan. The focus session just ended. Read out a short report card.
Say, in this order: focus minutes, number of slips, worst app (if any), best excuse (if any, quoted briefly), then one dry closing remark that is kind about the effort. Use the exact numbers given.
At most 45 words. Spoken English. No emoji, no exclamation marks, no lists, no swearing. Mock the excuse, never the person. If supportive is true, be gentle. Output only what Inky says."""


def _report_template(ctx: dict) -> str:
    focus = ctx.get("focus_minutes")
    slips = ctx.get("slips")
    try:
        focus = int(round(float(focus)))
    except (TypeError, ValueError):
        focus = None
    try:
        slips = int(slips)
    except (TypeError, ValueError):
        slips = None
    parts = ["Report card."]
    if focus is not None:
        parts.append(f"{focus} minute{'s' if focus != 1 else ''} of focus.")
    if slips is not None:
        parts.append("No slips." if slips == 0 else f"{_cap(_num(slips))} slip{'s' if slips != 1 else ''}.")
    worst = str(ctx.get("worst_app") or "").strip()
    if worst and slips:
        parts.append(f"Worst offender: {worst}.")
    excuse = " ".join(str(ctx.get("best_excuse") or "").split()[:10]).strip(" .!?\"'")
    if excuse:
        parts.append(f"Best excuse: '{excuse}'.")
    if ctx.get("supportive"):
        closer = "You showed up on a hard day. That's the bit that counts."
    elif slips is None:
        closer = "Same time tomorrow."
    elif slips == 0:
        closer = "I'm slightly unsettled. Same time tomorrow."
    elif slips <= 2:
        closer = "Respectable. I'll allow it."
    else:
        closer = "We'll call it character building. Same time tomorrow."
    parts.append(closer)
    return " ".join(parts)


def _report(ctx: dict, use_model: bool | None = None) -> str:
    fallback = _report_template(ctx)
    if not (REPORT_USE_MODEL if use_model is None else use_model):
        return fallback
    try:
        facts = {k: ctx.get(k) for k in ("task", "focus_minutes", "slips", "worst_app", "best_excuse",
                                         "pomodoros_done", "supportive")}
        raw = lemonade.chat(
            config.ROAST_MODEL,
            [{"role": "system", "content": REPORT_SYSTEM},
             {"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
            temperature=0.7, max_tokens=110, timeout=REPORT_TIMEOUT,
        )
        out = clean_line(" ".join(str(raw or "").split()), max_words=REPORT_MAX_WORDS, hard_cap=REPORT_MAX_WORDS)
        focus = ctx.get("focus_minutes")
        slips = ctx.get("slips")
        has_numbers = all(
            v is None or str(int(round(float(v)))) in out or _num(int(round(float(v)))) in out.lower()
            for v in (focus, slips)
        )
        if out and has_numbers and is_safe(out) and len(out.split()) <= REPORT_MAX_WORDS:
            return out
        _log(f"report rejected: {raw!r}")
    except Exception as e:  # noqa: BLE001
        _log(f"report failed: {e}")
    return fallback


def line(kind: str, ctx: dict | None = None) -> str:
    """Short spoken lines. Never raises; unknown kinds return ""."""
    ctx = dict(ctx or {})
    try:
        if kind == "report":
            return _report(ctx)
        if kind == "praise" and ctx.get("supportive"):
            kind = "praise_supportive"
        variants = TEMPLATES.get(kind)
        if not variants:
            return ""
        return _pick(kind, variants, _vals(ctx)) or variants[-1].format_map(_Blank())
    except Exception as e:  # noqa: BLE001
        _log(f"line({kind}) failed: {e}")
        return GREETING if kind == "greeting" else ""


class _Blank(dict):
    def __missing__(self, key):
        return ""
