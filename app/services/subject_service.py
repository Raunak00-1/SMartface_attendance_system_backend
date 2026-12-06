from typing import List, Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.models.subject import Subject
from app.models.class_model import Class
from app.schemas.subject import SubjectCreate, SubjectUpdate

def get_all_subjects(
    db: Session, 
    skip: int = 0, 
    limit: int = 100,
    class_id: Optional[int] = None
) -> List[Subject]:
    """Retrieve list of subjects with optional class_id filter and pagination."""
    query = db.query(Subject)
    if class_id is not None:
        query = query.filter(Subject.class_id == class_id)
    return query.offset(skip).limit(limit).all()

def get_subject_by_id(db: Session, subject_id: int) -> Subject:
    """Retrieve a single subject by primary key ID."""
    subject = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subject:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Subject with ID {subject_id} not found."
        )
    return subject

def create_subject(db: Session, subject_in: SubjectCreate) -> Subject:
    """Create a new subject assigned to a valid class."""
    # Verify that associated class exists
    class_obj = db.query(Class).filter(Class.id == subject_in.class_id).first()
    if not class_obj:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Class with ID {subject_in.class_id} does not exist. Please provide a valid class_id."
        )

    # Check duplicate subject_code
    existing = db.query(Subject).filter(Subject.subject_code == subject_in.subject_code).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Subject code '{subject_in.subject_code}' already exists."
        )

    db_subject = Subject(
        subject_name=subject_in.subject_name,
        subject_code=subject_in.subject_code,
        class_id=subject_in.class_id
    )
    db.add(db_subject)
    db.commit()
    db.refresh(db_subject)
    return db_subject

def update_subject(db: Session, subject_id: int, subject_in: SubjectUpdate) -> Subject:
    """Update subject details."""
    subject = get_subject_by_id(db, subject_id)
    update_data = subject_in.model_dump(exclude_unset=True)

    # If updating class_id, verify class exists
    if "class_id" in update_data and update_data["class_id"] != subject.class_id:
        class_exists = db.query(Class).filter(Class.id == update_data["class_id"]).first()
        if not class_exists:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Class with ID {update_data['class_id']} does not exist."
            )

    # If updating subject_code, verify uniqueness
    if "subject_code" in update_data and update_data["subject_code"] != subject.subject_code:
        duplicate = db.query(Subject).filter(
            Subject.subject_code == update_data["subject_code"],
            Subject.id != subject_id
        ).first()
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Subject code '{update_data['subject_code']}' is already in use by another subject."
            )

    for field, value in update_data.items():
        setattr(subject, field, value)

    db.commit()
    db.refresh(subject)
    return subject

def delete_subject(db: Session, subject_id: int) -> dict:
    """Delete a subject by primary key ID."""
    subject = get_subject_by_id(db, subject_id)
    db.delete(subject)
    db.commit()
    return {"message": f"Subject with ID {subject_id} deleted successfully.", "id": subject_id}
