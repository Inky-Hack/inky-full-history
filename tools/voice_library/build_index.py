"""Build the voice library's index and its listening page from lines.json plus the mp3s on disk.

    python tools/voice_library/build_index.py            # assets/voice/posh_josh/index.json + docs/voice-library.html
    python tools/voice_library/build_index.py --lines L --audio DIR --index OUT.json --html OUT.html

index.json lists only the clips whose mp3 exists (with its duration from macOS `afinfo`), plus the ids
still missing. The page groups every line by occasion, with a player for each recorded clip, its subtitle
and its tagged prompt; lines without an mp3 yet are shown greyed out. Safe to run while generation is
still going: it only reads. Stdlib only.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LINES = Path(__file__).resolve().parent / "lines.json"
AUDIO = ROOT / "assets" / "voice" / "posh_josh"
HTML = ROOT / "docs" / "voice-library.html"
VOICE = {"name": "Posh Josh", "voice_id": "NXaTw4ifg0LAguvKuIwZ", "model": "eleven_v4"}
KEYS = ("level", "app", "device", "title", "task", "sub", "minute", "n")

# Occasions in the order a session meets them, with what each is for.
OCCASIONS: "OrderedDict[str, str]" = OrderedDict([
    ("greeting", "Session start: the first tap"),
    ("ask_task", "Didn't catch the task"),
    ("cancelled", "Tapped again before giving a task"),
    ("count", "How many Pomodoros, said before the acknowledgement"),
    ("task_ack", "Task heard: off you go (per task type)"),
    ("checkin", "A quiet check-in during focus"),
    ("praise", "Back on task after a slip"),
    ("praise_supportive", "Back on task, gentle mode"),
    ("roast", "A slip: by title, app, phone minute, task, device and level"),
    ("roast_supportive", "A slip, gentle mode"),
    ("roast_quick", "The instant line when a roast isn't ready yet"),
    ("talk_excuse", "Push to talk: an excuse (research, one more, bored...)"),
    ("talk_allow", "Push to talk: a fair reason, allowed"),
    ("talk_chat", "Push to talk: anything else"),
    ("talk_rough", "Push to talk: a rough day (gentle mode on)"),
    ("talk_supportive_no", "Push to talk, gentle mode: not now"),
    ("deal", "Push to talk: a deal for N more minutes"),
    ("deal_capped", "A deal for more than five minutes"),
    ("deal_again", "A second deal asked for"),
    ("deal_refused", "One deal per Pomodoro"),
    ("deal_over", "The deal's minutes are up"),
    ("didnt_catch", "Push to talk: nothing heard"),
    ("hiccup", "Something went wrong on Inky's side"),
    ("pomodoro_done", "Pomodoro finished"),
    ("break_start", "Break starts (a clean Pomodoro gets its own)"),
    ("break_nearly_over", "One minute left on the break"),
    ("break_over", "Break over"),
    ("break_overrun", "Still on the break, minutes later"),
    ("bargain_ask", "Quitting early: give me one good reason"),
    ("bargain_ask_supportive", "Quitting early, gentle mode"),
    ("bargain_kept", "Changed their mind: back to work"),
    ("bargain_silence", "No answer: keep going"),
    ("bargain_silence_supportive", "No answer, gentle mode"),
    ("quit_fair", "A fair reason: let them go (people, ill, done, commitment, food, rough)"),
    ("quit_guilt", "A weak reason: the guilt trip"),
    ("quit_shrug", "Not a reason at all"),
    ("quit_unsure", "The judge couldn't tell"),
    ("quit_offer", "The offer after a guilt trip"),
    ("quit_deal", "Took the offer: N more minutes"),
    ("quit_deal_done", "Kept the extra minutes"),
    ("quit_deal_broken", "Tapped out mid-deal"),
    ("quit_free", "Deal kept: free to go"),
    ("quit_final", "Insisted: it goes on the report"),
    ("quit_no_reason", "Walked out without a word"),
    ("quit_no_reason_supportive", "Walked out, gentle mode"),
    ("report_intro", "Report card: opening"),
    ("report_minutes", "Report card: focus minutes (on the card; spoken only if enabled)"),
    ("report_slips", "Report card: slips (on the card; spoken only if enabled)"),
    ("report_worst", "Report card: worst offender"),
    ("report_excuse", "Report card: best excuse"),
    ("report_verdict", "Report card: how it ended"),
    ("report_signoff", "Report card: sign-off"),
])


def afinfo_duration(path: Path) -> float | None:
    """Duration in seconds from macOS afinfo, or None if the file doesn't decode (or no afinfo)."""
    try:
        out = subprocess.run(["afinfo", str(path)], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in out.splitlines():
        if "estimated duration" in line:
            try:
                return round(float(line.split(":")[1].split()[0]), 3)
            except (IndexError, ValueError):
                return None
    return None


def build_index(lines: list[dict], audio: Path, duration=afinfo_duration) -> dict:
    items, missing = [], []
    for x in lines:
        f = audio / f"{x['id']}.mp3"
        try:
            ok = f.is_file() and f.stat().st_size > 0
        except OSError:
            ok = False
        if not ok:
            missing.append(x["id"])
            continue
        item = {"id": x["id"], "kind": x["kind"], "text": x["text"], "prompt": x["prompt"], "file": f.name,
                "bytes": f.stat().st_size, "duration": duration(f)}
        for k in KEYS:
            if k in x:
                item[k] = x[k]
        items.append(item)
    secs = sum(i["duration"] or 0 for i in items)
    return {
        "voice": VOICE["name"], "voice_id": VOICE["voice_id"], "model": VOICE["model"],
        "built": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "total_lines": len(lines), "clips": len(items), "missing": len(missing),
        "seconds": round(secs, 1),
        "by_kind": dict(Counter(i["kind"] for i in items)),
        "missing_ids": missing,
        "items": items,
    }


# --- the page ------------------------------------------------------------------------
_TAG = re.compile(r"\[[^\]]*\]")


def _prompt_html(prompt: str) -> str:
    out, last = [], 0
    for m in _TAG.finditer(prompt):
        out.append(html.escape(prompt[last:m.start()]))
        out.append(f'<span class="tag">{html.escape(m.group(0))}</span>')
        last = m.end()
    out.append(html.escape(prompt[last:]))
    return "".join(out)


def _chips(x: dict) -> str:
    chips = []
    for k in KEYS:
        if k not in x:
            continue
        v = x[k]
        if k == "level":
            v = "/".join(str(n) for n in v) if isinstance(v, list) else v
            chips.append(f"level {v}")
        elif k in ("minute", "n"):
            chips.append(f"{'min' if k == 'minute' else 'n'} {v}")
        else:
            chips.append(str(v))
    return "".join(f'<span class="chip">{html.escape(c)}</span>' for c in chips)


def _fmt_secs(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def render_html(lines: list[dict], index: dict, audio_rel: str) -> str:
    have = {i["id"]: i for i in index["items"]}
    groups: "OrderedDict[str, list[dict]]" = OrderedDict((k, []) for k in OCCASIONS)
    for x in lines:
        groups.setdefault(x["kind"], []).append(x)
    groups = OrderedDict((k, v) for k, v in groups.items() if v)

    nav, sections = [], []
    for kind, xs in groups.items():
        rec = sum(1 for x in xs if x["id"] in have)
        done = " done" if rec == len(xs) else ""
        nav.append(f'<a href="#{kind}" class="nav{done}"><span>{html.escape(kind)}</span>'
                   f'<b>{rec}/{len(xs)}</b></a>')
        rows = []
        for x in xs:
            it = have.get(x["id"])
            if it:
                dur = f'{it["duration"]:.1f}s' if it.get("duration") else ""
                player = (f'<audio controls preload="none" src="{audio_rel}/{html.escape(x["id"])}.mp3"></audio>'
                          f'<span class="dur">{dur}</span>')
            else:
                player = '<span class="todo">not recorded yet</span>'
            search = html.escape(f'{x["id"]} {x["text"]} {kind}'.lower(), quote=True)
            rows.append(
                f'<li class="clip{"" if it else " missing"}" data-q="{search}">'
                f'<div class="meta"><code>{html.escape(x["id"])}</code>{_chips(x)}</div>'
                f'<p class="sub">{html.escape(x["text"])}</p>'
                f'<p class="prompt">{_prompt_html(x["prompt"])}</p>'
                f'<div class="play">{player}</div></li>')
        sections.append(
            f'<section id="{kind}"><header><h2>{html.escape(kind)}</h2>'
            f'<p>{html.escape(OCCASIONS.get(kind, ""))}</p><span class="count">{rec} / {len(xs)}</span></header>'
            f'<ul>{"".join(rows)}</ul></section>')

    pct = 100 * index["clips"] / max(1, index["total_lines"])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Inky's voice library: Posh Josh</title>
<style>
:root {{
  --bg: #0b0b0f; --panel: #121218; --line: #1f1f29; --text: #e9e9ee; --dim: #8b8b99; --faint: #55556a;
  --em: #7fcfa4; --em-dim: rgba(127, 207, 164, .14);
  font-family: "Geist", "Geist Sans", ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif;
}}
* {{ box-sizing: border-box; }}
html {{ scroll-behavior: smooth; }}
body {{ margin: 0; background: var(--bg); color: var(--text); font-size: 15px; line-height: 1.5;
  -webkit-font-smoothing: antialiased; }}
code, .prompt, .chip, .dur, .count, .nav b {{ font-family: "Geist Mono", ui-monospace, "SF Mono", Menlo, monospace; }}
.wrap {{ display: grid; grid-template-columns: 250px 1fr; gap: 40px; max-width: 1240px; margin: 0 auto; padding: 48px 28px 96px; }}
.hero {{ grid-column: 1 / -1; display: flex; align-items: flex-end; justify-content: space-between; gap: 24px;
  border-bottom: 1px solid var(--line); padding-bottom: 28px; flex-wrap: wrap; }}
.hero h1 {{ font-size: 40px; letter-spacing: -.03em; line-height: 1.05; margin: 0 0 10px; font-weight: 650; }}
.hero h1 span {{ color: var(--em); }}
.hero p {{ margin: 0; color: var(--dim); max-width: 560px; }}
.stats {{ display: flex; gap: 28px; }}
.stat b {{ display: block; font-size: 30px; font-weight: 600; letter-spacing: -.02em; font-variant-numeric: tabular-nums; }}
.stat span {{ color: var(--dim); font-size: 12px; text-transform: uppercase; letter-spacing: .08em; }}
.bar {{ grid-column: 1 / -1; height: 3px; background: var(--line); border-radius: 3px; overflow: hidden; margin-top: -24px; }}
.bar i {{ display: block; height: 100%; width: {pct:.1f}%; background: var(--em); }}
aside {{ position: sticky; top: 24px; align-self: start; max-height: calc(100vh - 48px); overflow: auto; padding-right: 6px; }}
.tools {{ display: grid; gap: 10px; margin-bottom: 18px; }}
input[type=search] {{ width: 100%; background: var(--panel); border: 1px solid var(--line); color: var(--text);
  border-radius: 10px; padding: 10px 12px; font: inherit; outline: none; }}
input[type=search]:focus {{ border-color: var(--em); }}
label {{ color: var(--dim); font-size: 13px; display: flex; gap: 8px; align-items: center; cursor: pointer; }}
label input {{ accent-color: var(--em); }}
.nav {{ display: flex; justify-content: space-between; gap: 8px; padding: 5px 10px; border-radius: 8px;
  color: var(--dim); text-decoration: none; font-size: 13px; }}
.nav:hover {{ background: var(--panel); color: var(--text); }}
.nav b {{ font-weight: 400; font-size: 11px; color: var(--faint); }}
.nav.done b {{ color: var(--em); }}
section {{ margin-bottom: 44px; scroll-margin-top: 20px; }}
section header {{ display: grid; grid-template-columns: 1fr auto; align-items: baseline; gap: 2px 16px;
  border-bottom: 1px solid var(--line); padding-bottom: 10px; margin-bottom: 6px; }}
section h2 {{ margin: 0; font-size: 19px; font-weight: 600; letter-spacing: -.01em; }}
section header p {{ margin: 0; grid-column: 1; color: var(--dim); font-size: 13px; }}
.count {{ grid-row: 1 / span 2; grid-column: 2; color: var(--em); font-size: 13px; }}
ul {{ list-style: none; margin: 0; padding: 0; }}
.clip {{ display: grid; grid-template-columns: 1fr 300px; gap: 4px 24px; padding: 14px 4px; border-bottom: 1px solid var(--line); }}
.clip .meta {{ grid-column: 1; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
.clip code {{ color: var(--faint); font-size: 12px; margin-right: 4px; }}
.chip {{ font-size: 11px; color: var(--em); background: var(--em-dim); padding: 1px 7px; border-radius: 99px; }}
.sub {{ grid-column: 1; margin: 2px 0 0; font-size: 17px; letter-spacing: -.005em; }}
.prompt {{ grid-column: 1; margin: 0; color: var(--dim); font-size: 12.5px; }}
.prompt .tag {{ color: var(--em); }}
.play {{ grid-column: 2; grid-row: 1 / span 3; display: flex; align-items: center; gap: 10px; }}
audio {{ width: 250px; height: 34px; color-scheme: dark; }}
.dur {{ color: var(--faint); font-size: 12px; }}
.todo {{ color: var(--faint); font-size: 13px; border: 1px dashed var(--line); border-radius: 8px; padding: 6px 12px; }}
.missing .sub {{ color: var(--dim); }}
.hide-missing .missing, .clip.filtered, section.empty {{ display: none; }}
footer {{ grid-column: 1 / -1; color: var(--faint); font-size: 12px; border-top: 1px solid var(--line); padding-top: 18px; }}
@media (max-width: 900px) {{
  .wrap {{ grid-template-columns: 1fr; }} aside {{ position: static; max-height: none; }}
  .clip {{ grid-template-columns: 1fr; }} .play {{ grid-column: 1; grid-row: auto; }}
}}
</style>
</head>
<body>
<div class="wrap" id="wrap">
  <div class="hero">
    <div>
      <h1>Inky's voice, <span>pre-recorded</span>.</h1>
      <p>Every line Inky can say, recorded once with ElevenLabs ({html.escape(index["voice"])}, {html.escape(index["model"])})
      and played offline from this laptop. The subtitle is always exactly what the clip says.</p>
    </div>
    <div class="stats">
      <div class="stat"><b>{index["clips"]}</b><span>recorded</span></div>
      <div class="stat"><b>{index["total_lines"]}</b><span>lines</span></div>
      <div class="stat"><b>{len(groups)}</b><span>occasions</span></div>
      <div class="stat"><b>{_fmt_secs(index["seconds"])}</b><span>of audio</span></div>
    </div>
  </div>
  <div class="bar"><i></i></div>
  <aside>
    <div class="tools">
      <input type="search" id="q" placeholder="Search lines, ids, occasions" autocomplete="off">
      <label><input type="checkbox" id="only"> Only recorded clips</label>
    </div>
    <nav>{"".join(nav)}</nav>
  </aside>
  <main>{"".join(sections)}</main>
  <footer>Built {html.escape(index["built"])} by tools/voice_library/build_index.py from lines.json and the mp3s in
  assets/voice/posh_josh/. {index["missing"]} lines not recorded yet.</footer>
</div>
<script>
const wrap = document.getElementById('wrap'), q = document.getElementById('q'), only = document.getElementById('only');
function filter() {{
  const t = q.value.trim().toLowerCase();
  document.querySelectorAll('.clip').forEach(li => li.classList.toggle('filtered', !!t && !li.dataset.q.includes(t)));
  wrap.classList.toggle('hide-missing', only.checked);
  document.querySelectorAll('section').forEach(s => {{
    const shown = [...s.querySelectorAll('.clip')].some(li => !li.classList.contains('filtered') &&
      !(only.checked && li.classList.contains('missing')));
    s.classList.toggle('empty', !shown);
  }});
}}
q.addEventListener('input', filter); only.addEventListener('change', filter);
// One clip at a time: starting a player stops the others.
document.addEventListener('play', e => document.querySelectorAll('audio').forEach(a => {{ if (a !== e.target) a.pause(); }}), true);
</script>
</body>
</html>
"""


def build(lines_path: Path = LINES, audio: Path = AUDIO, index_path: Path | None = None, html_path: Path = HTML,
          duration=afinfo_duration) -> dict:
    lines = json.loads(Path(lines_path).read_text(encoding="utf-8"))
    audio = Path(audio)
    index_path = Path(index_path) if index_path else audio / "index.json"
    index = build_index(lines, audio, duration)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = index_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(index_path)
    html_path = Path(html_path)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(audio, html_path.parent).replace(os.sep, "/")
    html_path.write_text(render_html(lines, index, rel), encoding="utf-8")
    return index


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lines", default=str(LINES))
    ap.add_argument("--audio", default=str(AUDIO))
    ap.add_argument("--index", default=None, help="default: <audio>/index.json")
    ap.add_argument("--html", default=str(HTML))
    a = ap.parse_args(argv)
    index = build(Path(a.lines), Path(a.audio), Path(a.index) if a.index else None, Path(a.html))
    undecodable = [i["id"] for i in index["items"] if i["duration"] is None]
    print(f"{index['clips']}/{index['total_lines']} clips recorded, {index['seconds']:.0f} s of audio, "
          f"{index['missing']} missing")
    if undecodable:
        print(f"no duration (afinfo couldn't read): {', '.join(undecodable[:10])}"
              + (" ..." if len(undecodable) > 10 else ""), file=sys.stderr)
    print(f"wrote {a.index or Path(a.audio) / 'index.json'}\nwrote {a.html}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
