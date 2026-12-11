# Inky: build plan

**Goal at 17:15:** a live demo where a teammate opens TikTok, the phone in their hand talks back and jumps away, the laptop Inky roasts a YouTube tab while leaving the lecture video alone, and a table proves our own model judges distraction better than keyword rules and faster than a general model. Every model runs in AMD Lemonade on one MacBook, with the internet off.

This is the how. The what-and-why is in the [README](../README.md). The model's objective is separate, in [`training/OBJECTIVE.md`](../training/OBJECTIVE.md).

**How to use this plan:** each of the four people owns one workstream (A–D). Each workstream is a list of steps, and each step has a **Done when** you can check in 10 seconds. Everyone builds against the [shared contracts](#shared-contracts) with stubs, so nobody waits for anybody. Everything is joined at three checkpoints: **13:00, 14:00, 15:00**.

---

## Contents

1. [Scope](#scope)
2. [Roles](#roles)
3. [Setup (12:00–12:20)](#setup-1200-1220)
4. [Repo layout](#repo-layout)
5. [Shared contracts](#shared-contracts)
6. [Behaviour rules (the numbers)](#behaviour-rules-the-numbers)
7. [Workstream A: watchers and enforcement](#workstream-a-watchers-and-enforcement)
8. [Workstream B: brain](#workstream-b-brain)
9. [Workstream C: voice](#workstream-c-voice)
10. [Workstream D: UI and pitch](#workstream-d-ui-and-pitch)
11. [Timeline](#timeline)
12. [Checkpoints](#checkpoints)
13. [Demo script](#demo-script)
14. [Risks](#risks)
15. [Judge Q&A](#judge-qa)

---

## Scope

### In: the core loop

| # | Feature | Owner | Done when |
|---|---|---|---|
| 1 | Laptop watcher | A | Every change of the front window reaches the server with app and clean title |
| 2 | Phone watcher | A | Opening a chosen iPhone app reaches the laptop within 1 s |
| 3 | Judge | B | Every activity gets `on_task` / `off_task` / `neutral` (prompted 4B first, Gremlin-Judge at 15:00 if it passes) |
| 4 | Roast | C | A slip produces one line naming the app, the minute and the task |
| 5 | Voice out | C | The line is spoken on the laptop speaker and on the phone |
| 6 | Escalation + enforcement | B + A | Level 2 minimises the laptop window and bounces the phone |
| 7 | Push-to-talk | C + D | An excuse gets a spoken reply; "it's for the lecture" allows that title |
| 8 | NFC tag | A | A tap starts and ends the session and switches Focus mode |
| 9 | Pomodoro, break, bargain, report | B + D | Strict on work, quiet on breaks, haggles on early quit, reads a report card |
| 10 | Comparison table | B | Rules vs prompted 4B vs Gremlin-Judge on `heldout_eval.jsonl` |

### If time (only after the 15:00 freeze passes)

- Inky's face changes with mood (calm, grumpy, furious, proud).
- Break-unlock quiz: one spoken question about the task before the break starts.

### Cut on purpose

Apple Watch, messages to an accountability friend, extra personalities, languages other than English, streaks, a native iOS app, Live Activities, camera or screenshot input.

---

## Roles

| Role | Owns | Name |
|---|---|---|
| **A. Watchers + enforcement** | Mac window watcher and minimiser (Inky.app, with the Python fallback), iPhone Shortcuts, NFC tag, Focus mode, the phone network link | |
| **B. Brain** | Inky server, state machine, judge, escalation, memory, allowlist, evaluation, swapping in Gremlin-Judge | |
| **C. Voice** | Speech to text, text to speech, the roast and talk-back prompts, latency | |
| **D. UI + pitch** | Web UI (laptop and phone), push-to-talk button, comparison slide, demo script, backup video, the pitch | |

Whoever starts the Gremlin-Judge training (from `training/OBJECTIVE.md`) does it at 12:00 and goes back to their workstream. Training never blocks anyone.

---

## Setup (12:00–12:20)

Everything runs on **one demo MacBook (Apple M2, 8 GB, macOS)**. Other laptops are for writing code; pull and run on the demo Mac at every checkpoint.

`scripts/setup.sh` does steps 1 and 2 and is safe to run twice. `scripts/setup.sh --smoke` also loads each model once and tests it. The steps below are what it does, for when something needs doing by hand.

### 1. Lemonade (C does this, everyone needs it)

AMD Lemonade runs on Apple Silicon: llama.cpp, whisper.cpp and Kokoro all on the Metal GPU. It serves an OpenAI-compatible API at `http://127.0.0.1:13305/api/v1`.

```bash
brew install --cask lemonade-server     # a .pkg: macOS asks for your password. Installs `lemonade` (CLI) and `lemond` (server)
lemonade status                         # "Server is running on port 13305"
nohup lemond >/tmp/lemond.log 2>&1 &    # only if status says it isn't running (or open the Lemonade app)
lemonade pull Qwen3.5-4B-GGUF           # prompted judge + roast writer, 3.6 GB
lemonade pull Whisper-Base              # speech to text, 0.15 GB
lemonade pull kokoro-v1                 # text to speech, 0.35 GB
lemonade config set max_loaded_models=2
lemonade config set extra_models_dir="$HOME/inky/models"   # Gremlin-Judge goes here (B5)
lemonade list --downloaded
```

**`max_loaded_models=2` is not optional.** The default is 1 model per type, so once Gremlin-Judge is in, it and the roast writer would unload each other on every slip and each decision would take seconds. With 2, both language models stay in memory.

Smoke test (it loads the models, so run it once, not while someone is demoing):

```bash
curl http://127.0.0.1:13305/api/v1/chat/completions -H "Content-Type: application/json" -d '{"model":"Qwen3.5-4B-GGUF","messages":[{"role":"user","content":"Say hi in five words"}],"enable_thinking":false,"max_tokens":20}'
curl http://127.0.0.1:13305/api/v1/audio/speech -H "Content-Type: application/json" -d '{"model":"kokoro-v1","input":"Statistics, is it? Lovely.","voice":"bm_fable","response_format":"wav"}' -o test.wav && afplay test.wav
```

**Done when** both commands answer and `test.wav` plays.

### 2. Python

```bash
uv venv --python 3.12 .venv         # or: python3 -m venv .venv
uv pip install --python .venv/bin/python -r requirements.txt    # or: .venv/bin/pip install -r requirements.txt
```

No pywin32 on the Mac. `afplay` (built into macOS) plays Inky's voice, so no audio library is needed.

### 3. RAM on 8 GB

Everything shares the M2's 8 GB of unified memory: Qwen3.5-4B (3.6 GB on disk, more once loaded with its context cache), Gremlin-Judge (about 0.5–1 GB), Whisper-Base, Kokoro, Python and a browser. That fits, but only just.

- Close everything you don't need for the demo (Docker, Xcode, extra browser windows).
- If the Mac swaps or a model fails to load, switch to the 2B model. Nothing else changes:
  ```bash
  lemonade pull Qwen3.5-2B-GGUF             # 2.0 GB
  export GREMLIN_ROAST_MODEL=Qwen3.5-2B-GGUF  # the prompted judge follows it
  scripts/run.sh --demo
  ```

### 4. Phone link (A)

The phone must reach `http://<mac-ip>:8000`.

1. Try the networks in this order and keep the first that works:
   - **iPhone Personal Hotspot**, with the Mac joined. The Mac gets a `172.20.10.x` address.
   - **The same hotspot over a USB cable** (iPhone plugged into the Mac). Immune to a crowded room's Wi-Fi.
   - **Mac Internet Sharing** (System Settings > General > Sharing). It only shares Wi-Fi out from a wired connection in, so it needs an Ethernet adapter. The Mac is usually `192.168.2.1`.
   - **Venue Wi-Fi.** It often blocks device-to-device traffic.
2. Find the Mac's IP with `ipconfig getifaddr en0` (Wi-Fi). `scripts/run.sh` prints every address with the phone URL.
3. If the macOS firewall is on, click **Allow** when macOS asks whether Python (or Inky) may accept incoming connections. Missed it: System Settings > Network > Firewall > Options, set it to allow.
4. Test it with a one-action Shortcut: *Get Contents of URL* `http://<mac-ip>:8000/ping`. Accept the "Local Network" prompt.

**Done when** the Shortcut gets `{"ok": true}` back. Write the IP on the whiteboard; every Shortcut uses it.

### 5. macOS permissions (one time)

- **Accessibility** for Inky.app: System Settings > Privacy & Security > Accessibility > switch on Inky. That one grant lets it read window titles and minimise windows. Without it Inky only sees app names and can't enforce.
- Running the Python fallback instead (`scripts/run.sh --no-app`)? Then the terminal app (Terminal or iTerm) needs that Accessibility switch, and macOS asks once to let it control System Events: click **OK**.
- **Microphone** for the browser, the first time you hold push-to-talk.

### 6. Repo

`git pull`, create the folders in [Repo layout](#repo-layout), and commit the stubs from [Shared contracts](#shared-contracts) **by 12:20**.

---

## Repo layout

```
server/
  main.py         FastAPI app: endpoints, serves ui/, background tick        (B)
  session.py      state machine, timers, escalation, allowlist, memory       (B)
  judge.py        judge(): rules | prompted | gremlin, with cache           (B)
  config.py       timings, model names, demo mode                            (B)
  lemonade.py     thin httpx client: chat(), transcribe(), speech()          (C)
  voice.py        speak() on the Mac (afplay), transcribe() for push-to-talk (C)
  prompts.py      roast and talk-back prompts                                (C)
mac/
  Inky.app        menu-bar app: starts the server, watches the front window
                  natively (Accessibility API), serves /minimise on :8765     (A)
watcher/
  laptop.py       fallback window watcher (osascript), posts /event          (A)
  enforce.py      minimise_foreground(): asks Inky.app, else osascript       (A)
scripts/
  setup.sh        one-time setup on the Mac                                  (A)
  run.sh          starts Lemonade, then Inky.app or the Python fallback      (A)
ui/
  index.html      Inky page for laptop and phone                          (D)
  app.js          polling, push-to-talk, WAV encoding                        (D)
phone/
  SHORTCUTS.md    exact Shortcuts and automations, step by step              (A)
eval/
  rules.py        keyword baseline                                           (B)
  run_eval.py     scores all judges on training/heldout_eval.jsonl           (B)
  results.md      the table that goes in the README and on the slide         (B)
```

Run it: `scripts/run.sh --demo`. Without Inky.app that's `uvicorn server.main:app --host 0.0.0.0 --port 8000` in one terminal and `.venv/bin/python watcher/laptop.py` in another.

---

## Shared contracts

These are fixed at 12:15. Build against them, with stubs, until the real parts arrive. Change them only by telling the whole team.

### Activity event

Sent by the laptop watcher (`POST /event`) and built by the server from phone calls:

```json
{"device": "laptop", "app": "Chrome", "title": "MrBeast: I Survived 7 Days In An Abandoned City - YouTube", "ts": "2026-12-11T14:12:03"}
```

- `app`: a friendly name (`Chrome`, `Code`, `Word`, `Spotify`, `Discord`...), not `chrome.exe`.
- `title`: the window title **with the browser's suffix removed** (` - Google Chrome`, ` - Microsoft Edge`, ` — Mozilla Firefox`). The training data uses `Page - Site` titles, so the watcher must match it.
- Phone events always have `"title": ""`.

### Python functions

```python
# server/judge.py (B). Stub: return "neutral"
def judge(task: str, device: str, app: str, title: str, minute: int) -> str: ...   # "on_task" | "off_task" | "neutral"

# server/prompts.py + lemonade.py (C). Stubs: return f"{ctx['app']}? Really?" and {"reply": "Nice try.", "intent": "chat", "deal_minutes": None}
def write_roast(ctx: dict) -> str: ...
def talk_back(ctx: dict, said: str) -> dict: ...   # {"reply": str, "intent": "excuse"|"allow"|"deal"|"rough_day"|"chat", "deal_minutes": int|None}

# server/voice.py (C). Stubs: print(text) and return ""
def speak(text: str) -> None: ...        # non-blocking, laptop speaker
def transcribe(wav: bytes) -> str: ...

# watcher/enforce.py (A). Stub: print("minimise") and return False
def minimise_foreground(expect_app: str | None = None, expect_title: str | None = None) -> bool: ...   # True only if that window really went
```

### HTTP endpoints (server, port 8000)

| Endpoint | Caller | Returns |
|---|---|---|
| `GET /ping` | Setup test | `{"ok": true}` |
| `POST /event` | Laptop watcher | `{"label": "..."}` |
| `POST /toggle` | NFC Shortcut, UI button | `{"focus": "on" or "off", "say": "..."}` |
| `GET /phone?app=TikTok&event=open` | Phone automation | `{"wait": 10}` |
| `GET /phone/verdict?app=TikTok` | Phone automation, after the wait | `{"say": "...", "action": "none" or "bounce"}` |
| `GET /phone?app=TikTok&event=close` | Phone automation | `{"ok": true}` |
| `POST /talk` | UI push-to-talk (multipart `audio` WAV, or form field `text`) | `{"heard": "...", "reply": "..."}` |
| `POST /demo?on=1` | UI | Switches to demo timings |
| `GET /state` | UI, every 500 ms | See below |

`GET /state`:

```json
{
  "phase": "idle | awaiting_task | focus | break | bargain | report",
  "task": "Statistics assignment",
  "pomodoro": {"index": 1, "total": 2, "seconds_left": 1234},
  "activity": {"device": "laptop", "app": "Chrome", "title": "...", "label": "off_task"},
  "level": 0,
  "mood": "calm | grumpy | furious | proud",
  "last_line": "MrBeast is not on the syllabus.",
  "supportive": false,
  "report": null
}
```

---

## Behaviour rules (the numbers)

All of these live in `server/config.py`. **Demo mode** swaps in the right-hand column so the demo fits in 3 minutes.

| Setting | Normal | Demo |
|---|---|---|
| Pomodoro / break | 25 / 5 min | 3 / 1 min |
| Laptop grace (off_task before Inky reacts) | 8 s | 4 s |
| Phone grace (the Shortcut's *Wait*) | 10 s | 5 s |
| Level 1 → 2 | 60 s still off task, or 2nd slip in the Pomodoro | 15 s, or 2nd slip |
| Level 2 → 3 | 3 min off task, or 3rd slip | 30 s, or 3rd slip |
| Praise after returning to on_task | at most once a minute | same |
| Bargain window (tap again to really quit) | 20 s | same |

Rules:

- **Only `off_task` starts a grace period.** `on_task` and `neutral` never trigger anything. `neutral` pauses the off-task clock without resetting the slip count.
- **A slip** is an `off_task` activity that lasts past the grace period. Each slip raises the level by one, up to 3. Going back on task ends the slip; the level drops to 0 after a clean 5 minutes (1 in demo mode).
- **The allowlist beats the judge.** A title (or phone app) allowed by talk-back is `on_task` for the rest of the session.
- **During a break**, nothing is judged. If the break runs 2 minutes over, Inky calls you back.
- **During a deal** ("two more minutes"), roasts pause for that many minutes, then the current activity is judged again.
- **Supportive mode** (after "rough day"): the same rules, kinder lines.

---

## Workstream A: watchers and enforcement

### A1. Mac window watcher (Inky.app, fallback `watcher/laptop.py`), by 12:50

Follow the front window and post to `/event` whenever the app **or the title** changes (switching YouTube videos inside one tab is the main case). A change only counts once it has held for about 1 s, so tab flicker and "Loading..." don't reach the judge.

- **Inky.app** (`mac/`) does it natively with the Accessibility API: the frontmost app, then its focused window's title.
- **Fallback** when the app isn't running: `watcher/laptop.py`, polling `osascript` (System Events) every 500 ms. Same event, same title cleaning.
- Titles are cleaned to the `Page - Site` form the training data uses. Inky's own windows (the app, the page, terminals titled Inky) are never activity; holding Inky's page in front posts one `away` event, judged neutral.

**Done when** switching between three windows prints three clean events in the server log.

### A2. Minimiser (`watcher/enforce.py`), by 14:30

`minimise_foreground(expect_app, expect_title)` minimises the front window only if it is still the one the server judged, and returns True only if it really went.

1. It asks Inky.app first: `POST http://127.0.0.1:8765/minimise` with `{"expect_app", "expect_title"}`, answer `{"minimised": true|false}`, 1.5 s timeout.
2. If nothing listens on 8765 (Inky.app not running), it reads the front window through `osascript`, checks it matches, and sets `AXMinimized` on it through System Events.

It never minimises Inky itself, never raises, and `GREMLIN_ENFORCE=0` turns it off. The server calls it directly (same machine) at level 2, and on every new off-task window at level 3.

**Done when** calling it with YouTube in front leaves the previous window showing.

### A3. Phone automations (write them up in `phone/SHORTCUTS.md`), by 13:45

Shortcuts app → **Automation** → **+** → **App**. Pick the watched apps: TikTok, Instagram, YouTube, Reddit, X, Snapchat. Choose **Is Opened**, then **Run Immediately** with the notification off.

Actions of the **open** automation:

1. *Get Contents of URL* `http://<mac-ip>:8000/phone?app=<App Name>&event=open`. Use the automation's input for the app name if Shortcuts offers it; if not, make one automation per app with the name typed in.
2. *Wait* 10 seconds (5 in demo mode).
3. *Get Contents of URL* `http://<mac-ip>:8000/phone/verdict?app=<App Name>`.
4. *Get Dictionary Value* `say` → *Speak Text*.
5. *Get Dictionary Value* `action` → *If* is `bounce` → *Open URLs* `http://<mac-ip>:8000/` (Inky's page with the angry face and the timer), or *Open App* with your study app.

A second automation, **Is Closed**, for the same apps: *Get Contents of URL* `...&event=close`. It cancels the roast if you closed TikTok within the grace period.

**Done when** opening TikTok makes the phone speak within about 11 s, and opening and closing it within 5 s says nothing.

### A4. NFC tag and Focus, by 14:00

Shortcuts → Automation → **NFC** → scan the sticker, name it "Inky" → Run Immediately:

1. *Get Contents of URL* `http://<mac-ip>:8000/toggle`, method **POST**.
2. *Get Dictionary Value* `focus` → *If* is `on` → *Set Focus* Do Not Disturb **On**; *Otherwise* → **Off**.

Stick the tag somewhere you have to stand up to reach.

**Done when** one tap starts a session (the laptop says *"What are we working on?"*) and turns on Do Not Disturb; a second tap starts the bargain; a third within 20 s ends it and turns Focus off.

### A5. Network rehearsal, by 14:00

Run A3 and A4 on the network chosen in setup step 4, with the demo Mac, in the room. **Done when** it works three times in a row.

---

## Workstream B: brain

### B1. Server skeleton (`server/main.py`), by 12:30

FastAPI with every endpoint from the [contract](#http-endpoints-server-port-8000) returning stub data, `ui/` mounted at `/`, and a background task that calls `session.tick()` every 250 ms.

**Done when** `curl 127.0.0.1:8000/state` answers and the phone `/ping` works.

### B2. Prompted judge (`server/judge.py`), by 12:50

Calls Qwen3.5-4B-GGUF in Lemonade:

- System prompt: rules 1–9 of the [label policy](../training/OBJECTIVE.md#label-policy), almost word for word, plus 12 rows from `training/seed_examples.jsonl` (4 per label; include the YouTube pair and a phone row).
- User message: the input JSON from the objective.
- `temperature: 0`, `max_tokens: 4`, `enable_thinking: false`.
- Parse: lower-case, strip, take the first word that is a label. Anything else counts as `neutral` (the safe default).
- **Cache** on `(task, device, app, title)`, so switching back to the same tab costs nothing.
- `JUDGE = "prompted" | "inky" | "rules"` in `config.py`.

**Done when** the YouTube pair from the seeds comes back `on_task` and `off_task`.

### B3. Session state machine (`server/session.py`), by 13:45

States: `idle → awaiting_task → focus ⇄ break`, plus `bargain` and `report`. It follows the [behaviour rules](#behaviour-rules-the-numbers) exactly.

- **`toggle()`:** `idle` → `awaiting_task` and speak *"What are we working on?"*. Any working state → `bargain` and speak an offer (*"Quitting at minute 12? Five more minutes and I'll shut up."*). Tap again within 20 s → `report`. Bargain timeout, or saying "deal" → back to `focus`. Return `{"focus": "on"}` while a session runs, `"off"` once it ends.
- **`awaiting_task`:** the next `/talk` is the task. Read "one/two/three Pomodoro(s)" or a digit for the count (default 2, or 1 in demo mode); the rest is the task text. The UI text box works the same way.
- **`on_event(ev)`:** allowlist → judge → store as the current activity for that device → if `off_task`, start that device's grace timer and **start writing the roast now** in a thread, so it's ready when grace ends.
- **`tick()`:** grace expired and still off task → slip → level up → speak the prepared roast; at level ≥ 2 call `minimise_foreground()` for laptop slips. Back on task after a slip → praise (rate-limited). Pomodoro and break countdowns.
- **Phone:** `event=open` → `on_event` with the app name, reply `{"wait": grace}`. `event=close` → that device is back to neutral. `/phone/verdict` → if the app was closed or isn't off task, `{"say": "", "action": "none"}`. Otherwise count the slip, return the roast, with `"action": "bounce"` at level ≥ 2. The laptop speaks the same line at the same moment.
- **Memory:** a list of `{minute, app, excuse}` for talk-back, slips per app, and the allowlist.
- **Report:** focus minutes (time on task or neutral), slips, worst app (most slips), best excuse. C writes the spoken version.

**Done when** a scripted sequence of `/event` posts (on task, off task past grace, back on task) produces silence, then a level 1 roast, then praise.

### B4. Evaluation (`eval/run_eval.py`), by 15:00

1. `eval/rules.py`: the keyword baseline a normal site blocker would use. Off task if the app or title contains `youtube, netflix, tiktok, instagram, reddit, twitch, steam, snapchat, facebook` or the app is `X`; neutral for messaging and system apps; otherwise on task.
2. For each judge (`rules`, `prompted`, and `inky` if available): run every row of `training/heldout_eval.jsonl` with an **empty cache**, and record the label and the wall time.
3. Print and save `eval/results.md`: accuracy, false accusations (true `on_task` or `neutral` judged `off_task`, as a share of those rows), missed slips, median ms, and the rows each judge got wrong. The wrong rows go on the slide; they're the best argument.

**Done when** `python eval/run_eval.py` prints the table for rules and prompted.

### B5. Swap in Gremlin-Judge (15:00 decision)

If training delivered a GGUF:

- **File on disk:** it is in `training/models/gremlin-judge.gguf`; run `lemonade config set extra_models_dir="$PWD/training/models"`. Lemonade 2026.50 lists it under its file name, `gremlin-judge` (no `extra.` prefix). Check with `lemonade list`.
- **On Hugging Face:** `lemonade pull user.GremlinJudge --checkpoint main <org>/<repo>:<file>.gguf --recipe llamacpp`.

Set the model name and its exact prompt template (from the model card) with `GREMLIN_JUDGE_MODEL`, `GREMLIN_JUDGE_SYSTEM` and `GREMLIN_JUDGE_TEMPLATE` (see `server/config.py`) and run `eval/run_eval.py`. Use Gremlin-Judge live **only if it meets the targets in the objective**. Either way, the table goes in the README and on the slide.

---

## Workstream C: voice

### C1. Lemonade client (`server/lemonade.py`), by 12:40

One `httpx.Client(base_url="http://127.0.0.1:13305/api/v1", timeout=30)`:

- `chat(model, messages, **kw)` → text. Always send `enable_thinking: false`.
- `transcribe(wav_bytes)` → `POST /audio/transcriptions`, multipart `file` (WAV only), `model=Whisper-Base`, `response_format=text`.
- `speech(text)` → `POST /audio/speech` with `{"model": "kokoro-v1", "input": text, "voice": VOICE, "speed": 1.1, "response_format": "wav"}` → WAV bytes.

### C2. Speaking on the Mac (`server/voice.py`), by 12:50

`speak(text)` returns at once. A player thread fetches the WAV from Kokoro and plays it with `afplay`, one line at a time, so Inky never talks over himself. Repeated lines come from a cache.

Pick the voice by ear before 13:00: try `bm_fable`, `bm_george`, `am_echo` and `am_michael`, and choose the funniest one that's still clear in a noisy room. Set the Bluetooth speaker as the Mac's output: System Settings > Sound > Output.

**Done when** `speak("MrBeast is not on the syllabus.")` plays on the speaker in under 1.5 s.

### C3. Roast prompt (`server/prompts.py`), by 13:30

System prompt, roughly:

> You are Inky, a small drop of ink who lives in the user's laptop: the smart friend one year ahead at uni, warm, dry and always on their side. The user promised to work on a task and just drifted. Write ONE line Inky says out loud.
> Rules: at most 18 words. Name the app or what they're watching, and the task. Level 1 is a dry raised eyebrow, level 2 is personal (use the minute, the time left, past excuses), level 3 is quiet, serious disappointment. Mock the behaviour, never the person: nothing about identity, body, intelligence or mental health; no slurs. No swearing. If supportive is true, be warm and encouraging and still send them back to the task. Output only the line, no quotes.

User message: `{"task", "device", "app", "title", "minute", "minutes_left", "level", "slips_today", "same_app_slips", "last_excuse", "supportive"}`.

Settings: `Qwen3.5-4B-GGUF` (or `GREMLIN_ROAST_MODEL`), `temperature: 0.9`, `max_tokens: 50`. Post-process: strip quotes, and cut after the first sentence if it rambles.

Also write: praise lines, the bargain offer, the greeting, the break-over callback and the report card (same model, short prompts).

**Done when** roasts for the 18 `off_task` seed rows are all on topic, short and safe. Read them out loud to the team.

### C4. Talk-back (`talk_back`), by 14:30

Same model with `response_format: {"type": "json_object"}` and `temperature: 0.7`. Input: the current activity, the task, the last three excuses with their minutes, the level, and what the user just said. Output:

```json
{"reply": "Research. On TikTok. At minute 3. Sure.", "intent": "excuse", "deal_minutes": null}
```

- `allow`: the excuse is plausible for the task and the current title ("I need YouTube for the lecture" while a lecture video is open). The server adds the title to the allowlist.
- `deal`: they asked for time. Accept up to 5 minutes, once per Pomodoro, and bring up the last deal if there was one (*"You said that at 14:02."*).
- `rough_day`: supportive mode for the rest of the session.
- `excuse` or `chat`: just reply.

If the JSON doesn't parse, speak a fixed line (*"Nice try."*) and change nothing.

**Done when** the three talk-back examples in the README produce the right intent.

### C5. Latency, by 15:00

Targets: **under 1.5 s** from the end of the grace period to the first sound; **under 3 s** from releasing push-to-talk to the reply.

- The roast is written during the grace period (B3), so only text to speech is left at the deadline.
- At session start, warm every model with a one-token request so nothing loads cold on stage.
- Pre-render the fixed lines (greeting, bargain, break over) as WAV when the server starts.

---

## Workstream D: UI and pitch

### D1. Inky page (`ui/index.html`, `ui/app.js`), by 13:30

One page, served at `/`, polling `GET /state` every 500 ms. The page title contains "Inky" (the watcher ignores it).

- **Inky** in the middle: a big emoji or a simple SVG whose face follows `mood`.
- **Subtitle** under it: `last_line`, so the room can read what it said.
- **Timer**: Pomodoro countdown, `index/total`, and the phase.
- **Task** at the top.
- **Activity chip**: device icon, app, title, and the label as a coloured pill (green, red, grey). This is how judges *see* the model work.
- **Controls**: Start/Stop (calls `/toggle`, same as the NFC tag), Demo mode, and a text box that posts to `/talk` (the fallback when the room is too loud).
- **Report card** overlay in the `report` phase.

It must also look right on the phone, because that's where the phone bounces to: big face, timer, last line.

### D2. Push-to-talk, by 14:00

Hold the button, or hold Space on the Mac. Record with `getUserMedia`, downsample to 16 kHz mono, **encode WAV in JavaScript** (about 30 lines; Lemonade's Whisper accepts WAV only), and on release `POST /talk` with the file. Show `heard` and `reply` under Inky.

Browsers allow the microphone only on `localhost` or HTTPS, so push-to-talk lives on the Mac. The phone page shows the text box instead.

**Done when** holding Space and saying "it's for the lecture" shows the transcript and plays a reply.

### D3. Pitch materials, from 14:00

- **Comparison slide**: the table from `eval/results.md`, plus three rows the rules get wrong (the YouTube pair, and one "productive procrastination" row).
- **Architecture slide**: the README diagram.
- **Backup video**: record the full demo at 16:15, with the screen and the phone in one shot.
- **Rehearsal lead**: owns the [demo script](#demo-script) and the stopwatch.

---

## Timeline

| Time | A: Watchers | B: Brain | C: Voice | D: UI + pitch |
|---|---|---|---|---|
| **12:00–12:20** | Setup steps 4–5: network, firewall, Accessibility, `/ping` Shortcut | Repo layout, contracts and stubs committed; training started | Setup step 1: Lemonade models and smoke tests | Page skeleton polling the stub `/state` |
| **12:20–13:00** | A1 window watcher | B1 server, B2 prompted judge | C1 client, C2 `speak()`, pick the voice | D1 timer, task, activity chip |
| **13:00** | **Checkpoint M1** | | | |
| **13:00–14:00** | A3 phone automations, A4 NFC + Focus, A5 rehearsal | B3 state machine | C3 roast prompt and fixed lines | D1 finish, D2 push-to-talk |
| **14:00** | **Checkpoint M2** | | | |
| **14:00–15:00** | A2 minimiser; `phone/SHORTCUTS.md` | B4 evaluation | C4 talk-back, C5 latency | D3 slides; phone layout |
| **15:00** | **Checkpoint M3. Feature freeze.** B5 decision: Gremlin-Judge or prompted. | | | |
| **15:00–16:00** | Fix what M3 found | B5 swap, final table, README results | Tune volume, voice and line length | Fill the slides; Inky mood if time |
| **16:00–17:00** | **Everyone: rehearse 10 times with a stopwatch, record the backup video at 16:15, merge to `main` and push at 16:45. Nothing new after that.** | | | |

---

## Checkpoints

Every checkpoint runs on the demo Mac, with the real speaker, in the room.

**M1 (13:00): a laptop slip is roasted out loud.**
Session started from the UI with the typed task "Statistics assignment". Open "Linear regression explained" on YouTube: nothing. Open "MrBeast": a spoken line about MrBeast within about 10 s. **If not:** the next hour is fixing this, not starting the phone.

**M2 (14:00): the phone loop works.**
An NFC tap starts the session and Focus. Open TikTok on the phone: the phone and the laptop speak, and the phone bounces at the second slip. Close TikTok fast: silence. **If not:** start sessions from the UI button instead of NFC, and keep working on the automations.

**M3 (15:00): the full demo script runs end to end, once, with the Mac's internet off.**
Including push-to-talk, enforcement, the bargain and the report. **Feature freeze.** Anything not working now is cut from the demo, not fixed.

---

## Demo script

3 minutes. Bluetooth speaker, demo mode on, the Mac's internet off, `scripts/run.sh --demo` started 5 minutes before.

| Time | Beat | What happens |
|---|---|---|
| 0:00 | Hook | "We ignore notifications. A post on r/ADHD with nearly 2,000 upvotes asked for an app that would *call* them like a personal assistant. We built one that also judges them." |
| 0:20 | Summon | Tap the NFC tag; the phone goes into Focus. Hold Space: "Stats assignment, one Pomodoro." Inky repeats the task. |
| 0:35 | Context | Open "Linear regression explained" on YouTube: the chip goes green and Inky stays quiet. Open "MrBeast": the chip goes red. *"MrBeast is not on the syllabus."* "A site blocker can't tell those apart. Our model can." |
| 1:10 | Phone slip | A teammate opens TikTok. The phone says *"TikTok? Minute 4? Nope,"* and jumps to Inky's angry face. Hold Space: "It's for research!" → *"Research. On TikTok. At minute 4. Sure."* |
| 1:50 | Judge's turn | Invite a judge to open a distracting site. Roast; on the second try the window minimises. |
| 2:20 | Proof | Comparison slide: rules vs prompted 4B vs Gremlin-Judge. "Four models, all served by AMD Lemonade on this MacBook. No internet." |
| 2:45 | Close | Tap the tag: Inky bargains; tap again and it reads the report card. "No camera, no cloud, no subscription. Your laptop is the brain; your phone is the remote." |

**Backup:** if something fails, say "here's the run from 16:15" and play the video from the same beat.

**Offline proof:** nothing in Inky needs the internet; only the phone link needs a network. The Mac's link to the phone is the iPhone's Personal Hotspot, which iOS ties to cellular data, so the Mac could reach the internet through it. To show it's local: do the laptop beats with the Mac's Wi-Fi off, join the hotspot (or plug in the USB cable) only for the phone beat, and say so plainly.

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Training not finished by 15:00 | Medium | Medium | Inky runs on the prompted 4B from 12:50; the table shows what Gremlin-Judge reached |
| Phone can't reach the Mac | High | High | iPhone Personal Hotspot (USB cable if Wi-Fi is crowded), firewall allowed, `/ping` test at 12:20; fallback is the Mac-only demo plus the phone view of the UI |
| Accessibility not granted (or reset after a rebuild of Inky.app) | High | High | Grant it in setup step 5 and check the watcher prints real titles at every checkpoint. A rebuilt app can lose the grant: switch it off and on again. Without it Inky sees app names only and can't minimise |
| 8 GB RAM pressure: swapping, slow lines, a model fails to load | Medium | High | Close other apps; watch Activity Monitor > Memory at M3. Fallback: `GREMLIN_ROAST_MODEL=Qwen3.5-2B-GGUF` (setup step 3) |
| Lemonade cold load on stage (first call loads the model: seconds) | Medium | High | Start `scripts/run.sh` 5 minutes early; the server warms every model at session start (C5). Do a full rehearsal right before going on |
| After a reboot a different Lemonade answers (the .pkg's system service, which may keep models in another folder) | Low | High | `scripts/run.sh` checks the three models are downloaded and warns. Don't reboot the demo Mac after M3; if you must, run `lemonade list --downloaded` before going on |
| Judge and roast model unload each other | High without the fix | High | `lemonade config set max_loaded_models=2` in setup |
| Inky.app not running or crashed | Low | Medium | `scripts/run.sh --no-app` runs the server and the osascript watcher from a terminal (that terminal needs Accessibility) |
| Whisper rejects the audio | Medium | Medium | Encode 16 kHz mono WAV in the browser; the text box is the fallback |
| Noisy room breaks speech to text | Medium | Medium | Speak close to the Mac's mic; text box fallback |
| A false accusation on stage | Medium | High | `neutral` never roasted, grace periods, rehearse the exact titles; never demo an untested title |
| Shortcuts asks for confirmation | Medium | Medium | Every automation on Run Immediately with the notification off; retest after any iOS prompt |
| Speaker inaudible | High | High | Bluetooth speaker as the Mac's sound output, tested in the room at 16:00 |
| Model download at the venue | High | High | All models pulled in setup, before the Wi-Fi gets crowded |
| A last-minute change breaks the demo | High | High | Freeze at 15:00; nothing pushed after 16:45 |

---

## Judge Q&A

| Question | Answer |
|---|---|
| "Screen Time and Opal already exist." | They block apps blindly. Inky judges relevance to your task, covers the laptop and the phone together, and argues with you instead of locking you out. |
| "Why train a model instead of a keyword list?" | The hard cases are the same platform with opposite verdicts. Our held-out table shows exactly which rows keyword rules get wrong. |
| "Why not just use the 4B model?" | It works, and it's our fallback. Gremlin-Judge makes the same call at a fraction of the size and time, which matters because it runs on every tab switch, all day. |
| "Why not a cloud model?" | It would see every app you open all day, cost money on every switch, and stop working offline. |
| "Where does the AI run?" | Every model runs in AMD Lemonade on this MacBook: judge, roast writer, Whisper and Kokoro. The phone runs nothing; it's a remote. |
| "Where's the NPU?" | Not on this machine. AMD Lemonade is our local AI server; on this Mac it runs everything on the Apple GPU through Metal. Inky only talks to Lemonade's API, so the same code runs on a Ryzen AI laptop, where Lemonade puts the models on the iGPU and can run Whisper on the NPU. We haven't benchmarked that here. |
| "Doesn't roasting hurt people with ADHD?" | It roasts behaviour, never the person, and "rough day" switches it to supportive. The tone rules are in the prompt, and `neutral` is never roasted. |
| "Does it work away from the laptop?" | Today the phone needs the same network. The roadmap has a private device-to-device tunnel and an Android app. |
| "Is this a business?" | Focus apps are an established paid category. Inky is private, cross-device and conversational, with no cloud model to pay for per user. |
