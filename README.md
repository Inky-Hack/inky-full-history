<p align="center">
  <img src="docs/assets/inky-moods.gif" width="240" alt="Inky, a drop of black ink with two white eyes, cycling through its moods">
</p>

<h1 align="center">Inky</h1>

<p align="center"><b>A personal trainer for your attention span.</b><br>
Inky watches your laptop <i>and</i> your phone, judges every switch against what you said you'd do,<br>
and talks you back to work out loud. Every model runs on this laptop in AMD Lemonade.<br>
<sub>Our demo machine is a MacBook (Apple M2, 8 GB).</sub></p>

<p align="center">
  <a href="#how-we-use-the-amd-stack"><img src="https://img.shields.io/badge/runs%20on-AMD%20Lemonade-0f5a3e" alt="Runs on AMD Lemonade"></a>
  <a href="#prove-its-offline"><img src="https://img.shields.io/badge/internet%20connections-0%2C%20live%20in%20the%20UI-2ea44f" alt="Internet connections: 0, shown live in the UI"></a>
  <a href="#why-it-has-to-be-local"><img src="https://img.shields.io/badge/camera%20%26%20screenshots-none-2ea44f" alt="Camera and screenshots: none"></a>
  <a href="AGENTS.md"><img src="https://img.shields.io/badge/tests-560%20passing-2ea44f" alt="560 tests passing"></a>
  <a href="#gremlin-judge-our-own-model"><img src="https://img.shields.io/badge/held--out%20eval-41%20rows%2C%200%20overlap-6f42c1" alt="Held-out eval: 41 rows, 0 overlap with training"></a>
  <img src="https://img.shields.io/badge/built%20at-Copernicus%20Berlin%20%C3%97%20AMD%20Local%20Hack-0b0b0f" alt="Built at Copernicus Berlin x AMD Local Hack">
</p>

<p align="center">
  <a href="#the-problem">Problem</a> ·
  <a href="#what-inky-does">What Inky does</a> ·
  <a href="#how-we-use-the-amd-stack">AMD stack</a> ·
  <a href="#gremlin-judge-our-own-model">Our model</a> ·
  <a href="#prove-its-offline">Prove it's offline</a> ·
  <a href="AGENTS.md"><b>Reviewer guide: every claim, its evidence</b></a>
</p>

<p align="center">
  <img src="docs/assets/inky-ui.png" width="820" alt="The Inky page mid-roast: timer, Inky's angry face, the TikTok activity judged off task, the patience meter at level 2, and the proof panel showing 0 internet connections"><br>
  <sub>The Inky page mid-roast. The proof panel on the right shows sample numbers here; live, it counts real calls.</sub>
</p>

No camera. No screenshots. No cloud. No token bill.

Built in five hours at **LOCAL HACK | Copernicus Berlin × AMD**, 11 December 2026.

> "I've tried a billion reminder apps and literally ignore every push notification… If only there was an app that would call me like a personal assistant would."
> — [r/ADHD](https://reddit.com/r/ADHD/comments/1o01xfa), 1,963 upvotes

---

## TL;DR

| | |
|---|---|
| **Problem** | People ignore notifications, blockers can't tell a lecture from a cat video, and no focus tool sees the laptop and the phone together. |
| **Insight** | Distraction isn't an app. It's a **mismatch between what you're doing and what you said you'd do**. |
| **Product** | You tap an NFC tag and say your task. Inky watches both devices, judges every switch against your task, roasts you out loud when you slip, argues back when you make excuses, and pulls you out of the app if you keep going. |
| **Our model** | **Gremlin-Judge**, a small model we trained to answer one question in milliseconds: *does this activity fit this task?* It handles the cases keyword lists get wrong. |
| **Why local** | Inky sees every app you open on two devices, all day. That data never leaves your desk. And an agent that runs all day is free on a laptop you already own. |
| **AMD stack** | AMD Lemonade serves every model: the judge, the roast writer, speech to text and Inky's voice. The phone runs no model; the laptop is your private AI server. |

---

## The problem

1. **Notifications don't work.** They are silent, uniform and dismissible. People with ADHD in particular report swiping them away without reading them (see the quote above).
2. **Blockers are blind.** Screen Time, Opal and NFC lock tags block or allow whole apps. They can't tell "YouTube: Linear regression explained" from "YouTube: MrBeast", so people switch them off.
3. **Focus is split across devices.** Laptop blockers don't see the phone; phone blockers don't see the laptop. You just move your distraction to the other screen.
4. **A focus coach is a privacy nightmare.** To help, it must see every app and page you visit. Sending that stream to a cloud AI is a diary of your life on someone else's server.

## The insight

Every existing tool asks *"Is this app bad?"* The right question is:

> **"Does what you're doing right now fit what you said you'd do?"**

Reddit is a distraction while you write an essay, and research while you study r/statistics. YouTube is procrastination or a lecture. Only a model that understands your task can tell the difference. That model has to be small enough to run constantly, and private enough to see everything. So it has to run locally.

## What Inky does

A session is one or more 25-minute Pomodoros with 5-minute breaks.

1. **Summon.** Tap the NFC tag, which lives somewhere you have to stand up to reach. The same tap turns on iOS Focus mode. Inky asks what you're working on; you answer with push-to-talk: *"Stats assignment, two Pomodoros."*
2. **Watch.** Inky follows two signals: the app and window title in front on the laptop, and which of your chosen apps you open on the phone.
3. **Judge.** Gremlin-Judge labels each activity `on_task`, `off_task` or `neutral` against your task. Grace periods mean checking a message from your mum never triggers anything.
4. **Talk.** When you slip, Inky speaks: from the laptop speaker, and from the phone in your hand. The line knows the app, the minute and your task.
5. **Argue.** Hold push-to-talk and make your case. *"It's for the lecture"* gets that video allowed for the session. *"Two more minutes"* gets a deal, which Inky remembers.
6. **Enforce.** Keep going and Inky acts: it minimises the window on the laptop, and the phone jumps from TikTok to your study app.
7. **Rest.** On breaks Inky relaxes. If the break runs over, it comes for you.
8. **Report.** At the end it reads out your focus minutes, slips, worst app and best excuse.

### Meet Inky

<p align="center"><img src="docs/assets/inky-moods.png" width="900" alt="Inky's 13 moods: asleep, listening, on task, suspicious, nudge, personal, nuclear, proud, won the deal, hearing your excuse, break, you tried to quit, rough day mode"></p>

Inky is a drop of ink: the smart friend one year ahead of you at uni. Warm, a little dry, always on your side. He doesn't shout; he raises an eyebrow, and that's worse. He speaks English with a young British voice.

| Level | Trigger | What happens |
|---|---|---|
| 1. Nudge | First off-task activity after the grace period | *"MrBeast. Bold choice for a stats assignment."* |
| 2. Personal | Still off-task after ~60 s, or a second slip | *"TikTok again? Stats is due Friday."* Window minimised / phone bounced to the study app |
| 3. Nuclear | Third slip, or more than 3 minutes off-task | Quiet, serious disappointment, and enforces on every new attempt |
| Praise | Back on task, or a clean Pomodoro | *"Look at that. Actual statistics. I'm almost moved."* |

**Talk-back examples**

- *"It's for research."* → *"Research. On TikTok. At minute 3. Sure."*
- *"Two more minutes."* → *"You said that at 14:02. Deal: two minutes, then back."*
- *"I need YouTube for the lecture."* → *"Fine, that video's allowed. If I catch Shorts, we're done."*

**Tone rules.** Inky roasts the *behaviour*, never the person. No insults about identity, body, intelligence or mental health. Saying *"I'm having a rough day"* switches him to supportive for the rest of the session. These rules are written into the roast prompt.

## Why it has to be local

| Reason | Detail |
|---|---|
| **Privacy** | Inky sees app names and window titles from two devices, all day. That's a diary. It stays on the laptop: no camera, no screenshots, no page content, no network calls outside your own desk. |
| **Cost** | An agent that judges every app switch all day would cost real money in cloud tokens. On a laptop you already own, each decision costs nothing. That's AMD's "agent computer" idea: pay once for the machine ([AMD](https://www.amd.com/en/blogs/2026/agent-computers-pay-once-for-cloud-grade-intelligence.html)). |
| **Latency** | The roast has to land while the phone is still in your hand. A small local judge decides in milliseconds. |
| **Offline** | It works in a library with bad Wi-Fi, on a train, or on stage with the internet switched off. The phone talks to the laptop over the local network or a hotspot. |

## Architecture

```mermaid
flowchart LR
  subgraph PHONE["iPhone: no model, no app to install"]
    SC["Shortcuts automation<br/>chosen app opened / closed"]
    PA["Speak Text<br/>Open study app"]
  end
  NFC["NFC tag"] --> TOG["Shortcut: toggle session<br/>+ iOS Focus mode"]
  subgraph LAPTOP["MacBook (Apple M2)"]
    WW["Inky.app window watcher<br/>app + window title<br/>(Accessibility API)"]
    PTT["Push-to-talk mic"]
    SRV["Inky server (FastAPI)<br/>session, Pomodoro, escalation,<br/>grace periods, allowlist, memory"]
    subgraph LEM["AMD Lemonade on localhost (Metal GPU)"]
      J["Gremlin-Judge<br/>on_task / off_task / neutral"]
      R["Qwen3.5-4B<br/>writes the roast"]
      STT["Whisper<br/>speech to text"]
      TTS["Kokoro<br/>Inky's voice"]
    end
    UI["Inky web UI<br/>timer, mood, report card"]
    MIN["Inky.app window minimiser"]
    SPK["Speaker"]
  end
  SC -- "HTTP over LAN / hotspot" --> SRV
  TOG --> SRV
  WW --> SRV
  PTT --> STT --> SRV
  SRV --> J
  SRV --> R
  SRV --> TTS --> SPK
  SRV --> UI
  SRV --> MIN
  SRV -- "line to speak + action" --> PA
```

**One Accessibility grant.** Inky.app is a small menu-bar app (`mac/`). It starts the Python server, follows the front window with the macOS Accessibility API and minimises it when the server asks (`POST 127.0.0.1:8765/minimise`). If the app isn't running, `watcher/laptop.py` and `watcher/enforce.py` do the same jobs through `osascript`.

**Two models, two jobs.** Gremlin-Judge runs on *every* activity change, so it has to be tiny and fast. The roast writer only wakes up after a slip, so it can be a bigger, more creative general model. *"Our tiny model decides in milliseconds. The bigger local model only wakes up to roast you."*

### Session state machine

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Focus: NFC tap or Summon button
  Focus --> Slip: off_task after grace period
  Slip --> Focus: back on task (praise)
  Slip --> Enforce: still off_task after 60 s, or 2nd slip
  Enforce --> Focus: back on task
  Focus --> Break: Pomodoro ends
  Break --> Focus: break ends
  Focus --> Bargain: NFC tap before the end
  Bargain --> Focus: user takes the deal
  Bargain --> Report: user insists
  Break --> Report: last Pomodoro done
  Report --> Idle
```

### Interfaces

| Endpoint | Caller | Purpose |
|---|---|---|
| `POST /toggle` | NFC Shortcut, UI button | Start or end a session; ending early starts the bargain |
| `GET /phone?app=TikTok&event=open` | iPhone Shortcut | Report a phone app opening; returns how long to wait (grace period) |
| `GET /phone/verdict?app=TikTok` | iPhone Shortcut, after the wait | Returns `{"say": "...", "action": "none" or "bounce"}`; the Shortcut speaks the line and opens the study app on `bounce` |
| `GET /phone?app=TikTok&event=close` | iPhone Shortcut | Report the phone app closing; cancels a pending roast |
| `POST /talk` | Push-to-talk (UI) | Audio in; Inky replies, makes a deal or allows something |
| `GET /state` | Web UI | Timer, mood, current activity, escalation level, report card |

The full contract (every endpoint, the state JSON and the internal functions) is in [`docs/PLAN.md`](docs/PLAN.md#shared-contracts).

Internal event, from either device:

```json
{"device": "laptop", "app": "Chrome", "title": "MrBeast: I Survived 7 Days - YouTube", "ts": "2026-12-11T14:12:03"}
```

## How we use the AMD stack

| Component | Served by | Device on our MacBook (Apple M2) | Why |
|---|---|---|---|
| Gremlin-Judge (our GGUF) | AMD Lemonade, llama.cpp (`/api/v1/chat/completions`) | Metal GPU | Runs on every app switch; small enough to be instant |
| Roast writer: `Qwen3.5-4B-GGUF` | AMD Lemonade, llama.cpp (`/api/v1/chat/completions`) | Metal GPU | Creative lines only after a slip |
| Speech to text: `Whisper-Base` | AMD Lemonade, whisper.cpp (`/api/v1/audio/transcriptions`) | Metal GPU | Push-to-talk excuses |
| Inky's voice: `kokoro-v1` | AMD Lemonade, Kokoro (`/api/v1/audio/speech`) | Metal GPU | The roast, out loud |

One local server, four models, three kinds of AI (classification, generation, speech both ways), all on one laptop. The phone is a remote control for that laptop, which is the "your PC is your private AI server" idea that Lemonade is built around ([Lemonade](https://github.com/lemonade-sdk/lemonade)).

Inky only talks to Lemonade's OpenAI-compatible API, so nothing in our code is Mac-specific on the AI side. On a Ryzen AI laptop the same server runs the same model names on the iGPU, and Lemonade can run Whisper on the NPU. Moving the roast writer to the NPU would mean pointing one setting at Lemonade's NPU build of the model (`GREMLIN_ROAST_MODEL=Qwen3.5-4B-NPU`); we haven't tested that. The demo runs on the MacBook we brought.

## Run it (macOS, Apple Silicon)

```bash
scripts/setup.sh           # installs AMD Lemonade (brew cask, asks for your password), .venv, models
scripts/setup.sh --smoke   # once: loads each model and checks chat, voice and speech to text
scripts/run.sh --demo      # Lemonade + Inky.app (or the Python fallback), prints the phone URL
```

By hand, the Lemonade part is:

```bash
brew install --cask lemonade-server            # a .pkg: macOS asks for your password
lemonade status                                # "Server is running on port 13305"; if not: nohup lemond >/tmp/lemond.log 2>&1 &
lemonade pull Qwen3.5-4B-GGUF                  # roast writer + prompted judge, 3.6 GB
lemonade pull Whisper-Base                     # speech to text, 0.15 GB
lemonade pull kokoro-v1                        # Inky's voice, 0.35 GB
lemonade config set max_loaded_models=2        # judge and roast writer stay loaded together
lemonade config set extra_models_dir="$PWD/training/models"   # Gremlin-Judge lives here; Lemonade lists it as gremlin-judge
```

**8 GB of RAM is tight.** The 4B model, Gremlin-Judge, Whisper, Kokoro, Python and a browser all share the M2's 8 GB. If the Mac starts swapping, use the 2B model: `lemonade pull Qwen3.5-2B-GGUF`, then `export GREMLIN_ROAST_MODEL=Qwen3.5-2B-GGUF` before `scripts/run.sh`.

The full setup, including the phone link and the macOS permissions, is in [`docs/PLAN.md`](docs/PLAN.md#setup-1200-1220).

## Gremlin-Judge: our own model

Gremlin-Judge is a small model trained for one job: given your stated task and one activity (device, app, window title, minute of the session), return `on_task`, `off_task` or `neutral`. It judges **relevance to the task**, not a list of banned apps.

The full objective, label policy and success targets are in [`training/OBJECTIVE.md`](training/OBJECTIVE.md). The training seeds are in [`training/seed_examples.jsonl`](training/seed_examples.jsonl). The held-out test set, which the model never sees, is in [`training/heldout_eval.jsonl`](training/heldout_eval.jsonl).

**How we prove it's worth training.** We score three approaches on the same held-out set of activities, most of them deliberately ambiguous (same platform, different verdict):

| Approach | Accuracy | False accusations (on_task or neutral judged off_task) | Median decision time |
|---|---|---|---|
| Keyword rules | *measured at 15:30* | | |
| Prompted Qwen3.5-4B | *measured at 15:30* | | |
| **Gremlin-Judge** | *measured at 15:30* | | |

*The numbers are filled in by the evaluation script during the hackathon. We'd rather show measured numbers than promised ones.*

## Privacy and responsible design

- **Data minimisation.** Inky only ever sees app names, window titles and timings. Never page content, never pixels, never audio except when you hold push-to-talk.
- **Nothing leaves the desk.** All models run in Lemonade on the laptop. The phone only talks to the laptop. The demo runs with the internet off.
- **You stay in control.** You choose which phone apps are watched. You can allow anything by voice. You end a session with the tag.
- **Session-only memory.** Excuses and deals live for the session and are wiped at the end; only the report card is kept, locally.
- **Kind by design.** Inky roasts behaviour, never identity; it has a supportive mode; it never shames a slip, it just calls it.

## Prove it's offline

Don't take our word for it.

1. **Watch it live.** The Inky page has a panel, *All AI runs on this laptop*: the internet connections of Inky and Lemonade (0, in green), local AI calls, tokens processed with $0 billed, and how fast the judge decides. It reads `GET /proof` ([`server/ledger.py`](server/ledger.py)), which counts every call Lemonade serves and sorts every live connection into loopback, local network or internet.
2. **Check it without our code.** While Inky runs:
   ```bash
   scripts/prove_offline.sh --watch
   ```
   [`scripts/prove_offline.sh`](scripts/prove_offline.sh) lists every established TCP connection of the Inky server and the Lemonade processes with the system's own `lsof`, and prints `PASS: 0 connections to the internet` or `FAIL`. On Windows: `scripts\prove_offline.ps1 -Watch` does the same with `Get-NetTCPConnection`.
3. **Pull the plug.** Switch the laptop's internet off. Inky keeps judging, roasting and listening. The phone still reaches it over the local network.

## Reviewer's guide

| If you're judging... | Look at |
|---|---|
| **Innovation** | The insight (relevance, not blocklists); one brain, two devices, no phone app; enforcement by voice and action |
| **Technical depth** | Gremlin-Judge and its held-out evaluation; the two-model split; the cross-device event contract; the session state machine |
| **Use of AMD tech** | Every model, our own included, served locally by AMD Lemonade; the laptop as a private AI server; an internet-off demo |
| **Impact** | ADHD and procrastination; the 1,963-upvote request for exactly this; privacy-first design |
| **Execution** | The live demo: a phone that talks back and jumps away from TikTok; the scope we cut on purpose ([`docs/PLAN.md`](docs/PLAN.md)) |

## Repository map

```
README.md                 this page
docs/PLAN.md              build plan: setup, contracts, workstreams, timeline, demo, risks
training/OBJECTIVE.md     what Gremlin-Judge must learn, label policy, success targets
training/seed_examples.jsonl   gold examples given to training
training/heldout_eval.jsonl    test set the model never sees
server/                   Inky server (FastAPI): session, escalation, Lemonade calls   (built during the hack)
mac/                      Inky.app: menu-bar app, starts the server, native window watcher + minimiser
watcher/                  fallback window watcher and minimiser (osascript on the Mac)   (built during the hack)
ui/                       Inky web UI, also usable on the phone                       (built during the hack)
scripts/                  setup.sh and run.sh for the Mac (the .ps1 files are the old Windows path)
phone/                    iPhone Shortcuts setup guide                                   (built during the hack)
eval/                     comparison script: rules vs 4B vs Gremlin-Judge                (built during the hack)
server/ledger.py          the proof panel: every Lemonade call, every live connection    (built during the hack)
scripts/prove_offline.sh  independent check: no connection to the internet (.ps1: Windows) (built during the hack)
docs/assets/              Inky's moods (GIF and strip) and a screenshot of the page
AGENTS.md                 reviewer guide: every claim, its evidence, how to check it
```

## Roadmap

- **Android app** using the system usage-stats permission: full automatic tracking, no Shortcuts setup.
- **Native iOS app** with Apple's Screen Time framework to really lock apps, plus a Live Activity timer on the lock screen.
- **Away from the desk**: a private device-to-device tunnel so the phone reaches the laptop from anywhere.
- **Inky's actions as AMD GAIA tools**, and a listing in the Lemonade app marketplace.
- **Personal fine-tuning** of Gremlin-Judge on your own allow and deny decisions, on-device.

## Team

*Names and roles: see [`docs/PLAN.md`](docs/PLAN.md#roles).*

## Sources

- [r/ADHD: "an app that would call me like a personal assistant would"](https://reddit.com/r/ADHD/comments/1o01xfa)
- [AMD Lemonade](https://github.com/lemonade-sdk/lemonade)
- [AMD GAIA](https://github.com/amd/gaia)
- [AMD: Agent computers, pay once for cloud-grade intelligence](https://www.amd.com/en/blogs/2026/agent-computers-pay-once-for-cloud-grade-intelligence.html)
- [Distil Labs](https://www.distillabs.ai)
