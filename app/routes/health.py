from fastapi import APIRouter, Response, status
from app.database.session import check_db_connection

router = APIRouter(prefix="/api", tags=["Health"])

@router.get("/health")
def health_check():
    """Basic backend service health check."""
    return {
        "status": "success",
        "message": "SmartFace Attend backend is running"
    }

@router.get("/health/db")
def database_health_check(response: Response):
    """
    Verifies MySQL database connection and lists detected tables.
    Returns HTTP 200 on success, or HTTP 503 if MySQL is unreachable.
    """
    db_status = check_db_connection()
    if not db_status.get("connected"):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    
    return db_status
