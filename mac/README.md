# Inky.app

The macOS menu-bar app for Inky. It starts the Python server if none is running, watches the
front window through the Accessibility API, minimises windows when the server asks, puts Inky in
the MacBook notch, and gives you a global hold-to-talk key.

## Run it

```bash
cd mac && ./build.sh            # builds mac/build/Inky.app (release, ad-hoc signed)
open build/Inky.app
```

On first launch macOS asks for Accessibility. Open System Settings › Privacy & Security ›
Accessibility and switch Inky on. Nothing else needs that permission: the Python server runs as
Inky's child process, so macOS counts it under the same grant. Inky lives in the menu bar (the ink
drop). From there you can start and end a session, switch demo timings, open the full window, pick the notch
style and preview every state. Hold **⌥Space** to talk; macOS asks for the microphone the first time.
Quit from the menu: that also stops the server, but only if Inky started it. If a server was
already answering on the port, Inky uses it and leaves it running.

**Rebuilds and the Accessibility grant.** Ad-hoc signatures change whenever the binary changes,
so macOS treats each changed build as a new app, and the old switch in Settings stops working
even though it still looks on. `build.sh` warns you when that happens. To fix it, run
`tccutil reset Accessibility ai.formzo.inky`, open the app and switch it on again. Rebuilding with
no code changes keeps the same signature and the grant. Signing with a real identity
(`INKY_SIGN_ID="Apple Development: …" ./build.sh`) keeps the grant across every rebuild.

## What it does

| Part | How |
|---|---|
| Server | `GET /ping`. If nothing answers, it starts `<repo>/.venv/bin/python -m uvicorn server.main:app --host 0.0.0.0 --port 8000` from the repo root and logs to `~/Library/Logs/Inky/server.log`. The child inherits Inky's environment, so `GREMLIN_*` variables pass through. |
| Watcher | Replaces `watcher/laptop.py` on this Mac. It reacts to app activation and reads the focused window's title every 0.5 s. Title cleaning, app names, ignore rules, the two-poll debounce (four for "Loading…") and the single `away` event all match `watcher/laptop.py`, and the tests in `Tests/` reuse `tests/test_watcher.py`'s cases. Posts to `/event`. |
| Enforcer | `127.0.0.1:8765`. `POST /minimise {"expect_app", "expect_title"}` returns `{"minimised": bool, "reason"?}`. It never minimises Inky's own windows, the Finder desktop or system UI, and never acts when nothing is focused. If a full-screen window refuses to minimise, it hides the app instead (`"how": "hidden"`). `GET /frontmost` returns `{"app", "title", "frame": [x, y, w, h]}` in AX coordinates, or 403 `accessibility_not_granted`. `GET /ping` returns `{"ok", "trusted"}`. |
| Notch | Inky's home. See [Inky in the notch](#inky-in-the-notch). |
| Overlay (classic, off by default) | A click-through, non-activating panel showing `/?overlay=1`, which moves with `/state` every 300 ms. It sits small in the bottom-right corner when you're calm. On a slip (level 1–2, laptop off task) it hops onto the off-task window's title bar. At level 3 it goes big and centred over a 35 % dim until the line has been spoken and 3 s have passed, then perches. A phone slip puts it centre-bottom; break, bargain and report put it in the corner at medium size. The report also opens the full window. |
| Push-to-talk | ⌥Space (⌃⌥Space if that's taken), using a Carbon hotkey, so no Input Monitoring permission is needed. It records while you hold. Holds under 300 ms are ignored. On release it converts to 16 kHz mono 16-bit WAV and sends `POST /talk` with multipart `audio`. |

## Inky in the notch

A borderless, non-activating panel sits on the notch, one level above the menu bar and below
menus and alerts, on every Space and over full-screen apps. It's click-through except over Inky's
visible shape, and hovering that shape holds a line or report open. Everything is native SwiftUI
drawn from one deterministic frame, driven by springs (anticipation, overshoot, settle), so live,
offscreen renders and videos are identical. With Reduce Motion on, morphs become short crossfades.
It drops to 10–15 fps for slow loops and pauses entirely when nothing moves.

The notch rect comes from `NSScreen` (`safeAreaInsets`, `auxiliaryTopLeftArea/RightArea`) on the
built-in display. A screen with no notch gets a virtual one of the same proportions, top centre.

| State (`/state`) | What the notch does |
|---|---|
| idle | Nothing: exactly the hardware notch. |
| focus, on task | Inky's eyes under the notch, slow blinks, an emerald timer hairline. |
| focus, watching / off task | Eyes slide toward the front window's side. |
| level 1 | Morphs out; Inky and his line typed in; mouth moves while `speaking`; folds ~2.5 s after. |
| level 2 | Bigger, sharper corners, angrier, a shake, a red edge. |
| level 3 | Drops into a large panel over a separate click-through dim, ink splatter, a heavy thud. |
| proud | A bounce and an emerald flourish. |
| break | The break countdown. |
| bargain | "Why are you quitting?" with the 30 s ring from `bargain.seconds_left`. |
| report | A card: focus minutes, slips, worst app, quit reason. Click opens the full window. |
| server down | Dim, grey eyes. |
| ⌥Space held | The notch widens with a live microphone waveform. |

Three styles, under Menu › Notch style (saved in `defaults read ai.formzo.inky NotchStyle`):

- **Island**: the Dynamic Island language. Black capsule, SF Pro Rounded, Inky in a corner of it.
- **Ink spill** (default): metaball liquid. Ink drips out of the notch and Inky hangs from it; his
  line writes itself in Source Serif like wet ink drying; folding pulls the ink back up. Level 3 is
  a falling drop, a splash and stains.
- **Peek**: Inky lives behind the notch, peeks round its edge, slides out along the menu bar with a
  card, and drops below it at level 3.

Menu › Preview states plays a 71 s scripted tour of every state without the server. From a shell:

```bash
build/Inky.app/Contents/MacOS/Inky --showcase ink     # island | ink | peek; quits when done, never touches the server
```

## Hooks for the page

The overlay and the full window set `window.__INKY_NATIVE__ = true` and the `inky-native` class on
`<html>`. The overlay also gets two events:
`window.addEventListener('inky:listening', e => e.detail.on)` (⌥Space is held down) and
`'inky:heard'` with `{heard, reply}`.

## Settings

| Env / default | Meaning |
|---|---|
| `INKY_REPO` / `defaults write ai.formzo.inky RepoPath …` | Repo root. Otherwise Inky uses the path `build.sh` baked in, then the folder above `mac/`. |
| `INKY_SERVER_PORT` (8000), `INKY_SERVER_HOST` (0.0.0.0) | Port Inky talks to, and the host a server it starts binds to. |
| `INKY_ENFORCE_PORT` (8765) | The enforcer's port. |
| `INKY_HEADLESS=1` | For tests: no status item, overlay, hotkey or prompts. |
| `INKY_NO_PROMPT=1` | Skip the Accessibility prompt. |

Logs are in `~/Library/Logs/Inky/` (`inky.log` and `server.log`). Menu › Open logs opens the folder.

## Develop

```bash
swift test                       # title/app parity, debounce, enforcement, overlay math, notch geometry, state -> emotion -> notch, WAV, HTTP
.build/release/Inky --render-glyphs /tmp/inky-glyphs   # every menu-bar face plus the icon, as PNGs
.build/release/Inky --render-notch /tmp/notch [island ink peek] [--stills] [--fps 60]   # every state at 2x + sheets + 3 MP4 transitions per style
.build/release/Inky --selftest-talk http://127.0.0.1:8000  # synthetic clip -> WAV -> POST /talk
```

`Sources/InkyCore` holds the pure logic and has no AppKit (the notch's geometry, emotion and
state machine are in `Notch.swift`, `Emotion.swift`, `Showcase.swift`). `Sources/Inky` is the app;
`Sources/Inky/Notch/` is the notch: `InkyCharacter.swift` (the character, one view),
`NotchModel.swift` (springs and the frame), one file per style, and `NotchController.swift` (the panel).
