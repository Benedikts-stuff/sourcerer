"""Streamlit dashboard: browse, filter, edit and export captured snippets."""

from urllib.parse import quote

import pandas as pd
import streamlit as st

from sourcerer import config, db, tags


def _short(s: str, n: int) -> str:
    if pd.isna(s) or not s:
        return ""
    s = str(s)
    return s if len(s) <= n else s[:n] + " …"


def main() -> None:
    """Render the dashboard (called on every Streamlit rerun)."""
    # ====== UI State ======
    if 'active_tag' not in st.session_state:
        st.session_state.active_tag = ''  # empty = all

    st.set_page_config(page_title="Knowledge Snippets", layout="wide")
    st.title("Knowledge Snippets – Tags & Overview")

    conn = db.connect()
    df_all = db.load_snippets(conn)

    date_range = st.session_state.get("date_range", [])
    keyword = st.session_state.get("keyword", "")
    active_tag = st.session_state.active_tag

    # build view_df
    view_df = df_all.copy()
    if active_tag:
        view_df = view_df[view_df['tag_path'].fillna('').str.startswith(active_tag)]
    if date_range and len(date_range) == 2:
        start = pd.to_datetime(date_range[0])
        end = pd.to_datetime(date_range[1]) + pd.Timedelta(days=1)
        view_df = view_df[(pd.to_datetime(view_df['created']) >= start) & (pd.to_datetime(view_df['created']) < end)]
    if keyword:
        kw = keyword.lower()
        mask = (
            view_df['title'].fillna('').str.lower().str.contains(kw) |
            view_df['published'].fillna('').str.lower().str.contains(kw) |
            view_df['highlight'].fillna('').str.lower().str.contains(kw) |
            view_df['summary'].fillna('').str.lower().str.contains(kw) |
            view_df['url'].fillna('').str.lower().str.contains(kw)
        )
        view_df = view_df[mask]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Snippets", len(view_df))

    _created = pd.to_datetime(view_df["created"])
    if date_range and len(date_range) == 2:
        count = len(view_df)
        label = f"Snippets ({date_range[0]}–{date_range[1]})"
    else:
        since = pd.Timestamp.today() - pd.Timedelta(days=7)
        count = (_created >= since).sum()
        label = "Letzte 7 Tage"

    k2.metric(label, count)
    k3.metric("Distinct Tags", view_df["tag_path"].fillna("").nunique())
    k4.metric("Ohne Tag", (view_df["tag_path"].fillna("")=="").sum())


    # --- Tabs: Browse / New ---
    tab_browse, tab_new = st.tabs(["Browse", "Manual New Snippet"])

    if "visibility" not in st.session_state:
        st.session_state.visibility = "visible"
        st.session_state.disabled = False

    # ====== Sidebar: tag tree & controls ======
    with st.sidebar:
        with st.expander("Tag‑Baum", expanded=True):
            tree = tags.build_tag_tree(df_all.get('tag_path', pd.Series(dtype=str)).fillna('').tolist())
            counts = tags.collect_path_counts(df_all)
            st.markdown(tags.render_tree_markdown(tree, counts))

        all_paths = [p for p in tags.list_all_paths(tree)]

        active = st.selectbox(
            "Aktiver Tag",
            options=["(alle)"] + (["(ohne Tag)"] if '(ohne Tag)' in counts else []) + all_paths,
            index=0,
        )
        st.session_state.active_tag = '' if active == '(alle)' else ('' if active == '(ohne Tag)' else active)

        tags.save_active_tag(st.session_state.active_tag or "")

        st.caption("Optional: neuen Pfad setzen")
        new_tag_path = st.text_input("z. B. Strategy/AI/Healthcare")
        if st.button("➕ Aktiven Tag auf neuen Pfad setzen", use_container_width=True) and new_tag_path.strip():
            st.session_state.active_tag = new_tag_path.strip().strip('/')
            st.success(f"Aktiver Tag ist jetzt: {st.session_state.active_tag}")
            tags.save_active_tag(st.session_state.active_tag or "")

    with tab_browse:
        left, right = st.columns([2, 1], gap="large")
        with left:
            col_filters = st.container()
            with col_filters:
                c1, c2, c3, c4, c5= st.columns([2,2,2,1,0.5])
                with c1:
                    keyword = st.text_input("",
                    label_visibility="collapsed",
                    disabled=st.session_state.disabled,
                    placeholder= 'Keyword Search',
                )
                with c2:
                    date_range = st.date_input(" ", [], label_visibility="collapsed", key="date_range")
                with c3:
                    export_all = st.checkbox("Gesamte DB exportieren", value=False)
                with c4:
                    if st.button("Export Excel"):
                        df_export = df_all.copy()
                        if not export_all:
                            if st.session_state.active_tag:
                                df_export = df_export[df_export['tag_path'].fillna('').str.startswith(st.session_state.active_tag)]
                            if date_range and len(date_range) == 2:
                                start = pd.to_datetime(date_range[0])
                                end = pd.to_datetime(date_range[1]) + pd.Timedelta(days=1)
                                df_export = df_export[(pd.to_datetime(df_export['created']) >= start) & (pd.to_datetime(df_export['created']) < end)]
                            if keyword:
                                kw = keyword.lower()
                                mask = (
                                    df_export['title'].fillna('').str.lower().str.contains(kw) |
                                    df_export['published'].fillna('').str.lower().str.contains(kw) |
                                    df_export['highlight'].fillna('').str.lower().str.contains(kw) |
                                    df_export['summary'].fillna('').str.lower().str.contains(kw) |
                                    df_export['url'].fillna('').str.lower().str.contains(kw)
                                )
                                df_export = df_export[mask]
                        out_path = config.export_path()
                        df_export.to_excel(out_path, index=False)
                        st.success(f"Export gespeichert: {out_path}")
                    with c5:
                        if st.button("↻", key="btn_refresh", use_container_width=True):
                            st.rerun()


            if st.session_state.active_tag:
                view_df = view_df[view_df['tag_path'].fillna('').str.startswith(st.session_state.active_tag)]
            if date_range and len(date_range) == 2:
                start = pd.to_datetime(date_range[0])
                end = pd.to_datetime(date_range[1]) + pd.Timedelta(days=1)
                view_df = view_df[(pd.to_datetime(view_df['created']) >= start) & (pd.to_datetime(view_df['created']) < end)]
            if keyword:
                kw = keyword.lower()
                mask = (
                    view_df['title'].fillna('').str.lower().str.contains(kw) |
                    view_df['published'].fillna('').str.lower().str.contains(kw) |
                    view_df['highlight'].fillna('').str.lower().str.contains(kw) |
                    view_df['summary'].fillna('').str.lower().str.contains(kw) |
                    view_df['url'].fillna('').str.lower().str.contains(kw)
                )
                view_df = view_df[mask]


            pretty = pd.DataFrame({
                "id": view_df.get("id", pd.Series(dtype=int)),
                "tag": view_df.get("tag_path", pd.Series(dtype=str)).fillna(""),
                "title": view_df.get("title", pd.Series(dtype=str)).fillna(""),
                "published": view_df.get("published", pd.Series(dtype=str)),
                "url": view_df.get("url", pd.Series(dtype=str)).fillna(""),
                "highlight": view_df.get("highlight", pd.Series(dtype=str)).fillna("").apply(lambda x: _short(x, 160)),
                "summary": view_df.get("summary", pd.Series(dtype=str)).fillna("").apply(lambda x: _short(x, 320)),
                "tags": view_df.get("tags", pd.Series(dtype=str)).fillna(""),
                "created": view_df.get("created", pd.Series(dtype=str)),
            })

            pretty = pretty.copy()
            if " " not in pretty.columns:
                pretty.insert(0, " ", False)
            else:
                pretty = pretty[[" "] + [c for c in pretty.columns if c != " "]]

            pretty = pretty.copy()

            if " " not in pretty.columns:
                pretty.insert(0, " ", False)

            if not pretty["id"].empty:
                pretty["id"] = pretty["id"].astype(int)

            EDITABLE_COLS = [" ", "title", "url", "tag","published", "tags", "highlight", "summary", ]

            edited = st.data_editor(
                pretty,
                hide_index=True,
                use_container_width=True,
                height=480,
                column_config={
                    " ": st.column_config.CheckboxColumn(required=False),
                    "url": st.column_config.TextColumn("url"),
                    "title": st.column_config.TextColumn("Titel"),
                    "tag": st.column_config.TextColumn("Tag-Pfad"),
                    "published": st.column_config.TextColumn("Publication Date"),
                    "tags": st.column_config.TextColumn("Zusätzliche Tags (CSV)"),
                    "highlight": st.column_config.TextColumn("Highlight"),
                    "summary": st.column_config.TextColumn("Summary"),
                },
                disabled=[c for c in pretty.columns if c not in EDITABLE_COLS],
                key="table_editor"
            )

            spacer,save_col,del_col = st.columns([5,1,1])

            prev_checked = set(int(i) for i in st.session_state.get("checked_ids", []))
            pretty[" "] = pretty["id"].isin(prev_checked)

            now_checked = set(edited.loc[edited[" "] == True, "id"].astype(int).tolist())
            added = now_checked - prev_checked
            removed = prev_checked - now_checked

            # Persist so the checkmarks are restored on the next run
            st.session_state.checked_ids = list(now_checked)

            # The most recently checked row wins
            if added:
                st.session_state.sel_id = int(next(iter(added)))
            elif st.session_state.get("sel_id") not in now_checked:
                # Fallbacks if the active id was unchecked or filtered out
                if now_checked:
                    st.session_state.sel_id = int(next(iter(now_checked)))
                elif len(pretty) > 0:
                    st.session_state.sel_id = int(pretty.iloc[0]["id"])


            with save_col:
                if st.button(":floppy_disk: speichern", use_container_width=True, key="btn_save_edits"):
                    # Compare before/after and only update changed rows
                    before = pretty.set_index("id")
                    after  = edited.set_index("id")
                    common_ids = before.index.intersection(after.index)

                    updates = []
                    for _id in common_ids:
                        rb = before.loc[_id]
                        ra = after.loc[_id]

                        new_url = (ra.get("url") or "").strip()
                        new_title = (ra.get("title") or "").strip()
                        new_tag   = (ra.get("tag") or "").strip().strip("/")
                        new_published = (ra.get("published") or "").strip()
                        new_tags  = (ra.get("tags") or "").strip()
                        new_high  = (ra.get("highlight") or "")
                        new_sum   = (ra.get("summary") or "")

                        changed = (
                            new_url != (rb.get("url") or "") or
                            new_title != (rb.get("title") or "") or
                            new_published != (rb.get("published") or "") or
                            new_tag   != (rb.get("tag") or "")   or
                            new_tags  != (rb.get("tags") or "")  or
                            new_high  != (rb.get("highlight") or "") or
                            new_sum   != (rb.get("summary") or "")
                        )
                        if changed:
                            updates.append((_id, new_url, new_title, new_published, new_tag, new_tags, new_high, new_sum))

                    if updates:
                        db.update_snippets(conn, updates)
                        st.toast(f"{len(updates)} Eintrag/Einträge aktualisiert.")
                        st.rerun()
                    else:
                        st.toast("Keine Änderungen erkannt.", icon="🤖")

            with del_col:
                if st.button("🗑️ Löschen", use_container_width=True):
                    to_delete = edited.loc[edited[" "] == True, "id"].tolist()
                    if not to_delete:
                        st.toast("Keine Zeilen angehakt.", icon="⚠️")
                    else:
                        db.delete_snippets(conn, to_delete)
                        st.toast(f"{len(to_delete)} Eintrag/Einträge gelöscht.")
                        st.rerun()


    # ====== Detail view ======
        with right:
            if len(view_df) > 0 and "sel_id" in st.session_state:
                sel_id = int(st.session_state.sel_id)
                if sel_id in view_df["id"].values:
                    row = view_df[view_df["id"] == sel_id].iloc[0]
                    title = row.get("title", "Kein Titel")
                    c1, c2, c3, c4 = st.columns([0.5, 0.5, 0.5, 0.5])
                    with st.expander(f"{sel_id} - {title} ", expanded=True):
                        c1.link_button("Seite öffnen", row["url"])
                        c2.button("URL kopieren", on_click=lambda: st.session_state.setdefault("clip", row["url"]))
                        c3.link_button("Suche", f'https://www.google.com/search?q=site:{row["url"].split("/")[2]}')
                        if row.get("highlight"):
                            frag = quote(str(row["highlight"]))
                            highlight_url = row["url"].split("#")[0]  # URL without fragment
                            c4.link_button("Highlight", f'{highlight_url}#:~:text={frag}')

                        st.markdown(f"**Tag:** `{row.get('tag_path', '')}`")
                        st.markdown(f"**Titel:** {row.get('title', '')}")
                        st.code(str(row.get('published', '')), language="text")
                        st.markdown("**Highlight**");
                        st.write(row.get('highlight', ''))
                        st.markdown("**Summary**");
                        st.write(row.get('summary', ''))
                else:
                    st.info("Der aktuell gewählte Eintrag ist im Filterergebnis nicht mehr vorhanden.")
            else:
                st.info("Keine Einträge für diesen Filter.")

    # ====== Add a snippet manually ======
    with tab_new:
        st.subheader("Neues Snippet hinzufügen")
        col_a, col_b = st.columns([2,1])
        with col_a:
            url_in = st.text_input("URL")
            title_in = st.text_input("Titel")
            published_in = st.text_input("Publication Date")
            highlight_in = st.text_area("Markierter Text")
            summary_in = st.text_area("Zusammenfassung (einfügen oder später automatisch) ")

        with col_b:
            default_tag = st.text_input("Tag-Pfad", value=st.session_state.active_tag)
            extra_tags = st.text_input("Zusätzliche Tags (kommagetrennt)")
            if st.button("Speichern (manuell)", use_container_width=True):
                db.insert_snippet(conn, url_in, title_in, published_in, highlight_in, summary_in, default_tag.strip().strip('/'), extra_tags)
                st.success("Snippet gespeichert. Bitte aktualisieren.")
