"""The client must not half-close its request on Windows.

On Windows we observe the connection being reset about 120 s after the
client's FIN (``shutdown(SHUT_WR)``), even though the client is still reading;
the cause is not established.  The plugin replies only when PyMOL has
finished, so every longer operation (a big ray trace, say) was reported as a
lost connection although PyMOL completed it.

Without the half-close the plugin has no EOF to go by, and must recognise the
end of a request from the JSON itself, at any size and however it arrives.
"""

import json
import socket
import sys
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

import mcpymol.bridge as bridge_module
import mcpymol.plugin as plugin_module
from mcpymol.bridge import send_request
from mcpymol.plugin import PyMOLSocketServer
from mcpymol.wiggles.port import BridgePort

PLATFORMS = [("win32", 0), ("linux", 1), ("darwin", 1)]
REPLY = json.dumps({"status": "success", "result": "OK"}).encode()


def _fake_socket():
    sock = MagicMock()
    sock.__enter__.return_value = sock
    sock.recv.side_effect = [REPLY, b""]
    return sock


@pytest.mark.parametrize("platform, half_closes", PLATFORMS)
def test_send_request_half_closes_everywhere_but_windows(monkeypatch, platform, half_closes):
    sock = _fake_socket()
    monkeypatch.setattr(bridge_module.sys, "platform", platform)
    monkeypatch.setattr(bridge_module, "_clock_with_sleep", lambda: None)

    with patch.object(bridge_module.socket, "socket", return_value=sock):
        assert send_request("refresh")["status"] == "success"

    assert sock.shutdown.call_count == half_closes


@pytest.mark.parametrize("platform, half_closes", PLATFORMS)
def test_bridge_port_half_closes_everywhere_but_windows(monkeypatch, platform, half_closes):
    sock = _fake_socket()
    monkeypatch.setattr(sys, "platform", platform)

    with patch.object(socket, "socket", return_value=sock):
        BridgePort(port=1).query("refresh")

    assert sock.shutdown.call_count == half_closes


# ── the real listener, with no EOF to go by ─────────────────────────────────


def _start_server() -> PyMOLSocketServer:
    server = PyMOLSocketServer(port=0)
    server.start()
    deadline = time.monotonic() + 10.0
    while not server.port and time.monotonic() < deadline:
        time.sleep(0.01)  # .port is set once the server is listening
    assert server.port, "listener never started"
    return server


@pytest.fixture
def server():
    running = _start_server()
    with patch.object(bridge_module, "PORT", running.port):
        yield running
    running.stop()


@pytest.mark.parametrize(
    "script",
    [
        "refresh",
        "alter resi 1, b=1\n" * 30_000,
        # Close to MAX_REQUEST_BYTES.
        "x" * (plugin_module.MAX_REQUEST_BYTES - 1000),
        # Many reads end in "}", each one a candidate end of the request.
        "}" * 1_000_000,
        "α-helix → β-sheet ± 2.5 Å } " * 20_000,
    ],
    ids=["small", "540kB", "near-limit", "braces", "unicode"],
)
def test_a_request_is_complete_without_a_half_close(server, monkeypatch, script):
    monkeypatch.setattr(bridge_module.sys, "platform", "win32")  # no half-close
    monkeypatch.setattr(bridge_module, "_clock_with_sleep", lambda: None)

    with patch.object(server, "handle_request") as handler:
        handler.return_value = {"status": "success", "result": "OK"}
        # Well under the plugin's RECV_TIMEOUT: waiting for EOF would fail here.
        res = send_request("do", args=[script], timeout=10.0)

    assert res["status"] == "success", res
    assert handler.call_args[0][0]["args"] == [script]


def test_a_request_arriving_in_pieces_is_read_to_its_end(server):
    """A piece ending in "}" is not the end of the request."""
    payload = json.dumps({"action": "do", "args": ["a}b}c"], "kwargs": {}}).encode()
    first = payload.index(b"}") + 1
    second = payload.index(b"}", first) + 1
    pieces = [payload[:first], payload[first:second], payload[second:]]

    with patch.object(server, "handle_request") as handler:
        handler.return_value = {"status": "success", "result": "OK"}
        with socket.create_connection(("127.0.0.1", server.port), timeout=10.0) as client:
            for piece in pieces:
                client.sendall(piece)
                time.sleep(0.1)
            reply = client.recv(65536)

    assert json.loads(reply)["status"] == "success"
    assert handler.call_args[0][0]["args"] == ["a}b}c"]


# ── the 120 s limit itself ──────────────────────────────────────────────────

_REPLY_AFTER = 135.0


@pytest.mark.longrun
@pytest.mark.skipif(sys.platform != "win32", reason="the 120 s reset is Windows behaviour")
def test_a_reply_after_135_s_arrives():
    """Takes about 135 s. The control half-closes the way the bridge used to, so
    a pass also shows that this machine really does reset such a connection."""

    def slow(payload):
        time.sleep(_REPLY_AFTER)
        return {"status": "success", "result": "late"}

    fixed, control = _start_server(), _start_server()
    outcome = {}

    def half_closing_client():
        try:
            with socket.create_connection(("127.0.0.1", control.port), timeout=200) as client:
                client.sendall(json.dumps({"action": "refresh"}).encode())
                client.shutdown(socket.SHUT_WR)
                started = time.monotonic()
                try:
                    client.recv(65536)
                    outcome["control"] = "reply"
                except ConnectionResetError:
                    outcome["control"] = "reset"
                outcome["after"] = time.monotonic() - started
        except OSError as e:
            outcome["control"] = repr(e)

    try:
        with (
            patch.object(fixed, "handle_request", side_effect=slow),
            patch.object(control, "handle_request", side_effect=slow),
            patch.object(bridge_module, "PORT", fixed.port),
        ):
            thread = threading.Thread(target=half_closing_client)
            thread.start()
            res = send_request("refresh", timeout=200.0)
            thread.join(timeout=30)
    finally:
        fixed.stop()
        control.stop()

    assert outcome["control"] == "reset", outcome
    assert 100 < outcome["after"] < _REPLY_AFTER, outcome
    assert res["status"] == "success" and res["result"] == "late", res
