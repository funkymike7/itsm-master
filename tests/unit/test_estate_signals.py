"""Device-estate event catalog. No database."""

from __future__ import annotations

from pathlib import Path

from itsm_api.errors import load_openapi
from itsm_api.modules.cmdb.estate import ESTATE_ITEMS
from itsm_api.modules.cmdb.types import DEVICE_CLASSES
from itsm_api.modules.events.estate_signals import (
    ESTATE_SIGNALS,
    RCA_ROOTS,
    SIGNAL_EDGES,
    causal_cycle,
)

ROOT = Path(__file__).resolve().parents[2]


def test_each_device_class_has_a_signal_on_an_estate_item() -> None:
    by_external = {item.external_id: item for item in ESTATE_ITEMS}
    covered = set()
    for signal in ESTATE_SIGNALS:
        item = by_external[signal.identity]
        assert item.ci_class == signal.ci_class
        covered.add(item.ci_class)
    for name in DEVICE_CLASSES:
        assert name in covered


def test_causal_chains_name_one_root_per_symptom() -> None:
    assert causal_cycle() == []
    by_key = {signal.key: signal for signal in ESTATE_SIGNALS}
    causes = {
        (edge.source, edge.target)
        for edge in SIGNAL_EDGES
        if edge.rel_type == "CAUSES"
    }
    for focus, root_identity in RCA_ROOTS.items():
        root = next(signal for signal in ESTATE_SIGNALS if signal.identity == root_identity)
        assert root.key != focus
        seen = {root.key}
        frontier = [root.key]
        reached = False
        while frontier:
            current = frontier.pop()
            for source, target in causes:
                if source != current or target in seen:
                    continue
                if target == focus:
                    reached = True
                seen.add(target)
                frontier.append(target)
        assert reached, focus
        assert by_key[focus].minutes_ago < root.minutes_ago


def test_seed_and_noc_surface_the_catalog() -> None:
    devseed = (ROOT / "apps/api/src/itsm_api/devseed.py").read_text(encoding="utf-8")
    noc = (ROOT / "apps/web/app/noc/page.tsx").read_text(encoding="utf-8")
    assert "_seed_estate_signals" in devseed
    assert "listEvents(token, undefined, 200)" in noc
    assert "Technology" in noc
    assert "Linux virtual machine" in (
        ROOT / "apps/api/src/itsm_api/modules/events/estate_signals.py"
    ).read_text(encoding="utf-8")
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
