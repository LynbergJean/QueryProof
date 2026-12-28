"""Talk to Gemini or Claude in the same way, through LangChain.

The agent should not care which company made the model. LangChain gives both the
same messages (SystemMessage, HumanMessage, AIMessage, ToolMessage), and one class
below turns its replies into the plain Reply the agent reads. Adding a third company
means adding one more branch to chat_model.
"""

import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Protocol

from langchain_anthropic import ChatAnthropic
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI

MAX_OUTPUT_TOKENS = 16_000
REQUEST_TIMEOUT_SECONDS = 300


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
    waited: float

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


class LangChainConversation:
    """One conversation with a model: the whole history is sent each time."""

    def __init__(self, chat, system: str, pacer: Pacer):
        self._chat, self._pacer, self.waited = chat, pacer, 0.0
        self._messages: list = [SystemMessage(system)]

    def ask(self, text: str) -> Reply:
        return self._send([HumanMessage(text)])

    def answer_tools(self, results: list[ToolResult]) -> Reply:
        return self._send(
            [
                ToolMessage(
                    r.output,
                    tool_call_id=r.call.id,
                    name=r.call.name,
                    status="success" if r.ok else "error",
                )
                for r in results
            ]
        )

    def _send(self, messages: list) -> Reply:
        self._messages += messages
        self.waited += self._pacer.wait()
        try:
            response: AIMessage = self._chat.invoke(self._messages)
        except ModelRateLimitError as error:
            raise LimitReached(str(error)) from error
        self._messages.append(response)
        usage = to_usage(response.usage_metadata)
        if response.tool_calls:
            calls = [ToolCall(c["id"], c["name"], c["args"]) for c in response.tool_calls]
            return Reply(calls=calls, usage=usage)
        meta = response.response_metadata
        stopped = meta.get("stop_reason") or meta.get("status") or meta.get("finish_reason")
        if stopped in ("end_turn", "completed", "STOP"):
            return _read_final(response.text, usage)
        return Reply(stopped=stopped or "no reason given", usage=usage)


def to_usage(metadata: dict | None) -> Usage:
    """LangChain counts all input together, so take the cached part out."""
    if not metadata:
        return Usage()
    details = metadata.get("input_token_details") or {}
    cached, written = details.get("cache_read") or 0, details.get("cache_creation") or 0
    return Usage(
        fresh_input=metadata["input_tokens"] - cached - written,
        cached_input=cached,
        cache_write=written,
        output=metadata["output_tokens"],
    )


def is_gemini(model: str) -> bool:
    return model.startswith("gemini-")


def chat_model(model: str, schema: dict, effort: str, settings: dict):
    """The LangChain model, set up to reply in the answer's JSON format."""
    if is_gemini(model):
        return ChatGoogleGenerativeAI(
            **{
                "model": model,
                "use_interactions_api": True,
                "store": False,
                "thinking_level": effort,
                "temperature": None,
                "max_output_tokens": MAX_OUTPUT_TOKENS,
                "response_mime_type": "application/json",
                "response_schema": schema,
                "timeout": REQUEST_TIMEOUT_SECONDS,
                "max_retries": 8,
                **settings,
            }
        )
    return ChatAnthropic(
        **{
            "model": model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "default_request_timeout": REQUEST_TIMEOUT_SECONDS,
            "max_retries": 7,
            "output_config": {
                "effort": effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            "model_kwargs": {"cache_control": {"type": "ephemeral"}},
            **settings,
        }
    )


class ModelClient:
    """Opens conversations with one model.

    settings go straight to the LangChain model, such as a test server's base_url.
    """

    def __init__(
        self, model: str, requests_per_minute: float | None = None, settings: dict | None = None
    ):
        key = "GEMINI_API_KEY" if is_gemini(model) else "ANTHROPIC_API_KEY"
        if not os.environ.get(key) and not (settings or {}).get("api_key"):
            raise SystemExit(f"{model} needs {key}. Add it to .env.")
        self.model = model
        self._pacer = Pacer(requests_per_minute)
        self._settings = settings or {}

    def start(self, system: str, tools: list[dict], schema: dict, effort: str) -> Conversation:
        chat = chat_model(self.model, schema, effort, self._settings)
        if is_gemini(self.model):
            chat = chat.bind_tools([{"type": "function", "function": tool} for tool in tools])
        else:
            chat = chat.bind_tools(
                [
                    {
                        "name": t["name"],
                        "description": t["description"],
                        "strict": True,
                        "input_schema": t["parameters"],
                    }
                    for t in tools
                ]
            )
        return LangChainConversation(chat, system, self._pacer)
