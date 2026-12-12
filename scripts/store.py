"""Đọc/ghi news.json, status.json, archive theo tháng (ghi an toàn qua file tạm)."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

RETENTION_DAYS = 90
MAX_ITEMS = 3000


def load_json(path: Path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        raise SystemExit(f"File JSON hỏng: {path}: {e}")


def write_json(path: Path, data, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":") if compact else None,
                      indent=None if compact else 1, sort_keys=False)
    json.loads(text)  # kiểm tra lại trước khi thay file thật
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def split_retention(items: list[dict], now: datetime, days: int = RETENTION_DAYS, max_items: int = MAX_ITEMS):
    """Trả về (giữ lại, đẩy vào archive). items phải sắp theo published giảm dần."""
    cutoff = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    keep, old = [], []
    for it in items:
        (keep if it["published"] >= cutoff and len(keep) < max_items else old).append(it)
    return keep, old


def archive(items: list[dict], archive_dir: Path) -> int:
    by_month: dict[str, list[dict]] = {}
    for it in items:
        by_month.setdefault(it["published"][:7], []).append(it)
    for month, rows in by_month.items():
        path = archive_dir / f"{month}.json"
        existing = load_json(path, [])
        ids = {r["id"] for r in existing}
        merged = existing + [{k: v for k, v in r.items() if k not in ("also", "cluster", "dup_of")}
                             for r in rows if r["id"] not in ids]
        merged.sort(key=lambda r: r["published"], reverse=True)
        write_json(path, merged, compact=True)
    return len(items)
