# Inky

**A personal trainer for your attention span.** Inky is a small drop of ink with two white eyes that lives on your laptop, watches what you do on your laptop *and* your phone, and talks you back to work out loud. The decisions are made by our own trained model. Everything runs on-device on AMD Lemonade.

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
| **Cost** | An agent that judges every app switch all day would cost real money in cloud tokens. On an AMD AI PC you pay once for the laptop. That's AMD's "agent computer" idea ([AMD](https://www.amd.com/en/blogs/2026/agent-computers-pay-once-for-cloud-grade-intelligence.html)). |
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
  subgraph LAPTOP["AMD Ryzen AI laptop"]
    WW["Window watcher<br/>app + window title"]
    PTT["Push-to-talk mic"]
    SRV["Inky server (FastAPI)<br/>session, Pomodoro, escalation,<br/>grace periods, allowlist, memory"]
    subgraph LEM["AMD Lemonade on localhost"]
      J["Gremlin-Judge<br/>on_task / off_task / neutral"]
      R["Qwen3.5-4B<br/>writes the roast"]
      STT["Whisper<br/>speech to text"]
      TTS["Kokoro<br/>Inky's voice"]
    end
    UI["Inky web UI<br/>timer, mood, report card"]
    MIN["Window minimiser"]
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

| Component | Served by | Target device | Why |
|---|---|---|---|
| Gremlin-Judge | AMD Lemonade (`/api/v1/chat/completions`) | CPU or iGPU | Runs on every app switch; small enough to be instant |
| Roast writer: Qwen3.5-4B | AMD Lemonade (`/api/v1/chat/completions`) | iGPU (llama.cpp) | Creative lines only after a slip |
| Speech to text: Whisper | AMD Lemonade (`/api/v1/audio/transcriptions`) | NPU on Windows Ryzen AI; GPU or CPU otherwise | Push-to-talk excuses |
| Inky's voice: Kokoro | AMD Lemonade (`/api/v1/audio/speech`) | CPU | The roast, out loud |

One local server, four models, three kinds of AI (classification, generation, speech both ways), all on one laptop. The phone is a remote control for that laptop, which is the "your PC is your private AI server" idea that Lemonade is built around ([Lemonade](https://github.com/lemonade-sdk/lemonade)).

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

## Reviewer's guide

| If you're judging... | Look at |
|---|---|
| **Innovation** | The insight (relevance, not blocklists); one brain, two devices, no phone app; enforcement by voice and action |
| **Technical depth** | Gremlin-Judge and its held-out evaluation; the two-model split; the cross-device event contract; the session state machine |
| **Use of AMD tech** | Every model served locally by AMD Lemonade; the laptop as a private AI server; an internet-off demo |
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
watcher/                  laptop active-window watcher and window minimiser              (built during the hack)
ui/                       Inky web UI, also usable on the phone                       (built during the hack)
phone/                    iPhone Shortcuts setup guide                                   (built during the hack)
eval/                     comparison script: rules vs 4B vs Gremlin-Judge                (built during the hack)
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
