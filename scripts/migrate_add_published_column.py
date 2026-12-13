"""One-off migration: add the ``published`` column to an existing ``snippets`` table.

Databases created by current versions of Sourcerer already contain the column;
this script only upgrades databases created before it existed. It is safe to run
more than once: if the column is already present, SQLite's error is reported and
nothing changes.

Usage (from the directory that contains ``knowledge_store/``, or with
``SOURCERER_DATA_DIR`` pointing to the data directory)::

    python scripts/migrate_add_published_column.py
"""

import os
import sqlite3

ROOT_DIR = os.path.abspath(os.path.expanduser(os.environ.get("SOURCERER_DATA_DIR", "").strip() or "knowledge_store"))
DB_PATH = os.path.join(ROOT_DIR, "knowledge.db")


def migrate(db_path: str = DB_PATH) -> None:
    """Add the ``published`` column to the ``snippets`` table in ``db_path``."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("ALTER TABLE snippets ADD COLUMN published TIMESTAMP;")
        print("Added column 'published'.")
    except Exception as e:
        print("Note:", e)  # e.g. the column already exists
    finally:
        conn.commit()
        conn.close()


if __name__ == "__main__":
    migrate()
