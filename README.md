<p align="center">
  <img src="docs/readme/hero-notch.png" width="900" alt="Inky in the MacBook notch: black ink drips out of the notch, a small ink drop with two white eyes hangs from it, and the ink reads 'MrBeast is not on the syllabus.' next to a window titled 'MrBeast: I Survived 7 Days In An Abandoned City - YouTube'">
</p>

<h1 align="center">Inky</h1>

<p align="center"><b>Open MrBeast in the middle of your stats assignment, and a drop of ink drips out of your MacBook's notch to tell you, out loud, that MrBeast is not on the syllabus.</b></p>

<p align="center">
  <a href="#private-by-design"><img src="https://img.shields.io/badge/models-AMD%20Lemonade%20on%20the%20laptop-0f5a3e" alt="Models: AMD Lemonade on the laptop"></a>
  <a href="#the-numbers"><img src="https://img.shields.io/badge/keyword%20rules-65.9%25%20on%2041%20held--out%20rows-b08800" alt="Keyword rules: 65.9% on 41 held-out rows"></a>
  <a href="#tests"><img src="https://img.shields.io/badge/tests-703%20Python%20%2B%20UI%20passing-2ea44f" alt="Tests: 703 Python plus UI, passing"></a>
</p>

Inky is a focus coach that watches your laptop and your phone, judges every app switch against the task you said you'd do, and talks you back to work. Every model he uses runs in [AMD Lemonade](https://github.com/lemonade-sdk/lemonade) on our demo machine, a MacBook Air M2 with 8 GB of RAM. His voice is 649 pre-recorded clips played from disk.

Built at **LOCAL HACK | Copernicus Berlin × AMD**, 11 December 2026. If you're reviewing, [AGENTS.md](AGENTS.md) maps each claim to the file behind it and a way to check it.

## What it does

1. You tap an NFC tag and tell Inky your task, by holding ⌥Space or typing it: *"stats assignment, two Pomodoros."*
2. Inky follows the front window on the Mac and the apps you open on your iPhone, and Gremlin-Judge, a 0.8B model we fine-tuned, decides whether each one fits that task.
3. When it doesn't, Inky says so in a dry British voice, gets crosser each time, and from level 2 minimises the window or sends the phone back to his page.

## How it feels

A session on a statistics assignment. Inky teases the choice and leaves the person alone. Every line below is a real clip from [`tools/voice_library/lines.json`](tools/voice_library/lines.json), with its id, so you can find it and play it.

<table>
<tr>
<td width="50%"><img src="docs/readme/ramp-0-calm.jpg" alt="Calm: only two white eyes peek out under the notch, with a thin green timer line"></td>
<td width="50%"><img src="docs/readme/ramp-1-nudge.jpg" alt="Level 1: ink drips out of the notch with the line 'MrBeast is not on the syllabus.' and Inky hangs from the drip"></td>
</tr>
<tr>
<td><b>Watching.</b> Two eyes under the notch and a green timer line. Until the grace period runs out, he only looks.</td>
<td><b>Level 1, the nudge.</b> 8 seconds off task on the laptop (10 on the phone) and the ink spills.</td>
</tr>
<tr>
<td><img src="docs/readme/ramp-2-personal.jpg" alt="Level 2: a bigger ink spill with an angrier Inky and a longer line"></td>
<td><img src="docs/readme/ramp-3-nuclear.jpg" alt="Level 3: a large ink panel splashes over a dimmed screen with ink stains around it, and an angry Inky"></td>
</tr>
<tr>
<td><b>Level 2, personal.</b> Still off task after 60 seconds, or a second slip. The window gets minimised.</td>
<td><b>Level 3, nuclear.</b> A third slip, or 3 minutes in one off-task stretch on the laptop. A drop falls and splashes ink across the screen.</td>
</tr>
</table>

<sub>Stills from the notch's built-in preview (`Inky --render-notch`), which uses scripted text; the grey last word is ink still drying. The spoken lines are in the table below.</sub>

| Moment | You hear | Clip |
|---|---|---|
| Tap the tag | "What are we working on?" | `greeting_01` |
| You say "stats assignment" | "Statistics. Lovely. I'll be watching, quietly." | `task_ack_stats_01` |
| A MrBeast video, level 1 | "MrBeast is not on the syllabus." | `roast_mrbeast_l12_01` |
| Another YouTube video, level 2 | "YouTube again. The algorithm is winning." | `roast_youtube_l2_01` |
| Still there, level 3 | "Right. YouTube is closed. Work. Now." | `roast_youtube_l3_01` |
| You go back to work | "Look at that. Actual statistics. I'm almost moved." | `praise_stats_01` |
| TikTok on the phone | "TikTok? Nope." | `roast_tiktok_phone_l12_01` |
| TikTok again | "TikTok? Already? Nope." The phone jumps to Inky's page. | `roast_tiktok_phone_l12_02` |
| Hold ⌥Space: *"It's for the lecture"* | "Fine, that one's allowed. If I catch Shorts, we're done." | `talk_allow_01` |
| *"Two more minutes"* | "Deal. Two minutes, then back to it." | `deal_n2_01` |
| *"I'm having a rough day"* | "Thanks for telling me. Gentle mode for the rest of today. One small piece at a time." | `talk_rough_01` |
| Tap the tag to quit early | "Quitting already? Give me one good reason." | `bargain_ask_01` |
| *"I'm bored"* | "Bored. That's what work feels like at this bit. Five more minutes and I'll stop asking." | `quit_guilt_bored_01`, `quit_offer_01` |
| *"I have to pick up my sister"* | "Go. Don't give the work a second thought." | `quit_fair_people_01` |
| The report card | "Worst offender: TikTok." ... "Respectable. I'll allow it." | `report_worst_tiktok_01`, `report_signoff_few_01` |

We got these by asking [`server/library.py`](server/library.py) for each moment of this session, so they're the clips Inky would actually pick. The models still make the calls: Gremlin-Judge decides the slip, and Qwen3.5-4B decides that "it's for the lecture" is an allow, "two more minutes" is a two-minute deal and boredom isn't a fair reason to quit (simple rules get the first look at quit reasons). Only the words are pre-written.

The timings are in [`server/config.py`](server/config.py), and `scripts/run.sh --demo` shrinks them so a whole session fits in 3 minutes.

## The numbers

The numbers come from two different test sets, and each row says which.

Our held-out set, [`training/heldout_eval.jsonl`](training/heldout_eval.jsonl), has 41 rows, most of them deliberately ambiguous (same site, opposite verdicts). None of its (task, app, title) triples appear in the 43 training seeds; the one-liner below checks that. The 6,000 generated training rows aren't in the repo, so for those you have the model card's word that the held-out file was never read during data generation or training.

The training session's unseen-task set has 317 rows over 14 task domains that weren't in training. It was built and scored during training ([`training/MODEL_CARD.md`](training/MODEL_CARD.md)), and we haven't re-run it on the Mac.

```bash
python -c "import json;r=lambda p:[json.loads(l) for l in open(p,encoding='utf-8') if l.strip()];k=lambda x:(x['task'].lower(),x['app'].lower(),x['title'].lower());print(len({k(x) for x in r('training/seed_examples.jsonl')}&{k(x) for x in r('training/heldout_eval.jsonl')}))"   # prints 0
```

| Judge | Set | Accuracy | False accusations | Missed slips | Source |
|---|---|---|---|---|---|
| Keyword rules | held-out, 41 rows | 65.9% (27/41) | 11.5% (3/26) | 53.3% (8/15) | [`eval/results.md`](eval/results.md) |
| Gremlin-Judge | held-out, 41 rows | **TODO** | **TODO** | **TODO** | not measured yet |
| Gremlin-Judge | unseen-task, 317 rows | 99.05% (314/317) | 1.05% (2/190) | 0.79% (1/127) | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |
| claude-opus-5-5 | unseen-task, 317 rows | 98.74% (313/317) | 1.05% (2/190) | 1.57% (2/127) | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |
| Qwen3.5-0.8B, untrained | unseen-task, 317 rows | 46.69% | not reported | not reported | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |

> **TODO: Gremlin-Judge on our 41-row held-out set.** Not measured yet. Run `python eval/run_eval.py` on the demo Mac with Lemonade up, then copy its row from `eval/results.md` into the table above. Until then the cells stay empty on purpose.

A false accusation is an `on_task` or `neutral` activity judged `off_task`. A missed slip is an `off_task` activity judged anything else. Our targets are 5% and 15% ([`training/OBJECTIVE.md`](training/OBJECTIVE.md)).

Keyword rules miss 8 of the 15 slips in the held-out set, because a site's name says little about what you're doing on it. Three of the 14 rows they got wrong, from [`eval/results.md`](eval/results.md):

| Task | Window | Truth | Keyword rules said |
|---|---|---|---|
| biology exam revision: cell respiration | The Krebs Cycle Rap (mnemonic) - YouTube | `on_task` | `off_task` |
| File my tax return | Cheap flights to Lisbon - Google Flights | `off_task` | `on_task` |
| Prepare slides for Monday's marketing pitch | Notion: Habit tracker 2026 | `off_task` | `on_task` |

Gremlin-Judge is Qwen3.5-0.8B, fine-tuned with LoRA on 6,000 examples and quantised to a 510 MB GGUF (Q4_K_M). It answers with exactly one word: `on_task`, `off_task` or `neutral`. On the training session's NVIDIA L4 GPU its median answer took 40.3 ms; we haven't measured it on the M2 yet. The model card has the training details and the other candidates we tried.

## Private by design

Inky sees app names and window titles. That's a diary of your day, so it stays on the desk.

| Claim | Backed by | Check it |
|---|---|---|
| Inky only reads the front app's name and window title, never the screen or camera | [`watcher/laptop.py`](watcher/laptop.py) and the Swift watcher in [`mac/`](mac/README.md); the phone only sends an app name ([`phone/SHORTCUTS.md`](phone/SHORTCUTS.md)) | `curl http://127.0.0.1:8000/state` shows exactly what Inky sees |
| Every model call goes to Lemonade on this laptop | [`server/lemonade.py`](server/lemonade.py) is the only model client; [`server/config.py`](server/config.py) points it at `127.0.0.1:13305` | `grep -l 'httpx.Client' server/*.py` prints only `server/lemonade.py` |
| No connection leaves the desk | [`server/ledger.py`](server/ledger.py) counts every Lemonade call and sorts every live connection into loopback, local network or internet; the page shows it live | `scripts/prove_offline.sh --watch` uses the system's own `lsof` and prints `PASS` or `FAIL` |
| The voice is files on disk | 649 mp3 clips in [`assets/voice/posh_josh/`](assets/voice/posh_josh/index.json), played with `afplay` ([`server/voice.py`](server/voice.py)) | Switch the Wi-Fi off and start a session |

One thing used the cloud, once, while we were building: we generated Inky's 649 lines with ElevenLabs ("Posh Josh", `eleven_v4` with emotion tags like `[deadpan]`). That step only ever saw our script. [`tools/voice_library/generate.md`](tools/voice_library/generate.md) has the exact steps, and [`server/library.py`](server/library.py) picks a clip for each moment at runtime. If you'd rather have no recorded voice at all, `INKY_VOICE_SOURCE=tts` brings back the older path: Qwen3.5-4B writes each line and Kokoro speaks it, both in Lemonade.

<p align="center">
  <img src="docs/assets/inky-ui.png" width="820" alt="The Inky web page mid-roast: timer, Inky's angry face, TikTok judged off task, the patience meter at level 2, and the proof panel showing 0 internet connections"><br>
  <sub>The Inky web page. The proof panel on the right reads <code>GET /proof</code>; this screenshot uses sample numbers, the live panel counts real calls.</sub>
</p>

## How it's built

```mermaid
flowchart LR
  PHONE["iPhone<br/>Shortcuts + NFC tag"] -- "app opened / closed<br/>(local network)" --> SRV
  MAC["Inky.app<br/>menu bar + notch<br/>front window, minimise"] -- "app + title,<br/>⌥Space audio" --> SRV
  SRV["Inky server<br/>FastAPI on :8000<br/>session, Pomodoro, anger level"]
  subgraph LEM["AMD Lemonade on 127.0.0.1:13305"]
    J["Gremlin-Judge 0.8B<br/>every switch"]
    Q["Qwen3.5-4B<br/>talk-back, quit reasons"]
    W["Whisper-Base<br/>speech to text"]
  end
  SRV --> J
  SRV --> Q
  SRV --> W
  SRV --> LIB["server/library.py<br/>picks 1 of 649 clips"] --> SPK["MacBook speaker"]
  SRV -- "line + bounce" --> PHONE
  SRV -- "line, minimise" --> MAC
```

| Model in Lemonade | Job | Runs when |
|---|---|---|
| Gremlin-Judge (our GGUF) | `on_task` / `off_task` / `neutral` for one activity | Every app or window switch, on both devices |
| `Qwen3.5-4B-GGUF` | What your excuse means (allow, deal, excuse, rough day), how many minutes the deal is for, whether a quit reason is fair | Only when you hold ⌥Space or try to quit |
| `Whisper-Base` | Speech to text | When you let go of ⌥Space |

The small model runs all the time and the bigger one only wakes up when you argue. On an 8 GB Mac everything shares the same memory, so if it starts swapping, `Qwen3.5-2B-GGUF` is the lighter fallback ([`scripts/setup.sh`](scripts/setup.sh) prints how).

Inky only speaks Lemonade's OpenAI-compatible API, and the model names are environment variables in [`server/config.py`](server/config.py), so nothing on the AI side is tied to Apple. A Ryzen AI laptop could point them at Lemonade's NPU builds. We haven't tested that.

### Our model in Lemonade

The trained GGUF declared a multi-token-prediction layer it had no weights for, so Lemonade's llama.cpp refused to load it (`MTP block missing nextn.eh_proj`). [`tools/fix_gguf_mtp.py`](tools/fix_gguf_mtp.py) rewrites the header to the 24 layers that really exist and copies the weights byte for byte.

### The Mac app

Inky.app ([`mac/`](mac/README.md)) is a native SwiftUI menu-bar app. It starts the Python server, follows the front window through the Accessibility API, minimises it when the server asks, and gives you ⌥Space to talk. In the notch it has three styles. The default, Ink spill, is the one on this page: liquid ink drips out of the notch, Inky hangs from the drip, and his line writes itself like wet ink drying. Folding pulls the ink back up. `mac/build/Inky.app/Contents/MacOS/Inky --showcase ink` plays a 71-second tour of every state without the server. Without the app, [`watcher/laptop.py`](watcher/laptop.py) and [`watcher/enforce.py`](watcher/enforce.py) do the same jobs through `osascript`.

### The phone

The phone runs no model and no app of ours. Two iPhone Shortcuts report when a watched app opens or closes, and an NFC tag starts and ends the session and switches Do Not Disturb ([`phone/SHORTCUTS.md`](phone/SHORTCUTS.md), about 20 minutes to set up). The laptop roasts phone slips out loud in Inky's voice; the Shortcut gets the same line back, can read it out, and opens Inky's page on the phone from level 2.

## Quick start

macOS on Apple Silicon:

```bash
scripts/setup.sh           # installs AMD Lemonade (brew cask, asks for your password), .venv, models
scripts/setup.sh --smoke   # optional, once: loads each model and checks it answers
cd mac && ./build.sh && cd ..   # optional: builds Inky.app (the notch, ⌥Space, the native watcher)
scripts/run.sh --demo      # Lemonade + Inky with 3-minute Pomodoros, prints the phone URL
```

The Gremlin-Judge GGUF (510 MB) isn't in git. Put it at `training/models/gremlin-judge.gguf`; `scripts/setup.sh` points Lemonade's `extra_models_dir` there. Without it, `GREMLIN_JUDGE=prompted scripts/run.sh --demo --no-app` uses Qwen3.5-4B as the judge. (`--no-app` matters here: Inky.app is opened by macOS and doesn't inherit your shell's variables.)

Without Lemonade at all, a mock stands in for every model:

```bash
python -m uvicorn tools.mock_lemonade:app --port 13305
python -m uvicorn server.main:app --port 8000
```

### Tests

```bash
python -m pytest -q                                   # 703 passed on the demo Mac, 11 Dec 2026
node --test tests/test_ui_overlay.mjs tests/test_ui_wav.mjs   # UI: 2 test files, both pass
cd mac && swift test                                  # 60 Swift tests (not re-run today)
```

The tests can't reach a real Lemonade: they run against stubs and the mock.

## What we didn't test

- Gremlin-Judge on our held-out set, and its speed on the M2. Both are still open (see the TODO above).
- Memory use on the 8 GB Mac with all three models loaded. We haven't measured it.
- Windows. `scripts\setup.ps1`, `scripts\run.ps1` and `scripts\prove_offline.ps1` are from an earlier, Windows-first version. We haven't run them with the current build, and Inky.app is macOS only.
- Ryzen AI NPUs. Pointing the model names at NPU builds should be enough, but we only ran Inky on the MacBook.
- The 60 Swift tests were not re-run for this README; the 703 Python tests and the UI tests were.

## Repo map

```
README.md                    this page
AGENTS.md                    reviewer guide: every claim, its evidence, how to check it
server/                      the Inky server (FastAPI)
  session.py                 session state machine: grace periods, slips, anger levels, deals, quitting, report
  judge.py                   Gremlin-Judge, the prompted 4B and keyword rules, with a cache
  library.py                 picks the Posh Josh clip for each moment
  voice.py                   plays clips; speech to text through Lemonade
  prompts.py                 talk-back, quit judging, and the old model-written lines
  lemonade.py                the only model client
  ledger.py                  GET /proof: every model call and every live connection
  config.py                  every model name, timing and switch
mac/                         Inky.app: menu bar, the notch, native watcher and minimiser, ⌥Space
watcher/                     Python fallback watcher and minimiser, replayable scenarios
ui/                          the Inky web page: moods, timer, push-to-talk, report card, proof panel
phone/SHORTCUTS.md           iPhone Shortcuts and the NFC tag, step by step
training/                    OBJECTIVE.md, MODEL_CARD.md, prompt template, seeds, held-out set
eval/                        keyword rules vs prompted 4B vs Gremlin-Judge on the held-out set
tools/voice_library/         the 649 lines and how we generated them
tools/fix_gguf_mtp.py        the GGUF header fix that let Lemonade load our model
tools/mock_lemonade.py       a fake Lemonade for tests and machines without it
assets/voice/posh_josh/      the clips, 37 minutes of audio
scripts/                     setup, run, prove_offline (.sh for macOS, .ps1 for Windows)
docs/                        build plan, pitch deck, Inky's images
tests/                       Python and UI tests
```

The app was called Gremlin before it was called Inky, which is why the environment variables start with `GREMLIN_` and the model is Gremlin-Judge.
