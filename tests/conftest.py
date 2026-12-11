"""Shared pytest setup. Keep fixtures here opt-in (no autouse): several lanes share tests/.

One exception, on purpose: for the whole session this file makes every real network request in a
test fail at once. Tests talk to Lemonade only through mocks (httpx.MockTransport, monkeypatch,
tools/mock_lemonade). Without this, a TestClient that runs the app's lifespan starts the warm-up
thread, which loads real models on a laptop where Lemonade happens to be running.
"""
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class RealNetworkInTest(httpx.ConnectError):
    pass


def _refuse(self, request):
    raise RealNetworkInTest(f"tests must not reach a real server: {request.url}", request=request)


# Patched for the whole session, not per test: a warm-up thread can outlive the test that started it.
httpx.HTTPTransport.handle_request = _refuse
