import sys
from pathlib import Path

# Add the backend directory to Python's module search path.
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, text

from app.core.config import get_settings


def test_database_connection():
    settings = get_settings()

    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 10},
    )

    try:
        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT VERSION()")
            ).scalar()

            print("Database connection successful!")
            print(f"MySQL/MariaDB version: {version}")

    except Exception as exc:
        print("Database connection failed.")
        print(f"Error: {type(exc).__name__}: {exc}")

    finally:
        engine.dispose()


if __name__ == "__main__":
    test_database_connection()