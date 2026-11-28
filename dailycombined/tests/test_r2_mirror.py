"""scripts/r2_mirror.py: mirror filter and R2 orphan plan, against a fake listing."""

import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import r2_mirror  # noqa: E402

TRACKED = [
    "metadata.json",
    "daily-news/top_news.json",
    "daily-news/README.md",
    "dailycombined/market_snapshot.json",
    "dailycombined/combine_daily_snapshots.py",
    "dailycombined/tests/fixtures/sample.json",
    "major-indexes/us_major_indices.json",
]


def fake_pages(*pages):
    """fetch_page over a list of key lists, recording the cursors it was called with."""
    calls = []

    def fetch(cursor):
        calls.append(cursor)
        index = 0 if cursor is None else int(cursor)
        last = index == len(pages) - 1
        return {
            "success": True,
            "result": [{"key": k, "size": 10} for k in pages[index]],
            "result_info": {"is_truncated": not last, "cursor": None if last else str(index + 1)},
        }

    fetch.calls = calls
    return fetch


def plan(*pages):
    return r2_mirror.classify(r2_mirror.iter_objects(fake_pages(*pages)), TRACKED)


def keys(entries):
    return [e["key"] for e in entries]


def test_filter_excludes_cache_tests_and_non_json():
    paths = [
        "daily-news/top_news.json\n",
        "cache/prices.json\n",
        "dailycombined/tests/fixtures/sample.json\n",
        "tests/x.json\n",
        "dailycombined/README.md\n",
        "metadata.json\n",
    ]
    assert r2_mirror.filter_paths(paths) == ["daily-news/top_news.json", "metadata.json"]


def test_filter_deletions_drops_protected_keys():
    paths = ["dailycombined/market_pulse_input.json", "daily-news/old.json"]
    assert r2_mirror.filter_paths(paths, deletions=True) == ["daily-news/old.json"]
    assert r2_mirror.filter_paths(paths) == paths


def test_listing_follows_cursor_until_not_truncated():
    fetch = fake_pages(["a.json"], ["b.json"], ["c.json"])
    assert keys(r2_mirror.iter_objects(fetch)) == ["a.json", "b.json", "c.json"]
    assert fetch.calls == [None, "1", "2"]


def test_listing_fails_when_truncated_without_cursor():
    def fetch(cursor):
        return {"success": True, "result": [], "result_info": {"is_truncated": True}}

    with pytest.raises(RuntimeError, match="no cursor"):
        list(r2_mirror.iter_objects(fetch))


def test_listing_fails_on_api_error():
    with pytest.raises(RuntimeError, match="success=false"):
        list(r2_mirror.iter_objects(lambda c: {"success": False, "errors": [{"code": 10000}]}))


def test_orphans_span_pages_and_skip_desired_keys():
    result = plan(["daily-news/top_news.json", "daily-news/gone.json"], ["major-indexes/old.json", "metadata.json"])
    assert keys(result["orphans"]) == ["daily-news/gone.json", "major-indexes/old.json"]
    assert result["orphan_bytes"] == 20
    assert result["in_sync_count"] == 2


def test_protected_prefixes_are_never_orphans():
    result = plan([
        "dailycombined/archive/2026-11-27/market_pulse_input.json",
        "dailycombined/market_pulse_input.json",
        "marketpulse/cards/2026-11-27.json",
        "defaults/x.json",
    ])
    assert result["orphans"] == []
    assert len(result["protected"]) == 4


def test_non_json_keys_are_ignored():
    result = plan(["daily-news/image.png", "daily-news/notes.txt"])
    assert result["orphans"] == []
    assert result["non_json_owned_count"] == 2


def test_excluded_fixtures_in_r2_count_as_orphans():
    result = plan(["dailycombined/tests/fixtures/sample.json", "cache/x.json"])
    assert keys(result["orphans"]) == ["dailycombined/tests/fixtures/sample.json"]
    # cache/ is not a tracked directory, so it is unowned: reported, not deleted
    assert keys(result["unowned"]) == ["cache/x.json"]


def test_unowned_keys_are_reported_only():
    result = plan(["other-system/data.json", "root-image.png", "stray.json"])
    assert keys(result["unowned"]) == ["other-system/data.json", "root-image.png"]
    # A top-level .json key is repo-owned; untracked, it is an orphan
    assert keys(result["orphans"]) == ["stray.json"]


def test_keys_with_unusual_characters_are_not_deleted():
    result = plan(["daily-news/bad name?.json"])
    assert result["orphans"] == []
    assert keys(result["unsafe_orphans"]) == ["daily-news/bad name?.json"]


def test_missing_desired_files_are_reported():
    result = plan(["metadata.json"])
    assert "daily-news/top_news.json" in result["missing_from_r2"]
    assert "dailycombined/tests/fixtures/sample.json" not in result["missing_from_r2"]


def test_run_plan_writes_outputs(tmp_path):
    result = r2_mirror.run_plan(fake_pages(["daily-news/gone.json", "x/y.json"]), TRACKED, tmp_path)
    assert (tmp_path / "orphans.txt").read_text() == "daily-news/gone.json\n"
    assert json.loads((tmp_path / "report.json").read_text())["orphans"] == result["orphans"]
    summary = (tmp_path / "summary.md").read_text()
    assert "Orphans to delete: 1" in summary
    assert "x/y.json" in summary


def test_run_plan_refuses_empty_checkout(tmp_path):
    with pytest.raises(RuntimeError, match="empty checkout"):
        r2_mirror.run_plan(fake_pages([]), ["README.md"], tmp_path)


def test_403_raises_list_permission_error(monkeypatch):
    def deny(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(r2_mirror.urllib.request, "urlopen", deny)
    fetch = r2_mirror.cloudflare_fetch_page("acct", "bucket", "token")
    with pytest.raises(r2_mirror.ListPermissionError, match="list"):
        fetch(None)


def test_request_uses_cursor_and_max_page_size(monkeypatch):
    seen = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def capture(request, timeout):
        seen.append(request)
        return Response(b'{"success": true, "result": []}')

    monkeypatch.setattr(r2_mirror.urllib.request, "urlopen", capture)
    r2_mirror.cloudflare_fetch_page("acct", "bucket", "token")("abc")
    url = seen[0].full_url
    assert url.startswith("https://api.cloudflare.com/client/v4/accounts/acct/r2/buckets/bucket/objects?")
    assert "per_page=1000" in url and "cursor=abc" in url
    assert seen[0].get_header("Authorization") == "Bearer token"
