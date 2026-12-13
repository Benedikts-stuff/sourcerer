"""SQLite storage for snippets (single table ``snippets``)."""

import os
import sqlite3
from datetime import date, datetime
from typing import Iterable, Tuple

import pandas as pd

from sourcerer import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS snippets (
    id INTEGER PRIMARY KEY,
    url TEXT,
    title TEXT,
    published TIMESTAMP,
    highlight TEXT,
    summary TEXT,
    tag_path TEXT,
    tags TEXT,
    created TIMESTAMP
);
"""

# Store dates and datetimes as ISO text, exactly like sqlite3's default adapters
# (deprecated since Python 3.12) did: "2024-03-14" and "2024-03-14 08:30:00.123456".
sqlite3.register_adapter(date, lambda value: value.isoformat())
sqlite3.register_adapter(datetime, lambda value: value.isoformat(" "))

INSERT_SQL = (
    "INSERT INTO snippets (url, title, published, highlight, summary, tag_path, tags, created) "
    "VALUES (?,?,?,?,?,?,?,?)"
)


def connect() -> sqlite3.Connection:
    """Open the database (creating the data directory and table if needed)."""
    os.makedirs(config.data_dir(), exist_ok=True)
    conn = sqlite3.connect(config.db_path())
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def insert_snippet(conn: sqlite3.Connection, url: str, title: str, published, highlight: str,
                   summary: str, tag_path: str, tags: str = "") -> None:
    """Insert one snippet; ``created`` is set to the current local time."""
    conn.execute(
        INSERT_SQL,
        (url, title, published, highlight, summary, tag_path, tags, datetime.now()),
    )
    conn.commit()


def load_snippets(conn: sqlite3.Connection) -> pd.DataFrame:
    """All snippets, newest first (an empty frame if the query fails)."""
    try:
        df = pd.read_sql_query(
            "SELECT id, title, url, published, highlight, summary, tag_path, tags, created FROM snippets ORDER BY created DESC",
            conn,
        )
    except Exception:
        df = pd.DataFrame(columns=["id","title", "published","url","highlight","summary","tag_path","tags","created"])
    return df


def update_snippets(conn: sqlite3.Connection, updates: Iterable[Tuple]) -> None:
    """Apply ``(id, url, title, published, tag_path, tags, highlight, summary)`` updates."""
    for (_id, url, t, published, tag_path, tags_csv, high, summ) in updates:
        conn.execute(
            "UPDATE snippets SET url=?, title=?, published=?, tag_path=?, tags=?, highlight=?, summary=? WHERE id=?",
            (url, t, published, tag_path, tags_csv, high, summ, int(_id)),
        )
    conn.commit()


def delete_snippets(conn: sqlite3.Connection, ids: Iterable) -> None:
    """Delete the snippets with the given ids."""
    conn.executemany("DELETE FROM snippets WHERE id = ?", [(int(i),) for i in ids])
    conn.commit()
