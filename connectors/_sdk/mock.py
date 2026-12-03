"""Mock adapter. execute_approved_action is compiled out."""

from __future__ import annotations

from typing import Any

from _sdk.contract import ExecutionDisabledError

EXECUTE_ENABLED = False


class MockAdapter:
    """The only Phase 1 adapter. Discover/test only; execute stays off."""

    execute_enabled: bool = EXECUTE_ENABLED

    def discover_capabilities(self) -> list[str]:
        return ["discover", "test_connection"]

    def test_connection(self) -> bool:
        return True

    def execute_approved_action(self, *args: Any, **kwargs: Any) -> None:
        _ = args, kwargs
        if not self.execute_enabled:
            raise ExecutionDisabledError(
                "State-changing connectors are mocked and disabled in Phase 1."
            )
        raise ExecutionDisabledError("execute_approved_action is compiled out")
