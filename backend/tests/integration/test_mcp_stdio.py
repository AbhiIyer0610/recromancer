"""Proves that stdout carries only protocol and that nothing secret leaks.

Each test starts ``mcp_stdio_launcher.py`` (the real ``mcp_cli.main`` with fake
collaborators) as a local child process and talks to it over pipes. No network. The
child environment comes from the SDK's ``get_default_environment`` (no
``PYTHONUTF8``), so the tests also show that non-ASCII text survives on a Windows pipe
without special settings.
"""

from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import get_default_environment
from mcp.types import CallToolResult, TextContent

from recromancer.mcp.tools import FRIENDLY_FAILURE_MESSAGE, RECONSTRUCTION_LABEL
from tests.integration.mcp_stdio_launcher import (
    CANARY,
    DB_PASSWORD,
    ERROR_SENTINEL,
    HANDLER_PROBE,
    SECRET_KEY,
    UNICODE_BODY,
    UNICODE_QUOTE,
)

LAUNCHER = Path(__file__).resolve().with_name("mcp_stdio_launcher.py")
BACKEND = Path(__file__).resolve().parents[2]
DEADLINE = 40.0
QUESTION_SENTINEL = "LAUNCHER-QUESTION-SENTINEL-c4417b"


class _Session:
    """A launcher child process with line-by-line request and response."""

    def __init__(self, mode: str) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, str(LAUNCHER), mode],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=BACKEND,
            env=get_default_environment(),
        )
        self.stdout_lines: list[bytes] = []
        self.stderr_lines: list[bytes] = []
        self._inbox: queue.Queue[bytes] = queue.Queue()
        self._threads = [
            threading.Thread(target=self._pump_stdout, daemon=True),
            threading.Thread(target=self._pump_stderr, daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def _pump_stdout(self) -> None:
        assert self.proc.stdout is not None
        for line in iter(self.proc.stdout.readline, b""):
            self.stdout_lines.append(line)
            self._inbox.put(line)

    def _pump_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in iter(self.proc.stderr.readline, b""):
            self.stderr_lines.append(line)

    def send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
        self.proc.stdin.flush()

    def request(self, request_id: int, method: str, params: dict[str, Any]) -> Any:
        self.send(
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        )
        end = time.monotonic() + DEADLINE
        while True:
            remaining = end - time.monotonic()
            assert remaining > 0, f"no response to {method} within {DEADLINE} seconds"
            line = self._inbox.get(timeout=remaining)
            message = json.loads(line.decode("utf-8"))
            if message.get("id") == request_id:
                return message

    def handshake(self) -> None:
        reply = self.request(
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "stdio-test", "version": "0"},
            },
        )
        assert "result" in reply
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def call(self, request_id: int, name: str, arguments: dict[str, Any]) -> Any:
        return self.request(
            request_id, "tools/call", {"name": name, "arguments": arguments}
        )

    def finish(self) -> tuple[bytes, bytes]:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=DEADLINE)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait(timeout=10)
        for thread in self._threads:
            thread.join(timeout=10)
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream is not None:
                stream.close()
        return b"".join(self.stdout_lines), b"".join(self.stderr_lines)


@contextmanager
def _session(mode: str) -> Iterator[_Session]:
    session = _Session(mode)
    try:
        yield session
    finally:
        if session.proc.poll() is None:
            session.proc.kill()
            session.proc.wait(timeout=10)


def _result_text(reply: dict[str, Any]) -> str:
    return str(reply["result"]["content"][0]["text"])


def test_stdout_is_only_protocol() -> None:
    with _session("ok") as session:
        session.handshake()
        listed = session.request(2, "tools/list", {})
        asked = session.call(3, "ask_priya", {"question": "why was it removed?"})
        unicode_read = session.call(4, "read_evidence", {"item_id": "unicode-item"})
        long_read = session.call(5, "read_evidence", {"item_id": "long-item"})
        stdout, stderr = session.finish()

    names = sorted(t["name"] for t in listed["result"]["tools"])
    assert names == ["ask_priya", "read_evidence"]

    # Every stdout line is a JSON-RPC message; the first is the initialize reply, so
    # nothing was written before the first request. No carriage return anywhere.
    assert stdout
    # SDK 2.3.0 on Windows ends each line with CRLF (text-mode pipe). That is still
    # one JSON message per line (JSON treats CR as whitespace); a lone CR is not.
    assert stdout.count(b"\r") == stdout.count(b"\r\n")
    lines = stdout.split(b"\n")
    assert lines[-1] == b""
    messages = [json.loads(line.decode("utf-8")) for line in lines[:-1]]
    assert messages[0]["id"] == 1
    for message in messages:
        assert message["jsonrpc"] == "2.0"

    asked_text = _result_text(asked)
    assert asked.get("result", {}).get("isError", False) is False
    assert "Statement one. [1]" in asked_text
    source_head = "unicode-item (pull_request, priya-raman, 2025-03-14T09:30:05Z): "
    assert source_head + UNICODE_QUOTE in asked_text
    assert asked_text.endswith(RECONSTRUCTION_LABEL)

    # Non-ASCII text survives the pipe without PYTHONUTF8.
    assert UNICODE_BODY in _result_text(unicode_read)
    long_text = _result_text(long_read)
    assert long_text.endswith(
        "b" * 4000 + "\n[truncated: showing the first 4000 of 5000 characters]"
    )
    assert SECRET_KEY.encode() not in stdout + stderr
    assert DB_PASSWORD.encode() not in stdout + stderr


def test_stdout_canary_is_diverted() -> None:
    with _session("canary") as session:
        session.handshake()
        session.call(2, "ask_priya", {"question": "why?"})
        stdout, stderr = session.finish()
    assert CANARY.encode() not in stdout
    for line in stdout.split(b"\n")[:-1]:
        assert json.loads(line.decode("utf-8"))["jsonrpc"] == "2.0"
    assert CANARY.encode() in stderr


def test_log_handler_is_bound_to_stderr() -> None:
    """The one root handler writes to stderr.

    The SDK diverts flushed stdout to stderr while serving, so a handler bound to
    stdout would not break the protocol test above. This probe looks at the handler
    itself, inside the child, after the server is up.
    """
    with _session("handlers") as session:
        session.handshake()
        session.call(2, "ask_priya", {"question": "why?"})
        stdout, stderr = session.finish()
    probes = [
        line.decode("utf-8").strip()
        for line in stderr.splitlines()
        if line.startswith(HANDLER_PROBE.encode())
    ]
    assert probes == [HANDLER_PROBE + "<stderr>"]
    assert HANDLER_PROBE.encode() not in stdout


def test_stdio_sentinels_absent() -> None:
    with _session("fail") as session:
        session.handshake()
        failed = session.call(
            2, "ask_priya", {"question": f"question {QUESTION_SENTINEL}"}
        )
        invalid = session.call(3, "ask_priya", {"question": {"k": QUESTION_SENTINEL}})
        stdout, stderr = session.finish()

    assert failed["result"]["isError"] is True
    assert FRIENDLY_FAILURE_MESSAGE in _result_text(failed)
    assert invalid["result"]["isError"] is True
    for forbidden in (QUESTION_SENTINEL, ERROR_SENTINEL, SECRET_KEY, DB_PASSWORD):
        assert forbidden.encode() not in stdout
        assert forbidden.encode() not in stderr

    records = [
        json.loads(line)
        for line in stderr.decode("utf-8").splitlines()
        if line.startswith("{")
    ]
    failures = [r for r in records if r.get("message") == "mcp_tool_failed"]
    assert len(failures) == 1
    assert set(failures[0]) == {
        "timestamp",
        "level",
        "logger",
        "message",
        "tool",
        "request_id",
        "exception_class",
    }
    assert failures[0]["exception_class"] == "RuntimeError"


@pytest.mark.anyio
async def test_sdk_client_lists_and_calls() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(LAUNCHER), "ok"],
        env=get_default_environment(),
        cwd=str(BACKEND),
    )
    async with Client(params) as client:
        listed = await client.list_tools()
        result = await client.call_tool("read_evidence", {"item_id": "unicode-item"})
    assert sorted(t.name for t in listed.tools) == ["ask_priya", "read_evidence"]
    assert isinstance(result, CallToolResult)
    assert result.is_error is False
    block = result.content[0]
    assert isinstance(block, TextContent)
    assert UNICODE_BODY in block.text
