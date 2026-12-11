"""Thin client for AMD Lemonade's OpenAI-compatible API (C1).

Three calls, no retries, no swallowing of errors: callers (voice.py, prompts.py)
decide what a failure means. Every call takes an optional `timeout=` in seconds.
"""
from __future__ import annotations

import os
import re

import httpx

from server import config

# Also send llama.cpp's own switch for Qwen3 thinking. Lemonade's llamacpp backend and a bare
# llama-server both honour it; servers that don't know the field ignore it.
# Set GREMLIN_TEMPLATE_KWARGS=0 if a server ever rejects it.
SEND_TEMPLATE_KWARGS = os.environ.get("GREMLIN_TEMPLATE_KWARGS", "1") != "0"

_client = httpx.Client(base_url=config.LEMONADE_URL, timeout=config.LEMONADE_TIMEOUT)

_THINK = re.compile(r"<think>.*?(</think>|$)", re.S | re.I)


def chat(model: str, messages: list[dict], **kw) -> str:
    """Chat completion -> text. Always sends enable_thinking: false.

    Extra keyword args go into the request body (temperature, max_tokens, response_format...),
    except `timeout`, which is the HTTP timeout for this one call.
    """
    timeout = kw.pop("timeout", None)
    body = {"model": model, "messages": messages, **kw, "enable_thinking": False}
    if SEND_TEMPLATE_KWARGS:
        body.setdefault("chat_template_kwargs", {"enable_thinking": False})
    r = _client.post("/chat/completions", json=body,
                     timeout=timeout if timeout is not None else config.LEMONADE_TIMEOUT)
    r.raise_for_status()
    text = r.json()["choices"][0]["message"].get("content") or ""
    return _THINK.sub("", text).strip()


def transcribe(wav: bytes, timeout: float | None = None) -> str:
    """Speech to text. Lemonade's Whisper accepts WAV only."""
    r = _client.post(
        "/audio/transcriptions",
        files={"file": ("audio.wav", wav, "audio/wav")},
        data={"model": config.STT_MODEL, "response_format": "text"},
        timeout=timeout if timeout is not None else config.LEMONADE_TIMEOUT,
    )
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    if "json" in ctype:
        return (r.json().get("text") or "").strip()
    return r.text.strip()


def speech(text: str, timeout: float | None = None) -> bytes:
    """Text to speech -> WAV bytes."""
    r = _client.post("/audio/speech", json={
        "model": config.TTS_MODEL, "input": text, "voice": config.VOICE,
        "speed": config.VOICE_SPEED, "response_format": "wav",
    }, timeout=timeout if timeout is not None else config.LEMONADE_TIMEOUT)
    r.raise_for_status()
    return r.content


def warm(model: str | None = None) -> None:
    """One-token request so the model is loaded before it matters. Raises on failure."""
    chat(model or config.ROAST_MODEL, [{"role": "user", "content": "hi"}], max_tokens=1, temperature=0)
