"""Lấy RSS/Atom trực tiếp: UA rõ ràng, timeout, thử lại, ETag/Last-Modified, nhận diện trang Cloudflare."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import feedparser
import requests

USER_AGENT = "SEO-Dashboard-Bot/1.0 (+https://bathanhn3.github.io/seo-dashboard/)"
TIMEOUT = (10, 20)
RETRY_WAITS = (2, 6)
RETRY_STATUS = {429, 500, 502, 503, 504}


@dataclass
class FetchResult:
    ok: bool
    http: int | None = None
    entries: list = field(default_factory=list)
    not_modified: bool = False
    etag: str | None = None
    last_modified: str | None = None
    error: str | None = None
    warning: str | None = None


def looks_like_challenge(body: bytes) -> bool:
    head = body[:4000].lower()
    return b"cf-chl" in head or b"just a moment" in head or b"challenge-platform" in head


def looks_like_feed(body: bytes) -> bool:
    head = body[:600].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return head.startswith(b"<?xml") or b"<rss" in head or b"<feed" in head or b"<rdf" in head


def parse_feed(body: bytes) -> FetchResult:
    if looks_like_challenge(body):
        return FetchResult(ok=False, error="blocked: Cloudflare challenge page")
    if not looks_like_feed(body):
        return FetchResult(ok=False, error="not_a_feed: " + body[:120].decode("utf-8", "replace").strip())
    parsed = feedparser.parse(body)
    if parsed.bozo and not parsed.entries:
        return FetchResult(ok=False, error=f"parse_error: {parsed.get('bozo_exception')}")
    warn = f"bozo: {parsed.get('bozo_exception')}" if parsed.bozo else None
    return FetchResult(ok=True, entries=list(parsed.entries), warning=warn)


def fetch(url: str, etag: str | None = None, last_modified: str | None = None, session=None) -> FetchResult:
    s = session or requests
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.5"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    last_err = None
    for attempt in range(len(RETRY_WAITS) + 1):
        try:
            r = s.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=True)
        except requests.RequestException as e:
            last_err = FetchResult(ok=False, error=f"network: {type(e).__name__}: {e}"[:300])
        else:
            if r.status_code == 304:
                return FetchResult(ok=True, http=304, not_modified=True, etag=etag, last_modified=last_modified)
            if r.status_code == 200:
                res = parse_feed(r.content)
                res.http = 200
                res.etag = r.headers.get("ETag")
                res.last_modified = r.headers.get("Last-Modified")
                return res
            if r.status_code == 403 and looks_like_challenge(r.content):
                return FetchResult(ok=False, http=403, error="blocked: Cloudflare challenge (403)")
            last_err = FetchResult(ok=False, http=r.status_code, error=f"http_{r.status_code}")
            if r.status_code == 429:
                return last_err  # tôn trọng giới hạn: bỏ qua lần này
            if r.status_code not in RETRY_STATUS:
                return last_err  # 403/404/410...: không thử lại
        if attempt < len(RETRY_WAITS):
            time.sleep(RETRY_WAITS[attempt])
    return last_err
