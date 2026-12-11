"""Fake AMD Lemonade for development on machines without it (e.g. a Mac).

Run:  .venv/bin/python -m uvicorn tools.mock_lemonade:app --port 13305
Then the server talks to it at the same URL as the real Lemonade.

- /api/v1/chat/completions: judge calls (max_tokens <= 8) get a crude keyword label;
  json_object calls get a talk-back JSON; everything else gets a canned roast line.
- /api/v1/audio/speech: returns a short real WAV (a beep), so playback paths work.
- /api/v1/audio/transcriptions: requires a WAV (RIFF header) like the real Whisper; returns fixed text.
"""
from __future__ import annotations

import io
import json
import math
import struct
import wave

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response

app = FastAPI(title="mock-lemonade")
MODELS = ["Qwen3.5-4B-GGUF", "Whisper-Base", "kokoro-v1"]
OFF = ("mrbeast", "tiktok", "netflix", "instagram", "snapchat", "steam", "#memes", "pizza", "study tips")
ON = ("regression", "p-value", "statistic", "lecture", "khan academy", "docs", "overleaf", "chapter")


def _label(text: str) -> str:
    t = text.lower()
    if any(k in t for k in OFF):
        return "off_task"
    if any(k in t for k in ON):
        return "on_task"
    return "neutral"


def _completion(content: str) -> dict:
    return {"choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}]}


@app.get("/api/v1/models")
def models():
    return {"data": [{"id": m} for m in MODELS]}


@app.post("/api/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    if body.get("enable_thinking") is not False:
        raise HTTPException(400, "mock: always send enable_thinking: false")
    last = body["messages"][-1]["content"]
    if (body.get("max_tokens") or 99) <= 8:
        return _completion(_label(last))
    if (body.get("response_format") or {}).get("type") == "json_object":
        low = last.lower()
        if "lecture" in low or "for class" in low:
            out = {"reply": "Fine, that video's allowed. If I catch Shorts, we're done.", "intent": "allow", "deal_minutes": None}
        elif "minute" in low and ("two more" in low or "2 more" in low):
            out = {"reply": "Deal: two minutes, then back.", "intent": "deal", "deal_minutes": 2}
        elif "rough day" in low:
            out = {"reply": "Okay. Gentle mode. One small step, together.", "intent": "rough_day", "deal_minutes": None}
        else:
            out = {"reply": "Research. Sure. Back to work.", "intent": "excuse", "deal_minutes": None}
        return _completion(json.dumps(out))
    return _completion("[mock] That is not on the syllabus. Back to work, champ.")


def _beep_wav(seconds: float = 0.4, hz: float = 660.0, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = b"".join(
            struct.pack("<h", int(6000 * math.sin(2 * math.pi * hz * i / rate))) for i in range(int(seconds * rate))
        )
        w.writeframes(frames)
    return buf.getvalue()


@app.post("/api/v1/audio/speech")
async def speech(req: Request):
    body = await req.json()
    if not body.get("input"):
        raise HTTPException(400, "empty input")
    return Response(_beep_wav(), media_type="audio/wav")


@app.post("/api/v1/audio/transcriptions")
async def transcriptions(file: UploadFile = File(...), model: str = Form(...), response_format: str = Form("json")):
    data = await file.read()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise HTTPException(400, "mock: Whisper accepts WAV only")
    text = "it's for the lecture"
    if response_format == "text":
        return PlainTextResponse(text)
    return {"text": text}
