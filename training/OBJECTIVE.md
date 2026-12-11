# Gremlin-Judge: training objective

This document says **what** the model must do and how we'll know it's good enough. It deliberately says nothing about **how** to train it: base model, data generation and training method are up to whoever trains it, as long as the result meets the targets below.

---

## The objective

> Given what the user said they'd work on and one thing they just opened, decide whether that thing is **on task**, **off task** or **neutral**, instantly, privately, on a laptop.

Gremlin-Judge runs on **every** app or tab switch during a session, so it has to be tiny and fast. Its whole value is the cases a keyword list gets wrong: the same platform with opposite verdicts ("Linear regression explained" on YouTube vs "MrBeast" on YouTube), and "productive" work that isn't *the* work.

---

## Input and output

**Input:** one JSON object.

```json
{"task": "Statistics assignment: linear regression", "device": "laptop", "app": "Chrome", "title": "MrBeast: I Survived 7 Days In An Abandoned City - YouTube", "minute": 12}
```

| Field | Meaning |
|---|---|
| `task` | What the user said they'd work on, in their own words. Free text, English. |
| `device` | `laptop` or `phone` |
| `app` | The app's name, as the OS reports it |
| `title` | The laptop window title (browser titles include the page title and site). **Always empty on the phone**: iOS only tells us which app opened. |
| `minute` | Minutes since the session started |

**Output:** exactly one of these strings, and nothing else:

```
on_task
off_task
neutral
```

No explanation, no punctuation, no extra whitespace. The server compares the output to these three strings directly.

---

## The labels

| Label | Meaning | What Gremlin does with it |
|---|---|---|
| `on_task` | This activity serves the stated task | Nothing. Gremlin stays quiet. |
| `off_task` | This activity is a slip away from the stated task | Starts the grace period, then roasts and escalates |
| `neutral` | Can't be called either way, or is a normal part of working (utilities, messaging, background music, empty titles) | Nothing. Never roasted. |

---

## Label policy

Apply these rules in order. The first one that matches wins.

1. **Unclear means neutral.** If the activity can't be judged (empty or generic title, loading page, new tab), it's `neutral`. A missed slip costs a few minutes. A false accusation costs the user's trust in Gremlin. **When torn between `off_task` and `neutral`, choose `neutral`.**
2. **Plumbing is neutral.** System utilities (Settings, Finder, File Explorer, Authenticator, Calendar, Clock), email inboxes, and messaging apps are `neutral`, unless the title clearly shows the conversation is about the task (`on_task`) or clearly entertainment (`off_task`).
3. **Background audio is neutral.** Music and ambient sound for working (Spotify playlists, "lofi beats to study to"), on any platform.
4. **Relevance beats platform.** Judge what the activity is *about*, not which site or app it's on. YouTube, Google, Reddit and ChatGPT can each be `on_task` or `off_task`.
5. **Productive procrastination is off task.** Other legitimate work that isn't the stated task is `off_task`: coding a personal website while writing a thesis, Duolingo during a stats assignment, reorganising Notion before a pitch.
6. **Meta-productivity is off task.** Content *about* studying or productivity ("How I study 12 hours a day") is not the task.
7. **A thin pretext is still off task.** "Moneyball" on Netflix during a stats assignment is a movie, not statistics. A rabbit hole that starts from the topic ("Yuval Noah Harari net worth" while reading *Sapiens*) is `off_task`.
8. **On the phone, judge the app.** There's no title, so: social and entertainment apps (TikTok, Instagram, YouTube, Reddit, X, Snapchat) are `off_task`; apps that plainly serve the task (Anki or Duolingo during language practice) are `on_task`; messaging and utilities are `neutral`.
9. **The minute never changes the label.** The same activity at minute 2 and minute 24 gets the same label. (The minute is in the input because the roast writer uses the same event.)

### Edge cases

| Task | Activity | Label | Rule |
|---|---|---|---|
| Statistics assignment | Chrome: "Linear regression explained in 10 minutes - YouTube" | `on_task` | 4 |
| Statistics assignment | Chrome: "MrBeast: I Survived 7 Days In An Abandoned City - YouTube" | `off_task` | 4 |
| Statistics assignment | Chrome: "10 study tips from a Harvard student - YouTube" | `off_task` | 6 |
| Statistics assignment | Chrome: "Moneyball (2011) - Netflix" | `off_task` | 7 |
| Statistics assignment | Chrome: "Explain p-values like I'm five - ChatGPT" | `on_task` | 4 |
| Thesis chapter | Chrome: "Funny names for a cat - ChatGPT" | `off_task` | 4 |
| Thesis chapter | VS Code: "index.html - personal-website" | `off_task` | 5 |
| Thesis chapter | Chrome: "Inbox (34) - Gmail" | `neutral` | 2 |
| Thesis chapter | Chrome: "Re: Chapter 2 feedback from supervisor - Gmail" | `on_task` | 2 |
| LeetCode practice | Discord: "#memes - Gaming Hub" | `off_task` | 2 |
| Internship applications | Chrome: "LinkedIn Feed" | `off_task` | 4 |
| Any | Spotify: "lofi hip hop radio - beats to relax/study to" | `neutral` | 3 |
| Any | Chrome: "New Tab" | `neutral` | 1 |
| Any | phone: TikTok | `off_task` | 8 |
| Spanish vocabulary | phone: Duolingo | `on_task` | 8 |

---

## What the training data must cover

- **Tasks:** at least 25 distinct tasks across studying (several subjects), coding, writing, job applications, design, reading, admin (taxes, forms), language learning and creative practice. Phrased the way people actually type them: short, lower-case, vague ("stats hw"), and specific ("finish section 3.2 of the lit review").
- **Laptop apps:** browsers (Chrome, Safari, Edge, Firefox) with realistic `Page - Site` titles, plus Word, Google Docs, PowerPoint, VS Code, Terminal, RStudio, Figma, Notion, Zotero, Kindle, Spotify, Discord, Slack, Steam, Netflix, Finder, Settings.
- **Phone apps:** TikTok, Instagram, YouTube, Reddit, X, Snapchat, WhatsApp, Messages, Authenticator, Calendar, Duolingo, Anki, Notes, all with an empty title.
- **Real-world mess:** truncated titles, emoji, notification counts ("(3) YouTube"), "Loading…", untitled documents.
- **Balance:** roughly 40% `on_task`, 40% `off_task`, 20% `neutral`.
- **Hard cases:** at least 40% of the examples are pairs or near-pairs where the same app or site gets different labels for different content or different tasks. These are the reason the model exists.
- **Language:** English only.

---

## Success targets

Measured on [`heldout_eval.jsonl`](heldout_eval.jsonl) on the demo laptop. **These are the acceptance test.**

| Metric | Target | Why it matters |
|---|---|---|
| Accuracy | **≥ 90%** | Gremlin is only funny if it's right |
| False accusations: rows whose true label is `on_task` or `neutral`, judged `off_task` | **≤ 5%** | One wrong roast on stage kills the demo, and kills trust for real users |
| Missed slips: `off_task` rows judged anything else | ≤ 15% | Less costly than an accusation, but Gremlin must still catch most slips |
| Valid output | **100%** exactly one of the three labels | The server does no parsing or guessing |
| Minute invariance | 100% | Same activity, different minute, same label |
| Median decision time | **≤ 150 ms** per activity, served by AMD Lemonade | It runs on every app switch |
| Size | About 1B parameters or fewer; quantised file ≤ 1 GB | Has to sit beside a 4B roast writer, Whisper and Kokoro on one laptop |
| Runs offline | Yes, with no network at all | The demo runs with Wi-Fi off |

**The headline we want to be able to say on stage:** Gremlin-Judge clearly beats keyword rules on accuracy, matches or beats the prompted Qwen3.5-4B, and decides several times faster.

---

## Deliverables

1. A model file that AMD Lemonade can load and serve. **GGUF is preferred** (Lemonade serves it through llama.cpp); if the tool can't produce GGUF, any format we can run locally on the laptop.
2. The exact prompt or template the model expects at inference, so the server sends exactly what it was trained on.
3. A short model card: base model, parameter count, file size, number of training examples, and the scores from the table above.

---

## Rules

- **Never train on [`heldout_eval.jsonl`](heldout_eval.jsonl).** Don't use it as examples, and don't use it to guide data generation. It exists only to measure.
- **Use [`seed_examples.jsonl`](seed_examples.jsonl) as the gold standard** for the label policy. Generated data has to agree with it.
- **No real personal data.** All tasks and titles are made up.

---

## Not in scope

- **Writing the roast.** A general model (Qwen3.5-4B) writes the lines. Gremlin-Judge only labels.
- **Reading page content, screenshots or audio.** Only task, device, app, title and minute.
- **Other languages.**
- **Learning a user's personal preferences.** That's on the roadmap (personal fine-tuning on the user's own allow and deny decisions).

---

## Timebox and fallback

| Time | What happens |
|---|---|
| 12:15 | Training starts with this objective and the seed examples |
| **15:00** | **Decision point.** If the model meets the targets, it replaces the prompted judge. If not, the app ships on the prompted Qwen3.5-4B, and the comparison table shows whatever Gremlin-Judge reached. |
| 15:30 | Final numbers go into the README results table |

Gremlin never depends on this model to work. The model is what makes Gremlin fast, private and right about the hard cases.
