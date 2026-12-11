"""Session state machine (B3). Fake clock, fake judge/prompts/voice/enforce: no network, no waiting."""
from __future__ import annotations

import sys
import time
import types

import pytest

from server import config
from server.session import Session, parse_task

LAPTOP_ON = ("Code", "regression.py - stats")
LECTURE = ("Chrome", "Linear regression explained - YouTube")
MRBEAST = ("Chrome", "MrBeast: I Survived 7 Days - YouTube")
NETFLIX = ("Chrome", "Netflix")
REDDIT = ("Chrome", "r/memes - Reddit")
SLACK = ("Slack", "general")


class Env:
    """A session wired to fakes. `labels` decides the judge; `talk` decides talk-back."""

    def __init__(self, monkeypatch, demo=True):
        self.now = 1000.0
        self.labels = {LAPTOP_ON: "on_task", MRBEAST: "off_task", NETFLIX: "off_task", REDDIT: "off_task",
                       SLACK: "neutral", LECTURE: "off_task", ("TikTok", ""): "off_task",
                       ("Instagram", ""): "off_task"}
        self.spoken: list[str] = []
        self.minimised = 0
        self.judge_calls = 0
        self.roast_ctx: list[dict] = []
        self.line_ctx: list[tuple] = []
        self.talk_ctx: list[dict] = []
        self.talk = lambda ctx, said: {"reply": "Sure.", "intent": "excuse", "deal_minutes": None}
        self.defer = False
        self.deferred: list = []
        self.broken = False
        self.judge_broken = False

        def judge(task, device, app, title, minute):
            self.judge_calls += 1
            if self.judge_broken:
                raise RuntimeError("model down")
            return self.labels.get((app, title), "neutral")

        def write_roast(ctx):
            if self.broken:
                raise RuntimeError("model down")
            self.roast_ctx.append(ctx)
            return f"ROAST {ctx['app']} L{ctx['level']}"

        def talk_back(ctx, said):
            if self.broken:
                raise RuntimeError("model down")
            self.talk_ctx.append(ctx)
            return self.talk(ctx, said)

        def line(kind, ctx):
            if self.broken:
                raise RuntimeError("model down")
            self.line_ctx.append((kind, ctx))
            return f"LINE {kind}"

        def minimise():
            self.minimised += 1

        mods = {
            "server.judge": {"judge": judge, "clear_cache": lambda: None},
            "server.prompts": {"write_roast": write_roast, "talk_back": talk_back, "line": line},
            "server.voice": {"speak": self.spoken.append, "transcribe": lambda wav: ""},
            "watcher.enforce": {"minimise_foreground": minimise},
        }
        for name, attrs in mods.items():
            m = types.ModuleType(name)
            m.__dict__.update(attrs)
            monkeypatch.setitem(sys.modules, name, m)
        config.set_demo(demo)
        self.s = Session(clock=lambda: self.now, wall=lambda: time.mktime((2026, 12, 11, 14, 2, 0, 0, 0, -1)),
                         spawn=self._spawn)

    def _spawn(self, fn):
        if self.defer:
            self.deferred.append(fn)
        else:
            fn()

    def flush(self):
        self.defer = False
        while self.deferred:
            self.deferred.pop(0)()

    def run(self, seconds, step=0.25):
        end = self.now + seconds
        while self.now < end - 1e-9:
            self.now = min(end, self.now + step)
            self.s.tick()

    def ev(self, act, device="laptop"):
        return self.s.on_event({"device": device, "app": act[0], "title": act[1]})

    def start(self, said="Stats assignment, one Pomodoro"):
        self.s.toggle()
        return self.s.talk(said)

    def roasts(self):
        return [x for x in self.spoken if x.startswith("ROAST") or x.endswith("Really?")]

    def lines(self, kind):
        return [x for x in self.spoken if x == f"LINE {kind}"]


@pytest.fixture
def env(monkeypatch):
    e = Env(monkeypatch)
    yield e
    config.set_demo(False)


@pytest.fixture
def normal_env(monkeypatch):
    e = Env(monkeypatch, demo=False)
    yield e
    config.set_demo(False)


# --- the PLAN's "Done when" ------------------------------------------------------------
def test_on_task_then_slip_then_back_is_silence_roast_praise(env):
    env.start()
    env.spoken.clear()
    assert env.ev(LAPTOP_ON) == "on_task"
    env.run(30)
    assert env.spoken == []                                   # silence
    assert env.ev(MRBEAST) == "off_task"
    env.run(config.DEMO.laptop_grace_s - 0.5)
    assert env.roasts() == []                                 # still inside the grace period
    env.run(1)
    assert env.spoken == ["ROAST Chrome L1"]                  # level 1 roast, written during grace
    st = env.s.state()
    assert st["level"] == 1 and st["mood"] == "grumpy" and st["last_line"] == "ROAST Chrome L1"
    assert env.roast_ctx[0]["task"] == "Stats assignment" and env.roast_ctx[0]["level"] == 1
    env.ev(LAPTOP_ON)
    assert env.spoken[-1] == "LINE praise"                    # praise
    assert env.s.state()["mood"] == "proud"
    env.run(config.PROUD_S + 1)
    assert env.s.state()["mood"] == "grumpy"


def test_neutral_never_triggers_and_pauses_the_clock(env):
    env.start()
    env.spoken.clear()
    env.ev(SLACK)
    env.run(40)
    assert env.spoken == [] and env.s.state()["level"] == 0
    env.ev(MRBEAST)
    env.run(3)
    env.ev(SLACK)                      # neutral: pause, don't reset
    env.run(40)
    assert env.roasts() == []
    env.ev(MRBEAST)
    env.run(0.5)
    assert env.roasts() == []
    env.run(0.75)                      # 3 + 0.5 + 0.75 > 4 s of off-task time
    assert env.roasts() == ["ROAST Chrome L1"]


def test_allowlist_beats_the_judge(env):
    env.start()
    env.ev(LECTURE)
    assert env.s.state()["activity"]["label"] == "off_task"
    env.talk = lambda ctx, said: {"reply": "Fine, that video's allowed.", "intent": "allow", "deal_minutes": None}
    out = env.s.talk("it's for the lecture")
    assert out["intent"] == "allow" and out["reply"] == "Fine, that video's allowed."
    assert env.talk_ctx[-1]["activity"]["title"] == LECTURE[1]
    assert env.s.state()["activity"]["label"] == "on_task"
    env.run(30)
    assert env.roasts() == []          # the pending slip was ended
    calls = env.judge_calls
    env.ev(LAPTOP_ON)
    assert env.ev(LECTURE) == "on_task"
    assert env.judge_calls == calls + 1   # only LAPTOP_ON reached the judge


def test_second_slip_is_level_2_and_minimises_laptop(env):
    env.start()
    env.ev(MRBEAST)
    env.run(5)
    assert env.s.state()["level"] == 1 and env.minimised == 0
    env.ev(LAPTOP_ON)
    env.ev(NETFLIX)
    env.run(5)
    st = env.s.state()
    assert st["level"] == 2 and st["mood"] == "furious" and env.minimised == 1
    assert env.roasts()[-1] == "ROAST Chrome L2"


def test_level_escalates_with_time_and_level_3_minimises_new_windows(env):
    t = config.DEMO
    env.start()
    env.ev(MRBEAST)
    env.run(t.laptop_grace_s + 0.25)
    assert env.s.state()["level"] == 1
    env.run(t.level2_after_s - 1)
    assert env.s.state()["level"] == 1
    env.run(1.5)
    assert env.s.state()["level"] == 2 and env.minimised == 1
    assert env.spoken[-1] == "ROAST Chrome L2"
    env.run(t.level3_after_s - (t.laptop_grace_s + t.level2_after_s) + 0.5)
    assert env.s.state()["level"] == 3 and env.minimised == 2
    env.ev(REDDIT)                     # a NEW off-task window at level 3: minimised at once
    assert env.minimised == 3
    env.ev(LAPTOP_ON)
    env.run(t.level_reset_s + 1)
    assert env.s.state()["level"] == 0  # clean time resets the level


def test_phone_open_then_verdict_bounces_at_level_2(env):
    env.start()
    env.ev(LAPTOP_ON)
    assert env.s.phone_open("TikTok") == {"wait": config.DEMO.phone_grace_s}
    env.run(30)                                  # tick never counts phone slips
    assert env.s.state()["level"] == 0
    v = env.s.phone_verdict("TikTok")
    assert v == {"say": "ROAST TikTok L1", "action": "none"}
    assert env.spoken[-1] == "ROAST TikTok L1"   # the laptop says it too
    assert env.s.phone_verdict("TikTok") == v    # same open: still one slip
    assert env.s.state()["level"] == 1
    env.s.phone_close("TikTok")
    assert env.spoken[-1] == "LINE praise"
    env.s.phone_open("TikTok")
    v2 = env.s.phone_verdict("TikTok")
    assert v2["action"] == "bounce" and env.s.state()["level"] == 2
    assert env.minimised == 0                    # phone slips never minimise the laptop


def test_phone_open_close_verdict_says_nothing(env):
    env.start()
    env.s.phone_open("Instagram")
    env.run(2)
    assert env.s.phone_close("Instagram") == {"ok": True}
    assert env.s.phone_verdict("Instagram") == {"say": "", "action": "none"}
    assert env.s.state()["level"] == 0 and env.roasts() == []


def test_phone_outside_focus_does_nothing(env):
    assert env.s.phone_open("TikTok") == {"wait": config.DEMO.phone_grace_s}
    assert env.s.phone_verdict("TikTok") == {"say": "", "action": "none"}


def test_bargain_toggle_twice_reports(env):
    env.start()
    env.run(30)
    left = env.s.state()["pomodoro"]["seconds_left"]
    out = env.s.toggle()
    assert out == {"focus": "on", "say": "LINE bargain"}
    assert env.s.state()["phase"] == "bargain"
    env.run(10)
    assert env.s.state()["pomodoro"]["seconds_left"] == left   # the Pomodoro waits during the bargain
    out = env.s.toggle()
    assert out == {"focus": "off", "say": "LINE report"}
    st = env.s.state()
    assert st["phase"] == "report" and st["report"]["task"] == "Stats assignment"
    assert env.s.toggle()["focus"] == "on"                      # next tap starts a new session
    assert env.s.state()["phase"] == "awaiting_task" and env.s.state()["report"] is None


def test_bargain_timeout_and_deal_word_keep_focus(env):
    env.start()
    env.s.toggle()
    env.run(config.DEMO.bargain_s + 0.5)
    assert env.s.state()["phase"] == "focus" and env.spoken[-1] == "LINE bargain_kept"
    env.s.toggle()
    out = env.s.talk("okay fine")
    assert out["intent"] == "bargain" and out["reply"] == "LINE bargain_kept"
    assert env.s.state()["phase"] == "focus"
    env.s.toggle()
    assert env.s.talk("no, I'm done")["reply"] == "LINE report"
    assert env.s.state()["phase"] == "report"


def test_toggle_from_idle_greets_and_awaiting_cancels(env):
    assert env.s.toggle() == {"focus": "on", "say": "LINE greeting"}
    assert env.s.state()["phase"] == "awaiting_task"
    assert env.s.toggle()["focus"] == "off"
    assert env.s.state()["phase"] == "idle"


@pytest.mark.parametrize("said,task,n", [
    ("Stats assignment, two Pomodoros", "Stats assignment", 2),
    ("Stats assignment, one Pomodoro.", "Stats assignment", 1),
    ("I'm working on my essay for 3 pomodoros", "My essay", 3),
    ("my task is the chem lab report", "The chem lab report", 1),
    ("two pomodoros of linear algebra", "Of linear algebra", 2),
    ("Physics homework", "Physics homework", 1),
])
def test_task_parsing(said, task, n):
    assert parse_task(said, 1) == (task, n)


def test_task_sets_session_and_rejudges_existing_activity(env):
    env.ev(MRBEAST)                                  # before the task: neutral, never acted on
    assert env.s.state()["activity"]["label"] == "neutral"
    out = env.start("Stats assignment, two Pomodoros")
    assert out == {"heard": "Stats assignment, two Pomodoros", "reply": "LINE task_ack", "intent": "task"}
    ack = [c for k, c in env.line_ctx if k == "task_ack"][0]
    assert ack["task"] == "Stats assignment" and ack["pomodoros"] == 2
    st = env.s.state()
    assert st["phase"] == "focus" and st["task"] == "Stats assignment"
    assert st["pomodoro"] == {"index": 1, "total": 2, "seconds_left": config.DEMO.pomodoro_s}
    assert st["activity"]["label"] == "off_task"   # re-judged with the task
    env.run(5)
    assert env.roasts() == ["ROAST Chrome L1"]


def test_empty_task_asks_again(env):
    env.s.toggle()
    out = env.s.talk("um, two pomodoros")
    assert out["intent"] == "task" and "What are we working on" in out["reply"]
    assert env.s.state()["phase"] == "awaiting_task"


def test_deal_pauses_roasts_then_rejudges(env):
    env.start()
    env.ev(MRBEAST)
    env.run(2)
    env.talk = lambda ctx, said: {"reply": "Deal: two minutes.", "intent": "deal", "deal_minutes": 2}
    out = env.s.talk("two more minutes")
    assert out["intent"] == "deal"
    env.run(110)
    assert env.roasts() == [] and env.s.state()["level"] == 0
    assert env.s.state()["watching"] is False
    env.run(11)                                       # deal over at 120 s
    assert "LINE deal_over" in env.spoken
    assert ("deal_over", {"task": "Stats assignment", "app": "Chrome"}) in env.line_ctx
    env.run(config.DEMO.laptop_grace_s + 0.5)         # a fresh grace period, then the normal flow
    assert env.roasts() == ["ROAST Chrome L1"]
    # one deal per Pomodoro; the refusal names the first deal's time
    out = env.s.talk("two more minutes")
    assert "14:02" in out["reply"] and out["intent"] == "excuse"
    assert env.talk_ctx[-1]["last_deal"] == {"minute": 0, "clock": "14:02", "minutes": 2}


def test_deal_is_capped(env):
    env.start()
    env.talk = lambda ctx, said: {"reply": "Fine.", "intent": "deal", "deal_minutes": 30}
    env.s.talk("half an hour more")
    assert env.s.last_deal["minutes"] == config.DEAL_MAX_MINUTES


def test_break_judges_nothing_then_next_pomodoro(monkeypatch):
    e = Env(monkeypatch)
    try:
        e.start("Stats assignment, two Pomodoros")
        e.ev(LAPTOP_ON)
        e.run(config.DEMO.pomodoro_s + 0.25)
        st = e.s.state()
        assert st["phase"] == "break" and st["mood"] == "proud"      # clean Pomodoro
        assert "LINE break_start" in e.spoken
        assert ("break_start", {"index": 1, "total": 2}) in e.line_ctx
        assert e.ev(MRBEAST) == "off_task"                           # labelled for the chip...
        e.run(30)
        assert e.roasts() == [] and e.s.state()["level"] == 0       # ...never acted on
        assert e.s.phone_open("TikTok")["wait"] == config.DEMO.phone_grace_s
        assert e.s.phone_verdict("TikTok") == {"say": "", "action": "none"}
        e.s.phone_close("TikTok")
        e.run(config.DEMO.break_s - 30 + 0.25)
        st = e.s.state()
        assert st["phase"] == "focus" and st["pomodoro"]["index"] == 2
        assert e.spoken[-1] == "LINE break_over"
        e.run(config.DEMO.laptop_grace_s + 0.5)                      # still on MrBeast: fresh grace, roast
        assert e.roasts() == ["ROAST Chrome L1"]
        e.ev(LAPTOP_ON)
        e.run(config.DEMO.pomodoro_s)                                # last Pomodoro ends -> report
        st = e.s.state()
        assert st["phase"] == "report" and e.spoken[-1] == "LINE report"
        assert st["report"]["pomodoros_done"] == 2 and st["report"]["slips"] == 1
        assert st["report"]["worst_app"] == "Chrome"
    finally:
        config.set_demo(False)


def test_break_overrun_calls_you_back_once(monkeypatch):
    e = Env(monkeypatch)
    try:
        e.start("Stats assignment, two Pomodoros")
        e.ev(SLACK)                                       # walked off on something neutral
        e.run(config.DEMO.pomodoro_s + config.DEMO.break_s + 0.5)
        assert e.s.state()["phase"] == "focus"
        e.run(config.DEMO.break_overrun_s)
        assert e.lines("break_overrun") == ["LINE break_overrun"]
        e.run(60)
        assert len(e.lines("break_overrun")) == 1
    finally:
        config.set_demo(False)


def test_no_overrun_if_back_on_task(monkeypatch):
    e = Env(monkeypatch)
    try:
        e.start("Stats assignment, two Pomodoros")
        e.run(config.DEMO.pomodoro_s + config.DEMO.break_s + 0.5)
        e.ev(LAPTOP_ON)
        e.run(config.DEMO.break_overrun_s + 5)
        assert e.lines("break_overrun") == []
    finally:
        config.set_demo(False)


def test_demo_mode_switches_live(normal_env):
    e = normal_env
    e.start("Stats assignment")
    assert e.s.state()["pomodoro"]["total"] == config.NORMAL.default_pomodoros
    e.run(100, step=1)
    assert e.s.state()["pomodoro"]["seconds_left"] == config.NORMAL.pomodoro_s - 100
    e.ev(MRBEAST)
    e.run(5)
    assert e.roasts() == []                       # normal grace is 8 s
    config.set_demo(True)
    assert e.s.state()["pomodoro"]["seconds_left"] == config.DEMO.pomodoro_s - 105
    e.run(0.25)
    assert e.roasts() == ["ROAST Chrome L1"]      # demo grace (4 s) already passed
    assert e.s.phone_open("TikTok")["wait"] == config.DEMO.phone_grace_s


def test_roast_not_ready_waits_then_falls_back(env):
    env.start()
    env.defer = True                               # the roast writer is slow
    env.ev(MRBEAST)
    env.run(config.DEMO.laptop_grace_s + 0.25)
    assert env.roasts() == []                      # slip counted, waiting for the line
    assert env.s.state()["level"] == 1
    env.run(config.ROAST_WAIT_S)
    assert env.roasts() == ["Chrome? Really?"]
    env.flush()                                    # the late roast is not spoken twice
    assert env.roasts() == ["Chrome? Really?"]


def test_roast_ready_late_but_within_wait_is_spoken(env):
    env.start()
    env.defer = True
    env.ev(MRBEAST)
    env.run(config.DEMO.laptop_grace_s + 0.25)
    env.flush()
    assert env.roasts() == ["ROAST Chrome L1"]


def test_failing_models_fall_back(env):
    env.start()
    env.judge_broken = True
    assert env.ev(MRBEAST) == "neutral"            # judge down -> neutral, never an accusation
    env.judge_broken = False
    env.broken = True                              # roast writer, talk-back and lines down
    env.ev(MRBEAST)
    env.run(10)
    assert env.roasts() == ["Chrome? Really?"]
    out = env.s.talk("it's research")
    assert out["reply"] == "Nice try." and out["intent"] == "chat"
    assert env.s.toggle()["say"].startswith("Quitting at minute")


def test_watching_and_last_intent(env):
    env.start()
    assert env.s.state()["watching"] is False
    env.ev(MRBEAST)
    assert env.s.state()["watching"] is True       # grace running
    env.run(5)
    assert env.s.state()["watching"] is False      # slipped
    env.s.phone_open("TikTok")
    assert env.s.state()["watching"] is True       # phone grace until the verdict
    env.s.phone_verdict("TikTok")
    assert env.s.state()["watching"] is False
    assert env.s.state()["last_intent"] is None
    env.talk = lambda ctx, said: {"reply": "Oh no.", "intent": "rough_day", "deal_minutes": None}
    assert env.s.talk("rough day")["intent"] == "rough_day"
    st = env.s.state()
    assert st["last_intent"] == "rough_day" and st["supportive"] is True
    env.run(config.INTENT_SHOW_S + 0.5)
    assert env.s.state()["last_intent"] is None


def test_excuse_memory_and_report(env):
    env.start()
    env.ev(MRBEAST)
    env.run(5)
    env.s.talk("it's research for the stats project")
    env.s.talk("ok")
    ctx = env.talk_ctx[-1]
    assert ctx["excuses"][-1] == {"minute": 0, "clock": "14:02", "app": "Chrome",
                                  "excuse": "it's research for the stats project"}
    assert ctx["activity"]["label"] == "off_task" and ctx["level"] == 1
    env.ev(LAPTOP_ON)
    env.run(60)
    env.s.toggle()
    env.s.toggle()
    rep = env.s.state()["report"]
    assert rep["slips"] == 1 and rep["worst_app"] == "Chrome"
    assert rep["best_excuse"] == "it's research for the stats project"
    assert rep["pomodoros_done"] == 0 and rep["focus_minutes"] == 1
    assert env.s.allow == set() and env.s.excuses == []   # memory wiped, report kept


def test_praise_is_rate_limited(env):
    env.start()
    for _ in range(2):
        env.ev(MRBEAST)
        env.run(5)
        env.ev(LAPTOP_ON)
    assert env.lines("praise") == ["LINE praise"]


def test_stale_judge_result_is_dropped(env):
    """Two events race; the older judge answer must not overwrite the newer activity."""
    env.start()
    s = env.s
    d, seq, _ = s._judge_now("laptop", *MRBEAST)
    env.ev(LAPTOP_ON)                       # newer event lands first
    with s.lock:
        assert s.devs["laptop"].seq != seq
    assert s.state()["activity"]["title"] == LAPTOP_ON[1]
