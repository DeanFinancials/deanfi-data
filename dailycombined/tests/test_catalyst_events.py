"""catalysts.events and metadata.next_market_date: the pre-market post day's calendar."""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DAILYCOMBINED_DIR = REPO_ROOT / "dailycombined"
sys.path.insert(0, str(DAILYCOMBINED_DIR))

import catalyst_integration  # noqa: E402
import combine_daily_snapshots  # noqa: E402
import fund_flows  # noqa: E402
import validate_market_pulse_input  # noqa: E402


def _earnings_source(generated_at="2026-11-28 12:29:33", range_to="2026-12-28"):
    """The earnings calendar's metadata.data_sources entry, as combine_snapshots writes it."""
    return {"category": "weekly_earnings_calendar", "source": "earnings-calendar/earnings_calendar.json",
            "last_updated": generated_at, "date_range": {"from": "2026-10-29", "to": range_to}}


def _combined(market_date, earnings_rows=None, earnings_source=None):
    data = {"writer_ready": {}}
    sources = []
    if earnings_rows is not None:
        data["weekly"] = {"earnings_calendar": earnings_rows}
        sources.append(earnings_source or _earnings_source(generated_at=f"{market_date} 12:00:00",
                                                           range_to="2027-12-31"))
    return {
        "metadata": {"market_date": market_date, "generated_at": f"{market_date}T21:20:00Z",
                     "timezone": "America/New_York", "data_sources": sources, "blocks": {}},
        "data": data,
    }


def _events(rows, next_market_date="2026-11-30", market_date="2026-11-27", source=None):
    return combine_daily_snapshots.build_catalyst_events(
        {"weekly": {"earnings_calendar": rows}}, next_market_date,
        market_date=market_date, earnings_source=source or _earnings_source())


def _catalysts(market_date):
    return {
        "metadata": {"market_date": market_date, "expected_min_catalysts": 1},
        "ranked": [{"title": "x", "source": "BLS", "url": "https://www.bls.gov/x",
                    "relevance_score": 1.0, "source_tier": "official"}],
    }


def _row(symbol, revenue, *, date="2026-11-30", hour="bmo", **extra):
    return {"symbol": symbol, "date": date, "hour": hour, "revenueEstimate": revenue,
            "epsEstimate": 1.0, **extra}


@pytest.mark.parametrize("market_date,expected", [
    ("2026-11-27", "2026-11-30"),  # Friday -> Monday
    ("2026-11-25", "2026-11-27"),  # Thanksgiving skipped
    ("2026-12-24", "2026-12-28"),  # Christmas, then the weekend
    ("2026-12-31", "2027-01-04"),  # New Year's Day (Friday), then the weekend
    ("2027-12-23", "2027-12-27"),  # Christmas observed Friday 2027-12-24
    ("2026-12-01", "2026-12-02"),
])
def test_next_nyse_session(market_date, expected):
    assert fund_flows.next_nyse_session(market_date) == expected


@pytest.mark.parametrize("session,close", [
    ("2026-11-27", "13:00"), ("2026-12-24", "13:00"), ("2027-11-26", "13:00"),
    ("2026-11-30", "16:00"), ("2027-07-02", "16:00"), ("2027-12-23", "16:00"),
])
def test_early_close_flag(session, close):
    assert fund_flows.nyse_close_time_et(session) == close


def test_metadata_carries_next_session_and_early_close():
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-25"))
    assert package["metadata"]["next_market_date"] == "2026-11-27"
    assert package["metadata"]["next_market_close_et"] == "13:00"
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-27"))
    assert package["metadata"]["next_market_date"] == "2026-11-30"
    assert package["metadata"]["next_market_close_et"] == "16:00"


def test_friday_market_date_covers_next_week():
    events = combine_daily_snapshots.build_catalyst_events({}, "2026-11-30")
    assert events["status"] == "ready"
    assert events["next_market_date"] == "2026-11-30"
    assert events["week_end_date"] == "2026-12-04"
    assert events["scheduled"] == [
        {"date": "2026-12-04", "time_et": "08:30", "kind": "NFP", "name": "Jobs report", "source": "BLS",
         "source_url": "https://www.bls.gov/schedule/news_release/empsit.htm"},
    ]


def test_wednesday_market_date_covers_rest_of_week():
    # Market date Wed 2026-12-09 (FOMC day): post day Thursday, week ends Friday.
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2026-12-09"), catalysts=_catalysts("2026-12-09"))
    events = package["catalysts"]["events"]
    assert (events["next_market_date"], events["week_end_date"]) == ("2026-12-10", "2026-12-11")
    assert [(e["date"], e["kind"]) for e in events["scheduled"]] == [("2026-12-10", "CPI")]


def test_gdp_and_pce_share_date_and_time():
    scheduled = catalyst_integration.scheduled_events_between("2026-12-21", "2026-12-25")
    assert [(e["date"], e["time_et"], e["kind"], e["name"], e["source"]) for e in scheduled] == [
        ("2026-12-23", "08:30", "GDP", "GDP", "BEA"),
        ("2026-12-23", "08:30", "PCE", "PCE inflation", "BEA"),
    ]


def test_fomc_is_a_two_pm_fed_decision():
    (event,) = catalyst_integration.scheduled_events_between("2026-12-09", "2026-12-09")
    assert event == {"date": "2026-12-09", "time_et": "14:00", "kind": "FOMC", "name": "Fed decision",
                     "source": "Federal Reserve",
                     "source_url": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"}


def test_fomc_strategy_meeting_2027_10_27_is_not_a_decision_day():
    assert catalyst_integration.is_release_day("2027-10-27") is False
    assert not [e for e in catalyst_integration.scheduled_events_between("2027-10-25", "2027-10-29")
                if e["kind"] == "FOMC"]


def test_before_open_earnings_ranked_by_revenue_estimate_nulls_last():
    rows = [
        _row("NUL", None, companyName="Null Co"),
        _row("SML", 1e9, companyName="Small Corp."),
        _row("AMC", 9e11, hour="amc"),
        _row("UNK", 8e11, hour=""),
        _row("OTH", 9e11, date="2026-12-01"),
        _row("BIG", 5e10, companyName="Big Inc."),
        _row("MID", 2e10),
        _row("MD2", 1e10),
        _row("MD3", 5e9),
    ]
    events = _events(rows)
    picked = events["before_open_earnings"]
    assert [r["symbol"] for r in picked] == ["BIG", "MID", "MD2", "MD3", "SML"]
    assert picked[0] == {"symbol": "BIG", "company_name": "Big Inc.", "date": "2026-11-30",
                         "revenue_estimate": 5e10, "eps_estimate": 1.0}
    events = _events(rows[:2])
    assert [r["symbol"] for r in events["before_open_earnings"]] == ["SML", "NUL"]
    assert events["before_open_earnings"][1]["revenue_estimate"] is None


def test_company_name_falls_back_to_symbol():
    rows = [_row("AAA", 2e9), _row("BBB", 1e9, companyName=None)]
    events = _events(rows)
    assert [r["company_name"] for r in events["before_open_earnings"]] == ["AAA", "BBB"]


def test_earnings_read_even_when_optional_context_omits_them():
    combined = _combined("2026-11-27", [_row("WMT", 1.7e11, companyName="Walmart Inc.")])
    combined["metadata"]["blocks"] = {"weekly": {"status": "stale"}}
    package = combine_daily_snapshots.build_market_pulse_input(combined)
    assert package["optional_context"]["earnings"]["status"] != "included"
    assert [r["symbol"] for r in package["catalysts"]["events"]["before_open_earnings"]] == ["WMT"]


def test_missing_earnings_calendar_keeps_schedule_with_a_note():
    events = combine_daily_snapshots.build_catalyst_events({}, "2026-11-30")
    assert events["status"] == "ready"
    assert events["before_open_earnings"] == []
    assert events["notes"] == ["earnings calendar unavailable"]


def test_unavailable_when_macro_calendar_is_missing():
    events = combine_daily_snapshots.build_catalyst_events({}, "2099-05-18", market_date="2099-05-15")
    assert events["status"] == "unavailable"
    assert events["scheduled"] == [] and events["before_open_earnings"] == []
    assert events["notes"] and "outside that range" in events["notes"][0]


def test_unavailable_events_note_is_a_non_blocking_warning(monkeypatch):
    def missing(*_args):
        raise catalyst_integration.CalendarYearMissing("macro release calendar covers ['2026']; '2027-03-04' is outside that range")
    monkeypatch.setattr(catalyst_integration, "scheduled_events_between", missing)
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2027-03-03"), catalysts=_catalysts("2027-03-03"))
    events = package["catalysts"]["events"]
    assert events["status"] == "unavailable"
    assert events["notes"][0] in package["validation"]["warnings"]
    assert validate_market_pulse_input.collect_schema_errors(package) == []
    assert _blocking_failures_without_core(package) == []


def test_unavailable_never_blocks_the_input(monkeypatch):
    def boom(*_args):
        raise RuntimeError("boom")
    monkeypatch.setattr(catalyst_integration, "scheduled_events_between", boom)
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-27"), catalysts=_catalysts("2026-11-27"))
    assert package["catalysts"]["events"]["status"] == "unavailable"
    assert package["catalysts"]["events"]["notes"] == ["events unavailable: boom"]
    assert "events unavailable: boom" in package["validation"]["warnings"]
    assert not any("event" in f for f in package["validation"]["blocking_failures"])


def test_events_present_in_every_catalysts_branch():
    rows = [_row("WMT", 1.7e11, companyName="Walmart Inc.")]
    ready = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-27", rows), catalysts=_catalysts("2026-11-27"))
    incomplete = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-27", rows), catalysts=_catalysts("2026-11-26"))
    pending = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-27", rows))
    load_error_combined = _combined("2026-11-27", rows)
    load_error_combined["data"]["market_catalysts"] = {"__load_error__": "bad json"}
    load_error = combine_daily_snapshots.build_market_pulse_input(load_error_combined)
    for package, status in [(ready, "ready"), (incomplete, "incomplete"), (pending, "phase_2_pending"), (load_error, "load_error")]:
        assert package["catalysts"]["status"] == status
        assert package["catalysts"]["events"]["before_open_earnings"][0]["symbol"] == "WMT"
        assert validate_market_pulse_input.collect_schema_errors(package) == []


def test_schema_rejects_unknown_event_fields():
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-27"))
    package["catalysts"]["events"]["scheduled"] = [{"date": "2026-12-04", "time_et": "08:30", "kind": "NFP",
                                                    "name": "Jobs report", "source": "BLS", "source_url": "u",
                                                    "extra": 1}]
    assert any("Additional properties" in e for e in validate_market_pulse_input.collect_schema_errors(package))


def test_schema_accepts_archives_without_the_new_fields():
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2026-11-27"))
    del package["catalysts"]["events"]
    del package["metadata"]["next_market_date"], package["metadata"]["next_market_close_et"]
    assert validate_market_pulse_input.collect_schema_errors(package) == []


# ---- earnings calendar staleness -------------------------------------------------------------

WMT = [_row("WMT", 1.7e11, companyName="Walmart Inc.")]


def test_fresh_earnings_calendar_lists_reporters():
    events = _events(WMT, source=_earnings_source(generated_at="2026-11-24 12:00:00", range_to="2026-11-30"))
    assert [r["symbol"] for r in events["before_open_earnings"]] == ["WMT"]
    assert events["notes"] == []


def test_earnings_calendar_ending_before_post_day_is_stale():
    events = _events(WMT, source=_earnings_source(range_to="2026-11-29"))
    assert events["status"] == "ready"
    assert events["before_open_earnings"] == []
    assert events["notes"] == ["earnings calendar stale"]
    assert len(events["scheduled"]) == 1  # the macro schedule still publishes


def test_earnings_calendar_generated_more_than_three_days_before_market_date_is_stale():
    # Market date Fri 2026-11-27: generated Mon 11-23 is 4 days earlier (stale), Tue 11-24 is 3 (fresh).
    assert _events(WMT, source=_earnings_source(generated_at="2026-11-23 20:59:59"))["notes"] == ["earnings calendar stale"]
    assert _events(WMT, source=_earnings_source(generated_at="2026-11-24 12:00:00"))["notes"] == []


def test_earnings_calendar_generated_at_is_utc():
    # 2026-11-24 03:00 UTC is 22:00 ET on 11-23: four New York days before 11-27, so stale.
    assert _events(WMT, source=_earnings_source(generated_at="2026-11-24 03:00:00"))["notes"] == ["earnings calendar stale"]
    # 2026-11-24 05:00 UTC is 00:00 ET on 11-24: three days, fresh.
    assert _events(WMT, source=_earnings_source(generated_at="2026-11-24 05:00:00"))["notes"] == []


@pytest.mark.parametrize("source", [
    None,
    {"category": "weekly_earnings_calendar", "last_updated": "2026-11-26 12:00:00"},
    {"category": "weekly_earnings_calendar", "date_range": {"to": "2026-12-28"}},
    {"category": "weekly_earnings_calendar", "last_updated": "2026-11-26T12:00:00Z", "date_range": {"to": "2026-12-28"}},
])
def test_unverifiable_earnings_calendar_counts_as_stale(source):
    events = combine_daily_snapshots.build_catalyst_events(
        {"weekly": {"earnings_calendar": WMT}}, "2026-11-30", market_date="2026-11-27", earnings_source=source)
    assert events["status"] == "ready"
    assert events["before_open_earnings"] == []
    assert events["notes"] == ["earnings calendar stale"]


def test_stale_earnings_calendar_through_the_full_build():
    combined = _combined("2026-11-27", WMT, _earnings_source(generated_at="2026-11-20 12:00:00"))
    package = combine_daily_snapshots.build_market_pulse_input(combined, catalysts=_catalysts("2026-11-27"))
    events = package["catalysts"]["events"]
    assert events["status"] == "ready"
    assert events["before_open_earnings"] == [] and events["notes"] == ["earnings calendar stale"]
    assert _blocking_failures_without_core(package) == []
    assert validate_market_pulse_input.collect_schema_errors(package) == []


def test_combine_snapshots_records_earnings_calendar_date_range(tmp_path):
    (tmp_path / "earnings-calendar").mkdir()
    (tmp_path / "earnings-calendar" / "earnings_calendar.json").write_text(json.dumps({
        "metadata": {"generated_at": "2026-11-28 12:29:33", "date_range": {"from": "2026-10-29", "to": "2026-12-28"}},
        "earnings_calendar": WMT,
    }))
    combined = combine_daily_snapshots.combine_snapshots(tmp_path)
    source = combine_daily_snapshots.earnings_calendar_source(combined["metadata"])
    assert source["last_updated"] == "2026-11-28 12:29:33"
    assert source["date_range"] == {"from": "2026-10-29", "to": "2026-12-28"}
    assert "earnings_calendar_metadata" not in combined["data"]["weekly"]


# ---- NYSE calendar coverage ------------------------------------------------------------------

def test_nyse_calendar_years_cover_every_listed_holiday_and_early_close():
    listed = {day[:4] for day in fund_flows.NYSE_HOLIDAYS | fund_flows.NYSE_EARLY_CLOSES}
    assert listed == set(fund_flows.NYSE_CALENDAR_YEARS)


def test_nyse_calendar_covers_every_macro_calendar_year():
    assert catalyst_integration._CALENDAR_YEARS <= set(fund_flows.NYSE_CALENDAR_YEARS)


@pytest.mark.parametrize("market_date", ["2027-12-31", "2028-03-01", "2025-12-30"])
def test_next_nyse_session_refuses_uncovered_years(market_date):
    with pytest.raises(fund_flows.NyseCalendarYearMissing):
        fund_flows.next_nyse_session(market_date)


def test_uncovered_next_session_nulls_metadata_with_a_warning():
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2027-12-31"), catalysts=_catalysts("2027-12-31"))
    assert package["metadata"]["next_market_date"] is None
    assert package["metadata"]["next_market_close_et"] is None
    warnings = package["validation"]["warnings"]
    assert any(w.startswith("next_market_date and next_market_close_et are null") and "2028" in w for w in warnings)
    assert package["catalysts"]["events"]["status"] == "unavailable"
    assert "events unavailable: no next market date" in warnings
    assert _blocking_failures_without_core(package) == []
    assert validate_market_pulse_input.collect_schema_errors(package) == []


@pytest.mark.parametrize("market_date,warns", [
    ("2027-10-31", False),  # 61 days left
    ("2027-11-01", True),   # 60 days left
    ("2027-12-31", True),
    ("2026-12-31", False),
    ("2028-01-03", False),  # past the end: the null next_market_date warning covers it
    (None, False),
])
def test_nyse_calendar_expiry_warning(market_date, warns):
    warning = fund_flows.nyse_calendar_expiry_warning(market_date)
    assert (warning is not None) is warns
    if warns:
        assert "2027-12-31" in warning and "2028" in warning


def test_nyse_expiry_warning_reaches_validation_warnings():
    package = combine_daily_snapshots.build_market_pulse_input(_combined("2027-11-15"), catalysts=_catalysts("2027-11-15"))
    assert any(w.startswith("NYSE holiday calendar ends 2027-12-31") for w in package["validation"]["warnings"])
    assert _blocking_failures_without_core(package) == []


# ---- events cross-checks (tests only: the validator has no warnings concept) -----------------

def _blocking_failures_without_core(package):
    """Blocking failures other than the empty core of these minimal fixtures."""
    baseline = combine_daily_snapshots.validate_market_pulse_core(package["core"])["blocking_failures"]
    return [f for f in package["validation"]["blocking_failures"] if f not in baseline]


def _events_cross_check(package):
    """Problems between catalysts.events and metadata; the validator does not run these."""
    problems = []
    metadata_next = package["metadata"].get("next_market_date")
    events = package["catalysts"].get("events") or {}
    if metadata_next and events.get("next_market_date") and events["next_market_date"] != metadata_next:
        problems.append("events.next_market_date != metadata.next_market_date")
    scheduled = events.get("scheduled") or []
    start, end = events.get("next_market_date"), events.get("week_end_date")
    if scheduled and not (start and end and all(start <= e["date"] <= end for e in scheduled)):
        problems.append("scheduled item outside [next_market_date, week_end_date]")
    if [(e["date"], e["time_et"]) for e in scheduled] != sorted((e["date"], e["time_et"]) for e in scheduled):
        problems.append("scheduled not sorted by date then time_et")
    return problems


def _nyse_sessions(year):
    day = date(int(year), 1, 1)
    while day.year == int(year):
        if day.weekday() < 5 and day.isoformat() not in fund_flows.NYSE_HOLIDAYS:
            yield day.isoformat()
        day += timedelta(days=1)


@pytest.mark.parametrize("year", sorted(catalyst_integration._CALENDAR_YEARS))
def test_events_cross_check_every_session(year):
    for market_date in _nyse_sessions(year):
        try:
            next_market_date = fund_flows.next_nyse_session(market_date)
        except fund_flows.NyseCalendarYearMissing:
            continue
        events = combine_daily_snapshots.build_catalyst_events({}, next_market_date, market_date=market_date)
        package = {"metadata": {"next_market_date": next_market_date}, "catalysts": {"events": events}}
        assert events["status"] == "ready", market_date
        assert _events_cross_check(package) == [], market_date


@pytest.mark.parametrize("market_date", ["2026-11-25", "2026-11-27", "2026-12-09", "2026-12-31", "2027-12-31"])
def test_events_cross_check_full_build(market_date):
    package = combine_daily_snapshots.build_market_pulse_input(_combined(market_date, WMT), catalysts=_catalysts(market_date))
    assert _events_cross_check(package) == []


def test_events_cross_check_on_committed_input():
    path = DAILYCOMBINED_DIR / "market_pulse_input.json"
    package = json.loads(path.read_text())
    if "events" not in (package.get("catalysts") or {}):
        pytest.skip("committed input predates catalysts.events")
    assert _events_cross_check(package) == []


def test_events_cross_check_catches_mismatches():
    good = {"date": "2026-12-04", "time_et": "08:30"}
    package = {"metadata": {"next_market_date": "2026-12-01"},
               "catalysts": {"events": {"next_market_date": "2026-11-30", "week_end_date": "2026-12-04",
                                        "scheduled": [good, {"date": "2026-12-07", "time_et": "08:30"}]}}}
    assert len(_events_cross_check(package)) == 2
    package["catalysts"]["events"]["scheduled"] = [good, {"date": "2026-12-01", "time_et": "14:00"}]
    package["metadata"]["next_market_date"] = "2026-11-30"
    assert _events_cross_check(package) == ["scheduled not sorted by date then time_et"]


def test_validator_ignores_validation_warnings():
    package = {
        "metadata": {"market_date": "2027-12-31", "generated_at": "2027-12-31T21:20:00Z", "timezone": "America/New_York",
                     "pulse_input_status": "ready", "data_sources": [], "next_market_date": None,
                     "next_market_close_et": None},
        "core": {},
        "catalysts": {"ranked": [], "events": combine_daily_snapshots.build_catalyst_events({}, None)},
        "optional_context": {},
        "validation": {"is_valid": True, "blocking_failures": [],
                       "warnings": ["next_market_date and next_market_close_et are null: x",
                                    "events unavailable: no next market date", "earnings calendar stale"]},
        "sources": {},
    }
    result = validate_market_pulse_input.validate_payload(package)
    assert result.ok is True, result.errors
