"""Chuẩn hoá dữ liệu bài viết: URL, ngày giờ, tiêu đề, tóm tắt."""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dateutil import parser as dateparser
from dateutil import tz

TRACKING_PARAMS = {
    "fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "ref", "ref_src",
    "igshid", "yclid", "_hsenc", "_hsmi", "mkt_tok",
}
TITLE_MAX = 200
SUMMARY_MAX = 300

_APPEARED_RE = re.compile(r"\s*(The post|Bài viết)\s.+?(appeared first on|xuất hiện đầu tiên).*$", re.I | re.S)
_WS_RE = re.compile(r"\s+")


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "iframe", "svg"}
    BLOCK = {"p", "br", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag in self.BLOCK:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def strip_html(text: str | None) -> str:
    """Bỏ toàn bộ thẻ HTML, trả về văn bản thuần (đã giải mã entity, gộp khoảng trắng)."""
    if not text:
        return ""
    p = _TextExtractor()
    try:
        p.feed(str(text))
        p.close()
        out = "".join(p.parts)
    except Exception:  # HTML hỏng nặng: bỏ thẻ bằng regex
        out = html.unescape(re.sub(r"<[^>]*>", " ", str(text)))
    # Không để lọt dấu < > nào (phòng XSS nếu frontend quên escape)
    out = out.replace("<", "‹").replace(">", "›")
    return _WS_RE.sub(" ", out).strip()


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sp = cut.rfind(" ")
    if sp > limit * 0.6:
        cut = cut[:sp]
    return cut.rstrip(" ,.;:-–—") + "…"


_VIA_RE = re.compile(r"\s+via\s+@\w+(\s*,\s*@\w+)*\s*$", re.I)


def clean_title(text: str | None) -> str:
    # SEJ thêm đuôi " via @sejournal, @tacgia" vào tiêu đề
    return truncate(_VIA_RE.sub("", strip_html(text)), TITLE_MAX)


def clean_summary(text: str | None) -> str:
    s = strip_html(text)
    s = _APPEARED_RE.sub("", s).strip()
    # Reddit: bỏ dòng "submitted by /u/abc [link] [comments]"
    s = re.sub(r"\s*submitted by\s+/u/\S+(\s*\[(link|comments)\])*\s*$", "", s, flags=re.I).strip()
    s = re.sub(r"^\s*submitted by\s+/u/\S+.*$", "", s, flags=re.I).strip()
    s = re.sub(r"\s*(\[(…|\.\.\.)\]|Continue reading.*|Read more.*|Đọc thêm.*)$", "", s, flags=re.I).strip()
    return truncate(s, SUMMARY_MAX)


def normalize_url(url: str | None) -> str | None:
    """Chỉ nhận http/https. Bỏ tham số theo dõi, #fragment, host chữ thường, bỏ / cuối thừa."""
    if not url:
        return None
    url = str(url).strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.netloc:
        return None
    host = parts.netloc.lower()
    if host.endswith(":80") and scheme == "http":
        host = host[:-3]
    if host.endswith(":443") and scheme == "https":
        host = host[:-4]
    query = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    path = parts.path or "/"
    if host.endswith("blackhatworld.com"):  # trang 2, 3... của cùng một thread
        path = re.sub(r"/page-\d+/?$", "/", path)
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/") or "/"
    return urlunsplit((scheme, host, path, urlencode(query, doseq=True), ""))


def make_id(norm_url: str) -> str:
    return hashlib.sha1(norm_url.encode("utf-8")).hexdigest()[:16]


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_date(value, default_tz: str = "UTC") -> datetime | None:
    """Đổi chuỗi ngày (RFC 822, ISO, định dạng Sheet...) hoặc time.struct_time về datetime UTC."""
    if value is None or value == "":
        return None
    try:
        if hasattr(value, "tm_year"):  # struct_time của feedparser (đã là UTC)
            return datetime(*value[:6], tzinfo=timezone.utc)
        dt = dateparser.parse(str(value), dayfirst=False)
    except (ValueError, OverflowError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz.gettz(default_tz) or timezone.utc)
    return dt.astimezone(timezone.utc)


def pick_published(candidates, fetched: datetime, default_tz: str = "UTC") -> tuple[str, bool]:
    """Chọn ngày đăng hợp lệ đầu tiên. Trả về (iso, date_estimated)."""
    for c in candidates:
        dt = parse_date(c, default_tz)
        if dt is None:
            continue
        if dt > fetched + timedelta(days=1):  # ngày ở tương lai: lỗi của nguồn
            continue
        if dt.year < 2000:
            continue
        return iso(dt), False
    return iso(fetched), True


def fold(text: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt (đ -> d) để so khớp không dấu."""
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return t.replace("đ", "d")
