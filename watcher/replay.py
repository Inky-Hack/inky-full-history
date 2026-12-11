"""Scripted event player: rehearse Inky without touching real windows or a phone.

    python watcher/replay.py m1                  # the 13:00 checkpoint: lecture quiet, MrBeast roasted, praise
    python watcher/replay.py demo                # every beat of the 3-minute demo script
    python watcher/replay.py phone TikTok        # exactly what the iPhone "Is Opened" Shortcut does
    python watcher/replay.py phone TikTok --close-early     # closed inside the grace: expect silence
    python watcher/replay.py event Chrome "Moneyball (2011) - Netflix"
    python watcher/replay.py away                # what the watcher posts when Inky's own page is in front
    python watcher/replay.py state

Options: --server URL (env GREMLIN_SERVER, default http://127.0.0.1:8000), --no-demo (keep normal
timings; m1 and demo switch demo mode on by default). Stdlib + httpx only.

Heads-up on the demo laptop: at level 2 the server minimises the REAL front window,
which during a replay is the terminal you're running this from.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import httpx

try:
    from watcher.laptop import fast_local
except ImportError:  # run from inside watcher/
    from laptop import fast_local  # type: ignore

# 127.0.0.1, not localhost: on Windows localhost tries ::1 first and pays 1-2 s per new connection.
DEFAULT_SERVER = os.environ.get("GREMLIN_SERVER", "http://127.0.0.1:8000")
LECTURE = "Linear regression explained in 10 minutes - YouTube"
MRBEAST = "MrBeast: I Survived 7 Days In An Abandoned City - YouTube"
REDDIT = "What's a smell you'll never forget? : r/AskReddit"
NETFLIX = "Moneyball (2011) - Netflix"

T0 = time.monotonic()


class Gremlin:
    """Thin client for the server's HTTP contract (docs/PLAN.md, Shared contracts)."""

    def __init__(self, server: str) -> None:
        self.base = fast_local(server).rstrip("/")
        self.c = httpx.Client(base_url=self.base, timeout=httpx.Timeout(30.0, connect=3.0))
        self.checks: list[tuple[str, bool]] = []

    def get(self, path: str, **params) -> dict:
        r = self.c.get(path, params=params or None)
        r.raise_for_status()
        return r.json()

    def post(self, path: str, json: dict | None = None, data: dict | None = None, **params) -> dict:
        r = self.c.post(path, json=json, data=data, params=params or None)
        r.raise_for_status()
        return r.json()

    def state(self) -> dict:
        return self.get("/state")

    # --- actions -----------------------------------------------------------------------
    def toggle(self, why: str = "NFC tap") -> dict:
        r = self.post("/toggle")
        say(f"POST /toggle ({why})", r)
        return r

    def talk(self, text: str) -> dict:
        r = self.post("/talk", data={"text": text})
        say(f'POST /talk "{text}"', r)
        return r

    def event(self, app: str, title: str, away: bool = False) -> str:
        ev = {"device": "laptop", "app": app, "title": title, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if away:
            ev["away"] = True
        label = self.post("/event", json=ev).get("label", "?")
        say(f"POST /event {app} | {title}" + (" (away)" if away else ""), f"-> {label}")
        return label

    def phone(self, app: str, close_early: bool = False, hold: float = 0.0) -> dict:
        """Mirror of the iPhone Shortcut: open -> Wait <wait> s -> verdict -> speak / bounce -> close."""
        r = self.get("/phone", app=app, event="open")
        wait = float(r.get("wait", 5) or 5)
        say(f"GET /phone?app={app}&event=open", r)
        waited = 0.0
        if close_early:                       # the separate "Is Closed" automation fires mid-wait
            waited = min(2.0, wait / 2)
            time.sleep(waited)
            say(f"GET /phone?app={app}&event=close (closed inside the grace)", self.get("/phone", app=app, event="close"))
        time.sleep(wait - waited)
        v = self.get("/phone/verdict", app=app)
        say(f"GET /phone/verdict?app={app}", v)
        if v.get("say"):
            say("phone speaks", f'"{v["say"]}"')
        if v.get("action") == "bounce":
            say("phone bounces", f"opens {self.base}/")
        if not close_early:
            if hold:
                time.sleep(hold)
            say(f"GET /phone?app={app}&event=close", self.get("/phone", app=app, event="close"))
        return v

    # --- helpers -----------------------------------------------------------------------
    def fresh_session(self, task: str, demo: bool) -> None:
        """Get to awaiting_task whatever state the server is in, then give it the task."""
        if demo is not None:
            say("POST /demo", self.post("/demo", on=int(demo)))
        for _ in range(5):
            phase = self.state().get("phase")
            if phase == "awaiting_task":
                break
            self.toggle(f"from {phase}")
            time.sleep(1.7)   # server ignores toggles within 1.5 s (NFC double-fire debounce)
        else:
            print("  ! could not reach awaiting_task; continuing anyway")
        self.talk(task)
        show(self.state())

    def watch(self, seconds: float, until=None) -> dict:
        """Print every change of phase / level / label / last_line for up to `seconds`."""
        end = time.monotonic() + seconds
        prev = None
        st = self.state()
        while True:
            snap = (st.get("phase"), st.get("level"), (st.get("activity") or {}).get("label"), st.get("last_line"))
            if snap != prev:
                show(st)
                prev = snap
            if until and until(st):
                return st
            if time.monotonic() >= end:
                return st
            time.sleep(0.5)
            st = self.state()

    def check(self, name: str, ok: bool) -> None:
        self.checks.append((name, bool(ok)))
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")

    def summary(self) -> int:
        failed = [n for n, ok in self.checks if not ok]
        print(f"\n{len(self.checks) - len(failed)}/{len(self.checks)} checks passed"
              + (": " + "; ".join(failed) if failed else ""))
        return 1 if failed else 0


def stamp() -> str:
    return f"[{time.monotonic() - T0:6.1f}s]"


def say(what: str, result=None) -> None:
    print(f"{stamp()} {what}" + (f"  {result}" if result is not None else ""), flush=True)


def show(st: dict) -> None:
    a = st.get("activity") or {}
    pom = st.get("pomodoro") or {}
    print(f"{stamp()}   state: phase={st.get('phase')} level={st.get('level')} mood={st.get('mood')} "
          f"pomodoro={pom.get('index')}/{pom.get('total')} {pom.get('seconds_left')}s "
          f"| {a.get('device', '-')}:{a.get('app', '-')} -> {a.get('label', '-')} "
          f"| line: {st.get('last_line') or '-'}", flush=True)


def grace(g: Gremlin) -> float:
    return 4.0 if g.state().get("demo") else 8.0


def beat(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 70 - len(title)), flush=True)


# --- scripts ---------------------------------------------------------------------------

def run_m1(g: Gremlin, demo: bool) -> int:
    beat("M1: session start")
    g.fresh_session("Statistics assignment, one Pomodoro", demo)
    st = g.state()
    g.check("session is running (phase focus)", st.get("phase") == "focus")
    gr = grace(g)

    beat("M1: lecture video stays quiet")
    line0 = g.state().get("last_line")
    label = g.event("Chrome", LECTURE)
    g.check("lecture judged on_task", label == "on_task")
    st = g.watch(gr + 2)
    g.check("no roast for the lecture", st.get("level", 0) == 0 and st.get("last_line") == line0)

    beat("M1: MrBeast gets roasted")
    line1 = st.get("last_line")
    t = time.monotonic()
    label = g.event("Chrome", MRBEAST)
    g.check("MrBeast judged off_task", label == "off_task")
    st = g.watch(gr + 8, until=lambda s: (s.get("level") or 0) >= 1 and s.get("last_line") != line1)
    landed = (st.get("level") or 0) >= 1 and st.get("last_line") != line1
    g.check(f"roast within ~10 s (took {time.monotonic() - t:.1f} s, grace {gr:.0f} s)",
            landed and time.monotonic() - t <= gr + 6)

    beat("M1: back on task -> praise")
    line2 = st.get("last_line")
    g.event("Chrome", LECTURE)
    st = g.watch(6, until=lambda s: s.get("last_line") != line2)
    g.check("praise after returning", st.get("last_line") != line2)
    return g.summary()


def run_demo(g: Gremlin, demo: bool) -> int:
    beat("0:20 Summon: tap the tag, say the task")
    g.fresh_session("Stats assignment, one Pomodoro.", demo)
    gr = grace(g)

    beat("0:35 Context: lecture quiet, MrBeast roasted")
    g.event("Chrome", LECTURE)
    st = g.watch(gr + 1)
    line = st.get("last_line")
    g.event("Chrome", MRBEAST)
    st = g.watch(gr + 8, until=lambda s: s.get("last_line") != line)
    g.check("MrBeast roasted", st.get("last_line") != line)
    g.event("Code", "regression_hw.R - RStudio")
    g.watch(2)

    beat("1:10 Phone slip: TikTok, then talk back")
    v = g.phone("TikTok", hold=1.0)
    g.check("phone verdict has a line", bool(v.get("say")))
    r = g.talk("It's for research!")
    g.check("talk-back replied", bool(r.get("reply")))
    g.watch(2)

    beat("1:50 Judge's turn: distracting site, then again -> minimise")
    for title in (REDDIT, NETFLIX):
        line = g.state().get("last_line")
        g.event("Chrome", title)
        st = g.watch(gr + 8, until=lambda s, l=line: s.get("last_line") != l)
        g.watch(1)
    g.check("level 2 reached (server minimises the front window)", (g.state().get("level") or 0) >= 2)
    g.event("Code", "regression_hw.R - RStudio")
    g.watch(2)

    beat("2:45 Close: tap -> bargain, tap -> report card")
    g.toggle("tap 1: bargain")
    st = g.watch(2)
    g.check("bargain phase", st.get("phase") == "bargain")
    g.toggle("tap 2: really quit")
    st = g.watch(3, until=lambda s: s.get("report"))
    g.check("report card", st.get("phase") == "report" or bool(st.get("report")))
    if st.get("report"):
        print(f"  report: {st['report']}")
    return g.summary()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Replay Inky scenarios against the server.")
    ap.add_argument("script", choices=["m1", "demo", "phone", "event", "away", "state"])
    ap.add_argument("args", nargs="*", help="phone: APP | event: APP TITLE")
    ap.add_argument("--server", default=DEFAULT_SERVER)
    ap.add_argument("--no-demo", action="store_true", help="keep normal timings (m1/demo turn demo mode on)")
    ap.add_argument("--close-early", action="store_true", help="phone: close the app inside the grace period")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass

    g = Gremlin(a.server)
    try:
        g.get("/ping")
    except Exception as e:
        print(f"Server not reachable at {g.base} ({e.__class__.__name__}). Start it with:\n"
              f"  uvicorn server.main:app --host 0.0.0.0 --port 8000")
        return 2
    try:
        if a.script == "m1":
            return run_m1(g, not a.no_demo)
        if a.script == "demo":
            return run_demo(g, not a.no_demo)
        if a.script == "phone":
            g.phone(a.args[0] if a.args else "TikTok", close_early=a.close_early)
            return 0
        if a.script == "event":
            if len(a.args) < 1:
                ap.error("event needs APP [TITLE]")
            g.event(a.args[0], " ".join(a.args[1:]))
            show(g.state())
            return 0
        if a.script == "away":
            g.event("Inky", "", away=True)
            show(g.state())
            return 0
        show(g.state())
        return 0
    except httpx.HTTPError as e:
        print(f"HTTP error: {e}")
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
