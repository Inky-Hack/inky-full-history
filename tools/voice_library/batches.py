"""Split lines.json into generation batches, demo-critical lines first, skipping clips already on disk.

    python tools/voice_library/batches.py OUT_DIR [--size 80]

Writes OUT_DIR/batchNN.json (a list of {id, prompt}) and prints the character count of each.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIO = HERE.parents[1] / "assets" / "voice" / "posh_josh"

FIRST = ("title", "greeting", "count", "task_ack", "bargain_ask", "bargain_kept", "quit_final", "quit_no_reason",
         "report_intro", "report_verdict", "report_signoff", "report_worst", "quit_guilt", "quit_offer",
         "talk_excuse")


def priority(x: dict) -> tuple:
    if x.get("title"):
        return (0, 0)
    if x.get("app") == "tiktok" and x.get("minute"):
        return (0, 1)
    if x["kind"] == "report_minutes" and x.get("n", 999) <= 10:
        return (0, 2)
    if x["kind"] == "report_slips" and x.get("n", 99) <= 5:
        return (0, 2)
    if x["kind"] in FIRST:
        return (1, FIRST.index(x["kind"]))
    return (2, 0)


def main(argv: list[str]) -> None:
    out = Path(argv[0])
    size = int(argv[argv.index("--size") + 1]) if "--size" in argv else 80
    lines = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
    todo = [x for x in lines if not (AUDIO / f"{x['id']}.mp3").exists()]
    todo.sort(key=priority)
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    for i in range(0, len(todo), size):
        chunk = [{"id": x["id"], "prompt": x["prompt"]} for x in todo[i:i + size]]
        n = i // size + 1
        (out / f"batch{n:02d}.json").write_text(json.dumps(chunk, indent=1, ensure_ascii=False), encoding="utf-8")
        chars = sum(len(x["prompt"]) for x in chunk)
        total += chars
        print(f"batch{n:02d}: {len(chunk)} clips, {chars} chars (~{chars / 2:.0f} credits)")
    print(f"total {len(todo)} clips, {total} chars (~{total / 2:.0f} credits)")


if __name__ == "__main__":
    main(sys.argv[1:])
