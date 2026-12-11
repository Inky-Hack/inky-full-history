"""The pre-recorded voice (server/library.py, voice.py library playback, tools/voice_library/build_index.py).

The real catalogue (tools/voice_library/lines.json) is used; the mp3s are fake files in a temp dir, so
each test decides exactly which clips "have audio". No network, no speaker.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import config, lemonade, library as L, prompts as P, voice as V  # noqa: E402
from tools.voice_library import build_index as B  # noqa: E402

LINES = json.loads((ROOT / "tools" / "voice_library" / "lines.json").read_text(encoding="utf-8"))
BY_ID = {x["id"]: x for x in LINES}
MRBEAST = "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"
REDDIT = "What's a smell you'll never forget? : r/AskReddit"
NETFLIX = "Moneyball (2011) - Netflix"
TASK = "Stats assignment"


class Audio:
    """The temp folder standing in for assets/voice/posh_josh/."""

    def __init__(self, path: Path):
        self.path = path

    def add(self, *ids):
        for i in ids:
            (self.path / f"{i}.mp3").write_bytes(b"ID3fake")

    def all(self, except_ids=()):
        self.add(*[x["id"] for x in LINES if x["id"] not in set(except_ids)])

    def remove(self, *ids):
        for i in ids:
            (self.path / f"{i}.mp3").unlink(missing_ok=True)


@pytest.fixture
def audio(tmp_path, monkeypatch):
    d = tmp_path / "posh_josh"
    d.mkdir()
    monkeypatch.setattr(config, "VOICE_SOURCE", "library")
    monkeypatch.setattr(config, "VOICE_LIBRARY_DIR", str(d))
    monkeypatch.setattr(config, "VOICE_LINES", str(ROOT / "tools" / "voice_library" / "lines.json"))
    monkeypatch.setattr(config, "REPORT_NUMBERS_AUDIO", False)
    L._reset_for_tests()
    yield Audio(d)
    L._reset_for_tests()


@pytest.fixture
def voiced(audio):
    audio.all()
    return audio


def ids(text: str, voiced_only: bool = False) -> list[str]:
    return [c["id"] for c in L.resolve(text, voiced_only=voiced_only)]


def assert_is_clips(text: str) -> None:
    """The subtitle is exactly the clips' texts (number clips included), nothing added, nothing missing."""
    old = config.REPORT_NUMBERS_AUDIO
    config.REPORT_NUMBERS_AUDIO = True
    try:
        assert text and " ".join(c["text"] for c in L.resolve(text, voiced_only=False)) == text, text
    finally:
        config.REPORT_NUMBERS_AUDIO = old


# --- the catalogue ---------------------------------------------------------------------
def _query(clip: dict) -> dict:
    q = {k: clip[k] for k in L.KEYS if k in clip}
    if "level" in q:
        q["level"] = q["level"][0]
    return q


def test_catalogue_loads_and_texts_are_unique(audio):
    assert len(L.clips()) == len(LINES) > 600
    assert len({x["text"] for x in LINES}) == len(LINES)      # text -> clip is one to one


@pytest.mark.parametrize("kind", sorted({x["kind"] for x in LINES}))
def test_every_occasion_has_candidates(audio, kind):
    """Every kind in lines.json is reachable, and each of its clips is the most specific pick for its own keys."""
    for clip in (x for x in LINES if x["kind"] == kind):
        tiers = L.candidates(kind, _query(clip))
        assert tiers and clip in tiers[0], clip["id"]


@pytest.mark.parametrize("kind", sorted({x["kind"] for x in LINES} - {"roast", "talk_excuse", "talk_allow",
                                                                       "talk_chat", "talk_rough", "didnt_catch",
                                                                       "talk_supportive_no", "deal_capped",
                                                                       "deal_again", "count", "quit_offer",
                                                                       "report_intro", "report_minutes",
                                                                       "report_slips", "report_worst",
                                                                       "report_excuse", "report_verdict",
                                                                       "report_signoff"}))
def test_every_line_kind_speaks_with_an_empty_context(voiced, kind):
    text = L.line(kind, {})
    assert text and all(c["kind"] in (kind, kind.replace("_supportive", ""), "quit_offer", "quit_shrug",
                                       f"{kind}_supportive") for c in L.resolve(text, False)), (kind, text)


def test_talk_and_report_kinds_are_reachable(voiced):
    act = {"device": "phone", "app": "TikTok", "title": "", "label": "off_task"}
    assert ids(L.talk("allow", {}, "it's the lecture")) == ["talk_allow_01"]
    assert ids(L.talk("chat", {}, "what's the weather")) == ["talk_chat_01"]
    assert ids(L.talk("rough_day", {}, "rough day")) == ["talk_rough_01"]
    assert ids(L.talk("didnt_catch", {}, "")) == ["didnt_catch_01"]
    assert ids(L.talk("excuse", {"supportive": True}, "it's for research")) == ["talk_supportive_no_01"]
    assert ids(L.talk("deal", {}, "ten more minutes", 5, capped=True)) == ["deal_capped_01"]
    assert ids(L.talk("deal", {"last_deal": {"clock": "14:02"}}, "two more minutes", 2)) == ["deal_again_01", "deal_n2_01"]
    assert ids(L.talk("excuse", {"activity": act}, "just one more")) == ["talk_excuse_one_more_01"]
    kinds = {c["kind"] for c in L.resolve(L.report({"focus_minutes": 3, "slips": 2, "worst_app": "TikTok",
                                                    "best_excuse": "research", "quit_verdict": "fair"}), False)}
    assert kinds == {"report_intro", "report_minutes", "report_slips", "report_worst", "report_excuse",
                     "report_verdict", "report_signoff"}


# --- fallback order, repeats, missing audio --------------------------------------------------
TIKTOK_PHONE = {"task": TASK, "device": "phone", "app": "TikTok", "title": "", "level": 1, "minute": 4}


def test_fallback_order_most_specific_first(voiced):
    got = [ids(L.roast(TIKTOK_PHONE))[0] for _ in range(7)]
    assert got == [
        "roast_tiktok_phone_l12_m4_01",                       # app + phone + the minute
        "roast_tiktok_phone_l12_01", "roast_tiktok_phone_l12_02",   # app + phone
        "roast_tiktok_l1_01", "roast_tiktok_l1_02", "roast_tiktok_l1_03",   # the app
        "roast_stats_l1_01",                                  # the task
    ]
    more = [ids(L.roast(TIKTOK_PHONE))[0] for _ in range(6)]
    assert more == ["roast_stats_l1_02", "roast_phone_l1_01", "roast_phone_l1_02", "roast_phone_l1_03",
                    "roast_phone_l1_04", "roast_l1_01"]       # then the device, then generic level 1


def test_no_repeats_within_a_session_and_reset_on_new_session(voiced):
    first = [ids(L.line("greeting"))[0] for _ in range(5)]
    assert len(set(first)) == 5
    assert ids(L.line("greeting")) == [first[0]]              # all used: least recently used, never silence
    L.new_session()
    assert ids(L.line("greeting")) == ["greeting_01"]


def test_missing_mp3_falls_back_to_the_next_candidate(audio):
    audio.all(except_ids=["roast_tiktok_phone_l12_m4_01"])
    assert ids(L.roast(TIKTOK_PHONE)) == ["roast_tiktok_phone_l12_01"]


def test_missing_mp3_prefers_a_voiced_generic_over_a_silent_specific(audio):
    audio.add("roast_l1_01")
    assert ids(L.roast({**TIKTOK_PHONE, "device": "laptop", "app": "Chrome", "title": MRBEAST})) == ["roast_l1_01"]


def test_no_mp3_at_all_shows_the_most_specific_line_silently(audio):
    text = L.roast({**TIKTOK_PHONE, "device": "laptop", "app": "Chrome", "title": MRBEAST})
    assert text == "MrBeast is not on the syllabus."
    assert L.resolve(text) == []                              # nothing to play
    assert ids(text) == ["roast_mrbeast_l12_01"]


def test_a_new_mp3_is_picked_up_without_a_restart(audio):
    assert L.resolve(L.line("greeting")) == []
    audio.add("greeting_02")
    assert ids(L.line("greeting"), voiced_only=True) == ["greeting_02"]


def test_empty_or_broken_catalogue_never_raises(audio, tmp_path, monkeypatch):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(config, "VOICE_LINES", str(bad))
    assert L.line("greeting") == "" and L.roast(TIKTOK_PHONE) == "" and L.resolve("Hello.") == []
    monkeypatch.setattr(config, "VOICE_LINES", str(tmp_path / "nope.json"))
    assert L.report({"slips": 1}) == "" and L.talk("excuse", {}, "research") == ""


# --- the subtitle is the clip ------------------------------------------------------------
def test_subtitle_equals_clip_text_everywhere(voiced):
    act = {"device": "laptop", "app": "Chrome", "title": MRBEAST, "label": "off_task"}
    lines = [
        L.line("greeting"), L.line("task_ack", {"task": TASK, "pomodoros": 2}), L.roast({**TIKTOK_PHONE}),
        L.line("praise", {"task": TASK}), L.line("break_start", {"clean": True}), L.line("break_over"),
        L.talk("excuse", {"activity": act, "minute": 3}, "it's for research"),
        L.quit_reply("weak", "weak", {}, "I want to watch Netflix"), L.line("quit_deal", {"deal_minutes": 5}),
        L.report({"focus_minutes": 42, "slips": 3, "worst_app": "TikTok", "best_excuse": "just one more video",
                  "quit_verdict": "weak", "quit_reason": "bored"}),
    ]
    for text in lines:
        clips = L.resolve(text, voiced_only=False)
        assert clips, text
        assert_is_clips(text)
        for c in clips:
            assert BY_ID[c["id"]]["text"] == c["text"]


def test_report_numbers_are_in_the_subtitle_but_not_the_audio(voiced, monkeypatch):
    text = L.report({"focus_minutes": 12, "slips": 2, "worst_app": "TikTok"})
    assert "12 minutes of focus." in text and "Two slips." in text
    played = ids(text, voiced_only=True)
    assert not any(i.startswith(("report_minutes", "report_slips")) for i in played)
    monkeypatch.setattr(config, "REPORT_NUMBERS_AUDIO", True)
    played = ids(text, voiced_only=True)
    assert "report_minutes_n12_01" in played and "report_slips_n2_01" in played


def test_resolve_segments_a_line_it_did_not_compose(voiced):
    text = "Report card. Worst offender: TikTok. Respectable. I'll allow it."
    assert ids(text) == ["report_intro_01", "report_worst_tiktok_01", "report_signoff_few_01"]
    assert ids("This was never recorded.") == []             # not a clip: plays nothing (never TTS)


# --- the demo script (docs/PLAN.md) hits its exact clips ------------------------------------
def test_demo_moments_hit_their_exact_clips(voiced):
    assert ids(L.line("greeting")) == ["greeting_01"]
    assert ids(L.line("task_ack", {"task": TASK, "pomodoros": 1})) == ["count_n1_01", "task_ack_stats_01"]
    lap = {"task": TASK, "device": "laptop", "app": "Chrome", "minute": 1}
    assert ids(L.roast({**lap, "title": MRBEAST, "level": 1})) == ["roast_mrbeast_l12_01"]
    assert L.roast({**lap, "title": MRBEAST, "level": 1}) == "MrBeast. Bold choice for a stats assignment."
    assert ids(L.roast(TIKTOK_PHONE)) == ["roast_tiktok_phone_l12_m4_01"]
    assert L.resolve(L.roast({**TIKTOK_PHONE, "minute": 9}), False)[0]["id"] == "roast_tiktok_phone_l12_m9_01"
    tiktok = {"device": "phone", "app": "TikTok", "title": "", "label": "off_task"}
    assert L.talk("excuse", {"activity": tiktok, "minute": 4}, "It's for research!") == \
        "Research. On TikTok. At minute 4. Sure."
    assert ids(L.talk("excuse", {"activity": tiktok, "minute": 4}, "It's for research!")) == \
        ["talk_excuse_tiktok_research_01"]                    # the minute clip is used: next best
    assert ids(L.roast({**lap, "title": REDDIT, "level": 2})) == ["roast_askreddit_l12_01"]
    assert ids(L.roast({**lap, "title": NETFLIX, "level": 3})) == ["roast_moneyball_l3_01"]
    assert ids(L.roast({**lap, "title": NETFLIX, "level": 1})) == ["roast_moneyball_l12_01"]
    assert ids(L.line("bargain_ask", {"task": TASK, "minute": 2})) == ["bargain_ask_01"]
    assert ids(L.quit_reply("weak", "weak", {}, "I'm bored")) == ["quit_guilt_bored_01", "quit_offer_01"]
    assert ids(L.line("quit_deal", {"deal_minutes": 5})) == ["quit_deal_n5_01"]
    assert ids(L.line("quit_final", {"reason": "bored"})) == ["quit_final_01"]
    rep = L.report({"focus_minutes": 3, "slips": 4, "worst_app": "TikTok", "best_excuse": "It's for research!",
                    "quit_verdict": "weak", "quit_reason": "bored"})
    assert ids(rep) == ["report_intro_01", "report_minutes_n3_01", "report_slips_n4_01", "report_worst_tiktok_01",
                        "report_excuse_research_01", "report_verdict_weak_01", "report_signoff_many_01"]


def test_research_names_the_app_they_were_just_roasted_for(voiced):
    """TikTok was roasted, then closed: "it's for research" is still about TikTok."""
    on = {"device": "laptop", "app": "RStudio", "title": "regression.R", "label": "on_task"}
    ctx = {"activity": on, "last_slip": {"device": "phone", "app": "TikTok", "title": ""}, "minute": 4}
    assert L.talk("excuse", ctx, "it's for research") == "Research. On TikTok. At minute 4. Sure."


@pytest.mark.parametrize("app,title,device,cat", [
    ("TikTok", "", "phone", "tiktok"), ("Chrome", MRBEAST, "laptop", "youtube"), ("Chrome", REDDIT, "laptop", "reddit"),
    ("Chrome", NETFLIX, "laptop", "netflix"), ("X", "", "phone", "x"), ("Chrome", "Home / X", "laptop", "x"),
    ("Chrome", "Twitter", "laptop", "x"), ("Instagram", "", "phone", "instagram"), ("Twitch", "", "phone", "twitch"),
    ("Discord", "#memes", "laptop", "discord"), ("WhatsApp", "", "phone", "whatsapp"), ("Spotify", "", "laptop", "spotify"),
    ("Safari", "Amazon.co.uk: headphones", "laptop", "shopping"), ("Chrome", "BBC News - Home", "laptop", "news"),
    ("Steam", "", "laptop", "games"), ("Chrome", "Feed | LinkedIn", "laptop", "linkedin"),
    ("Duolingo", "", "phone", "duolingo"), ("Chrome", "Installing packages - Stack Overflow", "laptop", None),
    ("Code", "regression.py", "laptop", None), ("", "", "laptop", None),
])
def test_app_categories(app, title, device, cat):
    assert L.app_category(app, title, device) == cat


@pytest.mark.parametrize("task,cat", [
    ("Stats assignment", "stats"), ("Statistics assignment: linear regression", "stats"),
    ("Fix the login bug in the app", "coding"), ("Write chapter 2 of my thesis", "writing"),
    ("Revise for the biology exam", "study"), ("Tidy my room", None),
])
def test_task_categories(task, cat):
    assert L.task_category(task) == cat


# --- prompts.py in library mode: the models decide, the library speaks ---------------------------
def test_prompts_line_and_roast_come_from_the_library(voiced, monkeypatch):
    monkeypatch.setattr(lemonade, "chat", lambda *a, **k: pytest.fail("a library roast never calls the model"))
    ctx = {"task": TASK, "device": "laptop", "app": "Chrome", "title": MRBEAST, "minute": 2, "level": 1}
    assert P.write_roast(ctx) == "MrBeast is not on the syllabus."
    assert P.line("greeting") == "What are we working on?"
    assert ids(P.line("report", {"focus_minutes": 3, "slips": 0})) == \
        ["report_intro_01", "report_minutes_n3_01", "report_slips_n0_01", "report_signoff_clean_01"]


def test_prompts_talk_back_keeps_the_models_intent(voiced, monkeypatch):
    tiktok = {"device": "phone", "app": "TikTok", "title": "", "label": "off_task"}
    ctx = {"task": TASK, "activity": tiktok, "excuses": [], "level": 1, "minute": 4, "minutes_left": 2,
           "last_deal": None, "supportive": False}
    monkeypatch.setattr(lemonade, "chat", lambda *a, **k: json.dumps(
        {"reply": "Research. On TikTok. Sure, champ.", "intent": "excuse", "deal_minutes": None}))
    out = P.talk_back(ctx, "It's for research!")
    assert out == {"reply": "Research. On TikTok. At minute 4. Sure.", "intent": "excuse", "deal_minutes": None}
    monkeypatch.setattr(lemonade, "chat", lambda *a, **k: json.dumps(
        {"reply": "Deal: ten minutes.", "intent": "deal", "deal_minutes": 10}))
    out = P.talk_back(ctx, "ten more minutes please")
    assert out["intent"] == "deal" and out["deal_minutes"] == 5 and ids(out["reply"]) == ["deal_capped_01"]


def test_prompts_talk_back_model_down_uses_the_words(voiced, monkeypatch):
    def down(*a, **k):
        raise RuntimeError("model down")
    monkeypatch.setattr(lemonade, "chat", down)
    ctx = {"task": TASK, "activity": {"device": "phone", "app": "TikTok", "title": "", "label": "off_task"}}
    assert P.talk_back(ctx, "it's for research")["reply"] == "Research. On TikTok. Sure."
    out = P.talk_back(ctx, "hmm what")
    assert out == {"reply": "Nice try.", "intent": "chat", "deal_minutes": None}


def test_prompts_quit_reasons_in_library_mode(voiced, monkeypatch):
    monkeypatch.setattr(lemonade, "chat", lambda *a, **k: pytest.fail("clear reasons never reach the model"))
    fair = P.judge_quit_reason({"task": TASK}, "my mum needs me")
    assert fair["verdict"] == "fair" and ids(fair["reply"]) == ["quit_fair_people_01"]
    weak = P.judge_quit_reason({"task": TASK}, "I'm bored")
    assert weak["verdict"] == "weak" and ids(weak["reply"]) == ["quit_guilt_bored_01", "quit_offer_01"]
    monkeypatch.setattr(lemonade, "chat", lambda *a, **k: '{"verdict": "fair", "reply": "Go on then."}')
    model = P.judge_quit_reason({"task": TASK}, "the plumber is here")
    assert model["verdict"] == "fair" and model["source"] == "model" and ids(model["reply"]) == ["quit_fair_01"]
    monkeypatch.setattr(lemonade, "chat", lambda *a, **k: "garbage")
    unsure = P.judge_quit_reason({"task": TASK}, "the plumber is here")
    assert unsure["verdict"] == "weak" and ids(unsure["reply"]) == ["quit_unsure_01", "quit_offer_02"]
    gentle = P.judge_quit_reason({"task": TASK, "supportive": True}, "I'm bored")
    assert gentle["verdict"] == "fair" and ids(gentle["reply"]) == ["quit_fair_rough_01"]


# --- the session, end to end, in library mode ----------------------------------------------
class LibEnv:
    """A Session with the REAL prompts and library; fake judge, voice, enforce and model."""

    def __init__(self, monkeypatch):
        from server.session import Session
        self.now = 1000.0
        self.spoken: list[str] = []
        labels = {MRBEAST: "off_task", REDDIT: "off_task", NETFLIX: "off_task", "": "off_task"}
        fakes = {
            "server.judge": {"judge": lambda task, device, app, title, minute: labels.get(title, "on_task"),
                             "clear_cache": lambda: None},
            "server.voice": {"speak": self.spoken.append, "transcribe": lambda wav: ""},
            "watcher.enforce": {"minimise_foreground": lambda expect_app=None, expect_title=None: False},
        }
        for name, attrs in fakes.items():
            m = types.ModuleType(name)
            m.__dict__.update(attrs)
            monkeypatch.setitem(sys.modules, name, m)
        monkeypatch.setitem(sys.modules, "server.prompts", P)
        monkeypatch.setattr(lemonade, "chat", lambda *a, **k: json.dumps(
            {"reply": "whatever the model says", "intent": "excuse", "deal_minutes": None}))
        config.set_demo(True)
        self.s = Session(clock=lambda: self.now, wall=lambda: 1765458120.0, spawn=lambda fn: fn())
        self.s.sleep = lambda secs: setattr(self, "now", self.now + secs)

    def run(self, seconds, step=0.25):
        end = self.now + seconds
        while self.now < end - 1e-9:
            self.now = min(end, self.now + step)
            self.s.tick()

    def tap(self):
        self.run(2)
        return self.s.toggle()

    def line(self):
        return self.s.state()["last_line"]


@pytest.fixture
def lib_env(voiced, monkeypatch):
    e = LibEnv(monkeypatch)
    yield e
    config.set_demo(False)


def test_session_demo_in_library_mode(lib_env):
    e = lib_env
    assert e.s.toggle()["say"] == "What are we working on?"
    out = e.s.talk("Stats assignment, one Pomodoro.")
    assert ids(out["reply"]) == ["count_n1_01", "task_ack_stats_01"] and e.line() == out["reply"]
    e.run(65)                                                  # minute 1
    e.s.on_event({"device": "laptop", "app": "Chrome", "title": MRBEAST})
    e.run(config.DEMO.laptop_grace_s + 0.5)
    assert e.line() == "MrBeast is not on the syllabus." and e.spoken[-1] == e.line()
    e.s.on_event({"device": "laptop", "app": "RStudio", "title": "regression.R"})
    e.run(1)
    praise = e.line()
    assert ids(praise)[0].startswith("praise")
    v = e.s.phone_open("TikTok")
    assert v["wait"] == config.DEMO.phone_grace_s
    verdict = e.s.phone_verdict("TikTok")
    assert ids(verdict["say"]) == ["roast_tiktok_phone_l12_m1_01"] and e.line() == verdict["say"]
    e.s.phone_close("TikTok")
    out = e.s.talk("It's for research!")
    assert out["reply"] == "Research. On TikTok. At minute 1. Sure." and e.line() == out["reply"]
    assert e.tap()["say"] == "Quitting already? Give me one good reason."
    out = e.s.talk("I'm bored")
    assert ids(out["reply"]) == ["quit_guilt_bored_01", "quit_offer_01"] and out["intent"] == "bargain_weak"
    end = e.tap()
    got = ids(end["say"])
    assert got[0] == "quit_final_01" and got[1] == "report_intro_01" and got[-1].startswith("report_signoff")
    assert e.s.state()["phase"] == "report" and e.line() == end["say"]
    for text in e.spoken:                                      # every spoken line is made of clips only
        assert_is_clips(text)


def test_session_fixed_lines_come_from_the_library(lib_env):
    e = lib_env
    e.s.toggle()
    assert e.s.talk("um")["reply"] in {x["text"] for x in LINES if x["kind"] == "ask_task"}
    assert e.tap()["say"] in {x["text"] for x in LINES if x["kind"] == "cancelled"}


def test_session_resets_the_library_on_a_new_session(lib_env):
    e = lib_env
    assert e.s.toggle()["say"] == "What are we working on?"
    e.tap()                                                    # cancel
    assert e.tap()["say"] == "What are we working on?"         # a new session: the first greeting again


def test_session_quick_roast_is_a_clip(lib_env, monkeypatch):
    from server import session as S
    assert S._quick_roast({"app": "TikTok", "device": "phone"}) == "TikTok? Really?"
    assert S._quick_roast({"app": "Notes"}) == "Really?"


# --- voice.py plays the clips ----------------------------------------------------------------
class Player:
    def __init__(self, block=False):
        self.played: list[str] = []
        self.started = threading.Event()
        self.release = threading.Event()
        if not block:
            self.release.set()

    def __call__(self, path):
        self.played.append(Path(path).stem)
        self.started.set()
        assert self.release.wait(5)


@pytest.fixture
def player(voiced, monkeypatch):
    V.wait_idle(5)
    V._reset()
    p = Player()
    monkeypatch.setattr(V, "_play_file", p)
    monkeypatch.setattr(lemonade, "speech", lambda *a, **k: pytest.fail("library mode never calls TTS"))
    yield p
    V.wait_idle(5)
    V._reset()


def test_voice_plays_a_composite_line_in_order(player):
    text = L.line("task_ack", {"task": TASK, "pomodoros": 1})
    V.speak(text)
    assert V.wait_idle(5)
    assert player.played == ["count_n1_01", "task_ack_stats_01"]


def test_voice_playing_is_the_whole_line_for_lip_sync(voiced, monkeypatch):
    V.wait_idle(5)
    V._reset()
    p = Player(block=True)
    monkeypatch.setattr(V, "_play_file", p)
    text = L.line("task_ack", {"task": TASK, "pomodoros": 2})
    V.speak(text)
    assert p.started.wait(5)
    assert V.playing() == text
    p.release.set()
    assert V.wait_idle(5) and V.playing() is None


def test_voice_missing_mp3_shows_silently_and_never_crashes(player, voiced):
    text = L.line("greeting")
    voiced.remove(ids(text)[0])
    V.speak(text)
    V.speak("A line that was never recorded.")
    assert V.wait_idle(5)
    assert player.played == [] and V.playing() is None
    V.speak(L.line("bargain_ask"))                             # the worker is still alive
    assert V.wait_idle(5) and player.played == ["bargain_ask_01"]


def test_voice_report_skips_the_numbers(player):
    V.speak(L.report({"focus_minutes": 3, "slips": 0}))
    assert V.wait_idle(5)
    assert player.played == ["report_intro_01", "report_signoff_clean_01"]


def test_voice_library_mode_prerender_and_warmup_never_touch_tts(player, monkeypatch):
    calls = []
    monkeypatch.setattr(lemonade, "speech", lambda *a, **k: calls.append("tts"))
    monkeypatch.setattr(lemonade, "warm", lambda m: calls.append("chat"))
    monkeypatch.setattr(lemonade, "transcribe", lambda wav, timeout=None: calls.append("stt") or "")
    V.prerender(["What are we working on?"])
    V.warmup()
    deadline = time.monotonic() + 5
    while len(calls) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert sorted(calls) == ["chat", "stt"]


# --- build_index.py ------------------------------------------------------------------------------
def test_build_index_on_a_temp_dir(tmp_path):
    lines = [
        {"id": "greeting_01", "kind": "greeting", "prompt": "[warmly] What are we working on?",
         "text": "What are we working on?"},
        {"id": "roast_mrbeast_l12_01", "kind": "roast", "prompt": "[deadpan] MrBeast <is> not on the syllabus.",
         "text": "MrBeast <is> not on the syllabus.", "level": [1, 2], "title": "mrbeast"},
        {"id": "quit_offer_01", "kind": "quit_offer", "prompt": "[dryly] Five more minutes.", "text": "Five more minutes."},
    ]
    lp = tmp_path / "lines.json"
    lp.write_text(json.dumps(lines), encoding="utf-8")
    audio = tmp_path / "assets" / "voice" / "posh_josh"
    audio.mkdir(parents=True)
    (audio / "greeting_01.mp3").write_bytes(b"ID3a")
    (audio / "roast_mrbeast_l12_01.mp3").write_bytes(b"ID3bb")
    (audio / "quit_offer_01.mp3").write_bytes(b"")           # an empty file is not a clip
    html_path = tmp_path / "docs" / "voice-library.html"
    index = B.build(lp, audio, None, html_path, duration=lambda p: {"greeting_01": 1.5}.get(p.stem, 2.25))
    on_disk = json.loads((audio / "index.json").read_text(encoding="utf-8"))
    assert on_disk == index
    assert index["clips"] == 2 and index["total_lines"] == 3 and index["missing"] == 1
    assert index["missing_ids"] == ["quit_offer_01"] and index["seconds"] == 3.8
    assert [i["id"] for i in index["items"]] == ["greeting_01", "roast_mrbeast_l12_01"]
    item = index["items"][1]
    assert item["duration"] == 2.25 and item["level"] == [1, 2] and item["title"] == "mrbeast"
    assert item["file"] == "roast_mrbeast_l12_01.mp3" and item["text"] == lines[1]["text"]
    page = html_path.read_text(encoding="utf-8")
    assert 'src="../assets/voice/posh_josh/greeting_01.mp3"' in page
    assert "quit_offer_01.mp3" not in page and "not recorded yet" in page
    assert "MrBeast &lt;is&gt; not on the syllabus." in page and "<is>" not in page
    assert '<span class="tag">[deadpan]</span>' in page
    assert ">1 / 1<" in page and ">0 / 1<" in page                  # counts per occasion
    assert page.index('id="greeting"') < page.index('id="roast"') < page.index('id="quit_offer"')


def test_build_index_real_afinfo_on_a_broken_file(tmp_path):
    f = tmp_path / "x.mp3"
    f.write_bytes(b"not audio")
    assert B.afinfo_duration(f) is None


# --- joining clips into one mp3 (no player restart between the parts of a line) -------------------
HDR = bytes([0xFF, 0xFB, 0x90, 0x64])          # MPEG-1 Layer III, 128 kbps, 44.1 kHz: 417-byte frames


def _mp3(fill: int) -> tuple[bytes, bytes]:
    """A fake mp3 like ElevenLabs': ID3 tag, a Xing/Info header frame, then one audio frame."""
    id3 = b"ID3\x04\x00\x00" + bytes([0, 0, 0, 10]) + b"\x00" * 10
    info = (HDR + b"\x00" * 32 + b"Info").ljust(417, b"\x00")
    audio = HDR + bytes([fill]) * 413
    return id3 + info + audio, audio


def test_mp3_audio_strips_tags_and_the_info_frame():
    whole, audio = _mp3(0x11)
    assert V._mp3_audio(whole) == audio
    assert V._mp3_audio(audio + b"TAG" + b"\x00" * 125) == audio          # ID3v1 at the end
    assert V._mp3_audio(b"ID3fake") is None and V._mp3_audio(b"RIFF....WAVE") is None


def test_a_line_of_several_clips_plays_as_one_file(voiced, monkeypatch):
    V.wait_idle(5)
    V._reset()
    text = L.line("task_ack", {"task": TASK, "pomodoros": 1})
    parts = []
    for cid, fill in (("count_n1_01", 0x11), ("task_ack_stats_01", 0x22)):
        whole, audio = _mp3(fill)
        (voiced.path / f"{cid}.mp3").write_bytes(whole)
        parts.append(audio)
    got = []
    monkeypatch.setattr(V, "MUTE", False)
    monkeypatch.setattr(V, "_play_file", lambda p: got.append((p, Path(p).read_bytes())))
    V.speak(text)
    assert V.wait_idle(5)
    assert len(got) == 1 and got[0][1] == b"".join(parts)
    assert not Path(got[0][0]).exists()                                   # the temp file is cleaned up
