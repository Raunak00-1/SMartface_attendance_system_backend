import time
from typing import Dict, Any, List
from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.schemas.face import (
    FaceDetectRequest,
    FaceDetectResponse,
    FaceRegisterRequest,
    FaceRegisterResponse,
    FaceStatusResponse,
    FaceRecognizeRequest,
    FaceRecognizeResponse,
    RecognitionConfigResponse,
    FaceRecognizeBatchRequest,
    FaceRecognizeBatchResponse,
    FaceRecognitionItem,
    FaceBoundingBox,
)
from app.services import face_service
from app.services import recognition_service
from app.services.recognition_config import DEFAULT_CONFIG

router = APIRouter(prefix="/api/face", tags=["Face Recognition"])

@router.post(
    "/detect",
    response_model=FaceDetectResponse,
    summary="Validate live webcam frame",
    description="Detects faces in a frame, returns face count, bounding box, and checks if exactly one face is present."
)
def detect_face(payload: FaceDetectRequest):
    img = face_service.decode_base64_image(payload.image_base64)
    return face_service.validate_frame(img)

@router.post(
    "/register/{student_id}",
    response_model=FaceRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register student face biometric samples",
    description="Validates multi-angle face samples, generates numerical embeddings, and stores them in MySQL for the student."
)
def register_face(
    student_id: int,
    payload: FaceRegisterRequest,
    db: Session = Depends(get_db)
):
    return face_service.register_student_face_samples(
        db=db,
        student_id=student_id,
        samples=payload.samples,
        replace_existing=payload.replace_existing
    )

@router.get(
    "/status/{student_id}",
    response_model=FaceStatusResponse,
    summary="Get face registration status",
    description="Returns whether the student has registered face embeddings and the total count of stored samples."
)
def get_face_status(
    student_id: int,
    db: Session = Depends(get_db)
):
    return face_service.get_student_face_status(db, student_id)

@router.delete(
    "/{student_id}",
    summary="Delete registered face embeddings",
    description="Deletes all face embeddings for the given student, allowing re-registration."
)
def delete_face(
    student_id: int,
    db: Session = Depends(get_db)
):
    return face_service.delete_student_faces(db, student_id)


# ── Recognition endpoint ──────────────────────────────────────────────────────

@router.post(
    "/recognize",
    response_model=FaceRecognizeResponse,
    summary="Identify a face against registered students",
    description=(
        "Accepts a single base64-encoded image frame, detects the face, generates "
        "its 128-d embedding, and compares it against all registered student embeddings. "
        "Returns the best matching student when the similarity exceeds the configured "
        "threshold, or 'Unknown' otherwise.\n\n"
        "**Does NOT mark attendance.** This endpoint is solely for identification."
    ),
)
def recognize_face(
    payload: FaceRecognizeRequest,
    db: Session = Depends(get_db),
):
    """
    Recognition pipeline:
    1. Decode the base64 image.
    2. Detect faces (must be exactly one).
    3. Generate face embedding.
    4. Match against the registered gallery.
    5. Return best match or Unknown.
    """
    # Step 1 – decode
    img = face_service.decode_base64_image(payload.image_base64)

    # Step 2 – detect face (enforce single-face constraint)
    face_count, face_data, bbox = face_service.detect_faces_in_image(img)

    if face_count == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No face detected in the submitted frame. Please ensure the subject is visible and well-lit.",
        )
    if face_count > 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Multiple faces detected ({face_count}). Submit a frame with exactly one face for reliable identification.",
        )

    # Steps 3–5 – recognition engine
    result = recognition_service.recognize_face(
        img=img,
        face_data=face_data,
        db=db,
    )

    return FaceRecognizeResponse(
        recognized=result.recognized,
        student_id=result.student_id,
        student_name=result.student_name,
        confidence=result.confidence,
    )


@router.get(
    "/recognition-config",
    response_model=RecognitionConfigResponse,
    summary="Inspect active recognition thresholds",
    description=(
        "Returns the currently active recognition threshold configuration. "
        "Values are read from environment variables at startup "
        "(RECOGNITION_COSINE_THRESHOLD, RECOGNITION_L2_THRESHOLD, etc.)."
    ),
)
def get_recognition_config():
    """Returns the active thresholds used by the recognition engine."""
    return RecognitionConfigResponse(**DEFAULT_CONFIG.as_dict())


# ── Multi-face detect (for live camera overlay) ────────────────────────────────

@router.post(
    "/detect-all",
    summary="Detect ALL faces in a frame",
    description=(
        "Detects every face in the submitted frame and returns bounding boxes for all of them. "
        "Used by the live camera page to draw overlays without recognition. "
        "Cheaper than recognize-batch when you only need positions."
    ),
)
def detect_all_faces(payload: FaceDetectRequest):
    """
    Returns a list of all bounding boxes detected in the frame,
    plus a count. Does NOT perform recognition.
    """
    import numpy as np

    img = face_service.decode_base64_image(payload.image_base64)
    h, w = img.shape[:2]

    yunet = face_service._get_yunet(w, h)
    boxes = []

    if yunet is not None:
        try:
            _, faces = yunet.detect(img)
            if faces is not None and len(faces) > 0:
                for i, face in enumerate(faces):
                    boxes.append({
                        "face_index": i,
                        "x": int(max(0, face[0])),
                        "y": int(max(0, face[1])),
                        "w": int(face[2]),
                        "h": int(face[3]),
                        "score": float(face[14]) if len(face) > 14 else 1.0,
                    })
        except Exception:
            pass

    if not boxes:
        cascade = face_service._get_haar_cascade()
        if cascade is not None:
            import cv2
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            gray = cv2.equalizeHist(gray)
            haar_faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
            for i, (x, y, fw, fh) in enumerate(haar_faces):
                boxes.append({"face_index": i, "x": int(x), "y": int(y), "w": int(fw), "h": int(fh), "score": 0.95})

    return {"face_count": len(boxes), "faces": boxes}


# ── Batch recognition (multi-face, single HTTP round-trip) ─────────────────────

@router.post(
    "/recognize-batch",
    response_model=FaceRecognizeBatchResponse,
    summary="Recognize multiple faces in one request",
    description=(
        "Accepts a list of pre-cropped face images (one per detected face) and runs the "
        "recognition engine against each. Returns an identification result per face. "
        "Designed for the live camera page where multiple students may be in frame.\n\n"
        "**Does NOT mark attendance.** Identification only."
    ),
)
def recognize_batch(
    payload: FaceRecognizeBatchRequest,
    db: Session = Depends(get_db),
):
    """
    Batch recognition pipeline:
    1. Pre-load the full student gallery once (shared across all faces in this request).
    2. For each face crop: decode → generate embedding → match against gallery.
    3. Return per-face results plus aggregate stats.
    """
    t_start = time.perf_counter()

    # Load gallery ONCE for all faces – the most expensive operation
    gallery = recognition_service.load_all_embeddings(db)

    results: List[FaceRecognitionItem] = []
    recognized_count = 0

    for item in payload.faces:
        try:
            img = face_service.decode_base64_image(item.image_base64)

            # Extract accurate face landmarks from the image or face crop
            face_count, detected_face, _ = face_service.detect_faces_in_image(img)
            face_data = detected_face if face_count > 0 else None

            query_embedding = recognition_service.compute_embedding(img, face_data)
            cfg = DEFAULT_CONFIG
            best = recognition_service.match_against_gallery(query_embedding, gallery, cfg)

            from app.services.recognition_service import _passes_threshold, _cosine_similarity_to_confidence
            if best is not None and _passes_threshold(best, cfg):
                results.append(FaceRecognitionItem(
                    face_index=item.face_index,
                    bbox=item.bbox,
                    recognized=True,
                    student_id=best.student_id,
                    student_name=best.student_name,
                    confidence=best.confidence,
                ))
                recognized_count += 1
            else:
                results.append(FaceRecognitionItem(
                    face_index=item.face_index,
                    bbox=item.bbox,
                    recognized=False,
                    student_id=None,
                    student_name="Unknown",
                    confidence=0.0,
                ))
        except Exception as exc:
            # Never crash the whole batch due to one bad crop
            results.append(FaceRecognitionItem(
                face_index=item.face_index,
                bbox=item.bbox,
                recognized=False,
                student_id=None,
                student_name="Unknown",
                confidence=0.0,
            ))

    elapsed_ms = (time.perf_counter() - t_start) * 1000

    return FaceRecognizeBatchResponse(
        results=results,
        total_faces=len(results),
        recognized_count=recognized_count,
        frame_processed_ms=round(elapsed_ms, 1),
    )


