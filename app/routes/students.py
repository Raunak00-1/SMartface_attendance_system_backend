from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.schemas.student import StudentCreate, StudentUpdate, StudentResponse
from app.services import student_service

router = APIRouter(prefix="/api/students", tags=["Students"])

@router.post(
    "",
    response_model=StudentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new student",
    description="Creates a new student record with unique student code, roll number, and email."
)
def create_student(
    student_in: StudentCreate,
    db: Session = Depends(get_db)
):
    return student_service.create_student(db, student_in)

@router.get(
    "",
    response_model=List[StudentResponse],
    summary="List all students",
    description="Retrieve a paginated list of students with optional filtering by class name or branch."
)
def get_students(
    skip: int = Query(0, ge=0, description="Pagination skip offset"),
    limit: int = Query(100, ge=1, le=500, description="Max records to return"),
    class_name: Optional[str] = Query(None, description="Filter by class name"),
    branch: Optional[str] = Query(None, description="Filter by branch"),
    db: Session = Depends(get_db)
):
    return student_service.get_all_students(db, skip=skip, limit=limit, class_name=class_name, branch=branch)

@router.get(
    "/{id}",
    response_model=StudentResponse,
    summary="Get student by ID",
    description="Fetch full profile details of a single student by primary key ID."
)
def get_student(
    id: int,
    db: Session = Depends(get_db)
):
    return student_service.get_student_by_id(db, id)

@router.put(
    "/{id}",
    response_model=StudentResponse,
    summary="Update student details",
    description="Update one or more fields of an existing student. Only provided fields are updated."
)
def update_student(
    id: int,
    student_in: StudentUpdate,
    db: Session = Depends(get_db)
):
    return student_service.update_student(db, id, student_in)

@router.delete(
    "/{id}",
    summary="Delete a student",
    description="Deletes a student record and associated dependent records (e.g., embeddings, attendance)."
)
def delete_student(
    id: int,
    db: Session = Depends(get_db)
):
    return student_service.delete_student(db, id)
