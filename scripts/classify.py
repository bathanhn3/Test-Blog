"""Gắn chủ đề và cờ "Quan trọng" bằng luật từ khoá (không dùng AI)."""
from __future__ import annotations

import re

from normalize import fold


def _pattern(keywords: list[str]) -> re.Pattern:
    # So khớp trên chuỗi đã bỏ dấu; ranh giới từ tự định nghĩa để "maps" không khớp "sitemaps"
    alts = sorted({re.escape(fold(k.strip())) for k in keywords if k and k.strip()}, key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(alts) + r")(?![a-z0-9])")


class Classifier:
    def __init__(self, cfg: dict):
        self.min_score = int(cfg.get("min_score", 2))
        self.max_tags = int(cfg.get("max_tags", 3))
        self.topics: list[str] = list(cfg.get("topics", {}).keys())
        self._topic_re = {t: _pattern(kws) for t, kws in cfg.get("topics", {}).items() if kws}
        hot = cfg.get("hot", {}) or {}
        self._hot_re = _pattern(hot.get("keywords", [])) if hot.get("keywords") else None
        self._never_hot_kinds = set(hot.get("never_kinds", ["forum", "community"]))

    def tags(self, title: str, summary: str = "") -> list[str]:
        t, s = fold(title or ""), fold(summary or "")
        scored = []
        for i, (topic, rx) in enumerate(self._topic_re.items()):
            score = 2 * len(rx.findall(t)) + len(rx.findall(s))
            if score >= self.min_score:
                scored.append((-score, i, topic))
        scored.sort()
        return [topic for _, _, topic in scored[: self.max_tags]]

    def hot(self, title: str, summary: str, source_cfg: dict) -> tuple[bool, str | None]:
        if source_cfg.get("kind") in self._never_hot_kinds:
            return False, None
        if source_cfg.get("always_hot"):
            return True, "official_source"
        if self._hot_re and self._hot_re.search(fold(title or "")):
            return True, "keyword"
        return False, None
