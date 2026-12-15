"""Claude-backed agent steps (Anthropic Python SDK).

Two primitives, both used only behind `llm_provider.get_agent_llm()`:
- `structured(...)`: one request whose answer must match a Pydantic model (structured outputs).
- `tool_loop(...)`: a manual tool-use loop; every tool is executed by OUR code, which enforces
  the hard constraints (the model can only propose; code decides what is valid).

Every request is recorded as an `LlmCall` (prompt, output, outcome) when it runs inside
`llm_session(...)`, and the whole session shares one time budget so a pipeline stays well inside
Vercel's function limit. Any failure raises `LLMFailed`; callers then use their rule-based version.
"""

import json
import logging
import os
import random
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlmodel import Session

from app.core.config import settings
from app.core.time_utils import now_iso
from app.models import LlmCall

log = logging.getLogger("momosaai.llm")
T = TypeVar("T", bound=BaseModel)

# Server-side refusal fallback: on a policy decline the API re-runs the request on a suitable model.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MODELS_WITH_SERVER_FALLBACK = {"claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5", "claude-fable-5-1", "claude-fable-5-2"}
MIN_REQUEST_SECONDS = 15.0
MAX_RETRIES = 2


_SECRET_NAMES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "BLOB_READ_WRITE_TOKEN", "CRON_SECRET", "LA_SECRET_KEY", "DATABASE_URL")
_KEY_SHAPES = re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}|Bearer\s+[A-Za-z0-9._\-]{12,}|postgres(?:ql)?://\S+", re.I)


def scrub(text: str) -> str:
    """Remove anything that looks like a credential from text that is logged or stored (SDK errors echo requests)."""
    for name in _SECRET_NAMES:
        value = os.environ.get(name, "").strip()
        if len(value) >= 8:
            text = text.replace(value, "[secret]")
    return _KEY_SHAPES.sub("[secret]", text)


class LLMFailed(Exception):
    """Claude could not produce a usable answer (error, refusal, invalid output, no time left).
    The message is scrubbed of credentials: it is logged and stored."""

    def __init__(self, message: object = ""):
        super().__init__(scrub(str(message)))


_calls: ContextVar[list[LlmCall] | None] = ContextVar("llm_calls", default=None)
_deadline: ContextVar[float | None] = ContextVar("llm_deadline", default=None)


@contextmanager
def llm_session(session: Session | None, entity: str = "", entity_id: str = "",
                budget_seconds: float | None = None) -> Iterator[None]:
    """Record every Claude request made inside the block into `session`, sharing one time budget."""
    budget = settings.llm_budget_seconds if budget_seconds is None else budget_seconds
    outer = _deadline.get()
    deadline = time.monotonic() + budget
    calls: list[LlmCall] = []
    calls_token = _calls.set(calls)
    deadline_token = _deadline.set(min(deadline, outer) if outer else deadline)
    try:
        yield
    finally:
        _calls.reset(calls_token)
        _deadline.reset(deadline_token)
        for call in calls:
            call.entity, call.entity_id = call.entity or entity, call.entity_id or entity_id
            if session is not None:
                session.add(call)


def _jsonable(value: Any) -> Any:
    """Make SDK objects / pydantic models storable as JSON."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)


def _retry_wait(error: Exception, attempt: int) -> float:
    """Seconds to wait: what the API asks for (at most 20), or 1, 2, ... The jitter spreads parallel requests."""
    response = getattr(error, "response", None)
    try:
        seconds = float(response.headers["retry-after"])
    except (AttributeError, KeyError, ValueError):
        seconds = 2.0 ** attempt
    return min(max(seconds, 0.0), 20.0) + random.random()


class ClaudeAgent:
    def __init__(self, client: Any | None = None, *, model: str | None = None, fast_model: str | None = None):
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client
        self.model = model or settings.llm_model
        self.fast_model = fast_model or settings.llm_fast_model

    # ---------- plumbing ----------
    def _timeout(self) -> float:
        deadline = _deadline.get()
        if deadline is None:
            return settings.llm_request_timeout
        remaining = deadline - time.monotonic()
        if remaining < MIN_REQUEST_SECONDS:
            raise LLMFailed("Time budget for Claude used up; using the rule-based version.")
        return min(settings.llm_request_timeout, remaining - 5)

    @staticmethod
    def _fallback_params(model: str) -> dict[str, Any]:
        if model in MODELS_WITH_SERVER_FALLBACK:
            return {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        return {}

    def _record(self, task: str, model: str, status: str, request: dict[str, Any], response: Any = None,
                error: str = "", usage: Any = None, started: float = 0.0) -> None:
        call = LlmCall(
            task=task, model=model, status=status, request=_jsonable(request),
            response=_jsonable(response) if response is not None else {}, error=scrub(error)[:2000],
            # Total input, cached parts included: with prompt caching `input_tokens` alone only counts
            # what comes after the last cache breakpoint.
            input_tokens=sum(int(getattr(usage, f, 0) or 0)
                             for f in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            duration_ms=int((time.monotonic() - started) * 1000) if started else 0, created_at=now_iso(),
        )
        calls = _calls.get()
        if calls is not None:
            calls.append(call)
        log.info("claude %s %s %s (%sms)%s", task, model, status, call.duration_ms, f": {scrub(error)[:200]}" if error else "")

    def _send(self, call: Callable[[Any], T]) -> T:
        """Run one request, retrying rate limits, server errors and lost connections while there is time. A timeout is
        not retried: the SDK's own retries would double the wait and overrun the session's budget."""
        import anthropic

        for attempt in range(MAX_RETRIES + 1):
            client = self.client.with_options(timeout=self._timeout(), max_retries=0)
            try:
                return call(client)
            except anthropic.APITimeoutError:
                raise
            except (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError) as e:
                wait = _retry_wait(e, attempt)
                deadline = _deadline.get()
                if attempt == MAX_RETRIES or (deadline and deadline - time.monotonic() - wait < MIN_REQUEST_SECONDS):
                    raise
                log.info("claude request failed (%s); retrying in %.1fs", type(e).__name__, wait)
                time.sleep(wait)
        raise AssertionError("unreachable")

    # ---------- one structured answer ----------
    def structured(self, task: str, *, system: str, prompt: str, output: type[T], model: str | None = None,
                   effort: str = "medium", max_tokens: int = 16000) -> T:
        model = model or self.model
        request = {"system": system, "prompt": prompt, "output": output.__name__, "effort": effort}
        started = time.monotonic()
        try:
            response = self._send(lambda client: client.beta.messages.parse(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=output,
                output_config={"effort": effort},
                **self._fallback_params(model),
            ))
        except LLMFailed:
            raise
        except Exception as e:  # API errors, timeouts, schema/validation errors
            self._record(task, model, "error", request, error=f"{type(e).__name__}: {e}", started=started)
            raise LLMFailed(str(e)) from e
        usage = getattr(response, "usage", None)
        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            self._record(task, model, "refusal", request, response={"stop_details": details}, usage=usage, started=started)
            raise LLMFailed("Claude declined this request.")
        parsed = getattr(response, "parsed_output", None)
        if response.stop_reason == "max_tokens" or parsed is None:
            self._record(task, model, "invalid", request, response={"stop_reason": response.stop_reason}, usage=usage,
                         started=started, error="No valid structured output.")
            raise LLMFailed("Claude returned no valid structured output.")
        self._record(task, model, "ok", request, response=parsed, usage=usage, started=started)
        return parsed

    # ---------- tool-use loop ----------
    def tool_loop(self, task: str, *, system: str, prompt: str, tools: list[dict[str, Any]],
                  handlers: dict[str, Callable[[dict[str, Any]], tuple[str, bool]]],
                  is_done: Callable[[], bool], model: str | None = None, effort: str = "medium",
                  max_turns: int = 12) -> str:
        """Run until the model stops calling tools or `is_done()` (e.g. a finish tool was called).
        Returns the model's last text. Handlers return (result text, is_error)."""
        model = model or self.model
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        last_text = ""
        for turn in range(max_turns):
            started = time.monotonic()
            request = ({"system": system, "prompt": prompt, "tools": [t["name"] for t in tools], "effort": effort}
                       if turn == 0 else {"turn": turn, "sent": messages[-1]["content"]})
            try:
                response = self._send(lambda client: client.beta.messages.create(
                    model=model,
                    max_tokens=16000,
                    system=system,
                    tools=tools,
                    messages=messages,
                    output_config={"effort": effort},
                    cache_control={"type": "ephemeral"},  # the growing conversation prefix is reused every turn
                    **self._fallback_params(model),
                ))
            except LLMFailed:
                raise
            except Exception as e:
                self._record(task, model, "error", request, error=f"{type(e).__name__}: {e}", started=started)
                raise LLMFailed(str(e)) from e
            usage = getattr(response, "usage", None)
            content = list(response.content)
            self._record(task, model, "refusal" if response.stop_reason == "refusal" else "ok", request,
                         response={"stop_reason": response.stop_reason, "content": content}, usage=usage, started=started)
            if response.stop_reason == "refusal":
                raise LLMFailed("Claude declined this request.")
            texts = [b.text for b in content if getattr(b, "type", "") == "text"]
            last_text = texts[-1] if texts else last_text
            # Keep every block (thinking included) exactly as returned.
            messages.append({"role": "assistant", "content": content})
            tool_uses = [b for b in content if getattr(b, "type", "") == "tool_use"]
            if not tool_uses:
                if response.stop_reason == "max_tokens":
                    raise LLMFailed("Claude ran out of output tokens.")
                return last_text
            results = []
            for block in tool_uses:  # all results go back in ONE user message
                handler = handlers.get(block.name)
                if handler is None:
                    text, is_error = f"Unknown tool {block.name!r}.", True
                else:
                    tool_input = block.input if isinstance(block.input, dict) else json.loads(block.input or "{}")
                    try:
                        text, is_error = handler(tool_input)
                    except Exception as e:  # a bad argument must not crash the loop
                        text, is_error = f"Tool failed: {e}", True
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": is_error})
            messages.append({"role": "user", "content": results})
            if is_done():
                return last_text
        raise LLMFailed(f"Claude did not finish within {max_turns} turns.")
