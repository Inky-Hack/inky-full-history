"""Gremlin server: endpoints, serves ui/, background tick (B1).

Run: uvicorn server.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from server import config, voice
from server.session import session

UI_DIR = Path(__file__).resolve().parent.parent / "ui"


async def _ticker() -> None:
    while True:
        try:
            await asyncio.to_thread(session.tick)
        except Exception as e:  # never let the tick loop die
            print("tick:", repr(e))
        await asyncio.sleep(config.TICK_SECONDS)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_ticker())
    yield
    task.cancel()


app = FastAPI(title="Gremlin", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Event(BaseModel):
    device: str = "laptop"
    app: str
    title: str = ""
    ts: str | None = None


@app.get("/ping")
def ping():
    return {"ok": True}


@app.post("/event")
def event(ev: Event):
    d = ev.model_dump()
    d["ts"] = d["ts"] or time.strftime("%Y-%m-%dT%H:%M:%S")
    print(f"event: {d['device']} | {d['app']} | {d['title']}")
    return {"label": session.on_event(d)}


@app.api_route("/toggle", methods=["GET", "POST"])
def toggle():
    return session.toggle()


@app.get("/phone")
def phone(app: str, event: str = "open"):
    if event == "close":
        return session.phone_close(app)
    return session.phone_open(app)


@app.get("/phone/verdict")
def phone_verdict(app: str):
    return session.phone_verdict(app)


@app.post("/talk")
async def talk(audio: UploadFile | None = File(None), text: str | None = Form(None)):
    said = (text or "").strip()
    if not said and audio is not None:
        wav = await audio.read()
        said = await asyncio.to_thread(voice.transcribe, wav)
    if not said:
        return {"heard": "", "reply": ""}
    return await asyncio.to_thread(session.talk, said)


@app.post("/demo")
def demo(on: int = 1):
    config.set_demo(bool(on))
    return {"demo": config.demo()}


@app.get("/state")
def state():
    return {**session.state(), "demo": config.demo()}


if UI_DIR.exists():
    app.mount("/", StaticFiles(directory=UI_DIR, html=True), name="ui")
