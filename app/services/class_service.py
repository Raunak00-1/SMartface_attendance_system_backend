from typing import List, Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.models.class_model import Class
from app.schemas.class_schema import ClassCreate, ClassUpdate

def get_all_classes(
    db: Session, 
    skip: int = 0, 
    limit: int = 100,
    branch: Optional[str] = None
) -> List[Class]:
    """Retrieve list of classes with optional branch filter and pagination."""
    query = db.query(Class)
    if branch:
        query = query.filter(Class.branch == branch)
    return query.offset(skip).limit(limit).all()

def get_class_by_id(db: Session, class_id: int) -> Class:
    """Retrieve a single class by primary key ID."""
    class_obj = db.query(Class).filter(Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Class with ID {class_id} not found."
        )
    return class_obj

def create_class(db: Session, class_in: ClassCreate) -> Class:
    """Create a new academic class record."""
    # Check duplicate combination of class_name, branch, and semester
    existing = db.query(Class).filter(
        Class.class_name == class_in.class_name,
        Class.branch == class_in.branch,
        Class.semester == class_in.semester
    ).first()
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Class '{class_in.class_name}' ({class_in.branch}, Sem: {class_in.semester}) already exists."
        )

    db_class = Class(
        class_name=class_in.class_name,
        branch=class_in.branch,
        semester=class_in.semester
    )
    db.add(db_class)
    db.commit()
    db.refresh(db_class)
    return db_class

def update_class(db: Session, class_id: int, class_in: ClassUpdate) -> Class:
    """Update class details."""
    class_obj = get_class_by_id(db, class_id)
    update_data = class_in.model_dump(exclude_unset=True)

    new_name = update_data.get("class_name", class_obj.class_name)
    new_branch = update_data.get("branch", class_obj.branch)
    new_sem = update_data.get("semester", class_obj.semester)

    # Check unique constraint clash
    existing = db.query(Class).filter(
        Class.class_name == new_name,
        Class.branch == new_branch,
        Class.semester == new_sem,
        Class.id != class_id
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Another class already exists with '{new_name}' ({new_branch}, Sem: {new_sem})."
        )

    for field, value in update_data.items():
        setattr(class_obj, field, value)

    db.commit()
    db.refresh(class_obj)
    return class_obj

def delete_class(db: Session, class_id: int) -> dict:
    """Delete a class by primary key ID."""
    class_obj = get_class_by_id(db, class_id)
    db.delete(class_obj)
    db.commit()
    return {"message": f"Class with ID {class_id} deleted successfully.", "id": class_id}
