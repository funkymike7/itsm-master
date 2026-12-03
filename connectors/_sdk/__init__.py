"""Connector capability contract. State-changing execute is disabled in Phase 1."""

from _sdk.contract import ExecutionDisabledError
from _sdk.mock import EXECUTE_ENABLED, MockAdapter

__all__ = ["EXECUTE_ENABLED", "ExecutionDisabledError", "MockAdapter"]
