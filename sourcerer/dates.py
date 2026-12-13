"""Publication-date extraction for web pages.

:func:`extract_published` collects date *candidates* from several independent
signals and returns the best one. Confidence per signal:

* 0.95 - structured data (JSON-LD, microdata, RDFa) ``datePublished`` / ``dateCreated``
* 0.85 - structured data ``dateModified``
* 0.90 - ``htmldate`` original publication date
* 0.80 - ``htmldate`` last-update date
* 0.75 - ``<time itemprop=...>`` and ``[itemprop="datePublished"]`` elements
* 0.70 - plain ``<time datetime=...>`` elements
* 0.60 - publication ``<meta>`` tags (see :data:`CANDIDATE_META_NAMES`)
* 0.30 - first date-like string in the page text (regex fallback)

The regex heuristic only runs when no other signal produced a candidate.
Candidates are ranked by source (structured > htmldate > semantic > meta >
heuristic), then by kind (published/created before updated/modified), then by
the most recent timestamp and finally by confidence.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import extruct
import requests
from bs4 import BeautifulSoup
from dateutil import parser as dateparse
from dateutil import tz
from htmldate import find_date as hd_find_date
from w3lib.html import get_base_url

#: A date candidate: (source, kind, timestamp in UTC, confidence).
Candidate = Tuple[str, str, datetime, float]

CANDIDATE_META_NAMES = [
    "article:published_time", "og:published_time", "parsely-pub-date",
    "pubdate", "publication_date", "dc.date", "dc.date.issued"
]
DATE_RE = re.compile(
    r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})'
    r'([ T]\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:?\d{2})?)?'
)

# Confidence assigned to each kind of signal.
CONF_STRUCTURED_PUBLISHED = 0.95
CONF_STRUCTURED_MODIFIED = 0.85
CONF_HTMLDATE_PUBLISHED = 0.90
CONF_HTMLDATE_UPDATED = 0.80
CONF_SEMANTIC_ITEMPROP = 0.75
CONF_SEMANTIC_TIME = 0.70
CONF_META = 0.60
CONF_HEURISTIC = 0.30

STRUCTURED_DATE_KEYS = ("datePublished", "dateCreated", "dateModified")
ARTICLE_TYPES = ("Article", "NewsArticle", "BlogPosting")

# Ranking used to pick the best candidate (higher wins).
SOURCE_RANK = {"structured": 3, "htmldate": 2, "semantic": 1, "meta": 0, "heuristic": -1}
KIND_RANK = {"published": 3, "datePublished": 3, "dateCreated": 3, "updated": 2, "dateModified": 2}

# Headers for the page request (kept separate from sourcerer.web.build_headers).
_REQUEST_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
               "AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/127.0.0.0 Safari/537.36")
_REQUEST_ACCEPT_LANGUAGE = "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7"


def _to_aware_utc_from_str(datestr: Optional[str]) -> Optional[datetime]:
    """Parse ``datestr`` into a timezone-aware UTC datetime (naive values are taken as UTC)."""
    if not datestr:
        return None
    try:
        dtv = dateparse.parse(datestr)
        if dtv.tzinfo is None:
            dtv = dtv.replace(tzinfo=tz.UTC)
        return dtv.astimezone(tz.UTC)
    except Exception:
        return None


def _to_aware_utc_from_any(val: Any) -> Optional[datetime]:
    """Like :func:`_to_aware_utc_from_str`, but uses the first element of a list/tuple."""
    if isinstance(val, (list, tuple)) and val:
        val = val[0]
    return _to_aware_utc_from_str(val)


def _safe_get(url: str, timeout: int = 15) -> Optional[requests.Response]:
    """GET ``url`` with browser-like headers; return ``None`` on any error."""
    try:
        o = urlparse(url)
        headers = {
            "User-Agent": _REQUEST_UA,
            "Referer": f"{o.scheme}://{o.netloc}/",
            "Accept-Language": _REQUEST_ACCEPT_LANGUAGE,
        }
        r = requests.get(url, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r
    except Exception:
        return None


def _structured_candidates(item: Dict[str, Any]) -> List[Candidate]:
    """Date candidates from a schema.org item (JSON-LD block or microdata/RDFa properties)."""
    found: List[Candidate] = []
    for key in STRUCTURED_DATE_KEYS:
        if key in item:
            dtv = _to_aware_utc_from_any(item[key])
            if dtv:
                if key in ("datePublished", "dateCreated"):
                    conf = CONF_STRUCTURED_PUBLISHED
                else:
                    conf = CONF_STRUCTURED_MODIFIED  # dateModified
                found.append(("structured", key, dtv, conf))
    return found


def _rank_key(c: Candidate) -> Tuple[int, int, float, float]:
    src, kind, dtv, conf = c
    return SOURCE_RANK.get(src, -2), KIND_RANK.get(kind, 0), dtv.timestamp(), conf


def extract_published(
    url: str, html: Optional[str] = None
) -> Tuple[Optional[datetime], float, List[Candidate]]:
    """Estimate the publication date of a web page.

    Args:
        url: Page URL. It is fetched only when ``html`` is not given; it is also
            used as the base URL for structured-data extraction.
        html: Page HTML, if already available (no network access then).

    Returns:
        ``(best_datetime_utc, confidence, ranked_candidates)``, or
        ``(None, 0.0, [])`` if the page cannot be fetched or contains no date.
    """
    candidates: List[Candidate] = []

    if html is None:
        r = _safe_get(url)
        if not r:
            return None, 0.0, []
        html = r.text
        final_url = r.url
    else:
        final_url = url

    base = get_base_url(html, final_url)
    soup = BeautifulSoup(html, "lxml")

    try:
        d_pub = hd_find_date(html if html else url, original_date=True)
        dt_pub = _to_aware_utc_from_str(d_pub)
        if dt_pub:
            candidates.append(("htmldate", "published", dt_pub, CONF_HTMLDATE_PUBLISHED))
    except Exception:
        pass

    try:
        d_upd = hd_find_date(html if html else url, original_date=False)
        dt_upd = _to_aware_utc_from_str(d_upd)
        if dt_upd:
            candidates.append(("htmldate", "updated", dt_upd, CONF_HTMLDATE_UPDATED))
    except Exception:
        pass

    try:
        data = extruct.extract(html, base_url=base, syntaxes=["json-ld", "microdata", "rdfa"])
    except Exception:
        data = {}

    for block in data.get("json-ld", []) or []:
        t = block.get("@type")
        types = [t] if isinstance(t, str) else (t or [])
        if any(tt in ARTICLE_TYPES for tt in types):
            candidates.extend(_structured_candidates(block))

    for item in data.get("microdata", []) or []:
        t = item.get("type") or []
        if any("schema.org" in x and x.split("/")[-1] in ARTICLE_TYPES for x in t):
            candidates.extend(_structured_candidates(item.get("properties", {})))

    for item in data.get("rdfa", []) or []:
        candidates.extend(_structured_candidates(item.get("properties", {})))

    for time_el in soup.select('time[datetime]'):
        txt = time_el.get("datetime") or time_el.get_text(strip=True)
        dtv = _to_aware_utc_from_str(txt)
        if dtv:
            attr = time_el.get("itemprop") or "time"
            conf = CONF_SEMANTIC_TIME if attr == "time" else CONF_SEMANTIC_ITEMPROP
            candidates.append(("semantic", attr, dtv, conf))

    for el in soup.select('[itemprop="datePublished"]'):
        txt = el.get("content") or el.get_text(strip=True)
        dtv = _to_aware_utc_from_str(txt)
        if dtv:
            candidates.append(("semantic", "datePublished", dtv, CONF_SEMANTIC_ITEMPROP))

    for name in CANDIDATE_META_NAMES:
        for sel in (f'meta[name="{name}"]', f'meta[property="{name}"]'):
            for m in soup.select(sel):
                content = m.get("content")
                dtv = _to_aware_utc_from_str(content) if content else None
                if dtv:
                    candidates.append(("meta", name, dtv, CONF_META))

    if not candidates:
        m = DATE_RE.search(soup.get_text(" ", strip=True))
        if m:
            dtv = _to_aware_utc_from_str(m.group(0))
            if dtv:
                candidates.append(("heuristic", "text", dtv, CONF_HEURISTIC))

    if not candidates:
        return None, 0.0, []

    candidates.sort(key=_rank_key, reverse=True)
    top = candidates[0]
    return top[2], top[3], candidates
