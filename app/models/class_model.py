from sqlalchemy import Column, Integer, String, DateTime, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.models.base import Base

class Class(Base):
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    class_name = Column(String(50), nullable=False)
    branch = Column(String(50), nullable=False)
    semester = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("class_name", "branch", "semester", name="uq_class_branch_sem"),
    )

    # Relationships
    subjects = relationship("Subject", back_populates="class_obj", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Class(id={self.id}, name='{self.class_name}', branch='{self.branch}', sem='{self.semester}')>"
