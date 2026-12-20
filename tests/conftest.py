"""Every test runs with an empty Claude Code config dir and no managed settings (the CLI pre-flight reads them), no
real key file, and no key variables from the outside environment."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "e1-stale")]

from harness import cli_runner  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_keys_and_cli_settings(tmp_path_factory, monkeypatch):
    d = tmp_path_factory.mktemp("claude-config")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(d))
    monkeypatch.setattr(cli_runner, "MANAGED_SETTINGS", str(d / "managed-settings.json"))
    monkeypatch.setenv("MGE_EXP_KEY_FILE", str(d / "no-such-key-file.env"))
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "MGE_EXP_ANTHROPIC_KEY", "MGE_EXP_ANTHROPIC_KEY_FROM_VAR"):
        monkeypatch.delenv(k, raising=False)
