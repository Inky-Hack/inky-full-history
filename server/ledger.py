"""Proof that the AI stays on this laptop: every Lemonade call, and every live connection.

lemonade.py records each call here (model, kind, time, tokens). `snapshot()` adds the open
TCP connections of the Inky server and the Lemonade processes, sorted into loopback, LAN and
internet. GET /proof serves it; the UI shows it live, so the room can watch "0 to the internet"
while Inky judges and roasts.
"""
from __future__ import annotations

import ipaddress
import os
import statistics
import threading
import time

import psutil

# Processes whose connections count as "the AI": this server plus whatever serves the models.
MODEL_PROCESS_PREFIXES = ("lemond", "lemonade", "llama-server", "flm", "whisper", "kokoro", "koko")
CONN_CACHE_S = 2.0           # connection scans are cheap but not free; the UI polls every few seconds
LATENCY_WINDOW = 50          # median over the last N calls of each model

_lock = threading.Lock()
_started = time.time()
_calls: dict[tuple[str, str], dict] = {}   # (model, kind) -> {"calls", "errors", "tokens", "ms": [..]}
_conn_cache: tuple[float, dict] | None = None


def record(model: str, kind: str, ms: float, tokens: int = 0, ok: bool = True) -> None:
    """One model call served by Lemonade. kind: judge | chat | warmup | stt | tts."""
    with _lock:
        m = _calls.setdefault((model, kind), {"calls": 0, "errors": 0, "tokens": 0, "ms": []})
        m["calls"] += 1
        if not ok:
            m["errors"] += 1
            return
        m["tokens"] += max(0, int(tokens or 0))
        m["ms"].append(float(ms))
        del m["ms"][:-LATENCY_WINDOW]


def reset() -> None:
    global _started, _conn_cache
    with _lock:
        _calls.clear()
        _started = time.time()
        _conn_cache = None


def classify(ip: str) -> str:
    """loopback | lan | internet. Link-local and private ranges are the desk, not the cloud."""
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return "internet"
    if addr.is_loopback:
        return "loopback"
    if addr.is_private or addr.is_link_local:
        return "lan"
    return "internet"


def _ai_processes() -> list[psutil.Process]:
    procs = [psutil.Process(os.getpid())]
    for p in psutil.process_iter(["name"]):
        name = (p.info.get("name") or "").lower()
        if p.pid != os.getpid() and name.startswith(MODEL_PROCESS_PREFIXES):
            procs.append(p)
    return procs


def connections() -> dict:
    """Established TCP connections of Inky + Lemonade, by where the other end is."""
    global _conn_cache
    now = time.time()
    if _conn_cache and now - _conn_cache[0] < CONN_CACHE_S:
        return _conn_cache[1]
    out = {"loopback": 0, "lan": 0, "internet": 0, "internet_hosts": [], "processes": [], "checked": True}
    try:
        for p in _ai_processes():
            try:
                conns = p.net_connections(kind="inet")
                out["processes"].append(p.name())
            except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
                continue
            for c in conns:
                if c.status != psutil.CONN_ESTABLISHED or not c.raddr:
                    continue
                where = classify(c.raddr.ip)
                out[where] += 1
                if where == "internet" and c.raddr.ip not in out["internet_hosts"]:
                    out["internet_hosts"].append(c.raddr.ip)
    except Exception:  # never let the proof panel break the server
        out["checked"] = False
    _conn_cache = (now, out)
    return out


def snapshot() -> dict:
    with _lock:
        models = []
        for (name, kind), m in _calls.items():
            ms = m["ms"]
            models.append({
                "model": name, "kind": kind, "calls": m["calls"], "errors": m["errors"],
                "tokens": m["tokens"], "median_ms": round(statistics.median(ms), 1) if ms else None,
            })
        started = _started
    models.sort(key=lambda x: -x["calls"])
    return {
        "since_s": round(time.time() - started),
        "calls": sum(m["calls"] for m in models),
        "tokens": sum(m["tokens"] for m in models),
        "models": models,
        "connections": connections(),
    }
