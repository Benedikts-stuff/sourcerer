"""Sourcerer: capture web highlights into a local, tag-organised SQLite knowledge base.

Modules:

* :mod:`sourcerer.config`  - data directory and file locations (``SOURCERER_DATA_DIR``)
* :mod:`sourcerer.db`      - SQLite schema and queries
* :mod:`sourcerer.tags`    - hierarchical tags and the active tag shared with the listener
* :mod:`sourcerer.dates`   - publication-date extraction from HTML
* :mod:`sourcerer.web`     - page fetching, title and full-text extraction, highlight links
* :mod:`sourcerer.llm`     - optional LLM summaries via Groq
* :mod:`sourcerer.capture` - background hotkey/mouse capture listener
* :mod:`sourcerer.filters` - snippet filtering for the dashboard
* :mod:`sourcerer.table`   - the dashboard's editable table
* :mod:`sourcerer.app`     - the Streamlit dashboard

Entry points: ``streamlit run main.py`` (dashboard) and ``python hotkey_listener.py``
(capture listener).
"""
