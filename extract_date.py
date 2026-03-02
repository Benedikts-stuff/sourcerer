import re
import requests
from bs4 import BeautifulSoup
from w3lib.html import get_base_url
import extruct

from urllib.parse import urlparse
from dateutil import parser as dateparse
from dateutil import tz
from htmldate import find_date as hd_find_date

CANDIDATE_META_NAMES = [
    "article:published_time", "og:published_time", "parsely-pub-date",
    "pubdate", "publication_date", "dc.date", "dc.date.issued"
]
DATE_RE = re.compile(
    r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})'
    r'([ T]\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:?\d{2})?)?'
)

def _to_aware_utc_from_str(datestr: str):
    if not datestr:
        return None
    try:
        dtv = dateparse.parse(datestr)
        if dtv.tzinfo is None:
            dtv = dtv.replace(tzinfo=tz.UTC)
        return dtv.astimezone(tz.UTC)
    except Exception:
        return None

def _to_aware_utc_from_any(val):
    if isinstance(val, (list, tuple)) and val:
        val = val[0]
    return _to_aware_utc_from_str(val)

def _safe_get(url, timeout=15):
    try:
        o = urlparse(url)
        headers = {
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/127.0.0.0 Safari/537.36"),
            "Referer": f"{o.scheme}://{o.netloc}/",
            "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        r = requests.get(url, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r
    except Exception:
        return None

def extract_published(url, html=None):
    candidates = []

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
            candidates.append(("htmldate", "published", dt_pub, 0.90))
    except Exception:
        pass

    try:
        d_upd = hd_find_date(html if html else url, original_date=False)
        dt_upd = _to_aware_utc_from_str(d_upd)
        if dt_upd:
            candidates.append(("htmldate", "updated", dt_upd, 0.80))
    except Exception:
        pass

    try:
        data = extruct.extract(html, base_url=base, syntaxes=["json-ld", "microdata", "rdfa"])
    except Exception:
        data = {}

    def add_sd(item):
        for key in ("datePublished", "dateCreated", "dateModified"):
            if key in item:
                dtv = _to_aware_utc_from_any(item[key])
                if dtv:
                    if key in ("datePublished", "dateCreated"):
                        conf = 0.95
                    else:
                        conf = 0.85  # dateModified
                    candidates.append(("structured", key, dtv, conf))

    for block in data.get("json-ld", []) or []:
        t = block.get("@type")
        types = [t] if isinstance(t, str) else (t or [])
        if any(tt in ("Article", "NewsArticle", "BlogPosting") for tt in types):
            add_sd(block)

    for item in data.get("microdata", []) or []:
        t = item.get("type") or []
        if any("schema.org" in x and x.split("/")[-1] in ("Article", "NewsArticle", "BlogPosting") for x in t):
            add_sd(item.get("properties", {}))

    for item in data.get("rdfa", []) or []:
        add_sd(item.get("properties", {}))

    for time_el in soup.select('time[datetime]'):
        txt = time_el.get("datetime") or time_el.get_text(strip=True)
        dtv = _to_aware_utc_from_str(txt)
        if dtv:
            attr = time_el.get("itemprop") or "time"
            conf = 0.70 if attr == "time" else 0.75
            candidates.append(("semantic", attr, dtv, conf))

    for el in soup.select('[itemprop="datePublished"]'):
        txt = el.get("content") or el.get_text(strip=True)
        dtv = _to_aware_utc_from_str(txt)
        if dtv:
            candidates.append(("semantic", "datePublished", dtv, 0.75))

    for name in CANDIDATE_META_NAMES:
        for sel in (f'meta[name="{name}"]', f'meta[property="{name}"]'):
            for m in soup.select(sel):
                content = m.get("content")
                dtv = _to_aware_utc_from_str(content) if content else None
                if dtv:
                    candidates.append(("meta", name, dtv, 0.60))

    if not candidates:
        m = DATE_RE.search(soup.get_text(" ", strip=True))
        if m:
            dtv = _to_aware_utc_from_str(m.group(0))
            if dtv:
                candidates.append(("heuristic", "text", dtv, 0.30))

    if not candidates:
        return None, 0.0, []

    source_rank = {"structured": 3, "htmldate": 2, "semantic": 1, "meta": 0, "heuristic": -1}
    kind_rank = {"published": 3, "datePublished": 3, "dateCreated": 3, "updated": 2, "dateModified": 2}

    def _key(c):
        src, kind, dtv, conf = c
        return source_rank.get(src, -2), kind_rank.get(kind, 0), dtv.timestamp(), conf

    candidates.sort(key=_key, reverse=True)
    top = candidates[0]
    return top[2], top[3], candidates

#print((extract_published('https://www.freightwaves.com/news/borderlands-mexico-us-trade-with-mexico-tops-73b-in-june')[0]).date())