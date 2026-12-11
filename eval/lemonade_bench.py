"""Benchmark Gremlin-Judge inside AMD Lemonade on this machine, on every test set we have.

Run from the repo root with Lemonade running and nothing else loaded:

    python eval/lemonade_bench.py                 # all four sets -> eval/lemonade_bench.md
    python eval/lemonade_bench.py --sets heldout  # one set

Every call goes through Inky's own judge code (server/judge.py) to Lemonade's
OpenAI-compatible API, the same path the live app uses. The rule-1 pre-filter is off,
so these are the model's own answers. Keyword rules run on the same rows for comparison.

Sets:
  unseen       eval/sets/unseen_tasks_317.jsonl   14 task domains never seen in training
  adversarial  eval/sets/adversarial_100.jsonl    unseen tasks aimed at the hardest rules
  seeds        training/seed_examples.jsonl       the 43 gold examples (policy check, used in training)
  heldout      training/heldout_eval.jsonl        our 41-row held-out set, never used in training
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval import run_eval as E  # noqa: E402
from server import config  # noqa: E402

SETS = {
    "unseen": ("Unseen tasks", ROOT / "eval" / "sets" / "unseen_tasks_317.jsonl"),
    "adversarial": ("Adversarial", ROOT / "eval" / "sets" / "adversarial_100.jsonl"),
    "seeds": ("Gold seeds", ROOT / "training" / "seed_examples.jsonl"),
    "heldout": ("Held-out", ROOT / "training" / "heldout_eval.jsonl"),
}


def lemonade_info() -> dict:
    import httpx
    base = E.lemonade_url()
    info: dict = {"url": base}
    try:
        si = httpx.get(base + "/system-info", timeout=5).json()
        info["processor"] = si.get("Processor")
        info["memory"] = si.get("Physical Memory")
        info["os"] = si.get("OS Version")
    except Exception as e:  # pragma: no cover - informational only
        info["system_info_error"] = type(e).__name__
    try:
        h = httpx.get(base + "/health", timeout=5).json()
        info["version"] = h.get("version")
        info["loaded"] = [
            {k: m.get(k) for k in ("model_name", "checkpoint", "device", "recipe", "backend_url", "pid")}
            for m in h.get("all_models_loaded", [])
        ]
    except Exception as e:  # pragma: no cover
        info["health_error"] = type(e).__name__
    try:
        out = subprocess.run(["lemonade", "--version"], capture_output=True, text=True, timeout=10)
        info.setdefault("version", (out.stdout or out.stderr).strip() or None)
    except Exception:
        pass
    return info


def backend_pid(info: dict) -> int | None:
    """PID of the llama.cpp server Lemonade started for Gremlin-Judge (from its backend URL)."""
    for m in info.get("loaded", []):
        if "gremlin" in (m.get("model_name") or "") and m.get("pid"):
            return int(m["pid"])
        url = m.get("backend_url") or ""
        if "gremlin" in (m.get("model_name") or "") and ":" in url:
            port = url.rsplit(":", 1)[1].split("/")[0]
            out = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                                 capture_output=True, text=True)
            pids = out.stdout.split()
            return int(pids[0]) if pids else None
    return None


class RssSampler(threading.Thread):
    def __init__(self, pid: int):
        super().__init__(daemon=True)
        self.pid, self.peak_kb, self._stop = pid, 0, threading.Event()

    def run(self):
        while not self._stop.is_set():
            out = subprocess.run(["ps", "-o", "rss=", "-p", str(self.pid)], capture_output=True, text=True)
            if out.stdout.strip():
                self.peak_kb = max(self.peak_kb, int(out.stdout.split()[0]))
            self._stop.wait(0.5)

    def stop(self):
        self._stop.set()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt(v, unit="%"):
    return "n/a" if v is None else (f"{v:.2f}{unit}" if unit == "%" else f"{v:.0f} {unit}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", default=list(SETS), choices=list(SETS))
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--out", default=str(ROOT / "eval" / "lemonade_bench.md"))
    ap.add_argument("--rows-dir", default=str(ROOT / "eval" / "lemonade_runs"))
    args = ap.parse_args(argv)

    url = E.lemonade_url()
    if E.is_mock(url):
        print(f"{url} is the mock Lemonade; this benchmark needs the real one.")
        return 2
    rows_dir = Path(args.rows_dir)
    rows_dir.mkdir(parents=True, exist_ok=True)

    started = _dt.datetime.now().astimezone()
    results: dict[str, dict] = {}
    # Load the model first, so the memory sampler watches the whole run.
    from server import judge as J
    J.judge_detail("gremlin", "warm up", "laptop", "Word", "warmup.docx - Word", 0, use_cache=False,
                   prefilter_on=False, timeout=float(getattr(config, "JUDGE_WARMUP_TIMEOUT", 180.0)))
    info = lemonade_info()
    pid = backend_pid(info)
    sampler = RssSampler(pid) if pid else None
    if sampler:
        sampler.start()
    for key in args.sets:
        name, path = SETS[key]
        rows = E.load_rows(path)
        print(f"[{key}] {len(rows)} rows from {path.relative_to(ROOT)}")
        res, note = E.run_judge("gremlin", rows, prefilter_on=False, timeout=args.timeout)
        if res is None:
            print(f"[{key}] skipped: {note}")
            return 1
        rules, _ = E.run_judge("rules", rows, prefilter_on=True, timeout=args.timeout)
        m = E.compute_metrics(rows, res)
        mr = E.compute_metrics(rows, rules)
        results[key] = {"name": name, "path": str(path.relative_to(ROOT)), "m": m, "rules": mr, "note": note}
        with open(rows_dir / f"{key}.jsonl", "w", encoding="utf-8") as f:
            for r, x in zip(rows, res):
                f.write(json.dumps({**r, "got": x["label"], "got_other_minute": x["label2"],
                                    "raw": x["raw"], "ms": x["ms"]}, ensure_ascii=False) + "\n")
        print(f"[{key}] accuracy {fmt(m['accuracy'])}, missed slips {fmt(m['missed_slips'])}, "
              f"false accusations {fmt(m['false_accusations'])}, median {fmt(m['median_ms'], 'ms')}")
    if sampler:
        sampler.stop()
    peak_mb = (sampler.peak_kb / 1024) if sampler and sampler.peak_kb else None

    gguf = ROOT / "training" / "models" / "gremlin-judge.gguf"
    loaded = info.get("loaded") or [{}]
    lines = [
        "# Gremlin-Judge in AMD Lemonade on our demo laptop",
        "",
        f"Measured {started:%Y-%m-%d %H:%M %Z} with `python eval/lemonade_bench.py`. Every call went through "
        "Inky's own judge code to AMD Lemonade's OpenAI-compatible API on this machine; nothing left the laptop.",
        "",
        "| Setup | |",
        "|---|---|",
        f"| Machine | {info.get('processor') or platform.machine()}, {info.get('memory') or '?'} unified memory, {info.get('os') or platform.platform()} |",
        f"| AMD Lemonade | {info.get('version') or 'version not reported'}, `{url}` |",
        f"| Backend Lemonade chose | `{loaded[0].get('recipe') or '?'}` on `{loaded[0].get('device') or '?'}` |",
        f"| Model | `{config.GREMLIN_JUDGE_MODEL}`, {gguf.stat().st_size / 2**20:.1f} MB GGUF, SHA-256 `{sha256(gguf)[:16]}…` |",
        f"| Peak memory of the model server | {fmt(peak_mb, 'MB')} |",
        "| Pre-filter | off: these are the model's own answers |",
        "",
        "| Set | Rows | Accuracy | False accusations | Missed slips | Valid output | Minute invariance | Median time | Keyword rules, same rows |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key, r in results.items():
        m, mr = r["m"], r["rules"]
        fa, fan = m["false_accusations_n"]
        ms_, msn = m["missed_slips_n"]
        lines.append(
            f"| {r['name']} (`{r['path']}`) | {m['n']} | **{fmt(m['accuracy'])}** ({m['correct']}/{m['n']}) "
            f"| {fmt(m['false_accusations'])} ({fa}/{fan}) | {fmt(m['missed_slips'])} ({ms_}/{msn}) "
            f"| {fmt(m['valid_output'])} | {fmt(m['minute_invariance'])} | {fmt(m['median_ms'], 'ms')} "
            f"| {fmt(mr['accuracy'])}, misses {fmt(mr['missed_slips'])} of slips |")
    lines += [
        "",
        "Per-row answers: `eval/lemonade_runs/<set>.jsonl`. The seeds were part of training, so that row is a "
        "policy check, not a test. The held-out set was never used in training "
        "(see the overlap check in [AGENTS.md](../AGENTS.md)).",
        "",
    ]
    for key, r in results.items():
        if r["note"]:
            lines.append(f"- {r['name']}: {r['note']}")
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {Path(args.out).relative_to(ROOT) if Path(args.out).is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
