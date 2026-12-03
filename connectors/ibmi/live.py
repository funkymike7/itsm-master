"""IBM i gated R0 live-read. Fake transport by default. No XMLSERVICE session.

This adapter is not IBM i compatibility certification. Live XMLSERVICE
tests skip without authorized access.
"""

from __future__ import annotations

from _sdk.live import FakeTransport, LiveReadAdapter


class IbmiLiveAdapter(LiveReadAdapter):
    def __init__(
        self,
        *,
        credential: str | None = None,
        transport: FakeTransport | None = None,
    ) -> None:
        super().__init__(platform="ibmi", credential=credential, transport=transport)
