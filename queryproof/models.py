"""Talk to Gemini or Claude in the same way.

The agent should not care which company made the model. Each company's API has its
own names for the same ideas, so one small class per company translates them into
the plain Reply below. Adding a third company means adding one more class.
"""

import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Protocol

import anthropic
from google import genai
from google.genai import types as gemini_types

MAX_OUTPUT_TOKENS = 16_000


class LimitReached(RuntimeError):
    """The account may not make more requests now, such as when a free daily limit is used up."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass(frozen=True)
class ToolResult:
    call: ToolCall
    output: str
    ok: bool


@dataclass(frozen=True)
class Usage:
    """Tokens in one request, split the way they are billed."""

    fresh_input: int = 0
    cached_input: int = 0
    cache_write: int = 0
    output: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.fresh_input + other.fresh_input,
            self.cached_input + other.cached_input,
            self.cache_write + other.cache_write,
            self.output + other.output,
        )


@dataclass(frozen=True)
class Reply:
    """What the model did: asked for tools, gave a final answer, or stopped early."""

    calls: list[ToolCall] = field(default_factory=list)
    final: dict | None = None
    stopped: str | None = None
    usage: Usage = Usage()


class Conversation(Protocol):
    waited: float  # seconds spent pacing, which is not the model's fault

    def ask(self, text: str) -> Reply: ...
    def answer_tools(self, results: list[ToolResult]) -> Reply: ...


class Pacer:
    """Spaces requests out, so that a free account stays under its limit per minute."""

    def __init__(self, per_minute: float | None = None):
        self._gap = 60 / per_minute if per_minute else 0
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self) -> float:
        """Sleep until the next request may go, and return how long that took."""
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            self._next = start + self._gap
        time.sleep(start - now)
        return start - now


def _read_final(text: str | None, usage: Usage) -> Reply:
    try:
        final = json.loads(text or "")
        if isinstance(final, dict) and {"status", "answer", "sql"} <= final.keys():
            return Reply(final=final, usage=usage)
    except json.JSONDecodeError:
        pass
    return Reply(stopped="the final answer was not in the agreed format", usage=usage)


class ClaudeConversation:
    def __init__(self, client, model, system, tools, schema, effort, pacer):
        self._client, self._pacer, self._messages, self.waited = client, pacer, [], 0.0
        self._settings = {
            "model": model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "system": system,
            "tools": [
                {"name": t["name"], "description": t["description"], "strict": True,
                 "input_schema": t["parameters"]}
                for t in tools
            ],
            "cache_control": {"type": "ephemeral"},
            "output_config": {
                "effort": effort, "format": {"type": "json_schema", "schema": schema}
            },
        }

    def ask(self, text: str) -> Reply:
        return self._send(text)

    def answer_tools(self, results: list[ToolResult]) -> Reply:
        return self._send([
            {"type": "tool_result", "tool_use_id": r.call.id, "content": r.output,
             "is_error": not r.ok}
            for r in results
        ])

    def _send(self, content) -> Reply:
        self._messages.append({"role": "user", "content": content})
        self.waited += self._pacer.wait()
        try:
            response = self._client.messages.create(messages=self._messages, **self._settings)
        except anthropic.RateLimitError as error:
            raise LimitReached(str(error)) from error
        # Reasoning has to go back unchanged, so keep the whole reply.
        self._messages.append({"role": "assistant", "content": response.content})
        usage = Usage(
            fresh_input=response.usage.input_tokens,
            cached_input=response.usage.cache_read_input_tokens or 0,
            cache_write=response.usage.cache_creation_input_tokens or 0,
            output=response.usage.output_tokens,
        )
        if response.stop_reason == "tool_use":
            calls = [ToolCall(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"]
            return Reply(calls=calls, usage=usage)
        if response.stop_reason == "end_turn":
            texts = [block.text for block in response.content if block.type == "text"]
            return _read_final(texts[-1] if texts else None, usage)
        return Reply(stopped=response.stop_reason, usage=usage)


class GeminiConversation:
    def __init__(self, client, model, system, tools, schema, effort, pacer):
        self._client, self._pacer, self._history, self.waited = client, pacer, [], 0.0
        self._settings = {
            "model": model,
            "system_instruction": system,
            "tools": [{"type": "function", **tool} for tool in tools],
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
            "generation_config": {
                "max_output_tokens": MAX_OUTPUT_TOKENS, "thinking_level": effort
            },
            # Keep the conversation here and not on Google's servers.
            "store": False,
        }

    def ask(self, text: str) -> Reply:
        return self._send([{"type": "user_input", "content": [{"type": "text", "text": text}]}])

    def answer_tools(self, results: list[ToolResult]) -> Reply:
        return self._send([
            {"type": "function_result", "name": r.call.name, "call_id": r.call.id,
             "result": [{"type": "text", "text": r.output}], "is_error": not r.ok}
            for r in results
        ])

    def _send(self, steps: list[dict]) -> Reply:
        self._history += steps
        self.waited += self._pacer.wait()
        try:
            response = self._client.interactions.create(input=self._history, **self._settings)
        except Exception as error:
            # Google's library does not offer its rate limit error for import, so
            # look for HTTP status 429, "too many requests".
            if getattr(error, "status_code", None) == 429:
                raise LimitReached(str(error)) from error
            raise
        # Reasoning has to go back unchanged, so keep every step.
        self._history += [step.model_dump() for step in response.steps or []]
        usage = self._usage(response.usage)
        calls = [
            ToolCall(step.id, step.name, step.arguments)
            for step in response.steps or []
            if step.type == "function_call"
        ]
        if response.status == "requires_action" and calls:
            return Reply(calls=calls, usage=usage)
        if response.status == "completed":
            return _read_final(response.output_text, usage)
        return Reply(stopped=response.status, usage=usage)

    @staticmethod
    def _usage(usage) -> Usage:
        if usage is None:
            return Usage()
        read, cached = usage.total_input_tokens or 0, usage.total_cached_tokens or 0
        # Everything that is not input is output, and that includes reasoning.
        return Usage(read - cached, cached, 0, (usage.total_tokens or 0) - read)


def is_gemini(model: str) -> bool:
    return model.startswith("gemini-")


class ModelClient:
    """Opens conversations with one model."""

    def __init__(self, model: str, requests_per_minute: float | None = None, client=None):
        self.model = model
        self._pacer = Pacer(requests_per_minute)
        self._client = client or self._connect(model)

    @staticmethod
    def _connect(model: str):
        key = "GEMINI_API_KEY" if is_gemini(model) else "ANTHROPIC_API_KEY"
        if not os.environ.get(key):
            raise SystemExit(f"{model} needs {key}. Add it to .env.")
        if is_gemini(model):
            # Eight tries take about two minutes, long enough for a per-minute limit to clear.
            retry = gemini_types.HttpRetryOptions(attempts=8)
            return genai.Client(
                api_key=os.environ[key],
                http_options=gemini_types.HttpOptions(retry_options=retry),
            )
        return anthropic.Anthropic(max_retries=7)

    def start(self, system: str, tools: list[dict], schema: dict, effort: str) -> Conversation:
        kind = GeminiConversation if is_gemini(self.model) else ClaudeConversation
        return kind(self._client, self.model, system, tools, schema, effort, self._pacer)
