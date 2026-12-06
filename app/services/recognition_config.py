"""
recognition_config.py
─────────────────────
Centralised, environment-aware configuration for the face recognition engine.

All threshold values can be overridden via environment variables so that
production deployments can tune precision / recall without touching code.

Environment variables (all optional, defaults are shown):
  RECOGNITION_COSINE_THRESHOLD      float  0.40  (SFace cosine distance, lower = stricter)
  RECOGNITION_L2_THRESHOLD          float  1.10  (SFace L2 distance,     lower = stricter)
  RECOGNITION_FALLBACK_THRESHOLD    float  0.82  (Fallback cosine similarity, higher = stricter)
  RECOGNITION_USE_COSINE            bool   true  (prefer cosine over L2)
  RECOGNITION_MIN_EMBEDDINGS        int    1     (minimum stored samples needed to try matching)
  RECOGNITION_TOP_K                 int    3     (top-K nearest neighbours to consider)
"""

import os


def _get_float(key: str, default: float) -> float:
    try:
        return float(os.environ.get(key, default))
    except (ValueError, TypeError):
        return default


def _get_int(key: str, default: int) -> int:
    try:
        return int(os.environ.get(key, default))
    except (ValueError, TypeError):
        return default


def _get_bool(key: str, default: bool) -> bool:
    raw = os.environ.get(key, "")
    if not raw:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


class RecognitionConfig:
    """
    Immutable snapshot of recognition thresholds read from environment at import time.

    Create a fresh instance any time you need to react to runtime env changes:
        cfg = RecognitionConfig()
    """

    def __init__(self) -> None:
        # ── SFace thresholds (used when the SFace ONNX model is available) ────────
        # Cosine distance: 0.0 = identical, 2.0 = opposite; typical cut-off 0.35–0.45
        self.cosine_threshold: float = _get_float("RECOGNITION_COSINE_THRESHOLD", 0.40)

        # L2 (Euclidean) distance on L2-normalised embeddings; typical cut-off 0.90–1.20
        self.l2_threshold: float = _get_float("RECOGNITION_L2_THRESHOLD", 1.10)

        # ── Fallback threshold (used when SFace unavailable, cosine similarity score) ─
        # Cosine similarity: 1.0 = identical, 0.0 = orthogonal; typical cut-off 0.70–0.85
        self.fallback_cosine_similarity_threshold: float = _get_float(
            "RECOGNITION_FALLBACK_THRESHOLD", 0.70
        )

        # ── Algorithm preference ──────────────────────────────────────────────────
        self.use_cosine: bool = _get_bool("RECOGNITION_USE_COSINE", True)

        # ── Operational guard-rails ───────────────────────────────────────────────
        # Refuse to recognise against a student with fewer stored samples than this
        self.min_embeddings_required: int = _get_int("RECOGNITION_MIN_EMBEDDINGS", 1)

        # Aggregate scores over the best-K stored embeddings per student
        self.top_k_per_student: int = _get_int("RECOGNITION_TOP_K", 3)

    # ── Convenience helpers ───────────────────────────────────────────────────────

    def is_match_cosine_similarity(self, similarity: float) -> bool:
        """True when cosine similarity meets or exceeds acceptance threshold."""
        return similarity >= self.cosine_threshold

    def is_match_sface_cosine(self, distance: float) -> bool:
        """True when SFace cosine distance is within the acceptance band."""
        return distance <= self.cosine_threshold

    def is_match_sface_l2(self, distance: float) -> bool:
        """True when SFace L2 distance is within the acceptance band."""
        return distance <= self.l2_threshold

    def is_match_fallback(self, similarity: float) -> bool:
        """True when fallback cosine similarity meets the acceptance threshold."""
        return similarity >= self.fallback_cosine_similarity_threshold

    def as_dict(self) -> dict:
        return {
            "cosine_threshold": self.cosine_threshold,
            "l2_threshold": self.l2_threshold,
            "fallback_cosine_similarity_threshold": self.fallback_cosine_similarity_threshold,
            "use_cosine": self.use_cosine,
            "min_embeddings_required": self.min_embeddings_required,
            "top_k_per_student": self.top_k_per_student,
        }


# Module-level default instance (can be replaced in tests via dependency injection)
DEFAULT_CONFIG = RecognitionConfig()
