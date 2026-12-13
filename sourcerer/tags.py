"""Hierarchical tags and the active tag shared between dashboard and listener."""

import json

from sourcerer import config


def read_active_tag() -> str:
    """Return the active tag path written by the dashboard ('' if unset or unreadable)."""
    try:
        with open(config.active_tag_file(), "r") as f:
            return (json.load(f).get("active_tag") or "").strip("/")
    except Exception:
        return ""
