from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class FaceDetectRequest(BaseModel):
    image_base64: str = Field(..., description="Base64 encoded image frame (JPEG or PNG, with or without data URI prefix)")

class FaceBoundingBox(BaseModel):
    x: int
    y: int
    w: int
    h: int

class FaceDetectResponse(BaseModel):
    face_detected: bool
    face_count: int
    message: str
    bounding_box: Optional[FaceBoundingBox] = None

class FaceSample(BaseModel):
    image_base64: str = Field(..., description="Base64 encoded face image")
    angle_label: Optional[str] = Field(None, description="Optional angle description, e.g. center, left, right, up, smile")

class FaceRegisterRequest(BaseModel):
    samples: List[FaceSample] = Field(..., min_length=1, max_length=10, description="List of captured face image samples")
    replace_existing: bool = Field(True, description="Whether to replace prior embeddings or append to them")

class FaceRegisterResponse(BaseModel):
    student_id: int
    student_name: str
    embeddings_created: int
    total_embeddings: int
    status: str
    message: str

class FaceStatusResponse(BaseModel):
    student_id: int
    student_name: str
    is_registered: bool
    embedding_count: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ── Recognition schemas ────────────────────────────────────────────────────────

class FaceRecognizeRequest(BaseModel):
    """
    Request body for the POST /api/face/recognize endpoint.
    Accepts a single base64-encoded image frame that must already contain
    exactly one face.
    """
    image_base64: str = Field(
        ...,
        description=(
            "Base64-encoded image frame (JPEG or PNG, with or without data URI prefix). "
            "The frame must contain exactly one face for a recognition attempt to proceed."
        )
    )


class FaceRecognizeResponse(BaseModel):
    """
    Response body for the POST /api/face/recognize endpoint.

    When recognized=True:
        student_id   – the matched student's database ID
        student_name – the matched student's full name
        confidence   – a normalised [0.0, 1.0] similarity score

    When recognized=False:
        student_id   – null
        student_name – "Unknown"
        confidence   – 0.0
    """
    recognized: bool = Field(..., description="True if a registered student was identified above the confidence threshold.")
    student_id: Optional[int] = Field(None, description="Database ID of the matched student, or null if unrecognised.")
    student_name: str = Field(..., description="Full name of the matched student, or 'Unknown'.")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Normalised match confidence in [0.0, 1.0].")


class RecognitionConfigResponse(BaseModel):
    """
    Exposes the active recognition thresholds for inspection (GET /api/face/recognition-config).
    Useful for frontend calibration UIs or debugging.
    """
    cosine_threshold: float
    l2_threshold: float
    fallback_cosine_similarity_threshold: float
    use_cosine: bool
    min_embeddings_required: int
    top_k_per_student: int


# ── Batch recognition schemas (multi-face per frame) ──────────────────────────

class FaceRegionItem(BaseModel):
    """
    One detected face region inside a larger frame.
    face_index: ordinal of this face in the original frame (0-based).
    image_base64: tightly-cropped BGR image of just this face, base64-encoded.
    bbox: bounding box inside the original full frame (for overlay drawing).
    """
    face_index: int = Field(..., ge=0, description="0-based index of this face in the original frame.")
    image_base64: str = Field(..., description="Base64-encoded cropped face image (JPEG/PNG).")
    bbox: FaceBoundingBox = Field(..., description="Bounding box of this face in the original full-frame.")


class FaceRecognizeBatchRequest(BaseModel):
    """
    Request body for POST /api/face/recognize-batch.
    Send all detected faces from a single camera frame in one HTTP call
    to minimise round-trips during live video processing.
    """
    faces: List[FaceRegionItem] = Field(
        ...,
        min_length=1,
        max_length=20,
        description="List of detected face crops from the current camera frame."
    )


class FaceRecognitionItem(BaseModel):
    """Recognition result for a single face in a batch."""
    face_index: int
    bbox: FaceBoundingBox
    recognized: bool
    student_id: Optional[int]
    student_name: str
    confidence: float = Field(..., ge=0.0, le=1.0)


class FaceRecognizeBatchResponse(BaseModel):
    """Response for POST /api/face/recognize-batch."""
    results: List[FaceRecognitionItem]
    total_faces: int
    recognized_count: int
    frame_processed_ms: Optional[float] = None
