from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict

class SubjectBase(BaseModel):
    subject_name: str = Field(..., min_length=2, max_length=100, description="Full name of the subject/course")
    subject_code: str = Field(..., min_length=2, max_length=50, description="Unique subject code (e.g. CS501)")
    class_id: int = Field(..., gt=0, description="Foreign key reference to classes.id")

class SubjectCreate(SubjectBase):
    pass

class SubjectUpdate(BaseModel):
    subject_name: Optional[str] = Field(None, min_length=2, max_length=100)
    subject_code: Optional[str] = Field(None, min_length=2, max_length=50)
    class_id: Optional[int] = Field(None, gt=0)

class SubjectResponse(SubjectBase):
    id: int
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
