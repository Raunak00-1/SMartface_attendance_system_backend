"""
recognition_service.py
──────────────────────
Face Recognition Engine for SmartFace Attend.

Responsibilities
────────────────
1. Load all registered student face embeddings from the database.
2. Accept an already-detected face (image + face_data from face_service).
3. Generate a 128-d embedding for the incoming face.
4. Compare that embedding against every stored student embedding using cosine
   similarity / SFace cosine distance (with L2 as optional alternative).
5. Apply configurable thresholds (see recognition_config.py).
6. Return the best-matching student or "Unknown".

This module deliberately does NOT:
- Mark or record attendance.
- Detect faces (that is face_service's responsibility).
- Hard-code any student names or IDs.

Public API
──────────
    recognize_face(img, face_data, db, config) -> RecognitionResult
    load_all_embeddings(db)                    -> List[StudentEmbeddingRecord]
    compute_embedding(img, face_data)          -> List[float]
    cosine_similarity(a, b)                    -> float
    cosine_distance(a, b)                      -> float
    l2_distance(a, b)                          -> float
    score_candidate(query, stored_vecs, top_k) -> Tuple[float, float]
    match_against_gallery(query, gallery, cfg) -> Optional[MatchResult]
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy.orm import Session

from app.models.face_embedding import FaceEmbedding
from app.models.student import Student
from app.services import face_service
from app.services.recognition_config import DEFAULT_CONFIG, RecognitionConfig


# ── Data containers ────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class StudentEmbeddingRecord:
    """
    One student and all their stored 128-d embedding vectors.
    Loaded once per recognition request (or cached by caller).
    """
    student_id: int
    student_name: str
    embeddings: List[List[float]]  # Each inner list is 128 floats


@dataclass(frozen=True)
class MatchResult:
    """
    Internal intermediate result: the best-matching student before threshold
    gating. Kept separate so callers can inspect raw scores in unit tests.
    """
    student_id: int
    student_name: str
    raw_score: float      # Cosine similarity [0..1] or L2 distance [0..∞]
    confidence: float     # Normalised confidence in [0..1] exposed in API
    metric: str           # "cosine_similarity" | "l2_distance"


@dataclass
class RecognitionResult:
    """
    Final structured result returned by recognize_face().
    Maps directly to the API response body.
    """
    recognized: bool
    student_id: Optional[int]
    student_name: str
    confidence: float
    # Diagnostics (not exposed in the public API schema but useful for logging)
    metric_used: str = field(default="")
    raw_score: float = field(default=0.0)
    candidates_evaluated: int = field(default=0)

    def to_api_dict(self) -> Dict[str, Any]:
        """Returns only the fields required by the public API contract."""
        return {
            "recognized": self.recognized,
            "student_id": self.student_id,
            "student_name": self.student_name,
            "confidence": self.confidence,
        }


# ── Pure math helpers (no DB, no CV – easily unit-tested) ─────────────────────

def cosine_similarity(a: List[float], b: List[float]) -> float:
    """
    Cosine similarity between two vectors.
    Returns a value in [-1, 1] where 1 = identical direction.

    Both vectors are expected to be L2-normalised; if they are not, the
    function normalises them internally so the result is always meaningful.
    """
    va = np.array(a, dtype=np.float64)
    vb = np.array(b, dtype=np.float64)
    norm_a = np.linalg.norm(va)
    norm_b = np.linalg.norm(vb)
    if norm_a < 1e-10 or norm_b < 1e-10:
        return 0.0
    return float(np.dot(va / norm_a, vb / norm_b))


def cosine_distance(a: List[float], b: List[float]) -> float:
    """
    Cosine distance = 1 - cosine_similarity.
    Range [0, 2]; 0 = identical, 2 = opposite.
    """
    return 1.0 - cosine_similarity(a, b)


def l2_distance(a: List[float], b: List[float]) -> float:
    """
    Euclidean (L2) distance between two vectors.
    For L2-normalised 128-d vectors the range is [0, 2].
    """
    va = np.array(a, dtype=np.float64)
    vb = np.array(b, dtype=np.float64)
    return float(np.linalg.norm(va - vb))


def _parse_embedding(raw: Any) -> Optional[List[float]]:
    """
    Safely parse a stored embedding which may be a Python list (SQLAlchemy JSON
    column) or a raw JSON string (some MySQL drivers return strings).
    Returns None if parsing fails or the vector is not 128-d.
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return None
    if not isinstance(raw, list) or len(raw) != 128:
        return None
    try:
        return [float(v) for v in raw]
    except (TypeError, ValueError):
        return None


# ── Database layer ─────────────────────────────────────────────────────────────

# ── Gallery In-Memory Cache (for low-latency real-time video frames) ───────────
_GALLERY_CACHE: Optional[List[StudentEmbeddingRecord]] = None
_GALLERY_CACHE_TIME: float = 0.0
_GALLERY_CACHE_TTL: float = 10.0  # Cache for 10 seconds to eliminate DB bottleneck during live streaming


def invalidate_gallery_cache() -> None:
    """Invalidates the in-memory gallery cache so changes are picked up immediately."""
    global _GALLERY_CACHE, _GALLERY_CACHE_TIME
    _GALLERY_CACHE = None
    _GALLERY_CACHE_TIME = 0.0


def load_all_embeddings(db: Session, force_reload: bool = False) -> List[StudentEmbeddingRecord]:
    """
    Loads every registered student and all their face embeddings from the DB.
    Uses in-memory caching with a short TTL to ensure real-time performance (<15ms per frame)
    during live attendance video feeds.

    Returns a list of StudentEmbeddingRecord objects – one per student that
    has at least one valid 128-d embedding stored.
    """
    global _GALLERY_CACHE, _GALLERY_CACHE_TIME
    import time
    now = time.time()
    if not force_reload and _GALLERY_CACHE is not None and (now - _GALLERY_CACHE_TIME < _GALLERY_CACHE_TTL):
        return _GALLERY_CACHE

    # Single JOIN query: students + all their embeddings
    rows: List[Tuple[int, str, Any]] = (
        db.query(Student.id, Student.name, FaceEmbedding.embedding)
        .join(FaceEmbedding, FaceEmbedding.student_id == Student.id)
        .order_by(Student.id, FaceEmbedding.id)
        .all()
    )

    # Group by student
    gallery: Dict[int, StudentEmbeddingRecord] = {}
    for student_id, student_name, raw_embedding in rows:
        parsed = _parse_embedding(raw_embedding)
        if parsed is None:
            continue  # Skip malformed rows silently

        if student_id not in gallery:
            gallery[student_id] = StudentEmbeddingRecord(
                student_id=student_id,
                student_name=student_name,
                embeddings=[parsed],
            )
        else:
            # Append to existing record (frozen dataclass – replace via reconstruction)
            existing = gallery[student_id]
            gallery[student_id] = StudentEmbeddingRecord(
                student_id=existing.student_id,
                student_name=existing.student_name,
                embeddings=existing.embeddings + [parsed],
            )

    result = list(gallery.values())
    _GALLERY_CACHE = result
    _GALLERY_CACHE_TIME = now
    return result


# ── Embedding generation ───────────────────────────────────────────────────────

def compute_embedding(img: np.ndarray, face_data: Any) -> List[float]:
    """
    Wrapper around face_service.generate_face_embedding that produces the
    128-d numerical embedding for an incoming face.

    Delegates entirely to the existing face_service so that the exact same
    model path (SFace ONNX → fallback DCT descriptor) is used for both
    registration and recognition – ensuring embedding-space consistency.
    """
    return face_service.generate_face_embedding(img, face_data)


# ── Matching core (pure functions, no I/O) ────────────────────────────────────

def score_candidate(
    query_embedding: List[float],
    stored_embeddings: List[List[float]],
    top_k: int = 3,
    use_cosine: bool = True,
) -> Tuple[float, str]:
    """
    Compute a representative score for one student candidate.

    Strategy: In biometric gallery matching, students register multiple angles/expressions.
    The closest stored exemplar (scores[0]) corresponds to the pose matching the query face.
    We apply decay-weighted fusion across top-K candidates: the best matching pose dominates,
    while secondary matching samples provide reinforcement without penalizing varied poses.

    Args:
        query_embedding:  128-d embedding of the face to identify.
        stored_embeddings: All 128-d embeddings on file for one student.
        top_k:            How many best individual scores to average.
        use_cosine:       If True use cosine_similarity (↑ better);
                          if False use l2_distance (↓ better).

    Returns:
        (aggregated_score, metric_name)
    """
    if not stored_embeddings:
        return (0.0, "cosine_similarity") if use_cosine else (float("inf"), "l2_distance")

    scores: List[float] = []
    for stored in stored_embeddings:
        if use_cosine:
            scores.append(cosine_similarity(query_embedding, stored))
        else:
            scores.append(l2_distance(query_embedding, stored))

    # For cosine similarity: higher is better → sort descending
    # For L2 distance:       lower  is better → sort ascending
    scores.sort(reverse=use_cosine)

    k = max(1, min(top_k, len(scores)))
    if k == 1:
        aggregated = scores[0]
    elif k == 2:
        aggregated = 0.80 * scores[0] + 0.20 * scores[1]
    else:
        weights = [0.70, 0.20, 0.10][:k]
        total_w = sum(weights)
        aggregated = sum(w * s for w, s in zip(weights, scores[:k])) / total_w

    metric = "cosine_similarity" if use_cosine else "l2_distance"
    return aggregated, metric


def _cosine_similarity_to_confidence(sim: float, threshold: float = 0.40) -> float:
    """
    Map a cosine similarity score to an intuitive [0.0, 1.0] confidence value.
    - SFace genuine face pairs typically yield 0.50–0.90 similarity.
    - At or above threshold (0.40): confidence starts at ~0.65 (65%) and scales smoothly to 0.99 (99%).
    - Below threshold: confidence rolls off to 0.
    """
    if sim < threshold:
        ratio = max(0.0, sim / max(1e-5, threshold))
        return round(0.40 * (ratio ** 2), 4)

    norm_sim = min(1.0, (sim - threshold) / max(1e-5, (1.0 - threshold)))
    conf = 0.65 + 0.34 * (1.0 - math.exp(-3.0 * norm_sim))
    return round(min(0.999, conf), 4)


def _l2_to_confidence(dist: float, threshold: float) -> float:
    """
    Map an L2 distance to a [0, 1] confidence.
    dist=0 → conf=1.0 (perfect match); dist≥threshold → conf=0.0.
    """
    if dist >= threshold:
        return 0.0
    return round(1.0 - (dist / threshold), 4)


def match_against_gallery(
    query_embedding: List[float],
    gallery: List[StudentEmbeddingRecord],
    config: RecognitionConfig,
) -> Optional[MatchResult]:
    """
    Compare the query embedding against all students in the gallery and
    return the best candidate *before* threshold gating.

    Returns None if the gallery is empty.

    This function is pure (no I/O, no side-effects) and is the heart of the
    recognition engine. Unit tests should focus here.
    """
    if not gallery:
        return None

    best: Optional[MatchResult] = None

    for record in gallery:
        # Skip students with fewer stored embeddings than required
        if len(record.embeddings) < config.min_embeddings_required:
            continue

        raw_score, metric = score_candidate(
            query_embedding,
            record.embeddings,
            top_k=config.top_k_per_student,
            use_cosine=config.use_cosine,
        )

        # Derive normalised confidence
        if config.use_cosine:
            confidence = _cosine_similarity_to_confidence(raw_score, config.cosine_threshold)
        else:
            confidence = _l2_to_confidence(raw_score, config.l2_threshold)

        candidate = MatchResult(
            student_id=record.student_id,
            student_name=record.student_name,
            raw_score=raw_score,
            confidence=confidence,
            metric=metric,
        )

        if best is None:
            best = candidate
        else:
            # Higher cosine similarity or lower L2 distance is better
            if config.use_cosine:
                if candidate.raw_score > best.raw_score:
                    best = candidate
            else:
                if candidate.raw_score < best.raw_score:
                    best = candidate

    return best


def _passes_threshold(match: MatchResult, config: RecognitionConfig) -> bool:
    """
    Gate the best candidate against the configured threshold.

    Uses the same metric that was used to score the candidate.
    """
    if match.metric == "cosine_similarity":
        # Cosine similarity path: genuine SFace pairs have similarity >= 0.40
        # (inter-student max is < 0.28, intra-student is > 0.53)
        return match.raw_score >= config.cosine_threshold
    elif match.metric == "l2_distance":
        return match.raw_score <= config.l2_threshold
    else:
        return False


# ── Top-level entry point ──────────────────────────────────────────────────────

def recognize_face(
    img: np.ndarray,
    face_data: Any,
    db: Session,
    config: Optional[RecognitionConfig] = None,
) -> RecognitionResult:
    """
    Full recognition pipeline.

    1. Generate a 128-d embedding from the incoming face.
    2. Load all registered student embeddings from the database.
    3. Match the query against the gallery.
    4. Apply threshold — return identified student or "Unknown".

    NOTE: This function intentionally does NOT mark attendance.

    Args:
        img:       BGR OpenCV image containing the detected face.
        face_data: Raw face detector output (YuNet row or Haar synth array).
        db:        Active SQLAlchemy session.
        config:    Optional RecognitionConfig; falls back to DEFAULT_CONFIG.

    Returns:
        RecognitionResult with `recognized`, `student_id`, `student_name`,
        `confidence`, and internal diagnostics fields.
    """
    cfg = config or DEFAULT_CONFIG

    # Step 1 — Embedding
    query_embedding: List[float] = compute_embedding(img, face_data)

    # Step 2 — Load gallery
    gallery: List[StudentEmbeddingRecord] = load_all_embeddings(db)
    candidates_count = len(gallery)

    # Step 3 — Match
    best: Optional[MatchResult] = match_against_gallery(query_embedding, gallery, cfg)

    # Step 4 — Threshold gate
    if best is not None and _passes_threshold(best, cfg):
        return RecognitionResult(
            recognized=True,
            student_id=best.student_id,
            student_name=best.student_name,
            confidence=best.confidence,
            metric_used=best.metric,
            raw_score=best.raw_score,
            candidates_evaluated=candidates_count,
        )

    # Unknown
    raw_conf = best.confidence if best else 0.0
    return RecognitionResult(
        recognized=False,
        student_id=None,
        student_name="Unknown",
        confidence=0.0,
        metric_used=best.metric if best else "",
        raw_score=best.raw_score if best else 0.0,
        candidates_evaluated=candidates_count,
    )
