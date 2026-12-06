from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query, Path, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.attendance import (
    AttendanceMarkRequest,
    AttendanceMarkResponse,
    AttendanceTodayResponse,
    StudentAttendanceHistoryResponse,
    AttendanceManualCreateRequest,
    AttendanceUpdateRequest,
    AttendanceRecordResponse,
)
from app.services import attendance_service

router = APIRouter(prefix="/api/attendance", tags=["Attendance Engine"])


@router.post(
    "/mark",
    response_model=AttendanceMarkResponse,
    summary="Mark attendance for a recognized student",
    description=(
        "Records attendance for a recognized student. Prevents duplicate attendance for the same "
        "student, subject, and date. Enforces recognition confidence threshold and rejects unknown faces.\n\n"
        "Returns 'Attendance marked successfully' if newly recorded, or 'Attendance already marked' "
        "if already recorded earlier today for the specified subject."
    ),
)
def mark_attendance_api(
    payload: AttendanceMarkRequest,
    db: Session = Depends(get_db),
):
    """
    Attendance Engine Mark API:
    - If image_base64 is provided: runs biometric recognition engine, validates face identity,
      and marks attendance if verified.
    - If student_id + confidence is provided: validates identity and threshold, then records
      or ignores based on today's attendance state.
    """
    if payload.image_base64:
        return attendance_service.mark_attendance_from_image(
            db=db,
            image_base64=payload.image_base64,
            subject_id=payload.subject_id,
            date_val=payload.date,
            time_val=payload.time,
            status_val=payload.status,
        )

    if payload.student_id is not None:
        return attendance_service.mark_attendance(
            db=db,
            student_id=payload.student_id,
            subject_id=payload.subject_id,
            confidence=payload.confidence,
            date_val=payload.date,
            time_val=payload.time,
            status_val=payload.status,
        )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Cannot mark attendance: Either student_id or image_base64 must be provided.",
    )


@router.get(
    "/today",
    response_model=AttendanceTodayResponse,
    summary="Get attendance records (today, single date, or date range)",
    description=(
        "Returns all attendance marked for today, a single date, or a custom date range (start_date to end_date), "
        "optionally filtered by subject, class, student, or status."
    ),
)
def get_today_attendance_api(
    subject_id: Optional[int] = Query(None, description="Optional subject ID filter"),
    class_id: Optional[int] = Query(None, description="Optional class ID filter"),
    student_id: Optional[int] = Query(None, description="Optional student ID filter"),
    status: Optional[str] = Query(None, description="Optional status filter ('Present', 'Absent', 'Late')"),
    all_dates: bool = Query(False, description="If True, do not restrict to today when date or date range is omitted"),
    target_date: Optional[date] = Query(None, alias="date", description="Optional single date filter (defaults to today if range not set)"),
    start_date: Optional[date] = Query(None, description="Optional start date for date range filter"),
    end_date: Optional[date] = Query(None, description="Optional end date for date range filter"),
    db: Session = Depends(get_db),
):
    return attendance_service.get_today_attendance(
        db=db,
        target_date=target_date,
        start_date=start_date,
        end_date=end_date,
        subject_id=subject_id,
        class_id=class_id,
        student_id=student_id,
        status_filter=status,
        all_dates=all_dates,
    )


@router.get(
    "/student/{student_id}",
    response_model=StudentAttendanceHistoryResponse,
    summary="Get attendance history for a specific student",
    description="Returns complete attendance history and statistics for a single student.",
)
def get_student_attendance_api(
    student_id: int = Path(..., description="ID of the student"),
    subject_id: Optional[int] = Query(None, description="Optional subject ID filter"),
    start_date: Optional[date] = Query(None, description="Filter attendance on or after this date"),
    end_date: Optional[date] = Query(None, description="Filter attendance on or before this date"),
    limit: int = Query(100, ge=1, le=500, description="Max records to return"),
    db: Session = Depends(get_db),
):
    return attendance_service.get_student_attendance(
        db=db,
        student_id=student_id,
        subject_id=subject_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )


@router.post(
    "/manual",
    response_model=AttendanceRecordResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Manually add attendance record",
    description="Manually logs an attendance record for a student with duplicate verification.",
)
def create_manual_attendance_api(
    payload: AttendanceManualCreateRequest,
    db: Session = Depends(get_db),
):
    return attendance_service.create_manual_attendance(
        db=db,
        student_id=payload.student_id,
        subject_id=payload.subject_id,
        date_val=payload.date,
        time_val=payload.time,
        status_val=payload.status,
        confidence=payload.confidence,
    )


@router.put(
    "/{record_id}",
    response_model=AttendanceRecordResponse,
    summary="Update an attendance record",
    description="Updates status (Present/Absent/Late), date, time, or subject of an existing attendance record.",
)
def update_attendance_api(
    record_id: int = Path(..., description="ID of the attendance record to update"),
    payload: AttendanceUpdateRequest = ...,
    db: Session = Depends(get_db),
):
    return attendance_service.update_attendance_record(
        db=db,
        record_id=record_id,
        status_val=payload.status,
        date_val=payload.date,
        time_val=payload.time,
        subject_id=payload.subject_id,
    )


@router.delete(
    "/{record_id}",
    summary="Delete an attendance record",
    description="Permanently deletes an attendance record by ID.",
)
def delete_attendance_api(
    record_id: int = Path(..., description="ID of the attendance record to delete"),
    db: Session = Depends(get_db),
):
    return attendance_service.delete_attendance_record(
        db=db,
        record_id=record_id,
    )

