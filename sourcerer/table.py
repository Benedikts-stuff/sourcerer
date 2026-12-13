"""The editable snippet table: building it and detecting edits."""

from typing import Any, List, Tuple

import pandas as pd

#: Name of the checkbox column used to select rows.
CHECK_COL = " "
#: Columns the user may edit in the table.
EDITABLE_COLS = [CHECK_COL, "title", "url", "tag", "published", "tags", "highlight", "summary"]

#: An update row: (id, url, title, published, tag_path, tags, highlight, summary).
Update = Tuple[int, str, str, str, str, str, str, str]


def build_table(view_df: pd.DataFrame) -> pd.DataFrame:
    """Table shown in the dashboard: a checkbox column plus the snippet columns.

    Text is kept in full; the grid clips long cells visually. (Shortened cells
    would be written back to the database on save.)
    """
    table = pd.DataFrame({
        "id": view_df.get("id", pd.Series(dtype=int)),
        "tag": view_df.get("tag_path", pd.Series(dtype=str)).fillna(""),
        "title": view_df.get("title", pd.Series(dtype=str)).fillna(""),
        "published": view_df.get("published", pd.Series(dtype=str)),
        "url": view_df.get("url", pd.Series(dtype=str)).fillna(""),
        "highlight": view_df.get("highlight", pd.Series(dtype=str)).fillna(""),
        "summary": view_df.get("summary", pd.Series(dtype=str)).fillna(""),
        "tags": view_df.get("tags", pd.Series(dtype=str)).fillna(""),
        "created": view_df.get("created", pd.Series(dtype=str)),
    })
    table.insert(0, CHECK_COL, False)
    if not table["id"].empty:
        table["id"] = table["id"].astype(int)
    return table


def _text(value: Any) -> str:
    """Cell value as a string ('' for None/NaN)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value)


def _normalised(row: pd.Series) -> Tuple[str, str, str, str, str, str, str]:
    """Editable values of a table row as they would be stored."""
    return (
        _text(row.get("url")).strip(),
        _text(row.get("title")).strip(),
        _text(row.get("published")).strip(),
        _text(row.get("tag")).strip().strip("/"),
        _text(row.get("tags")).strip(),
        _text(row.get("highlight")),
        _text(row.get("summary")),
    )


def compute_updates(before: pd.DataFrame, after: pd.DataFrame) -> List[Update]:
    """Rows whose editable values differ between the shown and the edited table.

    Both sides are normalised the same way, so a row only counts as changed when
    the user actually edited it.
    """
    before = before.set_index("id")
    after = after.set_index("id")
    common_ids = before.index.intersection(after.index)

    updates: List[Update] = []
    for _id in common_ids:
        old = _normalised(before.loc[_id])
        new = _normalised(after.loc[_id])
        if new != old:
            url, title, published, tag, tags, high, summ = new
            updates.append((_id, url, title, published, tag, tags, high, summ))
    return updates
