"""Đọc CSV publish từ Google Sheet (cột IMPORTFEED: Title, Author, URL, Date Created, Summary)."""
from __future__ import annotations

import csv
import io

import requests

from sources.rss import TIMEOUT, USER_AGENT, FetchResult

# Map theo tên cột (không theo vị trí); chấp nhận vài biến thể tên cột
COLUMNS = {
    "title": ("title", "tiêu đề"),
    "author": ("author", "tác giả"),
    "link": ("url", "link"),
    "published": ("date created", "date", "published", "ngày tạo"),
    "summary": ("summary", "description", "tóm tắt"),
}
BAD_PREFIXES = ("#n/a", "#ref!", "#error!", "#value!", "loading", "#name?")


def _bad(v: str) -> bool:
    return not v or v.strip().lower().startswith(BAD_PREFIXES)


def parse_csv(text: str) -> FetchResult:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return FetchResult(ok=False, error="sheet_empty")
    header = [h.strip().lower() for h in rows[0]]
    idx = {}
    for key, names in COLUMNS.items():
        for n in names:
            if n in header:
                idx[key] = header.index(n)
                break
    if "title" not in idx or "link" not in idx:
        return FetchResult(ok=False, error=f"sheet_bad_header: {rows[0][:6]}")
    entries = []
    for row in rows[1:]:
        get = lambda k: row[idx[k]].strip() if k in idx and idx[k] < len(row) else ""
        if _bad(get("title")) or _bad(get("link")):
            continue
        entries.append({
            "title": get("title"),
            "link": get("link"),
            "author": None if _bad(get("author")) else get("author"),
            "published": None if _bad(get("published")) else get("published"),
            "summary": "" if _bad(get("summary")) else get("summary"),
        })
    if not entries:
        return FetchResult(ok=False, error="sheet_no_valid_rows (#N/A / Loading...)")
    return FetchResult(ok=True, entries=entries)


def fetch(url: str, session=None) -> FetchResult:
    s = session or requests
    try:
        r = s.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException as e:
        return FetchResult(ok=False, error=f"network: {type(e).__name__}"[:300])
    if r.status_code != 200:
        return FetchResult(ok=False, http=r.status_code, error=f"http_{r.status_code}")
    r.encoding = "utf-8"
    res = parse_csv(r.text)
    res.http = 200
    return res
