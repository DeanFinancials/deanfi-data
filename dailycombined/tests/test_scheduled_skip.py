"""combine-daily-snapshots.yml: the fallback cron skips a session already built."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

DAILYCOMBINED_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DAILYCOMBINED_DIR.parent
sys.path.insert(0, str(DAILYCOMBINED_DIR))

import scheduled_skip  # noqa: E402

WORKFLOW = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "combine-daily-snapshots.yml").read_text())


def _repo(tmp_path, breadth_date, input_date=None, is_valid=True):
    (tmp_path / "advance-decline").mkdir()
    (tmp_path / "advance-decline" / "daily_breadth.json").write_text(json.dumps({"data": {"date": breadth_date}}))
    if input_date is not None:
        (tmp_path / "dailycombined").mkdir()
        (tmp_path / "dailycombined" / "market_pulse_input.json").write_text(json.dumps({
            "metadata": {"market_date": input_date}, "validation": {"is_valid": is_valid},
        }))
    return tmp_path


AFTER_CLOSE = datetime(2026, 11, 28, 5, 10, tzinfo=timezone.utc)  # Sat 00:10 EST, after Friday's session


@pytest.mark.parametrize("input_date,is_valid,status,expected", [
    (None, True, 200, "public archive"),             # R2 has tonight's archive
    ("2026-11-27", True, 200, "public archive"),
    ("2026-11-27", True, 404, None),                 # git says built but R2 lacks it: rebuild
    ("2026-11-27", True, None, "already committed"), # R2 unreachable: trust a valid commit
    ("2026-11-25", True, None, None),                # R2 unreachable, older commit
    ("2026-11-27", False, None, None),               # R2 unreachable, invalid commit
    (None, True, 404, None),
])
def test_decide_after_the_close(tmp_path, input_date, is_valid, status, expected):
    repo = _repo(tmp_path, "2026-11-27", input_date, is_valid)
    seen = []
    reason = scheduled_skip.decide(repo, AFTER_CLOSE, head=lambda d: seen.append(d) or status)
    assert seen == ["2026-11-27"]
    assert (reason is None) if expected is None else (expected in reason)


@pytest.mark.parametrize("now", [
    datetime(2026, 11, 27, 15, 0, tzinfo=timezone.utc),  # Fri 10:00 EST: the breadth date is today's intraday one
    datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc),  # breadth date in the future
])
def test_open_session_skips_without_asking_r2(tmp_path, now):
    repo = _repo(tmp_path, "2026-11-27")
    reason = scheduled_skip.decide(repo, now, head=lambda d: pytest.fail("R2 must not be asked"))
    assert "has not closed" in reason


def _catalysts(repo, market_date):
    (repo / "daily-news").mkdir(exist_ok=True)
    (repo / "daily-news" / "market_catalysts.json").write_text(json.dumps({"metadata": {"market_date": market_date}}))


# GitHub started the 05:10 UTC cron at 21:54 UTC on 2026-12-11 (16:54 EST): Thursday's session
# had closed, but daily-news (from 21:00 ET) had not yet pushed its catalysts.
LATE_CRON_EVENING = datetime(2026, 12, 11, 21, 54, tzinfo=timezone.utc)


@pytest.mark.parametrize("catalyst_date,expected", [
    ("2026-12-10", "has not published catalysts for 2026-12-11"),  # yesterday's catalysts
    (None, "has not published catalysts for 2026-12-11"),          # no catalysts file
    ("2026-12-11", None),                                          # catalysts are out: build
])
def test_late_cron_on_the_session_evening_waits_for_catalysts(tmp_path, catalyst_date, expected):
    repo = _repo(tmp_path, "2026-12-11")
    if catalyst_date:
        _catalysts(repo, catalyst_date)
    reason = scheduled_skip.decide(repo, LATE_CRON_EVENING, head=lambda d: 404)
    assert (reason is None) if expected is None else (expected in reason)


def test_after_midnight_missing_catalysts_still_build_and_fail_loudly(tmp_path):
    repo = _repo(tmp_path, "2026-11-27")
    _catalysts(repo, "2026-11-26")
    assert scheduled_skip.decide(repo, AFTER_CLOSE, head=lambda d: 404) is None


def test_archive_reason_wins_over_missing_catalysts(tmp_path):
    repo = _repo(tmp_path, "2026-12-11")
    assert "public archive" in scheduled_skip.decide(repo, LATE_CRON_EVENING, head=lambda d: 200)


def test_session_evening_ends_at_midnight_new_york():
    assert scheduled_skip.session_evening("2026-12-11", datetime(2026, 12, 12, 4, 59, tzinfo=timezone.utc))
    assert not scheduled_skip.session_evening("2026-12-11", datetime(2026, 12, 12, 5, 0, tzinfo=timezone.utc))  # 00:00 EST
    assert not scheduled_skip.session_evening("2026-07-14", datetime(2026, 7, 15, 4, 0, tzinfo=timezone.utc))  # 00:00 EDT


def test_guard_checkout_includes_the_catalysts():
    checkout = WORKFLOW["jobs"]["scheduled-guard"]["steps"][0]
    assert "daily-news" in checkout["with"]["sparse-checkout"].split()


def test_session_closed_at_16_new_york():
    assert not scheduled_skip.session_closed("2026-07-14", datetime(2026, 7, 14, 19, 59, tzinfo=timezone.utc))
    assert scheduled_skip.session_closed("2026-07-14", datetime(2026, 7, 14, 20, 0, tzinfo=timezone.utc))  # 16:00 EDT


def test_missing_breadth_never_skips(tmp_path):
    assert scheduled_skip.decide(tmp_path, AFTER_CLOSE, head=lambda d: 200) is None


def test_archive_status_treats_network_errors_as_unknown(monkeypatch):
    def boom(*args, **kwargs):
        raise scheduled_skip.urllib.error.URLError("offline")
    monkeypatch.setattr(scheduled_skip.urllib.request, "urlopen", boom)
    assert scheduled_skip.archive_status("2026-11-27") is None


@pytest.mark.parametrize("status,expected", [(200, "skip=true\n"), (404, "skip=false\n")])
def test_main_writes_skip(tmp_path, capsys, monkeypatch, status, expected):
    (tmp_path / "repo").mkdir()
    repo = _repo(tmp_path / "repo", "2026-11-27")
    real_decide = scheduled_skip.decide
    monkeypatch.setattr(scheduled_skip, "decide", lambda r: real_decide(r, AFTER_CLOSE, head=lambda d: status))
    output = tmp_path / "out"
    assert scheduled_skip.main(["--repo", str(repo), "--output", str(output)]) == 0
    assert output.read_text() == expected
    assert ("::notice" in capsys.readouterr().out) is (expected == "skip=true\n")


def test_workflow_guards_only_scheduled_runs():
    assert [entry["cron"] for entry in WORKFLOW[True]["schedule"]] == ["10 5 * * 2-6"]  # PyYAML reads `on:` as True
    guard = WORKFLOW["jobs"]["scheduled-guard"]
    steps = {step["name"]: step for step in guard["steps"]}
    run_step = steps["Skip if this session's input is already built"]
    assert run_step["if"] == "github.event_name == 'schedule'"
    assert run_step["continue-on-error"] is True
    assert "python3 dailycombined/scheduled_skip.py" in run_step["run"]

    combine = WORKFLOW["jobs"]["combine-snapshots"]
    assert combine["needs"] == "scheduled-guard"
    assert combine["if"] == "needs.scheduled-guard.outputs.skip != 'true'"


def test_workflow_concurrency_queues_without_cancelling():
    assert WORKFLOW["concurrency"] == {"group": "combine-daily-snapshots", "queue": "max", "cancel-in-progress": False}


def test_commit_step_commits_the_input_only_when_valid():
    commit = next(s for s in WORKFLOW["jobs"]["combine-snapshots"]["steps"] if s["name"] == "Optional - Commit to repository")
    run = commit["run"]
    check = run.index("if python3 dailycombined/validate_market_pulse_input.py dailycombined/market_pulse_input.json")
    assert check < run.index("git add dailycombined/market_snapshot.json dailycombined/market_pulse_input.json")


def test_invalid_input_is_restored_before_the_push_retry_rebases():
    commit = next(s for s in WORKFLOW["jobs"]["combine-snapshots"]["steps"] if s["name"] == "Optional - Commit to repository")
    run = commit["run"]
    restore = run.index("git checkout -- dailycombined/market_pulse_input.json")
    assert run.index("Market Pulse input missing or invalid") < restore < run.index("git pull --rebase origin main")
