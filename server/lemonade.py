"""Thin client for AMD Lemonade's OpenAI-compatible API (C1).

Three calls, no retries, no swallowing of errors: callers (voice.py, prompts.py)
decide what a failure means. Every call takes an optional `timeout=` in seconds.
"""
from __future__ import annotations

import os
import re
import threading
import time

import httpx

from server import config, ledger

# Also send llama.cpp's own switch for Qwen3 thinking. Lemonade's llamacpp backend and a bare
# llama-server both honour it; servers that don't know the field ignore it.
# Set GREMLIN_TEMPLATE_KWARGS=0 if a server ever rejects it.
SEND_TEMPLATE_KWARGS = os.environ.get("GREMLIN_TEMPLATE_KWARGS", "1") != "0"

_client = httpx.Client(base_url=config.LEMONADE_URL, timeout=config.LEMONADE_TIMEOUT)
_swap_lock = threading.Lock()


def _swap_host(url: str) -> str | None:
    """127.0.0.1 <-> localhost, or None for any other host (a LAN address or a name we leave alone)."""
    if "://127.0.0.1" in url:
        return url.replace("://127.0.0.1", "://localhost", 1)
    if "://localhost" in url:
        return url.replace("://localhost", "://127.0.0.1", 1)
    return None


def _post(path: str, **kw) -> httpx.Response:
    """POST on the shared keep-alive client. If the connection is refused, try the other loopback
    name once (a Lemonade told to listen on "localhost" may bind ::1 only); when that one answers,
    it becomes the client for every later call. Thread-safe: callers run on worker threads."""
    global _client
    client = _client
    try:
        return client.post(path, **kw)
    except httpx.ConnectError:
        with _swap_lock:
            if _client is not client:              # another thread already switched: use its client
                return _client.post(path, **kw)
            alt = _swap_host(str(client.base_url))
            if not alt:
                raise
            other = httpx.Client(base_url=alt, timeout=config.LEMONADE_TIMEOUT)
            try:
                r = other.post(path, **kw)
            except httpx.ConnectError:
                other.close()
                raise
            _client = other                        # the old client is left to the GC: a request may still use it
            return r


_THINK = re.compile(r"<think>.*?(</think>|$)", re.S | re.I)


def chat(model: str, messages: list[dict], **kw) -> str:
    """Chat completion -> text. Always sends enable_thinking: false.

    Extra keyword args go into the request body (temperature, max_tokens, response_format...),
    except `timeout`, which is the HTTP timeout for this one call.
    """
    timeout = kw.pop("timeout", None)
    # For the proof panel: judge calls are the tiny ones (a label, <= 8 tokens).
    kind = kw.pop("_kind", None) or ("judge" if (kw.get("max_tokens") or 99) <= 8 else "chat")
    body = {"model": model, "messages": messages, **kw, "enable_thinking": False}
    if SEND_TEMPLATE_KWARGS:
        body.setdefault("chat_template_kwargs", {"enable_thinking": False})
    t0 = time.perf_counter()
    try:
        r = _post("/chat/completions", json=body,
                         timeout=timeout if timeout is not None else config.LEMONADE_TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except Exception:
        ledger.record(model, kind, 0, ok=False)
        raise
    ledger.record(model, kind, (time.perf_counter() - t0) * 1000,
                  (data.get("usage") or {}).get("total_tokens") or 0)
    text = data["choices"][0]["message"].get("content") or ""
    return _THINK.sub("", text).strip()


def transcribe(wav: bytes, timeout: float | None = None) -> str:
    """Speech to text. Lemonade's Whisper accepts WAV only."""
    t0 = time.perf_counter()
    try:
        r = _post(
            "/audio/transcriptions",
            files={"file": ("audio.wav", wav, "audio/wav")},
            data={"model": config.STT_MODEL, "response_format": "text"},
            timeout=timeout if timeout is not None else config.LEMONADE_TIMEOUT,
        )
        r.raise_for_status()
    except Exception:
        ledger.record(config.STT_MODEL, "stt", 0, ok=False)
        raise
    ledger.record(config.STT_MODEL, "stt", (time.perf_counter() - t0) * 1000)
    ctype = r.headers.get("content-type", "")
    if "json" in ctype:
        return (r.json().get("text") or "").strip()
    return r.text.strip()


def speech(text: str, timeout: float | None = None) -> bytes:
    """Text to speech -> WAV bytes."""
    t0 = time.perf_counter()
    try:
        r = _post("/audio/speech", json={
            "model": config.TTS_MODEL, "input": text, "voice": config.VOICE,
            "speed": config.VOICE_SPEED, "response_format": "wav",
        }, timeout=timeout if timeout is not None else config.LEMONADE_TIMEOUT)
        r.raise_for_status()
    except Exception:
        ledger.record(config.TTS_MODEL, "tts", 0, ok=False)
        raise
    ledger.record(config.TTS_MODEL, "tts", (time.perf_counter() - t0) * 1000)
    return r.content


def warm(model: str | None = None) -> None:
    """One-token request so the model is loaded before it matters. Raises on failure."""
    chat(model or config.ROAST_MODEL, [{"role": "user", "content": "hi"}], max_tokens=1, temperature=0, _kind="warmup")
