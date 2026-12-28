"""Check what we send to each company's API and how we read what comes back.

A small web server on this computer stands in for the API. The real client
libraries talk to it, so their own checks of our requests run too.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from queryproof.agent import ANSWER_SCHEMA, RUN_SQL
from queryproof.models import (
    REQUEST_TIMEOUT_SECONDS,
    LimitReached,
    ModelClient,
    Pacer,
    ToolCall,
    ToolResult,
    Usage,
    chat_model,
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

    def settings(self, model):
        return {"api_key": "test", "base_url": self.url, "max_retries": 0}


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    fake = FakeAPI()
    yield fake
    fake.server.shutdown()


def start(api, model):
    return ModelClient(model, settings=api.settings(model)).start(
        "the rules", [RUN_SQL], ANSWER_SCHEMA, "medium"
    )


def test_tool_call_then_answer(api):
    api.replies = [(200, GEMINI_CALL), (200, GEMINI_FINAL)]
    conversation = start(api, "gemini-helium")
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
    assert first["generation_config"] == {"max_output_tokens": 16000, "thinking_level": "medium"}
    assert [step["type"] for step in second["input"]] == [
        "user_input", "thought", "function_call", "function_result"
    ]
    assert second["input"][1]["signature"] == "c2ln"
    assert second["input"][3]["is_error"] is True and second["input"][3]["call_id"] == "c1"


def test_a_saved_conversation_carries_on_where_it_stopped(api):
    api.replies = [(200, GEMINI_CALL), (200, GEMINI_FINAL)]
    first = start(api, "gemini-helium")
    call = first.ask("How many?").calls[0]
    saver = JsonPlusSerializer()
    history = saver.loads_typed(saver.dumps_typed(first.messages))
    later = ModelClient("gemini-helium", settings=api.settings("gemini-helium")).start(
        "ignored", [RUN_SQL], ANSWER_SCHEMA, "medium", history
    )
    assert later.answer_tools([ToolResult(call, "N\n42", True)]).final == FINAL
    second = api.requests[1]
    assert second["system_instruction"] == "the rules"
    assert [step["type"] for step in second["input"]] == [
        "user_input", "thought", "function_call", "function_result"
    ]


def test_request_limit_is_recognised(api):
    api.replies = [(429, {"error": {"code": 429, "message": "quota", "status": "x"}})]
    with pytest.raises(LimitReached):
        start(api, "gemini-helium").ask("How many?")


def test_only_gemini_is_set_up():
    with pytest.raises(SystemExit, match="Only Gemini"):
        ModelClient("claude-opus-5-6")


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


def test_requests_give_up_instead_of_hanging():
    gemini = chat_model("gemini-helium", ANSWER_SCHEMA, "low", {"api_key": "test"})
    assert gemini.timeout == REQUEST_TIMEOUT_SECONDS


def test_pacer_spaces_requests():
    pacer, started = Pacer(per_minute=1200), time.monotonic()
    waits = [pacer.wait() for _ in range(3)]
    assert time.monotonic() - started >= 0.1
    assert waits[0] == 0 and waits[1] > 0
