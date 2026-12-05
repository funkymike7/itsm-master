from __future__ import annotations

import pytest

from itsm_api.knowledge_corpus.windows import (
    WINDOWS_ISSUE_COUNT,
    WINDOWS_PLATFORM,
    WINDOWS_VERSION,
    iter_windows_articles,
    windows_display_id,
)


@pytest.mark.unit
def test_windows_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_windows_articles()
    assert WINDOWS_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-WIN-0001"
    assert display_ids[-1] == windows_display_id(200)
    assert display_ids[-1] == "KB-WIN-0200"
    for row in articles:
        assert row["platform"] == WINDOWS_PLATFORM
        assert row["version"] == WINDOWS_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "No WinRM, JEA, or live host" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open WinRM" not in row["proposed_resolution"]
