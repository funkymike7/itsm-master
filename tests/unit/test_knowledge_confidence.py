"""Confidence bands for event and incident knowledge. No database."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


def test_event_and_incident_color_confidence_bands() -> None:
    helper = (WEB / "lib/knowledge-confidence.ts").read_text(encoding="utf-8")
    listing = (WEB / "components/knowledge-confidence-list.tsx").read_text(encoding="utf-8")
    desk = (WEB / "app/desk/[id]/page.tsx").read_text(encoding="utf-8")
    noc = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    bands = helper.split("function knowledgeConfidenceBand", 1)[1]
    assert bands.index("return \"red\"") < bands.index("return \"yellow\"")
    assert bands.index("return \"yellow\"") < bands.index("return \"blue\"")
    assert bands.index("return \"blue\"") < bands.index("return \"green\"")
    assert "KNOWLEDGE_CONFIDENCE_FLOOR = 50" in helper
    assert "knowledgeConfidencePercent(hit.score) > KNOWLEDGE_CONFIDENCE_FLOOR" in listing
    assert "percent < 25" in bands
    assert "percent < 50" in bands
    assert "percent < 75" in bands
    assert "data-confidence-band" in listing
    assert "{percent}%" in listing
    knowledge = (WEB / "app/knowledge/page.tsx").read_text(encoding="utf-8")
    catalog = (WEB / "app/catalog/knowledge-panel.tsx").read_text(encoding="utf-8")
    assert "KnowledgeConfidenceChip" in knowledge
    assert "toFixed" not in knowledge
    assert "KnowledgeConfidenceChip score={hit.score}" in catalog
    assert "score {hit.score}" not in catalog
    assert "KnowledgeConfidenceList" in desk
    assert "KnowledgeConfidenceList" in noc
    assert "searchKnowledge" in noc
    assert "Not an incident record" in noc
    assert "Execute" not in noc
    assert "Execute" not in listing
    assert "POST /executions" in desk
