"""AWS gated R0 live-read. Fake transport by default. No boto3 session."""

from __future__ import annotations

from _sdk.live import FakeTransport, LiveReadAdapter


class AwsLiveAdapter(LiveReadAdapter):
    def __init__(
        self,
        *,
        credential: str | None = None,
        transport: FakeTransport | None = None,
    ) -> None:
        super().__init__(platform="aws", credential=credential, transport=transport)
