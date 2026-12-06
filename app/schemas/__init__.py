from app.schemas.student import StudentBase, StudentCreate, StudentUpdate, StudentResponse
from app.schemas.class_schema import ClassBase, ClassCreate, ClassUpdate, ClassResponse
from app.schemas.subject import SubjectBase, SubjectCreate, SubjectUpdate, SubjectResponse
from app.schemas.face import (
    FaceDetectRequest,
    FaceDetectResponse,
    FaceBoundingBox,
    FaceSample,
    FaceRegisterRequest,
    FaceRegisterResponse,
    FaceStatusResponse,
)
from app.schemas.attendance import (
    AttendanceMarkRequest,
    AttendanceRecordResponse,
    AttendanceMarkResponse,
    AttendanceTodayResponse,
    StudentAttendanceHistoryResponse,
)

__all__ = [
    "StudentBase",
    "StudentCreate",
    "StudentUpdate",
    "StudentResponse",
    "ClassBase",
    "ClassCreate",
    "ClassUpdate",
    "ClassResponse",
    "SubjectBase",
    "SubjectCreate",
    "SubjectUpdate",
    "SubjectResponse",
    "FaceDetectRequest",
    "FaceDetectResponse",
    "FaceBoundingBox",
    "FaceSample",
    "FaceRegisterRequest",
    "FaceRegisterResponse",
    "FaceStatusResponse",
    "AttendanceMarkRequest",
    "AttendanceRecordResponse",
    "AttendanceMarkResponse",
    "AttendanceTodayResponse",
    "StudentAttendanceHistoryResponse",
]


