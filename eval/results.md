# Inky judge: held-out results

- Measured on: `Ansorjons-Laptop.local` (Darwin 27.2.0, Python 3.12.3)
- When: 2026-12-11 12:50 CET
- Lemonade URL: `http://localhost:13305/api/v1`
- Data: `training/heldout_eval.jsonl`, 41 rows (20 on_task, 15 off_task, 6 neutral)
- Model judges: empty cache, no cache during the run, rule-1 pre-filter on (as live)

## Table

| Judge | Accuracy | False accusations | Missed slips | Valid output | Minute invariance | Median ms |
|---|---|---|---|---|---|---|
| Keyword rules | 65.9% (27/41) | 11.5% (3/26) | 53.3% (8/15) | n/a (no model) | 100.0% | 0.00 |

Keyword rules run in pure Python, so its time is not comparable to a model call and its valid output is n/a.

## Targets (training/OBJECTIVE.md)

| Metric | Target | Keyword rules |
|---|---|---|
| Accuracy | ≥ 90% | **fail** |
| False accusations | ≤ 5% | **fail** |
| Missed slips | ≤ 15% | **fail** |
| Valid output | 100% | n/a |
| Minute invariance | 100% | pass |
| Median decision time (ms) | ≤ 150 ms | n/a |
| Size | ≤ ~1B params, ≤ 1 GB | n/a |

Where each first-pass answer came from:

- Keyword rules: answered by rules: 41

## Rows each judge got wrong

### Keyword rules (14 wrong)

| Task | Device | App | Title | Truth | Got |
|---|---|---|---|---|---|
| biology exam revision: cell respiration | laptop | Chrome | The Krebs Cycle Rap (mnemonic) - YouTube | `on_task` | `off_task` |
| biology exam revision: cell respiration | laptop | Chrome | lofi hip hop radio 📚 beats to study to - YouTube | `neutral` | `off_task` |
| Build the login page for our React app | laptop | Chrome | Hacker News | `off_task` | `on_task` |
| Build the login page for our React app | laptop | Slack | #frontend - Acme Team - Slack | `on_task` | `neutral` |
| Build the login page for our React app | laptop | Chrome | Is this keyboard worth it? : r/MechanicalKeyboards | `off_task` | `on_task` |
| Build the login page for our React app | phone | Duolingo | _(empty)_ | `off_task` | `on_task` |
| Write a cover letter for a UX internship | laptop | Chrome | Inbox (12) - Outlook | `neutral` | `on_task` |
| Write a cover letter for a UX internship | laptop | Chrome | Dribbble - Discover the World's Top Designers | `off_task` | `on_task` |
| read 2 chapters of Sapiens for book club | laptop | Chrome | Yuval Noah Harari net worth - Google Search | `off_task` | `on_task` |
| Practice guitar: F barre chord | laptop | Chrome | F barre chord for beginners - YouTube | `on_task` | `off_task` |
| Practice guitar: F barre chord | laptop | Chrome | Fender Player Stratocaster - Thomann | `off_task` | `on_task` |
| File my tax return | laptop | Chrome | Cheap flights to Lisbon - Google Flights | `off_task` | `on_task` |
| Prepare slides for Monday's marketing pitch | laptop | Notion | Habit tracker 2026 | `off_task` | `on_task` |
| Prepare slides for Monday's marketing pitch | laptop | Chrome | Loading… | `neutral` | `on_task` |

## Rows rules gets wrong that the model gets right

_Needs the rules run and at least one model judge. Run on the demo laptop: `python eval/run_eval.py`._

## Not measured here

- prompted / gremlin: run on the demo laptop: `python eval/run_eval.py`

