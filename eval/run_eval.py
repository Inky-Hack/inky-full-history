"""Score every judge on training/heldout_eval.jsonl (B4) and write eval/results.md.

Run from the repo root:

    python eval/run_eval.py                                   # rules, prompted, gremlin
    python eval/run_eval.py --judges rules                    # keyword baseline only (no Lemonade)
    python eval/run_eval.py --judges prompted --no-prefilter  # pure model numbers
    python eval/run_eval.py --out scratch.md                  # write somewhere else

Metrics are the ones in training/OBJECTIVE.md. A model judge whose model Lemonade
doesn't serve (or Lemonade isn't reachable) is skipped with a note, fast.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import platform
import socket
import statistics
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import config  # noqa: E402
from server import judge as J  # noqa: E402

HELDOUT = ROOT / "training" / "heldout_eval.jsonl"
LABELS = ("on_task", "off_task", "neutral")
ALL_JUDGES = ("rules", "prompted", "gremlin")

# (key, name, comparison, threshold in %, or ms for median_ms)
TARGETS = [
    ("accuracy", "Accuracy", ">=", 90.0),
    ("false_accusations", "False accusations", "<=", 5.0),
    ("missed_slips", "Missed slips", "<=", 15.0),
    ("valid_output", "Valid output", ">=", 100.0),
    ("minute_invariance", "Minute invariance", ">=", 100.0),
    ("median_ms", "Median decision time (ms)", "<=", 150.0),
]

JUDGE_TITLES = {
    "rules": "Keyword rules",
    "prompted": "Prompted Qwen3.5-4B",
    "gremlin": "Gremlin-Judge",
}


# --- Data -----------------------------------------------------------------------------

def load_rows(path: Path = HELDOUT) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def other_minute(m: int) -> int:
    """A different minute for the invariance check."""
    m = int(m)
    return m + 13 if m < 30 else m - 13


# --- Metrics --------------------------------------------------------------------------

def _pct(num: int, den: int) -> float | None:
    return None if den == 0 else 100.0 * num / den


def compute_metrics(rows: list[dict], results: list[dict]) -> dict:
    """rows: held-out rows with "label". results: per row {"label", "label2", "raw", "source", "ms"}.

    - accuracy: share of rows judged right
    - false_accusations: true on_task/neutral judged off_task, as a share of those rows
    - missed_slips: true off_task judged anything else, as a share of off_task rows
    - valid_output: share of real model calls whose raw output is exactly one label
      (None when there were no model calls, e.g. rules)
    - minute_invariance: same label at the row's minute and at another minute
    - median_ms: median wall time of the first pass
    """
    assert len(rows) == len(results)
    n = len(rows)
    correct = sum(r["label"] == x["label"] for r, x in zip(rows, results))
    not_off = [(r, x) for r, x in zip(rows, results) if r["label"] != "off_task"]
    off = [(r, x) for r, x in zip(rows, results) if r["label"] == "off_task"]
    fa = sum(x["label"] == "off_task" for _, x in not_off)
    missed = sum(x["label"] != "off_task" for _, x in off)
    model_calls = [x for x in results if x.get("source") == "model"]
    valid = sum(J.is_valid_output(x.get("raw")) for x in model_calls)
    inv_rows = [x for x in results if x.get("label2") is not None]
    inv = sum(x["label"] == x["label2"] for x in inv_rows)
    ms = [x["ms"] for x in results if x.get("ms") is not None]
    sources: dict[str, int] = {}
    for x in results:
        sources[x.get("source", "?")] = sources.get(x.get("source", "?"), 0) + 1
    return {
        "n": n,
        "correct": correct,
        "accuracy": _pct(correct, n),
        "false_accusations": _pct(fa, len(not_off)),
        "false_accusations_n": (fa, len(not_off)),
        "missed_slips": _pct(missed, len(off)),
        "missed_slips_n": (missed, len(off)),
        "valid_output": _pct(valid, len(model_calls)),
        "valid_output_n": (valid, len(model_calls)),
        "minute_invariance": _pct(inv, len(inv_rows)),
        "minute_invariance_n": (inv, len(inv_rows)),
        "median_ms": statistics.median(ms) if ms else None,
        "sources": sources,
    }


def passes(metrics: dict, key: str, op: str, thr: float) -> bool | None:
    v = metrics.get(key)
    if v is None:
        return None
    return v >= thr - 1e-9 if op == ">=" else v <= thr + 1e-9


# --- Lemonade checks ------------------------------------------------------------------

def lemonade_url() -> str:
    return getattr(config, "LEMONADE_URL", "http://localhost:13305/api/v1").rstrip("/")


def served_models(timeout: float = 3.0) -> tuple[list[str] | None, str]:
    """-> (model ids, "") or (None, reason). Fast: one GET with a short timeout."""
    import httpx
    url = lemonade_url() + "/models"
    try:
        r = httpx.get(url, timeout=timeout)
        r.raise_for_status()
        data = r.json()
        ids = [m.get("id") for m in data.get("data", []) if isinstance(m, dict)]
        return [i for i in ids if i], ""
    except Exception as e:
        return None, f"Lemonade not reachable at {url} ({type(e).__name__})"


def is_mock(url: str) -> bool:
    """True if the URL points at tools/mock_lemonade.py rather than real Lemonade."""
    import httpx
    u = urlparse(url)
    if "mock" in url.lower() or u.port == 13313:
        return True
    try:
        r = httpx.get(f"{u.scheme}://{u.netloc}/openapi.json", timeout=2.0)
        if r.status_code == 200 and r.json().get("info", {}).get("title") == "mock-lemonade":
            return True
    except Exception:
        pass
    return False


def model_for(mode: str) -> str:
    if mode == "gremlin":
        return getattr(config, "GREMLIN_JUDGE_MODEL", "extra.gremlin-judge")
    return getattr(config, "PROMPTED_JUDGE_MODEL", "Qwen3.5-4B-GGUF")


# --- Running a judge ---------------------------------------------------------------------

def run_judge(mode: str, rows: list[dict], *, prefilter_on: bool, timeout: float,
              log=print) -> tuple[list[dict] | None, str]:
    """Run every row (and again at another minute). -> (results, note) or (None, why skipped)."""
    if mode != "rules":
        models, why = served_models()
        if models is None:
            return None, why
        name = model_for(mode)
        if name not in models:
            shown = ", ".join(models[:8]) + (" ..." if len(models) > 8 else "")
            return None, f"model `{name}` is not served by Lemonade (served: {shown or 'none'})"
        log(f"[{mode}] warming up {name} ...")
        w = J.judge_detail(mode, "warm up", "laptop", "Word", "warmup.docx - Word", 0, use_cache=False,
                           prefilter_on=False, timeout=float(getattr(config, "JUDGE_WARMUP_TIMEOUT", 180.0)))
        if w["source"] != "model":
            return None, f"warm-up call to `{name}` failed ({w['source']})"

    J.clear_cache()
    results = []
    for i, r in enumerate(rows):
        a = J.judge_detail(mode, r["task"], r["device"], r["app"], r["title"], r["minute"],
                           use_cache=False, prefilter_on=prefilter_on, timeout=timeout)
        # Minute invariance: same activity, another minute, no cache (the cache ignores the
        # minute, so using it would pass trivially).
        b = J.judge_detail(mode, r["task"], r["device"], r["app"], r["title"], other_minute(r["minute"]),
                           use_cache=False, prefilter_on=prefilter_on, timeout=timeout)
        results.append({"label": a["label"], "raw": a["raw"], "source": a["source"], "ms": a["ms"],
                        "label2": b["label"], "source2": b["source"]})
        if mode != "rules" and i == 2 and all(x["source"] in ("error", "timeout") for x in results):
            return None, "first 3 calls all failed (error/timeout); aborted"
    J.clear_cache()
    failed = sum(x["source"] in ("error", "timeout") or x["source2"] in ("error", "timeout") for x in results)
    note = f"{failed} row(s) hit an error/timeout and were counted as neutral" if failed else ""
    return results, note


# --- Report ---------------------------------------------------------------------------------

def _fmt(v, unit="%"):
    if v is None:
        return "n/a"
    if unit == "ms":
        return f"{v:.2f}" if v < 10 else f"{v:.0f}"
    return f"{v:.1f}%"


def _row_md(r: dict, got: str | None = None) -> str:
    title = r["title"].replace("|", "\\|") if r["title"] else "_(empty)_"
    cells = [r["task"], r["device"], r["app"], title, f"`{r['label']}`"]
    if got is not None:
        cells.append(f"`{got}`")
    return "| " + " | ".join(c.replace("\n", " ") for c in cells) + " |"


def render(rows, runs: dict, skipped: dict, *, mock: bool, prefilter_on: bool, not_requested: list[str],
           warnings: dict | None = None) -> str:
    now = _dt.datetime.now().astimezone()
    out = []
    head = "# Inky judge: held-out results"
    if mock:
        head += " (MOCK — not real numbers)"
    out.append(head)
    out.append("")
    if mock:
        out.append("> **MOCK — not real numbers.** Model judges here were answered by `tools/mock_lemonade.py`, "
                   "a keyword fake. This only proves the pipeline runs.")
        out.append("")
    out.append(f"- Measured on: `{socket.gethostname()}` ({platform.system()} {platform.release()}, "
               f"Python {platform.python_version()})")
    out.append(f"- When: {now:%Y-%m-%d %H:%M %Z}")
    out.append(f"- Lemonade URL: `{lemonade_url()}`" + (" (mock)" if mock else ""))
    out.append(f"- Data: `training/heldout_eval.jsonl`, {len(rows)} rows "
               f"({sum(r['label'] == 'on_task' for r in rows)} on_task, "
               f"{sum(r['label'] == 'off_task' for r in rows)} off_task, "
               f"{sum(r['label'] == 'neutral' for r in rows)} neutral)")
    for j in runs:
        if j != "rules":
            out.append(f"- {JUDGE_TITLES.get(j, j)} model: `{model_for(j)}`")
    out.append(f"- Model judges: empty cache, no cache during the run, rule-1 pre-filter "
               f"{'on (as live)' if prefilter_on else 'off (pure model)'}")
    out.append("")

    judges = list(runs)
    mets = {j: compute_metrics(rows, runs[j]) for j in judges}

    if judges:
        out.append("## Table")
        out.append("")
        out.append("| Judge | Accuracy | False accusations | Missed slips | Valid output | Minute invariance | Median ms |")
        out.append("|---|---|---|---|---|---|---|")
        for j in judges:
            m = mets[j]
            out.append(f"| {JUDGE_TITLES.get(j, j)} | {_fmt(m['accuracy'])} ({m['correct']}/{m['n']}) "
                       f"| {_fmt(m['false_accusations'])} ({m['false_accusations_n'][0]}/{m['false_accusations_n'][1]}) "
                       f"| {_fmt(m['missed_slips'])} ({m['missed_slips_n'][0]}/{m['missed_slips_n'][1]}) "
                       f"| {_fmt(m['valid_output']) if m['valid_output'] is not None else 'n/a (no model)'} "
                       f"| {_fmt(m['minute_invariance'])} | {_fmt(m['median_ms'], 'ms')} |")
        out.append("")
        if "rules" in judges:
            out.append("Keyword rules run in pure Python, so its time is not comparable to a model call "
                       "and its valid output is n/a.")
            out.append("")

        out.append("## Targets (training/OBJECTIVE.md)")
        out.append("")
        out.append("| Metric | Target | " + " | ".join(JUDGE_TITLES.get(j, j) for j in judges) + " |")
        out.append("|---|---|" + "---|" * len(judges))
        for key, name, op, thr in TARGETS:
            tgt = "100%" if (op == ">=" and thr == 100.0) else \
                f"{'≥' if op == '>=' else '≤'} {thr:g}{' ms' if key == 'median_ms' else '%'}"
            cells = []
            for j in judges:
                p = passes(mets[j], key, op, thr)
                if j == "rules" and key in ("valid_output", "median_ms"):
                    cells.append("n/a")
                elif p is None:
                    cells.append("n/a")
                else:
                    cells.append("pass" if p else "**fail**")
            out.append(f"| {name} | {tgt} | " + " | ".join(cells) + " |")
        out.append(f"| Size | ≤ ~1B params, ≤ 1 GB | " + " | ".join("see model card" if j == "gremlin" else "n/a" for j in judges) + " |")
        out.append("")

        notes = []
        for j in judges:
            m = mets[j]
            src = ", ".join(f"{k}: {v}" for k, v in sorted(m["sources"].items()))
            w = (warnings or {}).get(j)
            notes.append(f"- {JUDGE_TITLES.get(j, j)}: answered by {src}" + (f". **Warning: {w}.**" if w else ""))
        out.append("Where each first-pass answer came from:")
        out.append("")
        out += notes
        out.append("")

        out.append("## Rows each judge got wrong")
        out.append("")
        for j in judges:
            wrong = [(r, x) for r, x in zip(rows, runs[j]) if r["label"] != x["label"]]
            out.append(f"### {JUDGE_TITLES.get(j, j)} ({len(wrong)} wrong)")
            out.append("")
            if wrong:
                out.append("| Task | Device | App | Title | Truth | Got |")
                out.append("|---|---|---|---|---|---|")
                out += [_row_md(r, x["label"]) for r, x in wrong]
            else:
                out.append("None.")
            out.append("")

    model_judges = [j for j in judges if j != "rules"]
    out.append("## Rows rules gets wrong that the model gets right")
    out.append("")
    if "rules" in judges and model_judges:
        for j in model_judges:
            rows_ = [(r, runs["rules"][i]["label"]) for i, r in enumerate(rows)
                     if runs["rules"][i]["label"] != r["label"] and runs[j][i]["label"] == r["label"]]
            out.append(f"### {JUDGE_TITLES.get(j, j)} fixes {len(rows_)} rules mistakes")
            out.append("")
            if rows_:
                out.append("| Task | Device | App | Title | Truth | Rules said |")
                out.append("|---|---|---|---|---|---|")
                out += [_row_md(r, got) for r, got in rows_]
            out.append("")
            back = [(r, runs[j][i]["label"]) for i, r in enumerate(rows)
                    if runs[j][i]["label"] != r["label"] and runs["rules"][i]["label"] == r["label"]]
            out.append(f"And the other way round: {len(back)} row(s) rules gets right that "
                       f"{JUDGE_TITLES.get(j, j)} gets wrong.")
            out.append("")
    else:
        out.append("_Needs the rules run and at least one model judge. Run on the demo laptop: "
                   "`python eval/run_eval.py`._")
        out.append("")

    if skipped or not_requested:
        out.append("## Not measured here")
        out.append("")
        for j, why in skipped.items():
            out.append(f"- {JUDGE_TITLES.get(j, j)} (`{j}`): skipped, {why}.")
        if not_requested:
            names = " / ".join(not_requested)
            out.append(f"- {names}: run on the demo laptop: `python eval/run_eval.py`")
        out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Score Inky's judges on the held-out set.")
    ap.add_argument("--judges", default=",".join(ALL_JUDGES), help="comma list of rules,prompted,gremlin")
    ap.add_argument("--out", default=str(ROOT / "eval" / "results.md"), help="markdown file to write")
    ap.add_argument("--no-prefilter", action="store_true", help="model judges without the rule-1 pre-filter")
    ap.add_argument("--timeout", type=float, default=30.0, help="seconds per model call (after warm-up)")
    ap.add_argument("--mock", action="store_true", help="force the MOCK label on the report")
    args = ap.parse_args(argv)

    want = [j.strip().lower() for j in args.judges.split(",") if j.strip()]
    bad = [j for j in want if j not in ALL_JUDGES]
    if bad:
        ap.error(f"unknown judge(s): {', '.join(bad)}")
    rows = load_rows()
    prefilter_on = not args.no_prefilter
    model_wanted = any(j != "rules" for j in want)
    mock = args.mock or (model_wanted and is_mock(lemonade_url()))

    runs, skipped, warnings = {}, {}, {}
    for j in want:
        t0 = time.perf_counter()
        res, note = run_judge(j, rows, prefilter_on=prefilter_on, timeout=args.timeout)
        if res is None:
            skipped[j] = note
            print(f"[{j}] skipped: {note}")
            continue
        runs[j] = res
        print(f"[{j}] {len(rows)} rows in {time.perf_counter() - t0:.1f} s" + (f" ({note})" if note else ""))
        if note:
            warnings[j] = note

    not_requested = [j for j in ALL_JUDGES if j not in want and j != "rules"]
    md = render(rows, runs, skipped, mock=mock, prefilter_on=prefilter_on, not_requested=not_requested,
                warnings=warnings)

    # Print the table part to the terminal.
    print()
    for line in md.splitlines():
        if line.startswith("## Targets"):
            break
        print(line)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md + "\n", encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
