"""Inky's voice on the laptop (C2): speak(), prerender(), warmup(), transcribe().

speak() is non-blocking and never raises. One player thread plays one line at a time,
so Inky never talks over himself. While a line plays, only the NEWEST waiting line is
kept: if three roasts pile up behind the current one, the two stale ones are dropped.
WAV bytes are cached per exact text (LRU), so pre-rendered and repeated lines start instantly.

Two sources (config.VOICE_SOURCE, read at play time; never both for one line):
- "library" (default): the line is a pre-recorded Posh Josh clip, or several clips joined
  (server/library.py). Its mp3s play one after another; while they play, playing() returns the whole
  line, so lip-sync covers it. A line with no mp3 on disk is shown silently, never synthesised.
- "tts": Kokoro renders the text to WAV through Lemonade (the old path).

Playback: macOS -> afplay (mp3 or a temp WAV). Windows -> winsound for WAV, MCI (winmm) for mp3.
Elsewhere, or with GREMLIN_MUTE=1 -> the "SPEAK:" log line only.
"""
from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections import OrderedDict

from server import config, lemonade

CACHE_SIZE = 64                                   # WAVs kept in memory (~150 KB each)
TTS_TIMEOUT = 15.0                                # seconds; a line later than this is useless anyway
MUTE = os.environ.get("GREMLIN_MUTE", "0") == "1"  # tests / headless runs: log only, no sound

_cache: "OrderedDict[str, bytes]" = OrderedDict()
_inflight: dict[str, threading.Event] = {}
_cache_lock = threading.Lock()

_cv = threading.Condition()
_pending: str | None = None      # the newest line waiting to play (older waiting lines are dropped)
_playing: str | None = None      # the line playing (or being rendered for playback) right now
_worker: threading.Thread | None = None


# --- cache + rendering --------------------------------------------------------------
def _cache_get(text: str) -> bytes | None:
    with _cache_lock:
        wav = _cache.get(text)
        if wav is not None:
            _cache.move_to_end(text)
        return wav


def _render(text: str) -> bytes | None:
    """WAV for text: from cache, from a render already in flight, or a fresh TTS call. None on failure."""
    with _cache_lock:
        wav = _cache.get(text)
        if wav is not None:
            _cache.move_to_end(text)
            return wav
        ev = _inflight.get(text)
        owner = ev is None
        if owner:
            ev = _inflight[text] = threading.Event()
    if not owner:
        ev.wait(TTS_TIMEOUT + 1)
        return _cache_get(text)
    try:
        wav = lemonade.speech(text, timeout=TTS_TIMEOUT)
        if not wav:
            return None
        with _cache_lock:
            _cache[text] = wav
            _cache.move_to_end(text)
            while len(_cache) > CACHE_SIZE:
                _cache.popitem(last=False)
        return wav
    except Exception as e:  # noqa: BLE001 - voice must never take the server down
        print(f"VOICE: tts failed for {text!r}: {e}", file=sys.stderr)
        return None
    finally:
        with _cache_lock:
            _inflight.pop(text, None)
        ev.set()


# --- playback --------------------------------------------------------------------
def _library_mode() -> bool:
    return getattr(config, "VOICE_SOURCE", "tts") == "library"


def _clip_files(text: str) -> list[str]:
    """Library mode: the mp3s that say this line, in order ([] -> show it silently)."""
    try:
        from server import library
        return [library.audio_path(c["id"]) for c in library.resolve(text)]
    except Exception as e:  # noqa: BLE001
        print(f"VOICE: no clips for {text!r}: {e}", file=sys.stderr)
        return []


_BITRATES = {1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
             2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _mp3_audio(data: bytes) -> bytes | None:
    """The MPEG frames of one mp3: no ID3 tags, no Xing/Info header frame (it would claim the length of
    the first clip only). None if it doesn't look like Layer III."""
    b = data
    if b[:3] == b"ID3" and len(b) >= 10:
        size = (b[6] << 21) | (b[7] << 14) | (b[8] << 7) | b[9]
        b = b[10 + size + (10 if b[5] & 0x10 else 0):]
    if len(b) >= 128 and b[-128:-125] == b"TAG":
        b = b[:-128]
    if len(b) < 4 or b[0] != 0xFF or (b[1] & 0xE0) != 0xE0 or ((b[1] >> 1) & 3) != 1:
        return None
    version, br_i, sr_i = (b[1] >> 3) & 3, b[2] >> 4, (b[2] >> 2) & 3
    if version == 1 or br_i in (0, 15) or sr_i == 3:
        return None
    br = _BITRATES[1 if version == 3 else 2][br_i] * 1000
    sr = _RATES[version][sr_i]
    length = (144 if version == 3 else 72) * br // sr + ((b[2] >> 1) & 1)
    if b"Xing" in b[4:64] or b"Info" in b[4:64]:
        b = b[length:]
    return b


def _joined_mp3(files: list[str]) -> str | None:
    """Several clips -> one temp mp3, so a line made of clips plays without a player restart (~0.8 s each
    with afplay) between them. None if any clip can't be joined (they're then played one by one)."""
    try:
        parts = []
        for f in files:
            with open(f, "rb") as fh:
                audio = _mp3_audio(fh.read())
            if not audio:
                return None
            parts.append(audio)
        fd, path = tempfile.mkstemp(prefix="inky-", suffix=".mp3")
        with os.fdopen(fd, "wb") as out:
            out.write(b"".join(parts))
        return path
    except Exception as e:  # noqa: BLE001
        print(f"VOICE: can't join clips: {e}", file=sys.stderr)
        return None


def _mci_play(path: str) -> None:
    """Windows: blocking mp3 playback through the system's MCI (winmm), no extra packages."""
    import ctypes
    winmm = ctypes.windll.winmm  # type: ignore[attr-defined]
    alias = f"inky{threading.get_ident()}"

    def mci(cmd: str) -> int:
        return winmm.mciSendStringW(cmd, None, 0, None)

    if mci(f'open "{path}" type mpegvideo alias {alias}'):
        raise OSError(f"MCI can't open {path}")
    try:
        mci(f"play {alias} wait")
    finally:
        mci(f"close {alias}")


def _play_file(path: str) -> None:
    """Blocking playback of one mp3 clip on the laptop speaker."""
    if MUTE:
        return
    if sys.platform == "darwin":
        subprocess.run(["afplay", path], timeout=60, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif sys.platform == "win32":
        _mci_play(path)


def _play(wav: bytes) -> None:
    """Blocking playback on the laptop speaker."""
    if MUTE:
        return
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(wav, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    elif sys.platform == "darwin":
        fd, path = tempfile.mkstemp(prefix="inky-", suffix=".wav")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(wav)
            subprocess.run(["afplay", path], timeout=60, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


_audible: str | None = None   # the line whose audio is playing right now (not while rendering)


def _run() -> None:
    global _pending, _playing
    while True:
        with _cv:
            while _pending is None:
                _cv.wait()
            _playing, _pending = _pending, None
        global _audible
        try:
            if _library_mode():
                files = _clip_files(_playing)
                if not files:
                    print(f"VOICE: no recorded clip, showing silently: {_playing!r}", file=sys.stderr)
                else:
                    print(f"VOICE: clips {[os.path.basename(f) for f in files]}", flush=True)
                    joined = _joined_mp3(files) if len(files) > 1 and not MUTE else None
                    _audible = _playing
                    try:
                        if joined:
                            _play_file(joined)
                        else:
                            for f in files:
                                _play_file(f)
                    finally:
                        _audible = None
                        if joined:
                            try:
                                os.remove(joined)
                            except OSError:
                                pass
            else:
                wav = _render(_playing)
                if wav:
                    _audible = _playing
                    try:
                        _play(wav)
                    finally:
                        _audible = None
        except Exception as e:  # noqa: BLE001
            print(f"VOICE: playback failed: {e}", file=sys.stderr)
        finally:
            with _cv:
                _playing = None
                _cv.notify_all()


def _ensure_worker() -> None:
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_run, name="inky-voice", daemon=True)
        _worker.start()


def speak(text: str) -> None:
    """Say text on the laptop speaker. Returns at once, never raises."""
    global _pending
    try:
        text = (text or "").strip()
        if not text:
            return
        print(f"SPEAK: {text}", flush=True)
        with _cv:
            if text == _playing or text == _pending:
                return                      # same line already playing or queued: say it once
            if _pending is not None:
                print(f"VOICE: dropped stale line {_pending!r}", file=sys.stderr)
            _pending = text
            busy = _playing is not None
            _ensure_worker()
            _cv.notify_all()
        if busy and not _library_mode() and _cache_get(text) is None:
            # Something is playing: render the next line now so it starts the moment the speaker is free.
            threading.Thread(target=_render, args=(text,), daemon=True).start()
    except Exception as e:  # noqa: BLE001
        print(f"VOICE: speak failed: {e}", file=sys.stderr)


def is_speaking() -> bool:
    with _cv:
        return _playing is not None or _pending is not None


def playing() -> str | None:
    """The line whose audio is coming out of the speaker right now, else None (for lip-sync)."""
    return _audible


def wait_idle(timeout: float = 30.0) -> bool:
    """Block until nothing is playing or queued. True if idle, False on timeout. For tests and scripts."""
    deadline = time.monotonic() + timeout
    with _cv:
        while _playing is not None or _pending is not None:
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            _cv.wait(left)
    return True


# --- startup helpers ---------------------------------------------------------------
def prerender(texts) -> None:
    """Render fixed lines into the cache in the background. Never raises. Library mode: nothing to render."""
    if _library_mode():
        return
    try:
        todo = [t.strip() for t in texts if t and t.strip()]
    except Exception:  # noqa: BLE001
        return

    def run():
        for t in todo[:CACHE_SIZE]:
            if _cache_get(t) is None:
                _render(t)

    threading.Thread(target=run, name="inky-prerender", daemon=True).start()


def silent_wav(seconds: float = 0.5, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


def warmup() -> None:
    """Load the roast model, TTS and Whisper in the background so nothing is cold on stage. Never raises."""
    def run():
        steps = [
            ("chat", lambda: lemonade.warm(config.ROAST_MODEL)),
            ("tts", lambda: lemonade.speech("Ready.", timeout=60)),
            ("stt", lambda: lemonade.transcribe(silent_wav(), timeout=60)),
        ]
        if _library_mode():   # the voice is pre-recorded: don't load Kokoro (RAM on an 8 GB Mac)
            steps = [s for s in steps if s[0] != "tts"]
        for name, fn in steps:
            t0 = time.monotonic()
            try:
                fn()
                print(f"VOICE: warm {name} {1000 * (time.monotonic() - t0):.0f} ms", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"VOICE: warm {name} failed: {e}", file=sys.stderr)

    threading.Thread(target=run, name="inky-warmup", daemon=True).start()


# --- speech to text ---------------------------------------------------------------------
# Whisper hallucinates on silence: "[BLANK_AUDIO]", "(music)", "Thank you." on an empty clip.
_NOISE = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*")
_SILENCE_PHRASES = {"", "you", "thank you.", "thank you", "thanks for watching!", "thanks for watching.", "."}


def is_wav(data: bytes) -> bool:
    return isinstance(data, (bytes, bytearray)) and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def transcribe(wav: bytes) -> str:
    """Push-to-talk audio -> text. "" on anything wrong (not a WAV, Whisper down, silence)."""
    try:
        if not is_wav(wav):
            return ""
        text = lemonade.transcribe(bytes(wav))
        text = " ".join(_NOISE.sub(" ", text or "").split())
        if text.lower() in _SILENCE_PHRASES:
            return ""
        return text
    except Exception as e:  # noqa: BLE001
        print(f"VOICE: transcribe failed: {e}", file=sys.stderr)
        return ""


def _reset() -> None:
    """Tests only: forget cache and queue state (the worker thread keeps running)."""
    global _pending
    with _cache_lock:
        _cache.clear()
        _inflight.clear()
    with _cv:
        _pending = None
