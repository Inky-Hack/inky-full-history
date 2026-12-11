# Gremlin: build plan

**Goal at 17:15:** a live demo where a teammate opens TikTok, the phone in their hand talks back and jumps away, the laptop Gremlin roasts a YouTube tab while leaving the lecture video alone, and a table proves our own model judges distraction better than keyword rules and faster than a general model. Every model runs in AMD Lemonade on one laptop, with the internet off.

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

- Gremlin's face changes with mood (calm, grumpy, furious, proud).
- Break-unlock quiz: one spoken question about the task before the break starts.

### Cut on purpose

Apple Watch, messages to an accountability friend, extra personalities, languages other than English, streaks, a native iOS app, Live Activities, camera or screenshot input.

---

## Roles

| Role | Owns | Name |
|---|---|---|
| **A. Watchers + enforcement** | Laptop watcher, window minimiser, iPhone Shortcuts, NFC tag, Focus mode, the phone network link | |
| **B. Brain** | Gremlin server, state machine, judge, escalation, memory, allowlist, evaluation, swapping in Gremlin-Judge | |
| **C. Voice** | Speech to text, text to speech, the roast and talk-back prompts, latency | |
| **D. UI + pitch** | Web UI (laptop and phone), push-to-talk button, comparison slide, demo script, backup video, the pitch | |

Whoever starts the Gremlin-Judge training (from `training/OBJECTIVE.md`) does it at 12:00 and goes back to their workstream. Training never blocks anyone.

---

## Setup (12:00–12:20)

Everything runs on **one demo laptop** (Windows, AMD Ryzen AI). Other laptops are for writing code; pull and run on the demo laptop at every checkpoint.

### 1. Lemonade (C does this, everyone needs it)

Lemonade serves an OpenAI-compatible API at `http://localhost:13305/api/v1`.

```powershell
lemonade pull Qwen3.5-4B-GGUF      # prompted judge + roast writer, 3.6 GB
lemonade pull Whisper-Base         # speech to text, 0.15 GB
lemonade pull kokoro-v1            # text to speech, 0.35 GB
lemonade config set max_loaded_models=2
lemonade status
```

**`max_loaded_models=2` is not optional.** The default is 1 model per type, so once Gremlin-Judge is in, it and the roast writer would unload each other on every slip and each decision would take seconds. With 2, both language models stay in memory.

Smoke test (PowerShell: use `curl.exe`, not `curl`):

```powershell
curl.exe http://localhost:13305/api/v1/chat/completions -H "Content-Type: application/json" -d "{\"model\":\"Qwen3.5-4B-GGUF\",\"messages\":[{\"role\":\"user\",\"content\":\"Say hi in five words\"}],\"enable_thinking\":false,\"max_tokens\":20}"
curl.exe http://localhost:13305/api/v1/audio/speech -H "Content-Type: application/json" -d "{\"model\":\"kokoro-v1\",\"input\":\"Yo dude, that assignment ain't gonna finish itself.\",\"voice\":\"am_echo\",\"response_format\":\"wav\"}" -o test.wav
```

**Done when** both commands answer and `test.wav` plays.

### 2. Python

```powershell
python -m venv .venv; .venv\Scripts\activate
pip install fastapi "uvicorn[standard]" httpx pywin32 psutil python-multipart
```

`winsound` (built into Python on Windows) plays the audio, so no audio library is needed.

### 3. Phone link (A)

The phone must reach `http://<laptop-ip>:8000`.

1. Open the Windows firewall for the Gremlin port (admin PowerShell):
   ```powershell
   New-NetFirewallRule -DisplayName "Gremlin" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow
   ```
2. Try the networks in this order and keep the first that works:
   - **Laptop hotspot** (Settings → Network & internet → Mobile hotspot). The laptop is usually `192.168.137.1`.
   - **iPhone Personal Hotspot** with the laptop joined. Find the laptop's IP with `ipconfig`.
   - **Venue Wi-Fi.** It often blocks device-to-device traffic.
3. Test it with a one-action Shortcut: *Get Contents of URL* `http://<laptop-ip>:8000/ping`. Accept the "Local Network" prompt.

**Done when** the Shortcut gets `{"ok": true}` back. Write the IP on the whiteboard; every Shortcut uses it.

### 4. Repo

`git pull`, create the folders in [Repo layout](#repo-layout), and commit the stubs from [Shared contracts](#shared-contracts) **by 12:20**.

---

## Repo layout

```
server/
  main.py         FastAPI app: endpoints, serves ui/, background tick        (B)
  session.py      state machine, timers, escalation, allowlist, memory       (B)
  judge.py        judge(): rules | prompted | gremlin, with cache            (B)
  config.py       timings, model names, demo mode                            (B)
  lemonade.py     thin httpx client: chat(), transcribe(), speech()          (C)
  voice.py        speak() on the laptop, transcribe() for push-to-talk       (C)
  prompts.py      roast and talk-back prompts                                (C)
watcher/
  laptop.py       foreground-window watcher, posts /event                    (A)
  enforce.py      minimise_foreground()                                      (A)
ui/
  index.html      Gremlin page for laptop and phone                          (D)
  app.js          polling, push-to-talk, WAV encoding                        (D)
phone/
  SHORTCUTS.md    exact Shortcuts and automations, step by step              (A)
eval/
  rules.py        keyword baseline                                           (B)
  run_eval.py     scores all judges on training/heldout_eval.jsonl           (B)
  results.md      the table that goes in the README and on the slide         (B)
```

Run it: `uvicorn server.main:app --host 0.0.0.0 --port 8000` in one terminal, `python watcher/laptop.py` in another.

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

# watcher/enforce.py (A). Stub: print("minimise")
def minimise_foreground() -> None: ...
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
| Laptop grace (off_task before Gremlin reacts) | 8 s | 4 s |
| Phone grace (the Shortcut's *Wait*) | 10 s | 5 s |
| Level 1 → 2 | 60 s still off task, or 2nd slip in the Pomodoro | 15 s, or 2nd slip |
| Level 2 → 3 | 3 min off task, or 3rd slip | 30 s, or 3rd slip |
| Praise after returning to on_task | at most once a minute | same |
| Bargain window (tap again to really quit) | 20 s | same |

Rules:

- **Only `off_task` starts a grace period.** `on_task` and `neutral` never trigger anything. `neutral` pauses the off-task clock without resetting the slip count.
- **A slip** is an `off_task` activity that lasts past the grace period. Each slip raises the level by one, up to 3. Going back on task ends the slip; the level drops to 0 after a clean 5 minutes (1 in demo mode).
- **The allowlist beats the judge.** A title (or phone app) allowed by talk-back is `on_task` for the rest of the session.
- **During a break**, nothing is judged. If the break runs 2 minutes over, Gremlin calls you back.
- **During a deal** ("two more minutes"), roasts pause for that many minutes, then the current activity is judged again.
- **Supportive mode** (after "rough day"): the same rules, kinder lines.

---

## Workstream A: watchers and enforcement

### A1. Laptop watcher (`watcher/laptop.py`), by 12:50

Poll the foreground window every 500 ms and post whenever the app **or the title** changes (switching YouTube videos inside one tab is the main case).

```python
import time, httpx, psutil, win32gui, win32process

SUFFIXES = (" - Google Chrome", " - Microsoft\u200b Edge", " - Microsoft Edge", " — Mozilla Firefox", " - Brave")
NAMES = {"chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox", "code.exe": "Code",
         "winword.exe": "Word", "powerpnt.exe": "PowerPoint", "spotify.exe": "Spotify",
         "discord.exe": "Discord", "slack.exe": "Slack", "steam.exe": "Steam", "explorer.exe": "File Explorer"}
IGNORE = {"", "Program Manager", "Task Switching"}

last = None
while True:
    try:
        hwnd = win32gui.GetForegroundWindow()
        title = win32gui.GetWindowText(hwnd)
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        exe = psutil.Process(pid).name().lower()
        for s in SUFFIXES:
            title = title.removesuffix(s)
        if title not in IGNORE and "Gremlin" not in title and (exe, title) != last:
            last = (exe, title)
            app = NAMES.get(exe, exe.removesuffix(".exe").title())
            httpx.post("http://localhost:8000/event", timeout=5, json={
                "device": "laptop", "app": app, "title": title, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")})
    except Exception as e:
        print("watcher:", e)
    time.sleep(0.5)
```

Gremlin's own page has "Gremlin" in its title, so Gremlin never roasts itself.

**Done when** switching between three windows prints three clean events in the server log, without `- Google Chrome`.

### A2. Minimiser (`watcher/enforce.py`), by 14:30

```python
import win32gui, win32con
def minimise_foreground():
    win32gui.ShowWindow(win32gui.GetForegroundWindow(), win32con.SW_MINIMIZE)
```

The server calls it directly (same machine) at level 2, and on every new off-task window at level 3.

**Done when** calling it with YouTube in front leaves the previous window showing.

### A3. Phone automations (write them up in `phone/SHORTCUTS.md`), by 13:45

Shortcuts app → **Automation** → **+** → **App**. Pick the watched apps: TikTok, Instagram, YouTube, Reddit, X, Snapchat. Choose **Is Opened**, then **Run Immediately** with the notification off.

Actions of the **open** automation:

1. *Get Contents of URL* `http://<laptop-ip>:8000/phone?app=<App Name>&event=open`. Use the automation's input for the app name if Shortcuts offers it; if not, make one automation per app with the name typed in.
2. *Wait* 10 seconds (5 in demo mode).
3. *Get Contents of URL* `http://<laptop-ip>:8000/phone/verdict?app=<App Name>`.
4. *Get Dictionary Value* `say` → *Speak Text*.
5. *Get Dictionary Value* `action` → *If* is `bounce` → *Open URLs* `http://<laptop-ip>:8000/` (Gremlin's page with the angry face and the timer), or *Open App* with your study app.

A second automation, **Is Closed**, for the same apps: *Get Contents of URL* `...&event=close`. It cancels the roast if you closed TikTok within the grace period.

**Done when** opening TikTok makes the phone speak within about 11 s, and opening and closing it within 5 s says nothing.

### A4. NFC tag and Focus, by 14:00

Shortcuts → Automation → **NFC** → scan the sticker, name it "Gremlin" → Run Immediately:

1. *Get Contents of URL* `http://<laptop-ip>:8000/toggle`, method **POST**.
2. *Get Dictionary Value* `focus` → *If* is `on` → *Set Focus* Do Not Disturb **On**; *Otherwise* → **Off**.

Stick the tag somewhere you have to stand up to reach.

**Done when** one tap starts a session (the laptop says *"What are we working on?"*) and turns on Do Not Disturb; a second tap starts the bargain; a third within 20 s ends it and turns Focus off.

### A5. Network rehearsal, by 14:00

Run A3 and A4 on the network chosen in setup step 3, with the demo laptop, in the room. **Done when** it works three times in a row.

---

## Workstream B: brain

### B1. Server skeleton (`server/main.py`), by 12:30

FastAPI with every endpoint from the [contract](#http-endpoints-server-port-8000) returning stub data, `ui/` mounted at `/`, and a background task that calls `session.tick()` every 250 ms.

**Done when** `curl.exe localhost:8000/state` answers and the phone `/ping` works.

### B2. Prompted judge (`server/judge.py`), by 12:50

Calls Qwen3.5-4B-GGUF in Lemonade:

- System prompt: rules 1–9 of the [label policy](../training/OBJECTIVE.md#label-policy), almost word for word, plus 12 rows from `training/seed_examples.jsonl` (4 per label; include the YouTube pair and a phone row).
- User message: the input JSON from the objective.
- `temperature: 0`, `max_tokens: 4`, `enable_thinking: false`.
- Parse: lower-case, strip, take the first word that is a label. Anything else counts as `neutral` (the safe default).
- **Cache** on `(task, device, app, title)`, so switching back to the same tab costs nothing.
- `JUDGE = "prompted" | "gremlin" | "rules"` in `config.py`.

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
2. For each judge (`rules`, `prompted`, and `gremlin` if available): run every row of `training/heldout_eval.jsonl` with an **empty cache**, and record the label and the wall time.
3. Print and save `eval/results.md`: accuracy, false accusations (true `on_task` or `neutral` judged `off_task`, as a share of those rows), missed slips, median ms, and the rows each judge got wrong. The wrong rows go on the slide; they're the best argument.

**Done when** `python eval/run_eval.py` prints the table for rules and prompted.

### B5. Swap in Gremlin-Judge (15:00 decision)

If training delivered a GGUF:

- **File on disk:** put it in `C:\gremlin\models\` and run `lemonade config set extra_models_dir="C:\gremlin\models"`. Its name is `extra.<filename without .gguf>`.
- **On Hugging Face:** `lemonade pull user.GremlinJudge --checkpoint main <org>/<repo>:<file>.gguf --recipe llamacpp`.

Set the model name and its exact prompt template (from the model card) in `config.py` and run `eval/run_eval.py`. Use Gremlin-Judge live **only if it meets the targets in the objective**. Either way, the table goes in the README and on the slide.

---

## Workstream C: voice

### C1. Lemonade client (`server/lemonade.py`), by 12:40

One `httpx.Client(base_url="http://localhost:13305/api/v1", timeout=30)`:

- `chat(model, messages, **kw)` → text. Always send `enable_thinking: false`.
- `transcribe(wav_bytes)` → `POST /audio/transcriptions`, multipart `file` (WAV only), `model=Whisper-Base`, `response_format=text`.
- `speech(text)` → `POST /audio/speech` with `{"model": "kokoro-v1", "input": text, "voice": VOICE, "speed": 1.1, "response_format": "wav"}` → WAV bytes.

### C2. Speaking on the laptop (`server/voice.py`), by 12:50

```python
import threading, winsound
from server.lemonade import speech

_lock = threading.Lock()

def speak(text):
    def run():
        wav = speech(text)
        with _lock:                      # never talk over itself
            winsound.PlaySound(wav, winsound.SND_MEMORY)
    threading.Thread(target=run, daemon=True).start()
```

Pick the voice by ear before 13:00: try `am_echo`, `am_michael`, `bm_george` and `af_sky`, and choose the funniest one that's still clear in a noisy room. Set the Bluetooth speaker as the Windows default output.

**Done when** `speak("MrBeast is not on the syllabus.")` plays on the speaker in under 1.5 s.

### C3. Roast prompt (`server/prompts.py`), by 13:30

System prompt, roughly:

> You are Gremlin, a small, sarcastic, chaotic creature who lives in the user's laptop and is always on their side. The user promised to work on a task and just drifted. Write ONE line Gremlin says out loud.
> Rules: at most 18 words. Name the app or what they're watching, and the task. Level 1 is playful, level 2 is personal (use the minute, the time left, past excuses), level 3 is dramatic. Mock the behaviour, never the person: nothing about identity, body, intelligence or mental health; no slurs. Mild swearing is fine. If supportive is true, be warm and encouraging and still send them back to the task. Output only the line, no quotes.

User message: `{"task", "device", "app", "title", "minute", "minutes_left", "level", "slips_today", "same_app_slips", "last_excuse", "supportive"}`.

Settings: `Qwen3.5-4B-GGUF`, `temperature: 0.9`, `max_tokens: 50`. Post-process: strip quotes, and cut after the first sentence if it rambles.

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

### D1. Gremlin page (`ui/index.html`, `ui/app.js`), by 13:30

One page, served at `/`, polling `GET /state` every 500 ms. The page title contains "Gremlin" (the watcher ignores it).

- **Gremlin** in the middle: a big emoji or a simple SVG whose face follows `mood`.
- **Subtitle** under it: `last_line`, so the room can read what it said.
- **Timer**: Pomodoro countdown, `index/total`, and the phase.
- **Task** at the top.
- **Activity chip**: device icon, app, title, and the label as a coloured pill (green, red, grey). This is how judges *see* the model work.
- **Controls**: Start/Stop (calls `/toggle`, same as the NFC tag), Demo mode, and a text box that posts to `/talk` (the fallback when the room is too loud).
- **Report card** overlay in the `report` phase.

It must also look right on the phone, because that's where the phone bounces to: big face, timer, last line.

### D2. Push-to-talk, by 14:00

Hold the button, or hold Space on the laptop. Record with `getUserMedia`, downsample to 16 kHz mono, **encode WAV in JavaScript** (about 30 lines; Lemonade's Whisper accepts WAV only), and on release `POST /talk` with the file. Show `heard` and `reply` under Gremlin.

Browsers allow the microphone only on `localhost` or HTTPS, so push-to-talk lives on the laptop. The phone page shows the text box instead.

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
| **12:00–12:20** | Setup step 3: firewall, network, `/ping` Shortcut | Repo layout, contracts and stubs committed; training started | Setup step 1: Lemonade models and smoke tests | Page skeleton polling the stub `/state` |
| **12:20–13:00** | A1 laptop watcher | B1 server, B2 prompted judge | C1 client, C2 `speak()`, pick the voice | D1 timer, task, activity chip |
| **13:00** | **Checkpoint M1** | | | |
| **13:00–14:00** | A3 phone automations, A4 NFC + Focus, A5 rehearsal | B3 state machine | C3 roast prompt and fixed lines | D1 finish, D2 push-to-talk |
| **14:00** | **Checkpoint M2** | | | |
| **14:00–15:00** | A2 minimiser; `phone/SHORTCUTS.md` | B4 evaluation | C4 talk-back, C5 latency | D3 slides; phone layout |
| **15:00** | **Checkpoint M3. Feature freeze.** B5 decision: Gremlin-Judge or prompted. | | | |
| **15:00–16:00** | Fix what M3 found | B5 swap, final table, README results | Tune volume, voice and line length | Fill the slides; Gremlin mood if time |
| **16:00–17:00** | **Everyone: rehearse 10 times with a stopwatch, record the backup video at 16:15, merge to `main` and push at 16:45. Nothing new after that.** | | | |

---

## Checkpoints

Every checkpoint runs on the demo laptop, with the real speaker, in the room.

**M1 (13:00): a laptop slip is roasted out loud.**
Session started from the UI with the typed task "Statistics assignment". Open "Linear regression explained" on YouTube: nothing. Open "MrBeast": a spoken line about MrBeast within about 10 s. **If not:** the next hour is fixing this, not starting the phone.

**M2 (14:00): the phone loop works.**
An NFC tap starts the session and Focus. Open TikTok on the phone: the phone and the laptop speak, and the phone bounces at the second slip. Close TikTok fast: silence. **If not:** start sessions from the UI button instead of NFC, and keep working on the automations.

**M3 (15:00): the full demo script runs end to end, once, with the laptop's internet off.**
Including push-to-talk, enforcement, the bargain and the report. **Feature freeze.** Anything not working now is cut from the demo, not fixed.

---

## Demo script

3 minutes. Bluetooth speaker, demo mode on, laptop internet off.

| Time | Beat | What happens |
|---|---|---|
| 0:00 | Hook | "We ignore notifications. A post on r/ADHD with nearly 2,000 upvotes asked for an app that would *call* them like a personal assistant. We built one that also judges them." |
| 0:20 | Summon | Tap the NFC tag; the phone goes into Focus. Hold Space: "Stats assignment, one Pomodoro." Gremlin repeats the task. |
| 0:35 | Context | Open "Linear regression explained" on YouTube: the chip goes green and Gremlin stays quiet. Open "MrBeast": the chip goes red. *"MrBeast is not on the syllabus."* "A site blocker can't tell those apart. Our model can." |
| 1:10 | Phone slip | A teammate opens TikTok. The phone says *"TikTok? Minute 4? Nope,"* and jumps to Gremlin's angry face. Hold Space: "It's for research!" → *"Research. On TikTok. At minute 4. Sure."* |
| 1:50 | Judge's turn | Invite a judge to open a distracting site. Roast; on the second try the window minimises. |
| 2:20 | Proof | Comparison slide: rules vs prompted 4B vs Gremlin-Judge. "Four models, all served by AMD Lemonade on this laptop. No internet." |
| 2:45 | Close | Tap the tag: Gremlin bargains; tap again and it reads the report card. "No camera, no cloud, no subscription. Your laptop is the brain; your phone is the remote." |

**Backup:** if something fails, say "here's the run from 16:15" and play the video from the same beat.

**Offline proof:** switch the laptop's internet off at the start. If the phone link is the laptop's hotspot and it won't run without internet, do the laptop beats in airplane mode, turn the hotspot on only for the phone beat, and say so plainly.

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Training not finished by 15:00 | Medium | Medium | Gremlin runs on the prompted 4B from 12:50; the table shows what Gremlin-Judge reached |
| Phone can't reach the laptop | High | High | Firewall rule, hotspot, `/ping` test at 12:20; fallback is the laptop-only demo plus the phone view of the UI |
| Judge and roast model unload each other | High without the fix | High | `lemonade config set max_loaded_models=2` in setup |
| Cold model load on stage | Medium | High | Warm every model at session start (C5) |
| Whisper rejects the audio | Medium | Medium | Encode 16 kHz mono WAV in the browser; the text box is the fallback |
| Noisy room breaks speech to text | Medium | Medium | Speak close to the laptop mic; text box fallback |
| A false accusation on stage | Medium | High | `neutral` never roasted, grace periods, rehearse the exact titles; never demo an untested title |
| Shortcuts asks for confirmation | Medium | Medium | Every automation on Run Immediately with the notification off; retest after any iOS prompt |
| Speaker inaudible | High | High | Bluetooth speaker as the default output, tested in the room at 16:00 |
| Model download at the venue | High | High | All models pulled in setup, before the Wi-Fi gets crowded |
| A last-minute change breaks the demo | High | High | Freeze at 15:00; nothing pushed after 16:45 |

---

## Judge Q&A

| Question | Answer |
|---|---|
| "Screen Time and Opal already exist." | They block apps blindly. Gremlin judges relevance to your task, covers the laptop and the phone together, and argues with you instead of locking you out. |
| "Why train a model instead of a keyword list?" | The hard cases are the same platform with opposite verdicts. Our held-out table shows exactly which rows keyword rules get wrong. |
| "Why not just use the 4B model?" | It works, and it's our fallback. Gremlin-Judge makes the same call at a fraction of the size and time, which matters because it runs on every tab switch, all day. |
| "Why not a cloud model?" | It would see every app you open all day, cost money on every switch, and stop working offline. |
| "Where does the AI run?" | Every model runs in AMD Lemonade on this laptop: judge, roast writer, Whisper and Kokoro. The phone runs nothing; it's a remote. |
| "Where's the NPU?" | Lemonade can run Whisper on the Ryzen AI NPU on Windows; the language models run on the iGPU through llama.cpp. The point is that the whole loop fits on one AMD laptop. |
| "Doesn't roasting hurt people with ADHD?" | It roasts behaviour, never the person, and "rough day" switches it to supportive. The tone rules are in the prompt, and `neutral` is never roasted. |
| "Does it work away from the laptop?" | Today the phone needs the same network. The roadmap has a private device-to-device tunnel and an Android app. |
| "Is this a business?" | Focus apps are an established paid category. Gremlin is private, cross-device and conversational, with no cloud model to pay for per user. |
