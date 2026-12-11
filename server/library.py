"""Inky's pre-recorded voice: the right Posh Josh clip for every moment (config.VOICE_SOURCE == "library").

The catalogue is tools/voice_library/lines.json. Each clip has a kind (the occasion) and selection keys:
level (a list), app, device, title, task, sub, minute, n. A key the clip doesn't have matches anything;
a key it has must equal the moment's value. pick() ranks the matching clips by how specific they are
(title > minute, n, sub > app > task > device > level) and takes, most specific tier first:

  1. a clip not used yet this session whose mp3 is on disk;
  2. every matching clip with audio already used: the least recently used one with audio (a repeat beats
     silence);
  3. no matching clip has an mp3 yet (generation still running, or it failed): the most specific unused
     clip, shown as a silent subtitle.

Within a tier the order is lines.json order, so the same session replays the same lines. new_session()
forgets what was used. What Inky shows is always exactly the clip text; a line made of several clips is
their texts joined by one space. resolve(text) turns a shown line back into its clips for voice.py.
Nothing here raises: a broken catalogue means empty lines, and the session carries on.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from collections import OrderedDict

from server import config

log = logging.getLogger("inky.library")

KEYS = ("title", "minute", "n", "sub", "app", "task", "device", "level")
WEIGHT = {"title": 32, "minute": 8, "n": 8, "sub": 8, "app": 4, "task": 2, "device": 1, "level": 0.5}
# Spoken only when config.REPORT_NUMBERS_AUDIO: by default the numbers are on the card and in the subtitle.
NUMBER_KINDS = ("report_minutes", "report_slips")

_lock = threading.RLock()
_cat: dict = {"path": None, "mtime": None, "clips": [], "by_kind": {}, "by_text": {}, "by_id": {}}
_used: "OrderedDict[str, int]" = OrderedDict()   # clip id -> when it was last used (for least-recently-used)
_turn = 0
_composed: "OrderedDict[str, list[str]]" = OrderedDict()   # shown line -> its clip ids, newest last
COMPOSED_MAX = 128


# =====================================================================================
# The catalogue
# =====================================================================================
def _load() -> dict:
    """lines.json, reloaded if the file changed. A missing or broken file -> an empty catalogue."""
    path = config.VOICE_LINES
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = None
    with _lock:
        if _cat["path"] == path and _cat["mtime"] == mtime:
            return _cat
        clips: list[dict] = []
        if mtime is not None:
            try:
                with open(path, encoding="utf-8") as f:
                    clips = [c for c in json.load(f) if isinstance(c, dict) and c.get("id") and c.get("text")]
            except Exception as e:  # noqa: BLE001
                log.warning("voice library: can't read %s: %r", path, e)
                clips = []
        by_kind: dict[str, list[dict]] = {}
        for c in clips:
            by_kind.setdefault(c.get("kind", ""), []).append(c)
        _cat.update(path=path, mtime=mtime, clips=clips, by_kind=by_kind,
                    by_text={c["text"]: c for c in clips}, by_id={c["id"]: c for c in clips})
        return _cat


def clips() -> list[dict]:
    return list(_load()["clips"])


def kinds() -> list[str]:
    return sorted(_load()["by_kind"])


def get(clip_id: str) -> dict | None:
    return _load()["by_id"].get(clip_id)


def audio_path(clip_id: str) -> str:
    return os.path.join(config.VOICE_LIBRARY_DIR, f"{clip_id}.mp3")


def has_audio(clip_id: str) -> bool:
    try:
        return os.path.getsize(audio_path(clip_id)) > 0
    except OSError:
        return False


# =====================================================================================
# Selection
# =====================================================================================
def _matches(clip: dict, q: dict) -> bool:
    for k in KEYS:
        if k not in clip:
            continue
        v = q.get(k)
        if v is None:
            return False
        if k == "level":
            if v not in (clip["level"] if isinstance(clip["level"], list) else [clip["level"]]):
                return False
        elif clip[k] != v:
            return False
    return True


def _score(clip: dict) -> float:
    return sum(WEIGHT[k] for k in KEYS if k in clip)


def candidates(kind: str, q: dict | None = None) -> list[list[dict]]:
    """Matching clips for a moment, grouped into tiers, most specific first (lines.json order inside)."""
    q = {k: v for k, v in (q or {}).items() if v is not None}
    tiers: dict[float, list[dict]] = {}
    for c in _load()["by_kind"].get(kind, []):
        if _matches(c, q):
            tiers.setdefault(_score(c), []).append(c)
    return [tiers[s] for s in sorted(tiers, reverse=True)]


def pick(kind: str, q: dict | None = None) -> dict | None:
    """The clip for this moment (see the module notes for the order). Marks it used. None if no clip fits."""
    try:
        global _turn
        with _lock:
            tiers = candidates(kind, q)
            if not tiers:
                log.info("voice library: no clip for %s %s", kind, q)
                return None
            choice = None
            for tier in tiers:                                    # 1. unused, with audio
                choice = next((c for c in tier if c["id"] not in _used and has_audio(c["id"])), None)
                if choice:
                    break
            if choice is None:                                    # 2. a repeat with audio, least recent
                for tier in tiers:
                    voiced = [c for c in tier if has_audio(c["id"])]
                    if voiced:
                        choice = min(voiced, key=lambda c: _used.get(c["id"], -1))
                        break
            if choice is None:                                    # 3. silent: no mp3 for this moment yet
                for tier in tiers:
                    choice = next((c for c in tier if c["id"] not in _used), None)
                    if choice:
                        break
                if choice is None:
                    choice = min(tiers[0], key=lambda c: _used.get(c["id"], -1))
                log.warning("voice library: no mp3 for %s yet, showing it silently", choice["id"])
            _turn += 1
            _used[choice["id"]] = _turn
            _used.move_to_end(choice["id"])
            return choice
    except Exception as e:  # noqa: BLE001
        log.warning("voice library: pick(%s) failed: %r", kind, e)
        return None


def new_session() -> None:
    """A new session: every clip is fresh again."""
    with _lock:
        _used.clear()


def _say(parts: list) -> str:
    """Clips -> the line Inky shows (their texts joined), remembered so voice.py plays exactly these."""
    picked = [c for c in parts if c]
    if not picked:
        return ""
    text = " ".join(c["text"] for c in picked)
    with _lock:
        _composed[text] = [c["id"] for c in picked]
        _composed.move_to_end(text)
        while len(_composed) > COMPOSED_MAX:
            _composed.popitem(last=False)
    return text


def _split(text: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.?!])\s+", text.strip()) if p]


def resolve(text: str, voiced_only: bool = True) -> list[dict]:
    """A shown line -> its clips, in order. voiced_only (what voice.py plays): only clips whose mp3 is on
    disk, and no number clips unless REPORT_NUMBERS_AUDIO. Text that matches no clip plays nothing."""
    try:
        text = " ".join(str(text or "").split())
        if not text:
            return []
        cat = _load()
        with _lock:
            ids = _composed.get(text)
        if ids is not None:
            found = [cat["by_id"][i] for i in ids if i in cat["by_id"]]
        elif text in cat["by_text"]:
            found = [cat["by_text"][text]]
        else:                                     # segment: longest run of sentences that is a clip text
            pieces, found, i = _split(text), [], 0
            while i < len(pieces):
                for j in range(len(pieces), i, -1):
                    c = cat["by_text"].get(" ".join(pieces[i:j]))
                    if c:
                        found.append(c)
                        i = j
                        break
                else:
                    log.info("voice library: no clip says %r", pieces[i])
                    i += 1
        if voiced_only:
            found = [c for c in found if has_audio(c["id"])
                     and (config.REPORT_NUMBERS_AUDIO or c.get("kind") not in NUMBER_KINDS)]
        return found
    except Exception as e:  # noqa: BLE001
        log.warning("voice library: resolve failed: %r", e)
        return []


# =====================================================================================
# What's on screen, what the task is, what they said -> selection keys
# =====================================================================================
_W = r"(?<![a-z0-9]){}(?![a-z0-9])"
# Order matters: the first category whose words appear wins (the app name is checked before the title).
APP_CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("youtube", ("youtube", "youtu.be", "youtube shorts")),
    ("tiktok", ("tiktok", "tik tok")),
    ("instagram", ("instagram", "insta", "reels")),
    ("reddit", ("reddit",)),
    ("x", ("twitter", "x.com", "tweetdeck")),
    ("netflix", ("netflix",)),
    ("twitch", ("twitch",)),
    ("discord", ("discord",)),
    ("whatsapp", ("whatsapp", "whats app")),
    ("spotify", ("spotify",)),
    ("linkedin", ("linkedin",)),
    ("duolingo", ("duolingo",)),
    ("shopping", ("amazon", "ebay", "etsy", "asos", "zalando", "shein", "temu", "aliexpress", "vinted", "argos",
                  "ikea", "depop", "zara", "h&m", "otto", "idealo")),
    ("news", ("bbc news", "cnn", "the guardian", "guardian", "new york times", "nytimes", "sky news", "reuters",
              "daily mail", "fox news", "al jazeera", "the times", "bild", "spiegel", "tagesschau", "hacker news",
              "google news", "apple news", "news")),
    ("games", ("steam", "epic games", "minecraft", "fortnite", "roblox", "league of legends", "valorant",
               "candy crush", "chess.com", "lichess", "among us", "genshin", "clash royale", "clash of clans",
               "ea sports fc", "fifa", "battle.net", "xbox", "playstation", "nintendo", "itch.io", "wordle",
               "counter-strike", "cs2", "dota", "overwatch", "subway surfers", "pokemon go", "brawl stars")),
]
_APP_RX = [(cat, re.compile("|".join(_W.format(re.escape(w)) for w in words))) for cat, words in APP_CATEGORIES]
_SUBREDDIT = re.compile(r"(?<![a-z0-9])r/[a-z0-9_]+")
TITLES = ("mrbeast", "moneyball", "askreddit")   # the demo's own windows (docs/PLAN.md demo script)


def app_category(app, title="", device: str = "laptop") -> str | None:
    """'TikTok' -> 'tiktok'; Chrome with '... - YouTube' -> 'youtube'; 'X' -> 'x'; unknown -> None."""
    a = str(app or "").strip().lower()
    t = str(title or "").strip().lower()
    if a in ("x", "twitter", "x (twitter)"):
        return "x"
    for cat, rx in _APP_RX:
        if rx.search(a):
            return cat
    if t:
        if _SUBREDDIT.search(t):
            return "reddit"
        if re.search(r"(?:\s[-|–—]\s|^)x$|/ x$", t):     # "Home / X", "... - X"
            return "x"
        for cat, rx in _APP_RX:
            if rx.search(t):
                return cat
    return None


def title_key(title) -> str | None:
    low = re.sub(r"[^a-z0-9]", "", str(title or "").lower())
    return next((k for k in TITLES if k in low), None)


_TASKS = [
    ("stats", re.compile(r"\b(?:stat(?:s|istics?|istical)?|regression|probabilit\w*|econometric\w*|anova|spss|"
                         r"hypothesis|p-values?|data analysis|biostat\w*|variance|t-tests?)\b", re.I)),
    ("coding", re.compile(r"\b(?:cod(?:e|ing)|program\w*|debug\w*|python|javascript|typescript|java|rust|swift|"
                          r"kotlin|c\+\+|html|css|react|api|bug|bugs|backend|frontend|app|website|leetcode|"
                          r"script|refactor\w*|deploy\w*|software|repo|pull request|commit)\b", re.I)),
    ("writing", re.compile(r"\b(?:writ(?:e|ing)|essay|thesis|dissertation|chapter|draft\w*|article|blog|"
                           r"report|paper|cover letter|personal statement|proofread\w*|edit(?:ing)?)\b", re.I)),
    ("study", re.compile(r"\b(?:stud(?:y|ying)|revis(?:e|ion|ing)|exam\w*|flashcards?|anki|notes|lecture\w*|"
                         r"reading|homework|coursework|learn\w*|memori[sz]\w*|quiz|test prep|biology|chemistry|"
                         r"physics|history|maths?|calculus|vocab\w*|textbook)\b", re.I)),
]


def task_category(task) -> str | None:
    t = str(task or "")
    return next((cat for cat, rx in _TASKS if rx.search(t)), None)


_EXCUSE_SUBS = [
    ("research", re.compile(r"\bresearch\w*", re.I)),
    ("lecture", re.compile(r"\b(?:lecture|educational|for (?:class|school|uni|university|college|the course|"
                           r"my course)|tutorial|documentary|it'?s a lesson|course)\b", re.I)),
    ("one_more", re.compile(r"\b(?:one more|just one|last one|only one|one last|another one|one video|one episode)\b",
                            re.I)),
    ("background", re.compile(r"\b(?:background|music|listening|noise|playlist|lo-?fi|white noise|podcast)\b", re.I)),
    ("bored", re.compile(r"\b(?:bored|boring)\b", re.I)),
    ("tired", re.compile(r"\b(?:tired|sleepy|knackered|wiped|need (?:a )?coffee)\b", re.I)),
    ("break", re.compile(r"\b(?:break|breather|rest)\b", re.I)),
    ("friend", re.compile(r"\b(?:friend|friends|mate|mates|mum|mom|dad|sister|brother|girlfriend|boyfriend|"
                          r"message\w*|texted|text(?:ing)?|repl(?:y|ied|ying)|group chat|dm|dms)\b", re.I)),
    ("quick", re.compile(r"\b(?:quick\w*|(?:one|two|a) sec(?:ond)?s?|just checking|real quick|a minute|"
                         r"won'?t be long)\b", re.I)),
]
_REPORT_EXCUSE_SUBS = ("research", "one_more", "bored", "lecture", "friend", "break")


def excuse_sub(said) -> str | None:
    s = str(said or "")
    return next((sub for sub, rx in _EXCUSE_SUBS if rx.search(s)), None)


_GUILT_SUBS = [
    ("bored", re.compile(r"\b(?:bored|boring)\b", re.I)),
    ("fed_up", re.compile(r"\b(?:fed up|sick of|tired of|over it|can'?t be (?:bothered|arsed)|cba|had enough)\b",
                          re.I)),
    ("scroll", re.compile(r"\b(?:tiktok|instagram|insta|scroll\w*|reels|shorts|twitter|reddit|feed)\b", re.I)),
    ("watch", re.compile(r"\b(?:watch\w*|netflix|youtube|show|episode|series|film|movie|stream|binge|prime video|"
                         r"disney)\b", re.I)),
    ("game", re.compile(r"\b(?:game|games|gaming|play(?:ing)?|fortnite|minecraft|valorant|roblox|xbox|playstation|"
                        r"ps5|league|fifa|steam|switch)\b", re.I)),
    ("social", re.compile(r"\b(?:friends?|party|pub|going out|go out|hang(?:ing)? out|drinks|out with|date)\b",
                          re.I)),
]
FAIR_SUBS = ("people", "ill", "done", "commitment", "food", "rough")


def guilt_sub(reason) -> str | None:
    s = str(reason or "")
    return next((sub for sub, rx in _GUILT_SUBS if rx.search(s)), None)


def _int(v) -> int | None:
    if isinstance(v, bool):
        return None
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def _minute(ctx: dict) -> int | None:
    m = _int(ctx.get("minute"))
    return m if m is not None and m >= 1 else None


def _level(ctx: dict) -> int:
    return min(3, max(1, _int(ctx.get("level")) or 1))


# =====================================================================================
# Occasions: every place the session speaks
# =====================================================================================
def roast(ctx: dict | None) -> str:
    """A slip (laptop or phone), or an escalation. Title > app (+ phone minute) > task > device > generic."""
    ctx = dict(ctx or {})
    if ctx.get("supportive"):
        return _say([pick("roast_supportive")])
    device = str(ctx.get("device") or "laptop").lower()
    q = {"level": _level(ctx), "device": device, "app": app_category(ctx.get("app"), ctx.get("title"), device),
         "title": title_key(ctx.get("title")) if device != "phone" else None,
         "task": task_category(ctx.get("task")), "minute": _minute(ctx)}
    return _say([pick("roast", q)])


def quick_roast(app="", title="", device: str = "laptop") -> str:
    """The instant line when a roast isn't ready yet: "TikTok? Really?"."""
    return _say([pick("roast_quick", {"app": app_category(app, title, device)})])


def _offer() -> dict | None:
    return pick("quit_offer")


def _report_minutes(focus: int) -> int:
    if focus <= 60:
        return max(0, focus)
    if focus > 120:
        return 999
    return min(range(65, 125, 5), key=lambda n: abs(n - focus))


def report(ctx: dict | None) -> str:
    """Report card: intro, minutes, slips, worst offender, best excuse, how it ended, sign-off."""
    ctx = dict(ctx or {})
    focus, slips = _int(ctx.get("focus_minutes")), _int(ctx.get("slips"))
    parts = [pick("report_intro")]
    if focus is not None:
        parts.append(pick("report_minutes", {"n": _report_minutes(focus)}))
    if slips is not None:
        parts.append(pick("report_slips", {"n": slips if 0 <= slips <= 10 else 99}))
    worst = str(ctx.get("worst_app") or "").strip()
    if worst and slips:
        cat = app_category(worst, "", "laptop")
        parts.append(pick("report_worst", {"app": cat}))
    excuse = str(ctx.get("best_excuse") or "").strip()
    if excuse:
        sub = excuse_sub(excuse)
        parts.append(pick("report_excuse", {"sub": sub if sub in _REPORT_EXCUSE_SUBS else None}))
    verdict = ctx.get("quit_verdict")
    if verdict in ("fair", "deal"):
        parts.append(pick("report_verdict", {"sub": verdict}))
    elif verdict == "weak":
        parts.append(pick("report_verdict", {"sub": "weak" if ctx.get("quit_reason") else "silent"}))
    if ctx.get("supportive"):
        sub = "supportive"
    elif slips is None:
        sub = "none"
    elif slips == 0:
        sub = "clean"
    elif slips <= 2:
        sub = "few"
    else:
        sub = "many"
    parts.append(pick("report_signoff", {"sub": sub}))
    return _say(parts)


def line(kind: str, ctx: dict | None = None) -> str:
    """The library's answer to prompts.line(kind, ctx): same kinds, clip texts only. "" for an unknown kind."""
    ctx = dict(ctx or {})
    try:
        sup = bool(ctx.get("supportive"))
        if kind == "report":
            return report(ctx)
        if kind == "task_ack":
            n = _int(ctx.get("pomodoros"))
            count = pick("count", {"n": n}) if n and 1 <= n <= 8 else None
            return _say([count, pick("task_ack", {"task": task_category(ctx.get("task"))})])
        if kind in ("praise", "praise_supportive"):
            if sup or kind == "praise_supportive":
                return _say([pick("praise_supportive")])
            return _say([pick("praise", {"task": task_category(ctx.get("task"))})])
        if kind in ("bargain", "bargain_ask"):
            return _say([pick("bargain_ask_supportive" if sup else "bargain_ask")])
        if kind in ("quit_no_reason", "bargain_silence"):
            return _say([pick(f"{kind}_supportive" if sup else kind)])
        if kind == "break_start":
            return _say([pick("break_start", {"sub": "clean" if ctx.get("clean") else None})])
        if kind.startswith("quit_fair"):
            cat = "rough" if sup else (kind[len("quit_fair_"):] if kind != "quit_fair" else ctx.get("category"))
            return _say([pick("quit_fair", {"sub": cat if cat in FAIR_SUBS else None})])
        if kind == "quit_guilt":
            if ctx.get("category") == "shrug" or not str(ctx.get("reason") or "").strip():
                return _say([pick("quit_shrug"), _offer()])
            return _say([pick("quit_guilt", {"sub": guilt_sub(ctx.get("reason"))}), _offer()])
        if kind in ("quit_shrug", "quit_unsure"):
            return _say([pick(kind), _offer()])
        if kind == "quit_deal":
            n = _int(ctx.get("deal_minutes")) or 5
            return _say([pick("quit_deal", {"n": min(5, max(1, n))})])
        if kind == "deal":
            n = _int(ctx.get("deal_minutes")) or config.DEAL_DEFAULT_MINUTES
            return _say([pick("deal", {"n": min(5, max(1, n))})])
        if kind == "roast":
            return roast(ctx)
        if kind == "roast_quick":
            return quick_roast(ctx.get("app"), ctx.get("title"), ctx.get("device") or "laptop")
        if kind in _load()["by_kind"]:
            return _say([pick(kind)])
        return ""
    except Exception as e:  # noqa: BLE001
        log.warning("voice library: line(%s) failed: %r", kind, e)
        return ""


def talk(intent: str, ctx: dict | None, said: str = "", deal_minutes: int | None = None,
         capped: bool = False) -> str:
    """Push-to-talk reply for an intent the judge settled on. A free-form remark with no better match gets
    the closest intent's clip; a model failure ("nice_try") gets an excuse clip if the words give one away,
    else "Nice try."."""
    ctx = dict(ctx or {})
    sup = bool(ctx.get("supportive"))
    if not str(said or "").strip() or intent == "didnt_catch":
        return _say([pick("didnt_catch")])
    if intent == "rough_day":
        return _say([pick("talk_rough")])
    if intent == "allow":
        return _say([pick("talk_allow")])
    if intent == "deal":
        again = pick("deal_again") if ctx.get("last_deal") else None
        if capped:
            return _say([again, pick("deal_capped")])
        n = min(5, max(1, _int(deal_minutes) or config.DEAL_DEFAULT_MINUTES))
        return _say([again, pick("deal", {"n": n})])
    if sup:
        return _say([pick("talk_supportive_no")])
    sub = excuse_sub(said)
    if intent == "excuse" or sub:
        act = ctx.get("activity") if isinstance(ctx.get("activity"), dict) else {}
        if act.get("label") != "off_task" and isinstance(ctx.get("last_slip"), dict):
            act = ctx["last_slip"]          # just roasted for it, then closed it: that's what they're defending
        app = app_category(act.get("app"), act.get("title"), act.get("device") or "laptop") if act else None
        return _say([pick("talk_excuse", {"sub": sub, "app": app, "minute": _minute(ctx)})])
    if intent == "nice_try":
        return _say([pick("talk_excuse")])
    return _say([pick("talk_chat")])


def quit_reply(verdict: str, category: str | None, ctx: dict | None, reason: str = "") -> str:
    """Quitting early, after the verdict: a warm release, or a guilt trip plus the five-minute offer."""
    ctx = dict(ctx or {})
    if verdict == "fair":
        return line("quit_fair", {**ctx, "category": category})
    if category == "unsure":
        return line("quit_unsure", ctx)
    return line("quit_guilt", {**ctx, "category": category, "reason": reason})


def _reset_for_tests() -> None:
    global _turn
    with _lock:
        _used.clear()
        _composed.clear()
        _turn = 0
        _cat.update(path=None, mtime=None)
