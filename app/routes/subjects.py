from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.schemas.subject import SubjectCreate, SubjectUpdate, SubjectResponse
from app.services import subject_service

router = APIRouter(prefix="/api/subjects", tags=["Subjects"])

@router.post(
    "",
    response_model=SubjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new subject",
    description="Registers a new subject and assigns it to a valid existing class ID."
)
def create_subject(
    subject_in: SubjectCreate,
    db: Session = Depends(get_db)
):
    return subject_service.create_subject(db, subject_in)

@router.get(
    "",
    response_model=List[SubjectResponse],
    summary="List all subjects",
    description="Retrieve all subjects with optional filtering by class ID."
)
def get_subjects(
    skip: int = Query(0, ge=0, description="Pagination skip offset"),
    limit: int = Query(100, ge=1, le=500, description="Max records to return"),
    class_id: Optional[int] = Query(None, description="Filter subjects by class ID"),
    db: Session = Depends(get_db)
):
    return subject_service.get_all_subjects(db, skip=skip, limit=limit, class_id=class_id)

@router.get(
    "/{id}",
    response_model=SubjectResponse,
    summary="Get subject by ID",
    description="Retrieve a single subject by primary key ID."
)
def get_subject(
    id: int,
    db: Session = Depends(get_db)
):
    return subject_service.get_subject_by_id(db, id)

@router.put(
    "/{id}",
    response_model=SubjectResponse,
    summary="Update subject details",
    description="Update subject name, unique subject code, or assigned class ID."
)
def update_subject(
    id: int,
    subject_in: SubjectUpdate,
    db: Session = Depends(get_db)
):
    return subject_service.update_subject(db, id, subject_in)

@router.delete(
    "/{id}",
    summary="Delete a subject",
    description="Deletes a subject by primary key ID."
)
def delete_subject(
    id: int,
    db: Session = Depends(get_db)
):
    return subject_service.delete_subject(db, id)
