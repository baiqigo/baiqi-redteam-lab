from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from opentgtylab_orchestrator.hosts.pi import PiHostAdapter


def test_pi_rpc_get_state_handshake():
    if not shutil.which("pi"):
        pytest.skip("Pi CLI is not installed")
    host = PiHostAdapter(ROOT, command=("pi", "--mode", "rpc", "--no-session", "--approve"))
    try:
        host.send({"type": "get_state", "id": "pytest-handshake"})
        deadline = time.time() + 20
        response = None
        while time.time() < deadline and response is None:
            for event in host.events(timeout=1):
                if event.payload.get("type") == "response" and event.payload.get("id") == "pytest-handshake":
                    response = event.payload
                    break
        assert response is not None
        assert response["success"] is True
        assert response["command"] == "get_state"
        assert response["data"]
    finally:
        host.close()
