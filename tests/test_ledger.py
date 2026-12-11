"""The proof panel: call counting, connection sorting, and GET /proof."""
import httpx
import pytest
from fastapi.testclient import TestClient

from server import config, ledger, lemonade


@pytest.fixture
def fresh():
    ledger.reset()
    yield
    ledger.reset()


@pytest.mark.parametrize("ip,where", [
    ("127.0.0.1", "loopback"), ("::1", "loopback"),
    ("192.168.1.42", "lan"), ("10.0.0.7", "lan"), ("172.20.10.2", "lan"),   # 172.20.10.x: iPhone hotspot
    ("169.254.3.9", "lan"), ("fe80::1%12", "lan"),
    ("8.8.8.8", "internet"), ("140.82.112.3", "internet"), ("not-an-ip", "internet"),
])
def test_classify(ip, where):
    assert ledger.classify(ip) == where


def test_record_and_snapshot(fresh):
    ledger.record("Qwen3.5-4B-GGUF", "chat", 120, tokens=80)
    ledger.record("Qwen3.5-4B-GGUF", "chat", 100, tokens=20)
    ledger.record("Qwen3.5-4B-GGUF", "chat", 0, ok=False)
    ledger.record("kokoro-v1", "tts", 300)
    snap = ledger.snapshot()
    assert snap["calls"] == 4 and snap["tokens"] == 100
    qwen = snap["models"][0]
    assert qwen == {"model": "Qwen3.5-4B-GGUF", "kind": "chat", "calls": 3, "errors": 1,
                    "tokens": 100, "median_ms": 110.0}
    conns = snap["connections"]
    assert {"loopback", "lan", "internet", "internet_hosts"} <= conns.keys()


def test_latency_window_is_bounded(fresh):
    for i in range(ledger.LATENCY_WINDOW + 30):
        ledger.record("m", "chat", 1000 if i < 30 else 10)
    assert ledger.snapshot()["models"][0]["median_ms"] == 10.0


def test_lemonade_calls_are_recorded(fresh, monkeypatch):
    def fake_post(path, **kw):
        req = httpx.Request("POST", "http://127.0.0.1" + path)
        if path == "/chat/completions":
            return httpx.Response(200, request=req, json={
                "choices": [{"message": {"content": "<think>x</think>MrBeast? Bold."}}],
                "usage": {"total_tokens": 42}})
        if path == "/audio/speech":
            return httpx.Response(200, request=req, content=b"RIFF")
        return httpx.Response(500, request=req)

    monkeypatch.setattr(lemonade, "_post", fake_post)
    assert lemonade.chat("judge-x", [{"role": "user", "content": "hi"}]) == "MrBeast? Bold."
    assert lemonade.speech("hello") == b"RIFF"
    with pytest.raises(httpx.HTTPStatusError):
        lemonade.transcribe(b"RIFF")
    lemonade.chat("judge-x", [{"role": "user", "content": "x"}], max_tokens=4)
    lemonade.warm("judge-x")
    by = {(m["model"], m["kind"]): m for m in ledger.snapshot()["models"]}
    assert by[("judge-x", "chat")]["tokens"] == 42 and by[("judge-x", "chat")]["calls"] == 1
    assert by[("judge-x", "judge")]["calls"] == 1 and by[("judge-x", "warmup")]["calls"] == 1
    assert by[(config.TTS_MODEL, "tts")]["calls"] == 1
    assert by[(config.STT_MODEL, "stt")]["errors"] == 1


def test_proof_endpoint(fresh, monkeypatch):
    import server.main
    from server.main import app
    monkeypatch.setattr(server.main, "_warmup", lambda: None)   # the lifespan must not load real models
    ledger.record("Qwen3.5-4B-GGUF", "chat", 90, tokens=7)
    with TestClient(app) as c:   # runs the lifespan (warm-up stubbed above)
        body = c.get("/proof").json()
    assert body["calls"] >= 1
    assert body["stack"]["roast"] == config.ROAST_MODEL
    assert body["connections"]["checked"] is True
