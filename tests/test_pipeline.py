import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import pytest
import yaml

import fetch_news
from sources.sheet_csv import parse_csv

ROOT = Path(__file__).resolve().parent.parent
FEEDS = ROOT / "tests" / "fixtures" / "feeds"
NOW = datetime(2026, 12, 12, 7, 17, tzinfo=timezone.utc)


@pytest.fixture
def repo(tmp_path):
    shutil.copytree(ROOT / "config", tmp_path / "config")
    srcs = yaml.safe_load((tmp_path / "config" / "sources.yml").read_text(encoding="utf-8"))
    for s in srcs:
        s["enabled"] = s["id"] in {"gsc", "ser", "sgn", "ahr", "bhw"}
    (tmp_path / "config" / "sources.yml").write_text(yaml.safe_dump(srcs, allow_unicode=True), encoding="utf-8")
    return tmp_path


def load(repo, name):
    return json.loads((repo / "data" / name).read_text(encoding="utf-8"))


def test_offline_run_writes_valid_files(repo):
    assert fetch_news.run(repo, None, FEEDS, False, NOW) == 0
    news, status = load(repo, "news.json"), load(repo, "status.json")
    jsonschema.validate(news, json.loads((ROOT / "schema" / "news.schema.json").read_text()))
    jsonschema.validate(status, json.loads((ROOT / "schema" / "status.schema.json").read_text()))
    by_url = {i["url"]: i for i in news["items"]}
    # link bài, không phải trang chủ nguồn; bỏ utm/#
    assert "https://developers.google.com/search/blog/2026/12/ai-mode-performance-report" in by_url
    assert "https://www.seroundtable.com/google-sitemaps-ranking-40470.html" in by_url
    assert not any(i["url"].startswith("javascript") for i in news["items"])
    # không còn HTML/script trong tóm tắt
    assert all("<" not in i["summary"] for i in news["items"])
    # Ahrefs trả trang Cloudflare -> lỗi, các nguồn khác vẫn chạy
    assert status["sources"]["ahr"]["ok"] is False and "Cloudflare" in status["sources"]["ahr"]["last_error"]
    assert status["sources"]["gsc"]["ok"] is True
    # gom cụm core update: bài GSC là đại diện
    core = by_url["https://developers.google.com/search/blog/2026/12/december-2026-core-update"]
    assert core["hot"] and {a["source"] for a in core["also"]} == {"ser"}
    # BHW: bỏ dòng #N/A, Loading..., không gắn "Quan trọng", giờ Sheet GMT+7
    bhw = [i for i in news["items"] if i["source"] == "bhw"]
    assert len(bhw) == 2 and not any(i["hot"] for i in bhw)
    assert any(i["published"] == "2026-12-12T04:40:00Z" for i in bhw)
    assert news["topics"][0] == "Core Update"


def test_second_run_is_idempotent(repo):
    fetch_news.run(repo, None, FEEDS, False, NOW)
    first = (repo / "data" / "news.json").read_text()
    fetch_news.run(repo, None, FEEDS, False, NOW.replace(hour=9))
    assert (repo / "data" / "news.json").read_text() == first
    st = load(repo, "status.json")
    assert st["last_run"] == "2026-12-12T09:17:00Z"
    assert st["sources"]["ahr"]["consecutive_failures"] == 2
    assert st["sources"]["gsc"]["new_items"] == 0


def test_failed_source_keeps_old_items(repo, tmp_path):
    fetch_news.run(repo, None, FEEDS, False, NOW)
    empty = tmp_path / "empty"
    empty.mkdir()
    shutil.copy(FEEDS / "gsc.xml", empty / "gsc.xml")  # chỉ GSC còn sống
    assert fetch_news.run(repo, None, empty, False, NOW) == 0
    news = load(repo, "news.json")
    assert any(i["source"] == "ser" for i in news["items"])


def test_all_sources_fail_exits_1_and_keeps_data(repo, tmp_path):
    fetch_news.run(repo, None, FEEDS, False, NOW)
    before = (repo / "data" / "news.json").read_text()
    empty = tmp_path / "none"
    empty.mkdir()
    assert fetch_news.run(repo, None, empty, False, NOW) == 1
    assert (repo / "data" / "news.json").read_text() == before


def test_retention_moves_old_items_to_archive(repo):
    fetch_news.run(repo, None, FEEDS, False, NOW)
    later = datetime(2027, 3, 7, 0, 0, tzinfo=timezone.utc)  # > 90 ngày sau 06/12
    fetch_news.run(repo, {"gsc"}, FEEDS, False, later)
    news = load(repo, "news.json")
    assert not any(i["published"].startswith("2026-12-06") for i in news["items"])
    arch = json.loads((repo / "data" / "archive" / "2026-12.json").read_text())
    assert any(i["published"].startswith("2026-12-06") for i in arch)


def test_sheet_csv_bad_header():
    assert parse_csv("foo,bar\n1,2\n").ok is False
    assert parse_csv("Title,URL\n#N/A,#N/A\n").ok is False
