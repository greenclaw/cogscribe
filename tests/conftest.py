import pytest


@pytest.fixture(autouse=True)
def _no_session_env(monkeypatch):
    """The suite may run inside a Claude Code session: its project and config directories must not reach the lookup."""
    for k in ("CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_PROJECT_DIR_NAME", "ENGRAM_HOOK_BUDGET_S"):
        monkeypatch.delenv(k, raising=False)
