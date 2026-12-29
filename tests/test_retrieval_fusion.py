from __future__ import annotations

from app.services.corpus import CorpusDocument
from app.services.retrieval import RetrievalHit
from app.services.retrieval_fusion import fuse_ranked_hits


def hit(name: str) -> RetrievalHit:
    document = CorpusDocument(name, "", "", "https://example.com", "public_summary", "", name,
                              None, None, None, None, None, "test", "source_chunk")
    return RetrievalHit(document, 0.5, 0.5, 0.0, ())


def test_fixed_rank_fusion_deduplicates_and_favors_baseline_tie() -> None:
    first, second, third = hit("first"), hit("second"), hit("third")
    result = fuse_ranked_hits([first, second], [second, third])
    assert [item.document.document_id for item in result] == ["first", "second", "third"]
    assert result[0].score == 0.7
    assert result[1].score == 0.65


def test_fixed_rank_fusion_validates_top_k() -> None:
    try:
        fuse_ranked_hits([], [], top_k=0)
    except ValueError as exc:
        assert "top_k" in str(exc)
    else:
        raise AssertionError("nonpositive top_k accepted")
