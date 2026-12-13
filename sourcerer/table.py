"""The editable snippet table: building it and detecting edits."""

from typing import List, Tuple

import pandas as pd

from sourcerer.filters import shorten

#: Name of the checkbox column used to select rows.
CHECK_COL = " "
#: Columns the user may edit in the table.
EDITABLE_COLS = [CHECK_COL, "title", "url", "tag", "published", "tags", "highlight", "summary"]
#: Display length of the shortened text columns.
HIGHLIGHT_CHARS = 160
SUMMARY_CHARS = 320

#: An update row: (id, url, title, published, tag_path, tags, highlight, summary).
Update = Tuple[int, str, str, str, str, str, str, str]


def build_table(view_df: pd.DataFrame) -> pd.DataFrame:
    """Table shown in the dashboard: a checkbox column plus shortened text columns."""
    table = pd.DataFrame({
        "id": view_df.get("id", pd.Series(dtype=int)),
        "tag": view_df.get("tag_path", pd.Series(dtype=str)).fillna(""),
        "title": view_df.get("title", pd.Series(dtype=str)).fillna(""),
        "published": view_df.get("published", pd.Series(dtype=str)),
        "url": view_df.get("url", pd.Series(dtype=str)).fillna(""),
        "highlight": view_df.get("highlight", pd.Series(dtype=str)).fillna("").apply(lambda x: shorten(x, HIGHLIGHT_CHARS)),
        "summary": view_df.get("summary", pd.Series(dtype=str)).fillna("").apply(lambda x: shorten(x, SUMMARY_CHARS)),
        "tags": view_df.get("tags", pd.Series(dtype=str)).fillna(""),
        "created": view_df.get("created", pd.Series(dtype=str)),
    })
    table.insert(0, CHECK_COL, False)
    if not table["id"].empty:
        table["id"] = table["id"].astype(int)
    return table


def compute_updates(before: pd.DataFrame, after: pd.DataFrame) -> List[Update]:
    """Rows whose editable values differ between the shown and the edited table."""
    before = before.set_index("id")
    after = after.set_index("id")
    common_ids = before.index.intersection(after.index)

    updates: List[Update] = []
    for _id in common_ids:
        rb = before.loc[_id]
        ra = after.loc[_id]

        new_url = (ra.get("url") or "").strip()
        new_title = (ra.get("title") or "").strip()
        new_tag = (ra.get("tag") or "").strip().strip("/")
        new_published = (ra.get("published") or "").strip()
        new_tags = (ra.get("tags") or "").strip()
        new_high = (ra.get("highlight") or "")
        new_sum = (ra.get("summary") or "")

        changed = (
            new_url != (rb.get("url") or "") or
            new_title != (rb.get("title") or "") or
            new_published != (rb.get("published") or "") or
            new_tag != (rb.get("tag") or "") or
            new_tags != (rb.get("tags") or "") or
            new_high != (rb.get("highlight") or "") or
            new_sum != (rb.get("summary") or "")
        )
        if changed:
            updates.append((_id, new_url, new_title, new_published, new_tag, new_tags, new_high, new_sum))
    return updates
