import sys
from sqlalchemy import create_engine, text
from app.database.config import get_database_url, DB_NAME, DB_HOST, DB_PORT
from app.models import Base
from app.models.user import User
from app.core.security import hash_password
from app.database.session import engine, is_sqlite, SessionLocal


def create_database_if_not_exists():
    """Connects to MySQL server without database selected and creates database if it doesn't exist."""
    if is_sqlite:
        return
    server_url = get_database_url(include_db=False)
    server_engine = create_engine(server_url, isolation_level="AUTOCOMMIT")
    
    with server_engine.connect() as conn:
        print(f"[*] Ensuring database '{DB_NAME}' exists on {DB_HOST}:{DB_PORT}...")
        conn.execute(text(
            f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
            f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
        ))
        print(f"[+] Database '{DB_NAME}' is ready.")
    
    server_engine.dispose()


def init_tables():
    """Creates all tables defined in SQLAlchemy models if they do not exist."""
    print(f"[*] Creating tables for '{'SQLite' if is_sqlite else DB_NAME}'...")
    Base.metadata.create_all(bind=engine)
    print("[+] All tables created successfully:")
    for table_name in Base.metadata.tables.keys():
        print(f"    - {table_name}")


def seed_default_users():
    """Ensures at least one admin and one teacher account exist for immediate login."""
    db = SessionLocal()
    try:
        admin_exists = db.query(User).filter(User.role == "admin").first()
        if not admin_exists:
            admin = User(
                name="System Administrator",
                email="admin@smartface.com",
                password_hash=hash_password("admin123"),
                role="admin",
                is_active=True,
            )
            db.add(admin)
            print("[+] Seeded default admin: admin@smartface.com / admin123")

        teacher_exists = db.query(User).filter(User.role == "teacher").first()
        if not teacher_exists:
            teacher = User(
                name="Prof. Sharma",
                email="teacher@smartface.com",
                password_hash=hash_password("teacher123"),
                role="teacher",
                is_active=True,
            )
            db.add(teacher)
            print("[+] Seeded default teacher: teacher@smartface.com / teacher123")

        db.commit()
    except Exception as e:
        db.rollback()
        print(f"[-] Note seeding default users: {e}")
    finally:
        db.close()


def init_database():
    """Complete initialization pipeline."""
    try:
        create_database_if_not_exists()
        init_tables()
        seed_default_users()
        print("[SUCCESS] Database and tables initialized successfully!")
        return True
    except Exception as e:
        print(f"[ERROR] Database initialization failed: {e}", file=sys.stderr)
        return False


if __name__ == "__main__":
    init_database()

