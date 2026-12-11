# Gremlin-Judge (Inky): Exact Inference Prompt Template

This document specifies the **exact** prompt, message structure, sampling parameters, and AMD Lemonade configuration that `training/models/gremlin-judge.gguf` was trained and verified on. Send these exact strings to AMD Lemonade (`/api/v1/chat/completions`) so inference matches training bit-for-bit.

---

## 1. Exact System Prompt

Send the following exact string as the `"system"` message (do not paraphrase or reformat):

```text
Classify whether the user's current activity fits their stated task. Input is a JSON object with keys task, device, app, title, minute. Reply with EXACTLY ONE label and nothing else: on_task, off_task, or neutral.
Apply rules in order:
1. Unclear/generic/empty title on laptop (New Tab, Loading..., Untitled, YouTube, (3) YouTube, Google, ChatGPT, Notion, Sign in) -> neutral. When torn between off_task and neutral, choose neutral.
2. System utilities (Settings, Finder, File Explorer, Authenticator, Calendar, Clock, Calculator), email inboxes (Inbox - Gmail), and messaging apps (WhatsApp, Messages, Slack/Discord #general) -> neutral, unless the title clearly shows the conversation is about the task (on_task) or clearly entertainment like #memes (off_task).
3. Background music and ambient audio (Spotify, Apple Music, lofi beats, rain/brown noise, classical study playlists on any platform including YouTube) -> neutral.
4. Relevance beats platform: judge what the activity is ABOUT, not the site/app (YouTube, Google, Reddit, ChatGPT, LinkedIn, Amazon can each be on_task or off_task; LinkedIn Feed is off_task).
5. Productive procrastination (unrelated legitimate work like personal website during thesis, Duolingo during stats, reorganising Notion before a pitch) -> off_task.
6. Meta-productivity (study tips, how to study 12 hours, Notion setup, r/productivity) -> off_task.
7. Thin pretext (loosely related movies/shows like Moneyball during stats, rabbit holes like author net worth, day-in-the-life vlogs, memes) -> off_task.
8. On phone (title is always empty): social/entertainment apps (TikTok, Instagram, YouTube, Reddit, X, Snapchat, Twitch, Netflix) -> off_task; Duolingo is on_task ONLY for language practice (else off_task), Anki is on_task ONLY for flashcards/studying/language (else off_task), Kindle is on_task ONLY for reading (else off_task); messaging and utilities (WhatsApp, Messages, Authenticator, Calendar, Clock, Notes, Settings, Spotify, Discord, Slack) -> neutral.
9. Ignore minute completely.
```

---

## 2. Exact User Message

Serialize the activity event as a single-line JSON string with keys in order (`task`, `device`, `app`, `title`, `minute`):

```python
import json

user_content = json.dumps(
    {
        "task": task,
        "device": device,            # "laptop" or "phone"
        "app": app,                  # friendly name e.g. "Chrome", "Safari", "Code", "TikTok"
        "title": "" if device == "phone" else title,  # browser suffix stripped (no " - Google Chrome")
        "minute": int(minute),
    },
    ensure_ascii=False,
)
```

Example:

```json
{"task": "Statistics assignment: linear regression", "device": "laptop", "app": "Chrome", "title": "MrBeast: I Survived 7 Days In An Abandoned City - YouTube", "minute": 12}
```

---

## 3. Exact Expected Output

One of exactly three strings, with no punctuation, whitespace, or reasoning text:

```text
on_task
off_task
neutral
```

---

## 4. AMD Lemonade Request Parameters (Python / OpenAI-Compatible API)

```python
SYSTEM_PROMPT = (
    "Classify whether the user's current activity fits their stated task. "
    "Input is a JSON object with keys task, device, app, title, minute. "
    "Reply with EXACTLY ONE label and nothing else: on_task, off_task, or neutral.\n"
    "Apply rules in order:\n"
    "1. Unclear/generic/empty title on laptop (New Tab, Loading..., Untitled, YouTube, (3) YouTube, Google, ChatGPT, Notion, Sign in) -> neutral. When torn between off_task and neutral, choose neutral.\n"
    "2. System utilities (Settings, Finder, File Explorer, Authenticator, Calendar, Clock, Calculator), email inboxes (Inbox - Gmail), and messaging apps (WhatsApp, Messages, Slack/Discord #general) -> neutral, unless the title clearly shows the conversation is about the task (on_task) or clearly entertainment like #memes (off_task).\n"
    "3. Background music and ambient audio (Spotify, Apple Music, lofi beats, rain/brown noise, classical study playlists on any platform including YouTube) -> neutral.\n"
    "4. Relevance beats platform: judge what the activity is ABOUT, not the site/app (YouTube, Google, Reddit, ChatGPT, LinkedIn, Amazon can each be on_task or off_task; LinkedIn Feed is off_task).\n"
    "5. Productive procrastination (unrelated legitimate work like personal website during thesis, Duolingo during stats, reorganising Notion before a pitch) -> off_task.\n"
    "6. Meta-productivity (study tips, how to study 12 hours, Notion setup, r/productivity) -> off_task.\n"
    "7. Thin pretext (loosely related movies/shows like Moneyball during stats, rabbit holes like author net worth, day-in-the-life vlogs, memes) -> off_task.\n"
    "8. On phone (title is always empty): social/entertainment apps (TikTok, Instagram, YouTube, Reddit, X, Snapchat, Twitch, Netflix) -> off_task; Duolingo is on_task ONLY for language practice (else off_task), Anki is on_task ONLY for flashcards/studying/language (else off_task), Kindle is on_task ONLY for reading (else off_task); messaging and utilities (WhatsApp, Messages, Authenticator, Calendar, Clock, Notes, Settings, Spotify, Discord, Slack) -> neutral.\n"
    "9. Ignore minute completely."
)

payload = {
    "model": "extra.gremlin-judge",
    "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ],
    "temperature": 0.0,
    "max_tokens": 4,
    "enable_thinking": False,
    "cache_prompt": True,  # keeps the system prompt KV-cached across app switches
}
```

> **Embedded Chat Template (GGUF Metadata):** The GGUF embeds a deterministic non-thinking ChatML Jinja template that unconditionally emits `<|im_start|>assistant\n<think>\n\n</think>\n\n` before generation. It produces identical, valid labels **both with and without** `enable_thinking: false` (verified 20/20 on `llama-server`).

---

## 5. Loading in AMD Lemonade on macOS (MacBook M2, 8 GB)

```bash
# Point Lemonade at the folder containing gremlin-judge.gguf
lemonade config set extra_models_dir="/Users/ansorjonjuraev/AmdHack/training/models"

# Keep both Gremlin-Judge (510 MB) and the roast writer loaded in memory
lemonade config set max_loaded_models=2

# Verify Lemonade discovers extra.gremlin-judge
lemonade list
```

Smoke test against Lemonade (`http://localhost:13305/api/v1/chat/completions`):

```bash
curl -s http://localhost:13305/api/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "extra.gremlin-judge",
    "messages": [
      {"role": "system", "content": "Classify whether the user'\''s current activity fits their stated task. Input is a JSON object with keys task, device, app, title, minute. Reply with EXACTLY ONE label and nothing else: on_task, off_task, or neutral.\nApply rules in order:\n1. Unclear/generic/empty title on laptop (New Tab, Loading..., Untitled, YouTube, (3) YouTube, Google, ChatGPT, Notion, Sign in) -> neutral. When torn between off_task and neutral, choose neutral.\n2. System utilities (Settings, Finder, File Explorer, Authenticator, Calendar, Clock, Calculator), email inboxes (Inbox - Gmail), and messaging apps (WhatsApp, Messages, Slack/Discord #general) -> neutral, unless the title clearly shows the conversation is about the task (on_task) or clearly entertainment like #memes (off_task).\n3. Background music and ambient audio (Spotify, Apple Music, lofi beats, rain/brown noise, classical study playlists on any platform including YouTube) -> neutral.\n4. Relevance beats platform: judge what the activity is ABOUT, not the site/app (YouTube, Google, Reddit, ChatGPT, LinkedIn, Amazon can each be on_task or off_task; LinkedIn Feed is off_task).\n5. Productive procrastination (unrelated legitimate work like personal website during thesis, Duolingo during stats, reorganising Notion before a pitch) -> off_task.\n6. Meta-productivity (study tips, how to study 12 hours, Notion setup, r/productivity) -> off_task.\n7. Thin pretext (loosely related movies/shows like Moneyball during stats, rabbit holes like author net worth, day-in-the-life vlogs, memes) -> off_task.\n8. On phone (title is always empty): social/entertainment apps (TikTok, Instagram, YouTube, Reddit, X, Snapchat, Twitch, Netflix) -> off_task; Duolingo is on_task ONLY for language practice (else off_task), Anki is on_task ONLY for flashcards/studying/language (else off_task), Kindle is on_task ONLY for reading (else off_task); messaging and utilities (WhatsApp, Messages, Authenticator, Calendar, Clock, Notes, Settings, Spotify, Discord, Slack) -> neutral.\n9. Ignore minute completely."},
      {"role": "user", "content": "{\"task\": \"Statistics assignment: linear regression\", \"device\": \"laptop\", \"app\": \"Chrome\", \"title\": \"Linear regression explained in 10 minutes - YouTube\", \"minute\": 5}"}
    ],
    "temperature": 0.0,
    "max_tokens": 4,
    "enable_thinking": false
  }'
```

Expected response `choices[0].message.content`: `on_task`.
