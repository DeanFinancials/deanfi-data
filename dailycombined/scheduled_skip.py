#!/usr/bin/env python3
"""Decide whether a scheduled combine run has anything left to build.

combine-daily-snapshots.yml's fallback cron runs this before building. The
session is the one combine itself uses: advance-decline/daily_breadth.json
data.date. The run skips (no upload, no website dispatch) when:

- that session has not closed yet (a start after the open sees today's
  intraday breadth). The close is taken as 16:00 New York time, which is
  conservative on early-close days;
- the public archive https://r2.deanfi.com/dailycombined/archive/<date>/market_pulse_input.json
  answers HEAD with 200 (any other status means not built; a network error
  falls back to the git check);
- or, when R2 cannot be reached, the committed dailycombined/market_pulse_input.json
  has that market_date and passed validation.

Dispatched runs never call this and always build.

Usage:
    python3 dailycombined/scheduled_skip.py --repo . --output "$GITHUB_OUTPUT"
Appends skip=true|false to --output and prints a notice when skipping.
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Sequence
from zoneinfo import ZoneInfo

BREADTH = Path("advance-decline") / "daily_breadth.json"
PULSE_INPUT = Path("dailycombined") / "market_pulse_input.json"
ARCHIVE_URL = "https://r2.deanfi.com/dailycombined/archive/{date}/market_pulse_input.json"
NEW_YORK = ZoneInfo("America/New_York")
SESSION_CLOSE = time(16, 0)


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def breadth_market_date(repo: Path) -> Optional[str]:
    """The session combine would build: daily_breadth.json data.date."""
    payload = _load(repo / BREADTH)
    data = payload.get("data") if isinstance(payload, dict) else None
    value = data.get("date") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value else None


def session_closed(market_date: str, now_utc: datetime) -> bool:
    """True once 16:00 New York time on ``market_date`` has passed."""
    close = datetime.combine(date.fromisoformat(market_date), SESSION_CLOSE, tzinfo=NEW_YORK)
    return now_utc >= close


def archive_status(market_date: str, timeout: float = 10.0) -> Optional[int]:
    """HTTP status of a HEAD on the public archive object, or None on a network error."""
    request = urllib.request.Request(
        ARCHIVE_URL.format(date=market_date), method="HEAD", headers={"User-Agent": "deanfi-data-combine-guard"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, OSError):
        return None


def committed_input_built(repo: Path, market_date: str) -> bool:
    """True when the committed input is valid for ``market_date``."""
    payload = _load(repo / PULSE_INPUT)
    if not isinstance(payload, dict):
        return False
    metadata = payload.get("metadata") or {}
    validation = payload.get("validation") or {}
    return metadata.get("market_date") == market_date and validation.get("is_valid") is True


def decide(
    repo: Path,
    now_utc: Optional[datetime] = None,
    head: Callable[[str], Optional[int]] = archive_status,
) -> Optional[str]:
    """Return why the scheduled run should skip, or None to build."""
    now = now_utc or datetime.now(timezone.utc)
    market_date = breadth_market_date(repo)
    if not market_date:
        return None
    try:
        closed = session_closed(market_date, now)
    except ValueError:
        return None
    if not closed:
        return f"the breadth session {market_date} has not closed yet"
    status = head(market_date)
    if status == 200:
        return f"the public archive already holds the Market Pulse input for {market_date}"
    if status is None and committed_input_built(repo, market_date):
        return f"R2 unreachable; a valid Market Pulse input for {market_date} is already committed"
    return None


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Skip a scheduled combine whose input is already built")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--output", required=True, help="file to append skip=true|false to (GITHUB_OUTPUT)")
    args = parser.parse_args(argv)

    reason = decide(args.repo)
    with open(args.output, "a") as fh:
        fh.write(f"skip={'true' if reason else 'false'}\n")
    if reason:
        print(f"::notice title=Combine skipped::{reason}.")
    else:
        print("The breadth session has closed and has no Market Pulse input yet; building.")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
