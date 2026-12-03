"""Capability contract. Adapters must not execute until a later ADR."""

from __future__ import annotations

from typing import Any, Protocol


class ExecutionDisabledError(RuntimeError):
    """State-changing execute is compiled out in Phase 1."""


class Connector(Protocol):
    def discover_capabilities(self) -> list[str]: ...

    def test_connection(self) -> bool: ...

    def execute_approved_action(self, *args: Any, **kwargs: Any) -> None: ...
