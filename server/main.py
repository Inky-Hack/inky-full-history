"""Inky server: endpoints, serves ui/, background tick (B1).

Run: uvicorn server.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import logging
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from server import config, ledger
from server.session import _call, _warmup, session

UI_DIR = Path(__file__).resolve().parent.parent / "ui"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("inky")


async def _ticker() -> None:
    while True:
        try:
            await asyncio.to_thread(session.tick)
        except Exception as e:  # never let the tick loop die
            log.warning("tick: %r", e)
        await asyncio.sleep(config.TICK_SECONDS)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm the models in the background so nothing loads cold on stage; never blocks startup.
    threading.Thread(target=_warmup, daemon=True, name="warmup").start()
    task = asyncio.create_task(_ticker())
    log.info("Inky up: demo=%s judge=%s lemonade=%s", config.demo(), config.JUDGE, config.LEMONADE_URL)
    yield
    task.cancel()


app = FastAPI(title="Inky", lifespan=lifespan)
# No CORS middleware on purpose: the page and the phone UI are served from this server (same origin)
# and Inky.app is native, so none of them need it. A wildcard would let any website open in the
# browser read /state (the window titles Inky judges) and /proof.


class Event(BaseModel):
    device: Literal["laptop", "phone"] = "laptop"
    app: str
    title: str = ""
    ts: str | None = None
    away: bool = False   # Inky's own page / an ignored window is in front: neutral, keep the context


@app.get("/ping")
def ping():
    return {"ok": True}


@app.post("/event")
def event(ev: Event):
    d = ev.model_dump()
    d["ts"] = d["ts"] or time.strftime("%Y-%m-%dT%H:%M:%S")
    label = session.on_event(d)
    log.info("event: %s | %s | %s%s -> %s", d["device"], d["app"], d["title"], " (away)" if d["away"] else "", label)
    return {"label": label}


@app.api_route("/toggle", methods=["GET", "POST"])
def toggle():
    return session.toggle()


@app.get("/phone")
def phone(app: str, event: str = "open"):
    log.info("phone: %s %s", app, event)
    if event == "close":
        return session.phone_close(app)
    return session.phone_open(app)


@app.get("/phone/verdict")
def phone_verdict(app: str):
    out = session.phone_verdict(app)
    log.info("phone verdict: %s -> %s", app, out)
    return out


@app.post("/talk")
async def talk(audio: UploadFile | None = File(None), text: str | None = Form(None)):
    said = (text or "").strip()
    if not said and audio is not None:
        wav = await audio.read()
        said = await asyncio.to_thread(_call, "server.voice", "transcribe", wav, default="")
        said = (said or "").strip() if isinstance(said, str) else ""
    if not said:
        return {"heard": "", "reply": "", "intent": None}
    return await asyncio.to_thread(session.talk, said)


@app.post("/demo")
def demo(on: int = 1):
    config.set_demo(bool(on))
    log.info("demo mode %s", config.demo())
    return {"demo": config.demo()}


@app.get("/config")
def get_config():
    """The timings in force right now (the UI can show grace and Pomodoro lengths)."""
    return {"demo": config.demo(), "judge": config.JUDGE, **dataclasses.asdict(config.t())}


@app.get("/state")
def state():
    # voice.playing() (lip-sync); _call never raises. `voice` was never imported here, so this was always None.
    speaking = _call("server.voice", "playing", default=None)
    return {**session.state(), "demo": config.demo(), "speaking": speaking}


@app.get("/proof")
def proof():
    """Every model call Lemonade served on this laptop, and where Inky's live connections go."""
    return {
        **ledger.snapshot(),
        "lemonade": config.LEMONADE_URL,
        "stack": {"judge": config.JUDGE,
                  "judge_model": {"prompted": config.PROMPTED_JUDGE_MODEL,
                                  "gremlin": config.GREMLIN_JUDGE_MODEL}.get(config.JUDGE),
                  "roast": config.ROAST_MODEL,
                  "stt": config.STT_MODEL,
                  "tts": config.TTS_MODEL if getattr(config, "VOICE_SOURCE", "tts") == "tts"
                  else "pre-recorded library (assets/voice/posh_josh, played offline)"},
    }


if UI_DIR.exists():
    app.mount("/", StaticFiles(directory=UI_DIR, html=True), name="ui")
