"""Tests for server/prompts.py (C3, C4). No Lemonade: lemonade.chat is faked."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import config, lemonade, prompts as P  # noqa: E402


@pytest.fixture(autouse=True)
def _tts_voice(monkeypatch):
    """This file tests the model-written + TTS path; the pre-recorded library has tests/test_library.py."""
    monkeypatch.setattr(config, "VOICE_SOURCE", "tts")

TASK = "Statistics assignment: linear regression"
ROAST_CTX = {
    "task": TASK, "device": "laptop", "app": "Chrome",
    "title": "MrBeast: I Survived 7 Days In An Abandoned City - YouTube",
    "minute": 12, "minutes_left": 13, "level": 1, "slips_today": 1, "same_app_slips": 1,
    "last_excuse": None, "supportive": False,
}
TALK_CTX = {
    "task": TASK,
    "activity": {"device": "phone", "app": "TikTok", "title": "", "label": "off_task"},
    "excuses": [], "level": 1, "minute": 3, "minutes_left": 22, "last_deal": None, "supportive": False,
}


def fake_chat(reply=None, exc=None, calls=None):
    def chat(model, messages, **kw):
        if calls is not None:
            calls.append({"model": model, "messages": messages, **kw})
        if exc:
            raise exc
        return reply
    return chat


# --- roast -----------------------------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ('"MrBeast. Bold choice for a stats assignment."', "MrBeast. Bold choice for a stats assignment."),
    ("Inky: MrBeast is not on the syllabus.", "MrBeast is not on the syllabus."),
    ("Gremlin: “MrBeast is not on the syllabus.”", "MrBeast is not on the syllabus."),
    ("MrBeast is not on the syllabus! \U0001F602\U0001F525", "MrBeast is not on the syllabus."),
    ("<think>hmm</think>\nMrBeast. Bold.", "MrBeast. Bold."),
    ("**MrBeast.** Bold choice.\nSecond line nobody asked for.", "MrBeast. Bold choice."),
])
def test_roast_cleanup(monkeypatch, raw, expected):
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    assert P.write_roast(ROAST_CTX) == expected


def test_roast_rambling_is_cut_to_first_sentences(monkeypatch):
    raw = ("MrBeast during statistics. " + "This sentence goes on and on and on and on and on "
           "and on and on and on and on and on and on forever. Another one.")
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.write_roast(ROAST_CTX)
    assert out == "MrBeast during statistics."


def test_roast_one_long_sentence_is_hard_capped(monkeypatch):
    raw = " ".join(["word"] * 40) + "."
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.write_roast(ROAST_CTX)
    assert len(out.split()) <= P.ROAST_HARD_CAP


def test_roast_request_shape(monkeypatch):
    calls = []
    monkeypatch.setattr(lemonade, "chat", fake_chat("MrBeast. Bold.", calls=calls))
    P.write_roast(ROAST_CTX)
    c = calls[0]
    assert c["model"] == P.config.ROAST_MODEL
    assert c["temperature"] == 0.9 and c["max_tokens"] == 50
    assert "Inky" in c["messages"][0]["content"] and "Gremlin" not in c["messages"][0]["content"]
    brief = c["messages"][1]["content"]
    assert "On screen: MrBeast" in brief and TASK in brief and "Level 1" in brief
    assert "{" not in brief, "plain English, not JSON: small models leak JSON keys into the line"


@pytest.mark.parametrize("line,ok", [
    ("MrBeast. Bold choice for a stats assignment.", True),
    ("Sneaker sale. Bold choice for a stats assignment.", False),   # copied example, wrong thing
    ("The watching field says MrBeast.", False),                  # prompt leakage
    ("MrBeast. The thesis is still waiting.", False),              # example word not in the brief
    ("Your assignment misses you.", False),                         # doesn't name what's on screen
])
def test_roast_filter(line, ok):
    assert P.roast_ok(line, ROAST_CTX) is ok


def test_roast_filter_rejection_falls_back(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat("The watching field is Chrome and the level is 1."))
    out = P.write_roast(ROAST_CTX)
    assert "field" not in out and "MrBeast" in out or out in P.FIXED_LINES


@pytest.mark.parametrize("exc,raw", [(RuntimeError("down"), None), (None, ""), (None, "ok"),
                                     (None, "You stupid idiot, back to work.")])
@pytest.mark.parametrize("level", [1, 2, 3])
def test_roast_fallback_names_the_thing(monkeypatch, exc, raw, level):
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw, exc))
    seen = set()
    for _ in range(4):
        out = P.write_roast({**ROAST_CTX, "level": level})
        assert out and P.is_safe(out)
        seen.add(out)
    assert len(seen) >= 3, "fallbacks should rotate"
    assert any("MrBeast" in s for s in seen)


def test_roast_fallback_phone_and_supportive(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=TimeoutError()))
    out = P.write_roast({**ROAST_CTX, "device": "phone", "app": "TikTok", "title": "", "level": 2})
    assert out
    sup = P.write_roast({**ROAST_CTX, "supportive": True, "level": 3})
    assert sup in [s.format(**P._vals(ROAST_CTX)) for s in P.ROAST_FALLBACKS["supportive"]]


def test_roast_survives_garbage_ctx(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=RuntimeError()))
    assert P.write_roast({}) and P.write_roast({"level": "x", "app": None}) and P.write_roast(None)


def test_fallback_text_is_safe_and_short():
    v = P._vals({**ROAST_CTX, "last_excuse": "it's for research"})
    for pool in P.ROAST_FALLBACKS.values():
        for t in pool:
            if P._fields(t) <= v.keys():
                s = t.format(**v)
                assert P.is_safe(s) and len(s.split()) <= P.ROAST_HARD_CAP, s
                assert "!" not in s


# --- helpers ---------------------------------------------------------------------------
@pytest.mark.parametrize("task,phrase", [
    (TASK, "the Statistics assignment"),
    ("Write chapter 2 of my thesis on urban heat islands", "writing chapter 2 of your thesis"),
    ("Do my tax return", "doing your tax return"),
    ("Apply to 5 internships", "applying to 5 internships"),
    ("", "the task"),
])
def test_task_phrase(task, phrase):
    assert P.task_phrase(task) == phrase


@pytest.mark.parametrize("app,title,device,thing", [
    ("Chrome", "MrBeast: I Survived 7 Days In An Abandoned City - YouTube", "laptop", "MrBeast"),
    ("Chrome", "Moneyball (2011) - Netflix", "laptop", "Moneyball"),
    ("TikTok", "", "phone", "TikTok"),
    ("Discord", "#memes - Gaming Hub - Discord", "laptop", "Discord"),
    ("Chrome", "What's a smell you'll never forget? : r/AskReddit", "laptop", "r/AskReddit"),
])
def test_on_screen(app, title, device, thing):
    assert P.on_screen(app, title, device) == thing


# --- talk-back -----------------------------------------------------------------------------
def test_talk_back_valid_excuse(monkeypatch):
    calls = []
    out = {"reply": "Research. On TikTok. At minute 3. Sure.", "intent": "excuse", "deal_minutes": None}
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps(out), calls=calls))
    assert P.talk_back(TALK_CTX, "It's for research.") == out
    assert calls[0]["response_format"] == {"type": "json_object"} and calls[0]["temperature"] == 0.7


@pytest.mark.parametrize("raw", [
    "not json at all",
    "",
    "[1, 2]",
    json.dumps({"reply": "Sure.", "intent": "bribe", "deal_minutes": None}),
    json.dumps({"reply": "", "intent": "chat", "deal_minutes": None}),
    json.dumps({"reply": 5, "intent": "chat", "deal_minutes": None}),
    json.dumps({"intent": "chat"}),
])
def test_talk_back_bad_json_is_nice_try(monkeypatch, raw):
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    assert P.talk_back(TALK_CTX, "blah") == {"reply": "Nice try.", "intent": "chat", "deal_minutes": None}


def test_talk_back_exception_is_nice_try(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=RuntimeError("down")))
    assert P.talk_back(TALK_CTX, "blah") == P.NICE_TRY


def test_talk_back_json_in_code_fence(monkeypatch):
    raw = '```json\n{"reply": "Hm.", "intent": "chat", "deal_minutes": null}\n```'
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    assert P.talk_back(TALK_CTX, "hello") == {"reply": "Hm.", "intent": "chat", "deal_minutes": None}


@pytest.mark.parametrize("given,said,expected", [
    (2, "two more minutes", 2),
    (5, "five more minutes", 5),
    (12, "twelve more minutes", 5),
    (0, "more time please", 1),
    (-3, "more time please", 1),
    ("3", "three more minutes", 3),
    (2.0, "two more minutes", 2),
    (None, "three more minutes", 3),
    (None, "let me finish this", 2),
    (True, "let me finish", 2),
])
def test_talk_back_deal_minutes_validated(monkeypatch, given, said, expected):
    raw = json.dumps({"reply": "Deal.", "intent": "deal", "deal_minutes": given})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.talk_back(TALK_CTX, said)
    assert out["intent"] == "deal" and out["deal_minutes"] == expected


def test_talk_back_oversized_deal_says_the_real_number(monkeypatch):
    raw = json.dumps({"reply": "Fine, ten minutes.", "intent": "deal", "deal_minutes": 10})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.talk_back(TALK_CTX, "ten more minutes")
    assert out["deal_minutes"] == 5 and "Five minutes" in out["reply"] and "ten" in out["reply"]


def test_talk_back_non_deal_drops_minutes(monkeypatch):
    raw = json.dumps({"reply": "No.", "intent": "excuse", "deal_minutes": 3})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    assert P.talk_back(TALK_CTX, "it's research")["deal_minutes"] is None


def test_talk_back_deal_mentions_last_deal_clock(monkeypatch):
    raw = json.dumps({"reply": "Deal: two minutes, then back.", "intent": "deal", "deal_minutes": 2})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    ctx = {**TALK_CTX, "last_deal": {"minute": 4, "clock": "14:02", "minutes": 2}}
    out = P.talk_back(ctx, "Two more minutes.")
    assert out["reply"] == "You said that at 14:02. Deal: two minutes, then back."
    # no duplicate if the model already said it
    raw2 = json.dumps({"reply": "You said that at 14:02. Fine, two.", "intent": "deal", "deal_minutes": 2})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw2))
    assert P.talk_back(ctx, "Two more minutes.")["reply"].count("14:02") == 1


def test_talk_back_allow_on_lecture(monkeypatch):
    raw = json.dumps({"reply": "Fine, that video's allowed. If I catch Shorts, we're done.",
                      "intent": "allow", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    ctx = {**TALK_CTX, "activity": {"device": "laptop", "app": "Chrome",
                                    "title": "Linear regression explained in 10 minutes - YouTube"}}
    assert P.talk_back(ctx, "I need YouTube for the lecture.")["intent"] == "allow"


def test_talk_back_never_allows_tiktok(monkeypatch):
    raw = json.dumps({"reply": "Fine, allowed.", "intent": "allow", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.talk_back(TALK_CTX, "It's for research.")
    assert out["intent"] == "excuse"
    assert out["reply"] == "It's for research. On TikTok. At minute 3. Sure."


def test_talk_back_allow_without_activity_is_downgraded(monkeypatch):
    raw = json.dumps({"reply": "Fine.", "intent": "allow", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    assert P.talk_back({**TALK_CTX, "activity": None}, "I need this")["intent"] == "excuse"


def test_talk_back_long_reply_trimmed(monkeypatch):
    raw = json.dumps({"reply": " ".join(["blah"] * 60), "intent": "chat", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    assert len(P.talk_back(TALK_CTX, "hi")["reply"].split()) <= P.REPLY_HARD_CAP


@pytest.mark.parametrize("said", [
    "I'm having a rough day", "honestly a bad day", "I'm not ok", "I'm not okay today",
    "I feel anxious", "I'm so overwhelmed", "I'm burnt out", "rough week, man",
])
def test_rough_day_precheck_never_calls_the_model(monkeypatch, said):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("model must not be called")))
    out = P.talk_back(TALK_CTX, said)
    assert out["intent"] == "rough_day" and out["reply"] and out["deal_minutes"] is None


@pytest.mark.parametrize("said", ["it's for research", "two more minutes", "I'm okay, just checking",
                                  "this is not a bad idea"])
def test_rough_day_precheck_no_false_positive(said):
    assert not P.is_rough_day(said)


def test_talk_back_empty_said(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("no model for empty input")))
    out = P.talk_back(TALK_CTX, "   ")
    assert out["intent"] == "chat" and out["reply"]


def test_talk_back_payload(monkeypatch):
    calls = []
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"reply": "Hm.", "intent": "chat"}), calls=calls))
    ctx = {**TALK_CTX, "excuses": [{"minute": i, "clock": f"14:0{i}", "app": "TikTok", "excuse": f"e{i}"}
                                   for i in range(5)]}
    P.talk_back(ctx, "hello")
    user = json.loads(calls[0]["messages"][1]["content"])
    assert [e["excuse"] for e in user["excuses_so_far"]] == ["e2", "e3", "e4"]
    assert user["said"] == "hello" and user["activity"]["app"] == "TikTok"


# --- line() --------------------------------------------------------------------------------
KINDS = {
    "greeting": {},
    "task_ack": {"task": TASK, "pomodoros": 2},
    "praise": {"task": TASK, "app": "Code", "minute": 7, "supportive": False},
    "bargain": {"task": TASK, "minute": 12, "minutes_left": 13},
    "bargain_kept": {"task": TASK},
    "break_start": {"index": 1, "total": 2},
    "break_over": {"task": TASK},
    "break_overrun": {"task": TASK, "over_minutes": 3},
    "deal_over": {"task": TASK, "app": "TikTok"},
    "report": {"task": TASK, "focus_minutes": 42, "slips": 3, "worst_app": "TikTok",
               "best_excuse": "It's for research", "pomodoros_done": 2},
    "bargain_ask": {"task": TASK, "minute": 12, "minutes_left": 13},
    "quit_fair": {"task": TASK, "reason": "my mum needs me", "category": "people"},
    "quit_guilt": {"task": TASK, "reason": "I'm bored", "minute": 12, "minutes_left": 13, "slips": 2,
                   "last_excuse": "It's for research"},
    "quit_unsure": {"task": TASK, "reason": "I need to go to the gym"},
    "quit_final": {"reason": "I'm bored"},
    "quit_no_reason": {},
    "bargain_silence": {},
    "quit_deal": {"task": TASK, "deal_minutes": 5},
    "quit_deal_done": {"task": TASK, "deal_minutes": 5},
    "quit_deal_broken": {"task": TASK, "deal_left": 3.4},
    "quit_free": {"task": TASK},
}
QUIT_KINDS = ["bargain_ask", "quit_fair", "quit_guilt", "quit_unsure", "quit_final", "quit_no_reason",
              "bargain_silence", "quit_deal", "quit_deal_done", "quit_deal_broken", "quit_free"]


@pytest.mark.parametrize("kind", list(KINDS))
def test_every_kind_works_with_full_and_empty_ctx(monkeypatch, kind):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=RuntimeError("down")))
    for ctx in (KINDS[kind], {}, None):
        for _ in range(6):
            out = P.line(kind, ctx)
            assert isinstance(out, str) and out.strip(), (kind, ctx)
            assert "{" not in out and "}" not in out and "Gremlin" not in out


def test_greeting_is_fixed():
    assert P.line("greeting", {}) == "What are we working on?"


def test_unknown_kind_is_empty():
    assert P.line("nope", {}) == ""


@pytest.mark.parametrize("kind", ["greeting", "task_ack", "bargain", "bargain_kept", "break_start",
                                  "break_over", "break_overrun", "deal_over", "praise", *QUIT_KINDS])
def test_fixed_kinds_never_touch_the_model(monkeypatch, kind):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("template kinds must be instant")))
    for _ in range(5):
        assert P.line(kind, KINDS[kind])


def test_bargain_rotates_and_uses_minute():
    outs = {P.line("bargain", KINDS["bargain"]) for _ in range(5)}
    assert len(outs) >= 3
    assert any("minute 12" in o for o in outs)


def test_supportive_praise_is_gentle():
    for _ in range(4):
        out = P.line("praise", {**KINDS["praise"], "supportive": True})
        assert out in P.TEMPLATES["praise_supportive"]


def test_report_template_reads_everything(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=RuntimeError("down")))
    out = P.line("report", KINDS["report"])
    for bit in ("42 minutes", "Three slips", "TikTok", "It's for research"):
        assert bit in out
    assert len(out.split()) <= P.REPORT_MAX_WORDS


def test_report_zero_slips(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=RuntimeError("down")))
    out = P.line("report", {"focus_minutes": 25, "slips": 0, "worst_app": None, "best_excuse": None})
    assert "No slips" in out and "Worst" not in out and "excuse" not in out


def test_report_uses_model_when_it_keeps_the_numbers(monkeypatch):
    good = "Forty-two minutes? No: 42 minutes of focus, 3 slips, TikTok the worst. 'It's for research' wins. Not bad."
    calls = []
    monkeypatch.setattr(lemonade, "chat", fake_chat(good, calls=calls))
    monkeypatch.setattr(P, "REPORT_USE_MODEL", True)
    assert P.line("report", KINDS["report"]) == good
    assert calls[0]["timeout"] <= 4


def test_report_rejects_model_that_drops_numbers(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat("What a session. Truly. Well done."))
    monkeypatch.setattr(P, "REPORT_USE_MODEL", True)
    assert "42 minutes" in P.line("report", KINDS["report"])


def test_fixed_lines():
    assert "What are we working on?" in P.FIXED_LINES
    assert "Nice try." in P.FIXED_LINES
    assert len(P.FIXED_LINES) == len(set(P.FIXED_LINES)) >= 15
    assert all("{" not in s for s in P.FIXED_LINES)
    lines = P.session_lines(TASK)
    assert lines and all("Statistics" in s and "{" not in s for s in lines)


def test_no_template_mentions_gremlin_or_shouts():
    pools = list(P.TEMPLATES.values()) + list(P.ROAST_FALLBACKS.values()) + [P.ROUGH_DAY_REPLIES, P.QUIT_OFFERS]
    for pool in pools:
        for t in pool:
            assert "Gremlin" not in t and "!" not in t and P.is_safe(t), t


# --- deterministic allow-vs-excuse guard (the model flips these at temperature 0.7) -------------------
LECTURE = {"device": "laptop", "app": "Chrome", "title": "Linear regression explained in 10 minutes - YouTube"}
MRBEAST = {"device": "laptop", "app": "Chrome", "title": "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"}


def test_model_says_allow_on_unrelated_title_becomes_excuse(monkeypatch):
    raw = json.dumps({"reply": "Fine, that video's allowed.", "intent": "allow", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.talk_back({**TALK_CTX, "activity": MRBEAST, "minute": 12}, "It's for the lecture.")
    assert out["intent"] == "excuse" and "MrBeast" in out["reply"]


def test_model_says_excuse_on_related_title_with_need_becomes_allow(monkeypatch):
    raw = json.dumps({"reply": "A lecture. Sure.", "intent": "excuse", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.talk_back({**TALK_CTX, "activity": LECTURE}, "I need YouTube for the lecture.")
    assert out["intent"] == "allow" and out["reply"] in P.ALLOW_REPLIES


def test_related_title_without_a_claim_stays_chat(monkeypatch):
    raw = json.dumps({"reply": "Hm.", "intent": "chat", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    assert P.talk_back({**TALK_CTX, "activity": LECTURE}, "What time is it?")["intent"] == "chat"


def test_title_overlap():
    assert P.title_overlap(TASK, LECTURE["title"])
    assert not P.title_overlap(TASK, MRBEAST["title"])
    assert not P.title_overlap(TASK, "New chat - ChatGPT")


def test_talk_payload_has_clock(monkeypatch):
    calls = []
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"reply": "Hm.", "intent": "chat"}), calls=calls))
    P.talk_back(TALK_CTX, "what time is it")
    assert json.loads(calls[0]["messages"][1]["content"])["now"].count(":") == 1


@pytest.mark.parametrize("line,ok", [
    ("MrBeast, minute 12. Thirteen minutes left.", True),
    ("MrBeast. An hour and twelve left on the timer.", False),
    ("MrBeast. Twenty minutes left.", False),
    ("MrBeast survived 7 days. Your assignment won't.", True),
])
def test_roast_number_filter(line, ok):
    assert P.roast_ok(line, ROAST_CTX) is ok


def test_deal_nobody_asked_for_is_not_a_deal(monkeypatch):
    raw = json.dumps({"reply": "Deal, ten minutes.", "intent": "deal", "deal_minutes": 10})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.talk_back({**TALK_CTX, "activity": LECTURE}, "I need YouTube for the lecture.")
    assert out["intent"] == "allow" and out["deal_minutes"] is None
    out = P.talk_back({**TALK_CTX, "activity": MRBEAST}, "It's important.")
    assert out["intent"] == "excuse" and out["deal_minutes"] is None


def test_supportive_mode_still_never_allows_tiktok(monkeypatch):
    raw = json.dumps({"reply": "Of course, take it.", "intent": "allow", "deal_minutes": None})
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    out = P.talk_back({**TALK_CTX, "supportive": True}, "I just need TikTok for a bit")
    assert out["intent"] == "excuse" and out["reply"] == P.SUPPORTIVE_NO


def test_report_default_is_template_and_instant(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("template by default")))
    assert P.line("report", KINDS["report"]).startswith("Report card.")


def test_task_ack_echoes_user_words_without_article():
    from server import prompts as p
    for _ in range(6):
        line = p.line("task_ack", {"task": "Stats assignment", "pomodoros": 1})
        assert not line.startswith("The "), line


def test_minute_zero_never_spoken():
    from server import prompts as p
    for kind, ctx in [("praise", {"task": "stats", "app": "RStudio", "minute": 0, "supportive": False}),
                      ("bargain", {"task": "stats", "minute": 0, "minutes_left": 3})]:
        for _ in range(8):
            assert "inute 0" not in p.line(kind, ctx)
    for level in (1, 2, 3):
        ctx = {"task": "stats", "device": "phone", "app": "TikTok", "title": "", "minute": 0, "minutes_left": 3,
               "level": level, "slips_today": 2, "same_app_slips": 1, "last_excuse": None, "supportive": False}
        for _ in range(8):
            assert "inute 0" not in p._roast_fallback(ctx)


MINUTE0_PHONE = {"task": TASK, "device": "phone", "app": "TikTok", "title": "", "minute": 0, "minutes_left": 3,
                 "level": 1, "slips_today": 1, "same_app_slips": 0, "last_excuse": None, "supportive": False}


def test_roast_brief_omits_minute_before_minute_one():
    brief = P.roast_brief(MINUTE0_PHONE)
    assert "Minute" not in brief and "minute 0" not in brief.lower()
    assert "3 minutes left in this Pomodoro." in brief                     # the timer is still there
    assert "Minute" not in P.roast_brief({**MINUTE0_PHONE, "minute": None})
    assert "Minute 12 of the session. 13 minutes left in this Pomodoro." in P.roast_brief(ROAST_CTX)


@pytest.mark.parametrize("bad", ["TikTok at minute 0. Bold choice for stats.",
                                 "TikTok, minute zero. Impressive, even for you.",
                                 "TikTok. 0 minutes in and already gone."])
def test_roast_minute_zero_from_model_falls_back(monkeypatch, bad):
    monkeypatch.setattr(lemonade, "chat", fake_chat(bad))
    out = P.write_roast(MINUTE0_PHONE)
    assert out != bad and "minute 0" not in out.lower() and "zero" not in out.lower()
    assert not P.roast_ok(bad, MINUTE0_PHONE)


def test_roast_number_filter_no_free_zero():
    assert not P.roast_ok("MrBeast. 0 progress on the assignment.", ROAST_CTX)


def test_talk_payload_omits_minute_zero(monkeypatch):
    calls = []
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"reply": "Hm.", "intent": "chat"}), calls=calls))
    ctx = {**TALK_CTX, "minute": 0, "excuses": [{"minute": 0, "clock": "14:00", "app": "TikTok", "excuse": "e"}]}
    P.talk_back(ctx, "hello")
    user = json.loads(calls[0]["messages"][1]["content"])
    assert "minute" not in user
    assert "minute" not in user["excuses_so_far"][0] and user["excuses_so_far"][0]["clock"] == "14:00"
    calls.clear()
    P.talk_back({**TALK_CTX, "minute": 4}, "hello")
    assert json.loads(calls[0]["messages"][1]["content"])["minute"] == 4


def test_excuse_reply_never_says_minute_zero(monkeypatch):
    # The model wants to allow TikTok: downgraded to the deterministic excuse line.
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"reply": "Fine.", "intent": "allow"})))
    out = P.talk_back({**TALK_CTX, "minute": 0}, "It's for research.")
    assert out == {"reply": "It's for research. On TikTok. Sure.", "intent": "excuse", "deal_minutes": None}
    assert P._excuse_reply("research", "TikTok", 0) == "Research. On TikTok. Sure."
    assert P._excuse_reply("research", "TikTok", True) == "Research. On TikTok. Sure."


@pytest.mark.parametrize("intent,reply", [
    ("excuse", "Research. On TikTok. At minute 0. Sure."),
    ("excuse", "Research at minute zero. Sure."),
    ("chat", "Minute 0 and already chatting."),
])
def test_talk_back_model_minute_zero_is_replaced(monkeypatch, intent, reply):
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"reply": reply, "intent": intent})))
    out = P.talk_back({**TALK_CTX, "minute": 0}, "It's for research.")
    assert "minute 0" not in out["reply"].lower() and "minute zero" not in out["reply"].lower()
    assert out["reply"] and out["intent"] == intent
    if intent == "excuse":
        assert out["reply"] == "It's for research. On TikTok. Sure."


def test_demo_beat_research_on_tiktok_at_minute_four(monkeypatch):
    """The 1:10 demo beat, model path and deterministic path."""
    beat = "Research. On TikTok. At minute 4. Sure."
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"reply": beat, "intent": "excuse"})))
    assert P.talk_back({**TALK_CTX, "minute": 4}, "It's for research!")["reply"] == beat
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"reply": "Fine.", "intent": "allow"})))
    assert P.talk_back({**TALK_CTX, "minute": 4}, "Research")["reply"] == beat
    assert "At minute N" not in P.TALK_SYSTEM and "minute 0" not in P.TALK_SYSTEM.lower()


# --- Lemonade URL: IPv4 loopback by default, localhost fallback if 127.0.0.1 refuses ---------
def test_lemonade_default_url_is_ipv4():
    import os
    import subprocess
    from server import config
    if "GREMLIN_LEMONADE_URL" not in os.environ:
        assert config.LEMONADE_URL == "http://127.0.0.1:13305/api/v1"
    env = {**os.environ, "GREMLIN_LEMONADE_URL": "http://10.0.0.5:9999/api/v1"}           # override kept
    out = subprocess.run([sys.executable, "-c", "from server import config; print(config.LEMONADE_URL)"],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
    assert out.stdout.strip() == "http://10.0.0.5:9999/api/v1", out.stderr


def test_lemonade_falls_back_to_localhost_once(monkeypatch):
    import httpx
    seen = []

    def refused(request):
        seen.append(str(request.url))
        raise httpx.ConnectError("refused", request=request)

    def ok(request):
        seen.append(str(request.url))
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    real_client = httpx.Client
    monkeypatch.setattr(lemonade, "_client",
                        real_client(base_url="http://127.0.0.1:13305/api/v1", transport=httpx.MockTransport(refused)))
    monkeypatch.setattr(lemonade.httpx, "Client",
                        lambda base_url, timeout: real_client(base_url=base_url, transport=httpx.MockTransport(ok)))
    assert lemonade.chat("m", [{"role": "user", "content": "x"}]) == "hi"
    assert seen == ["http://127.0.0.1:13305/api/v1/chat/completions", "http://localhost:13305/api/v1/chat/completions"]
    assert str(lemonade._client.base_url).startswith("http://localhost:13305")
    seen.clear()
    assert lemonade.chat("m", [{"role": "user", "content": "x"}]) == "hi"     # switched for good: one request
    assert seen == ["http://localhost:13305/api/v1/chat/completions"]


def test_lemonade_both_refused_raises(monkeypatch):
    import httpx

    def refused(request):
        raise httpx.ConnectError("refused", request=request)

    real_client = httpx.Client
    monkeypatch.setattr(lemonade, "_client",
                        real_client(base_url="http://127.0.0.1:13305/api/v1", transport=httpx.MockTransport(refused)))
    monkeypatch.setattr(lemonade.httpx, "Client",
                        lambda base_url, timeout: real_client(base_url=base_url, transport=httpx.MockTransport(refused)))
    before = lemonade._client
    with pytest.raises(httpx.ConnectError):
        lemonade.chat("m", [])
    assert lemonade._client is before
    # And prompts still never raise: the roast falls back to a canned line.
    assert P.write_roast(ROAST_CTX)



# --- quitting early: judge_quit_reason ------------------------------------------------------------
QUIT_CTX = {"task": TASK, "minute": 12, "minutes_left": 13, "slips": 2, "last_excuse": None, "supportive": False,
            "activity": {"device": "phone", "app": "TikTok", "title": "", "label": "off_task"}}


@pytest.mark.parametrize("reason,verdict,category", [
    ("my mum needs me", "fair", "people"),
    ("There's an emergency at home", "fair", "people"),
    ("I have to pick up my little sister", "fair", "people"),
    ("I feel sick", "fair", "ill"),
    ("I've got a migraine", "fair", "ill"),
    ("I finished the assignment", "fair", "done"),
    ("I'm done with it, submitted", "fair", "done"),
    ("my lecture starts in 10 minutes", "fair", "commitment"),
    ("I have a shift at work", "fair", "commitment"),
    ("I've got an exam at 3", "fair", "commitment"),
    ("dinner's ready", "fair", "food"),
    ("I'm having a rough day", "fair", "rough"),
    ("honestly I'm overwhelmed", "fair", "rough"),
    ("I'm bored", "weak", "weak"),
    ("can't be bothered", "weak", "weak"),
    ("I want to watch Netflix", "weak", "weak"),
    ("I just want to play Fortnite", "weak", "weak"),
    ("I'm sick of this", "weak", "weak"),
    ("tired of this", "weak", "weak"),
    ("just because", "weak", "shrug"),
    ("no reason", "weak", "shrug"),
    ("hmm, maybe", "weak", "shrug"),
    ("", "weak", "shrug"),
])
def test_quit_precheck(reason, verdict, category):
    assert P.quit_precheck(reason) == {"verdict": verdict, "category": category}


@pytest.mark.parametrize("reason", ["I need to go to the gym", "I haven't finished but whatever", "it's sunny",
                                    "I'm a bit tired"])
def test_quit_precheck_leaves_unclear_reasons_to_the_model(reason):
    assert P.quit_precheck(reason) is None


@pytest.mark.parametrize("reason,gist", [
    ("I'm bored", "bored"),
    ("um, I'm just so bored honestly", "bored"),
    ("I want to quit because I'm bored", "bored"),
    ("I want to watch Netflix", "you want to watch Netflix"),
    ("I need to go to the gym", "you need to go to the gym"),
    ("my friends are online", "your friends are online"),
    ("I am tired of this", "you are tired of this"),
    ("no", ""),
])
def test_reason_gist(reason, gist):
    assert P.reason_gist(reason) == gist


def test_clear_reasons_never_touch_the_model(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("rules must answer instantly")))
    fair = P.judge_quit_reason(QUIT_CTX, "my mum needs me")
    assert fair["verdict"] == "fair" and fair["source"] == "rule" and "stop asking" not in fair["reply"]
    weak = P.judge_quit_reason(QUIT_CTX, "I'm bored")
    assert weak["verdict"] == "weak" and weak["source"] == "rule"
    assert weak["reply"].startswith("Bored.") and "stop asking" in weak["reply"]


def test_guilt_trip_is_specific_safe_and_short(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("no model")))
    outs = {P.judge_quit_reason(QUIT_CTX, "I'm bored")["reply"] for _ in range(8)}
    assert len(outs) >= 4                                    # it rotates
    joined = " ".join(outs)
    assert "13 minutes" in joined and "minute 12" in joined and "TikTok" in joined and "Statistics" in joined
    for out in outs:
        assert P.is_safe(out) and "!" not in out and "{" not in out and len(out.split()) <= 32, out
        assert "inute 0" not in out


def test_guilt_trip_names_the_app_in_the_reason(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("no model")))
    ctx = {**QUIT_CTX, "activity": None}
    outs = [P.line("quit_guilt", {**ctx, "reason": "I want to watch Netflix"}) for _ in range(8)]
    assert any("Netflix will survive another 13 minutes" in o for o in outs)


def test_supportive_mode_every_reason_is_fair(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=AssertionError("no model")))
    for reason in ("I'm bored", "", "I want to watch Netflix"):
        res = P.judge_quit_reason({**QUIT_CTX, "supportive": True}, reason)
        assert res["verdict"] == "fair" and res["reply"] in P.TEMPLATES["quit_fair_rough"]


def test_quit_model_request_shape(monkeypatch):
    calls = []
    monkeypatch.setattr(lemonade, "chat", fake_chat('{"verdict": "fair", "reply": "Go on, then."}', calls=calls))
    res = P.judge_quit_reason(QUIT_CTX, "I need to go to the gym")
    assert res == {"verdict": "fair", "reply": "Go on, then.", "category": "model", "source": "model"}
    c = calls[0]
    assert c["response_format"] == {"type": "json_object"} and c["temperature"] == 0.5 and c["timeout"] <= 6
    brief = c["messages"][-1]["content"]
    assert "Minute 12" in brief and "13 minutes left" in brief and "Slips so far: 2" in brief
    assert "TikTok" in brief and '"I need to go to the gym"' in brief


def test_quit_model_weak_gets_our_offer_not_its_own(monkeypatch):
    raw = '{"verdict": "weak", "reply": "The gym. At minute 12. Five more minutes and we have a deal."}'
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    res = P.judge_quit_reason(QUIT_CTX, "I need to go to the gym")
    assert res["verdict"] == "weak" and res["source"] == "model"
    assert res["reply"].startswith("The gym. At minute 12.")
    assert res["reply"].count("ive more minutes") == 1 and "stop asking" in res["reply"]


@pytest.mark.parametrize("raw", ["not json", '{"verdict": "maybe", "reply": "Hm."}', '{"reply": "Go."}', "[]", ""])
def test_quit_model_garbage_is_weak_but_gentle(monkeypatch, raw):
    monkeypatch.setattr(lemonade, "chat", fake_chat(raw))
    res = P.judge_quit_reason(QUIT_CTX, "I need to go to the gym")
    assert res["verdict"] == "weak" and res["source"] == "fallback"
    assert any(res["reply"].startswith(u) for u in P.TEMPLATES["quit_unsure"]) and "stop asking" in res["reply"]


def test_quit_model_down_is_weak_but_gentle(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=TimeoutError("slow")))
    res = P.judge_quit_reason(QUIT_CTX, "I need to go to the gym")
    assert res["verdict"] == "weak" and res["category"] == "unsure"


@pytest.mark.parametrize("reply", [
    "Gym. At minute 40. Brave.",                       # a number that isn't in the brief
    "Gym. Stupid idea.",                               # unsafe
    "Gym. The Tudors would be ashamed.",               # copied the prompt's example
    "Gym at minute 0. Sure.",                          # minute zero
])
def test_quit_model_bad_reply_keeps_the_verdict_with_a_template(monkeypatch, reply):
    monkeypatch.setattr(lemonade, "chat", fake_chat(json.dumps({"verdict": "weak", "reply": reply})))
    res = P.judge_quit_reason(QUIT_CTX, "I need to go to the gym")
    assert res["verdict"] == "weak" and res["source"] == "fallback"
    assert reply not in res["reply"] and "stop asking" in res["reply"]


def test_quit_kinds_with_supportive_are_gentle():
    assert P.line("bargain_ask", {"task": TASK, "minute": 3, "supportive": True}) in P.TEMPLATES["bargain_ask_supportive"]
    assert P.line("quit_no_reason", {"supportive": True}) in P.TEMPLATES["quit_no_reason_supportive"]
    assert P.line("bargain_silence", {"supportive": True}) in P.TEMPLATES["bargain_silence_supportive"]


def test_quit_final_says_the_reason_back():
    outs = {P.line("quit_final", {"reason": "I'm bored"}) for _ in range(5)}
    assert all("ored" in o for o in outs)
    assert P.line("quit_final", {"reason": None}) == "Noted. I'll remember this."


def test_report_notes_the_quit(monkeypatch):
    monkeypatch.setattr(lemonade, "chat", fake_chat(exc=RuntimeError("down")))
    base = {"focus_minutes": 12, "slips": 1, "worst_app": "TikTok"}
    assert "weak excuse" in P.line("report", {**base, "quit_reason": "bored", "quit_verdict": "weak"})
    assert "without a word" in P.line("report", {**base, "quit_reason": None, "quit_verdict": "weak"})
    assert "fair reason" in P.line("report", {**base, "quit_reason": "mum", "quit_verdict": "fair"})
    assert "as agreed" in P.line("report", {**base, "quit_reason": "bored", "quit_verdict": "deal"})
    assert "Left" not in P.line("report", {**base, "quit_reason": None, "quit_verdict": None})
    out = P.line("report", {**KINDS["report"], "quit_reason": "bored", "quit_verdict": "weak"})
    assert len(out.split()) <= P.REPORT_MAX_WORDS


def test_quit_fixed_lines_are_prerendered():
    for line in ("No reason? Bold. Fine.", "Silence. I'll take that as 'keep going'.",
                 "Fair enough. Go. I'll keep your seat warm."):
        assert line in P.FIXED_LINES
