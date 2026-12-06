"""
SmartFace Attend — Report Service
Generates attendance history, student/class/subject reports with
pagination, filtering, percentage calculations, and CSV export data.
All data sourced from MySQL through SQLAlchemy ORM.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Optional, List

from fastapi import HTTPException, status
from sqlalchemy import func, distinct
from sqlalchemy.orm import Session, joinedload

from app.models.attendance import Attendance
from app.models.student import Student
from app.models.subject import Subject
from app.models.class_model import Class


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _pct(present: int, total: int) -> float:
    """Return attendance percentage rounded to 2 decimal places."""
    return round((present / total) * 100, 2) if total > 0 else 0.0


def _base_query(db: Session):
    """Base joined query: Attendance ⟶ Student ⟶ Subject ⟶ Class."""
    return (
        db.query(Attendance, Student, Subject, Class)
        .join(Student, Attendance.student_id == Student.id)
        .join(Subject, Attendance.subject_id == Subject.id)
        .join(Class, Subject.class_id == Class.id)
    )


def _apply_filters(
    query,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    class_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
):
    """Apply common filter clauses to a base query tuple."""
    if student_id is not None:
        query = query.filter(Attendance.student_id == student_id)
    if subject_id is not None:
        query = query.filter(Attendance.subject_id == subject_id)
    if class_id is not None:
        query = query.filter(Subject.class_id == class_id)
    if start_date is not None:
        query = query.filter(Attendance.date >= start_date)
    if end_date is not None:
        query = query.filter(Attendance.date <= end_date)
    if status_filter:
        query = query.filter(Attendance.status.ilike(f"%{status_filter}%"))
    if search:
        like = f"%{search}%"
        query = query.filter(
            Student.name.ilike(like) |
            Student.roll_number.ilike(like) |
            Student.student_code.ilike(like) |
            Subject.subject_name.ilike(like) |
            Subject.subject_code.ilike(like)
        )
    return query


def _row_to_dict(row: tuple) -> dict:
    """Convert a (Attendance, Student, Subject, Class) tuple to a flat dict."""
    att, stu, sub, cls = row
    return {
        "id": att.id,
        "student_id": att.student_id,
        "student_name": stu.name,
        "student_code": stu.student_code,
        "roll_number": stu.roll_number,
        "class_name": stu.class_name,
        "branch": stu.branch,
        "subject_id": att.subject_id,
        "subject_name": sub.subject_name,
        "subject_code": sub.subject_code,
        "class_id": cls.id,
        "class_label": f"{cls.class_name} — {cls.branch} — Sem {cls.semester}",
        "date": att.date.isoformat(),
        "time": str(att.time)[:8],
        "status": att.status,
        "confidence": round(float(att.confidence), 4) if att.confidence is not None else None,
        "created_at": att.created_at.isoformat() if att.created_at else None,
    }


# ─── 1. Attendance History (Paginated) ────────────────────────────────────────

def get_attendance_history(
    db: Session,
    page: int = 1,
    page_size: int = 25,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    class_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
) -> dict:
    """
    Full paginated attendance history with all filters.
    Returns records + pagination metadata.
    """
    q = _base_query(db)
    q = _apply_filters(q, student_id, subject_id, class_id,
                       start_date, end_date, status_filter, search)

    total = q.count()
    q = q.order_by(Attendance.date.desc(), Attendance.time.desc(), Attendance.id.desc())
    offset = (page - 1) * page_size
    rows = q.offset(offset).limit(page_size).all()

    records = [_row_to_dict(r) for r in rows]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1

    # Summary stats across FULL result set (no pagination)
    full_q = _base_query(db)
    full_q = _apply_filters(full_q, student_id, subject_id, class_id,
                            start_date, end_date, status_filter, search)
    all_rows = full_q.all()
    present_total = sum(1 for r in all_rows if r[0].status.lower() == "present")

    return {
        "records": records,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "summary": {
            "present_count": present_total,
            "total_count": total,
            "attendance_percentage": _pct(present_total, total),
        },
    }


# ─── 2. Student Attendance Report ─────────────────────────────────────────────

def get_student_report(
    db: Session,
    student_id: Optional[int] = None,
    class_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    search: Optional[str] = None,
) -> dict:
    """
    Per-student attendance summary:
    For each student → total sessions attended, total sessions available, percentage.
    """
    # Query students
    student_q = db.query(Student)
    if student_id:
        student_q = student_q.filter(Student.id == student_id)
    if search:
        like = f"%{search}%"
        student_q = student_q.filter(
            Student.name.ilike(like) |
            Student.roll_number.ilike(like) |
            Student.student_code.ilike(like)
        )
    if class_id:
        # Filter students by class via attendance→subject→class
        student_ids_in_class = (
            db.query(distinct(Attendance.student_id))
            .join(Subject, Attendance.subject_id == Subject.id)
            .filter(Subject.class_id == class_id)
            .scalar_subquery()
        )
        student_q = student_q.filter(Student.id.in_(student_ids_in_class))

    students = student_q.order_by(Student.name).all()

    report_rows = []
    for stu in students:
        # Base attendance query for this student
        att_q = db.query(Attendance).filter(Attendance.student_id == stu.id)
        if subject_id:
            att_q = att_q.filter(Attendance.subject_id == subject_id)
        if class_id:
            att_q = att_q.join(Subject, Attendance.subject_id == Subject.id).filter(
                Subject.class_id == class_id
            )
        if start_date:
            att_q = att_q.filter(Attendance.date >= start_date)
        if end_date:
            att_q = att_q.filter(Attendance.date <= end_date)

        all_att = att_q.all()
        total_sessions = len(all_att)
        present_sessions = sum(1 for a in all_att if a.status.lower() == "present")

        report_rows.append({
            "student_id": stu.id,
            "student_name": stu.name,
            "student_code": stu.student_code,
            "roll_number": stu.roll_number,
            "class_name": stu.class_name,
            "branch": stu.branch,
            "total_sessions": total_sessions,
            "present_sessions": present_sessions,
            "absent_sessions": total_sessions - present_sessions,
            "attendance_percentage": _pct(present_sessions, total_sessions),
        })

    # Overall summary
    overall_total = sum(r["total_sessions"] for r in report_rows)
    overall_present = sum(r["present_sessions"] for r in report_rows)

    return {
        "report_type": "student",
        "filters": {
            "student_id": student_id,
            "class_id": class_id,
            "subject_id": subject_id,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        "total_students": len(report_rows),
        "summary": {
            "overall_present": overall_present,
            "overall_total": overall_total,
            "overall_percentage": _pct(overall_present, overall_total),
        },
        "rows": report_rows,
    }


# ─── 3. Class Attendance Report ───────────────────────────────────────────────

def get_class_report(
    db: Session,
    class_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict:
    """
    Per-class attendance summary:
    For each class → total attendance marks, present count, percentage.
    """
    # Fetch all classes or the specified one
    class_q = db.query(Class)
    if class_id:
        class_q = class_q.filter(Class.id == class_id)
    classes = class_q.order_by(Class.class_name, Class.branch).all()

    report_rows = []
    for cls in classes:
        # Get subjects in this class
        subj_q = db.query(Subject).filter(Subject.class_id == cls.id)
        if subject_id:
            subj_q = subj_q.filter(Subject.id == subject_id)
        subjects = subj_q.all()

        subj_ids = [s.id for s in subjects]
        if not subj_ids:
            report_rows.append({
                "class_id": cls.id,
                "class_name": cls.class_name,
                "branch": cls.branch,
                "semester": cls.semester,
                "total_subjects": 0,
                "total_sessions": 0,
                "present_sessions": 0,
                "absent_sessions": 0,
                "attendance_percentage": 0.0,
                "unique_students": 0,
            })
            continue

        att_q = db.query(Attendance).filter(Attendance.subject_id.in_(subj_ids))
        if start_date:
            att_q = att_q.filter(Attendance.date >= start_date)
        if end_date:
            att_q = att_q.filter(Attendance.date <= end_date)
        all_att = att_q.all()

        total_sessions = len(all_att)
        present_sessions = sum(1 for a in all_att if a.status.lower() == "present")
        unique_students = len(set(a.student_id for a in all_att))

        report_rows.append({
            "class_id": cls.id,
            "class_name": cls.class_name,
            "branch": cls.branch,
            "semester": cls.semester,
            "class_label": f"{cls.class_name} — {cls.branch} — Sem {cls.semester}",
            "total_subjects": len(subj_ids),
            "total_sessions": total_sessions,
            "present_sessions": present_sessions,
            "absent_sessions": total_sessions - present_sessions,
            "attendance_percentage": _pct(present_sessions, total_sessions),
            "unique_students": unique_students,
        })

    overall_total = sum(r["total_sessions"] for r in report_rows)
    overall_present = sum(r["present_sessions"] for r in report_rows)

    return {
        "report_type": "class",
        "filters": {
            "class_id": class_id,
            "subject_id": subject_id,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        "total_classes": len(report_rows),
        "summary": {
            "overall_present": overall_present,
            "overall_total": overall_total,
            "overall_percentage": _pct(overall_present, overall_total),
        },
        "rows": report_rows,
    }


# ─── 4. Subject Attendance Report ─────────────────────────────────────────────

def get_subject_report(
    db: Session,
    class_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict:
    """
    Per-subject attendance summary:
    For each subject → sessions held, students attended, avg confidence, percentage.
    """
    subj_q = db.query(Subject).join(Class, Subject.class_id == Class.id)
    if subject_id:
        subj_q = subj_q.filter(Subject.id == subject_id)
    if class_id:
        subj_q = subj_q.filter(Subject.class_id == class_id)
    subjects = subj_q.order_by(Subject.subject_name).all()

    report_rows = []
    for sub in subjects:
        # Load class info
        cls = db.query(Class).filter(Class.id == sub.class_id).first()

        att_q = db.query(Attendance).filter(Attendance.subject_id == sub.id)
        if start_date:
            att_q = att_q.filter(Attendance.date >= start_date)
        if end_date:
            att_q = att_q.filter(Attendance.date <= end_date)
        all_att = att_q.all()

        total_sessions = len(all_att)
        present_sessions = sum(1 for a in all_att if a.status.lower() == "present")
        unique_students = len(set(a.student_id for a in all_att))
        unique_dates = len(set(a.date for a in all_att))
        confidences = [a.confidence for a in all_att if a.confidence is not None]
        avg_confidence = round(sum(confidences) / len(confidences), 4) if confidences else None

        report_rows.append({
            "subject_id": sub.id,
            "subject_name": sub.subject_name,
            "subject_code": sub.subject_code,
            "class_id": sub.class_id,
            "class_name": cls.class_name if cls else None,
            "branch": cls.branch if cls else None,
            "semester": cls.semester if cls else None,
            "class_label": f"{cls.class_name} — {cls.branch} — Sem {cls.semester}" if cls else None,
            "sessions_held": unique_dates,
            "total_marks": total_sessions,
            "present_marks": present_sessions,
            "absent_marks": total_sessions - present_sessions,
            "unique_students": unique_students,
            "attendance_percentage": _pct(present_sessions, total_sessions),
            "avg_confidence": avg_confidence,
        })

    overall_total = sum(r["total_marks"] for r in report_rows)
    overall_present = sum(r["present_marks"] for r in report_rows)

    return {
        "report_type": "subject",
        "filters": {
            "class_id": class_id,
            "subject_id": subject_id,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        "total_subjects": len(report_rows),
        "summary": {
            "overall_present": overall_present,
            "overall_total": overall_total,
            "overall_percentage": _pct(overall_present, overall_total),
        },
        "rows": report_rows,
    }


# ─── CSV Export ───────────────────────────────────────────────────────────────

def export_history_csv(
    db: Session,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    class_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
) -> str:
    """
    Generate CSV content string for full (non-paginated) attendance history.
    Returns raw CSV string ready to be streamed as a file download.
    """
    q = _base_query(db)
    q = _apply_filters(q, student_id, subject_id, class_id,
                       start_date, end_date, status_filter, search)
    q = q.order_by(Attendance.date.desc(), Attendance.time.desc())
    rows = q.all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Header
    writer.writerow([
        "ID", "Date", "Time", "Status",
        "Student Name", "Student Code", "Roll Number", "Class", "Branch",
        "Subject", "Subject Code", "Confidence (%)",
    ])

    for row in rows:
        att, stu, sub, cls = row
        confidence_pct = f"{round(att.confidence * 100, 1)}%" if att.confidence is not None else ""
        writer.writerow([
            att.id,
            att.date.isoformat(),
            str(att.time)[:8],
            att.status,
            stu.name,
            stu.student_code,
            stu.roll_number,
            f"{stu.class_name} ({stu.branch})",
            stu.branch,
            sub.subject_name,
            sub.subject_code,
            confidence_pct,
        ])

    return output.getvalue()


def export_student_report_csv(db: Session, **kwargs) -> str:
    """Generate CSV for the student summary report."""
    data = get_student_report(db, **kwargs)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Student Name", "Student Code", "Roll Number", "Class", "Branch",
        "Present Sessions", "Total Sessions", "Absent Sessions", "Attendance %",
    ])
    for row in data["rows"]:
        writer.writerow([
            row["student_name"], row["student_code"], row["roll_number"],
            row["class_name"], row["branch"],
            row["present_sessions"], row["total_sessions"], row["absent_sessions"],
            f"{row['attendance_percentage']}%",
        ])
    return output.getvalue()


def export_subject_report_csv(db: Session, **kwargs) -> str:
    """Generate CSV for the subject summary report."""
    data = get_subject_report(db, **kwargs)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Subject", "Subject Code", "Class", "Branch", "Semester",
        "Sessions Held", "Present Marks", "Total Marks", "Unique Students",
        "Avg Confidence", "Attendance %",
    ])
    for row in data["rows"]:
        conf = f"{round(row['avg_confidence'] * 100, 1)}%" if row["avg_confidence"] else ""
        writer.writerow([
            row["subject_name"], row["subject_code"],
            row.get("class_name", ""), row.get("branch", ""), row.get("semester", ""),
            row["sessions_held"], row["present_marks"], row["total_marks"],
            row["unique_students"], conf,
            f"{row['attendance_percentage']}%",
        ])
    return output.getvalue()
