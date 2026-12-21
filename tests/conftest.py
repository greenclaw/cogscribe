import pytest
from autokit import env, spawns  # noqa: F401 — fixtures of test_auto.py and test_auto_parts.py


@pytest.fixture(autouse=True)
def _no_session_env(monkeypatch):
    """The suite may run inside a Claude Code session: its project and config directories must not reach the lookup."""
    for k in ("CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PROJECT_DIR_NAME", "COGSCRIBE_HOOK_BUDGET_S",
              "COGSCRIBE_RELEVANCE_FLOOR", "ENGRAM_DISABLE", "ENGRAM_AUTO", "ENGRAM_CURATOR",
              "CLAUDE_CODE_DISABLE_AUTO_MEMORY", "CLAUDE_CODE_DISABLE_CLAUDE_MDS"):
        monkeypatch.delenv(k, raising=False)
