"""fallback_stats.json: the session's core numbers, published even when the main input is blocked."""

import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

DAILYCOMBINED_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DAILYCOMBINED_DIR.parent
sys.path.insert(0, str(DAILYCOMBINED_DIR))

import fallback_stats  # noqa: E402

NOW = datetime(2026, 11, 28, 5, 0, tzinfo=timezone.utc)
INPUT = {
    "metadata": {"market_date": "2026-11-27"},
    "core": {
        "major_index_closes": [
            {"symbol": "^GSPC", "name": "S&P 500", "close": 7297.49, "change": 114.71, "change_percent": 1.6},
            {"symbol": "^DJI", "name": "Dow", "close": 50774.94, "change": 591.99, "change_percent": 1.18},
        ],
        "breadth": {"market_date": "2026-11-27", "advances": 409, "declines": 92, "unchanged": 1},
        "sector_counts": {"total": 11, "up": 9, "down": 2, "flat": 0},
        "sector_leaders": [{"sector": "Tech", "change_percent": 2.1}],
        "sector_laggards": [{"sector": "Energy", "change_percent": -0.4}],
        "vix": {"close": 15},
    },
    "validation": {"is_valid": False, "blocking_failures": ["catalysts: ..."]},
}


def test_builds_from_a_blocked_input():
    stats = fallback_stats.build_fallback_stats(INPUT, NOW)
    assert stats == {
        "schema": "fallback-stats-v1",
        "market_date": "2026-11-27",
        "generated_at": "2026-11-28T05:00:00+00:00",
        "timezone": "America/New_York",
        "core": {
            "major_index_closes": INPUT["core"]["major_index_closes"],
            "breadth": {"market_date": "2026-11-27", "advances": 409, "declines": 92},
            "sector_counts": INPUT["core"]["sector_counts"],
            "sector_leaders": INPUT["core"]["sector_leaders"],
            "sector_laggards": INPUT["core"]["sector_laggards"],
        },
        "today_events": None,
        "source": "combine",
    }


def _with_events(status="ready"):
    payload = copy.deepcopy(INPUT)
    payload["catalysts"] = {"status": "ready", "ranked": [], "events": {
        "status": status,
        "next_market_date": "2026-11-30",
        "week_end_date": "2026-12-04",
        "scheduled": [
            {"date": "2026-11-30", "time_et": "08:30", "kind": "GDP", "name": "GDP", "source": "BEA",
             "source_url": "https://www.bea.gov/news/schedule"},
            {"date": "2026-12-04", "time_et": "08:30", "kind": "NFP", "name": "Jobs report", "source": "BLS",
             "source_url": "https://www.bls.gov/schedule/news_release/empsit.htm"},
        ] if status == "ready" else [],
        "before_open_earnings": [
            {"symbol": "WMT", "company_name": "Walmart Inc.", "date": "2026-11-30",
             "revenue_estimate": 170000000000, "eps_estimate": 0.6},
        ] if status == "ready" else [],
        "notes": [] if status == "ready" else ["events unavailable: x"],
    }}
    return payload


def test_today_events_keep_only_the_post_day():
    stats = fallback_stats.build_fallback_stats(_with_events(), NOW)
    assert stats["schema"] == "fallback-stats-v1"
    assert stats["today_events"] == {
        "market_date": "2026-11-30",
        "scheduled": [
            {"date": "2026-11-30", "time_et": "08:30", "kind": "GDP", "name": "GDP", "source": "BEA",
             "source_url": "https://www.bea.gov/news/schedule"},
        ],
        "before_open_earnings": [
            {"symbol": "WMT", "company_name": "Walmart Inc.", "date": "2026-11-30",
             "revenue_estimate": 170000000000, "eps_estimate": 0.6},
        ],
    }


def test_today_events_null_when_events_unavailable():
    assert fallback_stats.build_fallback_stats(_with_events("unavailable"), NOW)["today_events"] is None


def _broken(path, value):
    payload = copy.deepcopy(INPUT)
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return payload


@pytest.mark.parametrize("path,value", [
    (("metadata", "market_date"), None),
    (("core", "major_index_closes"), [{"symbol": "^DJI", "close": 1, "change": 1, "change_percent": 1}]),
    (("core", "major_index_closes"), [{"symbol": "^GSPC", "close": 7297.49, "change": None, "change_percent": 1.6}]),
    (("core", "breadth"), {"market_date": "2026-11-25", "advances": 409, "declines": 92}),  # another session
    (("core", "breadth"), {"market_date": "2026-11-27", "advances": None, "declines": 92}),
    (("core", "sector_counts"), {}),
])
def test_invalid_core_builds_nothing(path, value):
    assert fallback_stats.build_fallback_stats(_broken(path, value), NOW) is None


def test_cli(tmp_path):
    src, out = tmp_path / "in.json", tmp_path / "out.json"
    src.write_text(json.dumps(INPUT))
    assert fallback_stats.main([str(src), str(out)]) == 0
    assert json.loads(out.read_text())["market_date"] == "2026-11-27"
    src.write_text(json.dumps(_broken(("core", "sector_counts"), {})))
    out.unlink()
    assert fallback_stats.main([str(src), str(out)]) == 1
    assert not out.exists()


def test_workflow_uploads_fallback_stats_before_the_validation_gate():
    steps = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "combine-daily-snapshots.yml").read_text())["jobs"]["combine-snapshots"]["steps"]
    names = [step["name"] for step in steps]
    upload = steps[names.index("Upload fallback stats to R2")]
    assert names.index("Install Wrangler") < names.index("Upload fallback stats to R2") < names.index("Validate Market Pulse input")
    assert upload["continue-on-error"] is True
    assert "python3 dailycombined/fallback_stats.py dailycombined/market_pulse_input.json" in upload["run"]
    assert '"$R2_BUCKET_NAME/dailycombined/archive/$STATS_DATE/fallback_stats.json"' in upload["run"]
