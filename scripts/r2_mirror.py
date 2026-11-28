#!/usr/bin/env python3
"""Rules for mirroring this repo's JSON to the R2 bucket, and orphan detection.

R2 is not only a mirror of this repo. Other writers own some keys, and nothing here
may delete them:
  - deanfi-website market-pulse-daily.yml and market-pulse-card-upload.yml write
    marketpulse/cards/<date>.png; the site's default images live under defaults/.
  - combine-daily-snapshots.yml uploads dailycombined/market_snapshot.json,
    dailycombined/market_pulse_input.json and
    dailycombined/archive/<market_date>/market_pulse_input.json itself.
deanfi-collectors writes to R2 only by pushing to this repo.

Subcommands:
  filter [--deletions]  Read repo paths on stdin; print the ones sync-to-r2.yml mirrors.
                        With --deletions, also drop protected keys.
  plan --out DIR        List the bucket through the Cloudflare API and write the orphan
                        plan (orphans.txt, report.json, summary.md) to DIR.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Iterable, Iterator

# Keys other systems write. Never deleted by sync-to-r2.yml or r2-reconcile.yml.
PROTECTED_PREFIXES = (
    "marketpulse/",  # deanfi-website: marketpulse/cards/<date>.png
    "defaults/",  # deanfi-website default images
    "dailycombined/archive/",  # combine-daily-snapshots.yml archive
    "dailycombined/market_snapshot.json",  # combine-daily-snapshots.yml
    "dailycombined/market_pulse_input.json",  # combine-daily-snapshots.yml
)

# wrangler puts the key into the API path unencoded, so only delete plain keys.
SAFE_KEY = re.compile(r"^[A-Za-z0-9._/-]+$")

API_BASE = "https://api.cloudflare.com/client/v4"
PER_PAGE = 1000  # API maximum
MAX_PAGES = 10_000


class ListPermissionError(RuntimeError):
    pass


def is_excluded(path: str) -> bool:
    """cache/ and test fixtures are not data and are never mirrored."""
    return path.startswith("cache/") or "/tests/" in f"/{path}"


def is_syncable(path: str) -> bool:
    return path.endswith(".json") and not is_excluded(path)


def is_protected(key: str) -> bool:
    return key.startswith(PROTECTED_PREFIXES)


def filter_paths(paths: Iterable[str], deletions: bool = False) -> list[str]:
    out = []
    for raw in paths:
        path = raw.strip()
        if not path or not is_syncable(path):
            continue
        if deletions and is_protected(path):
            continue
        out.append(path)
    return out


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

    An orphan is a .json key in a repo-owned location (a top-level directory tracked
    here, or the bucket root) that is not in the desired set and not protected.
    """
    tracked = [p for p in tracked_paths if p]
    desired = {p for p in tracked if is_syncable(p)}
    owned_dirs = {p.split("/", 1)[0] for p in tracked if "/" in p}

    result = {
        "orphans": [],
        "unsafe_orphans": [],
        "unowned": [],
        "protected": [],
        "desired_count": len(desired),
        "listed_count": 0,
        "in_sync_count": 0,
        "missing_from_r2": [],
        "non_json_owned_count": 0,
    }
    listed_keys = set()
    for obj in objects:
        key = obj["key"]
        listed_keys.add(key)
        result["listed_count"] += 1
        entry = {"key": key, "size": int(obj.get("size") or 0)}
        first = key.split("/", 1)[0]
        owned = ("/" in key and first in owned_dirs) or ("/" not in key and key.endswith(".json"))
        if is_protected(key):
            result["protected"].append(entry)
        elif not owned:
            result["unowned"].append(entry)
        elif not key.endswith(".json"):
            result["non_json_owned_count"] += 1
        elif key in desired:
            result["in_sync_count"] += 1
        elif SAFE_KEY.match(key):
            result["orphans"].append(entry)
        else:
            result["unsafe_orphans"].append(entry)
    result["missing_from_r2"] = sorted(desired - listed_keys)
    for group in ("orphans", "unsafe_orphans", "unowned", "protected"):
        result[group].sort(key=lambda e: e["key"])
    result["orphan_bytes"] = sum(e["size"] for e in result["orphans"])
    result["unowned_bytes"] = sum(e["size"] for e in result["unowned"])
    return result


def render_summary(result: dict, max_rows: int = 200) -> str:
    lines = [
        "## R2 reconcile plan",
        "",
        f"- Objects listed: {result['listed_count']}",
        f"- Desired JSON files in repo: {result['desired_count']} "
        f"({result['in_sync_count']} present in R2, {len(result['missing_from_r2'])} missing)",
        f"- **Orphans to delete: {len(result['orphans'])} ({result['orphan_bytes']:,} bytes)**",
        f"- Orphans skipped for unusual characters: {len(result['unsafe_orphans'])}",
        f"- Protected keys (other writers, never deleted): {len(result['protected'])}",
        f"- Unowned keys (outside repo-owned prefixes, report only): "
        f"{len(result['unowned'])} ({result['unowned_bytes']:,} bytes)",
        f"- Non-JSON keys under repo-owned prefixes (ignored): {result['non_json_owned_count']}",
    ]

    def section(title: str, entries: list[dict]) -> None:
        if not entries:
            return
        lines.extend(["", f"### {title}", "", "```"])
        lines.extend(f"{e['key']}  ({e['size']} bytes)" for e in entries[:max_rows])
        if len(entries) > max_rows:
            lines.append(f"... {len(entries) - max_rows} more in the plan artifact")
        lines.append("```")

    section("Orphans", result["orphans"])
    section("Orphans skipped for unusual characters (delete by hand if needed)", result["unsafe_orphans"])
    section("Unowned keys (report only)", result["unowned"])
    return "\n".join(lines) + "\n"


def tracked_files(repo_root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files", "-z"], check=True, capture_output=True
    ).stdout.decode()
    return [p for p in out.split("\0") if p]


def run_plan(fetch_page: Callable[[str | None], dict], tracked: list[str], out_dir: Path) -> dict:
    if not any(is_syncable(p) for p in tracked):
        raise RuntimeError("No tracked JSON files found; refusing to plan against an empty checkout")
    result = classify(iter_objects(fetch_page), tracked)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "orphans.txt").write_text("".join(f"{e['key']}\n" for e in result["orphans"]))
    (out_dir / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    (out_dir / "summary.md").write_text(render_summary(result))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("filter")
    f.add_argument("--deletions", action="store_true")
    p = sub.add_parser("plan")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--repo", default=".", type=Path)
    args = parser.parse_args(argv)

    if args.command == "filter":
        sys.stdout.write("".join(f"{p}\n" for p in filter_paths(sys.stdin, deletions=args.deletions)))
        return 0

    env = {name: os.environ.get(name, "") for name in ("CLOUDFLARE_ACCOUNT_ID", "R2_BUCKET_NAME", "CLOUDFLARE_API_TOKEN")}
    missing = [name for name, value in env.items() if not value]
    if missing:
        print(f"Missing environment: {', '.join(missing)}", file=sys.stderr)
        return 2
    fetch = cloudflare_fetch_page(env["CLOUDFLARE_ACCOUNT_ID"], env["R2_BUCKET_NAME"], env["CLOUDFLARE_API_TOKEN"])
    try:
        result = run_plan(fetch, tracked_files(args.repo), args.out)
    except ListPermissionError as error:
        print(f"::error title=R2 list permission::{error}")
        return 3
    print(f"orphans={len(result['orphans'])} bytes={result['orphan_bytes']} unowned={len(result['unowned'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
