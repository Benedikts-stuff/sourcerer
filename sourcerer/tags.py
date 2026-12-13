"""Hierarchical tags and the active tag shared between dashboard and listener.

Tags are slash-separated paths such as ``Research/ML/Retrieval``. A snippet
tagged ``Research/ML/Retrieval`` also counts towards ``Research`` and
``Research/ML``.
"""

import json
from typing import Dict, List

import pandas as pd

from sourcerer import config

#: Label used for snippets without a tag path.
UNTAGGED = '(ohne Tag)'

TagTree = Dict[str, "TagTree"]


def read_active_tag() -> str:
    """Return the active tag path written by the dashboard ('' if unset or unreadable)."""
    try:
        with open(config.active_tag_file(), "r") as f:
            return (json.load(f).get("active_tag") or "").strip("/")
    except Exception:
        return ""


def save_active_tag(tag: str) -> None:
    """Persist the active tag path for the capture listener."""
    with open(config.active_tag_file(), "w") as f:
        json.dump({"active_tag": tag}, f)


def build_tag_tree(paths: List[str]) -> TagTree:
    """Nested dict of path components, e.g. ``{'Research': {'ML': {}}}``."""
    tree: TagTree = {}
    for p in [x for x in paths if x]:
        parts = [s for s in p.split('/') if s]
        node = tree
        for part in parts:
            node = node.setdefault(part, {})
    return tree


def collect_path_counts(df: pd.DataFrame) -> Dict[str, int]:
    """Number of snippets per tag path prefix (plus :data:`UNTAGGED`)."""
    counts: Dict[str, int] = {}
    for p in df.get('tag_path', pd.Series(dtype=str)).fillna(''):
        if not p:
            counts[UNTAGGED] = counts.get(UNTAGGED, 0) + 1
            continue
        parts = [s for s in p.split('/') if s]
        acc = []
        for part in parts:
            acc.append(part)
            key = '/'.join(acc)
            counts[key] = counts.get(key, 0) + 1
    return counts


def list_all_paths(tree: TagTree) -> List[str]:
    """All paths (inner nodes and leaves) of ``tree``, sorted."""
    res: List[str] = []

    def dfs(prefix: List[str], node: TagTree) -> None:
        if not node:
            return
        for k, v in node.items():
            path = '/'.join(prefix + [k])
            res.append(path)
            dfs(prefix + [k], v)

    dfs([], tree)
    return sorted(res)


def render_tree_markdown(tree: TagTree, counts: Dict[str, int]) -> str:
    """Markdown bullet list of ``tree`` with a count per node."""
    lines: List[str] = []

    def _rec(n: TagTree, prefix: List[str], depth: int) -> None:
        for name, child in sorted(n.items()):
            path = '/'.join(prefix + [name])
            cnt = counts.get(path, 0)
            lines.append(('    ' * depth) + f"- **{name}** ({cnt})")
            _rec(child, prefix + [name], depth + 1)

    _rec(tree, [], 0)
    if not lines:
        lines = ["*(noch keine Tags)*"]
    return "\n".join(lines)
