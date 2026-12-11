"""Session state machine (B3). Fake clock, fake judge/prompts/voice/enforce: no network, no waiting."""
from __future__ import annotations

import sys
import threading
import time
import types

import pytest

from server import config
from server import lemonade as real_lemonade
from server import prompts as real_prompts
from server import session as session_mod
from server.session import Session, parse_task

PHONE_STALE_S = getattr(session_mod, "PHONE_STALE_S", 25.0)
DEBOUNCE_S = getattr(session_mod, "TOGGLE_DEBOUNCE_S", 1.5)

LAPTOP_ON = ("Code", "regression.py - stats")
LECTURE = ("Chrome", "Linear regression explained - YouTube")
MRBEAST = ("Chrome", "MrBeast: I Survived 7 Days - YouTube")
NETFLIX = ("Chrome", "Netflix")
REDDIT = ("Chrome", "r/memes - Reddit")
SLACK = ("Slack", "general")


class Env:
    """A session wired to fakes. `labels` decides the judge; `talk` decides talk-back."""

    def __init__(self, monkeypatch, demo=True, threads=False):
        self.now = 1000.0
        self.threads: list[threading.Thread] = [] if threads else None
        self.min_calls: list[tuple] = []
        self.minimise_result = False       # what the fake minimise_foreground returns
        self.slept: list[float] = []
        self.on_sleep = None
        self.gate: threading.Event | None = None   # set: write_roast blocks until it's released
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
        self.quit_ctx: list[tuple] = []
        self.quit_calls: list[dict] = []
        self.quit_model = None             # None: the model is down. Else: (messages) -> raw JSON string
        self.during_quit_judge = None      # called while the reason is being judged (race tests)

        def judge(task, device, app, title, minute):
            self.judge_calls += 1
            if self.judge_broken:
                raise RuntimeError("model down")
            return self.labels.get((app, title), "neutral")

        def write_roast(ctx):
            if self.broken:
                raise RuntimeError("model down")
            if self.gate is not None:
                assert self.gate.wait(5), "test gate never released"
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

        def quit_chat(model, messages, **kw):
            self.quit_calls.append({"model": model, "messages": messages, **kw})
            if self.quit_model is None:
                raise RuntimeError("model down")
            return self.quit_model(messages)

        monkeypatch.setattr(real_lemonade, "chat", quit_chat)
        # The state machine with fake lines ("LINE kind"); library mode is covered in tests/test_library.py.
        monkeypatch.setattr(config, "VOICE_SOURCE", "tts")

        def judge_quit_reason(ctx, reason):
            if self.broken:
                raise RuntimeError("model down")
            self.quit_ctx.append((ctx, reason))
            if self.during_quit_judge:
                self.during_quit_judge()
            return real_prompts.judge_quit_reason(ctx, reason)

        def minimise(expect_app=None, expect_title=None):
            self.minimised += 1
            self.min_calls.append((expect_app, expect_title))
            return self.minimise_result

        mods = {
            "server.judge": {"judge": judge, "clear_cache": lambda: None},
            "server.prompts": {"write_roast": write_roast, "talk_back": talk_back, "line": line,
                               "judge_quit_reason": judge_quit_reason, "quit_precheck": real_prompts.quit_precheck,
                               "asked_minutes": real_prompts.asked_minutes},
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
        self.s.sleep = self._sleep

    def _sleep(self, seconds):
        self.slept.append(seconds)
        if self.on_sleep:
            self.on_sleep()
        self.now += seconds

    def _spawn(self, fn):
        if self.threads is not None:     # real threads: the code paths production uses
            th = threading.Thread(target=fn, daemon=True)
            self.threads.append(th)
            th.start()
        elif self.defer:
            self.deferred.append(fn)
        else:
            fn()

    def join(self):
        for th in list(self.threads or ()):
            th.join(5)
            assert not th.is_alive(), "background thread hung"

    def tap(self):
        """A toggle a human could make: past the NFC double-fire debounce."""
        self.run(DEBOUNCE_S + 0.25)
        return self.s.toggle()

    def away(self):
        """The watcher: Inky's own page (or an ignored window) took the foreground."""
        return self.s.on_event({"device": "laptop", "app": "Inky", "title": "", "away": True})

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
    env.run(20)                                  # tick never counts phone slips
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


def test_toggle_from_idle_greets_and_awaiting_cancels(env):
    assert env.s.toggle() == {"focus": "on", "say": "LINE greeting"}
    assert env.s.state()["phase"] == "awaiting_task"
    assert env.tap()["focus"] == "off"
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
        assert ("break_start", {"index": 1, "total": 2, "clean": True}) in e.line_ctx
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
    env.tap()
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


# --- review fixes ---------------------------------------------------------------------
def _to_level_2(env):
    """MrBeast slip (level 1), back on task, Netflix slip (level 2 -> minimise)."""
    env.ev(MRBEAST)
    env.run(config.DEMO.laptop_grace_s + 0.5)
    env.ev(LAPTOP_ON)
    env.ev(NETFLIX)
    env.run(config.DEMO.laptop_grace_s + 0.5)


def test_minimised_window_goes_neutral_and_inky_calms_down(env):
    """Finding 1: a window Inky minimised must not stay the off-task activity forever."""
    env.start()
    env.minimise_result = True
    _to_level_2(env)
    st = env.s.state()
    assert st["level"] == 2 and env.minimised == 1
    assert env.roasts()[-1] == "ROAST Chrome L2"           # the slip's line is still said
    assert st["activity"]["label"] == "neutral" and st["watching"] is False
    focus = env.s.focus_s
    spoken = list(env.spoken)
    env.run(config.DEMO.level3_after_s + 5)
    assert env.s.state()["level"] == 2                     # no escalating a hidden window
    assert env.spoken == spoken and env.minimised == 1     # no roasts, no praise, no second minimise
    assert env.s.focus_s > focus + config.DEMO.level3_after_s   # the focus clock runs again
    env.s.talk("it was a documentary")
    assert env.talk_ctx[-1]["activity"]["title"] == NETFLIX[1]  # talk-back still argues about it
    env.run(config.DEMO.level_reset_s)
    st = env.s.state()
    assert st["level"] == 0 and st["mood"] == "calm"


def test_minimised_window_reopened_is_a_fresh_episode(env):
    env.start()
    env.minimise_result = True
    _to_level_2(env)
    env.ev(NETFLIX)                                        # restored it
    assert env.s.state()["activity"]["label"] == "off_task"
    env.run(config.DEMO.laptop_grace_s + 0.5)
    assert env.s.state()["level"] == 3 and env.minimised == 2


def test_minimise_speaks_a_pending_roast_at_once(env):
    env.start()
    env.minimise_result = True
    env.ev(MRBEAST)
    env.run(config.DEMO.laptop_grace_s + 0.5)
    env.ev(LAPTOP_ON)
    env.defer = True                                       # the level-2 roast isn't written yet
    env.ev(NETFLIX)
    env.run(config.DEMO.laptop_grace_s + 0.5)
    assert env.minimised == 1 and env.roasts()[-1] == "Chrome? Really?"
    env.flush()
    env.run(config.ROAST_WAIT_S + 1)
    assert env.roasts() == ["ROAST Chrome L1", "Chrome? Really?"]   # said once, not twice


def test_away_pauses_the_clock_and_keeps_talk_back_context(env):
    """Finding 1: Inky's own page in front is neutral for clocks, MrBeast stays the topic."""
    env.start()
    env.ev(MRBEAST)
    env.run(2)
    assert env.away() == "neutral"
    st = env.s.state()
    assert st["activity"]["label"] == "neutral" and st["activity"]["title"] == MRBEAST[1]
    env.run(30)
    assert env.roasts() == []
    env.s.talk("it's research")                            # holding Space on Inky's page
    assert env.talk_ctx[-1]["activity"]["title"] == MRBEAST[1]
    assert env.talk_ctx[-1]["activity"]["label"] == "off_task"
    env.ev(MRBEAST)                                        # back to the video: the grace resumes
    env.run(1.5)
    assert env.roasts() == []
    env.run(1)
    assert env.roasts() == ["ROAST Chrome L1"]


def test_away_and_neutral_cancel_a_pending_roast_but_keep_the_slip(env):
    """Finding 3: a slip roast still being written is dropped once you're on a neutral window."""
    for leave in ("away", "neutral"):
        env.s = Session(clock=lambda: env.now, spawn=env._spawn)
        env.s.sleep = env._sleep
        env.spoken.clear()
        env.start()
        env.defer = True
        env.ev(MRBEAST)
        env.run(config.DEMO.laptop_grace_s + 0.25)
        assert env.s.state()["level"] == 1 and env.roasts() == []
        env.away() if leave == "away" else env.ev(SLACK)
        env.run(config.ROAST_WAIT_S + 1)                   # no fallback line either
        env.flush()
        assert env.roasts() == [], leave
        assert env.s.state()["level"] == 1 and env.s.slips == 1


def test_minimise_is_told_which_window_to_hit(env):
    """Finding 2: every minimise call names the offending app and title."""
    t = config.DEMO
    env.start()
    env.ev(MRBEAST)                                        # level 1 -> 2 -> 3 with time (_escalate)
    env.run(t.laptop_grace_s + t.level2_after_s + 0.5)
    assert env.s.state()["level"] == 2 and env.min_calls == [MRBEAST]
    env.run(t.level3_after_s - t.laptop_grace_s - t.level2_after_s)
    assert env.s.state()["level"] == 3 and env.min_calls == [MRBEAST, MRBEAST]
    env.ev(REDDIT)                                         # level 3: a new window goes at once (_apply)
    assert env.min_calls[-1] == REDDIT
    env.ev(LAPTOP_ON)
    env.ev(NETFLIX)                                        # another slip (_laptop_slip)
    env.run(t.laptop_grace_s + 0.5)
    assert env.min_calls[-1] == NETFLIX and NETFLIX in env.min_calls[-2:]


def test_old_minimise_stub_without_arguments_still_works(env, monkeypatch):
    calls = []
    monkeypatch.setattr(sys.modules["watcher.enforce"], "minimise_foreground", lambda: calls.append(1))
    env.start()
    _to_level_2(env)
    assert calls == [1] and env.s.state()["activity"]["label"] == "off_task"   # None = not minimised


def test_level_2_and_3_count_from_the_episode_start(env):
    """Finding 8: both time-based steps are measured from the start of the off-task episode."""
    t = config.DEMO
    env.start()
    env.ev(MRBEAST)
    env.run(3)
    env.ev(REDDIT)                                         # new window: its own grace
    env.run(t.laptop_grace_s + 0.25)
    assert env.s.state()["level"] == 1                     # slipped 7.25 s into the episode
    env.run(t.laptop_grace_s + t.level2_after_s - 7.25 - 0.5)
    assert env.s.state()["level"] == 1
    env.run(1)                                             # episode start + grace + 15 s = 19 s
    assert env.s.state()["level"] == 2
    env.run(t.level3_after_s - (t.laptop_grace_s + t.level2_after_s) - 0.75)
    assert env.s.state()["level"] == 2
    env.run(1)                                             # episode start + 30 s
    assert env.s.state()["level"] == 3


# --- real threads: the paths production takes -----------------------------------------
@pytest.fixture
def tenv(monkeypatch):
    e = Env(monkeypatch, threads=True)
    yield e
    if e.gate is not None:
        e.gate.set()
    e.join()
    config.set_demo(False)


def test_threaded_late_escalation_roast_is_not_spoken_once_back_on_task(tenv):
    """Finding 3: the level-2 roast finishes writing after you're back on task: silence."""
    t = config.DEMO
    tenv.start()
    tenv.ev(MRBEAST)
    tenv.run(t.laptop_grace_s + 0.5)
    tenv.join()
    assert tenv.roasts() == ["ROAST Chrome L1"]
    tenv.gate = threading.Event()                          # the model is slow from now on
    tenv.run(t.level2_after_s)
    assert tenv.s.state()["level"] == 2                    # escalated; its roast is still being written
    tenv.s.last_praise = tenv.now                          # praise rate-limited: nothing else gets said
    tenv.ev(LAPTOP_ON)
    tenv.gate.set()
    tenv.join()
    assert tenv.roasts() == ["ROAST Chrome L1"]
    assert "ROAST Chrome L2" not in tenv.s.state()["last_line"]


def test_threaded_late_slip_roast_is_not_spoken_on_a_neutral_window(tenv):
    tenv.start()
    tenv.gate = threading.Event()
    tenv.ev(MRBEAST)
    tenv.run(config.DEMO.laptop_grace_s + 0.25)
    assert tenv.s.state()["level"] == 1 and tenv.roasts() == []
    tenv.ev(SLACK)
    tenv.gate.set()
    tenv.join()
    tenv.run(config.ROAST_WAIT_S + 1)
    assert tenv.roasts() == []


def test_threaded_minimise_then_inky_page_calms_down(tenv):
    """Finding 1 end to end: minimise -> Inky's page in front -> no roasts, level resets."""
    t = config.DEMO
    tenv.start()
    tenv.minimise_result = True
    _to_level_2(tenv)
    tenv.join()
    assert tenv.roasts() == ["ROAST Chrome L1", "ROAST Chrome L2"]
    tenv.away()
    spoken = list(tenv.spoken)
    tenv.run(t.level3_after_s + 5)
    tenv.join()
    assert tenv.spoken == spoken and tenv.s.state()["level"] == 2
    tenv.run(t.level_reset_s)
    st = tenv.s.state()
    assert st["level"] == 0 and st["mood"] == "calm" and st["activity"]["label"] == "neutral"
    tenv.ev(LAPTOP_ON)
    tenv.join()
    assert tenv.spoken == spoken                           # forced back is not praised


# --- phone --------------------------------------------------------------------------
def test_phone_state_expires_after_the_verdict(env):
    """Finding 4: "Is Closed" never fired: the phone can't hold off_task forever."""
    env.start()
    env.ev(LAPTOP_ON)
    env.s.phone_open("TikTok")
    env.run(config.DEMO.phone_grace_s)
    assert env.s.phone_verdict("TikTok")["say"] == "ROAST TikTok L1"
    env.run(PHONE_STALE_S - 1)
    assert env.s.state()["activity"]["app"] == "TikTok"
    env.run(1.5)
    assert env.s.devs["phone"].activity is None
    assert env.s.state()["activity"]["title"] == LAPTOP_ON[1]
    focus = env.s.focus_s
    env.run(10)
    assert env.s.focus_s == pytest.approx(focus + 10)


def test_phone_without_a_verdict_expires_too(env):
    env.start()
    env.s.phone_open("TikTok")
    env.run(config.DEMO.phone_grace_s + PHONE_STALE_S + 0.5)
    assert env.s.devs["phone"].activity is None and env.roasts() == []


def test_phone_bounce_clears_the_phone_at_once(env):
    env.start()
    env.s.phone_open("TikTok")
    env.s.phone_verdict("TikTok")
    env.s.phone_close("TikTok")
    env.s.phone_open("Instagram")
    v = env.s.phone_verdict("Instagram")
    assert v["action"] == "bounce"
    assert env.s.devs["phone"].activity is None
    assert env.s.phone_verdict("Instagram") == v           # a retried request gets the same answer


def test_phone_is_not_carried_into_a_new_session(env):
    env.s.toggle()
    env.s.phone_open("TikTok")                             # opened while Inky waits for the task
    judged = env.judge_calls
    env.s.talk("Stats assignment, one Pomodoro")
    assert env.s.devs["phone"].activity is None and env.judge_calls == judged
    assert env.s.state()["activity"] is None


def test_phone_verdict_enforces_the_grace(env):
    """Finding 7: an early verdict call waits out the grace, without the lock."""
    env.start()
    env.s.phone_open("TikTok")
    env.now += 1
    held = []
    env.on_sleep = lambda: held.append(env.s.lock.acquire(blocking=False) and (env.s.lock.release() or True))
    v = env.s.phone_verdict("TikTok")
    assert env.slept == [pytest.approx(config.DEMO.phone_grace_s - 1)] and v["say"] == "ROAST TikTok L1"
    assert held == [True]                                  # the lock was free while it slept


def test_phone_closed_during_the_server_side_grace_says_nothing(env):
    env.start()
    env.s.phone_open("TikTok")
    env.on_sleep = lambda: env.s.phone_close("TikTok")
    assert env.s.phone_verdict("TikTok") == {"say": "", "action": "none"}
    assert env.s.state()["level"] == 0


def test_repeated_identical_laptop_event_is_harmless(env):
    """The watcher can re-post the same window after a one-poll gap: no restart, no repeats."""
    env.start()
    env.ev(MRBEAST)
    env.run(2)
    env.ev(MRBEAST)                                        # repeat mid-grace: the grace keeps running
    env.run(2.25)
    assert env.roasts() == ["ROAST Chrome L1"]
    env.ev(MRBEAST)                                        # repeat after the slip: no second roast
    env.run(5)
    assert env.roasts() == ["ROAST Chrome L1"] and env.s.slips == 1 and env.s.state()["level"] == 1
    env.ev(LAPTOP_ON)
    assert env.lines("praise") == ["LINE praise"]
    env.s.last_praise = None                               # rate limit out of the way
    env.ev(LAPTOP_ON)                                      # repeat on task: no second praise
    env.run(1)
    assert env.lines("praise") == ["LINE praise"]


def test_session_started_from_inkys_page_does_not_roast_the_window_behind(env):
    """The task is typed / said on Inky's page: MrBeast behind it isn't judged in front."""
    env.ev(MRBEAST)
    env.away()
    env.start()
    env.run(10)
    assert env.roasts() == [] and env.s.state()["activity"]["label"] == "neutral"
    env.s.talk("it's research")
    assert env.talk_ctx[-1]["activity"]["label"] == "off_task"   # re-judged with the task, for talk-back
    env.ev(MRBEAST)                                              # back on the video
    env.run(config.DEMO.laptop_grace_s + 0.5)
    assert env.roasts() == ["ROAST Chrome L1"]


# --- quitting early: ask for a reason, release or guilt-trip --------------------------------------
REASON_S = session_mod.BARGAIN_REASON_S


def _report(env):
    st = env.s.state()
    assert st["phase"] == "report", st["phase"]
    return st["report"]


def test_demo_close_tap_tap_reports(env):
    """The PLAN's close: tap -> Inky asks why -> tap again (no reason) -> report card."""
    env.start()
    env.run(30)
    assert env.tap() == {"focus": "on", "say": "LINE bargain_ask"}
    left = env.s.state()["pomodoro"]["seconds_left"]
    ask = [c for k, c in env.line_ctx if k == "bargain_ask"][-1]
    assert ask["task"] == "Stats assignment" and ask["minute"] >= 1 and ask["minutes_left"] >= 1
    st = env.s.state()
    assert st["phase"] == "bargain"
    assert st["bargain"] == {"step": "asking", "reason": None, "verdict": None,
                             "seconds_left": int(REASON_S), "judging": False}
    env.run(10)
    assert env.s.state()["pomodoro"]["seconds_left"] == left    # the Pomodoro waits during the bargain
    assert env.s.state()["bargain"]["seconds_left"] == int(REASON_S) - 10
    out = env.s.toggle()                                         # 10 s later: well past the debounce
    assert out == {"focus": "off", "say": "LINE quit_no_reason LINE report"}
    assert env.spoken[-1] == "LINE quit_no_reason LINE report"  # one utterance: nothing gets dropped
    rep = _report(env)
    assert rep["task"] == "Stats assignment" and rep["quit_reason"] is None and rep["quit_verdict"] == "weak"
    assert env.s.state()["last_intent"] == "bargain_quit"
    assert env.s.state()["bargain"] == {"step": "released", "reason": None, "verdict": "weak",
                                        "seconds_left": 0, "judging": False}
    assert env.tap()["focus"] == "on"                            # next tap starts a new session
    assert env.s.state()["phase"] == "awaiting_task" and env.s.state()["report"] is None
    assert env.s.state()["bargain"] is None


def test_toggle_double_fire_is_ignored(env):
    """NFC fires twice; the second tap within 1.5 s does nothing (and doesn't end the bargain)."""
    env.start()
    env.run(5)
    assert env.s.toggle()["say"] == "LINE bargain_ask"
    assert env.s.toggle() == {"focus": "on", "say": ""}
    assert env.s.state()["phase"] == "bargain"
    env.run(DEBOUNCE_S + 0.1)
    assert env.s.toggle() == {"focus": "off", "say": "LINE quit_no_reason LINE report"}


def test_silence_times_out_back_to_focus(env):
    env.start()
    env.tap()
    env.run(REASON_S - 1)
    assert env.s.state()["phase"] == "bargain"
    env.run(1.5)
    st = env.s.state()
    assert st["phase"] == "focus" and st["bargain"] is None
    assert env.spoken[-1] == "LINE bargain_silence"


def test_bargain_window_can_be_set_in_config(env, monkeypatch):
    monkeypatch.setattr(config, "bargain_reason_s", 12, raising=False)
    env.start()
    env.tap()
    assert env.s.state()["bargain"]["seconds_left"] == 12
    env.run(12.25)
    assert env.s.state()["phase"] == "focus"


def test_fair_reason_releases_and_the_report_says_so(env):
    env.start()
    env.run(30)
    env.tap()
    out = env.s.talk("My mum needs me, she's at the hospital")
    assert out["intent"] == "bargain_fair"
    assert out["reply"].endswith("LINE report") and not out["reply"].startswith("LINE")   # the real release line
    assert env.quit_calls == []                                  # a clear-cut reason never waits for the model
    ctx, reason = env.quit_ctx[-1]
    assert ctx["task"] == "Stats assignment" and ctx["minute"] >= 1 and reason.startswith("My mum")
    rep = _report(env)
    assert rep["quit_verdict"] == "fair" and rep["quit_reason"] == "My mum needs me, she's at the hospital"
    st = env.s.state()
    assert st["bargain"]["step"] == "released" and st["bargain"]["verdict"] == "fair"
    assert st["last_intent"] == "bargain_fair"
    assert ("report", rep) in env.line_ctx


@pytest.mark.parametrize("said", ["I finished the assignment", "I've got a headache", "Lecture starts in 10 minutes",
                                  "Dinner's ready"])
def test_other_fair_reasons(env, said):
    env.start()
    env.tap()
    assert env.s.talk(said)["intent"] == "bargain_fair"
    assert _report(env)["quit_verdict"] == "fair"


def test_weak_reason_guilt_trip_then_deal_back_to_focus(normal_env):
    env = normal_env
    env.start("Stats assignment")
    env.ev(("TikTok", ""), device="phone")
    env.run(12 * 60)
    env.tap()
    out = env.s.talk("I'm bored")
    assert out["intent"] == "bargain_weak"
    assert out["reply"].startswith("Bored.") and "stop asking" in out["reply"]     # guilt trip + the offer
    assert "12" in out["reply"] or "13 minutes" in out["reply"] or "Stats" in out["reply"]
    st = env.s.state()
    assert st["phase"] == "bargain"
    assert st["bargain"] == {"step": "guilt", "reason": "I'm bored", "verdict": "weak",
                             "seconds_left": int(REASON_S), "judging": False}
    out = env.s.talk("fine, five")
    assert out == {"heard": "fine, five", "reply": "LINE quit_deal", "intent": "bargain_keep"}
    assert ("quit_deal", {"task": "Stats assignment", "deal_minutes": 5}) in env.line_ctx
    st = env.s.state()
    assert st["phase"] == "focus" and st["bargain"] is None
    assert st["quit_deal"] == {"seconds_left": 300, "free": False}
    env.run(300.25)
    assert "LINE quit_deal_done" in env.spoken                 # "deal kept, tap if you still want out"
    assert env.s.state()["quit_deal"]["free"] is True
    out = env.tap()                                            # no questions this time
    assert out == {"focus": "off", "say": "LINE quit_free LINE report"}
    rep = _report(env)
    assert rep["quit_verdict"] == "deal" and rep["quit_reason"] == "I'm bored"


def test_weak_reason_then_insisting_ends_it_with_the_guilt_line(env):
    env.start()
    env.tap()
    assert env.s.talk("I want to watch Netflix")["intent"] == "bargain_weak"
    out = env.s.talk("I'm still quitting")
    assert out == {"heard": "I'm still quitting", "reply": "LINE quit_final LINE report", "intent": "bargain_quit"}
    assert ("quit_final", {"reason": "I want to watch Netflix"}) in env.line_ctx
    rep = _report(env)
    assert rep["quit_verdict"] == "weak" and rep["quit_reason"] == "I want to watch Netflix"


@pytest.mark.parametrize("said", ["quit anyway", "no", "end it", "nope, bye"])
def test_insist_phrases_after_the_guilt_trip(env, said):
    env.start()
    env.tap()
    env.s.talk("can't be bothered")
    assert env.s.talk(said)["intent"] == "bargain_quit"
    assert _report(env)["quit_verdict"] == "weak"


def test_weak_reason_then_tap_ends_it_with_the_guilt_line(env):
    env.start()
    env.tap()
    env.s.talk("bored")
    env.run(3)
    assert env.s.toggle() == {"focus": "off", "say": "LINE quit_final LINE report"}
    assert _report(env)["quit_reason"] == "bored"


def test_guilt_then_a_real_reason_still_releases(env):
    env.start()
    env.tap()
    env.s.talk("I'm bored")
    out = env.s.talk("actually my sister is calling, she needs help")
    assert out["intent"] == "bargain_fair"
    assert _report(env)["quit_verdict"] == "fair"


def test_guilt_silence_goes_back_to_focus(env):
    env.start()
    env.tap()
    env.s.talk("bored")
    env.run(REASON_S + 0.5)
    assert env.s.state()["phase"] == "focus" and env.spoken[-1] == "LINE bargain_silence"
    assert env.s.state()["quit_deal"] is None                  # silence isn't a deal


@pytest.mark.parametrize("said", ["No, I'll keep going", "I'm not done", "let me finish this", "okay fine",
                                  "Fine. Five more minutes.", "I don't want to quit", "no no, back to work"])
def test_bargain_keep_phrases(env, said):
    env.start()
    env.tap()
    out = env.s.talk(said)
    assert out["intent"] == "bargain_keep" and out["reply"] == "LINE bargain_kept"
    assert env.s.state()["phase"] == "focus" and env.s.state()["bargain"] is None


@pytest.mark.parametrize("said", ["quit", "Stop.", "no, I'm done", "end it", "yes quit", "End session",
                                  "okay, I quit"])
def test_bare_quit_words_end_it_without_a_reason(env, said):
    env.start()
    env.tap()
    out = env.s.talk(said)
    assert out["reply"] == "LINE quit_no_reason LINE report" and out["intent"] == "bargain_quit"
    rep = _report(env)
    assert rep["quit_reason"] is None and rep["quit_verdict"] == "weak"


@pytest.mark.parametrize("said", ["yes", "no", "hmm, maybe", "dunno"])
def test_shrugs_get_the_guilt_trip(env, said):
    env.start()
    env.tap()
    out = env.s.talk(said)
    assert out["intent"] == "bargain_weak" and "stop asking" in out["reply"]
    assert env.s.state()["bargain"]["step"] == "guilt"
    assert env.quit_calls == []


def test_supportive_mode_every_reason_is_fair_and_kind(env):
    env.start()
    env.talk = lambda ctx, said: {"reply": "Gentle mode.", "intent": "rough_day", "deal_minutes": None}
    env.s.talk("rough day")
    env.tap()
    assert [c for k, c in env.line_ctx if k == "bargain_ask"][-1]["supportive"] is True
    out = env.s.talk("I'm bored")
    assert out["intent"] == "bargain_fair" and "Five more" not in out["reply"]
    rep = _report(env)
    assert rep["quit_verdict"] == "fair" and rep["supportive"] is True


def test_supportive_tap_tap_is_fair_too(env):
    env.start()
    env.talk = lambda ctx, said: {"reply": "Gentle mode.", "intent": "rough_day", "deal_minutes": None}
    env.s.talk("rough day")
    env.tap()
    env.tap()
    assert ("quit_no_reason", {"supportive": True}) in env.line_ctx
    assert _report(env)["quit_verdict"] == "fair"


def test_rough_day_reason_is_fair_and_the_report_is_gentle(env):
    env.start()
    env.tap()
    assert env.s.talk("honestly I'm overwhelmed")["intent"] == "bargain_fair"
    assert _report(env)["supportive"] is True


def test_unclear_reason_goes_to_the_model(env):
    import json as _json
    env.quit_model = lambda messages: _json.dumps({"verdict": "fair", "reply": "Go on then. Mind the weights."})
    env.start()
    env.tap()
    out = env.s.talk("I need to go to the gym")
    assert out["intent"] == "bargain_fair" and out["reply"].startswith("Go on then. Mind the weights.")
    call = env.quit_calls[-1]
    assert call["response_format"] == {"type": "json_object"} and call["temperature"] == 0.5
    assert call["timeout"] <= 6 and "I need to go to the gym" in call["messages"][-1]["content"]


def test_model_failure_counts_as_weak_but_gentle(env):
    env.start()
    env.tap()
    out = env.s.talk("I need to go to the gym")               # unclear; the model is down
    assert out["intent"] == "bargain_weak"
    assert any(out["reply"].startswith(u) for u in real_prompts.TEMPLATES["quit_unsure"])
    assert "stop asking" in out["reply"]
    assert env.s.state()["bargain"]["step"] == "guilt"


def test_prompts_module_failure_still_bargains(env):
    env.start()
    env.tap()
    env.broken = True                                          # every prompts call raises
    out = env.s.talk("I need to go to the gym")
    assert out["intent"] == "bargain_weak" and out["reply"] == session_mod.FALLBACK["quit_guilt"]
    env.run(2)
    assert env.s.toggle()["focus"] == "off"                     # and the tap still ends it
    assert _report(env)["quit_verdict"] == "weak"


def test_tap_while_the_reason_is_being_judged_wins(env):
    env.start()
    env.tap()
    env.run(2)

    def tap_now():
        env.now += DEBOUNCE_S + 0.5
        env.during_quit_judge = None
        assert env.s.toggle() == {"focus": "off", "say": "LINE quit_final LINE report"}

    env.during_quit_judge = tap_now
    out = env.s.talk("I need to go to the gym")
    assert out == {"heard": "I need to go to the gym", "reply": "", "intent": None}   # the late verdict is dropped
    rep = _report(env)
    assert rep["quit_reason"] == "I need to go to the gym" and rep["quit_verdict"] == "weak"


def test_judging_shows_in_state_and_holds_the_window(env):
    env.start()
    env.tap()
    seen = {}

    def peek():
        st = env.s.state()
        seen.update(st["bargain"])
        env.run(REASON_S + 1)                                    # a very slow model: the window doesn't close
        seen["phase_after"] = env.s.state()["phase"]

    env.during_quit_judge = peek
    out = env.s.talk("I need to go to the gym")
    assert seen["judging"] is True and seen["reason"] == "I need to go to the gym"
    assert seen["phase_after"] == "bargain" and out["intent"] == "bargain_weak"


def test_saying_i_want_to_stop_opens_the_bargain(env):
    env.start()
    out = env.s.talk("I want to stop")
    assert out == {"heard": "I want to stop", "reply": "LINE bargain_ask", "intent": "bargain_ask"}
    assert env.s.state()["bargain"]["step"] == "asking"
    out = env.s.talk("I'm bored")
    assert out["intent"] == "bargain_weak"


def test_saying_i_want_to_stop_with_a_reason_is_judged_at_once(env):
    env.start()
    out = env.s.talk("I want to stop because my mum is calling")
    assert out["intent"] == "bargain_fair"
    assert _report(env)["quit_reason"] == "I want to stop because my mum is calling"


def test_not_wanting_to_stop_is_just_talk(env):
    env.start()
    out = env.s.talk("I don't want to stop, I'm on a roll")
    assert out["intent"] == "excuse" and env.s.state()["phase"] == "focus"


def test_tapping_mid_deal_warns_once_then_ends(normal_env):
    env = normal_env
    env.start("Stats assignment")
    env.tap()
    env.s.talk("bored")
    env.s.talk("okay")                                         # the deal
    env.run(60)
    assert env.tap() == {"focus": "on", "say": "LINE quit_deal_broken"}
    assert [c for k, c in env.line_ctx if k == "quit_deal_broken"][-1]["deal_left"] == pytest.approx(4, abs=0.1)
    assert env.s.state()["bargain"]["step"] == "guilt"
    out = env.s.talk("okay okay")                                # backs down: the old deal stands, not a new one
    assert out == {"heard": "okay okay", "reply": "LINE bargain_kept", "intent": "bargain_keep"}
    assert 235 <= env.s.state()["quit_deal"]["seconds_left"] <= 240   # not reset to 300
    env.tap()
    assert env.tap() == {"focus": "off", "say": "LINE quit_final LINE report"}
    assert _report(env)["quit_reason"] == "bored"


def test_natural_end_has_no_quit_fields(env):
    env.start()
    env.run(config.DEMO.pomodoro_s + 1)
    rep = _report(env)
    assert rep["quit_reason"] is None and rep["quit_verdict"] is None
    assert env.s.state()["bargain"] is None


def test_bargain_from_a_break_returns_to_the_break(monkeypatch):
    env = Env(monkeypatch)
    try:
        env.start("Stats assignment, two Pomodoros")
        env.run(config.DEMO.pomodoro_s + 1)
        assert env.s.state()["phase"] == "break"
        env.tap()
        assert env.s.talk("no, I'll keep going")["intent"] == "bargain_keep"
        assert env.s.state()["phase"] == "break"
    finally:
        config.set_demo(False)
