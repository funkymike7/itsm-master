"""OCI live-read is not the implemented D48 family."""

from __future__ import annotations

from _sdk.contract import CapabilityUnsupportedError


class OciLiveAdapter:
    def __init__(self, **kwargs: object) -> None:
        raise CapabilityUnsupportedError("OCI live-read is not the implemented family")
