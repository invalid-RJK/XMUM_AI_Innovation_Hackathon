"""API keys and signing secrets must not leak through malformed values or loose file permissions."""

import os
import stat
import subprocess
import sys
from pathlib import Path

from app.services.llm import llm_provider

BACKEND = Path(__file__).resolve().parents[1]


def test_pasted_whitespace_is_stripped(tmp_path):
    env = os.environ | {"ANTHROPIC_API_KEY": "  sk-ant-test\n", "CRON_SECRET": "abc\n", "LA_DATA_DIR": str(tmp_path)}
    code = "import os, app.core.config; print(repr(os.environ['ANTHROPIC_API_KEY']), repr(os.environ['CRON_SECRET']))"
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "'sk-ant-test' 'abc'"


def test_malformed_key_disables_claude_without_echoing_it(monkeypatch):
    monkeypatch.setattr(llm_provider, "settings", type("S", (), {"llm_mode": "on"})())
    for bad in ("sk-ant-secret\nmore", "sk-ant-secret key", "sk-ant-secret\u2019"):
        monkeypatch.setenv("ANTHROPIC_API_KEY", bad)
        status = llm_provider.llm_status()
        assert status["enabled"] is False and "secret" not in status["reason"]
        assert llm_provider.get_agent_llm() is None


def test_local_signing_secret_is_owner_only(client):
    from app.core import security

    if not security.settings.secret_key:
        assert stat.S_IMODE(security._SECRET_FILE.stat().st_mode) == 0o600
