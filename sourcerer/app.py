"""Streamlit dashboard: browse, filter, edit and export captured snippets.

Run it with ``streamlit run main.py``. Streamlit re-executes the script on
every interaction, so :func:`main` renders the whole page each time. Widget
labels, keys and arguments determine widget identity; keep them stable.
"""

import sqlite3
from typing import Any, Sequence, Tuple
from urllib.parse import quote, urlparse

import pandas as pd
import streamlit as st

from sourcerer import config, db, tags
from sourcerer.filters import filter_snippets
from sourcerer.table import CHECK_COL, EDITABLE_COLS, build_table, compute_updates

#: Active-tag option that shows all snippets.
ALL_TAGS = "(all)"


def main() -> None:
    """Render the dashboard (called on every Streamlit rerun)."""
    if 'active_tag' not in st.session_state:
        st.session_state.active_tag = ''  # empty = all

    st.set_page_config(page_title="Knowledge Snippets", layout="wide")
    st.title("Knowledge Snippets – Tags & Overview")

    conn = db.connect()
    df_all = db.load_snippets(conn)

    # The metrics are shown above the tabs but filled in once the sidebar and the
    # filter bar have been rendered, so they always reflect the current filters.
    metrics_area = st.container()

    tab_browse, tab_new = st.tabs(["Browse", "Add Snippet"])

    if "visibility" not in st.session_state:
        st.session_state.visibility = "visible"
        st.session_state.disabled = False

    render_sidebar(df_all)

    with tab_browse:
        render_browse_tab(conn, df_all, metrics_area)

    with tab_new:
        render_new_snippet_tab(conn)


def render_metrics(view_df: pd.DataFrame, date_range: Sequence[Any]) -> None:
    """Four KPI tiles: snippet count, last 7 days (or date range), tags, untagged."""
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Snippets", len(view_df))

    created = pd.to_datetime(view_df["created"])
    if date_range and len(date_range) == 2:
        count = len(view_df)
        label = f"Snippets ({date_range[0]}–{date_range[1]})"
    else:
        since = pd.Timestamp.today() - pd.Timedelta(days=7)
        count = (created >= since).sum()
        label = "Last 7 days"

    k2.metric(label, count)
    tag_paths = view_df["tag_path"].fillna("")
    k3.metric("Distinct Tags", tag_paths[tag_paths != ""].nunique())
    k4.metric("Untagged", (tag_paths == "").sum())


def render_sidebar(df_all: pd.DataFrame) -> None:
    """Tag tree with counts and the active-tag selector (persisted for the listener)."""
    with st.sidebar:
        with st.expander("Tag tree", expanded=True):
            tree = tags.build_tag_tree(df_all.get('tag_path', pd.Series(dtype=str)).fillna('').tolist())
            counts = tags.collect_path_counts(df_all)
            st.markdown(tags.render_tree_markdown(tree, counts))

        # Paths set via "new path" are kept selectable until they appear in the data.
        custom_paths = st.session_state.setdefault("custom_tag_paths", [])
        options = ([ALL_TAGS] + ([tags.UNTAGGED] if tags.UNTAGGED in counts else [])
                   + sorted(set(tags.list_all_paths(tree)) | set(custom_paths)))
        # The current choice is passed as the default index, so it survives reruns.
        choice = st.session_state.get("tag_choice", ALL_TAGS)
        if choice not in options:
            choice = ALL_TAGS
        active = st.selectbox("Active tag", options=options, index=options.index(choice))
        set_active_tag_choice(active)

        st.caption("Optional: set a new path")
        new_tag_path = st.text_input("e.g. Strategy/AI/Healthcare")
        if st.button("➕ Set active tag to new path", use_container_width=True) and new_tag_path.strip():
            path = new_tag_path.strip().strip('/')
            if path not in custom_paths:
                custom_paths.append(path)
            set_active_tag_choice(path)
            st.success(f"Active tag is now: {st.session_state.active_tag}")


def set_active_tag_choice(choice: str) -> None:
    """Remember the sidebar choice, derive the tag filter and persist the active tag."""
    st.session_state.tag_choice = choice
    st.session_state.untagged_only = choice == tags.UNTAGGED
    st.session_state.active_tag = '' if choice in (ALL_TAGS, tags.UNTAGGED) else choice
    tags.save_active_tag(st.session_state.active_tag)


def render_browse_tab(conn: sqlite3.Connection, df_all: pd.DataFrame, metrics_area: Any) -> None:
    """Filter bar, editable table with save/delete, and the detail panel.

    Also fills ``metrics_area`` with the metrics of the filtered snippets.
    """
    left, right = st.columns([2, 1], gap="large")
    with left:
        keyword, date_range = render_filter_bar(df_all)
        view_df = filter_snippets(df_all, st.session_state.active_tag, date_range, keyword,
                                  untagged_only=st.session_state.untagged_only)
        with metrics_area:
            render_metrics(view_df, date_range)
        render_snippet_table(conn, view_df)

    with right:
        render_detail_panel(view_df)


def render_filter_bar(df_all: pd.DataFrame) -> Tuple[str, Any]:
    """Keyword and date filters, Excel export and refresh; returns (keyword, date_range)."""
    with st.container():
        c1, c2, c3, c4, c5 = st.columns([2, 2, 2, 1, 0.5])
        with c1:
            keyword = st.text_input(
                "Keyword search",
                label_visibility="collapsed",
                disabled=st.session_state.disabled,
                placeholder="Keyword search",
            )
        with c2:
            date_range = st.date_input(" ", [], label_visibility="collapsed", key="date_range")
        with c3:
            export_all = st.checkbox("Export whole DB", value=False)
        with c4:
            if st.button("Export Excel"):
                df_export = df_all
                if not export_all:
                    df_export = filter_snippets(df_export, st.session_state.active_tag, date_range, keyword,
                                                untagged_only=st.session_state.untagged_only)
                out_path = config.export_path()
                df_export.to_excel(out_path, index=False)
                st.success(f"Export saved: {out_path}")
        with c5:
            if st.button("↻", key="btn_refresh", use_container_width=True):
                st.rerun()
    return keyword, date_range


def render_snippet_table(conn: sqlite3.Connection, view_df: pd.DataFrame) -> None:
    """Editable table; tracks the checked/selected row and handles save and delete."""
    table = build_table(view_df)

    edited = st.data_editor(
        table,
        hide_index=True,
        use_container_width=True,
        height=480,
        column_config={
            " ": st.column_config.CheckboxColumn(required=False),
            "url": st.column_config.TextColumn("url"),
            "title": st.column_config.TextColumn("Title"),
            "tag": st.column_config.TextColumn("Tag path"),
            "published": st.column_config.TextColumn("Publication Date"),
            "tags": st.column_config.TextColumn("Extra tags (CSV)"),
            "highlight": st.column_config.TextColumn("Highlight", width="large"),
            "summary": st.column_config.TextColumn("Summary", width="large"),
        },
        disabled=[c for c in table.columns if c not in EDITABLE_COLS],
        key="table_editor"
    )

    _spacer, save_col, del_col = st.columns([5, 1, 1])

    prev_checked = set(int(i) for i in st.session_state.get("checked_ids", []))
    now_checked = set(edited.loc[edited[CHECK_COL] == True, "id"].astype(int).tolist())  # noqa: E712
    added = now_checked - prev_checked

    # Persist so the checkmarks are restored on the next run
    st.session_state.checked_ids = list(now_checked)

    # The most recently checked row wins
    if added:
        st.session_state.sel_id = int(next(iter(added)))
    elif st.session_state.get("sel_id") not in now_checked:
        # Fallbacks if the active id was unchecked or filtered out
        if now_checked:
            st.session_state.sel_id = int(next(iter(now_checked)))
        elif len(table) > 0:
            st.session_state.sel_id = int(table.iloc[0]["id"])

    with save_col:
        if st.button(":floppy_disk: Save", use_container_width=True, key="btn_save_edits"):
            updates = compute_updates(table, edited)
            if updates:
                db.update_snippets(conn, updates)
                st.toast(f"{len(updates)} snippet(s) updated.")
                st.rerun()
            else:
                st.toast("No changes detected.", icon="🤖")

    with del_col:
        if st.button("🗑️ Delete", use_container_width=True):
            to_delete = edited.loc[edited[CHECK_COL] == True, "id"].tolist()  # noqa: E712
            if not to_delete:
                st.toast("No rows checked.", icon="⚠️")
            else:
                db.delete_snippets(conn, to_delete)
                st.toast(f"{len(to_delete)} snippet(s) deleted.")
                st.rerun()


def render_detail_panel(view_df: pd.DataFrame) -> None:
    """Details and links (open, site search, text-fragment highlight) for the selected row."""
    if len(view_df) > 0 and "sel_id" in st.session_state:
        sel_id = int(st.session_state.sel_id)
        if sel_id in view_df["id"].values:
            row = view_df[view_df["id"] == sel_id].iloc[0]
            title = row.get("title", "No title")
            c1, c2, c3, c4 = st.columns([0.5, 0.5, 0.5, 0.5])
            url = str(row.get("url") or "")
            host = urlparse(url).netloc  # '' if the capture had no (absolute) URL
            with st.expander(f"{sel_id} - {title} ", expanded=True):
                if host:
                    c1.link_button("Open page", url)
                c2.button("Copy URL", on_click=lambda: st.session_state.setdefault("clip", row["url"]))
                if host:
                    c3.link_button("Site search", f'https://www.google.com/search?q=site:{host}')
                if host and row.get("highlight"):
                    frag = quote(str(row["highlight"]))
                    highlight_url = url.split("#")[0]  # URL without fragment
                    c4.link_button("Highlight", f'{highlight_url}#:~:text={frag}')

                st.markdown(f"**Tag:** `{row.get('tag_path', '')}`")
                st.markdown(f"**Title:** {row.get('title', '')}")
                st.code(str(row.get('published', '')), language="text")
                st.markdown("**Highlight**")
                st.write(row.get('highlight', ''))
                st.markdown("**Summary**")
                st.write(row.get('summary', ''))
        else:
            st.info("The selected snippet is not in the current filter result.")
    else:
        st.info("No snippets match this filter.")


def render_new_snippet_tab(conn: sqlite3.Connection) -> None:
    """Form for adding a snippet by hand."""
    st.subheader("Add a new snippet")
    col_a, col_b = st.columns([2, 1])
    with col_a:
        url_in = st.text_input("URL")
        title_in = st.text_input("Title")
        published_in = st.text_input("Publication Date")
        highlight_in = st.text_area("Highlighted text")
        summary_in = st.text_area("Summary")

    with col_b:
        default_tag = st.text_input("Tag path", value=st.session_state.active_tag)
        extra_tags = st.text_input("Extra tags (comma-separated)")
        if st.button("Save snippet", use_container_width=True):
            db.insert_snippet(conn, url_in, title_in, published_in, highlight_in, summary_in,
                              default_tag.strip().strip('/'), extra_tags)
            st.success("Snippet saved. Refresh to see it in the table.")
