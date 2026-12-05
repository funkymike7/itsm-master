"""Loaded-page column sort. No database."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


def test_severity_order_and_both_lists_use_sort_headers() -> None:
    helper = (WEB / "lib/table-sort.ts").read_text(encoding="utf-8")
    header = (WEB / "components/sort-header.tsx").read_text(encoding="utf-8")
    noc = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    cmdb = (WEB / "app/cmdb/page.tsx").read_text(encoding="utf-8")
    assert "compareSortText" in helper
    assert "severityRank" not in helper
    assert "severityRank" not in noc
    assert 'raw === "cleared"' in noc
    assert 'raw === "closed"' in noc
    assert 'requested || "severity"' in noc
    assert "aria-sort" in header
    assert "Sort by" in header
    assert "SortHeader" in noc
    assert "Technology" in noc
    assert "listEvents(token, undefined, 200)" in noc
    assert "SortHeader" in cmdb
    assert "Platform" in cmdb
    assert "Execute" not in noc
    assert "Execute" not in cmdb
    assert "Execute" not in header
