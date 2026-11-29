#!/usr/bin/env python3
"""Build the fallback stats object from a Market Pulse input.

combine-daily-snapshots.yml uploads it to
dailycombined/archive/<market_date>/fallback_stats.json whenever the core
market data is valid for the market date, even when catalysts or other checks
block the main input, so the website still has the session's numbers.

Valid core: a market date, an S&P 500 (^GSPC) row with numeric close, change
and change_percent, breadth for that market date with numeric advances and
declines, and non-empty sector counts.

Usage:
    python3 dailycombined/fallback_stats.py dailycombined/market_pulse_input.json OUT.json
Exit codes: 0 written, 1 core not valid (nothing written).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

SCHEMA = "fallback-stats-v1"
SP500_SYMBOL = "^GSPC"


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value


def build_fallback_stats(pulse_input: Dict[str, Any], now_utc: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """Return the fallback stats object, or None when the core is not valid for the market date."""
    metadata = pulse_input.get("metadata") if isinstance(pulse_input.get("metadata"), dict) else {}
    core = pulse_input.get("core") if isinstance(pulse_input.get("core"), dict) else {}
    market_date = metadata.get("market_date")
    if not isinstance(market_date, str) or not market_date:
        return None

    closes = [row for row in core.get("major_index_closes") or [] if isinstance(row, dict)]
    sp500 = next((row for row in closes if row.get("symbol") == SP500_SYMBOL), None)
    if not sp500 or not all(_number(sp500.get(k)) for k in ("close", "change", "change_percent")):
        return None

    breadth = core.get("breadth") if isinstance(core.get("breadth"), dict) else {}
    if breadth.get("market_date") != market_date or not (_number(breadth.get("advances")) and _number(breadth.get("declines"))):
        return None

    sector_counts = core.get("sector_counts") if isinstance(core.get("sector_counts"), dict) else {}
    if not sector_counts or not sector_counts.get("total"):
        return None

    return {
        "schema": SCHEMA,
        "market_date": market_date,
        "generated_at": (now_utc or datetime.now(timezone.utc)).isoformat(),
        "timezone": "America/New_York",
        "core": {
            "major_index_closes": closes,
            "breadth": {
                "market_date": market_date,
                "advances": breadth["advances"],
                "declines": breadth["declines"],
            },
            "sector_counts": sector_counts,
            "sector_leaders": core.get("sector_leaders") or [],
            "sector_laggards": core.get("sector_laggards") or [],
        },
        "source": "combine",
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("usage: fallback_stats.py MARKET_PULSE_INPUT OUTPUT", file=sys.stderr)
        return 2
    try:
        pulse_input = json.loads(Path(args[0]).read_text())
    except (OSError, ValueError) as exc:
        print(f"Cannot read {args[0]}: {exc}")
        return 1
    stats = build_fallback_stats(pulse_input) if isinstance(pulse_input, dict) else None
    if stats is None:
        print("Core market data is not valid for the market date; no fallback stats.")
        return 1
    Path(args[1]).write_text(json.dumps(stats, indent=2))
    print(f"Fallback stats written for {stats['market_date']}")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
