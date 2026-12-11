"""Record finished ElevenLabs generations and download their audio into assets/voice/posh_josh/.

Called by whoever runs the generation (see generate.md), once per finished chunk:

    python tools/voice_library/record.py tools/voice_library/generated/batch01.jsonl \
        --id roast_mrbeast_l12_01 --gen 8uQGZhrwZ4NvFMAUebdk --session cmxyBV7bsSKy6NUl6nvQ \
        --status completed --credits 28 --url 'https://elevenlabsusercontent.com/...content.mp3?...' \
        [--id ... --gen ... (repeat the group)]

Each group appends one JSON line to the batch log (the permanent record of what was generated
and what it cost) and, for completed ones, downloads the mp3 to assets/voice/posh_josh/<id>.mp3 and
checks it with afinfo. A failed generation is logged with --status failed and is never retried here.
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIO = ROOT / "assets" / "voice" / "posh_josh"
LINES = Path(__file__).resolve().parent / "lines.json"


def afinfo_duration(path: Path) -> float | None:
    """Duration in seconds from macOS afinfo, or None if the file doesn't decode."""
    try:
        out = subprocess.run(["afinfo", str(path)], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in out.splitlines():
        if "estimated duration" in line:
            try:
                return float(line.split(":")[1].split()[0])
            except (IndexError, ValueError):
                return None
    return None


def _ssl_context() -> ssl.SSLContext:
    """The venv's Python may ship without CA roots (CERTIFICATE_VERIFY_FAILED); use the system's."""
    cafile = os.environ.get("SSL_CERT_FILE") or ("/etc/ssl/cert.pem" if os.path.exists("/etc/ssl/cert.pem") else None)
    return ssl.create_default_context(cafile=cafile)


def download(url: str, dest: Path) -> tuple[bool, str]:
    tmp = dest.with_suffix(".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "inky-voice-library"})
        with urllib.request.urlopen(req, timeout=60, context=_ssl_context()) as r, open(tmp, "wb") as f:
            f.write(r.read())
    except Exception as e:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        return False, f"download failed: {e}"
    dur = afinfo_duration(tmp)
    if dur is None or not (0.3 <= dur <= 25.0):
        tmp.unlink(missing_ok=True)
        return False, f"bad audio (duration {dur})"
    tmp.replace(dest)
    return True, f"{dur:.2f}s"


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    log = Path(argv[0])
    groups: list[list[str]] = []
    for a in argv[1:]:
        if a == "--id":
            groups.append([])
        if not groups:
            print("arguments must start with --id", file=sys.stderr)
            return 2
        groups[-1].append(a)
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--gen", default="")
    ap.add_argument("--session", default="")
    ap.add_argument("--status", default="completed")
    ap.add_argument("--credits", type=float, default=None)
    ap.add_argument("--url", default="")
    known = {x["id"]: x for x in json.loads(LINES.read_text(encoding="utf-8"))}
    AUDIO.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    bad = 0
    for g in groups:
        a = ap.parse_args(g)
        if a.id not in known:
            print(f"UNKNOWN id {a.id}", file=sys.stderr)
            bad += 1
            continue
        rec = {"id": a.id, "generation_id": a.gen, "session_id": a.session, "status": a.status,
               "credits": a.credits, "prompt": known[a.id]["prompt"], "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if a.status == "completed" and a.url:
            ok, msg = download(a.url, AUDIO / f"{a.id}.mp3")
            rec["download"] = msg
            if not ok:
                bad += 1
        print(f"{a.id}: {a.status} {rec.get('download', '')}")
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
