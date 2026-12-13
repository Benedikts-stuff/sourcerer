"""File locations shared by the dashboard and the capture listener.

All data lives in one directory: ``knowledge_store/`` relative to the current
working directory, or the directory named by the ``SOURCERER_DATA_DIR``
environment variable. Paths are resolved each time the functions are called.
"""

import os

DATA_DIR_ENV = "SOURCERER_DATA_DIR"
DATA_DIR_NAME = "knowledge_store"
DB_FILE_NAME = "knowledge.db"
ACTIVE_TAG_FILE_NAME = "active_tag.json"
EXPORT_FILE_NAME = "snippets_export.xlsx"


def data_dir() -> str:
    """Absolute path of the data directory (``$SOURCERER_DATA_DIR`` or ``./knowledge_store``)."""
    override = os.environ.get(DATA_DIR_ENV, "").strip()
    return os.path.abspath(os.path.expanduser(override) if override else DATA_DIR_NAME)


def db_path() -> str:
    """Absolute path of the SQLite database."""
    return os.path.join(data_dir(), DB_FILE_NAME)


def active_tag_file() -> str:
    """Absolute path of the JSON file holding the active tag."""
    return os.path.join(data_dir(), ACTIVE_TAG_FILE_NAME)


def export_path() -> str:
    """Absolute path of the Excel export."""
    return os.path.join(data_dir(), EXPORT_FILE_NAME)
