"""Connector capability contract. State-changing execute is compiled out."""

from _sdk.contract import (
    CAPABILITIES,
    CapabilityUnsupportedError,
    Connector,
    ConnectorError,
    ExecutionDisabledError,
    InvalidParameterError,
    PreconditionFailedError,
    TargetNotFoundError,
    TargetRef,
)
from _sdk.factory import get_adapter
from _sdk.mock import EXECUTE_ENABLED, R0_TARGET_ID, R1_TARGET_ID, MockAdapter

__all__ = [
    "CAPABILITIES",
    "EXECUTE_ENABLED",
    "CapabilityUnsupportedError",
    "Connector",
    "ConnectorError",
    "ExecutionDisabledError",
    "InvalidParameterError",
    "MockAdapter",
    "PreconditionFailedError",
    "R0_TARGET_ID",
    "R1_TARGET_ID",
    "TargetNotFoundError",
    "TargetRef",
    "get_adapter",
]
