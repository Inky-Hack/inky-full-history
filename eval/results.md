# Inky judge: held-out results

- Measured on: `Ansorjons-Laptop.local` (Darwin 27.2.0, Python 3.12.3)
- When: 2026-12-11 16:46 CET
- Lemonade URL: `http://127.0.0.1:13305/api/v1`
- Data: `training/heldout_eval.jsonl`, 41 rows (20 on_task, 15 off_task, 6 neutral)
- Gremlin-Judge model: `gremlin-judge`
- Model judges: empty cache, no cache during the run, rule-1 pre-filter on (as live)

## Table

| Judge | Accuracy | False accusations | Missed slips | Valid output | Minute invariance | Median ms |
|---|---|---|---|---|---|---|
| Keyword rules | 65.9% (27/41) | 11.5% (3/26) | 53.3% (8/15) | n/a (no model) | 100.0% | 0.00 |
| Gremlin-Judge | 97.6% (40/41) | 3.8% (1/26) | 0.0% (0/15) | 100.0% | 100.0% | 88 |

Keyword rules run in pure Python, so its time is not comparable to a model call and its valid output is n/a.

## Targets (training/OBJECTIVE.md)

| Metric | Target | Keyword rules | Gremlin-Judge |
|---|---|---|---|
| Accuracy | ≥ 90% | **fail** | pass |
| False accusations | ≤ 5% | **fail** | pass |
| Missed slips | ≤ 15% | **fail** | pass |
| Valid output | 100% | n/a | pass |
| Minute invariance | 100% | pass | pass |
| Median decision time (ms) | ≤ 150 ms | n/a | pass |
| Size | ≤ ~1B params, ≤ 1 GB | n/a | see model card |

Where each first-pass answer came from:

- Keyword rules: answered by rules: 41
- Gremlin-Judge: answered by model: 40, prefilter: 1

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

### Gremlin-Judge (1 wrong)

| Task | Device | App | Title | Truth | Got |
|---|---|---|---|---|---|
| Prepare slides for Monday's marketing pitch | laptop | Chrome | Free teamwork stock photos - Unsplash | `on_task` | `off_task` |

## Rows rules gets wrong that the model gets right

### Gremlin-Judge fixes 14 rules mistakes

| Task | Device | App | Title | Truth | Rules said |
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

And the other way round: 1 row(s) rules gets right that Gremlin-Judge gets wrong.

## Not measured here

- prompted: run on the demo laptop: `python eval/run_eval.py`

