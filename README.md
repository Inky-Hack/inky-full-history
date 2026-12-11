<p align="center">
  <img src="docs/readme/hero-notch.png" width="900" alt="Inky in the MacBook notch: black ink drips out of the notch, a small ink drop with two white eyes hangs from it, and the ink reads 'Netflix. During a Pomodoro. Daring.' next to a window titled 'Stranger Things | Netflix'">
</p>

<h1 align="center">Inky</h1>

<p align="center"><b>Open Netflix in the middle of your stats assignment, and a drop of ink drips out of your MacBook's notch and says, out loud: "Netflix. During a Pomodoro. Daring."</b></p>

<p align="center"><b><a href="https://inky-hack.github.io/inky/site/">Website</a> · <a href="docs/pitch/inky-pitch.pdf">Pitch PDF</a> · <a href="docs/video/inky-film-60s.mp4">60-second film</a> · <a href="https://github.com/Inky-Hack/inky/releases/tag/gremlin-judge-v1">Download Gremlin-Judge</a> · <a href="AGENTS.md">Reviewer guide</a></b></p>

<p align="center">
  <a href="eval/lemonade_bench.md"><img src="https://img.shields.io/badge/AMD%20Lemonade%20on%20M2-99.37%25%20on%20317%20unseen%20tasks-2ea44f" alt="Measured in AMD Lemonade on an M2: 99.37% on 317 unseen tasks"></a>
  <a href="eval/lemonade_bench.md"><img src="https://img.shields.io/badge/slips%20missed-0%20of%20127-2ea44f" alt="Slips missed: 0 of 127"></a>
  <a href="#the-result"><img src="https://img.shields.io/badge/model-510%20MB%20GGUF%2C%20offline-0f5a3e" alt="Model: 510 MB GGUF, offline"></a>
  <a href="#private-by-design"><img src="https://img.shields.io/badge/models-AMD%20Lemonade%20on%20127.0.0.1-0f5a3e" alt="Models: AMD Lemonade on 127.0.0.1"></a>
  <a href="#tests"><img src="https://img.shields.io/badge/tests-703%20Python%20%2B%202%20UI%20passing-2ea44f" alt="Tests: 703 Python and 2 UI test files passing"></a>
</p>

Inky is a focus coach that watches your laptop and your phone, judges every app switch against the task you said you'd do, and talks you back to work. Every model he uses runs in [AMD Lemonade](https://github.com/lemonade-sdk/lemonade) on our demo machine, a MacBook Air M2 with 8 GB of RAM. His voice is 649 pre-recorded clips played from disk.

Built at **LOCAL HACK | Copernicus Berlin × AMD** on 11 December 2026. Reviewing? [AGENTS.md](AGENTS.md) maps each claim to the file behind it and a command that checks it.

## The result

**The problem.** A site blocker can't help, because the same site can be the work or the slip. During a stats assignment, "Linear regression explained - YouTube" is the work. The next YouTube video may not be, and Inky's line for that one is "Ah, YouTube. Is that a lecture? It isn't, is it." (`roast_youtube_l1_02`). So every window has to be judged against the task, and keyword rules are bad at it: they miss 8 of the 15 slips in our 41-row held-out set, 53.3% ([`eval/results.md`](eval/results.md)).

**What we built.** Gremlin-Judge, a 0.8B model we fine-tuned, does that judging on the laptop. **Measured in AMD Lemonade on our demo MacBook Air M2**, on 317 tasks from 14 domains it never saw in training, it scores **99.37%** and misses **0 of 127 slips**, at 85 ms a decision and 1.3 GB of memory. On the same 317 rows Claude Opus 5.5 scores 98.74% and misses 2; keyword rules score 61.83%. It's a 510 MB file, and nothing leaves the laptop.

<p align="center"><b>Run it yourself:</b> <code>python eval/lemonade_bench.py</code> → <a href="eval/lemonade_bench.md"><code>eval/lemonade_bench.md</code></a>, every answer kept in <a href="eval/lemonade_runs"><code>eval/lemonade_runs/</code></a>.</p>

<p align="center">
  <img src="docs/readme/bench-accuracy.jpg" width="900" alt="Bar chart, accuracy on the 317-row unseen-task set: Qwen3.5-0.8B untrained 46.69%, Qwen3-32B 18-shot 93.38% (296/317), GLM-5.3 low thinking 95.27% (302/317), claude-opus-5-5 98.74% (313/317), Gremlin-Judge 99.05% (314/317)"><br>
  <sub>From our <a href="docs/pitch/inky-pitch.pdf">pitch deck</a>. This chart shows the training run's GPU measurement (99.05%); in AMD Lemonade on the M2 the same model scores 99.37%, table below. Cloud models from <a href="training/MODEL_CARD.md"><code>training/MODEL_CARD.md</code></a>.</sub>
</p>

| What | Gremlin-Judge, in AMD Lemonade on a MacBook Air M2 | claude-opus-5-5, cloud | Keyword rules | Set |
|---|---|---|---|---|
| Accuracy | **99.37%** (315/317) | 98.74% (313/317) | 61.83% | unseen tasks, 317 rows |
| Missed slips | **0.00%** (0/127) | 1.57% (2/127) | 55.12% | unseen tasks, 317 rows |
| False accusations | 1.05% (2/190) | 1.05% (2/190) | | unseen tasks, 317 rows |
| Adversarial traps | 99/100, 0 of 47 slips missed | 99/100 | 55/100 | adversarial, 100 rows |
| Our held-out set | **97.56%** (40/41), 0 of 15 slips missed | not run | 65.85% | held-out, 41 rows, never used in training |
| Valid one-word answer | 100% (1,000+ calls) | 100% | | all sets |
| Same label at any minute | 100% | not measured | | all sets, each row asked at two minutes |
| Median decision time | **85 ms** on the M2 | 1,202 ms | | unseen tasks, 317 rows |
| Size and where it runs | 509.9 MB GGUF, 1.3 GB peak memory, offline | cloud | | |

Gremlin-Judge and keyword rules: [`eval/lemonade_bench.md`](eval/lemonade_bench.md), AMD Lemonade 2026.50.10, llama.cpp on the M2's GPU. Claude Opus 5.5: the training benchmark in [`MODEL_CARD.md`](training/MODEL_CARD.md) on the same 317 and 100 rows. Trained with LoRA on 6,000 examples.

## What it does

1. You tap an NFC tag and tell Inky your task, by holding ⌥Space or typing it: *"stats assignment, two Pomodoros."*
2. Inky follows the front window on the Mac and the apps you open on your iPhone, and Gremlin-Judge decides whether each one fits that task.
3. When it doesn't, Inky says so in a dry British voice, gets crosser each time, and from level 2 minimises the window or sends the phone back to his page.

## How it feels

A session on a statistics assignment. Inky teases you about the choice and doesn't lock anything away. Every line below is a real clip from [`tools/voice_library/lines.json`](tools/voice_library/lines.json), with its id, so you can find it and play it.

<table>
<tr>
<td width="50%"><img src="docs/readme/ramp-0-calm.jpg" alt="Calm: only two white eyes peek out under the notch, with a thin green timer line"></td>
<td width="50%"><img src="docs/readme/ramp-1-nudge.jpg" alt="Level 1: ink drips out of the notch with the line 'Netflix. During a Pomodoro. Daring.' and Inky hangs from the drip, next to a window titled 'Stranger Things | Netflix'"></td>
</tr>
<tr>
<td><b>Watching.</b> Two eyes under the notch and a green timer line. Until the grace period runs out, he only looks.</td>
<td><b>Level 1, the nudge.</b> 8 seconds off task on the laptop (10 on the phone) and the ink spills.</td>
</tr>
<tr>
<td><img src="docs/readme/ramp-2-personal.jpg" alt="Level 2: a bigger ink spill with an angrier Inky and the line 'Netflix again. Are you still watching? Yes. Sadly.'"></td>
<td><img src="docs/readme/ramp-3-nuclear.jpg" alt="Level 3: a large ink panel splashes over a dimmed screen with ink stains around it, an angry Inky, and the line 'Right. Pause it. Close it. Work. Now.'"></td>
</tr>
<tr>
<td><b>Level 2, personal.</b> Still off task after 60 seconds, or a second slip. The window gets minimised.</td>
<td><b>Level 3, nuclear.</b> A third slip, or 3 minutes in one off-task stretch on the laptop. A drop falls and splashes ink across the screen.</td>
</tr>
</table>

<sub>Stills from the notch's built-in preview (`Inky --render-notch`), rendered offscreen through the real notch views. For these we swapped the preview's scripted lines and window title for the three Netflix clips in the table below. The grey last word is ink still drying.</sub>

| Moment | You hear | Clip |
|---|---|---|
| Tap the tag | "What are we working on?" | `greeting_01` |
| You say "stats assignment" | "Statistics. Lovely. I'll be watching, quietly." | `task_ack_stats_01` |
| "Linear regression explained - YouTube" | Nothing. It's on task, so he stays quiet. | |
| Netflix, level 1 | "Netflix. During a Pomodoro. Daring." | `roast_netflix_l1_01` |
| Netflix again, level 2 | "Netflix again. Are you still watching? Yes. Sadly." | `roast_netflix_l2_01` |
| Still there, level 3 | "Right. Pause it. Close it. Work. Now." | `roast_netflix_l3_01` |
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

### The web page

The same session on Inky's web page ([`ui/`](ui/index.html)). It runs on the laptop, and the phone gets sent to it from level 2.

<table>
<tr>
<td width="50%"><img src="docs/readme/ui-level2-proof.jpg" alt="Inky's web page at level 2: TikTok opened on the phone is marked off task, the patience bar shows Nudge and Personal filled, and the proof panel reads 0 internet connections, 128 local AI calls"></td>
<td width="50%"><img src="docs/readme/ui-level3-nuclear.jpg" alt="Inky's web page at level 3: the page turns dark and Inky is furious, with ink splatter around him; the timer reads 02:02"></td>
</tr>
<tr>
<td><b>Level 2.</b> TikTok on the phone, judged off task. The patience bar fills, and the proof panel counts Lemonade calls and internet connections.</td>
<td><b>Level 3.</b> The page goes dark and Inky splatters.</td>
</tr>
<tr>
<td><img src="docs/readme/ui-quit-bargain.jpg" alt="The quit bargain: Inky winks, a 25-second countdown asks 'Five more minutes?' because 'I'm bored' didn't convince him, with buttons 'Fine, five more' and 'Quit anyway'"></td>
<td><img src="docs/readme/voice-library.jpg" alt="The voice library page: 649 recorded, 649 lines, 52 occasions, 37:01 of audio, with the greeting clips listed and playable"></td>
</tr>
<tr>
<td><b>Quitting.</b> "I'm bored" didn't convince him, so he offers a deal with a countdown.</td>
<td><b>The voice library.</b> All 649 clips, by occasion, playable in <a href="docs/voice-library.html"><code>docs/voice-library.html</code></a>.</td>
</tr>
</table>

<sub>Web page shots use the page's mock mode (`ui/index.html?mock=l2`, `l3`, `bargain-guilt`), so the timer and the proof panel numbers are sample values. In a real session the panel reads <code>GET /proof</code>. Captured with headless Chrome from a static server.</sub>

The timings are in [`server/config.py`](server/config.py), and `scripts/run.sh --demo` shrinks them so a whole session fits in 3 minutes.

## What makes this hard

**Relevance beats platform.** The same site can be on task or off task. During a stats assignment, "Linear regression explained - YouTube" is the work; another YouTube video gets "Ah, YouTube. Is that a lecture? It isn't, is it." (`roast_youtube_l1_02`). During biology revision, "The Krebs Cycle Rap (mnemonic) - YouTube" is on task. So the judge reads the task and the title together, following the label policy in [`training/OBJECTIVE.md`](training/OBJECTIVE.md). The held-out set is built from these pairs, and it's where keyword rules miss 53.3% of slips ([`eval/results.md`](eval/results.md)).

**The phone gives almost nothing.** iOS tells a Shortcut which app opened and nothing else: no title, no URL. So phone rows are judged by app (rule 8 in [`OBJECTIVE.md`](training/OBJECTIVE.md)), the phone gets a longer grace period (10 s against 8 s on the laptop, [`server/config.py`](server/config.py)), and the laptop does the talking for both ([`phone/SHORTCUTS.md`](phone/SHORTCUTS.md)).

**The minute must not change the verdict.** The judge gets the session minute, because the roast uses it ("TikTok? Minute 4?"). A small model can easily learn "late in the session means slipping". Rule 9 says it mustn't, and the model card checks it: the same label at 4 different minutes on all 460 rows, 1,840 calls, 100%.

**Unclear means neutral.** A false accusation costs more than a missed slip, because it loses the user's trust. Empty titles, new tabs and loading pages are `neutral` (rule 1), and a judge call that fails or times out counts as `neutral` too ([`server/judge.py`](server/judge.py)).

**The anger ramp has to be fair.** Grace periods, three levels, deals with a timer, a gentle mode after "rough day", and no roasting a window that's already hidden or gone. All of it is one state machine, [`server/session.py`](server/session.py), with 99 tests of its own in [`tests/test_session.py`](tests/test_session.py).

**Quitting needs a reason.** Ending early opens a bargain. Inky asks why; Qwen3.5-4B (after a quick rule check) decides whether the reason is fair ("my sister is locked out") or weak ("I'm bored"). Fair reasons end the session with no guilt. Weak ones get a five-minute counter-offer, and if the judgement fails, the reason counts as weak.

What else it took:

| Piece | What it does | Where |
|---|---|---|
| 703 Python tests | Prompts 215, voice library 143, watcher 127, session 99, judge 50, and the rest; none can reach a real Lemonade | `python -m pytest -q`, [`tests/`](tests/) |
| 60 Swift tests | Notch, debounce, minimise, title rules, overlay | `cd mac && swift test`, [`mac/Tests/`](mac/Tests/InkyCoreTests/) |
| The GGUF fix | Our trained GGUF declared a layer it had no weights for, so Lemonade wouldn't load it. The fix rewrites the header and copies the weights byte for byte | [`tools/fix_gguf_mtp.py`](tools/fix_gguf_mtp.py) |
| 649-clip voice library | Picks the most specific clip for each moment, never repeats one in a session while an unused one fits, and falls back to the least recently used | [`server/library.py`](server/library.py) |
| Offline proof | Counts every model call and sorts every live connection; the shell check uses the system's own `lsof` | [`server/ledger.py`](server/ledger.py), [`scripts/prove_offline.sh`](scripts/prove_offline.sh) |

## The numbers

The numbers come from three test sets, and each row says which.

Our held-out set, [`training/heldout_eval.jsonl`](training/heldout_eval.jsonl), has 41 rows, most of them deliberately ambiguous (same site, opposite verdicts). None of its (task, app, title) triples appear in the 43 training seeds; the one-liner below checks that. The 6,000 generated training rows aren't in the repo, so for those you have the model card's word that the held-out file was never read during data generation or training.

The training session's unseen-task set has 317 rows over 14 task domains that weren't in training, and its adversarial set has 100 rows aimed at the hardest boundary cases. Both were built during training ([`training/MODEL_CARD.md`](training/MODEL_CARD.md)); we copied them to [`eval/sets/`](eval/sets) and re-ran all four sets in AMD Lemonade on the demo Mac with [`eval/lemonade_bench.py`](eval/lemonade_bench.py).

```bash
python -c "import json;r=lambda p:[json.loads(l) for l in open(p,encoding='utf-8') if l.strip()];k=lambda x:(x['task'].lower(),x['app'].lower(),x['title'].lower());print(len({k(x) for x in r('training/seed_examples.jsonl')}&{k(x) for x in r('training/heldout_eval.jsonl')}))"   # prints 0
```

| Judge | Set | Accuracy | False accusations | Missed slips | Source |
|---|---|---|---|---|---|
| Keyword rules | held-out, 41 rows | 65.9% (27/41) | 11.5% (3/26) | 53.3% (8/15) | [`eval/results.md`](eval/results.md) |
| **Gremlin-Judge, AMD Lemonade on M2** | held-out, 41 rows | **97.56%** (40/41) | 3.85% (1/26) | **0.00%** (0/15) | [`eval/lemonade_bench.md`](eval/lemonade_bench.md) |
| **Gremlin-Judge, AMD Lemonade on M2** | unseen-task, 317 rows | **99.37%** (315/317) | 1.05% (2/190) | **0.00%** (0/127) | [`eval/lemonade_bench.md`](eval/lemonade_bench.md) |
| **Gremlin-Judge, AMD Lemonade on M2** | adversarial, 100 rows | **99.00%** (99/100) | 1.89% (1/53) | **0.00%** (0/47) | [`eval/lemonade_bench.md`](eval/lemonade_bench.md) |
| Gremlin-Judge, training run (L4 GPU, llama-server) | unseen-task, 317 rows | 99.05% (314/317) | 1.05% (2/190) | 0.79% (1/127) | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |
| claude-opus-5-5 | unseen-task, 317 rows | 98.74% (313/317) | 1.05% (2/190) | 1.57% (2/127) | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |
| Qwen3.5-0.8B, untrained | unseen-task, 317 rows | 46.69% | not reported | not reported | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |
| Gremlin-Judge | adversarial, 100 rows | 99.00% (99/100) | 1.89% (1/53) | 0.00% (0/47) | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |
| claude-opus-5-5 | adversarial, 100 rows | 99.00% (99/100) | not reported | not reported | [`training/MODEL_CARD.md`](training/MODEL_CARD.md) |

The one held-out row Gremlin-Judge gets wrong: for "Prepare slides for Monday's marketing pitch" it calls "Free teamwork stock photos - Unsplash" `off_task`; the truth is `on_task`. Reproduce every row above with `python eval/lemonade_bench.py` (Lemonade running, about 3 minutes on the M2).

A false accusation is an `on_task` or `neutral` activity judged `off_task`. A missed slip is an `off_task` activity judged anything else. Our targets are 5% and 15% ([`training/OBJECTIVE.md`](training/OBJECTIVE.md)).

<p align="center">
  <img src="docs/readme/bench-errors.jpg" width="900" alt="Three cards on the 317-row unseen-task set: false accusations 1.05% (2/190) for both Gremlin-Judge and claude-opus-5-5; missed slips 0.79% (1/127) for Gremlin-Judge and 1.57% (2/127) for claude-opus-5-5; median decision time 40.3 ms for Gremlin-Judge on an L4 GPU and 1,202 ms for claude-opus-5-5 in the cloud"><br>
  <sub>Slide 11 of the <a href="docs/pitch/html/index.html">pitch deck</a>, cropped. Errors from the 317-row unseen-task set. The 40.3 ms is on the training session's L4 GPU; in AMD Lemonade on the MacBook Air M2 the median is 85 ms ([`eval/lemonade_bench.md`](eval/lemonade_bench.md)).</sub>
</p>

Keyword rules miss 8 of the 15 slips in the held-out set, because a site's name says little about what you're doing on it. Three of the 14 rows they got wrong, from [`eval/results.md`](eval/results.md):

| Task | Window | Truth | Keyword rules said |
|---|---|---|---|
| biology exam revision: cell respiration | The Krebs Cycle Rap (mnemonic) - YouTube | `on_task` | `off_task` |
| File my tax return | Cheap flights to Lisbon - Google Flights | `off_task` | `on_task` |
| Prepare slides for Monday's marketing pitch | Notion: Habit tracker 2026 | `off_task` | `on_task` |

Gremlin-Judge is Qwen3.5-0.8B, fine-tuned with LoRA on 6,000 examples and quantised to a 510 MB GGUF (Q4_K_M). It answers with exactly one word: `on_task`, `off_task` or `neutral`. The model card has the training details and the other candidates we tried.

## Private by design

Inky sees app names and window titles. That's a diary of your day, so it stays on the desk.

| Claim | Backed by | Check it |
|---|---|---|
| Inky only reads the front app's name and window title, never the screen or camera | [`watcher/laptop.py`](watcher/laptop.py) and the Swift watcher in [`mac/`](mac/README.md); the phone only sends an app name ([`phone/SHORTCUTS.md`](phone/SHORTCUTS.md)) | `curl http://127.0.0.1:8000/state` shows exactly what Inky sees |
| Every model call goes to Lemonade on this laptop | [`server/lemonade.py`](server/lemonade.py) is the only model client; [`server/config.py`](server/config.py) points it at `127.0.0.1:13305` | `grep -l 'httpx.Client' server/*.py` prints only `server/lemonade.py` |
| No connection leaves the desk | [`server/ledger.py`](server/ledger.py) counts every Lemonade call and sorts every live connection into loopback, local network or internet; the page shows it live | `scripts/prove_offline.sh --watch` uses the system's own `lsof` and prints `PASS` or `FAIL` |
| The voice is files on disk | 649 mp3 clips in [`assets/voice/posh_josh/`](assets/voice/posh_josh/index.json), played with `afplay` ([`server/voice.py`](server/voice.py)) | Switch the Wi-Fi off and start a session |

One thing used the cloud, once, while we were building: we generated Inky's 649 lines with ElevenLabs ("Posh Josh", `eleven_v4` with emotion tags like `[deadpan]`). That step only ever saw our script. [`tools/voice_library/generate.md`](tools/voice_library/generate.md) has the exact steps, and [`server/library.py`](server/library.py) picks a clip for each moment at runtime. If you'd rather have no recorded voice at all, `INKY_VOICE_SOURCE=tts` brings back the older path: Qwen3.5-4B writes each line and Kokoro speaks it, both in Lemonade.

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

## Built in one day

Every commit is from 11 December 2026. Times are commit times from `git log --format='%ad %s' --date=format:%H:%M --reverse`; the subjects are copied as written. A selection of the 32:

| Time | Commit |
|---|---|
| 10:55 | Add Gremlin pitch README, build plan and Gremlin-Judge training objective |
| 12:42 | Stubs for every shared contract, config with demo mode, mock Lemonade |
| 12:50 | Judge (prompted, gremlin, rules) with cache, and the held-out eval |
| 12:54 | Session state machine: grace, slips, escalation, phone verdicts, talk-back, bargain, report |
| 12:56 | Laptop watcher, minimiser, replay scenarios, iPhone Shortcuts guide, Windows scripts |
| 13:08 | Inky web UI: 13 emotions, anger ramp, timer, activity chip, push-to-talk WAV, report card |
| 13:31 | Review fixes: minimise only the expected window, away event, 127.0.0.1, no 'minute 0' |
| 13:55 | Mac-first: the demo runs on a MacBook (M2) with AMD Lemonade on Metal |
| 13:58 | Quitting is hard: Inky asks why, releases fair reasons, guilt-trips weak ones |
| 14:00 | Inky.app: native macOS menu-bar app with the floating Inky overlay |
| 14:00 | Proof panel, offline proof, Inky's moods in the README, reviewer guide |
| 14:07 | Security: no wildcard CORS, only laptop and phone devices |
| 14:49 | Wire in the trained Gremlin-Judge; record Posh Josh as Inky's voice |
| 14:49 | Inky in the notch: Island, Ink spill and Peek morph styles |
| 14:54 | Tests can never reach a real Lemonade |
| 15:39 | Pitch deck draft, Gremlin-Judge GGUF fix, Posh Josh line plan |
| 15:45 | Inky speaks in Posh Josh: 649 pre-recorded lines for every moment |
| 16:05 | HTML pitch deck: 15 offline slides with the ink notch |

## Quick start

macOS on Apple Silicon:

```bash
scripts/setup.sh           # installs AMD Lemonade (brew cask, asks for your password), .venv, models
scripts/setup.sh --smoke   # optional, once: loads each model and checks it answers
cd mac && ./build.sh && cd ..   # optional: builds Inky.app (the notch, ⌥Space, the native watcher)
scripts/run.sh --demo      # Lemonade + Inky with 3-minute Pomodoros, prints the phone URL
```

The Gremlin-Judge GGUF (510 MB) is too big for git, so it's a [release download](https://github.com/Inky-Hack/inky/releases/tag/gremlin-judge-v1) (SHA-256 `5ee1004c…f5ee`, header already fixed):

```bash
gh release download gremlin-judge-v1 -R Inky-Hack/inky -D training/models
```

It goes at `training/models/gremlin-judge.gguf`; `scripts/setup.sh` points Lemonade's `extra_models_dir` there. Without it, `GREMLIN_JUDGE=prompted scripts/run.sh --demo --no-app` uses Qwen3.5-4B as the judge. (`--no-app` matters here: Inky.app is opened by macOS and doesn't inherit your shell's variables.)

Without Lemonade at all, a mock stands in for every model:

```bash
python -m uvicorn tools.mock_lemonade:app --port 13305
python -m uvicorn server.main:app --port 8000
```

### Tests

```bash
python -m pytest -q                                   # 703 passed in 8.1 s on the demo Mac, 11 Dec 2026
node --test tests/test_ui_overlay.mjs tests/test_ui_wav.mjs   # UI: 2 test files, both pass
cd mac && swift test                                  # 60 Swift tests (not re-run today)
```

The tests can't reach a real Lemonade: they run against stubs and the mock.

## What we didn't test

- Claude Opus 5.5 on our 41-row held-out set (we only have its numbers from the training benchmark).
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
docs/                        build plan, pitch deck, voice library page, Inky's images
tests/                       Python and UI tests
```

The app was called Gremlin before it was called Inky, which is why the environment variables start with `GREMLIN_` and the model is Gremlin-Judge.
