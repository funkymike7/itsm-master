"""NOC Agents / Proposals / Replay chrome. Not Grafana."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_noc_agent_proposal_replay_views_use_nested_lists() -> None:
    page = (WEB / "app/noc/page.tsx").read_text(encoding="utf-8")
    agents = (WEB / "app/noc/agents-list.tsx").read_text(encoding="utf-8")
    proposals = (WEB / "app/noc/proposals-list.tsx").read_text(encoding="utf-8")
    replay = (WEB / "app/noc/replay-list.tsx").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    types = (WEB / "lib/types.ts").read_text(encoding="utf-8")
    assert 'id: "agents"' in page
    assert 'id: "proposals"' in page
    assert 'id: "replay"' in page
    assert "AgentsList" in page
    assert "ProposalsList" in page
    assert "ReplayList" in page
    assert "data-agents-list" in agents
    assert "cannot publish" in agents.lower()
    assert "data-proposals-list" in proposals
    assert "unpublished" in proposals.lower()
    assert "self-approve" in proposals.lower()
    assert 'value="publish"' in page
    assert "separate from approve" in page
    assert "data-replay-list" in replay
    assert "shadow" in replay.lower()
    assert "weights" in replay.lower()
    assert "/api/v1/agents/schedules" in api
    assert "/api/v1/intelligence/proposals" in api
    assert "/api/v1/intelligence/replays" in api
    assert "KnowledgeProposal" in types
    assert "AgentSchedule" in types
    assert "cytoscape" not in agents.lower()
    assert "grafana" not in page.lower() or "not grafana" in page.lower()
    assert "Helix" not in page
    assert "Helix" not in agents
    assert "Execute" not in page
    assert "BMC" not in page
