"""Article lifecycle transitions and review actions. No DB."""

from __future__ import annotations

import pytest

from itsm_api.modules.ai.types import DENIED_TOOLS, allowed_tools
from itsm_api.modules.knowledge.types import (
    REVIEW_ACTIONS,
    KnowledgeTransitionError,
    allowed_lifecycle_targets,
    validate_lifecycle_transition,
)


@pytest.mark.unit
def test_happy_path_and_reject_to_draft() -> None:
    validate_lifecycle_transition("draft", "technical_review", reason=None)
    validate_lifecycle_transition("technical_review", "testing", reason=None)
    validate_lifecycle_transition("testing", "approved", reason=None)
    validate_lifecycle_transition("approved", "published", reason=None)
    validate_lifecycle_transition("technical_review", "draft", reason="needs work")
    with pytest.raises(KnowledgeTransitionError):
        validate_lifecycle_transition("published", "draft", reason="nope")
    with pytest.raises(KnowledgeTransitionError):
        validate_lifecycle_transition("technical_review", "draft", reason=None)
    with pytest.raises(KnowledgeTransitionError):
        validate_lifecycle_transition("draft", "published", reason=None)
    assert "published" in allowed_lifecycle_targets("approved")
    assert "authorize_execution" not in REVIEW_ACTIONS
    assert allowed_tools("documentation") == frozenset()
    assert DENIED_TOOLS.isdisjoint(allowed_tools("investigation"))
