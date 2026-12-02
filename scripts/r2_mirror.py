#!/usr/bin/env python3
"""Mirror this repo's JSON to the R2 bucket, and find and delete orphaned keys.

R2 is not only a mirror of this repo. Other writers own some keys:
  - deanfi-website market-pulse-daily.yml and market-pulse-card-upload.yml write
    marketpulse/cards/<date>.png; the site's default images live under defaults/.
  - combine-daily-snapshots.yml uploads dailycombined/market_snapshot.json,
    dailycombined/market_pulse_input.json (after validation) and
    dailycombined/archive/<market_date>/market_pulse_input.json itself.
deanfi-collectors writes to R2 only by pushing to this repo.

A key is deleted only when all of these hold (see guarded_delete):
  - it passes SAFE_KEY, ends in .json, is under OWNED_PREFIXES/OWNED_ROOT_KEYS and
    is not under PROTECTED_PREFIXES;
  - it is not tracked in origin/main, fetched immediately before deleting;
  - the run is within its delete cap, and (push) every planned upload succeeded.

Subcommands:
  sync   Used by sync-to-r2.yml: upload the push's added/changed JSON, then delete
         the keys of JSON deleted in it.
  plan   Used by r2-reconcile.yml: list the bucket and write the orphan plan.
  apply  Used by r2-reconcile.yml: delete the planned orphans.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator, Protocol

# Prefixes deanfi-data owns exclusively: its top-level data directories. When a
# top-level directory is added, add it here (test_r2_mirror checks every tracked
# top-level directory with JSON is listed). When one is removed from the repo, move
# it to RETIRED_PREFIXES so r2-reconcile.yml can still clean its leftover keys.
OWNED_PREFIXES = (
    "advance-decline/",
    "analyst-trends/",
    "consumer-credit/",
    "daily-news/",
    "dailycombined/",
    "earnings-calendar/",
    "earnings-surprises/",
    "economy-breadth/",
    "education/",
    "etf-fund-flows/",
    "housing-affordability/",
    "implied-volatility/",
    "major-indexes/",
    "meanreversion/",
    "options-whales/",
    "sp100growth/",
    "sp500growth/",
    "stock-whales/",
    "supportresistence/",
)
RETIRED_PREFIXES: tuple[str, ...] = ()  # none yet: git history has no removed data directory
OWNED_ROOT_KEYS = ("data_freshness.json", "metadata.json")

# combine-daily-snapshots.yml uploads these itself; the mirror never uploads or deletes them.
COMBINE_MANAGED = (
    "dailycombined/market_snapshot.json",
    "dailycombined/market_pulse_input.json",
    "dailycombined/archive/",
)
PROTECTED_PREFIXES = ("marketpulse/", "defaults/") + COMBINE_MANAGED

# Segments of [A-Za-z0-9_-] with single dots only between them: no empty, "." or ".."
# segment, no whitespace, %, ? or #. wrangler puts the key into the API URL
# unencoded, so anything else could reach a different key.
_SEGMENT = r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*"
SAFE_KEY = re.compile(rf"\A{_SEGMENT}(?:/{_SEGMENT})*\Z")

SYNC_MAX_DELETES = 200
RECONCILE_MAX_DELETES = 500

API_BASE = "https://api.cloudflare.com/client/v4"
PER_PAGE = 1000  # API maximum
MAX_PAGES = 10_000


class ListPermissionError(RuntimeError):
    pass


class DeleteRefused(RuntimeError):
    """Nothing was deleted: a whole-run guard tripped."""


# ---------------------------------------------------------------- key rules


def is_safe_key(key: str) -> bool:
    return bool(SAFE_KEY.match(key))


def is_excluded(path: str) -> bool:
    """cache/ and test fixtures are not data: never uploaded, never deleted by push."""
    return path.startswith("cache/") or "/tests/" in f"/{path}"


def is_protected(key: str) -> bool:
    return key.startswith(PROTECTED_PREFIXES)


def is_owned(key: str) -> bool:
    return key in OWNED_ROOT_KEYS or key.startswith(OWNED_PREFIXES + RETIRED_PREFIXES)


def is_upload_path(path: str) -> bool:
    return path.endswith(".json") and not is_excluded(path) and not path.startswith(COMBINE_MANAGED)


def is_push_delete_path(path: str) -> bool:
    return path.endswith(".json") and not is_excluded(path)


def delete_refusal(key: str) -> str | None:
    """Why a key may never be deleted, or None."""
    if not is_safe_key(key):
        return "key fails the safe-key allowlist"
    if not key.endswith(".json"):
        return "not a .json key"
    if is_protected(key):
        return "protected (another writer owns it)"
    if not is_owned(key):
        return "not under a deanfi-data owned prefix"
    return None


# ---------------------------------------------------------------- git


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def repo_root(path: Path) -> Path:
    """The working tree root, so git paths are root-relative wherever we run from."""
    return Path(git(path, "rev-parse", "--show-toplevel").decode().strip())


def nul_split(output: bytes) -> list[str]:
    return [p for p in output.decode("utf-8", "surrogateescape").split("\0") if p]


def has_commit(repo: Path, sha: str) -> bool:
    return subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True
    ).returncode == 0


def ensure_commit(repo: Path, sha: str, remote: str) -> bool:
    """True when sha is a usable commit, fetching it (depth 1) if needed."""
    if not sha or re.fullmatch(r"0+", sha) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        return False
    if has_commit(repo, sha):
        return True
    subprocess.run(
        ["git", "-C", str(repo), "fetch", "--no-tags", "--depth=1", remote, sha], capture_output=True
    )
    return has_commit(repo, sha)


def diff_paths(repo: Path, before: str, after: str, diff_filter: str) -> list[str]:
    return nul_split(git(repo, "diff", "-z", "--name-only", "--no-renames", f"--diff-filter={diff_filter}", before, after))


def fetch_main(repo: Path, remote: str) -> str:
    """Fetch the current main tip into refs/remotes/<remote>/main; return its SHA."""
    git(repo, "fetch", "--no-tags", "--depth=1", remote, f"+refs/heads/main:refs/remotes/{remote}/main")
    return git(repo, "rev-parse", f"refs/remotes/{remote}/main").decode().strip()


def remote_main_sha(repo: Path, remote: str) -> str:
    """The SHA origin's main points at right now (no fetch)."""
    out = git(repo, "ls-remote", remote, "refs/heads/main").decode().split()
    return out[0] if out else ""


# ---------------------------------------------------------------- R2 client


class R2Client(Protocol):
    def put(self, key: str, path: Path) -> bool: ...
    def delete(self, key: str) -> bool: ...


# A put or delete is retried after these pauses (seconds): wrangler sometimes fails one
# request with "fetch failed" on a runner network blip. Both calls are idempotent.
WRANGLER_RETRY_DELAYS = (5, 15)


class WranglerClient:
    """wrangler 4: a 404 on delete prints "Delete complete." and exits 0, so an
    already-missing key is success and any non-zero exit is a real failure."""

    def __init__(self, bucket: str, *, retry_delays: Iterable[float] = WRANGLER_RETRY_DELAYS, sleep: Callable[[float], None] = time.sleep):
        self.bucket = bucket
        self.retry_delays = tuple(retry_delays)
        self.sleep = sleep

    def _run(self, *args: str) -> bool:
        command = ["wrangler", "r2", "object", *args, "--remote"]
        for delay in (*self.retry_delays, None):
            if subprocess.run(command).returncode == 0:
                return True
            if delay is None:
                return False
            print(f"wrangler r2 object {args[0]} {args[1]} failed; retrying in {delay}s", flush=True)
            self.sleep(delay)
        return False

    def put(self, key: str, path: Path) -> bool:
        if not is_safe_key(key):
            raise ValueError(f"unsafe key {key!r}")
        return self._run("put", f"{self.bucket}/{key}", f"--file={path}")

    def delete(self, key: str) -> bool:
        if delete_refusal(key):
            raise ValueError(f"refusing to delete {key!r}: {delete_refusal(key)}")
        return self._run("delete", f"{self.bucket}/{key}")


# ---------------------------------------------------------------- shared delete


@dataclass
class DeleteResult:
    deleted: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    refused: list[tuple[str, str]] = field(default_factory=list)
    vetoed: list[str] = field(default_factory=list)
    stopped: str = ""


def guarded_delete(
    repo: Path,
    candidates: Iterable[str],
    client: R2Client,
    *,
    cap: int,
    allow_large: bool = False,
    remote: str = "origin",
    expected_main_sha: str | None = None,
    log: Callable[[str], None] = print,
) -> DeleteResult:
    """The only path to a delete, used by both workflows.

    Raises DeleteRefused (nothing deleted) when origin/main moved since planning, the
    remaining candidates exceed the cap, or git fails. Before each delete it checks
    origin's main with ls-remote; if main moved since the vetted snapshot it stops
    and sets result.stopped (keys already deleted stay deleted).
    """
    repo = repo_root(repo)
    result = DeleteResult()
    eligible = []
    for key in dict.fromkeys(candidates):
        reason = delete_refusal(key)
        if reason:
            result.refused.append((key, reason))
            log(f"refused (not deleted): {key!r}: {reason}")
        else:
            eligible.append(key)

    try:
        main_sha = fetch_main(repo, remote)
        tracked_on_main = set(nul_split(git(repo, "ls-tree", "-r", "-z", "--full-tree", "--name-only", main_sha)))
    except subprocess.CalledProcessError as error:
        raise DeleteRefused(f"could not fetch and read origin/main ({error.stderr.decode(errors='replace').strip()}); nothing was deleted.") from error
    if expected_main_sha and main_sha != expected_main_sha:
        raise DeleteRefused(
            f"origin/main moved from {expected_main_sha} to {main_sha} since the plan was made; "
            "nothing was deleted. Re-run the workflow to plan against the current main."
        )
    remaining = []
    for key in eligible:
        if key in tracked_on_main:
            result.vetoed.append(key)
            log(f"kept (tracked in origin/main {main_sha[:12]}): {key}")
        else:
            remaining.append(key)

    if len(remaining) > cap and not allow_large:
        raise DeleteRefused(f"{len(remaining)} deletions exceed the cap of {cap}; nothing was deleted.")

    for index, key in enumerate(remaining):
        try:
            current = remote_main_sha(repo, remote)
        except subprocess.CalledProcessError:
            current = "(ls-remote failed)"
        if current != main_sha:
            result.stopped = (
                f"origin/main moved from {main_sha} to {current} during the delete batch; stopped after "
                f"{len(result.deleted)} deletion(s), {len(remaining) - index} skipped. Re-run r2-reconcile.yml "
                "(dry run first) to plan against the current main."
            )
            log(f"::error::{result.stopped}")
            break
        if client.delete(key):
            result.deleted.append(key)
            log(f"deleted (or already absent): {key}")
        else:
            result.failed.append(key)
            log(f"FAILED to delete: {key}")
    return result


# ---------------------------------------------------------------- sync (push mirror)


@dataclass
class SyncPlan:
    uploads: list[str]
    deletions: list[str]
    warnings: list[str]


def plan_sync(repo: Path, *, event: str, ref: str, before: str, after: str, replay_from: str, remote: str = "origin") -> SyncPlan:
    repo = repo_root(repo)
    if event == "workflow_dispatch" and not replay_from:
        uploads = [p for p in nul_split(git(repo, "ls-files", "-z", "--", "*.json")) if is_upload_path(p)]
        return SyncPlan(uploads, [], [])

    warnings = []
    if replay_from:
        if ref != "refs/heads/main":
            raise DeleteRefused(f"replay_from_sha is only allowed on refs/heads/main, not {ref}")
        if not re.fullmatch(r"[0-9a-f]{40}", replay_from):
            raise DeleteRefused("replay_from_sha must be a full 40-character commit SHA")
        if not ensure_commit(repo, replay_from, remote):
            raise DeleteRefused(f"could not fetch replay_from_sha {replay_from}")
        before = replay_from

    if ensure_commit(repo, before, remote):
        start = before
        deletions = [p for p in diff_paths(repo, before, after, "D") if is_push_delete_path(p)]
    else:
        # Without a verified before tree the deleted set is unknown: upload only.
        start = git(repo, "rev-parse", "--verify", f"{after}^").decode().strip()
        deletions = []
        warnings.append(
            f"Push before SHA unavailable ({before!r}): uploaded changes from {after}^..{after} only "
            "and deleted nothing. Run r2-reconcile.yml to clean up any deletions."
        )
    uploads = [p for p in diff_paths(repo, start, after, "d") if is_upload_path(p)]
    return SyncPlan(uploads, deletions, warnings)


def run_sync(
    repo: Path,
    client: R2Client,
    *,
    event: str,
    ref: str,
    before: str,
    after: str,
    replay_from: str = "",
    allow_large: bool = False,
    cap: int = SYNC_MAX_DELETES,
    remote: str = "origin",
    log: Callable[[str], None] = print,
) -> int:
    repo = repo_root(repo)
    try:
        plan = plan_sync(repo, event=event, ref=ref, before=before, after=after, replay_from=replay_from, remote=remote)
    except DeleteRefused as error:
        log(f"::error::{error}")
        return 1
    for warning in plan.warnings:
        log(f"::warning::{warning}")
    log(f"Planned: {len(plan.uploads)} upload(s), {len(plan.deletions)} deletion(s)")

    upload_failures = []
    for path in plan.uploads:
        file = repo / path
        if not is_safe_key(path):
            upload_failures.append(path)
            log(f"FAILED upload (key fails the safe-key allowlist): {path!r}")
        elif not file.is_file():
            upload_failures.append(path)
            log(f"FAILED upload (file missing): {path!r}")
        elif client.put(path, file):
            log(f"uploaded: {path}")
        else:
            upload_failures.append(path)
            log(f"FAILED upload: {path}")
    if upload_failures:
        log(f"::error::{len(upload_failures)} upload(s) failed; no deletions were attempted.")
        return 1

    if not plan.deletions:
        return 0
    try:
        result = guarded_delete(repo, plan.deletions, client, cap=cap, allow_large=allow_large, remote=remote, log=log)
    except DeleteRefused as error:
        hint = f" To apply it, run sync-to-r2.yml on main with replay_from_sha={before} and allow_large_delete=true." if "cap" in str(error) else ""
        log(f"::error::{error}{hint}")
        return 1
    log(
        f"Deleted {len(result.deleted)}, kept {len(result.vetoed)} tracked on main, "
        f"refused {len(result.refused)}, failed {len(result.failed)}"
    )
    return 1 if result.failed or result.stopped else 0


# ---------------------------------------------------------------- reconcile


def iter_objects(fetch_page: Callable[[str | None], dict]) -> Iterator[dict]:
    """Yield every object, following result_info.cursor until is_truncated is false."""
    cursor = None
    for _ in range(MAX_PAGES):
        page = fetch_page(cursor)
        if not page.get("success", False):
            raise RuntimeError(f"Cloudflare API returned success=false: {page.get('errors')}")
        yield from page.get("result") or []
        info = page.get("result_info") or {}
        if not info.get("is_truncated"):
            return
        cursor = info.get("cursor")
        if not cursor:
            raise RuntimeError("Listing is truncated but the API returned no cursor")
    raise RuntimeError(f"Listing did not finish within {MAX_PAGES} pages")


def cloudflare_fetch_page(account_id: str, bucket: str, token: str) -> Callable[[str | None], dict]:
    """GET /accounts/{account_id}/r2/buckets/{bucket_name}/objects, one page per call."""
    base = (
        f"{API_BASE}/accounts/{urllib.parse.quote(account_id, safe='')}"
        f"/r2/buckets/{urllib.parse.quote(bucket, safe='')}/objects"
    )

    def fetch(cursor: str | None) -> dict:
        params = {"per_page": str(PER_PAGE)}
        if cursor:
            params["cursor"] = cursor
        request = urllib.request.Request(
            f"{base}?{urllib.parse.urlencode(params)}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 403:
                raise ListPermissionError(
                    "Cloudflare API returned 403 listing bucket objects: CLOUDFLARE_API_TOKEN "
                    "lacks permission to list R2 objects. Give the token 'Account > Workers R2 "
                    "Storage > Read' (or Edit) for this account and re-run."
                ) from error
            body = error.read().decode("utf-8", "replace")[:2000]
            raise RuntimeError(f"Cloudflare API returned HTTP {error.code} listing objects: {body}") from error

    return fetch


def classify(objects: Iterable[dict], tracked_paths: Iterable[str]) -> dict:
    """Split listed objects into orphans and report-only groups.

    Every tracked .json file vetoes deletion, including ones excluded from upload;
    those are reported as excluded_present for a manual decision.
    """
    tracked_json = {p for p in tracked_paths if p.endswith(".json")}
    desired = {p for p in tracked_json if is_upload_path(p)}
    groups = {name: [] for name in ("orphans", "unsafe_orphans", "excluded_present", "unowned", "protected")}
    result = {"listed_count": 0, "in_sync_count": 0, "non_json_owned_count": 0, "desired_count": len(desired)}
    listed = set()
    for obj in objects:
        key = obj["key"]
        listed.add(key)
        result["listed_count"] += 1
        entry = {"key": key, "size": int(obj.get("size") or 0)}
        if is_protected(key):
            groups["protected"].append(entry)
        elif key in desired:
            result["in_sync_count"] += 1
        elif key in tracked_json:
            groups["excluded_present"].append(entry)
        elif not is_owned(key):
            groups["unowned"].append(entry)
        elif not key.endswith(".json"):
            result["non_json_owned_count"] += 1
        elif delete_refusal(key):
            groups["unsafe_orphans"].append(entry)
        else:
            groups["orphans"].append(entry)
    for name, entries in groups.items():
        result[name] = sorted(entries, key=lambda e: e["key"])
    result["missing_from_r2"] = sorted(desired - listed)
    result["orphan_bytes"] = sum(e["size"] for e in result["orphans"])
    result["unowned_bytes"] = sum(e["size"] for e in result["unowned"])
    return result


def render_summary(result: dict, max_rows: int = 200) -> str:
    lines = [
        "## R2 reconcile plan",
        "",
        f"- Planned against main: `{result.get('planned_main_sha', 'n/a')}`",
        f"- Objects listed: {result['listed_count']}",
        f"- Repo JSON to mirror: {result['desired_count']} "
        f"({result['in_sync_count']} present in R2, {len(result['missing_from_r2'])} missing)",
        f"- **Orphans to delete: {len(result['orphans'])} ({result['orphan_bytes']:,} bytes)**",
        f"- Orphans refused by the safe-key allowlist: {len(result['unsafe_orphans'])}",
        f"- Excluded from the mirror but present in R2 (tracked, never deleted): {len(result['excluded_present'])}",
        f"- Protected keys (other writers, never deleted): {len(result['protected'])}",
        f"- Unowned keys (outside deanfi-data prefixes, report only): "
        f"{len(result['unowned'])} ({result['unowned_bytes']:,} bytes)",
        f"- Non-JSON keys under deanfi-data prefixes (ignored): {result['non_json_owned_count']}",
    ]

    def section(title: str, entries: list[dict]) -> None:
        if not entries:
            return
        lines.extend(["", f"### {title}", "", "```"])
        lines.extend(f"{e['key']!r}  ({e['size']} bytes)" for e in entries[:max_rows])
        if len(entries) > max_rows:
            lines.append(f"... {len(entries) - max_rows} more in the plan artifact")
        lines.append("```")

    section("Orphans", result["orphans"])
    section("Orphans refused by the safe-key allowlist (delete by hand if needed)", result["unsafe_orphans"])
    section("Excluded but present (decide by hand)", result["excluded_present"])
    section("Unowned keys (report only)", result["unowned"])
    return "\n".join(lines) + "\n"


def run_plan(fetch_page: Callable[[str | None], dict], repo: Path, out_dir: Path) -> dict:
    repo = repo_root(repo)
    tracked = nul_split(git(repo, "ls-files", "-z", "--full-name"))
    if not any(is_upload_path(p) for p in tracked):
        raise RuntimeError("No tracked JSON files found; refusing to plan against an empty checkout")
    result = classify(iter_objects(fetch_page), tracked)
    result["planned_main_sha"] = git(repo, "rev-parse", "HEAD").decode().strip()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "orphans.txt").write_text("".join(f"{e['key']}\n" for e in result["orphans"]))
    (out_dir / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    (out_dir / "summary.md").write_text(render_summary(result))
    return result


def run_apply(
    repo: Path,
    plan_dir: Path,
    client: R2Client,
    *,
    confirm_large: bool = False,
    cap: int = RECONCILE_MAX_DELETES,
    remote: str = "origin",
    log: Callable[[str], None] = print,
) -> int:
    report = json.loads((plan_dir / "report.json").read_text())
    try:
        result = guarded_delete(
            repo,
            [e["key"] for e in report["orphans"]],
            client,
            cap=cap,
            allow_large=confirm_large,
            remote=remote,
            expected_main_sha=report["planned_main_sha"],
            log=log,
        )
    except DeleteRefused as error:
        log(f"::error::{error}")
        return 1
    log(
        f"Applied: deleted {len(result.deleted)}, kept {len(result.vetoed)} tracked on main, "
        f"refused {len(result.refused)}, failed {len(result.failed)}"
    )
    return 1 if result.failed or result.stopped else 0


# ---------------------------------------------------------------- CLI


def _env(*names: str) -> dict[str, str]:
    values = {name: os.environ.get(name, "") for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise SystemExit(f"Missing environment: {', '.join(missing)}")
    return values


def _summary_log() -> Callable[[str], None]:
    path = os.environ.get("GITHUB_STEP_SUMMARY")

    def log(line: str) -> None:
        print(line, flush=True)
        if path and line.startswith(("::error::", "::warning::", "Deleted ", "Applied:", "Planned:", "kept ", "refused ")):
            with open(path, "a") as summary:
                summary.write(re.sub(r"^::(error|warning)::", r"**\1:** ", line) + "\n\n")

    return log


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sync")
    s.add_argument("--event", required=True)
    s.add_argument("--ref", required=True)
    s.add_argument("--before", default="")
    s.add_argument("--after", required=True)
    s.add_argument("--replay-from", default="")
    s.add_argument("--allow-large-delete", default="false")
    p = sub.add_parser("plan")
    p.add_argument("--out", required=True, type=Path)
    a = sub.add_parser("apply")
    a.add_argument("--plan", required=True, type=Path)
    a.add_argument("--confirm-large-delete", default="false")
    args = parser.parse_args(argv)
    repo = repo_root(Path("."))

    if args.command == "sync":
        env = _env("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "R2_BUCKET_NAME")
        return run_sync(
            repo,
            WranglerClient(env["R2_BUCKET_NAME"]),
            event=args.event,
            ref=args.ref,
            before=args.before,
            after=args.after,
            replay_from=args.replay_from,
            allow_large=args.allow_large_delete == "true",
            log=_summary_log(),
        )
    if args.command == "apply":
        env = _env("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "R2_BUCKET_NAME")
        return run_apply(
            repo, args.plan, WranglerClient(env["R2_BUCKET_NAME"]),
            confirm_large=args.confirm_large_delete == "true", log=_summary_log(),
        )

    env = _env("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "R2_BUCKET_NAME")
    fetch = cloudflare_fetch_page(env["CLOUDFLARE_ACCOUNT_ID"], env["R2_BUCKET_NAME"], env["CLOUDFLARE_API_TOKEN"])
    try:
        result = run_plan(fetch, repo, args.out)
    except ListPermissionError as error:
        print(f"::error title=R2 list permission::{error}")
        return 3
    print(f"orphans={len(result['orphans'])} bytes={result['orphan_bytes']} unowned={len(result['unowned'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
