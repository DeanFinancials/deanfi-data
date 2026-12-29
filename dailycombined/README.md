# Daily Combined Market Snapshot

**Comprehensive daily market data aggregated into a single JSON file for easy consumption.**

## Overview

The `market_snapshot.json` file combines all daily snapshot data from various market data collectors into one unified structure. This eliminates the need for multiple API calls and simplifies data consumption for client applications.

## Update Schedule

- **Primary trigger:** deanfi-collectors `daily-news.yml` dispatches it after pushing the catalysts. The deanfi-actions-backstop Worker (deanfi-workers) starts daily-news from 21:00 ET on NYSE trading days once the evening collectors (market data close, options whales, ETF flows, earnings, stock whales) have finished; it waits for them until 22:30 ET, then dispatches anyway, and retries a failed daily-news run until 23:30 ET.
- **Evening recovery:** From 22:00 to 23:30 ET on NYSE trading days the Worker dispatches combine every 15 minutes when tonight's daily-news run (`Daily News <session> (combine)`) succeeded but the session's public archive `market_pulse_input.json` is missing (HTTP 404), unless a combine run is active or one created after the latest successful daily-news run has failed. Any other archive response, or a fetch error, skips the slot.
- **Morning recovery:** On trading-day mornings the Worker dispatches combine at 04:30/05:30 ET when the public archive for the previous session is missing (HTTP 404) and no combine run is active and none created at or after 04:00 ET that morning has failed; it also re-runs daily-news at 04:00/04:45 ET first when needed (Friday's session is recovered Monday).
- **Fallback:** cron `10 5 * * 2-6` (00:10 EST / 01:10 EDT). The market date comes from `advance-decline/daily_breadth.json`, so a run after midnight still builds the session it follows. A scheduled run skips (no upload, no website dispatch) when that session has not closed (16:00 ET, conservative on early-close days), when the public archive already holds its `market_pulse_input.json` (HTTP 200), if R2 is unreachable, when the committed `dailycombined/market_pulse_input.json` is valid for it, or, before 00:00 ET on the next calendar day, when `daily-news/market_catalysts.json` is not yet for that session (a build would fail validation; daily-news dispatches it once the catalysts are pushed). That last rule covers a cron GitHub starts many hours late, in the afternoon after the close; from midnight on the run builds, so missing catalysts still fail loudly (`dailycombined/scheduled_skip.py`).
- **Fallback stats:** whenever the core numbers are valid for the market date (S&P 500 close and change, breadth for that date, sector counts), every build uploads `dailycombined/archive/<market_date>/fallback_stats.json` (`schema: fallback-stats-v1`; `dailycombined/fallback_stats.py`), even when catalysts or other checks block the main input. Its `today_events` holds the next session's releases (`catalysts.events.scheduled` dated `next_market_date`) and `before_open_earnings` as `{market_date, scheduled, before_open_earnings}`, or null when `catalysts.events` is missing or `unavailable`.
- **Weekends and holidays:** no new session, so no new article input

## Data Included

### 1. Market Breadth (`market_breadth`)
**Source:** `advance-decline/daily_breadth.json`

Comprehensive S&P 500 breadth indicators:
- Advances/Declines counts and ratios
- Volume metrics (advancing vs declining volume)
- 52-week highs and lows percentages
- Moving average participation (20-day, 50-day, 200-day MA)
- Cumulative advance-decline line

### 2. Major Indexes (`major_indexes`)
**Sources:** `major-indexes/*.json` (snapshot versions)

Latest prices and changes for:
- **US Major Indices:** S&P 500, Dow Jones, Nasdaq Composite, Nasdaq 100, Russell 2000, VIX (keyed by symbol, e.g. `^GSPC`)
- **US Sectors:** All 11 GICS sectors (XLK, XLF, XLV, etc.)
- **Growth vs Value:** Growth and value style indices
- **International:** Major global indices (FTSE, DAX, Nikkei, etc.)
- **Bonds:** Treasury indices across different maturities
- **Commodities:** Gold, oil, copper, agricultural commodities

### 3. Mean Reversion (`mean_reversion`)
**Sources:** `meanreversion/*_snapshot.json`

Mean reversion opportunity indicators:
- **MA Spreads:** Distance of major indices from their moving averages
- **Price vs MA:** Percentage deviation from key moving averages
- Identifies oversold/overbought conditions

### 4. Implied Volatility (`implied_volatility`)
**Sources:** `implied-volatility/*_snapshot.json`

Current volatility levels:
- **VIX Options:** VIX term structure and skew analysis
- **Major Indices:** IV levels for SPY, QQQ, IWM, DIA
- **Sector ETFs:** Volatility across all 11 sectors

### 5. News (`news`)
**Sources:** `daily-news/*.json`

Latest market news:
- **Top News:** Top 100 general market news stories
- **Sector News:** News organized by GICS sector

**Writer-friendly (additive):** the combined snapshot also includes `data.news.normalized` with consistent fields:
- `title`, `summary`, `source`, `url`, `published_at`, plus optional `ticker`

### 6. Economy (`economy`)
**Sources:** `economy-breadth/*.json`

Economic indicators:
- **Growth & Output:** GDP, retail sales, industrial production
- **Inflation & Prices:** CPI, PPI, PCE, commodity prices
- **Labor & Employment:** Unemployment, jobless claims, NFP
- **Money Markets:** Fed funds rate, treasury yields, money supply

### 7. Weekly Data (`weekly`) *(when available)*
**Sources:** `earnings-calendar/*.json`, `earnings-surprises/*.json`

Updated each trading-day evening:
- **Earnings Calendar:** Upcoming earnings announcements
- **Earnings Surprises:** Recent earnings beats/misses

### 8. Support / Resistence (`support_resistence`)
**Source:** `supportresistence/support_resistence.json`

Daily support/resistence reference levels for major index ETFs:
- Traditional pivots: `P, R1, R2, S1, S2`
- Fibonacci pivots: `FP, FR1, FR2, FS1, FS2`
- Trend references: `SMA20, SMA50, SMA200`

### 9. Fund Flows (`fund_flows`)
**Source:** `etf-fund-flows/etf_flows_latest.json` (or `daily/<as_of>.json`), via `dailycombined/fund_flows.py`

The compact ETFIQ block also used for `optional_context.fund_flows` (see Market Pulse Input below).

### 10. Options and Stock Whales (`options_whales`, `stock_whales`)
**Sources:** `options-whales/options_whale_summary.json`, `stock-whales/stock_whale_summary.json`

The whale summaries as published, including sentiment, top trades, tier and sector breakdowns.

### 11. Market Catalysts (`market_catalysts`)
**Source:** `daily-news/market_catalysts.json`

The ranked catalysts for the session (`metadata`, `ranked`).

### 12. Writer-Ready Tables (`writer_ready`)
Pre-computed tables for article writers: breadth, major indexes, sector leaders and laggards, volatility, technical levels, 3- and 5-day index and VIX tables, the 5-day SPY SMA table and 5-day breadth lookback (see File Structure).

## File Structure

```json
{
  "metadata": {
    "market_date": "2025-11-25",
    "date": "2025-11-25",
    "previous_market_date": "2025-11-22",
    "timezone": "America/New_York",
    "generated_at": "2025-11-25T21:38:00.000000+00:00",
    "description": "Combined daily market snapshot from all data collectors",
    "update_schedule": "Trading-day evenings after daily-news (from 9pm ET), with evening (10-11:30pm ET) and morning recovery runs",
    "blocks": {
      "market_breadth": { "status": "ok" },
      "major_indexes": { "status": "ok" },
      "news_top": { "status": "ok" },
      "news_sectors": { "status": "ok" },
      "writer_ready": { "status": "ok" },
      ...
    },
    "total_sources": 20,
    "categories_included": ["market_breadth", "major_indexes", ...],
    "data_sources": [
      {
        "category": "market_breadth",
        "source": "advance-decline/daily_breadth.json",
        "last_updated": "2025-11-25T21:35:00.000000+00:00"
      },
      ...
    ]
  },
  "data": {
    "market_breadth": { ... },
    "major_indexes": {
      "us_major": { ... },
      "us_sectors": { ... },
      "us_growth_value": { ... },
      "international": { ... },
      "bonds": { ... },
      "commodities": { ... }
    },
    "mean_reversion": {
      "ma_spreads": { ... },
      "price_vs_ma": { ... }
    },
    "support_resistence": { "SPY": { ... }, "QQQ": { ... }, "IWM": { ... }, "DIA": { ... } },
    "implied_volatility": {
      "vix_options": { ... },
      "major_indices": { ... },
      "sector_etfs": { ... }
    },
    "news": {
      "top_news": [ ... ],
      "sector_news": { ... },
      "normalized": {
        "top_news": [
          {
            "title": "...",
            "summary": "...",
            "source": "...",
            "url": "...",
            "published_at": "...",
            "timestamp": 0,
            "category": "...",
            "id": 0,
            "ticker": "AAPL"
          }
        ],
        "sector_news": {
          "XLK": {
            "sector_name": "Information Technology",
            "articles": [ ... ]
          }
        }
      }
    },
    "economy": {
      "growth_output": { ... },
      "inflation_prices": { ... },
      "labor_employment": { ... },
      "money_markets": { ... }
    },
    "weekly": {
      "earnings_calendar": { ... },
      "earnings_surprises": { ... }
    },
    "fund_flows": { ... },
    "options_whales": { ... },
    "stock_whales": { ... },
    "market_catalysts": { "metadata": { ... }, "ranked": [ ... ] },
    "writer_ready": {
      "breadth_table": {
        "market_date": "YYYY-MM-DD",
        "advances": 0,
        "declines": 0,
        "unchanged": 0,
        "advance_decline_ratio": 0,
        "advancing_volume_pct": 0,
        "stocks_near_52w_high": 0,
        "stocks_near_52w_low": 0,
        "high_low_ratio": 0,
        "above_20_day_ma_pct": 0,
        "above_50_day_ma_pct": 0,
        "above_200_day_ma_pct": 0
      },
      "index_table_3day": {
        "dates": ["YYYY-MM-DD", "YYYY-MM-DD", "YYYY-MM-DD"],
        "rows": [
          {
            "symbol": "^GSPC",
            "name": "S&P 500",
            "values": [
              { "date": "YYYY-MM-DD", "close": 0, "daily_return_percent": 0 },
              { "date": "YYYY-MM-DD", "close": 0, "daily_return_percent": 0 },
              { "date": "YYYY-MM-DD", "close": 0, "daily_return_percent": 0 }
            ]
          }
        ],
        "source": "major-indexes/us_major_indices_historical.json"
      },
      "vix_table": {
        "dates": ["YYYY-MM-DD", "YYYY-MM-DD", "YYYY-MM-DD"],
        "symbol": "^VIX",
        "name": "CBOE Volatility Index",
        "values": [
          { "date": "YYYY-MM-DD", "close": 0, "daily_return_percent": 0 }
        ],
        "source": "major-indexes/us_major_indices_historical.json"
      },
      "major_indexes_table": [
        { "symbol": "^GSPC", "name": "S&P 500", "close": 0, "change": 0, "change_percent": 0 }
      ],
      "sector_leaders": [
        { "symbol": "XLK", "sector_name": "Technology", "close": 0, "change_percent": 0 }
      ],
      "sector_laggards": [
        { "symbol": "XLU", "sector_name": "Utilities", "close": 0, "change_percent": 0 }
      ],
      "volatility_summary": {
        "vix": { "symbol": "^VIX", "close": 0, "change": 0, "change_percent": 0 },
        "major_index_iv": [
          { "symbol": "SPY", "average_iv": 0, "average_iv_formatted": "0%", "iv_level": "Normal" }
        ]
      },
      "technical_levels": {
        "SPY": {
          "reference_date": "YYYY-MM-DD",
          "traditional_pivots": { "P": 0, "R1": 0, "R2": 0, "S1": 0, "S2": 0 },
          "fibonacci_pivots": { "FP": 0, "FR1": 0, "FR2": 0, "FS1": 0, "FS2": 0 },
          "sma": { "SMA20": 0, "SMA50": 0, "SMA200": 0 }
        }
      },
      "index_table_5day": { ... },
      "vix_table_5day": { ... },
      "spy_sma_table_5day": { ... },
      "breadth_lookback_5day": { ... }
    }
  }
}
```

## Usage Examples

### Fetch from R2 (Recommended)

```javascript
// Fastest access via Cloudflare R2
const url = 'https://r2.deanfi.com/dailycombined/market_snapshot.json';
const response = await fetch(url);
const snapshot = await response.json();

// Access specific data
console.log('Market Breadth:', snapshot.data.market_breadth);
console.log('S&P 500:', snapshot.data.major_indexes.us_major['^GSPC']);
console.log('Top News:', snapshot.data.news.top_news);
```

### Fetch from GitHub Raw

```javascript
// Alternative via GitHub (with caching)
const url = 'https://raw.githubusercontent.com/DeanFinancials/deanfi-data/main/dailycombined/market_snapshot.json';
const response = await fetch(url);
const snapshot = await response.json();
```

### Python Example

```python
import requests

# Fetch combined snapshot
url = 'https://r2.deanfi.com/dailycombined/market_snapshot.json'
response = requests.get(url)
snapshot = response.json()

# Access data
market_breadth = snapshot['data']['market_breadth']
sp500 = snapshot['data']['major_indexes']['us_major']['^GSPC']

print(f"S&P 500 Advances: {market_breadth['advances_declines']['advances']}")
print(f"S&P 500 Price: {sp500['current_price']}")
```

## File Size

About **1.7 MB** uncompressed and **~230 KB** gzipped; the size varies with news and whale content.

## Automation

### Generation Script
- **Location:** `dailycombined/combine_daily_snapshots.py`
- **Language:** Python 3.11+
- **Dependencies:** standard library; `openai` only for the optional AI ranker. The validator (`validate_market_pulse_input.py`) needs `jsonschema`. The workflow installs both

### GitHub Actions Workflow
- **Location:** `.github/workflows/combine-daily-snapshots.yml`
- **Triggers:** dispatched by deanfi-collectors `daily-news.yml` (Worker-timed from 21:00 ET), the Worker's trading-day evening recovery (every 15 min, 22:00–23:30 ET) and 04:30/05:30 ET morning recovery (see Update Schedule), and the fallback cron `10 5 * * 2-6` (see Update Schedule)
- **Concurrency:** group `combine-daily-snapshots` with `queue: max` and `cancel-in-progress: false`, so pending runs wait in order (up to GitHub's cap of 100) and none is cancelled
- **Deployment:** Uploads `dailycombined/archive/<market_date>/fallback_stats.json` when the core is valid (see Update Schedule) and `dailycombined/market_snapshot.json` to R2, validates `dailycombined/market_pulse_input.json`, and only then uploads it (plus `dailycombined/archive/<market_date>/market_pulse_input.json`) and dispatches the website's `market-pulse-daily.yml`
- **Commit:** Also commits both files to this repository, `market_pulse_input.json` only when it passes validation (`fund_flows.py` and the scheduled guard read the committed copy). That commit uses `GITHUB_TOKEN`, so it does not trigger `sync-to-r2.yml`

## Market Pulse Input (`market_pulse_input.json`)

**`optional_context.fund_flows`** (built by `dailycombined/fund_flows.py` from the ETFIQ file `etf-fund-flows/etf_flows_latest.json`, or `daily/<as_of>.json` for the newest edition on or before the market date):
- A compact block: `as_of` (ETFIQ flow date) and `order_date` (the session whose orders it holds), `source` (ETFIQ url and `cite_as`; `fallbacks` lists any other source the collector used for funds ETFIQ was late on, which the article credits), `coverage` (`statement`, `short` caveat, `excluded_issuers`), `headline` 1D and 1W (ETFIQ's last five trading days) covered totals, `categories` and `desks` 1D/1W, `rotation_top` (3 largest 1W sector, region or bond-duration moves by flow %), `top_movers` (3 in and 3 out with any round trip, 1D and 1W), `unusual` (ETFIQ unusual flags among the barometer and crypto funds, or any of $2B+), `crypto` and `relevance`
- `included` only when the edition's `order_date` is one of the 3 NYSE sessions ending on the market date (sessions from the `^GSPC` history, or `NYSE_HOLIDAYS` in `fund_flows.py` when the history stops short; add each new year's holidays and early closes there, and the year to `NYSE_CALENDAR_YEARS`) (otherwise `omitted_stale`) and at least one threshold in `FUND_FLOW_THRESHOLDS` is met (otherwise `omitted_low_relevance`). It is also `omitted_low_relevance` (reason `edition already reported ...`) when the previously committed `dailycombined/market_pulse_input.json`, for an earlier market date, already reported the same ETFIQ `as_of`, so a skipped ETFIQ edition does not repeat flows in the next article. Every run records `optional_context.fund_flows.last_reported` (`as_of`, `market_date`) and carries it forward while the block is omitted, so a rerun after a suppressed day stays suppressed. `relevance.triggers` lists the thresholds met in priority order (headline, category or desk, rotation, single fund, crypto); `relevance.lead` is the one the writer leads with
- `coverage.short` gives the share of US ETF assets as the nearest whole percent, halves rounded up (57.5 becomes ~58%), the same rule as the website dashboard
- Covered funds only (about 57.5% of US ETF assets on 2026-11-25): never call the total "US ETF flows". Null means no data, never 0. The schema requires the block's shape when `included`, and the validator requires an etfiq.com source link

**`optional_context.options_whales` / `stock_whales`**: `omitted_stale` when the summary's `metadata.lookback_end` is not the market date (the window describes another session)

Schema: `dailycombined/market_pulse_input.schema.json`. Besides `core` and `optional_context`, these blocks matter for publishing:

**`metadata.next_market_date` / `next_market_close_et`**: the next NYSE session after the market date (the pre-market post day; weekends and `NYSE_HOLIDAYS` skipped) and its close, `16:00` or `13:00` on the early-close sessions in `NYSE_EARLY_CLOSES` (`fund_flows.py`; add each new year's holidays and early closes there, and the year to `NYSE_CALENDAR_YEARS`). Both are null, with a validation warning, when the next session would fall in a year outside `NYSE_CALENDAR_YEARS`. Optional in the schema, so older archives stay valid

**`catalysts`** (built from `daily-news/market_catalysts.json`):
- `status`: `ready`, `incomplete`, `load_error`, or `phase_2_pending`
- The file's `metadata.market_date` must equal the market date; otherwise `status` is `incomplete` and validation blocks publication, so an article never mixes sessions
- `ranked`, `ranking_method` (`deterministic` or `ai`), `official_release_today`, `official_release_kinds`, `completeness`
- `ranker_outcome` *(when present)*: what the optional AI ranker did, with `model` and `status`: `ai` (model order applied; `ranked_by_model` / `omitted_by_model` counts), `fallback` (deterministic order kept; `reason` says why), or `skipped` (`reason`, e.g. `OPENAI_API_KEY not set`)
- `stale_demoted_count` *(when present)*: how many stale catalysts were moved to the end of `ranked` (items are demoted, never removed)
- `events` (every status): the post day's calendar, built by `build_catalyst_events` in `combine_daily_snapshots.py`. It never blocks publication
  - `status`: `ready`, or `unavailable` when the schedule cannot be computed (no next session, or a year missing from the macro release calendar), with empty lists and a note
  - `next_market_date`, `week_end_date` (the Friday of that week)
  - `scheduled`: macro releases from `catalyst_integration.py`'s calendar dated `next_market_date` through `week_end_date`, sorted by date then time, each `{date, time_et, kind, name, source, source_url}`: CPI, PPI and Jobs report (NFP) from BLS at 08:30, GDP and PCE inflation from BEA at 08:30 (same day), Fed decision (FOMC) at 14:00 ET
  - `before_open_earnings`: up to 5 S&P 500 reporters with `hour` `bmo` on `next_market_date` from `earnings-calendar/earnings_calendar.json` (read whether or not `optional_context.earnings` is included; empty when the calendar is stale, see `notes`), largest `revenueEstimate` first and nulls last, each `{symbol, company_name, date, revenue_estimate, eps_estimate}`; `company_name` is the symbol when `companyName` is missing
  - `notes`: `earnings calendar unavailable` when the calendar is missing or empty; `earnings calendar stale` when its `metadata.date_range.to` is before `next_market_date`, or its `metadata.generated_at` (UTC) is more than 3 calendar days before the market date, or either is missing (combine keeps both in the calendar's `metadata.data_sources` entry as `last_updated` and `date_range`). Either way `status` stays `ready` and the schedule still publishes. When `status` is `unavailable` its note is also added to `validation.warnings`
  - Scheduled releases can fall on NYSE holidays inside the window (a Friday-holiday jobs report still moves markets), so `scheduled` is not filtered to trading sessions

**`validation`**:
- `is_valid` / `blocking_failures`: any blocking failure stops the R2 upload and the website dispatch
- `warnings`: non-blocking notes that still publish, currently:
  - implausible major-ETF implied volatility values that were marked missing
  - `macro release calendar ends YYYY-12-31; add YYYY+1 dates ...` within 60 days of the end of the last year in `catalyst_integration.py`'s macro release calendar. A market date in a year the calendar does not cover is a blocking failure (`macro release calendar stale`), so add the next year's FOMC/BLS/BEA dates when this warning appears
  - `NYSE holiday calendar ends YYYY-12-31; add YYYY+1 holidays and early closes ...` within 60 days of the end of the last year in `fund_flows.py`'s `NYSE_CALENDAR_YEARS`
  - `next_market_date and next_market_close_et are null: ...` when the next session falls outside the NYSE calendar
  - the `catalysts.events` note when `events.status` is `unavailable`

## Data Freshness

Each data source includes its own `last_updated` timestamp in the metadata. The combined snapshot's `generated_at` timestamp shows when the combination was performed.

**Typical Update Times (ET):**
- Economy indicators: weekdays 9am & 12pm EST / 10am & 1pm EDT
- Daily news: trading-day evenings from about 9pm
- Market data (15-min updates): weekdays 8:00am - 5:00pm, plus post-close runs (~5:05pm on trading days, and 4:20pm EST / 5:20pm EDT by cron)
- **Combined snapshot:** trading-day evenings from about 9pm (after daily-news; see Update Schedule)

## Error Handling

The combination script is resilient:
- **Missing files:** Skips missing data sources without failing
- **Malformed JSON:** Logs error and continues with other sources
- **Partial data:** Generates snapshot with whatever data is available

The metadata shows exactly which sources were successfully included.

## Related Files

- **Individual Snapshots:** See respective directories for detailed documentation
  - `advance-decline/README.md`
  - `major-indexes/README.md`
  - `meanreversion/README.md`
  - `implied-volatility/README.md`

- **Historical Data:** For time-series analysis, use the `*_historical.json` files in respective directories

## Support

For issues, questions, or feature requests:
- GitHub Issues: https://github.com/DeanFinancials/deanfi-data/issues
- Discussions: https://github.com/orgs/DeanFinancials/discussions

## License

MIT License - See LICENSE file in repository root
