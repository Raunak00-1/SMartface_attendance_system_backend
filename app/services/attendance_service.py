"""
attendance_service.py
─────────────────────
Attendance Engine for SmartFace Attend.

Core Responsibilities:
1. Mark attendance automatically for successfully recognized students.
2. Prevent duplicate attendance for the same student, subject, and date.
3. Validate backend business rules:
   - Do NOT mark unknown faces (unrecognized face or unregistered student).
   - Do NOT mark attendance below the recognition confidence threshold.
   - Enforce database constraint uq_student_subject_date and backend pre-validation.
4. Provide queries:
   - Today's attendance by subject / class.
   - Per-student attendance history and statistics.
"""

from __future__ import annotations

import os
from datetime import date, time, datetime
from typing import Optional, List, Dict, Any

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.student import Student
from app.models.subject import Subject
from app.models.attendance import Attendance
from app.schemas.attendance import (
    AttendanceRecordResponse,
    AttendanceMarkResponse,
    AttendanceTodayResponse,
    StudentAttendanceHistoryResponse,
)
from app.services import face_service, recognition_service
from app.services.recognition_config import DEFAULT_CONFIG


def get_attendance_confidence_threshold() -> float:
    """
    Returns the minimum recognition confidence required to mark attendance.
    Can be configured via ATTENDANCE_CONFIDENCE_THRESHOLD (defaults to 0.60).
    """
    try:
        return float(os.environ.get("ATTENDANCE_CONFIDENCE_THRESHOLD", "0.60"))
    except (ValueError, TypeError):
        return 0.60


def format_attendance_record(
    record: Attendance,
    student: Optional[Student] = None,
    subject: Optional[Subject] = None,
) -> AttendanceRecordResponse:
    """
    Formats an Attendance ORM instance into an AttendanceRecordResponse,
    resolving student and subject relation attributes.
    """
    # Prefer passed objects; fallback to ORM relationships
    stu = student or getattr(record, "student", None)
    sub = subject or getattr(record, "subject", None)

    return AttendanceRecordResponse(
        id=record.id,
        student_id=record.student_id,
        student_name=stu.name if stu else None,
        student_code=stu.student_code if stu else None,
        roll_number=stu.roll_number if stu else None,
        class_name=stu.class_name if stu else None,
        branch=stu.branch if stu else None,
        subject_id=record.subject_id,
        subject_name=sub.subject_name if sub else None,
        subject_code=sub.subject_code if sub else None,
        date=record.date,
        time=record.time,
        status=record.status,
        confidence=record.confidence,
        created_at=record.created_at,
    )


def mark_attendance(
    db: Session,
    student_id: Optional[int],
    subject_id: int,
    confidence: Optional[float],
    date_val: Optional[date] = None,
    time_val: Optional[time] = None,
    status_val: Optional[str] = "Present",
) -> AttendanceMarkResponse:
    """
    Marks attendance for a recognized student.

    Backend Workflow:
    1. Validate student_id (Must be recognized and exist in DB).
    2. Validate recognition threshold (Confidence must meet threshold).
    3. Validate subject_id (Must exist in DB).
    4. Check today's attendance for (student_id, subject_id, date).
       - If ALREADY MARKED:
         Returns status="already_marked", message="Attendance already marked", already_marked=True.
       - If NOT MARKED:
         Inserts new attendance record, commits with race-condition / IntegrityError catch.
         Returns status="success", message="Attendance marked successfully", already_marked=False.
    """
    # ── Rule 1: Do not mark unknown faces ──────────────────────────────────────
    if student_id is None or student_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot mark attendance: Unknown or unrecognized student face.",
        )

    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cannot mark attendance: Student with ID {student_id} not found.",
        )

    # ── Rule 2: Do not mark attendance below recognition threshold ─────────────
    min_threshold = get_attendance_confidence_threshold()
    if confidence is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot mark attendance: Recognition confidence score is required.",
        )

    if confidence < min_threshold:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot mark attendance: Recognition confidence ({confidence:.2f}) "
                f"is below the required threshold ({min_threshold:.2f})."
            ),
        )

    # ── Rule 3: Validate subject exists ────────────────────────────────────────
    subject = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subject:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cannot mark attendance: Subject with ID {subject_id} not found.",
        )

    # ── Resolve date, time, status ─────────────────────────────────────────────
    attendance_date = date_val or date.today()
    attendance_time = time_val or datetime.now().time().replace(microsecond=0)
    attendance_status = (status_val or "Present").strip()

    # ── Rule 4: Prevent duplicate attendance (Backend Validation Pre-check) ────
    existing = db.query(Attendance).filter(
        Attendance.student_id == student_id,
        Attendance.subject_id == subject_id,
        Attendance.date == attendance_date,
    ).first()

    if existing:
        return AttendanceMarkResponse(
            status="already_marked",
            message="Attendance already marked",
            already_marked=True,
            attendance=format_attendance_record(existing, student=student, subject=subject),
        )

    # ── Rule 5: Mark Present & Save (with DB Constraint & Concurrency Guard) ───
    new_attendance = Attendance(
        student_id=student_id,
        subject_id=subject_id,
        date=attendance_date,
        time=attendance_time,
        status=attendance_status,
        confidence=round(float(confidence), 4),
    )

    try:
        db.add(new_attendance)
        db.commit()
        db.refresh(new_attendance)

        return AttendanceMarkResponse(
            status="success",
            message="Attendance marked successfully",
            already_marked=False,
            attendance=format_attendance_record(new_attendance, student=student, subject=subject),
        )
    except IntegrityError:
        # Gracefully handle concurrent requests that raced past the pre-check
        db.rollback()
        existing = db.query(Attendance).filter(
            Attendance.student_id == student_id,
            Attendance.subject_id == subject_id,
            Attendance.date == attendance_date,
        ).first()

        return AttendanceMarkResponse(
            status="already_marked",
            message="Attendance already marked",
            already_marked=True,
            attendance=format_attendance_record(existing, student=student, subject=subject),
        )


def mark_attendance_from_image(
    db: Session,
    image_base64: str,
    subject_id: int,
    date_val: Optional[date] = None,
    time_val: Optional[time] = None,
    status_val: Optional[str] = "Present",
) -> AttendanceMarkResponse:
    """
    End-to-end pipeline:
    1. Decodes raw webcam frame.
    2. Validates single face presence.
    3. Runs recognition engine against registered gallery.
    4. Enforces threshold and non-unknown face check.
    5. Marks or ignores attendance based on duplicate check.
    """
    # Decode image
    img = face_service.decode_base64_image(image_base64)

    # Detect face (enforce single-face constraint)
    face_count, face_data, bbox = face_service.detect_faces_in_image(img)
    if face_count == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No face detected in submitted frame. Subject must be visible.",
        )
    if face_count > 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Multiple faces detected ({face_count}). Frame must contain exactly one face.",
        )

    # Run recognition engine
    rec_result = recognition_service.recognize_face(img=img, face_data=face_data, db=db)

    # Validate recognized
    if not rec_result.recognized or rec_result.student_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown face: Face could not be identified against registered students. Attendance not marked.",
        )

    # Delegate to core mark_attendance
    return mark_attendance(
        db=db,
        student_id=rec_result.student_id,
        subject_id=subject_id,
        confidence=rec_result.confidence,
        date_val=date_val,
        time_val=time_val,
        status_val=status_val,
    )


def get_today_attendance(
    db: Session,
    target_date: Optional[date] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    subject_id: Optional[int] = None,
    class_id: Optional[int] = None,
    student_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    all_dates: bool = False,
) -> AttendanceTodayResponse:
    """
    Fetches attendance records for today, a specific date, a custom date range (start_date to end_date),
    or across all dates (all_dates=True), optionally filtered by subject, class, student, or status.
    """
    query = db.query(Attendance)
    attendance_date = None

    if all_dates:
        # Retrieve across all historical dates
        pass
    elif start_date is not None or end_date is not None:
        if start_date is not None and end_date is not None:
            query = query.filter(Attendance.date >= start_date, Attendance.date <= end_date)
        elif start_date is not None:
            query = query.filter(Attendance.date >= start_date)
        elif end_date is not None:
            query = query.filter(Attendance.date <= end_date)
    elif target_date is not None:
        attendance_date = target_date
        query = query.filter(Attendance.date == target_date)
    else:
        attendance_date = date.today()
        query = query.filter(Attendance.date == attendance_date)

    if subject_id is not None:
        query = query.filter(Attendance.subject_id == subject_id)

    if class_id is not None:
        query = query.join(Subject, Attendance.subject_id == Subject.id).filter(Subject.class_id == class_id)

    if student_id is not None:
        query = query.filter(Attendance.student_id == student_id)

    if status_filter and status_filter.strip():
        clean_status = status_filter.strip().lower()
        if clean_status != "all":
            query = query.filter(func.lower(Attendance.status) == clean_status)

    query = query.order_by(Attendance.date.desc(), Attendance.time.desc(), Attendance.id.desc())
    records = query.all()

    # Preload students and subjects to avoid N+1 queries
    formatted_records = [
        format_attendance_record(r) for r in records
    ]

    total_records = len(formatted_records)
    present_count = sum(1 for r in formatted_records if r.status.lower() == "present")
    absent_count = sum(1 for r in formatted_records if r.status.lower() == "absent")
    late_count = sum(1 for r in formatted_records if r.status.lower() == "late")
    attendance_percentage = round(((present_count + late_count) / total_records * 100), 1) if total_records > 0 else 0.0

    subject_name = None
    if subject_id:
        subj = db.query(Subject).filter(Subject.id == subject_id).first()
        if subj:
            subject_name = subj.subject_name

    return AttendanceTodayResponse(
        date=attendance_date,
        start_date=start_date,
        end_date=end_date,
        total_records=total_records,
        present_count=present_count,
        absent_count=absent_count,
        late_count=late_count,
        attendance_percentage=attendance_percentage,
        subject_id=subject_id,
        subject_name=subject_name,
        records=formatted_records,
    )


def get_student_attendance(
    db: Session,
    student_id: int,
    subject_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = 100,
) -> StudentAttendanceHistoryResponse:
    """
    Fetches attendance history and stats for an individual student.
    """
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student with ID {student_id} not found.",
        )

    query = db.query(Attendance).filter(Attendance.student_id == student_id)

    if subject_id is not None:
        query = query.filter(Attendance.subject_id == subject_id)

    if start_date is not None:
        query = query.filter(Attendance.date >= start_date)

    if end_date is not None:
        query = query.filter(Attendance.date <= end_date)

    query = query.order_by(Attendance.date.desc(), Attendance.time.desc()).limit(limit)
    records = query.all()

    formatted_records = [
        format_attendance_record(r, student=student) for r in records
    ]

    total_records = len(formatted_records)
    present_count = sum(1 for r in formatted_records if r.status.lower() == "present")
    absent_count = sum(1 for r in formatted_records if r.status.lower() == "absent")
    late_count = sum(1 for r in formatted_records if r.status.lower() == "late")
    attendance_percentage = round(((present_count + late_count) / total_records * 100), 1) if total_records > 0 else 0.0

    return StudentAttendanceHistoryResponse(
        student_id=student.id,
        student_name=student.name,
        student_code=student.student_code,
        roll_number=student.roll_number,
        class_name=student.class_name,
        branch=student.branch,
        total_records=total_records,
        present_count=present_count,
        absent_count=absent_count,
        late_count=late_count,
        attendance_percentage=attendance_percentage,
        records=formatted_records,
    )


def create_manual_attendance(
    db: Session,
    student_id: int,
    subject_id: int,
    date_val: date,
    time_val: Optional[time] = None,
    status_val: str = "Present",
    confidence: Optional[float] = None,
) -> AttendanceRecordResponse:
    """
    Manually creates an attendance record for a student on a specific date and subject.
    Enforces student and subject existence, and prevents duplicate records for (student, subject, date).
    """
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cannot add attendance: Student with ID {student_id} not found.",
        )

    subject = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subject:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cannot add attendance: Subject with ID {subject_id} not found.",
        )

    # Duplicate verification
    existing = db.query(Attendance).filter(
        Attendance.student_id == student_id,
        Attendance.subject_id == subject_id,
        Attendance.date == date_val,
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Duplicate attendance: Attendance record already exists for {student.name} "
                f"({student.roll_number}) on {date_val.strftime('%Y-%m-%d')} for {subject.subject_name}."
            ),
        )

    attendance_time = time_val or datetime.now().time().replace(microsecond=0)
    attendance_status = (status_val or "Present").strip().capitalize()
    if attendance_status not in ["Present", "Absent", "Late"]:
        attendance_status = status_val.strip()

    record = Attendance(
        student_id=student_id,
        subject_id=subject_id,
        date=date_val,
        time=attendance_time,
        status=attendance_status,
        confidence=round(float(confidence), 4) if confidence is not None else None,
    )

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
        return format_attendance_record(record, student=student, subject=subject)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate attendance record detected. An entry already exists for this student, subject, and date.",
        )


def update_attendance_record(
    db: Session,
    record_id: int,
    status_val: Optional[str] = None,
    date_val: Optional[date] = None,
    time_val: Optional[time] = None,
    subject_id: Optional[int] = None,
) -> AttendanceRecordResponse:
    """
    Updates an existing attendance record (Status: Present/Absent/Late, Date, Time, or Subject).
    Guards against creating duplicate attendance on (student, subject, date).
    """
    record = db.query(Attendance).filter(Attendance.id == record_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attendance record with ID {record_id} not found.",
        )

    new_date = date_val if date_val is not None else record.date
    new_subject_id = subject_id if subject_id is not None else record.subject_id

    # Check for duplicate conflict if date or subject changed
    if new_date != record.date or new_subject_id != record.subject_id:
        if subject_id is not None and subject_id != record.subject_id:
            subj = db.query(Subject).filter(Subject.id == subject_id).first()
            if not subj:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Subject with ID {subject_id} not found.",
                )

        existing = db.query(Attendance).filter(
            Attendance.student_id == record.student_id,
            Attendance.subject_id == new_subject_id,
            Attendance.date == new_date,
            Attendance.id != record.id,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot update: Attendance record already exists for this student on {new_date} for this subject.",
            )

    if status_val is not None:
        stat = status_val.strip().capitalize()
        record.status = stat if stat in ["Present", "Absent", "Late"] else status_val.strip()
    if date_val is not None:
        record.date = date_val
    if time_val is not None:
        record.time = time_val
    if subject_id is not None:
        record.subject_id = subject_id

    try:
        db.commit()
        db.refresh(record)
        return format_attendance_record(record)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Failed to update: A record for this student, subject, and date already exists.",
        )


def delete_attendance_record(db: Session, record_id: int) -> Dict[str, Any]:
    """
    Deletes an attendance record by ID.
    """
    record = db.query(Attendance).filter(Attendance.id == record_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attendance record with ID {record_id} not found.",
        )

    db.delete(record)
    db.commit()
    return {"success": True, "message": "Attendance record deleted successfully", "id": record_id}

