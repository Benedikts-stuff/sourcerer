<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <img src=".github/assets/banner-light.svg" alt="Sourcerer — Capture web highlights into a searchable knowledge base" width="100%">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Streamlit-1.48-FF4B4B?style=flat-square&logo=streamlit&logoColor=white" alt="Streamlit 1.48">
  <img src="https://img.shields.io/badge/SQLite-local-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite local">
  <img src="https://img.shields.io/badge/Groq-Llama%203.3%2070B-F55036?style=flat-square" alt="Groq Llama 3.3 70B">
  <img src="https://img.shields.io/badge/license-GPL--3.0-blue?style=flat-square" alt="License GPL-3.0">
</p>

<p align="center"><b>Toggle capture mode with a hotkey, highlight text in your browser, and Sourcerer files it with its URL, publication date, title and an optional LLM summary under a hierarchical tag.</b></p>

Useful passages from web articles get lost in bookmarks and open tabs. Sourcerer runs a small background listener on macOS and Windows: once capture mode is on, every text selection is stored together with the page URL, a ranked publication-date estimate, the page title and an optional LLM summary in a local SQLite database. A Streamlit dashboard lets you browse everything by tag tree, search, edit, jump back to the exact passage with text-fragment links, and export to Excel.

<p align="center"><img src=".github/assets/screenshot.png" alt="Sourcerer dashboard with tag tree, snippet table and detail pane (demo data)" width="85%"></p>
<p align="center"><i>The dashboard with the fictional demo data from <code>scripts/seed_demo_db.py</code>.</i></p>

## Highlights

- **One hotkey, then just select.** Ctrl+Cmd+K (macOS) or Alt+Q (Windows) toggles capture mode; each mouse release then copies the selection and reads the URL of the active tab (Chrome or Safari via AppleScript on macOS, the address bar on Windows). A worker thread does the slow part, so the capture itself stays quick.
- **Ranked publication-date detection.** Candidates from structured data (JSON-LD, microdata, RDFa), `htmldate`, `<time>` elements, seven `<meta>` tags and a regex fallback are ranked by source, kind and recency, each with a confidence score.
- **Enrichment without a cloud database.** Title from `<h1>`/`<title>`, full text via trafilatura, and an optional 3–5 sentence summary of the first 3,000 characters from Groq's Llama 3.3 70B. Everything else stays in a local SQLite file.
- **Hierarchical tags.** Paths such as `Research/ML/Retrieval` with per-level counts; the tag chosen in the sidebar is applied to new captures.
- **Dashboard and tests.** Keyword and capture-date filters, inline editing, `#:~:text=` links back to the highlighted passage, Excel export — and 75 offline unit tests, including headless dashboard tests with Streamlit's `AppTest`.

## Quickstart

Tested with Python 3.12.

```bash
git clone https://github.com/Benedikts-stuff/sourcerer.git
cd sourcerer
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Try the dashboard with fictional demo data (the seed script refuses to touch an existing database):

```bash
python scripts/seed_demo_db.py --data-dir demo_data
SOURCERER_DATA_DIR=demo_data streamlit run main.py
```

Capture for real — on macOS, allow your terminal under *Accessibility* and *Input Monitoring*, and allow it to control Chrome/Safari when asked:

```bash
export GROQ_API_KEY=...            # optional: enables LLM summaries
./start_sourcerer.sh               # dashboard on http://localhost:8501 + capture listener
```

On Windows, double-click `start_sourcerer.bat`. Or start the two parts yourself: `streamlit run main.py` and `python hotkey_listener.py`.

Run the tests (unittest, offline; uses the packages from `requirements.txt`):

```bash
python -m unittest discover -s tests
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `SOURCERER_DATA_DIR` | `./knowledge_store` | Directory for `knowledge.db`, `active_tag.json` and the Excel export |
| `SOURCERER_HOTKEY` | `<ctrl>+<cmd>+k` (macOS) / `<alt>+q` | Capture hotkey in pynput syntax |
| `GROQ_API_KEY` | unset | Enables summaries; without it snippets are saved without one |
| `SOURCERER_SUMMARY_LANG` | `en` | Summary language (`en` or `de`) |

## How it works

```mermaid
flowchart LR
    A["Hotkey: capture mode on"] --> B["Mouse release"]
    B --> C["Selection + active tab URL + active tag"]
    C --> D["Job queue"]
    D --> E["Worker"]
    E --> F["Publication date<br/>(structured data, htmldate, time, meta, regex)"]
    E --> G["Title (h1 / title)"]
    E --> H["Full text (trafilatura)"]
    H --> I["Groq LLM summary (optional)"]
    E --> J[("SQLite knowledge.db")]
    K["Streamlit dashboard"] <--> J
    K --> L["active_tag.json"]
    L --> C
```

The listener (`sourcerer/capture.py`) only copies the selection, reads the URL and the active tag, and queues a job; the worker thread fetches the page, extracts date, title and text, asks the LLM for a summary when a key is set, and inserts a row. The dashboard (`sourcerer/app.py`) reads and edits the same database and writes the active tag to `active_tag.json`, which the listener reads at capture time. `sourcerer/dates.py` keeps every date candidate with a confidence score (0.95 for structured-data `datePublished` down to 0.30 for the regex fallback) and picks the best by source rank (structured data > htmldate > `<time>`/itemprop > `<meta>` > regex), then published before modified, then the latest timestamp; `tests/test_dates.py` checks this on eight fictional HTML pages.

## Project structure

```text
main.py                  # dashboard entry point (streamlit run main.py)
hotkey_listener.py       # capture listener entry point
sourcerer/
  app.py                 # Streamlit dashboard
  capture.py             # hotkey, mouse, clipboard, URL capture and worker
  dates.py               # publication-date extraction
  web.py                 # title / full-text extraction, highlight links
  llm.py                 # optional Groq summaries (en/de prompts)
  db.py, config.py       # SQLite access and data location
  tags.py, filters.py, table.py  # tag tree, filtering, editable table
scripts/
  seed_demo_db.py        # fictional demo database
  migrate_add_published_column.py  # one-off upgrade for old databases
tests/                   # unittest suite and HTML fixtures
start_sourcerer.sh       # macOS launcher
start_sourcerer.bat      # Windows launcher
requirements.txt         # pinned dependencies
```

## Background

A personal knowledge-management side project (August 2025 – March 2026) for collecting and organising online sources while reading. Data stays local; only the first 3,000 characters of an article's text are sent to Groq, and only when `GROQ_API_KEY` is set.

## License

Released under the GPL-3.0 license — see [LICENSE](LICENSE).

<p align="center"><sub>Built by <a href="https://github.com/Benedikts-stuff">Benedikt Engel</a></sub></p>
