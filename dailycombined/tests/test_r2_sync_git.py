"""sync-to-r2 and r2-reconcile delete paths, run against real git repos with a stub R2 client.

Each test builds a bare `origin`, pushes commits to its main, and runs the sync or
apply from a separate clone (the CI checkout), so the origin/main re-fetch guard
runs for real.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import r2_mirror  # noqa: E402

MAIN = "refs/heads/main"
ZEROS = "0" * 40


def _git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()


class StubR2:
    """Records calls; delete asserts the exact key was expected."""

    def __init__(self, repo, allowed_deletes=(), fail_puts=()):
        self.repo = repo
        self.allowed_deletes = set(allowed_deletes)
        self.fail_puts = set(fail_puts)
        self.puts = []
        self.deletes = []

    def put(self, key, path):
        assert path == self.repo / key
        self.puts.append(key)
        return key not in self.fail_puts

    def delete(self, key):
        assert key in self.allowed_deletes, f"unexpected delete of {key!r}"
        self.deletes.append(key)
        return True


class Repos:
    def __init__(self, tmp_path):
        self.origin = tmp_path / "origin.git"
        self.work = tmp_path / "work"
        self.ci = tmp_path / "ci"
        _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.origin))
        # GitHub serves fetches of any reachable SHA; file:// needs this to match.
        _git(self.origin, "config", "uploadpack.allowReachableSHA1InWant", "true")
        _git(tmp_path, "init", "-q", "-b", "main", str(self.work))
        _git(self.work, "remote", "add", "origin", self.url)

    @property
    def url(self):
        return f"file://{self.origin}"

    def commit(self, files=None, delete=(), rename=None):
        for path, content in (files or {}).items():
            target = self.work / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
            _git(self.work, "add", "--", path)
        for path in delete:
            _git(self.work, "rm", "-q", "--", path)
        if rename:
            _git(self.work, "mv", "--", *rename)
        _git(self.work, "commit", "-qm", "c", "--allow-empty")
        _git(self.work, "push", "-q", "origin", "HEAD:main")
        return _git(self.work, "rev-parse", "HEAD")

    def actions_checkout(self, sha, dest):
        """Like actions/checkout on push: depth-2 fetch of sha into refs/remotes/origin/main."""
        _git(self.origin.parent, "init", "-q", str(dest))
        _git(dest, "remote", "add", "origin", self.url)
        _git(dest, "fetch", "-q", "--no-tags", "--prune", "--depth=2", "origin", f"+{sha}:refs/remotes/origin/main")
        _git(dest, "checkout", "-q", "--detach", "refs/remotes/origin/main")
        return dest

    def checkout(self, sha):
        """The CI checkout: a clone of origin at sha (like actions/checkout)."""
        if not self.ci.exists():
            _git(self.origin.parent, "clone", "-q", self.url, str(self.ci))
        _git(self.ci, "fetch", "-q", "origin")
        _git(self.ci, "checkout", "-q", "--detach", sha)
        return self.ci


@pytest.fixture
def repos(tmp_path):
    return Repos(tmp_path)


def sync(repos, client, logs, **kwargs):
    kwargs.setdefault("event", "push")
    kwargs.setdefault("ref", MAIN)
    return r2_mirror.run_sync(repos.ci, client, log=logs.append, **kwargs)


BASE = {
    "metadata.json": "{}",
    "daily-news/one.json": "{}",
    "daily-news/keep.json": "{}",
    "dailycombined/market_snapshot.json": "{}",
    "dailycombined/tests/fixtures/f.json": "{}",
}


def test_push_uploads_changes_and_deletes_only_git_deleted_keys(repos):
    c1 = repos.commit(BASE)
    c2 = repos.commit(
        files={"daily-news/new.json": "{}", "dailycombined/market_snapshot.json": '{"v": 2}', "daily-news/README.md": "x"},
        delete=["dailycombined/tests/fixtures/f.json"],
        rename=("daily-news/one.json", "daily-news/two.json"),
    )
    ci = repos.checkout(c2)
    client = StubR2(ci, allowed_deletes={"daily-news/one.json"})
    logs = []

    assert sync(repos, client, logs, before=c1, after=c2) == 0
    # combine's output and non-JSON are never uploaded; the rename shows as delete + add
    assert sorted(client.puts) == ["daily-news/new.json", "daily-news/two.json"]
    assert client.deletes == ["daily-news/one.json"]


def test_rerun_of_old_push_after_restore_deletes_nothing(repos):
    c1 = repos.commit(BASE)
    c2 = repos.commit(delete=["daily-news/one.json"])
    repos.commit(files={"daily-news/one.json": '{"restored": true}'})
    ci = repos.checkout(c2)  # GitHub re-runs the old push at its own SHA
    client = StubR2(ci)
    logs = []

    assert sync(repos, client, logs, before=c1, after=c2) == 0
    assert client.deletes == []
    assert any("kept (tracked in origin/main" in line and "daily-news/one.json" in line for line in logs)


def test_replay_off_main_is_refused(repos):
    c1 = repos.commit(BASE)
    c2 = repos.commit(delete=["daily-news/one.json"])
    ci = repos.checkout(c2)
    client = StubR2(ci)
    logs = []

    code = sync(repos, client, logs, event="workflow_dispatch", ref="refs/heads/feature",
                before="", after=c2, replay_from=c1)
    assert code == 1
    assert client.puts == [] and client.deletes == []
    assert any("only allowed on refs/heads/main" in line for line in logs)


def test_replay_on_main_applies_the_range(repos):
    c1 = repos.commit(BASE)
    c2 = repos.commit(delete=["daily-news/one.json"])
    ci = repos.checkout(c2)
    client = StubR2(ci, allowed_deletes={"daily-news/one.json"})

    assert sync(repos, client, [], event="workflow_dispatch", before="", after=c2, replay_from=c1) == 0
    assert client.deletes == ["daily-news/one.json"]


def test_leading_space_path_never_reaches_the_real_key(repos):
    c1 = repos.commit({**BASE, " metadata.json": "{}"})
    c2 = repos.commit(delete=[" metadata.json"])
    ci = repos.checkout(c2)
    client = StubR2(ci)  # any delete fails the test
    logs = []

    assert sync(repos, client, logs, before=c1, after=c2) == 0
    assert client.deletes == []
    assert any("refused" in line and "' metadata.json'" in line for line in logs)


def test_leading_space_upload_fails_and_blocks_deletes(repos):
    c1 = repos.commit(BASE)
    c2 = repos.commit(files={" metadata.json": "{}"}, delete=["daily-news/one.json"])
    ci = repos.checkout(c2)
    client = StubR2(ci)
    logs = []

    assert sync(repos, client, logs, before=c1, after=c2) == 1
    assert client.puts == [] and client.deletes == []
    assert any("no deletions were attempted" in line for line in logs)


def test_quoted_paths_are_read_verbatim_and_refused(repos):
    odd = ['daily-news/café.json', 'daily-news/a"b.json', 'daily-news/tab\there.json']
    c1 = repos.commit({**BASE, **{p: "{}" for p in odd}})
    c2 = repos.commit(delete=odd)
    ci = repos.checkout(c2)
    client = StubR2(ci)
    logs = []

    assert sync(repos, client, logs, before=c1, after=c2) == 0
    assert client.deletes == []
    refused = [line for line in logs if line.startswith("refused")]
    assert len(refused) == 3
    assert all(repr(p) in "".join(refused) for p in odd)


def test_failed_upload_blocks_deletes(repos):
    c1 = repos.commit(BASE)
    c2 = repos.commit(files={"daily-news/new.json": "{}"}, delete=["daily-news/one.json"])
    ci = repos.checkout(c2)
    client = StubR2(ci, fail_puts={"daily-news/new.json"})

    assert sync(repos, client, [], before=c1, after=c2) == 1
    assert client.deletes == []


@pytest.mark.parametrize("before", [ZEROS, "", "1" * 40])
def test_missing_before_sha_uploads_last_commit_and_deletes_nothing(repos, before):
    repos.commit(BASE)
    c2 = repos.commit(files={"daily-news/new.json": "{}"}, delete=["daily-news/one.json"])
    ci = repos.checkout(c2)
    client = StubR2(ci)
    logs = []

    assert sync(repos, client, logs, before=before, after=c2) == 0
    assert client.puts == ["daily-news/new.json"]
    assert client.deletes == []
    assert any(line.startswith("::warning::") and "deleted nothing" in line for line in logs)


def test_manual_sync_all_uploads_tracked_json_with_exclusions(repos):
    c1 = repos.commit(BASE)
    ci = repos.checkout(c1)
    client = StubR2(ci)

    assert sync(repos, client, [], event="workflow_dispatch", before="", after=c1) == 0
    assert sorted(client.puts) == ["daily-news/keep.json", "daily-news/one.json", "metadata.json"]
    assert client.deletes == []


@pytest.mark.parametrize("key", ["daily-news/../metadata.json", "daily-news/./one.json", "metadata.json/."])
def test_dot_segment_keys_are_refused(repos, key):
    c1 = repos.commit(BASE)
    ci = repos.checkout(c1)
    client = StubR2(ci)
    result = r2_mirror.guarded_delete(ci, [key], client, cap=10, log=lambda _: None)
    assert result.refused and client.deletes == []
    with pytest.raises(ValueError):
        r2_mirror.WranglerClient("bucket").delete(key)


@pytest.mark.parametrize("count, allow, deleted", [(200, False, 200), (201, False, 0), (201, True, 201)])
def test_sync_cap_boundary(repos, count, allow, deleted):
    files = {f"daily-news/f{i}.json": "{}" for i in range(count)}
    c1 = repos.commit({**BASE, **files})
    c2 = repos.commit(delete=list(files))
    ci = repos.checkout(c2)
    client = StubR2(ci, allowed_deletes=files)
    logs = []

    code = sync(repos, client, logs, before=c1, after=c2, allow_large=allow)
    assert len(client.deletes) == deleted
    assert code == (0 if deleted else 1)
    if not deleted:
        assert any("exceed the cap of 200" in line and f"replay_from_sha={c1}" in line for line in logs)


def write_plan(tmp_path, keys, main_sha):
    plan = tmp_path / "plan"
    plan.mkdir()
    (plan / "report.json").write_text(json.dumps({
        "orphans": [{"key": k, "size": 1} for k in keys], "planned_main_sha": main_sha,
    }))
    return plan


@pytest.mark.parametrize("count, confirm, deleted", [(500, False, 500), (501, False, 0), (501, True, 501)])
def test_reconcile_cap_boundary(repos, tmp_path, count, confirm, deleted):
    c1 = repos.commit(BASE)
    ci = repos.checkout(c1)
    keys = [f"daily-news/orphan{i}.json" for i in range(count)]
    client = StubR2(ci, allowed_deletes=keys)

    code = r2_mirror.run_apply(ci, write_plan(tmp_path, keys, c1), client, confirm_large=confirm, log=lambda _: None)
    assert len(client.deletes) == deleted
    assert code == (0 if deleted else 1)


def test_reconcile_apply_aborts_when_main_moved(repos, tmp_path):
    c1 = repos.commit(BASE)
    ci = repos.checkout(c1)
    repos.commit(files={"daily-news/orphan.json": "{}"})
    client = StubR2(ci)
    logs = []

    assert r2_mirror.run_apply(ci, write_plan(tmp_path, ["daily-news/orphan.json"], c1), client, log=logs.append) == 1
    assert client.deletes == []
    assert any("origin/main moved" in line and "Re-run" in line for line in logs)


def test_reconcile_apply_keeps_keys_tracked_on_main(repos, tmp_path):
    c1 = repos.commit(BASE)
    ci = repos.checkout(c1)
    client = StubR2(ci, allowed_deletes={"daily-news/gone.json"})
    plan = write_plan(tmp_path, ["daily-news/gone.json", "daily-news/keep.json", "dailycombined/market_snapshot.json"], c1)

    assert r2_mirror.run_apply(ci, plan, client, log=lambda _: None) == 0
    assert client.deletes == ["daily-news/gone.json"]


def test_restore_pushed_mid_batch_stops_further_deletes(repos):
    c1 = repos.commit({**BASE, "daily-news/a.json": "{}", "daily-news/b.json": "{}"})
    c2 = repos.commit(delete=["daily-news/a.json", "daily-news/b.json"])
    ci = repos.checkout(c2)

    class RestoresAfterFirstDelete(StubR2):
        def delete(self, key):
            ok = super().delete(key)
            if len(self.deletes) == 1:
                repos.commit(files={"daily-news/b.json": '{"restored": true}'})
            return ok

    client = RestoresAfterFirstDelete(ci, allowed_deletes={"daily-news/a.json"})
    logs = []

    assert sync(repos, client, logs, before=c1, after=c2) == 1
    assert client.deletes == ["daily-news/a.json"]
    assert any("during the delete batch" in line and "Re-run r2-reconcile.yml" in line for line in logs)


def test_plan_and_guard_from_a_subdirectory_keep_tracked_root_files(repos, tmp_path):
    c1 = repos.commit(BASE)
    ci = repos.checkout(c1)
    sub = ci / "dailycombined"

    pages = [{"success": True, "result": [{"key": "metadata.json", "size": 1}, {"key": "daily-news/gone.json", "size": 1}]}]
    result = r2_mirror.run_plan(lambda cursor: pages[0], sub, tmp_path / "plan")
    assert [e["key"] for e in result["orphans"]] == ["daily-news/gone.json"]
    assert result["in_sync_count"] == 1

    client = StubR2(ci, allowed_deletes={"daily-news/gone.json"})
    deleted = r2_mirror.guarded_delete(sub, ["metadata.json", "daily-news/gone.json"], client, cap=10, log=lambda _: None)
    assert deleted.vetoed == ["metadata.json"]
    assert client.deletes == ["daily-news/gone.json"]


def test_cli_sync_from_a_subdirectory_uses_the_repo_root(repos, monkeypatch):
    c1 = repos.commit(BASE)
    c2 = repos.commit(files={"daily-news/new.json": "{}"}, delete=["daily-news/one.json"])
    ci = repos.checkout(c2)
    client = StubR2(ci, allowed_deletes={"daily-news/one.json"})
    monkeypatch.setattr(r2_mirror, "WranglerClient", lambda bucket: client)
    for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "R2_BUCKET_NAME"):
        monkeypatch.setenv(name, "x")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.chdir(ci / "dailycombined")

    assert r2_mirror.main(["sync", "--event", "push", "--ref", MAIN, "--before", c1, "--after", c2]) == 0
    assert client.puts == ["daily-news/new.json"]
    assert client.deletes == ["daily-news/one.json"]


def test_actions_shaped_checkout_fetches_before_sha_and_main(repos, tmp_path):
    c0 = repos.commit(BASE)
    repos.commit(files={"daily-news/keep.json": '{"v": 1}'})
    repos.commit(files={"daily-news/keep.json": '{"v": 2}'})
    c3 = repos.commit(delete=["daily-news/one.json"])
    ci = repos.actions_checkout(c3, tmp_path / "actions")
    assert _git(ci, "rev-parse", "--is-shallow-repository") == "true"
    assert not r2_mirror.has_commit(ci, c0)  # beyond depth 2: fetched on demand
    client = StubR2(ci, allowed_deletes={"daily-news/one.json"})
    logs = []

    assert r2_mirror.run_sync(ci, client, event="push", ref=MAIN, before=c0, after=c3, log=logs.append) == 0
    assert client.puts == ["daily-news/keep.json"]
    assert client.deletes == ["daily-news/one.json"]


def test_failed_main_fetch_with_stale_tracking_ref_deletes_nothing(repos, tmp_path):
    c1 = repos.commit(BASE)
    c2 = repos.commit(delete=["daily-news/one.json"])
    ci = repos.actions_checkout(c2, tmp_path / "actions")
    repos.commit(files={"daily-news/one.json": '{"restored": true}'})
    # refs/remotes/origin/main still says c2, where the key is untracked; the fresh fetch fails.
    _git(ci, "remote", "set-url", "origin", f"file://{tmp_path / 'missing.git'}")
    client = StubR2(ci)
    logs = []

    assert r2_mirror.run_sync(ci, client, event="push", ref=MAIN, before=c1, after=c2, log=logs.append) == 1
    assert client.deletes == []
    assert any("could not fetch and read origin/main" in line for line in logs)
