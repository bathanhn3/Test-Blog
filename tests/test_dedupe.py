from dedupe import cluster, merge

SRC = {"gsc": {"kind": "official"}, "ser": {"kind": "news"}, "sej": {"kind": "news"}, "ahr": {"kind": "blog"}}


def item(id, source, title, published, **kw):
    return {"id": id, "source": source, "title": title, "url": f"https://{source}.com/{id}",
            "published": published, "fetched": published, **kw}


def test_merge_keeps_old_timestamps():
    old = [item("a", "ser", "Old title", "2026-12-01T00:00:00Z")]
    new = [item("a", "ser", "New title", "2026-12-05T00:00:00Z")]
    out = merge(old, new, {})
    assert len(out) == 1 and out[0]["title"] == "New title" and out[0]["published"] == "2026-12-01T00:00:00Z"


def test_merge_same_url_two_sources_priority():
    old = [item("a", "ahr", "T", "2026-12-01T00:00:00Z")]
    out = merge(old, [item("a", "sej", "T", "2026-12-02T00:00:00Z")], {"sej": 60, "ahr": 40})
    assert out[0]["source"] == "sej" and out[0]["published"] == "2026-12-01T00:00:00Z"
    out = merge(out, [item("a", "ahr", "T", "2026-12-03T00:00:00Z")], {"sej": 60, "ahr": 40})
    assert out[0]["source"] == "sej"


def test_cluster_same_event():
    items = [
        item("1", "ser", "Google December 2026 Core Update Rolling Out", "2026-12-11T18:00:00Z"),
        item("2", "gsc", "Google December 2026 core update", "2026-12-11T17:00:00Z"),
        item("3", "sej", "Google Confirms The December 2026 Core Update", "2026-12-11T20:00:00Z"),
        item("4", "ahr", "How AI Overviews choose sources", "2026-12-11T09:00:00Z"),
    ]
    out = {i["id"]: i for i in cluster(items, SRC)}
    assert [a["source"] for a in out["2"]["also"]] == ["ser", "sej"]
    assert out["1"]["dup_of"] == "2" and out["3"]["dup_of"] == "2"
    assert "cluster" not in out["4"] and "dup_of" not in out["4"]


def test_no_cluster_outside_window_or_different_topic():
    items = [
        item("1", "ser", "Google Search Console adds new AI Mode report", "2026-12-11T00:00:00Z"),
        item("2", "sej", "Google Search Console adds new AI Mode report", "2026-12-01T00:00:00Z"),
        item("3", "ahr", "Google Search Console bug delays reporting data", "2026-12-11T01:00:00Z"),
    ]
    out = cluster(items, SRC)
    assert all("dup_of" not in i for i in out)


def test_cluster_rerun_is_stable():
    items = [
        item("1", "ser", "Google December 2026 Core Update Rolling Out", "2026-12-11T18:00:00Z"),
        item("2", "gsc", "Google December 2026 core update", "2026-12-11T17:00:00Z"),
    ]
    a = cluster([dict(i) for i in items], SRC)
    b = cluster(a, SRC)
    assert a == b
