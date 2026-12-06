from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.schemas.class_schema import ClassCreate, ClassUpdate, ClassResponse
from app.services import class_service

router = APIRouter(prefix="/api/classes", tags=["Classes"])

@router.post(
    "",
    response_model=ClassResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new class",
    description="Creates a new academic class record. Combination of class_name, branch, and semester must be unique."
)
def create_class(
    class_in: ClassCreate,
    db: Session = Depends(get_db)
):
    return class_service.create_class(db, class_in)

@router.get(
    "",
    response_model=List[ClassResponse],
    summary="List all classes",
    description="Retrieve a list of classes with optional branch filtering."
)
def get_classes(
    skip: int = Query(0, ge=0, description="Pagination skip offset"),
    limit: int = Query(100, ge=1, le=500, description="Max records to return"),
    branch: Optional[str] = Query(None, description="Filter by branch"),
    db: Session = Depends(get_db)
):
    return class_service.get_all_classes(db, skip=skip, limit=limit, branch=branch)

@router.get(
    "/{id}",
    response_model=ClassResponse,
    summary="Get class by ID",
    description="Retrieve specific class details by primary key ID."
)
def get_class(
    id: int,
    db: Session = Depends(get_db)
):
    return class_service.get_class_by_id(db, id)

@router.put(
    "/{id}",
    response_model=ClassResponse,
    summary="Update class details",
    description="Update class name, branch, or semester."
)
def update_class(
    id: int,
    class_in: ClassUpdate,
    db: Session = Depends(get_db)
):
    return class_service.update_class(db, id, class_in)

@router.delete(
    "/{id}",
    summary="Delete a class",
    description="Deletes a class and cascades deletion to linked subjects."
)
def delete_class(
    id: int,
    db: Session = Depends(get_db)
):
    return class_service.delete_class(db, id)
