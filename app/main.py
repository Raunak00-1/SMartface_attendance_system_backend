from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes.health import router as health_router
from app.routes.students import router as students_router
from app.routes.classes import router as classes_router
from app.routes.subjects import router as subjects_router
from app.routes.face import router as face_router
from app.routes.attendance import router as attendance_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.tts import router as tts_router
tags_metadata = [
    {
        "name": "Authentication",
        "description": "JWT-based login, logout, user profile, and admin user management.",
    },
    {
        "name": "Health",
        "description": "System and MySQL database connectivity health checks.",
    },
    {
        "name": "Students",
        "description": "Full CRUD management for student profiles and registration.",
    },
    {
        "name": "Classes",
        "description": "Academic class definitions, branches, and semesters.",
    },
    {
        "name": "Subjects",
        "description": "Course curriculum management mapped to academic classes.",
    },
    {
        "name": "Face Recognition",
        "description": "Webcam frame validation, face detection, biometric embedding registration, and real-time face identification against the registered student gallery.",
    },
    {
        "name": "Attendance Engine",
        "description": "Automatic attendance marking for recognized students, duplicate prevention, and attendance tracking queries.",
    },
    {
        "name": "Dashboard",
        "description": "Real-time aggregated statistics for the admin/teacher dashboard: counts, today's attendance, trends, class-wise and subject-wise breakdowns.",
    },
]


app = FastAPI(
    title="SmartFace Attend API",
    description="""
# SmartFace Attend - Real-Time AI Attendance System API

Modular REST API backend powering real-time AI face recognition attendance tracking.

### Core Foundation Features:
* **Authentication**: JWT-based login with Role-Based Access Control (Admin / Teacher).
* **Students Management**: Register, list, update, and delete student records.
* **Classes Management**: Organize classes by branch, section, and semester.
* **Subjects Management**: Map course subjects to classes with relational constraints.
* **Face Biometrics Registration**: Multi-angle sample capture, validation, and 128-d embeddings.
* **Attendance Engine**: Automated attendance logging for recognized students with duplicate prevention.
* **Health & DB Diagnostics**: Monitor backend engine and live MySQL database connectivity.
    """,
    version="2.0.0",
    openapi_tags=tags_metadata,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS for local frontend-backend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(auth_router)
app.include_router(health_router)
app.include_router(students_router)
app.include_router(classes_router)
app.include_router(subjects_router)
app.include_router(face_router)
app.include_router(attendance_router)
app.include_router(dashboard_router)
app.include_router(tts_router)

@app.on_event("startup")
def on_startup():
    """Seed default admin account if none exists."""
    from app.database.session import SessionLocal
    from app.services.auth_service import ensure_default_admin
    db = SessionLocal()
    try:
        ensure_default_admin(db)
    finally:
        db.close()


@app.get("/", tags=["Health"])
def root():
    return {
        "project": "SmartFace Attend API",
        "version": "2.0.0",
        "status": "online",
        "documentation": "/docs",
        "redoc": "/redoc",
        "health": "/api/health",
        "database_health": "/api/health/db",
        "login": "/api/auth/login",
    }
