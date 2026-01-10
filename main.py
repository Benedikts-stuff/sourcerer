# === Smart Knowledge Snippet Collector (Single-DB + Hierarchische Tags) ===
# Funktionen:
# - Eine zentrale SQLite-DB (knowledge.db)
# - Hierarchische Tags (z. B. "Strategy/AI/Healthcare")
# - Tag-Baum in der Sidebar mit Counts
# - Auswahl eines aktiven Tags (Filter + Standard für neue Einträge)
# - Tabellen-View mit gekürzter, gut lesbarer Summary/Highlights
# - Suche (Keyword, Datum), Export nach Excel (gesamt/aktueller Filter)

import os
import sqlite3
import json
import datetime as dt
import urllib
from typing import Dict, List, Tuple

import pandas as pd
import streamlit as st
#from st_aggrid import AgGrid, GridOptionsBuilder, GridUpdateMode, JsCode

# ====== Einstellungen ======
ROOT_DIR = os.path.abspath("knowledge_store")
DB_PATH = os.path.join(ROOT_DIR, "knowledge.db")
ACTIVE_TAG_FILE = os.path.join(ROOT_DIR, "active_tag.json")

os.makedirs(ROOT_DIR, exist_ok=True)

DB_SCHEMA = '''
CREATE TABLE IF NOT EXISTS snippets (
    id INTEGER PRIMARY KEY,
    url TEXT,
    title TEXT,
    published TIMESTAMP,
    highlight TEXT,
    summary TEXT,
    tag_path TEXT,       -- hierarchischer Haupt-Tag, z. B. "Strategy/AI/Healthcare"
    tags TEXT,           -- optionale zusätzliche, kommagetrennte Tags
    created TIMESTAMP
)
'''

# ====== DB Helpers ======
def save_active_tag(tag: str):
    with open(ACTIVE_TAG_FILE, "w") as f:
        json.dump({"active_tag": tag}, f)

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(DB_SCHEMA)
    conn.commit()
    return conn


def load_df(conn) -> pd.DataFrame:
    try:
        df = pd.read_sql_query(
            "SELECT id, title, url, published, highlight, summary, tag_path, tags, created FROM snippets ORDER BY created DESC",
            conn,
        )
    except Exception:
        df = pd.DataFrame(columns=["id","title", "published","url","highlight","summary","tag_path","tags","created"])
    return df


def insert_snippet(conn, url: str, title: str, published: str, highlight: str, summary: str, tag_path: str, tags: str):
    conn.execute(
        "INSERT INTO snippets (url, title, published, highlight, summary, tag_path, tags, created) VALUES (?,?,?,?,?,?,?,?)",
        (url, title, published, highlight, summary, tag_path, tags, dt.datetime.now()),
    )
    conn.commit()

# ====== Tag-Baum ======

def build_tag_tree(paths: List[str]) -> Dict:
    tree: Dict = {}
    for p in [x for x in paths if x]:
        parts = [s for s in p.split('/') if s]
        node = tree
        for part in parts:
            node = node.setdefault(part, {})
    return tree


def collect_path_counts(df: pd.DataFrame) -> Dict[str, int]:
    counts: Dict[str,int] = {}
    for p in df.get('tag_path', pd.Series(dtype=str)).fillna(''):
        if not p:
            counts['(ohne Tag)'] = counts.get('(ohne Tag)', 0) + 1
            continue
        parts = [s for s in p.split('/') if s]
        # kumulative Pfade zählen (Root/Root/Sub)
        acc = []
        for part in parts:
            acc.append(part)
            key = '/'.join(acc)
            counts[key] = counts.get(key, 0) + 1
    return counts


def list_all_paths(tree: Dict) -> List[str]:
    res: List[str] = []
    def dfs(prefix: List[str], node: Dict):
        if not node:
            return
        for k, v in node.items():
            path = '/'.join(prefix + [k])
            res.append(path)
            dfs(prefix + [k], v)
    dfs([], tree)
    return sorted(res)


def render_tree_markdown(tree: Dict, counts: Dict[str,int], level: int = 0) -> str:
    lines = []
    def _rec(n: Dict, prefix: List[str], depth: int):
        for name, child in sorted(n.items()):
            path = '/'.join(prefix + [name])
            cnt = counts.get(path, 0)
            lines.append(('    ' * depth) + f"- **{name}** ({cnt})")
            _rec(child, prefix + [name], depth + 1)
    _rec(tree, [], 0)
    if not lines:
        lines = ["*(noch keine Tags)*"]
    return "\n".join(lines)

# ====== UI State ======
if 'active_tag' not in st.session_state:
    st.session_state.active_tag = ''  # leer = alle

st.set_page_config(page_title="Knowledge Snippets", layout="wide")
st.title("Knowledge Snippets – Tags & Overview")

conn = get_conn()
df_all = load_df(conn)

# Filterwerte aus session_state holen (werden durch Widgets gesetzt)
date_range = st.session_state.get("date_range", [])
keyword = st.session_state.get("keyword", "")
active_tag = st.session_state.active_tag

# view_df bauen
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

# --- KPIs / Kennzahlen ---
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


# --- Tabs: Browse / Detail / Neu ---
#st.tabs([" "])
# Wenn ich Detail tab will hier einfügen
tab_browse, tab_new = st.tabs(["Browse", "Manual New Snippet"])

if "visibility" not in st.session_state:
    st.session_state.visibility = "visible"
    st.session_state.disabled = False

# ====== Sidebar: Tag-Baum & Steuerung ======
with st.sidebar:
    with st.expander("📚 Tag‑Baum", expanded=True):
        tree = build_tag_tree(df_all.get('tag_path', pd.Series(dtype=str)).fillna('').tolist())
        counts = collect_path_counts(df_all)
        st.markdown(render_tree_markdown(tree, counts))

    # Live-Suche über Tag-Pfade
    all_paths = [p for p in list_all_paths(tree)]

    active = st.selectbox(
        "Aktiver Tag",
        options=["(alle)"] + (["(ohne Tag)"] if '(ohne Tag)' in counts else []) + all_paths,
        index=0,
    )
    st.session_state.active_tag = '' if active == '(alle)' else ('' if active == '(ohne Tag)' else active)

    # für dein Hotkey-Script weiterhin persistieren
    save_active_tag(st.session_state.active_tag or "")

    st.caption("Optional: neuen Pfad setzen")
    new_tag_path = st.text_input("z. B. Strategy/AI/Healthcare")
    if st.button("➕ Aktiven Tag auf neuen Pfad setzen", use_container_width=True) and new_tag_path.strip():
        st.session_state.active_tag = new_tag_path.strip().strip('/')
        st.success(f"Aktiver Tag ist jetzt: {st.session_state.active_tag}")
        save_active_tag(st.session_state.active_tag or "")

def _short(s: str, n: int) -> str:
    if pd.isna(s) or not s:
        return ""
    s = str(s)
    return s if len(s) <= n else s[:n] + " …"


with tab_browse:
    left, right = st.columns([2, 1], gap="large")
    with left:
        # ====== Filter, Suche, Export ======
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
                if st.button("📤 Export Excel"):
                    # Filter anwenden (falls nicht export_all)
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
                    out_path = os.path.join(ROOT_DIR, 'snippets_export.xlsx')
                    df_export.to_excel(out_path, index=False)
                    st.success(f"Export gespeichert: {out_path}")
                with c5:
                    if st.button("↻", key="btn_refresh", use_container_width=True):
                        st.rerun()


    # ====== Tabellen-Ansicht ======
        # Filter anwenden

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


        # Übersichtsliste mit gekürzten Feldern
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

        # … nachdem du 'pretty' gebaut hast
        pretty = pretty.copy()

        # Checkbox-Spalte sicherstellen
        if " " not in pretty.columns:
            pretty.insert(0, " ", False)

        # IDs sauber als int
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

        # Lösch-Button unten
        spacer,save_col,del_col = st.columns([5,1,1])

        # Vorbelegung aus Session-State (WICHTIG!)
        prev_checked = set(int(i) for i in st.session_state.get("checked_ids", []))
        pretty[" "] = pretty["id"].isin(prev_checked)

        now_checked = set(edited.loc[edited[" "] == True, "id"].astype(int).tolist())
        added = now_checked - prev_checked
        removed = prev_checked - now_checked

        # Persistieren – damit die Häkchen beim nächsten Run wieder gesetzt sind
        st.session_state.checked_ids = list(now_checked)

        # Zuletzt angeklickte Zeile gewinnt
        if added:
            st.session_state.sel_id = int(next(iter(added)))
        elif st.session_state.get("sel_id") not in now_checked:
            # Fallbacks, falls aktive ID abgewählt/weggefiltert wurde
            if now_checked:
                st.session_state.sel_id = int(next(iter(now_checked)))
            elif len(pretty) > 0:
                st.session_state.sel_id = int(pretty.iloc[0]["id"])
        # KEIN st.rerun() nötig


        with save_col:
            if st.button(":floppy_disk: speichern", use_container_width=True, key="btn_save_edits"):
                # Vorher/Nachher vergleichen und nur geänderte Zeilen updaten
                before = pretty.set_index("id")
                after  = edited.set_index("id")
                common_ids = before.index.intersection(after.index)

                updates = []
                for _id in common_ids:
                    rb = before.loc[_id]
                    ra = after.loc[_id]

                    new_url = (ra.get("url") or "").strip()
                    new_title = (ra.get("title") or "").strip()
                    new_tag   = (ra.get("tag") or "").strip().strip("/")        # mappt zurück auf tag_path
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
                    for (_id, url, t, published, tag_path, tags_csv, high, summ) in updates:
                        conn.execute(
                            "UPDATE snippets SET url=?, title=?, published=?, tag_path=?, tags=?, highlight=?, summary=? WHERE id=?",
                            (url, t, published, tag_path, tags_csv, high, summ, int(_id)),
                        )
                    conn.commit()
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
                    conn.executemany("DELETE FROM snippets WHERE id = ?", [(int(i),) for i in to_delete])
                    conn.commit()
                    st.toast(f"{len(to_delete)} Eintrag/Einträge gelöscht.")
                    st.rerun()


# ====== Detailansicht ======
#with tab_detail:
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
                        frag = urllib.parse.quote(str(row["highlight"]))
                        highlight_url = row["url"].split("#")[0]  # URL ohne Fragment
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

# ====== Neues Snippet manuell hinzufügen ======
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
            insert_snippet(conn, url_in, title_in, published_in, highlight_in, summary_in, default_tag.strip().strip('/'), extra_tags)
            st.success("Snippet gespeichert. Bitte aktualisieren.")

# Hinweis: Die Hotkey-Integration (Strg+P) aus deinem Background-Script kann diesen DB_PATH verwenden,
# wobei der aktive Tag hier im UI entschieden wird. Optional können wir eine kleine REST-Bridge oder
# eine Shared-Config (z. B. JSON-Datei) bauen, damit das Background-Script den zuletzt gewählten
# active_tag automatisch übernimmt.
