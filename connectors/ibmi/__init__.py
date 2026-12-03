"""IBM i mock adapter. No XMLSERVICE session or 5250."""

from ibmi.adapter import IBMI_FAILURE_ID, IbmiAdapter

__all__ = ["IBMI_FAILURE_ID", "IbmiAdapter"]
