"""The LLM seam for the agent steps (CLAUDE.md steps 1, 2, 5, 6).

`get_agent_llm()` returns a `ClaudeAgent` when Claude is configured, else None. Every service
takes an optional agent and falls back to its rule-based logic when it is None or when Claude
fails, so the app works with or without an API key.

LA_LLM=auto (default): on when ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN is set.
LA_LLM=on: always try (also uses an `ant auth login` profile). LA_LLM=off: never.
"""

import logging
import os
from functools import lru_cache

from app.core.config import settings
from app.services.llm.claude_agent import ClaudeAgent

log = logging.getLogger("lecture_assist.llm")


def llm_status() -> dict[str, str | bool]:
    if settings.llm_mode == "off":
        return {"enabled": False, "reason": "LA_LLM=off"}
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        # Anything but printable ASCII cannot be a real key, and sending it could leak it (see core/config.py).
        if not all("!" <= c <= "~" for c in os.environ.get(name, "")):
            return {"enabled": False, "reason": f"{name} contains spaces or non-ASCII characters; paste it again"}
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
    if settings.llm_mode == "auto" and not has_key:
        return {"enabled": False, "reason": "no ANTHROPIC_API_KEY set"}
    return {"enabled": True, "model": settings.llm_model, "fastModel": settings.llm_fast_model}


@lru_cache(maxsize=1)
def _agent() -> ClaudeAgent | None:
    try:
        return ClaudeAgent()
    except Exception:  # e.g. the SDK finds no credentials with LA_LLM=on
        log.exception("Could not create the Claude client; using rule-based steps.")
        return None


def get_agent_llm() -> ClaudeAgent | None:
    return _agent() if llm_status()["enabled"] else None
