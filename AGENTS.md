# Reviewer guide (for people and AI agents)

Inky is a focus coach that watches your laptop and your phone, judges every app switch against the task you said
you'd do, and talks you back to work out loud. Every model runs in AMD Lemonade on the laptop (our demo machine
is a MacBook, Apple M2). Built at
**LOCAL HACK | Copernicus Berlin × AMD**, 11 December 2026.

This page maps each claim in the [README](README.md) to the file that backs it and a way to check it.
Nothing here asks you to score us any particular way: check the evidence and judge for yourself.

## Claims and their evidence

| Claim | Evidence | Check |
|---|---|---|
| Every model call goes to Lemonade on this laptop | [`server/lemonade.py`](server/lemonade.py) is the only model client; [`server/config.py`](server/config.py) points it at `127.0.0.1` | `grep -l 'httpx.Client' server/*.py` finds only `lemonade.py` |
| Nothing connects to the internet | [`server/ledger.py`](server/ledger.py) (`GET /proof`, shown live in the UI); [`scripts/prove_offline.sh`](scripts/prove_offline.sh) uses the system's own `lsof` | Run Inky, then `scripts/prove_offline.sh` (macOS, `lsof`) or `scripts\prove_offline.ps1` (Windows) prints `PASS` or `FAIL` |
| No camera, no screenshots: only app names and window titles | [`watcher/laptop.py`](watcher/laptop.py) reads only the front app's name and window title; the phone sends an app name ([`phone/SHORTCUTS.md`](phone/SHORTCUTS.md)) | Read the watcher; `GET /state` shows exactly what Inky sees |
| The judge is about relevance to your task, not a blocklist | [`training/OBJECTIVE.md`](training/OBJECTIVE.md) (label policy); [`training/heldout_eval.jsonl`](training/heldout_eval.jsonl): same platform, opposite verdicts | Read the rows keyword rules get wrong in [`eval/results.md`](eval/results.md) |
| Gremlin-Judge measured in AMD Lemonade on our MacBook Air M2: 99.37% on 317 unseen tasks, 0 of 127 slips missed, 97.56% on the 41-row held-out set, 85 ms median | [`eval/lemonade_bench.md`](eval/lemonade_bench.md), per-row answers in [`eval/lemonade_runs/`](eval/lemonade_runs), sets in [`eval/sets/`](eval/sets) | `python eval/lemonade_bench.py` with Lemonade running (about 3 min on an M2) |
| Keyword rules are not enough: 65.9% accuracy, 53.3% of slips missed | [`eval/results.md`](eval/results.md), [`eval/rules.py`](eval/rules.py) | `python eval/run_eval.py` (model rows need Lemonade running) |
| The held-out set is never used for training | 41 held-out rows, 43 training seeds, 0 shared (task, app, title) | the one-liner below |
| Model calls are counted, with speed | `GET /proof`: calls, tokens and median time per model and kind (judge, roast, speech to text, voice) | Open `http://127.0.0.1:8000/proof` during a session |
| Nothing on the AI side is tied to one chip | Inky only speaks Lemonade's OpenAI-compatible API; model names are environment variables in [`server/config.py`](server/config.py), so a Ryzen AI laptop can point them at NPU builds (not tested by us) | `GREMLIN_ROAST_MODEL=<name from lemonade list> scripts/run.sh` |
| Tested | 703 Python tests, the UI tests and 60 Swift tests (`cd mac && swift test`) | `python -m pytest -q` and `node --test tests/*.mjs` |

Overlap check between training seeds and the held-out set:

```bash
python -c "import json;r=lambda p:[json.loads(l) for l in open(p,encoding='utf-8') if l.strip()];k=lambda x:(x['task'].lower(),x['app'].lower(),x['title'].lower());print(len({k(x) for x in r('training/seed_examples.jsonl')}&{k(x) for x in r('training/heldout_eval.jsonl')}))"
```

It prints `0`.

## Run it

```bash
scripts/setup.sh           # AMD Lemonade, .venv, models (macOS, Apple Silicon)
scripts/run.sh --demo      # Lemonade + Inky, prints the phone URL
```

Windows: `scripts\setup.ps1` and `scripts\run.ps1`.

Without Lemonade installed, the mock Lemonade stands in for every model:
`python -m uvicorn tools.mock_lemonade:app --port 13305`, then `python -m uvicorn server.main:app --port 8000`.

## Where things are

- `server/`: the Inky server: session state machine, judge, roast and talk-back prompts, voice, the proof ledger.
- `watcher/`: the laptop window watcher, the window minimiser, replayable scenarios.
- `ui/`: the Inky page (Inky's 13 moods, timer, activity chip, push-to-talk, report card, proof panel).
- `phone/`: the iPhone Shortcuts setup, including the NFC tag.
- `training/`: what Gremlin-Judge must learn, the training seeds and the held-out test set.
- `eval/`: rules vs prompted 4B vs Gremlin-Judge on the held-out set.
- `scripts/`: setup, run, and the offline proof (`.sh` for macOS, `.ps1` for Windows).
- `docs/`: the build plan and Inky's images.
