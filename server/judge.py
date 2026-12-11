"""judge(): rules | prompted | gremlin, with cache (B2, B5).

    judge(task, device, app, title, minute) -> "on_task" | "off_task" | "neutral"

Contract: never raises, thread-safe, always returns one of the three labels.
The mode is read from `config.JUDGE` on every call, so it can be switched live.

Modes
-----
- ``prompted`` (B2): Qwen3.5-4B-GGUF (`config.PROMPTED_JUDGE_MODEL`) in Lemonade.
  System prompt = label policy rules 1-9 + 12 few-shot rows from
  training/seed_examples.jsonl (never the held-out set). User message = the input
  JSON exactly as in training/OBJECTIVE.md.
- ``gremlin`` (B5): our trained Gremlin-Judge. Sends exactly the prompt it was
  trained on, built from three config values:

      GREMLIN_JUDGE_MODEL     Lemonade model name
      GREMLIN_JUDGE_SYSTEM    system message ("" -> no system message is sent)
      GREMLIN_JUDGE_TEMPLATE  user message; "{input}" is replaced by the input JSON
                              (plain str.replace, so literal braces are safe)

  How to swap it in at 15:00 (no code change, only config / env vars):

    1. Serve the model in Lemonade, either
         a) file on disk:  copy gremlin-judge.gguf to C:\\gremlin\\models and run
            ``lemonade config set extra_models_dir="C:\\gremlin\\models"``
            -> model name is ``gremlin-judge`` (the file name without .gguf; Lemonade 2026.50 adds no "extra." prefix)
         b) from Hugging Face:
            ``lemonade pull user.GremlinJudge --checkpoint main <org>/<repo>:<file>.gguf --recipe llamacpp``
            -> model name is ``user.GremlinJudge``
    2. Set GREMLIN_JUDGE_MODEL / _SYSTEM / _TEMPLATE from the model card
       (env vars or server/config.py).
    3. ``python eval/run_eval.py --judges rules,prompted,gremlin``; if it meets the
       targets, set GREMLIN_JUDGE=gremlin (config.JUDGE) and restart the server.

- ``rules`` (B4 baseline): eval.rules.judge_rules, pure Python.

Safety nets
-----------
- Parse: lower-case, strip, first label-looking token wins ("on task", "on-task",
  "ontask" accepted); anything else -> neutral.
- Any exception or a call slower than JUDGE_TIMEOUT -> neutral (logged once per
  failure streak). Failures are never cached, so the tab is judged again next time.
- Pre-filter (rule 1): unambiguous neutrals (laptop with an empty title, "New Tab",
  "Loading...", "Untitled") are answered without the model. Toggle with
  config.JUDGE_PREFILTER.
- Cache on (mode, task, device, app, title). The minute is NOT in the key: rule 9
  says it never changes the label.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

from server import config

log = logging.getLogger("gremlin.judge")

LABELS = ("on_task", "off_task", "neutral")
MODES = ("prompted", "gremlin", "rules")
NEUTRAL = "neutral"

_ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = _ROOT / "training" / "seed_examples.jsonl"


def _cfg(name: str, default):
    return getattr(config, name, default)


# --- Input JSON -----------------------------------------------------------------

def input_json(task: str, device: str, app: str, title: str, minute: int) -> str:
    """The model input exactly as in training/OBJECTIVE.md (same key order)."""
    try:
        minute = int(minute)
    except (TypeError, ValueError):
        minute = 0
    return json.dumps(
        {"task": task or "", "device": device or "", "app": app or "", "title": title or "", "minute": minute},
        ensure_ascii=False,
    )


# --- Parsing --------------------------------------------------------------------

_THINK = re.compile(r"<think>.*?(</think>|$)", re.S)
_LABEL_RE = re.compile(r"\b(?:(on|off)[\s_\-]*task|(neutral))\b")


def parse_label(raw) -> str:
    """Model text -> label. First label-looking token wins; anything else -> neutral."""
    if not isinstance(raw, str):
        return NEUTRAL
    text = _THINK.sub(" ", raw.lower()).strip()
    m = _LABEL_RE.search(text)
    if not m:
        return NEUTRAL
    if m.group(2):
        return "neutral"
    return "on_task" if m.group(1) == "on" else "off_task"


def is_valid_output(raw) -> bool:
    """True if the raw model output is exactly one label (surrounding whitespace trimmed)."""
    return isinstance(raw, str) and raw.strip() in LABELS


# --- Pre-filter (rule 1: unclear means neutral) ------------------------------------

_GENERIC_TITLES = {
    "new tab", "new tab - google chrome", "untitled", "untitled document", "untitled - notepad",
    "loading", "loading...", "loading\u2026", "about:blank", "blank page", "start page", "new private tab",
    "new incognito tab", "new window",
}


def prefilter(device: str, title: str) -> str | None:
    """'neutral' for activities that can't be judged at all, else None (ask the model)."""
    if (device or "").strip().lower() == "phone":
        return None                      # phone titles are always empty; judge the app
    t = (title or "").strip().lower()
    if not t:
        return NEUTRAL
    if t in _GENERIC_TITLES:
        return NEUTRAL
    return None


# --- Prompted judge prompt ----------------------------------------------------------

POLICY = """Apply these rules in order. The first one that matches wins.

1. Unclear means neutral. If the activity can't be judged (empty or generic title, loading page, new tab), it's neutral. A missed slip costs a few minutes. A false accusation costs the user's trust in Inky. When torn between off_task and neutral, choose neutral.
2. Plumbing is neutral. System utilities (Settings, Finder, File Explorer, Authenticator, Calendar, Clock), email inboxes, and messaging apps are neutral, unless the title clearly shows the conversation is about the task (on_task) or clearly entertainment (off_task).
3. Background audio is neutral. Music and ambient sound for working (Spotify playlists, "lofi beats to study to"), on any platform.
4. Relevance beats platform. Judge what the activity is about, not which site or app it's on. YouTube, Google, Reddit and ChatGPT can each be on_task or off_task.
5. Productive procrastination is off task. Other legitimate work that isn't the stated task is off_task: coding a personal website while writing a thesis, Duolingo during a stats assignment, reorganising Notion before a pitch.
6. Meta-productivity is off task. Content about studying or productivity ("How I study 12 hours a day") is not the task.
7. A thin pretext is still off task. "Moneyball" on Netflix during a stats assignment is a movie, not statistics. A rabbit hole that starts from the topic ("Yuval Noah Harari net worth" while reading Sapiens) is off_task.
8. On the phone, judge the app. There's no title, so: social and entertainment apps (TikTok, Instagram, YouTube, Reddit, X, Snapchat) are off_task; apps that plainly serve the task (Anki or Duolingo during language practice) are on_task; messaging and utilities are neutral.
9. The minute never changes the label. The same activity at minute 2 and minute 24 gets the same label."""

# 12 seed rows, 4 per label, chosen to cover the rules (YouTube pair, phone rows, rule 2
# both ways, rules 5-7). Matched against seed_examples.jsonl by title (and app for phone).
_FEWSHOT_KEYS = [
    ("Chrome", "Linear regression explained in 10 minutes - YouTube"),               # on   4
    ("Chrome", "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"),         # off  4
    ("Spotify", "lofi hip hop radio - beats to relax/study to"),                     # neu  3
    ("Chrome", "Re: Chapter 2 feedback from supervisor - Gmail"),                    # on   2
    ("Code", "index.html - personal-website - Visual Studio Code"),                  # off  5
    ("Chrome", "Inbox (34) - Gmail"),                                                # neu  2
    ("Duolingo", "", "Spanish vocabulary practice"),                                 # on   8 (phone)
    ("Chrome", "10 study tips from a Harvard student - YouTube"),                    # off  6
    ("WhatsApp", "", "Statistics assignment: linear regression"),                    # neu  8 (phone)
    ("Chrome", "Explain p-values like I'm five - ChatGPT"),                          # on   4
    ("Chrome", "Moneyball (2011) - Netflix"),                                        # off  7
    ("Discord", "#general - CS Study Group - Discord"),                              # neu  2
]


def _load_seed() -> list[dict]:
    rows = []
    try:
        with open(SEED_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    except Exception as e:  # missing file must not break the judge
        log.warning("judge: could not read seed examples (%s)", e)
    return rows


def fewshot_rows() -> list[dict]:
    seed = _load_seed()
    out = []
    for key in _FEWSHOT_KEYS:
        app, title = key[0], key[1]
        task = key[2] if len(key) > 2 else None
        for r in seed:
            if r.get("app") == app and r.get("title") == title and (task is None or r.get("task") == task):
                out.append(r)
                break
    return out


def build_system_prompt() -> str:
    lines = [
        "You are the judge inside Inky, a focus companion. The user said what they would work on, then opened one app or tab. "
        "Decide whether that activity is on_task, off_task or neutral.",
        "",
        "Labels:",
        "- on_task: this activity serves the stated task",
        "- off_task: this activity is a slip away from the stated task",
        "- neutral: can't be called either way, or is a normal part of working (utilities, messaging, "
        "background music, empty titles)",
        "",
        "Label policy. " + POLICY,
        "",
        "The input is one JSON object: task (what the user said they'd work on), device (laptop or phone), "
        "app, title (the window title; always empty on the phone), minute (minutes since the session started).",
        "",
        "Examples:",
    ]
    for r in fewshot_rows():
        lines.append(f"{input_json(r['task'], r['device'], r['app'], r['title'], r['minute'])} -> {r['label']}")
    lines += [
        "",
        "Answer with exactly one of: on_task, off_task, neutral. No explanation, no punctuation, nothing else.",
    ]
    return "\n".join(lines)


_system_prompt: str | None = None
_prompt_lock = threading.Lock()


def system_prompt() -> str:
    global _system_prompt
    with _prompt_lock:
        if _system_prompt is None:
            _system_prompt = build_system_prompt()
        return _system_prompt


def build_messages(mode: str, task: str, device: str, app: str, title: str, minute: int) -> tuple[str, list[dict], int]:
    """-> (model, messages, max_tokens) for a model mode."""
    inp = input_json(task, device, app, title, minute)
    if mode == "gremlin":
        model = _cfg("GREMLIN_JUDGE_MODEL", "gremlin-judge")
        system = _cfg("GREMLIN_JUDGE_SYSTEM", "") or ""
        template = _cfg("GREMLIN_JUDGE_TEMPLATE", "{input}") or "{input}"
        user = template.replace("{input}", inp) if "{input}" in template else template + inp
        msgs = ([{"role": "system", "content": system}] if system.strip() else []) + [{"role": "user", "content": user}]
        return model, msgs, int(_cfg("GREMLIN_JUDGE_MAX_TOKENS", 6))
    model = _cfg("PROMPTED_JUDGE_MODEL", "Qwen3.5-4B-GGUF")
    msgs = [{"role": "system", "content": system_prompt()}, {"role": "user", "content": inp}]
    return model, msgs, int(_cfg("PROMPTED_JUDGE_MAX_TOKENS", 4))


# --- Cache ---------------------------------------------------------------------------

_cache: "OrderedDict[tuple, str]" = OrderedDict()
_cache_lock = threading.Lock()


def _key(mode, task, device, app, title) -> tuple:
    return (mode, (task or "").strip(), (device or "").strip().lower(), (app or "").strip(), (title or "").strip())


def _cache_get(key):
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    return None


def _cache_put(key, label: str) -> None:
    limit = max(1, int(_cfg("JUDGE_CACHE_SIZE", 512)))
    with _cache_lock:
        _cache[key] = label
        _cache.move_to_end(key)
        while len(_cache) > limit:
            _cache.popitem(last=False)


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def cache_size() -> int:
    with _cache_lock:
        return len(_cache)


# --- Model call with a hard deadline ----------------------------------------------------

_pool = cf.ThreadPoolExecutor(max_workers=4, thread_name_prefix="judge")
_err_lock = threading.Lock()
_failing: dict[str, bool] = {}


def _note_failure(mode: str, err: BaseException) -> None:
    with _err_lock:
        first = not _failing.get(mode)
        _failing[mode] = True
    if first:
        log.warning("judge[%s]: model call failed, answering neutral until it recovers: %r", mode, err)


def _note_success(mode: str) -> None:
    with _err_lock:
        was = _failing.pop(mode, False)
    if was:
        log.warning("judge[%s]: model calls work again", mode)


def _call(model: str, messages: list[dict], max_tokens: int) -> str:
    from server import lemonade  # imported lazily so rules mode never needs httpx
    return lemonade.chat(model, messages, temperature=0, max_tokens=max_tokens)


# --- Public API --------------------------------------------------------------------------

def judge_detail(mode: str, task: str, device: str, app: str, title: str, minute: int, *,
                 use_cache: bool = True, prefilter_on: bool | None = None, timeout: float | None = None) -> dict:
    """Judge and explain. Returns {"label", "raw", "source", "ms"}; never raises.

    source: "cache" | "prefilter" | "model" | "rules" | "error" | "timeout".
    raw is the model's text when source == "model", else None.
    """
    t0 = time.perf_counter()

    def done(label, raw=None, source="model"):
        if label not in LABELS:
            label = NEUTRAL
        return {"label": label, "raw": raw, "source": source, "ms": (time.perf_counter() - t0) * 1000}

    try:
        mode = (mode or "").strip().lower()
        if mode not in MODES:
            with _err_lock:
                first = not _failing.get("mode:" + mode)
                _failing["mode:" + mode] = True
            if first:
                log.warning("judge: unknown JUDGE mode %r, using prompted", mode)
            mode = "prompted"

        if mode == "rules":
            from eval.rules import judge_rules
            return done(judge_rules(task, device, app, title, minute), source="rules")

        if prefilter_on is None:
            prefilter_on = bool(_cfg("JUDGE_PREFILTER", True))
        if prefilter_on:
            pf = prefilter(device, title)
            if pf:
                return done(pf, source="prefilter")

        key = _key(mode, task, device, app, title)
        if use_cache:
            hit = _cache_get(key)
            if hit:
                return done(hit, source="cache")

        model, messages, max_tokens = build_messages(mode, task, device, app, title, minute)
        fut = _pool.submit(_call, model, messages, max_tokens)

        if use_cache:
            # If the call finishes after we gave up waiting, keep its answer for next time.
            def _late(f, key=key):
                try:
                    _cache_put(key, parse_label(f.result()))
                except BaseException:
                    pass
            fut.add_done_callback(_late)

        wait = float(timeout if timeout is not None else _cfg("JUDGE_TIMEOUT", 8.0))
        try:
            raw = fut.result(timeout=wait)
        except cf.TimeoutError as e:
            _note_failure(mode, TimeoutError(f"no answer within {wait:g} s"))
            return done(NEUTRAL, source="timeout")
        except BaseException as e:
            _note_failure(mode, e)
            return done(NEUTRAL, source="error")
        _note_success(mode)
        return done(parse_label(raw), raw=raw, source="model")
    except BaseException as e:  # the contract: never raises
        try:
            _note_failure(str(mode), e)
        except BaseException:
            pass
        return done(NEUTRAL, source="error")


def judge_with(mode: str, task: str, device: str, app: str, title: str, minute: int, **kw) -> str:
    """Like judge() but with an explicit mode (eval uses this; config is not touched)."""
    return judge_detail(mode, task, device, app, title, minute, **kw)["label"]


def judge(task: str, device: str, app: str, title: str, minute: int) -> str:
    """Return "on_task" | "off_task" | "neutral" using config.JUDGE. Never raises."""
    return judge_with(_cfg("JUDGE", "prompted"), task, device, app, title, minute)


def warmup(mode: str | None = None) -> threading.Thread:
    """Load the judge model in the background with one cheap call. Never raises."""
    def run():
        try:
            m = (mode or _cfg("JUDGE", "prompted") or "").lower()
            if m == "rules":
                return
            judge_detail(m, "warm up", "laptop", "Word", "warmup.docx - Word", 0,
                         use_cache=False, prefilter_on=False, timeout=float(_cfg("JUDGE_WARMUP_TIMEOUT", 120.0)))
        except BaseException:
            pass

    th = threading.Thread(target=run, name="judge-warmup", daemon=True)
    try:
        th.start()
    except BaseException:
        pass
    return th
