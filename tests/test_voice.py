"""Tests for server/voice.py (C2). No Lemonade, no speaker: lemonade and the player are faked."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import config, lemonade, voice as V  # noqa: E402


@pytest.fixture(autouse=True)
def _tts_voice(monkeypatch):
    """This file tests the Kokoro (TTS) path; library playback is in tests/test_library.py."""
    monkeypatch.setattr(config, "VOICE_SOURCE", "tts")


def wav_for(text: str) -> bytes:
    return b"RIFF\x00\x00\x00\x00WAVE" + text.encode()


class Player:
    """Fake speaker: records what played; optionally blocks until released."""

    def __init__(self, block: bool = False):
        self.played: list[str] = []
        self.started = threading.Event()
        self.release = threading.Event()
        if not block:
            self.release.set()

    def __call__(self, wav: bytes) -> None:
        self.played.append(wav[12:].decode())
        self.started.set()
        assert self.release.wait(5), "test never released the player"


@pytest.fixture
def fake(monkeypatch):
    V.wait_idle(5)
    V._reset()
    tts_calls: list[str] = []

    def speech(text, timeout=None):
        tts_calls.append(text)
        return wav_for(text)

    monkeypatch.setattr(lemonade, "speech", speech)
    yield tts_calls
    V.wait_idle(5)
    V._reset()


def test_speak_is_non_blocking(monkeypatch, fake):
    def slow_speech(text, timeout=None):
        time.sleep(0.5)
        return wav_for(text)
    monkeypatch.setattr(lemonade, "speech", slow_speech)
    player = Player()
    monkeypatch.setattr(V, "_play", player)
    t0 = time.monotonic()
    V.speak("MrBeast. Bold choice for a stats assignment.")
    assert time.monotonic() - t0 < 0.05
    assert V.wait_idle(5)
    assert player.played == ["MrBeast. Bold choice for a stats assignment."]


def test_speak_logs_line(monkeypatch, fake, capsys):
    monkeypatch.setattr(V, "_play", Player())
    V.speak("Hello there.")
    V.wait_idle(5)
    assert "SPEAK: Hello there." in capsys.readouterr().out


def test_empty_text_is_skipped(monkeypatch, fake):
    player = Player()
    monkeypatch.setattr(V, "_play", player)
    V.speak("")
    V.speak("   ")
    V.speak(None)
    V.wait_idle(2)
    assert player.played == [] and fake == []


def test_stale_lines_dropped_only_newest_plays_next(monkeypatch, fake):
    player = Player(block=True)
    monkeypatch.setattr(V, "_play", player)
    V.speak("one")
    assert player.started.wait(2)
    V.speak("two")
    V.speak("three")
    V.speak("four")
    player.release.set()
    assert V.wait_idle(5)
    assert player.played == ["one", "four"]


def test_never_talks_over_itself(monkeypatch, fake):
    active = []
    overlaps = []

    def play(wav):
        active.append(1)
        if len(active) > 1:
            overlaps.append(1)
        time.sleep(0.05)
        active.pop()

    monkeypatch.setattr(V, "_play", play)
    threads = [threading.Thread(target=V.speak, args=(f"line {i}",)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert V.wait_idle(10)
    assert overlaps == []


def test_same_line_twice_plays_once(monkeypatch, fake):
    player = Player(block=True)
    monkeypatch.setattr(V, "_play", player)
    V.speak("TikTok again.")
    assert player.started.wait(2)
    V.speak("TikTok again.")      # laptop + phone verdict firing together
    player.release.set()
    assert V.wait_idle(5)
    assert player.played == ["TikTok again."]


def test_cache_renders_each_text_once(monkeypatch, fake):
    player = Player()
    monkeypatch.setattr(V, "_play", player)
    for _ in range(3):
        V.speak("Break's over.")
        V.wait_idle(5)
    assert player.played == ["Break's over."] * 3
    assert fake == ["Break's over."]


def test_cache_is_lru_bounded(monkeypatch, fake):
    for i in range(V.CACHE_SIZE + 10):
        V._render(f"line {i}")
    assert len(V._cache) == V.CACHE_SIZE
    assert "line 0" not in V._cache and f"line {V.CACHE_SIZE + 9}" in V._cache


def test_concurrent_renders_of_same_text_hit_tts_once(monkeypatch, fake):
    calls = []

    def slow(text, timeout=None):
        calls.append(text)
        time.sleep(0.2)
        return wav_for(text)

    monkeypatch.setattr(lemonade, "speech", slow)
    results = []
    threads = [threading.Thread(target=lambda: results.append(V._render("same"))) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == ["same"] and all(r == wav_for("same") for r in results)


def test_tts_failure_never_raises_and_next_line_plays(monkeypatch, fake):
    def broken(text, timeout=None):
        if text == "bad":
            raise RuntimeError("kokoro down")
        return wav_for(text)

    monkeypatch.setattr(lemonade, "speech", broken)
    player = Player()
    monkeypatch.setattr(V, "_play", player)
    V.speak("bad")
    V.wait_idle(5)
    V.speak("good")
    V.wait_idle(5)
    assert player.played == ["good"]


def test_player_failure_never_kills_the_worker(monkeypatch, fake):
    played = []

    def play(wav):
        if b"boom" in wav:
            raise OSError("no audio device")
        played.append(wav)

    monkeypatch.setattr(V, "_play", play)
    V.speak("boom")
    V.wait_idle(5)
    V.speak("fine")
    V.wait_idle(5)
    assert played == [wav_for("fine")]


def test_prerender_fills_cache_in_background(monkeypatch, fake):
    t0 = time.monotonic()
    V.prerender(["What are we working on?", "Nice try.", "", None, "Nice try."])
    assert time.monotonic() - t0 < 0.05
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and len(V._cache) < 2:
        time.sleep(0.02)
    assert set(V._cache) == {"What are we working on?", "Nice try."}
    assert fake.count("Nice try.") == 1


def test_prerender_never_raises():
    V.prerender(None)
    V.prerender(123)


def test_warmup_never_raises_and_hits_all_three(monkeypatch):
    hit = []
    done = threading.Event()
    monkeypatch.setattr(lemonade, "warm", lambda model=None: hit.append("chat") or (_ for _ in ()).throw(RuntimeError("x")))
    monkeypatch.setattr(lemonade, "speech", lambda text, timeout=None: hit.append("tts"))

    def stt(wav, timeout=None):
        assert V.is_wav(wav)
        hit.append("stt")
        done.set()
        return ""

    monkeypatch.setattr(lemonade, "transcribe", stt)
    t0 = time.monotonic()
    V.warmup()
    assert time.monotonic() - t0 < 0.05
    assert done.wait(3)
    assert hit == ["chat", "tts", "stt"]


# --- transcribe ------------------------------------------------------------------------------
@pytest.mark.parametrize("data", [b"", b"OggS....", b"\x1aE\xdf\xa3webm", b"RIFF\x00\x00\x00\x00AVI ", None, "text"])
def test_transcribe_rejects_non_wav(monkeypatch, data):
    monkeypatch.setattr(lemonade, "transcribe", lambda wav, timeout=None: pytest.fail("must not call whisper"))
    assert V.transcribe(data) == ""


def test_transcribe_passes_wav(monkeypatch):
    monkeypatch.setattr(lemonade, "transcribe", lambda wav, timeout=None: "  It's for the lecture. ")
    assert V.transcribe(V.silent_wav()) == "It's for the lecture."


@pytest.mark.parametrize("heard", ["[BLANK_AUDIO]", " (music) ", "Thank you.", "  "])
def test_transcribe_drops_whisper_silence_hallucinations(monkeypatch, heard):
    monkeypatch.setattr(lemonade, "transcribe", lambda wav, timeout=None: heard)
    assert V.transcribe(V.silent_wav()) == ""


def test_transcribe_never_raises(monkeypatch):
    def boom(wav, timeout=None):
        raise RuntimeError("whisper down")
    monkeypatch.setattr(lemonade, "transcribe", boom)
    assert V.transcribe(V.silent_wav()) == ""
