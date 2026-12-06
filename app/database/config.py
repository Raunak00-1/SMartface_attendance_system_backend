import os
import socket
from pathlib import Path
from dotenv import load_dotenv

# Look for .env in backend directory, or project root
base_dir = Path(__file__).resolve().parent.parent.parent
env_path = base_dir / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "smartface_attendance")


def is_port_reachable(host: str, port: int, timeout: float = 0.5) -> bool:
    """Checks whether the specified TCP host and port are accepting connections."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


# Construct SQLAlchemy MySQL Database URL with PyMySQL driver
# Format: mysql+pymysql://<user>:<password>@<host>:<port>/<dbname>?charset=utf8mb4
def get_database_url(include_db: bool = True) -> str:
    # URL encode password if it contains special characters
    from urllib.parse import quote_plus
    encoded_password = quote_plus(DB_PASSWORD) if DB_PASSWORD else ""
    auth = f"{DB_USER}:{encoded_password}" if encoded_password else DB_USER
    
    if include_db:
        return f"mysql+pymysql://{auth}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    return f"mysql+pymysql://{auth}@{DB_HOST}:{DB_PORT}/?charset=utf8mb4"


sqlite_db_path = base_dir / "smartface_attendance.db"

if os.getenv("DATABASE_URL"):
    DATABASE_URL = os.getenv("DATABASE_URL")
elif is_port_reachable(DB_HOST, DB_PORT, timeout=0.6):
    DATABASE_URL = get_database_url(include_db=True)
else:
    DATABASE_URL = f"sqlite:///{sqlite_db_path.as_posix()}"


