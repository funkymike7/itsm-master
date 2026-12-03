"""Mock provider: outage, budget, no live fallback, no shell."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from itsm_api.modules.ai.provider import complete
from itsm_api.modules.ai.types import ProviderOutageError, mock_mode

AI_ROOT = Path(__file__).resolve().parents[2] / "apps/api/src/itsm_api/modules/ai"


@pytest.mark.unit
def test_mock_mode_defaults_to_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AI_MOCK_MODE", raising=False)
    assert mock_mode() == "ok"


@pytest.mark.unit
def test_live_provider_kinds_fail_closed_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_MOCK_MODE", "ok")
    for kind in ("openai", "anthropic", "gemini", "ollama_compat"):
        with pytest.raises(ProviderOutageError, match="disabled or unreachable"):
            complete(kind=kind, enabled=True, agent="triage", payload={"summary": "x"})


@pytest.mark.unit
def test_disabled_mock_is_outage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MOCK_MODE", "ok")
    with pytest.raises(ProviderOutageError):
        complete(kind="mock", enabled=False, agent="triage", payload={"summary": "x"})


@pytest.mark.unit
def test_mock_outage_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MOCK_MODE", "outage")
    with pytest.raises(ProviderOutageError, match="outage"):
        complete(kind="mock", enabled=True, agent="triage", payload={"summary": "x"})


@pytest.mark.unit
def test_ai_modules_do_not_import_shell_or_executions() -> None:
    forbidden_modules = {"subprocess", "itsm_api.routers.executions", "connectors"}
    for path in sorted(AI_ROOT.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".", 1)[0]
                    assert root not in forbidden_modules, f"{path.name} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".", 1)[0]
                assert root not in forbidden_modules, f"{path.name} imports {node.module}"
                assert "executions" not in node.module
                assert "connectors" not in node.module
            elif isinstance(node, ast.Attribute) and isinstance(node.attr, str):
                assert node.attr not in {"system", "popen", "execv", "spawn"}
