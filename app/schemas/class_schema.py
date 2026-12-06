from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict

class ClassBase(BaseModel):
    class_name: str = Field(..., min_length=1, max_length=50, description="Name or code of the class (e.g. CS-3A)")
    branch: str = Field(..., min_length=1, max_length=50, description="Department/Branch (e.g. Computer Science)")
    semester: str = Field(..., min_length=1, max_length=20, description="Academic semester (e.g. 5 or Semester-5)")

class ClassCreate(ClassBase):
    pass

class ClassUpdate(BaseModel):
    class_name: Optional[str] = Field(None, min_length=1, max_length=50)
    branch: Optional[str] = Field(None, min_length=1, max_length=50)
    semester: Optional[str] = Field(None, min_length=1, max_length=20)

class ClassResponse(ClassBase):
    id: int
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
