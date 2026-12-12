"""Khử trùng lặp.

Tầng 1-2: theo id = sha1(URL chuẩn hoá). Bài đã có giữ nguyên `published`/`fetched` cũ.
Tầng 3: gom cụm bài khác nguồn viết về cùng một sự kiện (độ giống tiêu đề + cửa sổ 48 giờ).
"""
from __future__ import annotations

import re
from datetime import datetime

from normalize import fold

CLUSTER_WINDOW_HOURS = 48
JACCARD_MIN = 0.5
MIN_TOKENS = 3
KIND_RANK = {"official": 0, "news": 1, "blog": 2, "community": 3, "forum": 4}

STOPWORDS = set(
    """a an the and or of to in on for with by from at as is are was were be been it its this that these those
    how what why when who which your you we our new now just about after over into than via vs will can may
    says said report reports google's here there more most all any some not no
    va cua cho voi trong la cac nhung mot nhu thi de khi tu den tai bai viet can gi ngay moi""".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_EVENT_RE = re.compile(
    r"(january|february|march|april|may|june|july|august|september|october|november|december)\s+(20\d\d)\s+"
    r"(core|spam|product reviews?|helpful content|link spam)\s+update"
)


def merge(old_items: list[dict], new_items: list[dict], priorities: dict[str, int]) -> list[dict]:
    """Gộp bài mới vào dữ liệu cũ theo id."""
    by_id = {it["id"]: it for it in old_items}
    for it in new_items:
        cur = by_id.get(it["id"])
        if cur is None:
            by_id[it["id"]] = it
            continue
        if cur["source"] != it["source"]:
            # Cùng URL từ hai nguồn: giữ nguồn ưu tiên cao hơn
            if priorities.get(it["source"], 0) <= priorities.get(cur["source"], 0):
                continue
            keep = {"published": cur["published"], "fetched": cur["fetched"]}
            by_id[it["id"]] = {**it, **keep}
            continue
        # Cùng bài: cập nhật nội dung, giữ mốc thời gian cũ để bài không nhảy lên đầu
        for k in ("title", "summary", "author", "tags", "hot", "hot_reason", "lang"):
            if k in it:
                cur[k] = it[k]
        if cur.get("date_estimated") and not it.get("date_estimated"):
            cur["published"] = it["published"]
            cur.pop("date_estimated", None)
    return list(by_id.values())


def tokens(title: str) -> set[str]:
    return {w for w in _TOKEN_RE.findall(fold(title)) if w not in STOPWORDS and len(w) > 1}


def _event_key(title: str) -> str | None:
    m = _EVENT_RE.search(fold(title))
    return " ".join(m.groups()) if m else None


def _hours(a: str, b: str) -> float:
    fa = datetime.fromisoformat(a.replace("Z", "+00:00"))
    fb = datetime.fromisoformat(b.replace("Z", "+00:00"))
    return abs((fa - fb).total_seconds()) / 3600


def similar(a: dict, b: dict) -> bool:
    if a["source"] == b["source"]:
        return False
    if _hours(a["published"], b["published"]) > CLUSTER_WINDOW_HOURS:
        return False
    ea, eb = _event_key(a["title"]), _event_key(b["title"])
    if ea and ea == eb:
        return True
    ta, tb = tokens(a["title"]), tokens(b["title"])
    if len(ta) < MIN_TOKENS or len(tb) < MIN_TOKENS:
        return False
    return len(ta & tb) / len(ta | tb) >= JACCARD_MIN


def cluster(items: list[dict], sources: dict[str, dict]) -> list[dict]:
    """Tính lại cụm từ đầu. Bài đại diện nhận `also`; bài phụ có `dup_of` (frontend ẩn)."""
    for it in items:
        for k in ("cluster", "also", "dup_of"):
            it.pop(k, None)
    items.sort(key=lambda x: x["published"], reverse=True)
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    n = len(items)
    for i in range(n):
        for j in range(i + 1, n):
            if _hours(items[i]["published"], items[j]["published"]) > CLUSTER_WINDOW_HOURS:
                break  # danh sách đã sắp theo thời gian
            if similar(items[i], items[j]):
                parent[find(j)] = find(i)

    groups: dict[int, list[dict]] = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)

    for members in groups.values():
        if len(members) < 2:
            continue
        # Đại diện: nguồn chính thức -> tin tức -> blog -> diễn đàn; cùng hạng thì bài đăng sớm nhất
        members.sort(key=lambda x: (KIND_RANK.get(sources.get(x["source"], {}).get("kind"), 9), x["published"]))
        rep = members[0]
        cid = "c-" + rep["id"][:6]
        rep["cluster"] = cid
        rep["also"] = []
        seen = {rep["source"]}
        for m in members[1:]:
            if m["source"] in seen:
                continue  # bài thứ hai cùng nguồn: để hiện riêng, không ẩn
            seen.add(m["source"])
            m["cluster"] = cid
            m["dup_of"] = rep["id"]
            rep["also"].append({"source": m["source"], "url": m["url"], "title": m["title"]})
        if not rep["also"]:
            rep.pop("also")
            rep.pop("cluster")
    return items
