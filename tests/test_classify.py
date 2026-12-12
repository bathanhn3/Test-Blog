from pathlib import Path

import pytest
import yaml

from classify import Classifier

CFG = yaml.safe_load((Path(__file__).resolve().parent.parent / "config" / "topics.yml").read_text(encoding="utf-8"))
C = Classifier(CFG)

CASES = [
    ("Google December 2026 core update is rolling out", {"Core Update"}),
    ("Search Console adds AI Mode clicks to the Performance report", {"AI Search", "Search Console"}),
    ("How AI Overviews choose which sources to cite", {"AI Search"}),
    ("Google updates structured data guidance for product variants", {"Technical"}),
    ("Google Business Profile tests a new Q&A feature in Google Maps", {"Local"}),
    ("GA4 và Search Console: vì sao số liệu không khớp?", {"Analytics", "Search Console"}),
    ("Digital PR tactics that still earn backlinks in 2026", {"Link building"}),
    ("Core Web Vitals: INP fixes for 3 sites", {"Technical"}),
    ("Cập nhật thuật toán Google tháng 12", {"Core Update"}),
    ("Cap nhat thuat toan Google thang 12", {"Core Update"}),
    ("Merchant Center adds new shipping settings", {"E-commerce"}),
    ("Screaming Frog 23.0 released", {"Tools"}),
    ("Keyword research for AI-era search", {"Content"}),
    ("Quarterly earnings call recap", set()),
]


@pytest.mark.parametrize("title,expected", CASES)
def test_topics(title, expected):
    assert expected <= set(C.tags(title)) if expected else C.tags(title) == []


def test_sitemaps_is_not_maps():
    assert "Local" not in C.tags("Google: sitemaps are not a ranking factor")
    assert "Technical" in C.tags("Google: sitemaps are not a ranking factor")


def test_summary_alone_needs_two_hits():
    assert C.tags("Weekly recap", "mentions crawl once") == []
    assert "Technical" in C.tags("Weekly recap", "crawl budget and crawl errors")


def test_max_three_tags():
    assert len(C.tags("Core update AI Overviews Search Console GA4 backlinks crawl sitemap")) == 3


def test_hot_rules():
    assert C.hot("Anything", "", {"always_hot": True, "kind": "official"}) == (True, "official_source")
    assert C.hot("Google March 2027 spam update", "", {"kind": "news"}) == (True, "keyword")
    assert C.hot("Google core update chatter", "", {"kind": "forum"}) == (False, None)
    assert C.hot("10 tips for title tags", "", {"kind": "blog"}) == (False, None)
