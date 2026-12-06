from typing import List, Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.models.student import Student
from app.schemas.student import StudentCreate, StudentUpdate

def get_all_students(
    db: Session, 
    skip: int = 0, 
    limit: int = 100,
    class_name: Optional[str] = None,
    branch: Optional[str] = None
) -> List[Student]:
    """Retrieve list of students with optional filtering and pagination."""
    query = db.query(Student)
    if class_name:
        query = query.filter(Student.class_name == class_name)
    if branch:
        query = query.filter(Student.branch == branch)
    return query.offset(skip).limit(limit).all()

def get_student_by_id(db: Session, student_id: int) -> Student:
    """Retrieve a single student by primary key ID."""
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student with ID {student_id} not found."
        )
    return student

def create_student(db: Session, student_in: StudentCreate) -> Student:
    """Create a new student with uniqueness validation."""
    # Check duplicate student_code
    if db.query(Student).filter(Student.student_code == student_in.student_code).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Student code '{student_in.student_code}' is already registered."
        )
    
    # Check duplicate roll_number
    if db.query(Student).filter(Student.roll_number == student_in.roll_number).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Roll number '{student_in.roll_number}' is already registered."
        )

    # Check duplicate email
    if db.query(Student).filter(Student.email == student_in.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Email address '{student_in.email}' is already registered."
        )

    db_student = Student(
        student_code=student_in.student_code,
        name=student_in.name,
        roll_number=student_in.roll_number,
        class_name=student_in.class_name,
        branch=student_in.branch,
        email=student_in.email,
        phone=student_in.phone
    )
    db.add(db_student)
    db.commit()
    db.refresh(db_student)
    return db_student

def update_student(db: Session, student_id: int, student_in: StudentUpdate) -> Student:
    """Update existing student details."""
    student = get_student_by_id(db, student_id)
    update_data = student_in.model_dump(exclude_unset=True)

    # Verify uniqueness if updating sensitive unique fields
    if "student_code" in update_data and update_data["student_code"] != student.student_code:
        if db.query(Student).filter(Student.student_code == update_data["student_code"], Student.id != student_id).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Student code '{update_data['student_code']}' is already in use by another student."
            )

    if "roll_number" in update_data and update_data["roll_number"] != student.roll_number:
        if db.query(Student).filter(Student.roll_number == update_data["roll_number"], Student.id != student_id).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Roll number '{update_data['roll_number']}' is already in use by another student."
            )

    if "email" in update_data and update_data["email"] != student.email:
        if db.query(Student).filter(Student.email == update_data["email"], Student.id != student_id).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Email '{update_data['email']}' is already in use by another student."
            )

    for field, value in update_data.items():
        setattr(student, field, value)

    db.commit()
    db.refresh(student)
    return student

def delete_student(db: Session, student_id: int) -> dict:
    """Delete a student by primary key ID."""
    student = get_student_by_id(db, student_id)
    db.delete(student)
    db.commit()
    return {"message": f"Student with ID {student_id} deleted successfully.", "id": student_id}
