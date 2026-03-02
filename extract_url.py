import re, json, datetime as dt
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from dateutil import parser as dateparse
# pip install extruct w3lib lxml
import extruct
from w3lib.html import get_base_url
from dateutil import parser as dateparse
from dateutil import tz

CANDIDATE_META_NAMES = [
    "article:published_time", "og:published_time", "parsely-pub-date",
    "pubdate", "publication_date", "dc.date", "dc.date.issued"
]
DATE_RE = re.compile(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})([ T]\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:?\d{2})?)?')


def _first_str(x):
    if isinstance(x, (list, tuple)) and x:
        return x[0]
    return x

def parse_dt(val):
    try:
        dtv = dateparse.parse(val)
        if not dtv:
            return None
        # fehlende TZ als UTC interpretieren (oder wähle hier deine Wunsch-TZ)
        if dtv.tzinfo is None:
            dtv = dtv.replace(tzinfo=tz.UTC)
        # immer nach UTC normalisieren
        return dtv.astimezone(tz.UTC)
    except Exception:
        return None

def extract_published(url, html=None):
    r = requests.get(url, timeout=15) if html is None else type("R", (), {"text": html, "url": url})
    html = r.text
    base = get_base_url(html, r.url)
    soup = BeautifulSoup(html, "lxml")

    candidates = []

    # 1) Structured data (JSON-LD/Microdata/RDFa)
    data = extruct.extract(html, base_url=base, syntaxes=["json-ld","microdata","rdfa"])
    def add_sd(item):
        for key in ("datePublished","dateCreated","dateModified"):
            if key in item:
                dtv = parse_dt(item[key])
                if dtv: candidates.append(("structured", key, dtv))
    for block in data.get("json-ld", []):
        t = block.get("@type")
        if not t: continue
        types = [t] if isinstance(t, str) else t
        if any(tt in ("Article","NewsArticle","BlogPosting") for tt in types):
            add_sd(block)
    for item in data.get("microdata", []):
        t = item.get("type") or []
        if any("schema.org" in x and x.split("/")[-1] in ("Article","NewsArticle","BlogPosting") for x in t):
            add_sd(item.get("properties", {}))
    for item in data.get("rdfa", []):
        props = item.get("properties", {})
        add_sd(props)

    # 2) <time> and itemprop
    for time_el in soup.select('time[datetime]'):
        txt = time_el.get("datetime") or time_el.get_text(strip=True)
        dtv = parse_dt(txt)
        if dtv:
            attr = time_el.get("itemprop") or "time"
            candidates.append(("semantic", attr, dtv))
    for el in soup.select('[itemprop="datePublished"]'):
        txt = el.get("content") or el.get_text(strip=True)
        dtv = parse_dt(txt)
        if dtv:
            candidates.append(("semantic", "datePublished", dtv))

    # 3) Meta tags
    for name in CANDIDATE_META_NAMES:
        for sel in (f'meta[name="{name}"]', f'meta[property="{name}"]'):
            for m in soup.select(sel):
                content = m.get("content")
                dtv = parse_dt(content) if content else None
                if dtv:
                    candidates.append(("meta", name, dtv))

    # 4) Heuristic from visible text (very weak)
    if not candidates:
        m = DATE_RE.search(soup.get_text(" ", strip=True))
        if m:
            dtv = parse_dt(m.group(0))
            if dtv:
                candidates.append(("heuristic", "text", dtv))

    # Rank & pick
    rank = {"structured":3, "semantic":2, "meta":1, "heuristic":0}
    candidates.sort(key=lambda x: (-rank[x[0]], x[2].timestamp()))
    if not candidates:
        return None, 0.0, []

    # Prefer datePublished over modified if both structured present
    for source, key, dtv in candidates:
        if source=="structured" and key in ("datePublished","dateCreated"):
            return dtv, 0.95, candidates

    # Else take top
    top = candidates[0]
    conf = {3:0.9, 2:0.75, 1:0.6, 0:0.3}[rank[top[0]]]
    return top[2], conf, candidates


print(extract_published("https://www.trucknews.com/transportation/truck-backups-creating-havoc-on-sarnia-streets/1003200543/"))