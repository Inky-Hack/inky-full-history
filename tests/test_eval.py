"""Tests for eval/rules.py and the metric math in eval/run_eval.py."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval import run_eval as E  # noqa: E402
from eval.rules import judge_rules  # noqa: E402


def row(label, title="t"):
    return {"task": "stats", "device": "laptop", "app": "Chrome", "title": title, "minute": 3, "label": label}


def res(label, raw=None, source="model", ms=10.0, label2=None):
    return {"label": label, "raw": raw if raw is not None else label, "source": source, "ms": ms,
            "label2": label if label2 is None else label2}


def test_metrics_synthetic():
    rows = [row("on_task"), row("on_task"), row("neutral"), row("off_task"), row("off_task"), row("off_task")]
    results = [
        res("on_task", ms=10),
        res("off_task", ms=20),                       # false accusation
        res("neutral", raw="Neutral.", ms=30),        # right label, invalid raw output
        res("off_task", ms=40),
        res("neutral", ms=50, label2="off_task"),     # missed slip + minute flip
        res("off_task", ms=60),
    ]
    m = E.compute_metrics(rows, results)
    assert m["n"] == 6 and m["correct"] == 4
    assert m["accuracy"] == pytest.approx(100 * 4 / 6)
    assert m["false_accusations_n"] == (1, 3)
    assert m["false_accusations"] == pytest.approx(100 / 3)
    assert m["missed_slips_n"] == (1, 3)
    assert m["valid_output_n"] == (5, 6)
    assert m["minute_invariance_n"] == (5, 6)
    assert m["median_ms"] == pytest.approx(35.0)
    assert E.passes(m, "accuracy", ">=", 90.0) is False
    assert E.passes(m, "median_ms", "<=", 150.0) is True


def test_metrics_valid_output_counts_only_model_calls():
    rows = [row("neutral", ""), row("on_task")]
    results = [res("neutral", raw=None, source="prefilter"), res("on_task")]
    results[0]["raw"] = None
    m = E.compute_metrics(rows, results)
    assert m["valid_output_n"] == (1, 1)
    rules_m = E.compute_metrics(rows, [res("neutral", source="rules"), res("on_task", source="rules")])
    assert rules_m["valid_output"] is None
    assert E.passes(rules_m, "valid_output", ">=", 100.0) is None


def test_metrics_perfect_and_empty_classes():
    rows = [row("on_task"), row("neutral")]
    m = E.compute_metrics(rows, [res("on_task"), res("neutral")])
    assert m["accuracy"] == 100.0 and m["false_accusations"] == 0.0
    assert m["missed_slips"] is None          # no off_task rows -> n/a, not a crash


def test_other_minute_differs():
    for mm in (0, 1, 29, 30, 59, 120):
        assert E.other_minute(mm) != mm and E.other_minute(mm) >= 0


def test_render_marks_mock_and_lists_unrun():
    rows = [row("on_task"), row("off_task")]
    runs = {"rules": [res("on_task", source="rules"), res("on_task", source="rules")]}
    md = E.render(rows, runs, {}, mock=True, prefilter_on=True, not_requested=["prompted", "gremlin"])
    assert "MOCK — not real numbers" in md
    assert "prompted / gremlin: run on the demo laptop: `python eval/run_eval.py`" in md
    assert "Inky" in md
    md2 = E.render(rows, runs, {}, mock=False, prefilter_on=True, not_requested=[])
    assert "MOCK" not in md2


def test_render_rules_vs_model_section():
    rows = [row("on_task", "Linear regression explained - YouTube"), row("off_task", "MrBeast - YouTube")]
    runs = {"rules": [res("off_task", source="rules"), res("off_task", source="rules")],
            "prompted": [res("on_task"), res("off_task")]}
    md = E.render(rows, runs, {}, mock=False, prefilter_on=True, not_requested=["gremlin"])
    assert "Prompted Qwen3.5-4B fixes 1 rules mistakes" in md
    assert "Linear regression explained - YouTube" in md.split("## Rows rules gets wrong")[1]


# --- keyword baseline ---------------------------------------------------------------------

@pytest.mark.parametrize("app,title,device,want", [
    ("Chrome", "Linear regression explained in 10 minutes - YouTube", "laptop", "off_task"),
    ("Chrome", "MrBeast: I Survived 7 Days - YouTube", "laptop", "off_task"),
    ("Chrome", "Moneyball (2011) - Netflix", "laptop", "off_task"),
    ("Steam", "Steam - Store", "laptop", "off_task"),
    ("X", "", "phone", "off_task"),
    ("TikTok", "", "phone", "off_task"),
    ("Chrome", "What's a smell? : r/AskReddit", "laptop", "off_task"),
    ("WhatsApp", "", "phone", "neutral"),
    ("Messages", "", "phone", "neutral"),
    ("Slack", "#team - Slack", "laptop", "neutral"),
    ("Discord", "#memes - Gaming Hub - Discord", "laptop", "neutral"),
    ("Settings", "Wi-Fi - Settings", "laptop", "neutral"),
    ("Finder", "Downloads", "laptop", "neutral"),
    ("Authenticator", "", "phone", "neutral"),
    ("Word", "Thesis_Chapter2_draft.docx - Word", "laptop", "on_task"),
    ("Code", "index.html - personal-website - Visual Studio Code", "laptop", "on_task"),
    ("Chrome", "New Tab", "laptop", "on_task"),
    ("Chrome", "Inbox (34) - Gmail", "laptop", "on_task"),
    ("Xcode", "project", "laptop", "on_task"),          # "X" means the app X only
])
def test_rules(app, title, device, want):
    assert judge_rules("Statistics assignment", device, app, title, 5) == want


def test_rules_minute_invariant():
    assert all(judge_rules("t", "laptop", "Chrome", "a - YouTube", m) == "off_task" for m in range(0, 60, 7))
