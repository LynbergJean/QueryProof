"""Check what we send to each company's API and how we read what comes back.

A small web server on this computer stands in for the API. The real client
libraries talk to it, so their own checks of our requests run too.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest
from google import genai
from google.genai import types

from queryproof.agent import ANSWER_SCHEMA, RUN_SQL
from queryproof.models import (
    REQUEST_TIMEOUT_SECONDS,
    LimitReached,
    ModelClient,
    Pacer,
    ToolCall,
    ToolResult,
    Usage,
)

FINAL = {"status": "answered", "answer": "42.", "sql": "select 1"}

GEMINI_CALL = {
    "id": "i1", "status": "requires_action", "model": "gemini-helium",
    "steps": [
        {"type": "thought", "signature": "c2ln"},
        {"type": "function_call", "id": "c1", "name": "run_sql", "arguments": {"query": "q"}},
    ],
    "usage": {"total_input_tokens": 100, "total_cached_tokens": 40, "total_output_tokens": 10,
              "total_thought_tokens": 5, "total_tokens": 115},
}
GEMINI_FINAL = {
    "id": "i2", "status": "completed", "model": "gemini-helium",
    "steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(FINAL)}]}],
    "usage": {"total_input_tokens": 200, "total_output_tokens": 20, "total_tokens": 220},
}
CLAUDE_CALL = {
    "id": "m1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
    "stop_reason": "tool_use", "stop_sequence": None,
    "content": [
        {"type": "thinking", "thinking": "", "signature": "sig"},
        {"type": "tool_use", "id": "c1", "name": "run_sql", "input": {"query": "q"}},
    ],
    "usage": {"input_tokens": 60, "cache_read_input_tokens": 40,
              "cache_creation_input_tokens": 0, "output_tokens": 15},
}
CLAUDE_FINAL = CLAUDE_CALL | {
    "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(FINAL)}],
}


class FakeAPI:
    def __init__(self):
        self.replies, self.requests = [], []
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers["Content-Length"])
                api.requests.append(json.loads(self.rfile.read(size)))
                status, body = api.replies.pop(0)
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def client(self, model):
        if model.startswith("gemini"):
            options = types.HttpOptions(
                base_url=self.url, retry_options=types.HttpRetryOptions(attempts=1)
            )
            return genai.Client(api_key="test", http_options=options)
        return anthropic.Anthropic(api_key="test", base_url=self.url, max_retries=0)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    fake = FakeAPI()
    yield fake
    fake.server.shutdown()


def start(api, model):
    return ModelClient(model, client=api.client(model)).start(
        "the rules", [RUN_SQL], ANSWER_SCHEMA, "medium"
    )


@pytest.mark.parametrize(
    ("model", "first", "second"),
    [
        ("gemini-helium", GEMINI_CALL, GEMINI_FINAL),
        ("claude-opus-5-6", CLAUDE_CALL, CLAUDE_FINAL),
    ],
)
def test_tool_call_then_answer(api, model, first, second):
    api.replies = [(200, first), (200, second)]
    conversation = start(api, model)
    reply = conversation.ask("How many?")
    assert reply.calls == [ToolCall("c1", "run_sql", {"query": "q"})]
    assert reply.usage == Usage(fresh_input=60, cached_input=40, output=15)
    reply = conversation.answer_tools([ToolResult(reply.calls[0], "N\n42", True)])
    assert reply.final == FINAL


def test_gemini_requests(api):
    api.replies = [(200, GEMINI_CALL), (200, GEMINI_FINAL)]
    conversation = start(api, "gemini-helium")
    reply = conversation.ask("How many?")
    conversation.answer_tools([ToolResult(reply.calls[0], "ORA-1", False)])
    first, second = api.requests
    assert first["store"] is False and first["system_instruction"] == "the rules"
    assert first["tools"][0]["name"] == "run_sql"
    assert first["response_format"]["schema"] == ANSWER_SCHEMA
    assert [step["type"] for step in second["input"]] == [
        "user_input", "thought", "function_call", "function_result"
    ]
    assert second["input"][1]["signature"] == "c2ln"
    assert second["input"][3]["is_error"] is True and second["input"][3]["call_id"] == "c1"


def test_claude_requests(api):
    api.replies = [(200, CLAUDE_CALL), (200, CLAUDE_FINAL)]
    conversation = start(api, "claude-opus-5-6")
    reply = conversation.ask("How many?")
    conversation.answer_tools([ToolResult(reply.calls[0], "ORA-1", False)])
    messages = api.requests[1]["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant", "user"]
    assert messages[1]["content"][0]["signature"] == "sig"
    assert messages[2]["content"][0]["is_error"] is True


@pytest.mark.parametrize("model", ["gemini-helium", "claude-opus-5-6"])
def test_request_limit_is_recognised(api, model):
    api.replies = [(429, {"error": {"code": 429, "message": "quota", "status": "x"}})]
    with pytest.raises(LimitReached):
        start(api, model).ask("How many?")


def test_unreadable_answer_stops_early(api):
    broken = GEMINI_FINAL | {
        "steps": [{"type": "model_output", "content": [{"type": "text", "text": "Hello"}]}]
    }
    api.replies = [(200, broken)]
    assert "format" in start(api, "gemini-helium").ask("How many?").stopped


def test_missing_key_is_explained(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="GEMINI_API_KEY"):
        ModelClient("gemini-helium")


def test_requests_give_up_instead_of_hanging(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    gemini = ModelClient("gemini-helium")._client
    claude = ModelClient("claude-opus-5-5")._client
    assert gemini._api_client._http_options.timeout == REQUEST_TIMEOUT_SECONDS * 1000
    assert claude.timeout == REQUEST_TIMEOUT_SECONDS


def test_pacer_spaces_requests():
    pacer, started = Pacer(per_minute=1200), time.monotonic()
    waits = [pacer.wait() for _ in range(3)]
    assert time.monotonic() - started >= 0.1
    assert waits[0] == 0 and waits[1] > 0
