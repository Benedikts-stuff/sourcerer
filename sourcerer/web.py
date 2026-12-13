"""Fetching pages: request headers, title and full-text extraction, highlight links."""

from typing import Dict, Optional
from urllib.parse import quote, urlparse

import requests
import trafilatura
from bs4 import BeautifulSoup


def build_headers(url: str, ua: Optional[str] = None) -> Dict[str, str]:
    """Browser-like request headers for ``url`` (Referer is the site root)."""
    o = urlparse(url)
    referer = f"{o.scheme}://{o.netloc}/"
    return {
        "User-Agent": ua or (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/127.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
        # only advertise 'br' if a Brotli decoder is installed
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
        "Referer": referer,
        "DNT": "1",
    }


def extract_title_from_url(url: str) -> Optional[str]:
    """Fetch ``url`` and return its first non-empty ``<h1>``, else its ``<title>``.

    Returns ``None`` if the page cannot be fetched or has neither.
    """
    headers = build_headers(url)

    try:
        print("URL ", url)
        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        html = resp.text
    except Exception:
        html = None

    if html:
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        if h1:
            t = h1.get_text(" ", strip=True)
            print("Title h1", t)
            if t:
                return t

        if soup.title and soup.title.string:
            t = soup.title.string.strip()
            if t:
                print("Title <>", t)
                return t
    return None


def fetch_full_text(url: str) -> str:
    """Main text of the page at ``url`` via trafilatura ('' on failure)."""
    try:
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return ""
        extracted = trafilatura.extract(downloaded, include_comments=False, include_tables=False) or ""
        return extracted
    except Exception:
        return ""


def make_highlight_link(url: str, highlight: str) -> str:
    """URL with a text fragment (``#:~:text=``) that scrolls to and marks ``highlight``."""
    frag = quote(highlight)
    return f"{url}#:~:text={frag}"
