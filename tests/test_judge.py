"""Tests for server/judge.py (B2, B5). No Lemonade needed: lemonade.chat is faked."""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import config, judge as J, lemonade  # noqa: E402

YT_ON = ("Statistics assignment: linear regression", "laptop", "Chrome",
         "Linear regression explained in 10 minutes - YouTube")
YT_OFF = ("Statistics assignment: linear regression", "laptop", "Chrome",
          "MrBeast: I Survived 7 Days In An Abandoned City - YouTube")


@pytest.fixture(autouse=True)
def _clean():
    J.clear_cache()
    yield
    J.clear_cache()


class FakeChat:
    def __init__(self, reply="on_task", delay=0.0, exc=None):
        self.reply, self.delay, self.exc = reply, delay, exc
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, model, messages, **kw):
        with self.lock:
            self.calls.append({"model": model, "messages": messages, "kw": kw})
        if self.delay:
            time.sleep(self.delay)
        if self.exc:
            raise self.exc
        return self.reply(messages) if callable(self.reply) else self.reply


@pytest.fixture
def fake(monkeypatch):
    f = FakeChat()
    monkeypatch.setattr(lemonade, "chat", f)
    return f


# --- parsing -------------------------------------------------------------------------

@pytest.mark.parametrize("raw,want", [
    ("on_task", "on_task"), ("off_task", "off_task"), ("neutral", "neutral"),
    ("  On_Task\n", "on_task"), ("OFF_TASK.", "off_task"), ("Neutral.", "neutral"),
    ("on task", "on_task"), ("on-task", "on_task"), ("ontask", "on_task"),
    ("off task", "off_task"), ("Off-Task", "off_task"), ("offtask", "off_task"),
    ("<think>\n\n</think>\n\noff_task", "off_task"),
    ("Label: off_task", "off_task"),
    ("off_task, maybe neutral", "off_task"),
    ("", "neutral"), ("   ", "neutral"), ("I can't tell", "neutral"), ("on", "neutral"),
    ("task", "neutral"), (None, "neutral"), (42, "neutral"), ("contask", "neutral"),
])
def test_parse_label(raw, want):
    assert J.parse_label(raw) == want


def test_valid_output_is_strict():
    assert J.is_valid_output("on_task")
    assert J.is_valid_output("neutral\n")
    assert not J.is_valid_output("on task")
    assert not J.is_valid_output("off_task.")
    assert not J.is_valid_output("Off_task")
    assert not J.is_valid_output(None)


# --- prompted mode -----------------------------------------------------------------------

def test_prompted_call_shape(fake):
    fake.reply = "off_task"
    assert J.judge_with("prompted", *YT_OFF, 12) == "off_task"
    call = fake.calls[0]
    assert call["model"] == config.PROMPTED_JUDGE_MODEL
    assert call["kw"] == {"temperature": 0, "max_tokens": 4}
    sys_msg, user = call["messages"]
    assert sys_msg["role"] == "system" and user["role"] == "user"
    assert json.loads(user["content"]) == {"task": YT_OFF[0], "device": "laptop", "app": "Chrome",
                                           "title": YT_OFF[3], "minute": 12}
    assert list(json.loads(user["content"])) == ["task", "device", "app", "title", "minute"]


def test_judge_uses_config_mode(fake, monkeypatch):
    monkeypatch.setattr(config, "JUDGE", "rules")
    assert J.judge(*YT_ON, 5) == "off_task"      # rules can't tell the YouTube pair apart
    assert fake.calls == []
    monkeypatch.setattr(config, "JUDGE", "prompted")
    fake.reply = "on_task"
    assert J.judge(*YT_ON, 5) == "on_task"
    assert len(fake.calls) == 1


def test_system_prompt_has_policy_and_fewshot():
    p = J.build_system_prompt()
    for n in range(1, 10):
        assert f"\n{n}. " in p
    assert "Relevance beats platform" in p and "Productive procrastination is off task" in p
    rows = J.fewshot_rows()
    assert len(rows) == 12
    assert sorted(r["label"] for r in rows).count("on_task") == 4
    assert [r["label"] for r in rows].count("off_task") == 4
    assert [r["label"] for r in rows].count("neutral") == 4
    titles = {r["title"] for r in rows}
    assert YT_ON[3] in titles and YT_OFF[3] in titles            # the YouTube pair
    assert any(r["device"] == "phone" for r in rows)             # a phone row
    seed = [json.loads(l) for l in open(ROOT / "training/seed_examples.jsonl") if l.strip()]
    for r in rows:
        assert r in seed
        assert J.input_json(r["task"], r["device"], r["app"], r["title"], r["minute"]) in p


def test_prompt_contains_no_heldout_rows():
    p = J.build_system_prompt()
    held = [json.loads(l) for l in open(ROOT / "training/heldout_eval.jsonl") if l.strip()]
    assert held
    for r in held:
        if r["title"]:
            assert r["title"] not in p, r
        assert J.input_json(r["task"], r["device"], r["app"], r["title"], r["minute"]) not in p
        assert f'{{"task": {json.dumps(r["task"])}, "device": "{r["device"]}", "app": {json.dumps(r["app"])}' not in p


# --- cache ------------------------------------------------------------------------------

def test_cache_ignores_minute(fake):
    fake.reply = "off_task"
    assert J.judge_with("prompted", *YT_OFF, 2) == "off_task"
    assert J.judge_with("prompted", *YT_OFF, 24) == "off_task"
    assert len(fake.calls) == 1
    d = J.judge_detail("prompted", *YT_OFF, 40)
    assert d["source"] == "cache" and d["label"] == "off_task"


def test_cache_key_has_mode_task_and_title(fake):
    fake.reply = "on_task"
    J.judge_with("prompted", *YT_ON, 1)
    J.judge_with("gremlin", *YT_ON, 1)
    J.judge_with("prompted", "Write my thesis", *YT_ON[1:], 1)
    J.judge_with("prompted", *YT_OFF, 1)
    assert len(fake.calls) == 4


def test_clear_cache_and_use_cache_false(fake):
    J.judge_with("prompted", *YT_ON, 1)
    J.clear_cache()
    J.judge_with("prompted", *YT_ON, 1)
    J.judge_with("prompted", *YT_ON, 1, use_cache=False)
    assert len(fake.calls) == 3


def test_cache_is_bounded(fake, monkeypatch):
    monkeypatch.setattr(config, "JUDGE_CACHE_SIZE", 5, raising=False)
    for i in range(20):
        J.judge_with("prompted", "task", "laptop", "Chrome", f"page {i} - Site", 1)
    assert J.cache_size() == 5


# --- never raises ------------------------------------------------------------------------

def test_never_raises_when_lemonade_throws(fake):
    import httpx
    fake.exc = httpx.ConnectError("refused")
    assert J.judge_with("prompted", *YT_OFF, 3) == "neutral"
    d = J.judge_detail("prompted", *YT_OFF, 3)
    assert d["source"] == "error" and d["label"] == "neutral"
    assert len(fake.calls) == 2          # failures are not cached
    fake.exc = None
    fake.reply = "off_task"
    assert J.judge_with("prompted", *YT_OFF, 3) == "off_task"


def test_slow_model_times_out_to_neutral(fake):
    fake.delay = 0.5
    fake.reply = "off_task"
    t0 = time.perf_counter()
    d = J.judge_detail("prompted", *YT_OFF, 3, timeout=0.05)
    assert d["label"] == "neutral" and d["source"] == "timeout"
    assert time.perf_counter() - t0 < 0.4
    time.sleep(0.6)                       # the late answer lands in the cache
    assert J.judge_detail("prompted", *YT_OFF, 9)["source"] == "cache"


def test_garbage_and_odd_inputs(fake):
    fake.reply = "I think it is fine!"
    assert J.judge_with("prompted", *YT_ON, 1) == "neutral"
    fake.reply = "on_task"
    assert J.judge_with("prompted", None, None, None, "Some page - Site", "not a number") in J.LABELS
    assert J.judge_with("nonsense-mode", *YT_ON, 1) in J.LABELS


def test_thread_safe(fake):
    fake.delay = 0.01
    fake.reply = lambda msgs: "off_task" if "MrBeast" in msgs[-1]["content"] else "on_task"
    out, errs = [], []

    def worker(i):
        try:
            row = YT_OFF if i % 2 else YT_ON
            out.append((i % 2, J.judge_with("prompted", row[0], row[1], row[2], row[3] + str(i % 7), i)))
        except BaseException as e:   # pragma: no cover
            errs.append(e)

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(60)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs and len(out) == 60
    assert all(lbl == ("off_task" if odd else "on_task") for odd, lbl in out)


def test_warmup_never_raises(fake):
    fake.exc = RuntimeError("boom")
    th = J.warmup("prompted")
    th.join(2)
    assert not th.is_alive()
    assert J.warmup("rules") is not None


# --- pre-filter ---------------------------------------------------------------------------

@pytest.mark.parametrize("title", ["New Tab", "", "  ", "Loading…", "Loading...", "Untitled", "untitled document"])
def test_prefilter_neutral_without_model(fake, title):
    fake.reply = "off_task"
    d = J.judge_detail("prompted", "stats hw", "laptop", "Chrome", title, 4)
    assert d["label"] == "neutral" and d["source"] == "prefilter"
    assert fake.calls == []


def test_prefilter_leaves_phone_and_real_titles_alone(fake):
    fake.reply = "off_task"
    assert J.judge_with("prompted", "stats hw", "phone", "TikTok", "", 4) == "off_task"
    assert J.judge_with("prompted", "stats hw", "laptop", "Chrome", "New Tab Tips - YouTube", 4) == "off_task"
    assert len(fake.calls) == 2


def test_prefilter_can_be_switched_off(fake, monkeypatch):
    monkeypatch.setattr(config, "JUDGE_PREFILTER", False, raising=False)
    fake.reply = "off_task"
    assert J.judge_with("prompted", "stats hw", "laptop", "Chrome", "New Tab", 4) == "off_task"


# --- rules mode -------------------------------------------------------------------------------

def test_rules_mode(fake):
    assert J.judge_with("rules", *YT_OFF, 1) == "off_task"
    assert J.judge_with("rules", "stats", "phone", "WhatsApp", "", 1) == "neutral"
    assert J.judge_with("rules", "stats", "laptop", "Word", "hw.docx - Word", 1) == "on_task"
    assert fake.calls == []


# --- gremlin mode ---------------------------------------------------------------------------

def test_gremlin_template_no_system(fake, monkeypatch):
    monkeypatch.setattr(config, "GREMLIN_JUDGE_MODEL", "extra.gremlin-judge-q4")
    monkeypatch.setattr(config, "GREMLIN_JUDGE_SYSTEM", "")
    monkeypatch.setattr(config, "GREMLIN_JUDGE_TEMPLATE", "Classify:\n{input}\nLabel:")
    fake.reply = "off_task"
    assert J.judge_with("gremlin", *YT_OFF, 12) == "off_task"
    call = fake.calls[0]
    assert call["model"] == "extra.gremlin-judge-q4"
    assert call["kw"]["temperature"] == 0
    assert len(call["messages"]) == 1 and call["messages"][0]["role"] == "user"
    want = "Classify:\n" + J.input_json(*YT_OFF, 12) + "\nLabel:"
    assert call["messages"][0]["content"] == want


def test_gremlin_template_with_system_and_braces(fake, monkeypatch):
    monkeypatch.setattr(config, "GREMLIN_JUDGE_SYSTEM", "You label activities.")
    monkeypatch.setattr(config, "GREMLIN_JUDGE_TEMPLATE", '{"example": 1} input={input}')
    fake.reply = "on_task"
    assert J.judge_with("gremlin", *YT_ON, 5) == "on_task"
    sys_msg, user = fake.calls[0]["messages"]
    assert sys_msg == {"role": "system", "content": "You label activities."}
    assert user["content"] == '{"example": 1} input=' + J.input_json(*YT_ON, 5)


def test_gremlin_default_template_is_plain_json(fake, monkeypatch):
    monkeypatch.setattr(config, "GREMLIN_JUDGE_SYSTEM", "")
    monkeypatch.setattr(config, "GREMLIN_JUDGE_TEMPLATE", "{input}")
    J.judge_with("gremlin", *YT_ON, 5)
    assert fake.calls[0]["messages"] == [{"role": "user", "content": J.input_json(*YT_ON, 5)}]
