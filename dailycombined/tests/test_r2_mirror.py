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
    "data_freshness.json",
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


def test_upload_rules_exclude_cache_tests_combine_outputs_and_non_json():
    assert r2_mirror.is_upload_path("daily-news/top_news.json")
    assert r2_mirror.is_upload_path("metadata.json")
    for path in [
        "cache/prices.json",
        "dailycombined/tests/fixtures/sample.json",
        "tests/x.json",
        "dailycombined/README.md",
        "dailycombined/market_snapshot.json",
        "dailycombined/market_pulse_input.json",
        "dailycombined/archive/2026-11-27/market_pulse_input.json",
    ]:
        assert not r2_mirror.is_upload_path(path), path
    # The schema is repo data, not a combine output, so it still mirrors.
    assert r2_mirror.is_upload_path("dailycombined/market_pulse_input.schema.json")


@pytest.mark.parametrize("key", [
    "daily-news/top_news.json", "metadata.json", "etf-fund-flows/a_b-c.v2.json",
])
def test_safe_keys(key):
    assert r2_mirror.is_safe_key(key)


@pytest.mark.parametrize("key", [
    " metadata.json", "metadata.json ", "daily-news/./x.json", "daily-news/../metadata.json",
    "daily-news//x.json", "/daily-news/x.json", "daily-news/x.json/", ".hidden.json",
    "daily-news/x..json", "daily-news/a%2Fb.json", "daily-news/a?.json", "daily-news/a#.json",
    "daily-news/a b.json", "daily-news/a\nb.json", "daily-news/\u00e9.json", "",
])
def test_unsafe_keys(key):
    assert not r2_mirror.is_safe_key(key)
    assert r2_mirror.delete_refusal(key)


def test_delete_refusal_requires_owned_unprotected_json():
    assert r2_mirror.delete_refusal("daily-news/old.json") is None
    assert r2_mirror.delete_refusal("metadata.json") is None
    assert "owned" in r2_mirror.delete_refusal("stray.json")
    assert "owned" in r2_mirror.delete_refusal("other-system/x.json")
    assert "json" in r2_mirror.delete_refusal("daily-news/image.png")
    for key in ["dailycombined/market_snapshot.json", "dailycombined/market_pulse_input.json",
                "dailycombined/archive/2026-11-27/market_pulse_input.json", "marketpulse/x.json", "defaults/x.json"]:
        assert "protected" in r2_mirror.delete_refusal(key), key


def test_owned_prefixes_cover_every_tracked_data_directory():
    tracked = r2_mirror.nul_split(r2_mirror.git(REPO_ROOT, "ls-files", "-z", "--", "*.json"))
    dirs = {p.split("/", 1)[0] + "/" for p in tracked if "/" in p and r2_mirror.is_upload_path(p)}
    roots = {p for p in tracked if "/" not in p}
    assert dirs <= set(r2_mirror.OWNED_PREFIXES), dirs - set(r2_mirror.OWNED_PREFIXES)
    assert roots <= set(r2_mirror.OWNED_ROOT_KEYS)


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
        "dailycombined/market_snapshot.json",
        "marketpulse/cards/2026-11-27.json",
        "defaults/x.json",
    ])
    assert result["orphans"] == []
    assert len(result["protected"]) == 5


def test_non_json_keys_are_ignored():
    result = plan(["daily-news/image.png", "daily-news/notes.txt"])
    assert result["orphans"] == []
    assert result["non_json_owned_count"] == 2


def test_tracked_excluded_fixtures_are_reported_not_deleted():
    result = plan(["dailycombined/tests/fixtures/sample.json", "cache/x.json"])
    assert result["orphans"] == []
    assert keys(result["excluded_present"]) == ["dailycombined/tests/fixtures/sample.json"]
    assert keys(result["unowned"]) == ["cache/x.json"]


def test_untracked_fixture_left_in_r2_is_an_orphan():
    result = plan(["dailycombined/tests/fixtures/removed.json"])
    assert keys(result["orphans"]) == ["dailycombined/tests/fixtures/removed.json"]


def test_unowned_keys_are_reported_only():
    result = plan(["other-system/data.json", "root-image.png", "stray.json", "data_freshness.json", "old-root.json"])
    assert keys(result["unowned"]) == ["old-root.json", "other-system/data.json", "root-image.png", "stray.json"]
    assert result["orphans"] == []


def test_keys_with_unusual_characters_are_not_deleted():
    result = plan(["daily-news/bad name?.json", "daily-news/./x.json", "daily-news/../metadata2.json"])
    assert result["orphans"] == []
    assert len(result["unsafe_orphans"]) == 3


def test_missing_desired_files_are_reported():
    result = plan(["metadata.json"])
    assert "daily-news/top_news.json" in result["missing_from_r2"]
    assert "dailycombined/tests/fixtures/sample.json" not in result["missing_from_r2"]


def test_run_plan_writes_outputs(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    for path in TRACKED:
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text("{}")
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"]):
        r2_mirror.git(repo, *args)
    out = tmp_path / "plan"
    result = r2_mirror.run_plan(fake_pages(["daily-news/gone.json", "x/y.json"]), repo, out)
    assert (out / "orphans.txt").read_text() == "daily-news/gone.json\n"
    report = json.loads((out / "report.json").read_text())
    assert report["orphans"] == result["orphans"]
    assert report["planned_main_sha"] == r2_mirror.git(repo, "rev-parse", "HEAD").decode().strip()
    summary = (out / "summary.md").read_text()
    assert "Orphans to delete: 1" in summary
    assert "x/y.json" in summary


def test_run_plan_refuses_empty_checkout(tmp_path):
    r2_mirror.git(tmp_path, "init", "-q")
    (tmp_path / "README.md").write_text("x")
    r2_mirror.git(tmp_path, "add", "README.md")
    with pytest.raises(RuntimeError, match="empty checkout"):
        r2_mirror.run_plan(fake_pages([]), tmp_path, tmp_path / "plan")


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


# ---------------------------------------------------------------- wrangler retry


class _Proc:
    def __init__(self, code):
        self.returncode = code


def _fake_wrangler(monkeypatch, codes):
    calls = []
    codes = list(codes)

    def run(command, *args, **kwargs):
        calls.append(command)
        return _Proc(codes.pop(0))

    monkeypatch.setattr(r2_mirror.subprocess, "run", run)
    return calls


def test_put_retries_a_transient_wrangler_failure(monkeypatch, tmp_path):
    # 2026-12-02: one put of data_freshness.json failed with "fetch failed" and failed the sync.
    calls = _fake_wrangler(monkeypatch, [1, 0])
    slept = []
    client = r2_mirror.WranglerClient("bucket", sleep=slept.append)
    assert client.put("data_freshness.json", tmp_path / "data_freshness.json") is True
    assert len(calls) == 2
    assert slept == [r2_mirror.WRANGLER_RETRY_DELAYS[0]]


def test_put_fails_after_the_retries_run_out(monkeypatch, tmp_path):
    calls = _fake_wrangler(monkeypatch, [1, 1, 1])
    slept = []
    client = r2_mirror.WranglerClient("bucket", sleep=slept.append)
    assert client.put("metadata.json", tmp_path / "metadata.json") is False
    assert len(calls) == 1 + len(r2_mirror.WRANGLER_RETRY_DELAYS)
    assert slept == list(r2_mirror.WRANGLER_RETRY_DELAYS)


def test_success_makes_one_call(monkeypatch, tmp_path):
    calls = _fake_wrangler(monkeypatch, [0])
    client = r2_mirror.WranglerClient("bucket", sleep=lambda _: pytest.fail("should not sleep"))
    assert client.delete("major-indexes/old.json") is True
    assert len(calls) == 1
