"""Reciprocal Rank Fusion: combine rankings by position, not by score.

Cosine similarity and BM25 are on unrelated scales, so only the ranks are used.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from uuid import UUID

from app.rag.vector_store import Hit

RRF_K = 60  # the usual constant; larger values flatten the gap between ranks


@dataclass(frozen=True)
class FusedHit(Hit):
    """``score`` is the RRF score; ``scores`` holds each retriever's own."""

    scores: Mapping[str, float] = field(default_factory=dict)


def reciprocal_rank_fusion(
    rankings: Mapping[str, Sequence[Hit]], *, k: int = RRF_K
) -> list[FusedHit]:
    """Merge rankings, one entry per chunk. Each ranking is best first.

    Ties go to the better single rank, then to the ranking listed first.
    """
    totals: dict[tuple[UUID, int], float] = {}
    scores: dict[tuple[UUID, int], dict[str, float]] = {}
    best: dict[tuple[UUID, int], tuple[int, int]] = {}
    for order, (name, hits) in enumerate(rankings.items()):
        rank = 0
        for hit in hits:
            key = (hit.document_id, hit.chunk_index)
            if name in scores.get(key, {}):
                continue  # a ranking counts each chunk once
            rank += 1
            totals[key] = totals.get(key, 0.0) + 1 / (k + rank)
            scores.setdefault(key, {})[name] = hit.score
            best[key] = min(best.get(key, (rank, order)), (rank, order))
    ordered = sorted(totals, key=lambda key: (-totals[key], best[key], str(key[0]), key[1]))
    return [FusedHit(key[0], key[1], totals[key], scores[key]) for key in ordered]
