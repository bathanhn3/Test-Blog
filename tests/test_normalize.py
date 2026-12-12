from datetime import datetime, timezone

from normalize import clean_summary, clean_title, fold, normalize_url, pick_published, strip_html

NOW = datetime(2026, 12, 12, 7, 0, tzinfo=timezone.utc)


def test_url_strips_tracking_fragment_and_slash():
    assert normalize_url("HTTPS://Example.COM/a/b/?utm_source=x&id=3&fbclid=1#top") == "https://example.com/a/b?id=3"


def test_url_rejects_non_http():
    assert normalize_url("javascript:alert(1)") is None
    assert normalize_url("ftp://x.com/a") is None
    assert normalize_url("") is None


def test_url_bhw_page_suffix():
    assert normalize_url("https://www.blackhatworld.com/seo/x.123/page-3") == "https://www.blackhatworld.com/seo/x.123"


def test_strip_html_removes_script_and_tags():
    out = strip_html('<p>Hi <b>there</b></p><script>alert(1)</script><img src=x onerror=alert(2)>')
    assert out == "Hi there"
    assert "<" not in strip_html("a &lt;img onerror=x&gt; b")


def test_summary_removes_appeared_first_and_truncates():
    s = clean_summary("Body text. The post <a href='x'>T</a> appeared first on Site.")
    assert s == "Body text."
    long = clean_summary("word " * 200)
    assert len(long) <= 301 and long.endswith("…")


def test_title_entities():
    assert clean_title("Q&amp;A: &quot;AI&quot;  Mode ") == 'Q&A: "AI" Mode'


def test_dates():
    assert pick_published(["Thu, 11 Dec 2026 18:10:00 GMT"], NOW) == ("2026-12-11T18:10:00Z", False)
    assert pick_published(["2026-12-11T10:00:00+07:00"], NOW) == ("2026-12-11T03:00:00Z", False)
    assert pick_published(["12/12/2026 11:40:00"], NOW, "Asia/Bangkok") == ("2026-12-12T04:40:00Z", False)
    # tương lai / thiếu -> dùng thời điểm lấy, đánh dấu ước lượng
    assert pick_published(["Mon, 01 Jan 2035 00:00:00 GMT"], NOW) == ("2026-12-12T07:00:00Z", True)
    assert pick_published([None, "garbage"], NOW) == ("2026-12-12T07:00:00Z", True)


def test_fold_vietnamese():
    assert fold("Cập nhật Thuật toán Đà Nẵng") == "cap nhat thuat toan da nang"


def test_title_strips_sej_via_suffix():
    assert clean_title("SEO Still Grew At Chewy via @sejournal, @MattGSouthern") == "SEO Still Grew At Chewy"
    assert clean_title("Google Expands UCP via @sejournal") == "Google Expands UCP"


def test_summary_strips_reddit_footer():
    assert clean_summary("<p>My traffic dropped.</p> submitted by /u/seo_guy [link] [comments]") == "My traffic dropped."
    assert clean_summary("submitted by /u/seo_guy [link] [comments]") == ""
