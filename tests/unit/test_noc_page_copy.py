"""The signed-in NOC page omits the intro paragraph and the poll note."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "apps/web/app/noc/page.tsx"
HEADER = ROOT / "apps/web/components/page-header.tsx"


@pytest.mark.unit
def test_signed_in_noc_omits_the_intro_and_the_poll_note() -> None:
    page = PAGE.read_text(encoding="utf-8")
    header = HEADER.read_text(encoding="utf-8")
    assert 'title="NOC"' in page
    assert "NocViewNav" in page
    assert "description?" in header
    assert "Root cause stays a hypothesis" not in page
    assert "mocked remediation" not in page
    assert "Tenant Alpha device signals" not in page
    assert "Polls GET /events" not in page
    assert "Not a websocket" not in page
    assert "loopback Prometheus text" not in page
    assert "This is not Grafana." in page
    assert "Execute" not in page
