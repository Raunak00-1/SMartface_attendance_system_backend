"""
SmartFace Attend — Dashboard Statistics API
GET /api/dashboard/stats — Full stats: counts, today's attendance, 7-day trend, class-wise, subject-wise
"""
from datetime import date, timedelta
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, distinct

from app.database.session import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.student import Student
from app.models.subject import Subject
from app.models.attendance import Attendance
from app.models.class_model import Class

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get(
    "/stats",
    summary="Dashboard statistics",
    description=(
        "Returns all real-time statistics for the admin/teacher dashboard: "
        "total counts, today's attendance, 7-day daily trend, class-wise and subject-wise attendance."
    ),
)
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    today = date.today()

    # ── 1. Core entity counts ─────────────────────────────────────────────────
    total_students = db.query(func.count(Student.id)).scalar() or 0
    total_classes = db.query(func.count(Class.id)).scalar() or 0
    total_subjects = db.query(func.count(Subject.id)).scalar() or 0

    # Count teachers (users with role="teacher") and admins
    total_teachers = (
        db.query(func.count(User.id))
        .filter(User.role == "teacher", User.is_active == True)
        .scalar()
        or 0
    )

    # ── 2. Today's attendance summary ────────────────────────────────────────
    # Distinct students who are Present today
    present_today = (
        db.query(func.count(distinct(Attendance.student_id)))
        .filter(Attendance.date == today, Attendance.status == "Present")
        .scalar()
        or 0
    )

    # Absent = total students who have NOT any attendance record today
    absent_today = max(0, total_students - present_today)

    attendance_pct = (
        round((present_today / total_students) * 100, 1) if total_students > 0 else 0.0
    )

    # ── 3. 7-day daily attendance trend ──────────────────────────────────────
    trend = []
    for i in range(6, -1, -1):  # 6 days ago → today
        d = today - timedelta(days=i)
        count = (
            db.query(func.count(distinct(Attendance.student_id)))
            .filter(Attendance.date == d, Attendance.status == "Present")
            .scalar()
            or 0
        )
        trend.append({"date": str(d), "present": count})

    # ── 4. Class-wise attendance today ───────────────────────────────────────
    # Total student count per class_name
    class_totals_rows = (
        db.query(Student.class_name, func.count(Student.id).label("total"))
        .group_by(Student.class_name)
        .all()
    )
    class_totals = {r.class_name: r.total for r in class_totals_rows}

    all_classes = db.query(Class).all()
    class_present_rows = (
        db.query(
            Class.id,
            func.count(distinct(Attendance.student_id)).label("present"),
        )
        .join(Subject, Subject.class_id == Class.id)
        .join(Attendance, and_(Attendance.subject_id == Subject.id, Attendance.date == today, Attendance.status == "Present"))
        .group_by(Class.id)
        .all()
    )
    present_by_class_id = {r[0]: r[1] for r in class_present_rows}

    class_wise = []
    for cls in all_classes:
        label = f"{cls.class_name} ({cls.branch})" if cls.branch else cls.class_name
        total_in_class = class_totals.get(cls.class_name, 0)
        class_wise.append({
            "class_name": label,
            "present": present_by_class_id.get(cls.id, 0),
            "total": total_in_class,
        })

    # ── 5. Subject-wise attendance today ──────────────────────────────────────
    all_subjects = db.query(Subject).all()
    subj_present_rows = (
        db.query(
            Subject.id,
            func.count(distinct(Attendance.student_id)).label("present"),
        )
        .join(Attendance, and_(Attendance.subject_id == Subject.id, Attendance.date == today, Attendance.status == "Present"))
        .group_by(Subject.id)
        .all()
    )
    present_by_subj_id = {r[0]: r[1] for r in subj_present_rows}

    subject_wise = [
        {
            "subject_name": subj.subject_name,
            "subject_code": subj.subject_code,
            "present": present_by_subj_id.get(subj.id, 0),
        }
        for subj in all_subjects
    ]


    # ── 6. Recent attendance activity (last 10 records) ──────────────────────
    recent_records = (
        db.query(Attendance)
        .filter(Attendance.date == today)
        .order_by(Attendance.id.desc())
        .limit(10)
        .all()
    )

    recent_activity = []
    for rec in recent_records:
        student = db.query(Student).filter(Student.id == rec.student_id).first()
        subject = db.query(Subject).filter(Subject.id == rec.subject_id).first()
        recent_activity.append({
            "id": rec.id,
            "student_name": student.name if student else "Unknown",
            "student_code": student.student_code if student else "",
            "roll_number": student.roll_number if student else "",
            "class_name": student.class_name if student else "",
            "branch": student.branch if student else "",
            "subject_name": subject.subject_name if subject else "Unknown",
            "subject_code": subject.subject_code if subject else "",
            "date": str(rec.date),
            "time": str(rec.time),
            "status": rec.status,
            "confidence": rec.confidence,
        })

    return {
        "success": True,
        "date": str(today),
        "counts": {
            "total_students": total_students,
            "total_teachers": total_teachers,
            "total_classes": total_classes,
            "total_subjects": total_subjects,
            "present_today": present_today,
            "absent_today": absent_today,
            "attendance_percentage": attendance_pct,
        },
        "trend": trend,
        "class_wise": class_wise,
        "subject_wise": subject_wise,
        "recent_activity": recent_activity,
    }
