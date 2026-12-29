"""ETFIQ covered-flows block for Market Pulse (dailycombined/fund_flows.py)."""

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
DAILYCOMBINED_DIR = REPO_ROOT / "dailycombined"
sys.path.insert(0, str(DAILYCOMBINED_DIR))

import combine_daily_snapshots  # noqa: E402
import fund_flows  # noqa: E402
import validate_market_pulse_input  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "etf-fund-flows" / "etf_flows_latest.json"
# Trading days around the fixture edition (as_of 2026-11-25, orders of 2026-11-24).
SESSIONS = ["2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24", "2026-11-25", "2026-11-27", "2026-11-30", "2026-12-01"]


def edition():
    return json.loads(FIXTURE.read_text())


def sessions_to(market_date, count=3):
    return [d for d in SESSIONS if d <= market_date][-count:]


def quiet(payload):
    """The fixture edition with every figure below every threshold."""
    payload = copy.deepcopy(payload)
    for window in payload["headline"]["windows"].values():
        window["flow_usd"] = 1e9
    for group in payload["categories"] + payload["desks"] + [payload["crypto"]["desk_total"]]:
        for window in group["windows"].values():
            if window:
                window["flow_pct"] = 0.1
                window["flow_usd"] = 1e8
    for panel in ("sectors", "bond_duration", "bond_credit", "size_style", "regions"):
        for row in payload["rotation"][panel]["rows"]:
            for window in row["windows"].values():
                if window and window.get("flow_pct") is not None:
                    window["flow_pct"] = 0.2
    payload["signals"]["unusual"]["day"] = []
    payload["signals"]["unusual"]["week"] = []
    for fund in payload["crypto"]["funds"]:
        fund["streak"] = None
    return payload


def test_block_names_any_other_source_the_edition_used():
    payload = edition()
    assert fund_flows.build_fund_flows_block(payload, "x")["source"]["fallbacks"] == []
    payload["meta"]["fallbacks"] = [
        {"source": "State Street", "url": "https://www.ssga.com/", "funds": 173, "sessions": ["2026-11-25"]}]
    assert fund_flows.build_fund_flows_block(payload, "x")["source"]["fallbacks"] == [
        {"source": "State Street", "funds": 173, "sessions": ["2026-11-25"]}]


def test_block_from_live_sample_is_compact_and_attributed():
    block = fund_flows.build_fund_flows_block(edition(), "etf-fund-flows/etf_flows_latest.json")

    assert block["as_of"] == "2026-11-25"
    assert block["order_date"] == "2026-11-24"
    assert block["source"]["publisher"] == "ETFIQ"
    assert block["source"]["url"] == "https://etfiq.com/flows/"
    assert "data as of 2026-11-25" in block["source"]["cite_as"]
    assert block["coverage"]["short"] == (
        "flows across ETFs with daily data (~58% of US ETF assets; Vanguard, Fidelity, Schwab and others not included)"
    )
    assert block["coverage"]["statement"].startswith("Covered funds only")
    assert block["headline"]["1D"]["flow_usd"] == 4723262315
    assert block["headline"]["1W"]["flow_pct"] == 0.15
    assert [row["id"] for row in block["categories"]] == ["Stocks", "Bonds", "Commodities", "Allocation"]
    assert len(block["rotation_top"]) == 3
    assert all(row["panel"] in fund_flows.ROTATION_PANELS for row in block["rotation_top"])
    segments = [row["label"] for row in block["rotation_top"]]
    assert len(segments) == len(set(segments))  # US sectors also sit in the US region bucket
    assert all("round_trip_usd" in row for row in block["top_movers"]["1W"]["inflows"])
    assert block["headline"]["1W"]["sessions"] == 5
    for window in ("1D", "1W"):
        assert len(block["top_movers"][window]["inflows"]) == 3
        assert len(block["top_movers"][window]["outflows"]) == 3
    # The writer has a token budget.
    assert len(json.dumps(block)) < 9000


def test_null_stays_null_never_zero():
    block = fund_flows.build_fund_flows_block(edition(), "x")
    bitb = next(f for f in block["crypto"]["funds"] if f["ticker"] == "BITB")

    assert bitb["status"] == "not_in_edition"
    assert bitb["1D_flow_usd"] is None
    assert bitb["1W_flow_usd"] is None


def test_triggers_from_live_sample_lead_with_strongest_of_highest_priority():
    block = fund_flows.build_fund_flows_block(edition(), "x")
    triggers = block["relevance"]["triggers"]
    kinds = [t["kind"] for t in triggers]

    assert block["relevance"]["newsworthy"] is True
    assert block["relevance"]["lead"] == triggers[0]
    assert triggers[0]["detail"] == "Crypto desk flow -3.98% of assets (-$2.3B) over the past five trading days"
    assert kinds == sorted(kinds, key=fund_flows.TRIGGER_PRIORITY.index)
    assert "headline" not in kinds  # 1D $4.7B and 1W $13.1B are below the bars
    assert {"group", "rotation", "unusual_fund", "crypto"} <= set(kinds)
    assert any(t["detail"].startswith("IEF flow +$2.1B over the past five trading days") for t in triggers)
    assert any(t["detail"] == "IBIT 6-day outflow streak" for t in triggers)
    assert max(kinds.count(kind) for kind in set(kinds)) <= fund_flows.TRIGGERS_PER_KIND


def test_quiet_edition_meets_no_threshold():
    block = fund_flows.build_fund_flows_block(quiet(edition()), "x")

    assert block["relevance"] == {"newsworthy": False, "lead": None, "triggers": []}


@pytest.mark.parametrize(
    "window,flow,triggered",
    [("1D", 9.9e9, False), ("1D", -10e9, True), ("1W", 29e9, False), ("1W", 30e9, True)],
)
def test_headline_thresholds(window, flow, triggered):
    payload = quiet(edition())
    payload["headline"]["windows"][window]["flow_usd"] = flow
    block = fund_flows.build_fund_flows_block(payload, "x")

    assert (block["relevance"]["lead"] is not None and block["relevance"]["lead"]["kind"] == "headline") is triggered


def test_volatile_desks_need_two_percent_and_rotation_needs_coverage():
    payload = quiet(edition())
    leverage = next(d for d in payload["desks"] if d["id"] == "leverage")
    leverage["windows"]["1W"]["flow_pct"] = 1.5
    sector = payload["rotation"]["sectors"]["rows"][0]
    sector["windows"]["1W"]["flow_pct"] = 3.0
    sector["windows"]["1W"]["coverage_assets_pct"] = 30.0
    assert fund_flows.build_fund_flows_block(payload, "x")["relevance"]["triggers"] == []

    leverage["windows"]["1W"]["flow_pct"] = 2.0
    sector["windows"]["1W"]["coverage_assets_pct"] = 45.0
    kinds = [t["kind"] for t in fund_flows.build_fund_flows_block(payload, "x")["relevance"]["triggers"]]
    assert kinds == ["group", "rotation"]


def test_crypto_streak_triggers():
    payload = quiet(edition())
    ibit = next(f for f in payload["crypto"]["funds"] if f["ticker"] == "IBIT")
    ibit["streak"] = {"side": "out", "days": 5, "sessions": 5, "from": "2026-11-19", "to": "2026-11-25", "flow_usd": -2e9}
    trig = fund_flows.build_fund_flows_block(payload, "x")["relevance"]["lead"]

    assert trig["kind"] == "crypto"
    assert trig["detail"] == "IBIT 5-day outflow streak"


@pytest.mark.parametrize(
    "market_date,fresh",
    [
        ("2026-11-24", True),   # orders struck on the market date
        ("2026-11-25", True),   # one session later
        ("2026-11-27", True),   # two sessions later (Thanksgiving closed)
        ("2026-11-30", False),  # three sessions later: Nov 25, 27 and 30 are the last three
        ("2026-12-01", False),  # four sessions later
        ("2026-11-23", False),  # an edition from after the market date
    ],
)
def test_freshness_counts_nyse_sessions_from_order_date(market_date, fresh):
    assert fund_flows.is_fresh_edition("2026-11-24", market_date, sessions_to(market_date)) is fresh


def test_nyse_calendar_skips_thanksgiving():
    assert fund_flows.nyse_sessions_ending("2026-11-27", 3) == ["2026-11-24", "2026-11-25", "2026-11-27"]
    assert fund_flows.nyse_sessions_ending("2026-11-30", 3) == ["2026-11-25", "2026-11-27", "2026-11-30"]
    assert fund_flows.nyse_sessions_ending("2027-01-04", 2) == ["2026-12-31", "2027-01-04"]


@pytest.mark.parametrize(
    "market_date,status",
    [
        ("2026-11-25", "ok"),  # one session after the Nov 24 orders
        ("2026-11-27", "ok"),  # two sessions: Thanksgiving (Nov 26) is not a session
        ("2026-11-30", "stale"),  # three sessions: Nov 25, 27 and 30
    ],
)
def test_freshness_without_history_uses_the_nyse_calendar(tmp_path, market_date, status):
    flows_dir = tmp_path / "etf-fund-flows"
    flows_dir.mkdir()
    shutil.copy(FIXTURE, flows_dir / "etf_flows_latest.json")

    assert fund_flows.evaluate(tmp_path, market_date, [])["status"] == status


def test_history_that_stops_short_of_the_market_date_falls_back_to_the_calendar(tmp_path):
    flows_dir = tmp_path / "etf-fund-flows"
    flows_dir.mkdir()
    shutil.copy(FIXTURE, flows_dir / "etf_flows_latest.json")

    # History ends Nov 25, so it would wrongly make Nov 24 look two sessions before Nov 30.
    assert fund_flows.evaluate(tmp_path, "2026-11-30", ["2026-11-23", "2026-11-24", "2026-11-25"])["status"] == "stale"


@pytest.mark.parametrize("order_date", ["2026-11-26", "2026-11-22", "2026-11-00", "2026-11-24T00:00", None])
def test_order_date_must_be_a_real_nyse_session(order_date):
    sessions = fund_flows.nyse_sessions_ending("2026-11-27", 3)
    assert fund_flows.is_fresh_edition(order_date, "2026-11-27", sessions) is False


def test_load_edition_uses_newest_daily_file_on_or_before_market_date(tmp_path):
    flows_dir = tmp_path / "etf-fund-flows"
    (flows_dir / "daily").mkdir(parents=True)
    newer = edition()
    newer["meta"].update({"as_of": "2026-12-01", "order_date": "2026-11-28"})
    (flows_dir / "etf_flows_latest.json").write_text(json.dumps(newer))
    (flows_dir / "daily" / "2026-11-25.json").write_text(FIXTURE.read_text())
    (flows_dir / "daily" / "2026-12-01.json").write_text(json.dumps(newer))

    payload, source = fund_flows.load_edition(tmp_path, "2026-11-25")

    assert source == "etf-fund-flows/daily/2026-11-25.json"
    assert payload["meta"]["as_of"] == "2026-11-25"
    assert fund_flows.load_edition(tmp_path, "2026-11-24") == (None, None)


def _write_market_history(data_dir: Path, dates):
    path = data_dir / "major-indexes" / "us_major_indices_historical.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"indices": {"^GSPC": {"data": [{"date": d, "close": 1} for d in dates]}}}))


def _write_breadth(data_dir: Path, market_date: str):
    path = data_dir / "advance-decline" / "daily_breadth.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "metadata": {"generated_at": f"{market_date}T21:00:00Z"},
        "data": {"date": market_date, "advances_declines": {}, "volume_metrics": {}, "new_highs_lows": {}, "moving_averages": {}},
    }))


@pytest.mark.parametrize(
    "market_date,status,context_status",
    [("2026-11-25", "ok", "included"), ("2026-12-01", "stale", "omitted_stale")],
)
def test_combine_wires_fund_flows_into_market_pulse_input(tmp_path, market_date, status, context_status):
    _write_market_history(tmp_path, SESSIONS)
    _write_breadth(tmp_path, market_date)
    flows_dir = tmp_path / "etf-fund-flows"
    flows_dir.mkdir()
    shutil.copy(FIXTURE, flows_dir / "etf_flows_latest.json")

    combined = combine_daily_snapshots.combine_snapshots(tmp_path)
    pulse_input = combine_daily_snapshots.build_market_pulse_input(combined)
    module = pulse_input["optional_context"]["fund_flows"]

    assert combined["metadata"]["blocks"]["fund_flows"]["status"] == status
    assert module["status"] == context_status
    assert module["source"] == "etf-fund-flows/etf_flows_latest.json"
    if context_status == "included":
        assert module["data"]["relevance"]["lead"]["kind"] == "group"
    else:
        assert "data" not in module
        assert "not one of the 3 NYSE sessions" in module["reason"]
    fund_flow_errors = [
        e for e in validate_market_pulse_input.collect_schema_errors(pulse_input) if "fund_flows" in e
    ] + validate_market_pulse_input.collect_fund_flow_errors(pulse_input)
    assert fund_flow_errors == []


def test_combine_without_flow_files_marks_block_missing(tmp_path):
    _write_breadth(tmp_path, "2026-11-25")
    combined = combine_daily_snapshots.combine_snapshots(tmp_path)

    assert combined["metadata"]["blocks"]["fund_flows"]["status"] == "missing"
    assert "fund_flows" not in combined["data"]
    assert combine_daily_snapshots.build_market_pulse_input(combined)["optional_context"]["fund_flows"]["status"] == "omitted_empty"


def test_low_relevance_block_is_omitted(tmp_path):
    _write_market_history(tmp_path, SESSIONS)
    _write_breadth(tmp_path, "2026-11-25")
    flows_dir = tmp_path / "etf-fund-flows"
    flows_dir.mkdir()
    (flows_dir / "etf_flows_latest.json").write_text(json.dumps(quiet(edition())))

    combined = combine_daily_snapshots.combine_snapshots(tmp_path)
    module = combine_daily_snapshots.build_market_pulse_input(combined)["optional_context"]["fund_flows"]

    assert module["status"] == "omitted_low_relevance"
    assert "FUND_FLOW_THRESHOLDS" in module["reason"]


def _included_payload(data):
    return {"optional_context": {"fund_flows": {"status": "included", "data": data}}}


def test_schema_rejects_old_monthly_shape_for_included_block():
    old_shape = {"asset_class": {"data": {"daily": [{"groups": {"Equity": {"flow_nav": 1.0}}}]}}}
    errors = validate_market_pulse_input.collect_schema_errors(_included_payload(old_shape))

    assert any("'as_of' is a required property" in e for e in errors)


def test_validator_requires_etfiq_link_and_order_date_before_as_of():
    block = fund_flows.build_fund_flows_block(edition(), "x")
    assert validate_market_pulse_input.collect_fund_flow_errors(_included_payload(block)) == []

    block["source"]["url"] = "https://example.com/"
    block["order_date"] = "2026-11-25"
    errors = validate_market_pulse_input.collect_fund_flow_errors(_included_payload(block))

    assert any("etfiq.com" in e for e in errors)
    assert any("must be before as_of" in e for e in errors)


def test_thresholds_live_in_one_named_place():
    assert set(fund_flows.FUND_FLOW_THRESHOLDS) >= {
        "headline_1d_usd", "headline_1w_usd", "group_1w_pct", "volatile_group_1w_pct",
        "rotation_1w_pct", "unusual_fund_usd", "crypto_streak_days", "crypto_1w_usd", "max_order_lag_sessions",
    }


@pytest.mark.parametrize("pct,label", [(57.5, 58), (57.49, 57), (56.6, 57), (100.0, 100)])
def test_coverage_rounds_to_nearest_whole_percent_halves_up(pct, label):
    short = fund_flows.coverage_short({"daily_assets_pct": pct, "excluded_issuers": [{"issuer": "Vanguard"}]})

    assert short == f"flows across ETFs with daily data (~{label}% of US ETF assets; Vanguard and others not included)"


def _write_previous_input(data_dir: Path, market_date: str, status: str, as_of: str):
    path = data_dir / "dailycombined" / "market_pulse_input.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    module = {"status": status}
    if status == "included":
        module["data"] = {"as_of": as_of}
    path.write_text(json.dumps({"metadata": {"market_date": market_date}, "optional_context": {"fund_flows": module}}))


@pytest.mark.parametrize(
    "previous_date,previous_status,previous_as_of,status",
    [
        ("2026-11-24", "included", "2026-11-25", "low_relevance"),  # same edition already in an article
        ("2026-11-24", "included", "2026-11-24", "ok"),  # a new edition since
        ("2026-11-24", "omitted_low_relevance", "2026-11-25", "ok"),  # not reported last time
        ("2026-11-25", "included", "2026-11-25", "ok"),  # a rerun for the same market date
        ("2026-11-00", "included", "2026-11-25", "ok"),  # a malformed previous date is ignored
    ],
)
def test_edition_already_reported_is_not_repeated(tmp_path, previous_date, previous_status, previous_as_of, status):
    flows_dir = tmp_path / "etf-fund-flows"
    flows_dir.mkdir()
    shutil.copy(FIXTURE, flows_dir / "etf_flows_latest.json")
    _write_previous_input(tmp_path, previous_date, previous_status, previous_as_of)

    result = fund_flows.evaluate(tmp_path, "2026-11-25", sessions_to("2026-11-25"))

    assert result["status"] == status
    if status == "low_relevance":
        assert result["reason"].startswith("edition already reported")


def test_combine_reads_previous_input_before_overwriting_it(tmp_path):
    _write_market_history(tmp_path, SESSIONS)
    _write_breadth(tmp_path, "2026-11-25")
    flows_dir = tmp_path / "etf-fund-flows"
    flows_dir.mkdir()
    shutil.copy(FIXTURE, flows_dir / "etf_flows_latest.json")

    first = combine_daily_snapshots.combine_snapshots(tmp_path)
    (tmp_path / "dailycombined").mkdir()
    combine_daily_snapshots.write_combined_outputs(first, tmp_path / "dailycombined")
    assert first["metadata"]["blocks"]["fund_flows"]["status"] == "ok"

    _write_breadth(tmp_path, "2026-11-27")
    second = combine_daily_snapshots.combine_snapshots(tmp_path)
    module = combine_daily_snapshots.build_market_pulse_input(second)["optional_context"]["fund_flows"]

    assert module["status"] == "omitted_low_relevance"
    assert module["reason"].startswith("edition already reported")


def test_rerun_after_a_suppressed_day_stays_suppressed(tmp_path):
    """Nov 25 includes the edition, Nov 27 suppresses it, and a Nov 27 rerun (whose previous
    input is the suppressed one) must still suppress it."""
    _write_market_history(tmp_path, SESSIONS)
    flows_dir = tmp_path / "etf-fund-flows"
    flows_dir.mkdir()
    shutil.copy(FIXTURE, flows_dir / "etf_flows_latest.json")
    out_dir = tmp_path / "dailycombined"
    out_dir.mkdir()

    statuses = []
    for market_date in ("2026-11-25", "2026-11-27", "2026-11-27"):
        _write_breadth(tmp_path, market_date)
        combined = combine_daily_snapshots.combine_snapshots(tmp_path)
        combine_daily_snapshots.write_combined_outputs(combined, out_dir)
        module = json.loads((out_dir / "market_pulse_input.json").read_text())["optional_context"]["fund_flows"]
        statuses.append(module["status"])
        assert module["last_reported"] == {"as_of": "2026-11-25", "market_date": "2026-11-25"}

    assert statuses == ["included", "omitted_low_relevance", "omitted_low_relevance"]


def test_last_reported_survives_a_missing_edition(tmp_path):
    (tmp_path / "dailycombined").mkdir()
    (tmp_path / "dailycombined" / "market_pulse_input.json").write_text(json.dumps({
        "metadata": {"market_date": "2026-11-27"},
        "optional_context": {"fund_flows": {"status": "omitted_low_relevance",
                                            "last_reported": {"as_of": "2026-11-25", "market_date": "2026-11-25"}}},
    }))

    result = fund_flows.evaluate(tmp_path, "2026-11-30", [])

    assert result["status"] == "missing"
    assert result["last_reported"] == {"as_of": "2026-11-25", "market_date": "2026-11-25"}
