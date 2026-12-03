"""Azure live-read is not the implemented D48 family."""

from __future__ import annotations

from _sdk.contract import CapabilityUnsupportedError


class AzureLiveAdapter:
    def __init__(self, **kwargs: object) -> None:
        raise CapabilityUnsupportedError("Azure live-read is not the implemented family")
