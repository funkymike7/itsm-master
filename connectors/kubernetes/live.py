"""Kubernetes gated R0 live-read. Fake transport by default. No cluster client."""

from __future__ import annotations

from _sdk.live import FakeTransport, LiveReadAdapter


class KubernetesLiveAdapter(LiveReadAdapter):
    def __init__(
        self,
        *,
        credential: str | None = None,
        transport: FakeTransport | None = None,
    ) -> None:
        super().__init__(platform="kubernetes", credential=credential, transport=transport)
