"""Event matcher: groups MarketSnapshot objects across exchanges.

The matcher uses two passes:

1. **Fuzzy pass** — ``rapidfuzz.token_set_ratio`` for cheap pre-filtering.
2. **Semantic pass** — sentence-transformers cosine similarity to confirm
   true matches and recover paraphrases.

The semantic model is loaded lazily so a fresh install can still start up
without network access; if loading fails, the matcher transparently falls
back to fuzzy-only mode.
"""

from __future__ import annotations

import threading

import numpy as np
from loguru import logger
from rapidfuzz import fuzz, process

from ..config import Settings
from .models import MarketSnapshot, MatchedEvent
from .normalizer import clean_text

_model_lock = threading.Lock()
_model: object | None = None


def _load_model(name: str):  # type: ignore[no-untyped-def]
    global _model
    with _model_lock:
        if _model is not None:
            return _model
        try:
            from sentence_transformers import SentenceTransformer

            logger.info(f"Loading semantic model: {name}")
            _model = SentenceTransformer(name)
            logger.info("Semantic model ready")
        except Exception as exc:  # pragma: no cover - depends on env
            logger.warning(f"Semantic model unavailable, falling back to fuzzy-only: {exc}")
            _model = False  # sentinel for "tried and failed"
        return _model


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


class EventMatcher:
    """Cluster MarketSnapshot objects by question similarity."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._semantic_model = None

    def _ensure_model(self):  # type: ignore[no-untyped-def]
        if not self.settings.semantic_matching_enabled:
            return False
        if self._semantic_model is None:
            self._semantic_model = _load_model(self.settings.sentence_model)
        return self._semantic_model if self._semantic_model not in (None, False) else False

    def match(self, snapshots: list[MarketSnapshot]) -> list[MatchedEvent]:
        """Group snapshots into clusters; each MatchedEvent has >=2 exchanges."""
        if not snapshots:
            return []

        clusters: list[MatchedEvent] = []
        used: set[str] = set()

        # Precompute cleaned questions for rapidfuzz.
        questions = [clean_text(s.question) for s in snapshots]
        embeddings: np.ndarray | None = None

        model = self._ensure_model()
        if model:
            try:
                embeddings = np.asarray(
                    model.encode(questions, normalize_embeddings=True, show_progress_bar=False)
                )
            except Exception as exc:  # pragma: no cover
                logger.warning(f"Embedding failure, semantic pass disabled: {exc}")
                embeddings = None

        fuzzy_threshold = self.settings.match_fuzzy_threshold
        semantic_threshold = self.settings.match_semantic_threshold

        for i, snap in enumerate(snapshots):
            if snap.unique_id in used:
                continue
            cluster_members = [snap]
            used.add(snap.unique_id)
            cluster_score = 1.0

            # Fuzzy candidates from the remaining snapshots.
            remaining_indices = [
                j for j, s in enumerate(snapshots) if s.unique_id not in used
            ]
            remaining_questions = [questions[j] for j in remaining_indices]
            if not remaining_questions:
                if len({m.exchange for m in cluster_members}) >= 2:
                    clusters.append(MatchedEvent(snap.question, cluster_members, cluster_score))
                continue

            results = process.extract(
                questions[i],
                remaining_questions,
                scorer=fuzz.token_set_ratio,
                limit=10,
            )

            for _, score, local_idx in results:
                if score < fuzzy_threshold:
                    continue
                j = remaining_indices[local_idx]
                other = snapshots[j]
                if other.unique_id in used:
                    continue
                # Don't cluster two markets from the same exchange.
                if any(m.exchange == other.exchange for m in cluster_members):
                    continue

                # Semantic confirmation (if available).
                accept = True
                sim = score / 100.0
                if embeddings is not None:
                    sim = _cosine(embeddings[i], embeddings[j])
                    accept = sim >= semantic_threshold
                if accept:
                    cluster_members.append(other)
                    used.add(other.unique_id)
                    cluster_score = min(cluster_score, max(sim, score / 100.0))

            if len({m.exchange for m in cluster_members}) >= 2:
                clusters.append(
                    MatchedEvent(
                        canonical_question=cluster_members[0].question,
                        members=cluster_members,
                        score=cluster_score,
                    )
                )

        logger.debug(
            f"Matcher produced {len(clusters)} cross-exchange clusters "
            f"from {len(snapshots)} snapshots"
        )
        return clusters
