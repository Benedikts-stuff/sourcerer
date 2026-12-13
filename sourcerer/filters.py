"""Filtering helpers for the dashboard."""

from typing import Any, Optional, Sequence

import pandas as pd

#: Columns searched by the keyword filter.
SEARCH_COLUMNS = ("title", "published", "highlight", "summary", "url")


def filter_snippets(
    df: pd.DataFrame,
    tag: str = "",
    date_range: Optional[Sequence[Any]] = None,
    keyword: str = "",
) -> pd.DataFrame:
    """Return the rows of ``df`` that match all given filters.

    Args:
        df: Snippets as returned by :func:`sourcerer.db.load_snippets`.
        tag: Keep rows whose ``tag_path`` starts with this prefix ('' = no filter).
        date_range: ``(start, end)`` dates; keeps rows *captured* (``created``)
            from ``start`` up to and including ``end``. Ignored unless it has
            exactly two elements.
        keyword: Case-insensitive pattern searched in :data:`SEARCH_COLUMNS`
            ('' = no filter). It is interpreted as a regular expression.
    """
    out = df.copy()
    if tag:
        out = out[out['tag_path'].fillna('').str.startswith(tag)]
    if date_range and len(date_range) == 2:
        start = pd.to_datetime(date_range[0])
        end = pd.to_datetime(date_range[1]) + pd.Timedelta(days=1)
        created = pd.to_datetime(out['created'])
        out = out[(created >= start) & (created < end)]
    if keyword:
        kw = keyword.lower()
        mask = pd.Series(False, index=out.index)
        for col in SEARCH_COLUMNS:
            mask = mask | out[col].fillna('').str.lower().str.contains(kw)
        out = out[mask]
    return out


def shorten(s: Any, n: int) -> str:
    """``s`` as a string cut to ``n`` characters (with an ellipsis); '' for empty/NaN."""
    if pd.isna(s) or not s:
        return ""
    s = str(s)
    return s if len(s) <= n else s[:n] + " …"
