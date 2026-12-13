"""Create a small demo database with fictional snippets (example.com/.org/.net).

Useful for trying the dashboard without capturing anything::

    python scripts/seed_demo_db.py --data-dir demo_data
    SOURCERER_DATA_DIR=demo_data streamlit run main.py

The script never touches an existing database: it refuses to run if
``<data-dir>/knowledge.db`` already exists.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sqlite3
import sys
from typing import List, Optional, Sequence

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from sourcerer import config, db  # noqa: E402

#: (url, title, published, highlight, summary, tag_path, tags) - all fictional.
DEMO_ROWS = [
    ("https://example.com/blog/vector-databases-explained", "Vector Databases Explained", "2025-06-12",
     "Approximate nearest neighbour search trades a little recall for orders of magnitude in speed.",
     "The article compares HNSW and IVF indexes and explains when each is a good fit. "
     "It closes with benchmarks on a synthetic dataset.",
     "Research/ML/Retrieval", "ann, hnsw"),
    ("https://example.org/news/city-launches-bike-sharing", "City Launches Electric Bike Sharing", "2025-05-03",
     "The pilot starts with 300 bikes across 25 stations.",
     "A fictional city announces an e-bike sharing pilot and its rollout plan.",
     "Mobility/Urban", ""),
    ("https://example.net/guide/sqlite-tips", "Ten Practical SQLite Tips", "2024-11-20",
     "Use WAL mode for concurrent readers.",
     "A short guide with practical SQLite configuration and indexing advice.",
     "Engineering/Databases", "sqlite"),
    ("https://example.com/papers/attention-overview", "A Gentle Overview of Attention", "2024-09-01",
     "Self-attention lets every token look at every other token.", "",
     "Research/ML", "transformers"),
    ("https://example.org/notes/untagged-note", "An Untagged Reading Note", " ",
     "Interesting quote without a tag yet.", "", "", ""),
]

#: Reference time for ``--fixed`` (deterministic timestamps for tests).
FIXED_BASE = dt.datetime(2025, 7, 1, 12, 0, 0)


def created_times(n: int, base: dt.datetime) -> List[dt.datetime]:
    """Capture times spread over the days before ``base`` (newest first)."""
    return [base - dt.timedelta(days=i * 3, hours=i) for i in range(n)]


def seed(data_dir: str, fixed: bool = False) -> str:
    """Write the demo rows into a *new* database in ``data_dir``; return its path.

    Raises:
        FileExistsError: if ``data_dir`` already contains a ``knowledge.db``.
    """
    path = os.path.join(os.path.abspath(data_dir), config.DB_FILE_NAME)
    if os.path.exists(path):
        raise FileExistsError(f"{path} already exists; choose an empty --data-dir")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    base = FIXED_BASE if fixed else dt.datetime.now()
    conn = sqlite3.connect(path)
    try:
        conn.execute(db.SCHEMA)
        for row, created in zip(DEMO_ROWS, created_times(len(DEMO_ROWS), base)):
            conn.execute(db.INSERT_SQL, (*row, created.strftime("%Y-%m-%d %H:%M:%S.%f")))
        conn.commit()
    finally:
        conn.close()
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", required=True,
                        help="directory for the demo knowledge.db (must not contain one yet)")
    parser.add_argument("--fixed", action="store_true",
                        help="use fixed capture dates (2025) instead of dates relative to now")
    args = parser.parse_args(argv)
    try:
        path = seed(args.data_dir, fixed=args.fixed)
    except FileExistsError as e:
        print(f"Refusing to seed: {e}", file=sys.stderr)
        return 1
    print(f"Wrote {len(DEMO_ROWS)} demo snippets to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
