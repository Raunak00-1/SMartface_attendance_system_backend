import logging
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import sessionmaker
from app.database.config import DATABASE_URL, DB_NAME, DB_HOST, DB_PORT

logger = logging.getLogger("smartface.database")

# Configure SQLAlchemy engine dynamically based on dialect
is_sqlite = DATABASE_URL.startswith("sqlite")
engine_kwargs = {"echo": False}
if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs.update({
        "pool_pre_ping": True,       # Automatically detects disconnected connections
        "pool_recycle": 3600,        # Recycles connections every hour
        "pool_size": 10,
        "max_overflow": 20,
    })

engine = create_engine(DATABASE_URL, **engine_kwargs)

# Ensure SQLite enforces foreign key constraints
if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        try:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
        except Exception:
            pass

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """FastAPI dependency to provide a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def check_db_connection():
    """
    Directly tests database connection using a lightweight SELECT 1 query.
    Returns a dict with connection status and sanitized details.
    Does not leak passwords or internal stack traces.
    """
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1")).scalar()
            if is_sqlite:
                tables_result = connection.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
                ).fetchall()
                tables = [row[0] for row in tables_result]
                return {
                    "connected": True,
                    "status": "success",
                    "message": "SQLite database connection successful",
                    "database": "sqlite (local)",
                    "tables_count": len(tables),
                    "tables": tables
                }
            else:
                tables_result = connection.execute(
                    text("SELECT table_name FROM information_schema.tables WHERE table_schema = :db_name"),
                    {"db_name": DB_NAME}
                ).fetchall()
                tables = [row[0] for row in tables_result]
                return {
                    "connected": True,
                    "status": "success",
                    "message": "MySQL database connection successful",
                    "database": DB_NAME,
                    "tables_count": len(tables),
                    "tables": tables
                }
    except Exception as e:
        logger.error("Database health check connection failed: %s", e, exc_info=True)
        return {
            "connected": False,
            "status": "error",
            "message": "Failed to connect to database service.",
            "database": "sqlite" if is_sqlite else DB_NAME,
            "error": "Database service is unavailable."
        }


