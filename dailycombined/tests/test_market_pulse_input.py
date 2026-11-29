import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DAILYCOMBINED_DIR = REPO_ROOT / "dailycombined"
sys.path.insert(0, str(DAILYCOMBINED_DIR))

import combine_daily_snapshots
import validate_market_pulse_input


def test_market_pulse_input_schema_defines_required_package_sections():
    schema_path = DAILYCOMBINED_DIR / "market_pulse_input.schema.json"

    schema = json.loads(schema_path.read_text())

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["title"] == "DeanFi Market Pulse Input"
    assert set(schema["required"]) == {
        "metadata",
        "core",
        "catalysts",
        "optional_context",
        "validation",
        "sources",
    }
    assert "pulse_input_status" in schema["properties"]["metadata"]["required"]
    assert "data_sources" in schema["properties"]["metadata"]["required"]


def test_write_combined_outputs_writes_market_snapshot_and_market_pulse_input(tmp_path):
    combined = {
        "metadata": {
            "market_date": "2026-05-15",
            "previous_market_date": "2026-05-14",
            "generated_at": "2026-05-15T21:20:00Z",
            "timezone": "America/New_York",
            "data_sources": [],
            "blocks": {},
        },
        "data": {"writer_ready": {}},
    }

    combine_daily_snapshots.write_combined_outputs(combined, tmp_path)

    assert (tmp_path / "market_snapshot.json").exists()
    pulse_input = json.loads((tmp_path / "market_pulse_input.json").read_text())
    assert pulse_input["metadata"]["market_date"] == "2026-05-15"
    assert pulse_input["metadata"]["previous_market_date"] == "2026-05-14"


def test_write_combined_outputs_preserves_market_snapshot_payload(tmp_path):
    combined = {
        "metadata": {
            "market_date": "2026-05-15",
            "generated_at": "2026-05-15T21:20:00Z",
            "timezone": "America/New_York",
            "data_sources": [{"category": "existing"}],
            "blocks": {"existing": {"status": "ok"}},
            "total_sources": 1,
            "categories_included": ["major_indexes"],
        },
        "data": {
            "major_indexes": {"us_major": {"^GSPC": {"current_price": 6500}}},
            "writer_ready": {},
        },
    }

    combine_daily_snapshots.write_combined_outputs(combined, tmp_path)

    assert json.loads((tmp_path / "market_snapshot.json").read_text()) == combined


def test_market_pulse_input_core_contains_all_required_article_datasets():
    combined = {
        "metadata": {
            "market_date": "2026-05-15",
            "generated_at": "2026-05-15T21:20:00Z",
            "timezone": "America/New_York",
            "data_sources": [],
        },
        "data": {
            "writer_ready": {
                "major_indexes_table": [{"symbol": "^GSPC"}],
                "index_table_5day": {"dates": ["2026-05-11"]},
                "breadth_table": {"advances": 300},
                "breadth_lookback_5day": {"dates": ["2026-05-11"]},
                "sector_leaders": [{"symbol": "XLK"}],
                "sector_laggards": [{"symbol": "XLE"}],
                "volatility_summary": {"vix": {"close": 14.2}},
                "vix_table_5day": {"dates": ["2026-05-11"]},
                "technical_levels": {"SPY": {"sma": {}}},
                "spy_sma_table_5day": {"dates": ["2026-05-11"]},
            }
        },
    }

    pulse_input = combine_daily_snapshots.build_market_pulse_input(combined)

    assert pulse_input["core"] == {
        "major_index_closes": [{"symbol": "^GSPC"}],
        "five_session_index_returns": {"dates": ["2026-05-11"]},
        "breadth": {"advances": 300},
        "five_session_breadth_lookback": {"dates": ["2026-05-11"]},
        "moving_average_participation": {
            "above_20_day_ma_pct": None,
            "above_50_day_ma_pct": None,
            "above_200_day_ma_pct": None,
        },
        "sector_leaders": [{"symbol": "XLK"}],
        "sector_laggards": [{"symbol": "XLE"}],
        "sector_counts": {},
        "vix": {"close": 14.2},
        "five_session_vix_lookback": {"dates": ["2026-05-11"]},
        "major_etf_implied_volatility": [],
        "spy_technical_levels": {"sma": {}},
        "five_session_spy_sma": {"dates": ["2026-05-11"]},
    }


def test_market_pulse_input_optional_context_uses_explicit_status_vocabulary():
    combined = {
        "metadata": {
            "market_date": "2026-05-15",
            "generated_at": "2026-05-15T21:20:00Z",
            "timezone": "America/New_York",
            "data_sources": [],
            "blocks": {
                "economy": {"status": "ok", "source": "economy-breadth/*.json", "record_count": 4},
                "weekly": {"status": "empty", "reason": "No weekly data", "source": "earnings-calendar/*.json"},
                "fund_flows": {"status": "stale", "reason": "Older than freshness window"},
                "stock_whales": {"status": "low_relevance", "reason": "No article-worthy signal"},
            },
        },
        "data": {
            "writer_ready": {},
            "economy": {"money_markets": {"fed_funds": 5.33}},
            "weekly": {},
            "fund_flows": {"asset_class": []},
            "stock_whales": {"summary": []},
        },
    }

    optional_context = combine_daily_snapshots.build_market_pulse_input(combined)["optional_context"]

    assert optional_context["economy"]["status"] == "included"
    assert optional_context["economy"]["data"] == {"money_markets": {"fed_funds": 5.33}}
    assert optional_context["earnings"]["status"] == "omitted_empty"
    assert optional_context["fund_flows"]["status"] == "omitted_stale"
    assert optional_context["stock_whales"]["status"] == "omitted_low_relevance"
    assert optional_context["options_whales"]["status"] == "omitted_empty"


def test_combine_snapshots_wires_optional_context_modules_from_repo_data():
    combined = combine_daily_snapshots.combine_snapshots(REPO_ROOT)

    assert "fund_flows" in combined["metadata"]["blocks"]
    assert "options_whales" in combined["metadata"]["blocks"]
    assert "stock_whales" in combined["metadata"]["blocks"]
    flows_published = (REPO_ROOT / "etf-fund-flows" / "etf_flows_latest.json").exists()
    assert ("fund_flows" in combined["data"]) is flows_published
    assert "options_whales" in combined["data"]
    assert "stock_whales" in combined["data"]

    optional_context = combine_daily_snapshots.build_market_pulse_input(combined)["optional_context"]

    valid_live_statuses = {"included", "omitted_low_relevance", "omitted_stale"}
    # Until the ETFIQ collector first publishes, the block is missing (omitted_empty).
    flow_statuses = valid_live_statuses if flows_published else {"omitted_empty"}
    assert optional_context["fund_flows"]["status"] in flow_statuses
    assert optional_context["options_whales"]["status"] in valid_live_statuses
    assert optional_context["stock_whales"]["status"] in valid_live_statuses


def test_market_pulse_input_reports_sources_freshness_and_blocking_failures():
    combined = {
        "metadata": {
            "market_date": "2026-05-15",
            "generated_at": "2026-05-15T21:20:00Z",
            "timezone": "America/New_York",
            "data_sources": [
                {
                    "category": "market_breadth",
                    "source": "advance-decline/daily_breadth.json",
                    "last_updated": "2026-05-15T21:05:00Z",
                }
            ],
            "blocks": {
                "market_breadth": {"status": "ok"},
                "major_indexes": {"status": "missing", "reason": "No major index file"},
                "implied_volatility": {"status": "ok"},
                "support_resistence": {"status": "ok"},
                "writer_ready": {"status": "empty", "reason": "No writer tables"},
            },
        },
        "data": {"writer_ready": {"breadth_table": {"advances": 300}}},
    }

    pulse_input = combine_daily_snapshots.build_market_pulse_input(combined)

    assert pulse_input["metadata"]["pulse_input_status"] == "partial"
    assert pulse_input["metadata"]["data_sources"] == [
        {
            "category": "market_breadth",
            "source": "advance-decline/daily_breadth.json",
            "last_updated": "2026-05-15T21:05:00Z",
        }
    ]
    assert pulse_input["sources"]["r2_url"] == "https://r2.deanfi.com/dailycombined/market_pulse_input.json"
    assert pulse_input["validation"]["is_valid"] is False
    assert "missing core.major_index_closes" in pulse_input["validation"]["blocking_failures"]
    assert "missing core.five_session_index_returns" in pulse_input["validation"]["blocking_failures"]


def test_market_pulse_input_blocks_major_index_rows_with_blank_values():
    combined = {
        "metadata": {
            "market_date": "2026-05-20",
            "generated_at": "2026-05-20T21:20:00Z",
            "timezone": "America/New_York",
            "data_sources": [],
        },
        "data": {
            "writer_ready": {
                "major_indexes_table": [
                    {
                        "symbol": "^GSPC",
                        "name": "S&P 500",
                        "close": None,
                        "change": None,
                        "change_percent": None,
                    }
                ],
                "index_table_5day": {"dates": ["2026-05-20"], "rows": [{"symbol": "^GSPC"}]},
                "breadth_table": {"advances": 300},
                "breadth_lookback_5day": {"dates": ["2026-05-20"]},
                "sector_leaders": [{"symbol": "XLK"}],
                "sector_laggards": [{"symbol": "XLE"}],
                "volatility_summary": {
                    "vix": {"close": 17.2},
                    "major_index_iv": [{"symbol": "SPY"}],
                },
                "vix_table_5day": {"dates": ["2026-05-20"]},
                "technical_levels": {"SPY": {"traditional_pivots": {"pivot": 100}}},
                "spy_sma_table_5day": {"dates": ["2026-05-20"]},
            }
        },
    }

    pulse_input = combine_daily_snapshots.build_market_pulse_input(combined)

    assert pulse_input["validation"]["is_valid"] is False
    assert "invalid core.major_index_closes[0].close" in pulse_input["validation"]["blocking_failures"]
    assert "invalid core.major_index_closes[0].change" in pulse_input["validation"]["blocking_failures"]
    assert "invalid core.major_index_closes[0].change_percent" in pulse_input["validation"]["blocking_failures"]


def test_market_pulse_input_marks_catalysts_as_phase_two_placeholder():
    pulse_input = combine_daily_snapshots.build_market_pulse_input({
        "metadata": {
            "market_date": "2026-05-15",
            "generated_at": "2026-05-15T21:20:00Z",
            "timezone": "America/New_York",
            "data_sources": [],
        },
        "data": {"writer_ready": {}},
    })

    events = pulse_input["catalysts"].pop("events")
    assert events["status"] == "ready" and events["next_market_date"] == "2026-05-18"
    assert pulse_input["catalysts"] == {
        "status": "phase_2_pending",
        "ranked": [],
        "note": "Catalyst collection and ranking are implemented in Phase 2; do not interpret an empty ranked list as no catalysts for the session.",
    }


def test_validate_market_pulse_input_file_rejects_blocking_failures(tmp_path):
    input_path = tmp_path / "market_pulse_input.json"
    input_path.write_text(json.dumps({
        "metadata": {},
        "core": {},
        "catalysts": {"ranked": []},
        "optional_context": {},
        "validation": {
            "is_valid": False,
            "blocking_failures": ["missing core.major_index_closes"],
        },
        "sources": {},
    }))

    result = validate_market_pulse_input.validate_file(input_path)

    assert result.ok is False
    assert "missing core.major_index_closes" in result.errors


def test_validate_market_pulse_input_file_uses_schema_contract(tmp_path):
    input_path = tmp_path / "market_pulse_input.json"
    input_path.write_text(json.dumps({
        "metadata": {
            "market_date": "2026-05-15",
            "generated_at": "2026-05-15T21:20:00Z",
            "timezone": "America/New_York",
            "pulse_input_status": "ready",
            "data_sources": [],
        },
        "core": {},
        "catalysts": {"ranked": []},
        "optional_context": {},
        "validation": {"is_valid": True, "blocking_failures": []},
        "sources": {},
        "unexpected": True,
    }))

    result = validate_market_pulse_input.validate_file(input_path)

    assert result.ok is False
    assert any("Additional properties are not allowed" in error for error in result.errors)


def test_generated_market_pulse_input_conforms_to_schema():
    combined = combine_daily_snapshots.combine_snapshots(REPO_ROOT)
    pulse_input = combine_daily_snapshots.build_market_pulse_input(combined)

    schema_errors = validate_market_pulse_input.collect_schema_errors(pulse_input)

    assert schema_errors == []


def test_combine_snapshots_fills_latest_spy_sma_from_reference_snapshot_when_history_lags(tmp_path):
    (tmp_path / "advance-decline").mkdir()
    (tmp_path / "major-indexes").mkdir()
    (tmp_path / "supportresistence").mkdir()

    (tmp_path / "advance-decline" / "daily_breadth.json").write_text(json.dumps({
        "metadata": {"generated_at": "2026-05-21T20:45:00Z"},
        "data": {
            "date": "2026-05-21",
            "advances_declines": {},
            "volume_metrics": {},
            "new_highs_lows": {},
            "moving_averages": {},
        },
    }))
    (tmp_path / "major-indexes" / "us_major_indices_historical.json").write_text(json.dumps({
        "indices": {
            "^GSPC": {
                "data": [
                    {"date": "2026-05-15", "close": 7300},
                    {"date": "2026-05-18", "close": 7310},
                    {"date": "2026-05-19", "close": 7320},
                    {"date": "2026-05-20", "close": 7330},
                    {"date": "2026-05-21", "close": 7340},
                ]
            }
        }
    }))
    (tmp_path / "supportresistence" / "support_resistence.json").write_text(json.dumps({
        "metadata": {"generated_at": "2026-05-21T11:07:00Z"},
        "data": {
            "SPY": {
                "reference_bar": {"date": "2026-05-20"},
                "traditional_pivots": {"P": 739.0},
                "fibonacci_pivots": {"FP": 739.0},
                "sma": {"SMA20": 728.24, "SMA50": 693.45, "SMA200": 675.01},
                "history": {
                    "daily": [
                        {"date": "2026-05-15", "sma": {"SMA20": 722.31, "SMA50": 688.44, "SMA200": 672.74}},
                        {"date": "2026-05-18", "sma": {"SMA20": 723.76, "SMA50": 689.63, "SMA200": 673.29}},
                        {"date": "2026-05-19", "sma": {"SMA20": 725.24, "SMA50": 690.98, "SMA200": 673.85}},
                        {"date": "2026-05-20", "sma": {"SMA20": 726.73, "SMA50": 692.13, "SMA200": 674.43}},
                    ]
                },
            }
        },
    }))

    combined = combine_daily_snapshots.combine_snapshots(tmp_path)

    assert combined["data"]["writer_ready"]["spy_sma_table_5day"]["values"][-1] == {
        "date": "2026-05-21",
        "SMA20": 728.24,
        "SMA50": 693.45,
        "SMA200": 675.01,
    }


def test_combine_workflow_validates_and_uploads_market_pulse_input():
    workflow = (REPO_ROOT / ".github" / "workflows" / "combine-daily-snapshots.yml").read_text()

    dependency_install = workflow.index("python -m pip install jsonschema openai")
    combine_step = workflow.index("python combine_daily_snapshots.py")
    snapshot_upload = workflow.index("$R2_BUCKET_NAME/dailycombined/market_snapshot.json")
    pulse_validation = workflow.index("python dailycombined/validate_market_pulse_input.py dailycombined/market_pulse_input.json")

    assert dependency_install < combine_step
    assert snapshot_upload < pulse_validation
    assert 'OPENAI_API_KEY: "${{ secrets.OPENAI_API_KEY }}"' in workflow
    assert 'MARKET_PULSE_RANKER_MODEL: "${{ vars.MARKET_PULSE_RANKER_MODEL }}"' in workflow
    assert "python -m pip install jsonschema openai" in workflow
    assert "python dailycombined/validate_market_pulse_input.py dailycombined/market_pulse_input.json" in workflow
    assert "dailycombined/market_pulse_input.json" in workflow
    assert "$R2_BUCKET_NAME/dailycombined/market_pulse_input.json" in workflow
    assert 'ARCHIVE_MARKET_DATE="$(python3 -c' in workflow
    assert "['metadata']['market_date']" in workflow
    assert '$R2_BUCKET_NAME/dailycombined/archive/$ARCHIVE_MARKET_DATE/market_pulse_input.json' in workflow
    assert (
        'wrangler r2 object put "$R2_BUCKET_NAME/dailycombined/archive/$ARCHIVE_MARKET_DATE/market_pulse_input.json" '
        '--file="dailycombined/market_pulse_input.json" --remote'
    ) in workflow
    assert workflow.index("Validate Market Pulse input") < workflow.index("Upload Market Pulse input to R2")
    assert "cron: '10 5 * * 2-6'" in workflow
    assert "group: combine-daily-snapshots\n  queue: max\n  cancel-in-progress: false" in workflow
    assert "permissions:\n      contents: write" in workflow
    assert workflow.index("git commit -m") < workflow.index("git pull --rebase origin main")
    assert "git push origin HEAD:main" in workflow
    assert "Snapshot Commit Skipped" in workflow


def test_r2_sync_workflow_triggers_on_its_own_changes():
    workflow = (REPO_ROOT / ".github" / "workflows" / "sync-to-r2.yml").read_text()

    assert "- '.github/workflows/sync-to-r2.yml'" in workflow


def test_r2_sync_workflow_has_no_cron_and_diffs_whole_push():
    workflow = (REPO_ROOT / ".github" / "workflows" / "sync-to-r2.yml").read_text()
    on_block = workflow.split("\non:\n", 1)[1].split("\nenv:", 1)[0]

    # combine-daily-snapshots uploads its own outputs (the Market Pulse input
    # only after validation); a cron re-upload could overwrite the last valid key.
    assert "schedule:" not in on_block
    assert "cron:" not in on_block
    assert "push:" in on_block
    assert "workflow_dispatch" in on_block
    assert "PUSH_BEFORE: ${{ github.event.before }}" in workflow
    assert "AFTER: ${{ github.sha }}" in workflow
    assert "GIT_REF: ${{ github.ref }}" in workflow
    assert "permissions:\n  contents: read" in workflow


def test_r2_sync_workflow_runs_the_shared_sync_script():
    workflow = (REPO_ROOT / ".github" / "workflows" / "sync-to-r2.yml").read_text()

    assert "python3 scripts/r2_mirror.py sync" in workflow
    assert "set -euo pipefail" in workflow
    assert "allow_large_delete:" in workflow and "replay_from_sha:" in workflow
    # Dispatch inputs reach the script through env, never interpolated into it.
    run_blocks = workflow.split("run: |")[1:]
    assert not any("${{" in block.split("\n      - name:")[0] for block in run_blocks)


def test_r2_reconcile_workflow_is_dispatch_only_and_dry_run_by_default():
    import yaml

    workflow_text = (REPO_ROOT / ".github" / "workflows" / "r2-reconcile.yml").read_text()
    workflow = yaml.safe_load(workflow_text)
    triggers = workflow[True]  # YAML 1.1 reads the bare key `on` as True

    assert list(triggers) == ["workflow_dispatch"]
    assert triggers["workflow_dispatch"]["inputs"]["apply"]["default"] is False
    assert workflow["jobs"]["reconcile"]["concurrency"]["group"] == "r2-sync"
    assert "python3 scripts/r2_mirror.py plan --out r2-reconcile-plan" in workflow_text
    assert "python3 scripts/r2_mirror.py apply --plan r2-reconcile-plan" in workflow_text
    delete_step = next(s for s in workflow["jobs"]["reconcile"]["steps"] if s["name"] == "Delete orphans")
    assert delete_step["if"].startswith("inputs.apply")
    # Neither workflow calls wrangler delete directly: deletes go through guarded_delete.
    for name in ("r2-reconcile.yml", "sync-to-r2.yml"):
        assert "object delete" not in (REPO_ROOT / ".github" / "workflows" / name).read_text()


def test_maybe_ai_rerank_records_skip_when_api_key_missing():
    payload = {"metadata": {"market_date": "2026-11-17"}, "ranked": [{"url": "https://a.test", "title": "A"}]}

    out = combine_daily_snapshots.maybe_ai_rerank_market_catalysts(payload, {}, env={"PATH": "/usr/bin"})

    assert out["ranked"] == payload["ranked"]
    assert out["metadata"]["ranker_outcome"]["status"] == "skipped"
    assert "OPENAI_API_KEY" in out["metadata"]["ranker_outcome"]["reason"]


def test_market_pulse_input_exposes_ranker_outcome_on_catalysts_block():
    catalysts = {
        "metadata": {
            "market_date": "2026-11-17",
            "expected_min_catalysts": 1,
            "ranking_method": "deterministic",
            "stale_demoted_count": 0,
            "ranker_outcome": {"status": "fallback", "reason": "boom"},
        },
        "ranked": [{"url": "https://a.test", "title": "A", "source_tier": "premium"}],
    }
    combined = {"metadata": {"market_date": "2026-11-17"}, "data": {}}

    package = combine_daily_snapshots.build_market_pulse_input(combined, catalysts=catalysts)

    assert package["catalysts"]["ranker_outcome"] == {"status": "fallback", "reason": "boom"}
    assert package["catalysts"]["stale_demoted_count"] == 0


def test_sanitize_major_etf_iv_marks_placeholder_values_missing():
    rows = [
        {'symbol': 'SPY', 'average_iv': 0.226814, 'average_iv_formatted': '22.68%', 'iv_level': 'Normal'},
        {'symbol': 'DIA', 'average_iv': 0.000498, 'average_iv_formatted': '0.05%', 'iv_level': 'Low'},
        {'symbol': 'IWM', 'average_iv': None, 'average_iv_formatted': None, 'iv_level': None},
    ]

    cleaned, warnings = combine_daily_snapshots.sanitize_major_etf_iv(rows)

    assert [row['symbol'] for row in cleaned] == ['SPY', 'DIA', 'IWM']
    assert cleaned[0] == rows[0]
    assert cleaned[1]['average_iv'] is None
    assert cleaned[1]['average_iv_formatted'] is None
    assert cleaned[1]['iv_quality'] == 'implausible'
    assert len(warnings) == 1 and 'DIA' in warnings[0]


def test_market_pulse_input_reports_implausible_iv_as_warning_not_failure():
    combined = {
        'metadata': {'market_date': '2026-11-18'},
        'data': {'writer_ready': {'volatility_summary': {'major_index_iv': [
            {'symbol': 'SPY', 'average_iv': 0.23},
            {'symbol': 'DIA', 'average_iv': 0.000498},
        ]}}},
    }

    package = combine_daily_snapshots.build_market_pulse_input(combined)

    iv = package['core']['major_etf_implied_volatility']
    assert iv[1]['average_iv'] is None
    assert any('DIA' in w for w in package['validation']['warnings'])
    assert not any('implied_volatility' in f for f in package['validation']['blocking_failures'])


def _write_options_case(tmp_path, lookback_end):
    (tmp_path / "advance-decline").mkdir()
    (tmp_path / "options-whales").mkdir()
    (tmp_path / "advance-decline" / "daily_breadth.json").write_text(json.dumps({
        "metadata": {"generated_at": "2026-11-27T21:45:00Z"},
        "data": {"date": "2026-11-27", "advances_declines": {}, "volume_metrics": {},
                 "new_highs_lows": {}, "moving_averages": {}},
    }))
    (tmp_path / "options-whales" / "options_whale_summary.json").write_text(json.dumps({
        "metadata": {"generated_at": "2026-11-28T00:10:00Z", "lookback_end": lookback_end},
        "summary": {"total_whale_trades": 5},
    }))


def test_options_whales_window_ending_before_market_date_is_stale(tmp_path):
    _write_options_case(tmp_path, "2026-11-25")
    combined = combine_daily_snapshots.combine_snapshots(tmp_path)
    block = combined["metadata"]["blocks"]["options_whales"]
    assert block["status"] == "stale"
    assert "2026-11-25" in block["reason"]


def test_options_whales_window_ending_on_market_date_is_not_stale(tmp_path):
    _write_options_case(tmp_path, "2026-11-27")
    combined = combine_daily_snapshots.combine_snapshots(tmp_path)
    assert combined["metadata"]["blocks"]["options_whales"]["status"] != "stale"


def test_core_sector_counts_cover_all_sectors_not_just_leaders_and_laggards():
    combined = combine_daily_snapshots.combine_snapshots(REPO_ROOT)
    core = combine_daily_snapshots.build_market_pulse_input(combined)["core"]
    counts = core["sector_counts"]
    shown = len(core["sector_leaders"]) + len(core["sector_laggards"])
    assert counts["total"] >= shown
    assert counts["up"] + counts["down"] + counts["flat"] == counts["total"]


def test_catalysts_for_another_session_block_publication():
    catalysts = {
        "metadata": {"market_date": "2026-11-25", "expected_min_catalysts": 1},
        "ranked": [{"url": "https://a.test", "title": "A", "source_tier": "premium"}],
    }
    combined = {"metadata": {"market_date": "2026-11-27"}, "data": {}}

    package = combine_daily_snapshots.build_market_pulse_input(combined, catalysts=catalysts)

    assert package["validation"]["is_valid"] is False
    assert package["catalysts"]["status"] == "incomplete"
    assert any("2026-11-25" in f and "2026-11-27" in f for f in package["validation"]["blocking_failures"])


def test_catalysts_for_the_market_date_do_not_add_a_session_failure():
    catalysts = {
        "metadata": {"market_date": "2026-11-27", "expected_min_catalysts": 1},
        "ranked": [{"url": "https://a.test", "title": "A", "source_tier": "premium"}],
    }
    combined = {"metadata": {"market_date": "2026-11-27"}, "data": {}}

    package = combine_daily_snapshots.build_market_pulse_input(combined, catalysts=catalysts)

    assert not any("not the market date" in f for f in package["validation"]["blocking_failures"])


def _write_stock_case(tmp_path, lookback_end):
    _write_options_case(tmp_path, "2026-11-27")
    (tmp_path / "stock-whales").mkdir()
    (tmp_path / "stock-whales" / "stock_whale_summary.json").write_text(json.dumps({
        "metadata": {"generated_at": "2026-11-28T01:30:00Z", "lookback_end": lookback_end},
        "summary": {"total_whale_trades": 5},
    }))


def test_stock_whales_window_ending_before_market_date_is_stale(tmp_path):
    _write_stock_case(tmp_path, "2026-11-25")
    block = combine_daily_snapshots.combine_snapshots(tmp_path)["metadata"]["blocks"]["stock_whales"]
    assert block["status"] == "stale"
    assert "2026-11-25" in block["reason"]


def test_stock_whales_window_ending_on_market_date_is_not_stale(tmp_path):
    _write_stock_case(tmp_path, "2026-11-27")
    combined = combine_daily_snapshots.combine_snapshots(tmp_path)
    assert combined["metadata"]["blocks"]["stock_whales"]["status"] != "stale"
