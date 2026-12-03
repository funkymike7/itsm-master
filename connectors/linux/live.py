"""Linux gated R0 live-read. Fake transport by default. No SSH session."""

from __future__ import annotations

from _sdk.live import FakeTransport, LiveReadAdapter


class LinuxLiveAdapter(LiveReadAdapter):
    def __init__(
        self,
        *,
        credential: str | None = None,
        transport: FakeTransport | None = None,
    ) -> None:
        super().__init__(platform="linux", credential=credential, transport=transport)
