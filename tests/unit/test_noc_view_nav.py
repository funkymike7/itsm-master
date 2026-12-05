"""NOC views are separate icon buttons. Hover shows the current name."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"

VIEWS = (
    ("stream", "Event stream"),
    ("groups", "Groups"),
    ("windows", "Maintenance"),
    ("topology", "Topology"),
    ("graph", "Relationships"),
    ("rca", "Root Cause"),
    ("impact", "Impact"),
    ("itsm", "ITSM Records"),
    ("agents", "Agents"),
    ("proposals", "Proposals"),
    ("replay", "Replay"),
    ("remediation", "Remediation"),
    ("test", "Event test"),
)


@pytest.mark.unit
def test_noc_views_are_icons_and_hover_shows_the_current_name() -> None:
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    nav = (WEB / "app/noc/view-nav.tsx").read_text(encoding="utf-8")
    assert "NocViewNav" in page
    assert "<NocViewNav views={VIEWS} active={view} />" in page
    assert "title={item.label}" in nav
    assert "aria-label={item.label}" in nav
    assert "group-hover:opacity-100" in nav
    assert nav.count("{item.label}") == 3
    assert 'aria-label="NOC views"' in nav
    for view_id, label in VIEWS:
        assert f'label: "{label}"' in page
        assert f'id === "{view_id}"' in nav
    assert "Execute" not in nav
    assert "Helix" not in nav
