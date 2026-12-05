"""Lab articles that share event and incident summaries. No database."""

from __future__ import annotations

from pathlib import Path

from itsm_api.knowledge_corpus.coincidence import SUMMARIES, iter_coincidence_articles

ROOT = Path(__file__).resolve().parents[2]


def test_coincidence_articles_use_each_seeded_summary_once() -> None:
    articles = iter_coincidence_articles()
    titles = [article["title"] for article in articles]
    display_ids = [article["display_id"] for article in articles]
    assert titles == list(SUMMARIES)
    assert len(titles) == len(set(titles)) == len(articles)
    assert len(set(display_ids)) == len(articles)
    assert display_ids[0] == "KB-COIN-0001"
    assert "Lab replica lag 12 seconds" in titles
    assert "Lab slice memory pressure" in titles
    assert "Execute" not in "\n".join(str(article) for article in articles)
    seed = (ROOT / "apps/api/src/itsm_api/devseed.py").read_text(encoding="utf-8")
    assert "iter_coincidence_articles" in seed
