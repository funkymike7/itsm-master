"""Windows gated R0 live-read. Fake transport by default. No WinRM session."""

from __future__ import annotations

from _sdk.live import FakeTransport, LiveReadAdapter


class WindowsLiveAdapter(LiveReadAdapter):
    def __init__(
        self,
        *,
        credential: str | None = None,
        transport: FakeTransport | None = None,
    ) -> None:
        super().__init__(platform="windows", credential=credential, transport=transport)
