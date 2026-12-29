"""
Drop every table and rebuild the schema from the Alembic migrations. DELETES ALL DATA.

Schema changes no longer need this: they ship as migrations, applied on API startup.

Alternative with Docker: `docker compose down -v` (deletes the Postgres volume).

Usage (run from backend/):
    python scripts/reset_db.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
except ImportError:
    pass

from sqlalchemy import text

from db.session import engine, init_db
from db.models import Base


def main():
    print(f"This will DELETE ALL DATA in {engine.url.render_as_string(hide_password=True)}")
    if input('Type "reset" to continue: ').strip() != "reset":
        print("Aborted.")
        return
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    init_db()
    print("Database reset.")


if __name__ == "__main__":
    main()
