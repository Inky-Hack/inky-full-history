"""Thin client for AMD Lemonade's OpenAI-compatible API (C1)."""
from __future__ import annotations

import httpx

from server import config

_client = httpx.Client(base_url=config.LEMONADE_URL, timeout=config.LEMONADE_TIMEOUT)


def chat(model: str, messages: list[dict], **kw) -> str:
    """Chat completion -> text. Always sends enable_thinking: false."""
    body = {"model": model, "messages": messages, "enable_thinking": False, **kw}
    r = _client.post("/chat/completions", json=body)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""


def transcribe(wav: bytes) -> str:
    """Speech to text. Lemonade's Whisper accepts WAV only."""
    r = _client.post(
        "/audio/transcriptions",
        files={"file": ("audio.wav", wav, "audio/wav")},
        data={"model": config.STT_MODEL, "response_format": "text"},
    )
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    if "json" in ctype:
        return (r.json().get("text") or "").strip()
    return r.text.strip()


def speech(text: str) -> bytes:
    """Text to speech -> WAV bytes."""
    r = _client.post("/audio/speech", json={
        "model": config.TTS_MODEL, "input": text, "voice": config.VOICE,
        "speed": config.VOICE_SPEED, "response_format": "wav",
    })
    r.raise_for_status()
    return r.content
