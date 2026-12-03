"""GCP live-read is not the implemented D48 family."""

from __future__ import annotations

from _sdk.contract import CapabilityUnsupportedError


class GcpLiveAdapter:
    def __init__(self, **kwargs: object) -> None:
        raise CapabilityUnsupportedError("GCP live-read is not the implemented family")
