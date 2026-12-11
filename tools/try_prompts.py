"""Print Inky's roasts for every off_task seed row, the README talk-back examples, and sample lines.

Run against real Lemonade (default URL) or any OpenAI-compatible server:
    GREMLIN_LEMONADE_URL=http://localhost:13305/api/v1 python -m tools.try_prompts
    python -m tools.try_prompts --levels 1 2 3 --model Qwen3.5-4B-GGUF
Read the output out loud. Lines marked FALLBACK came from the canned pool, not the model.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import config, prompts  # noqa: E402

TALK_CASES = [
    ("It's for research.", {"device": "phone", "app": "TikTok", "title": ""}, 3, None),
    ("Two more minutes.", {"device": "laptop", "app": "Chrome",
                           "title": "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"}, 14,
     {"minute": 9, "clock": "14:02", "minutes": 2}),
    ("I need YouTube for the lecture.", {"device": "laptop", "app": "Chrome",
                                         "title": "Linear regression explained in 10 minutes - YouTube"}, 5, None),
    ("It's for the lecture.", {"device": "laptop", "app": "Chrome",
                               "title": "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"}, 12, None),
    ("Honestly I'm having a rough day.", {"device": "phone", "app": "Instagram", "title": ""}, 8, None),
    ("What time is it?", None, 6, None),
]
EXPECTED = ["excuse", "deal", "allow", "excuse", "rough_day", "chat"]


def _is_fallback(text: str, ctx: dict) -> bool:
    v = prompts._vals(ctx)
    return any(text == t.format(**v) for pool in prompts.ROAST_FALLBACKS.values()
               for t in pool if prompts._fields(t) <= v.keys())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--model", default=None, help="override config.ROAST_MODEL")
    ap.add_argument("--limit", type=int, default=0, help="only the first N off_task rows")
    ap.add_argument("--supportive", action="store_true", help="also print one supportive roast per row")
    a = ap.parse_args()
    if a.model:
        config.ROAST_MODEL = a.model
    print(f"# model {config.ROAST_MODEL} at {config.LEMONADE_URL}\n")

    rows = [json.loads(l) for l in (ROOT / "training" / "seed_examples.jsonl").read_text().splitlines() if l.strip()]
    rows = [r for r in rows if r.get("label") == "off_task"]
    seen = set()
    rows = [r for r in rows if not ((k := (r["task"], r["app"], r["title"])) in seen or seen.add(k))]
    if a.limit:
        rows = rows[: a.limit]

    times = []
    print("## Roasts")
    for r in rows:
        what = r["title"] or f'{r["app"]} ({r["device"]})'
        print(f"\n[{r['task']}] {what}, minute {r['minute']}")
        variants = [(lv, False) for lv in a.levels] + ([(1, True)] if a.supportive else [])
        for lv, sup in variants:
            ctx = {**{k: r[k] for k in ("task", "device", "app", "title", "minute")},
                   "minutes_left": max(0, 25 - r["minute"] % 25), "level": lv, "slips_today": lv,
                   "same_app_slips": lv - 1, "last_excuse": "it's for research" if lv >= 2 else None,
                   "supportive": sup}
            t0 = time.monotonic()
            out = prompts.write_roast(ctx)
            ms = 1000 * (time.monotonic() - t0)
            times.append(ms)
            tag = "supportive" if sup else f"L{lv}"
            flag = "  FALLBACK" if _is_fallback(out, ctx) else ""
            print(f"  {tag:>10} ({ms:4.0f} ms, {len(out.split()):2d} w) {out}{flag}")
    if times:
        times.sort()
        print(f"\nroast median {times[len(times) // 2]:.0f} ms, max {times[-1]:.0f} ms")

    print("\n## Talk-back")
    ok = 0
    for (said, act, minute, last_deal), want in zip(TALK_CASES, EXPECTED):
        ctx = {"task": "Statistics assignment: linear regression", "activity": act, "excuses": [],
               "level": 1, "minute": minute, "minutes_left": 25 - minute, "last_deal": last_deal,
               "supportive": False}
        t0 = time.monotonic()
        out = prompts.talk_back(ctx, said)
        ms = 1000 * (time.monotonic() - t0)
        good = out["intent"] == want
        ok += good
        print(f"  {'OK ' if good else 'BAD'} ({ms:4.0f} ms) {said!r} -> {out}   (want {want})")
    print(f"  {ok}/{len(TALK_CASES)} intents right")

    print("\n## Report card")
    t0 = time.monotonic()
    print(" ", prompts.line("report", {"task": "Statistics assignment", "focus_minutes": 42, "slips": 3,
                                        "worst_app": "TikTok", "best_excuse": "It's for research",
                                        "pomodoros_done": 2}),
          f"({1000 * (time.monotonic() - t0):.0f} ms)")


if __name__ == "__main__":
    main()
