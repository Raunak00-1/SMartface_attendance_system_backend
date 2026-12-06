from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, ConfigDict

class StudentBase(BaseModel):
    student_code: str = Field(..., min_length=2, max_length=50, description="Unique student identification code")
    name: str = Field(..., min_length=2, max_length=100, description="Full name of the student")
    roll_number: str = Field(..., min_length=1, max_length=50, description="Unique roll number")
    class_name: str = Field(..., min_length=1, max_length=50, description="Class or section name")
    branch: str = Field(..., min_length=1, max_length=50, description="Academic department/branch")
    email: EmailStr = Field(..., description="Unique email address")
    phone: Optional[str] = Field(None, max_length=20, description="Contact phone number")

class StudentCreate(StudentBase):
    pass

class StudentUpdate(BaseModel):
    student_code: Optional[str] = Field(None, min_length=2, max_length=50)
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    roll_number: Optional[str] = Field(None, min_length=1, max_length=50)
    class_name: Optional[str] = Field(None, min_length=1, max_length=50)
    branch: Optional[str] = Field(None, min_length=1, max_length=50)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=20)

class StudentResponse(StudentBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
