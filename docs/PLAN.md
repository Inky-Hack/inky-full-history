# Gremlin: build plan

**Goal:** at 17:15, show a live demo where a teammate opens TikTok, the phone in their hand talks back and jumps to the assignment, the laptop Gremlin laughs, and a table proves our own model judges distraction better than keyword rules and faster than a general model. All with Wi-Fi off.

Everything in this plan serves that demo. If a task doesn't make the demo better or more reliable, it isn't in today's scope.

---

## Scope

### In (the core loop)

| # | Feature | Done when |
|---|---|---|
| 1 | Laptop watcher | Every change of the front window produces an event with app + title |
| 2 | Phone watcher | Opening a chosen app on the iPhone reaches the laptop within 1 s |
| 3 | Gremlin-Judge (or the prompted fallback) | Every event gets `on_task` / `off_task` / `neutral` |
| 4 | Spoken roast | A slip produces a line that names the app, the minute and the task, spoken from the laptop and the phone |
| 5 | Enforcement | Level 2 minimises the laptop window and bounces the phone to the study app |
| 6 | Push-to-talk talk-back | An excuse gets a spoken reply; "it's for the lecture" adds the title to the allowlist |
| 7 | NFC tag | A tap starts and ends the session and toggles iOS Focus mode |
| 8 | False-positive rules | Grace periods, chosen phone apps only, voice allowlist, `neutral` never roasted |
| 9 | Pomodoro + break mode | Strict during work, quiet on breaks, short timers available for the demo |
| 10 | Comparison table | Rules vs prompted 4B vs Gremlin-Judge on the held-out set: accuracy, false accusations, median time |

### If time

- Gremlin mood on screen (happy, grumpy, furious)
- Report card read aloud at the end
- Break unlock quiz (only if the core is done by 15:00)

### Cut on purpose

Apple Watch, messages to an accountability friend, extra personalities, languages other than English, streaks, a native iOS app, Live Activities, camera or screenshot input.

---

## Roles

| Role | Owns | Name |
|---|---|---|
| **A. Watchers + enforcement** | Laptop window watcher, window minimiser, iPhone Shortcuts, NFC, Focus mode | |
| **B. Brain + model** | Gremlin server, session state machine, escalation, memory, allowlist, Gremlin-Judge training and the evaluation | |
| **C. Voice** | Lemonade speech to text and text to speech, push-to-talk, the roast prompt and tone rules, latency | |
| **D. UI + pitch** | Gremlin web UI (laptop and phone), comparison slide, demo script, backup video, the pitch | |

---

## Timeline (12:00–17:00)

| Time | A: Watchers | B: Brain + model | C: Voice | D: UI + pitch |
|---|---|---|---|---|
| **12:00** | Repo + FastAPI skeleton with the endpoint stubs from the README | **Start Gremlin-Judge training** from `training/OBJECTIVE.md` + seeds | Lemonade running; Kokoro speaks a fixed line | Gremlin page skeleton: timer + state |
| **12:00–13:00** | Laptop watcher posts events | Prompted fallback judge + roast on Qwen3.5-4B | Push-to-talk → Whisper → text | Page polls `/state` |
| **13:00** | **M1: laptop slip → spoken roast** (everyone checks) | | | |
| **13:00–14:00** | iPhone Shortcuts: open/close, wait, verdict, Speak Text, bounce. NFC tag + Focus mode. Test over the laptop's hotspot | State machine, escalation levels, grace periods, excuse memory, allowlist | Talk-back loop: excuse in, reply out, allowlist action | Pomodoro and break mode on the page; page works on the phone |
| **14:00** | **M2: phone slip → phone speaks + bounces** | | | |
| **14:00–15:00** | Window minimiser for level 2 | Evaluation script over `training/heldout_eval.jsonl`: rules vs prompted 4B | Pre-generate level-1 lines; cut reply latency | Comparison slide template; Gremlin mood if time |
| **15:00** | **M3: full loop runs end to end with Wi-Fi off. Feature freeze.** | | | |
| **15:00–16:00** | Bug fixes from integration | Swap in Gremlin-Judge if training finished; run the full comparison | Tune volume and voice for the room | Fill the comparison slide; README results table |
| **16:00–17:00** | **Rehearse the demo 10 times. Record a backup video. Push everything.** | | | |

**Critical path:** watcher → judge → roast → voice (M1), then the phone bridge (M2). Training runs in parallel and is never on the critical path: the app works on the prompted 4B the whole time.

---

## Demo script (3 minutes)

All audio through a small Bluetooth speaker. Demo timers: 3-minute Pomodoro, 10-second grace.

| Time | Beat | What the audience sees and hears |
|---|---|---|
| 0:00 | Hook | "We ignore notifications. An ADHD post with 2,000 upvotes asked for an app that would *talk* to them. We built one that also judges them." Wi-Fi off, on screen. |
| 0:20 | Summon | Tap the NFC tag; the phone goes into Focus mode. Push-to-talk: "Stats assignment, one Pomodoro." |
| 0:35 | Context | Open "YouTube: Linear regression explained": Gremlin stays quiet. Open "YouTube: MrBeast": *"MrBeast is not on the syllabus."* "A keyword blocker can't make that call." |
| 1:15 | Phone slip | Teammate opens TikTok. The phone says *"TikTok? Minute 4? Nope,"* and jumps to the study app. Push-to-talk: "It's for research!" *"Research my ass. 21 minutes left."* |
| 1:55 | Judge's turn | A judge opens a distracting site on the laptop and gets roasted; on the second try, the window minimises. |
| 2:25 | Proof | The comparison table: rules vs prompted 4B vs Gremlin-Judge. Lemonade serving every model, on this laptop. |
| 2:45 | Close | "No camera, no cloud, no token bill. Your laptop is the brain; your phone is the remote." |

**Backup:** a recorded video of the full loop, ready to play if anything fails live.

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Training isn't finished by 15:00 | Medium | Medium | The app runs on the prompted 4B from the start; the table compares rules vs 4B |
| The phone can't reach the laptop on venue Wi-Fi | High | High | Use the laptop's hotspot; test at 13:00; fallback demo is laptop-only |
| Speech recognition fails in the noisy room | Medium | Medium | Push-to-talk close to the mic; a text box on the page as fallback |
| Roast is too slow | Medium | Medium | Pre-generate level-1 lines at session start; generate the rest while the grace period runs |
| Laptop speaker inaudible | High | High | Bluetooth speaker |
| False accusation on stage | Medium | High | `neutral` never roasted; grace periods; rehearse the exact titles we open |
| Lemonade model download at the venue | High | High | All models pulled before 12:00 |
| Shortcuts asks for confirmation each run | Medium | Medium | Set every automation to "Run Immediately" and test before the demo |

---

## Judge Q&A

| Question | Answer |
|---|---|
| "Screen Time and Opal already exist." | They block apps blindly. Gremlin judges relevance to your task, covers the laptop and the phone together, and talks you back instead of locking you out. |
| "Why train a model instead of a keyword list?" | Because the hard cases are the same platform with different verdicts. Our held-out table shows where keyword rules fail. |
| "Why not a big cloud model?" | It would see every app you open all day, cost money on every switch, and add latency. A small local judge is private, free and instant. |
| "Where does the AI run?" | Every model runs in AMD Lemonade on this laptop. The phone runs nothing; it's a remote. |
| "Doesn't roasting hurt people with ADHD?" | Gremlin roasts behaviour, never the person, and switches to supportive mode on request. The tone rules are in the prompt. |
| "Does it work away from the laptop?" | Today it needs the same network. The roadmap adds a private device-to-device tunnel and an Android app. |
| "Is this a business?" | Focus apps are an established paid category. Gremlin's angle is private, cross-device and conversational, with no subscription to a cloud model. |

---

## Ready-check at 12:00

- [ ] Lemonade installed; Qwen3.5-4B, Whisper-Base and Kokoro pulled and answering
- [ ] Python dependencies installed: `fastapi uvicorn pywin32 psutil openai sounddevice`
- [ ] Training submitted with `training/OBJECTIVE.md` and `training/seed_examples.jsonl`
- [ ] NFC stickers and a Bluetooth speaker on the table
- [ ] One test Shortcut reaches the laptop over the hotspot
- [ ] Everyone knows their role and M1 at 13:00
