"""speak() on the laptop, transcribe() for push-to-talk (C2). STUB."""
from __future__ import annotations


def speak(text: str) -> None:
    """Non-blocking, laptop speaker."""
    print("SPEAK:", text)


def transcribe(wav: bytes) -> str:
    return ""
