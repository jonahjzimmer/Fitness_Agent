"""
Drop and recreate every table. DELETES ALL DATA.

Needed once after upgrading to Google sign-in: the users table gained columns
(google_sub, session_version) that init_db's create_all won't add to an existing
table, and old pre-Google profiles are intentionally discarded.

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

from db.session import engine
from db.models import Base


def main():
    print(f"This will DELETE ALL DATA in {engine.url.render_as_string(hide_password=True)}")
    if input('Type "reset" to continue: ').strip() != "reset":
        print("Aborted.")
        return
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    print("Database reset.")


if __name__ == "__main__":
    main()
