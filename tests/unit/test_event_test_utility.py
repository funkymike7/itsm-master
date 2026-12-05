"""NOC event-test dropdown covers every configuration class."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_event_test_utility_lists_every_class() -> None:
    form = (ROOT / "apps/web/app/noc/event-test-form.tsx").read_text(encoding="utf-8")
    probes = (ROOT / "apps/web/lib/event-test.ts").read_text(encoding="utf-8")
    page = (ROOT / "apps/web/app/noc/page.tsx").read_text(encoding="utf-8")
    actions = (ROOT / "apps/web/app/noc/actions.ts").read_text(encoding="utf-8")
    cmdb = (ROOT / "apps/web/lib/cmdb.ts").read_text(encoding="utf-8")
    for name in (
        "linux_virtual_machine",
        "linux_container",
        "windows_virtual_machine",
        "windows_container",
        "aws_virtual_machine",
        "aws_container",
        "azure_virtual_machine",
        "azure_container",
        "database",
        "network",
        "application_service",
    ):
        assert name in probes
        assert name in cmdb
    assert "CLASS_GROUPS" in form
    assert 'name="ci_class"' in form
    assert "Trigger event" in form
    assert "Event test" in page
    assert "createLabEvent" in actions
    assert "tenant_id" not in probes
    assert "Execute" not in form
