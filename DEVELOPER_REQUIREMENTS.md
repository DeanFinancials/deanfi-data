# Developer Requirements - deanfi-data

## Overview

This repository serves as a centralized data store for financial market data collected by [deanfi-collectors](https://github.com/DeanFinancials/deanfi-collectors). Data is stored in JSON format and synced to Cloudflare R2 for high-performance edge access.

## Repository Purpose

- **Primary Function**: Store market data JSON files updated by automated collectors
- **Secondary Function**: Sync data to Cloudflare R2 bucket for CDN access
- **Consumers**: deanfi-website and other client applications

## Data Pipeline Architecture

```
┌─────────────────┐
│ deanfi-collectors│  ← Python scripts running on GitHub Actions
│  (Automated)     │     Every 15 min on weekdays, or daily/weekly
└────────┬─────────┘
         │ git commit & push (only changed files)
         ▼
┌──────────────────┐
│   deanfi-data    │  ← This repository (JSON storage)
│  (Git Storage)   │
└────────┬─────────┘
         │ GitHub Action: sync-to-r2.yml
         │ Uploads only changed *.json files
         ▼
┌──────────────────┐
│  Cloudflare R2   │  ← Cloud object storage
│  (CDN Storage)   │     Public bucket: deanfi-data
└────────┬─────────┘
         │ https://r2.deanfi.com
         ▼
┌──────────────────┐
│  deanfi-website  │  ← Astro website (SSG/SSR)
│  & API Consumers │     Fetches from R2 at build/runtime
└──────────────────┘
```

## Directory Structure

```
deanfi-data/
├── .github/workflows/
│   ├── combine-daily-snapshots.yml  # Builds and uploads dailycombined outputs
│   ├── r2-reconcile.yml             # Manual: find/delete orphaned JSON in R2
│   └── sync-to-r2.yml               # Mirror changed and deleted JSON to R2
├── scripts/r2_mirror.py             # Mirror rules, protected prefixes, orphan plan
├── dailycombined/                   # Combine code, schema, tests and outputs (this repo writes them)
├── advance-decline/                 # S&P 500 breadth: daily, A/D line, highs/lows, MA %, volume
├── analyst-trends/                  # Finnhub recommendation trends, per ticker and per sector
├── consumer-credit/                 # FRED consumer credit
├── daily-news/                      # Top and sector news, 7-day lookbacks, market_catalysts.json
├── earnings-calendar/               # Finnhub earnings calendar
├── earnings-surprises/              # Finnhub EPS surprises
├── economy-breadth/                 # FRED: growth_output, inflation_prices, labor_employment, money_markets (.json)
├── education/                       # facts.json, topics.json
├── etf-fund-flows/                  # ETFIQ flows: latest, history, daily/YYYY-MM-DD.json
├── housing-affordability/           # FRED housing affordability
├── implied-volatility/              # VIX, index and sector ETF option IV snapshots
├── major-indexes/                   # Index snapshots and *_historical.json, ETF prices
├── meanreversion/                   # Price vs MA and MA spreads, snapshots and history
├── options-whales/                  # Alpaca options whale summary and trades
├── sp100growth/, sp500growth/       # Growth fundamentals
├── stock-whales/                    # Stock whale summary, trades, sessions/ store
├── supportresistence/               # Pivot points and SMAs
├── cache/                           # Collector price cache (never mirrored to R2)
├── data_freshness.json              # Last update per collector section
├── metadata.json                    # Dataset inventory, hand-maintained (see For Manual Updates)
├── CHANGELOG_AND_IMPLEMENTATION_LOG.md
├── DEVELOPER_REQUIREMENTS.md
├── LICENSE
└── README.md
```

Producing collector and workflow per directory: deanfi-collectors `docs/collectors.md`.

## Data Format Standards

Files do not share one schema. Most carry a `metadata` object (usually with `generated_at`), many add a `_README` or `field_descriptions` block, and the payload key varies by dataset (`articles`, `earnings_calendar`, `data`, `indices`, `companies`, ...). Check the file itself before relying on a key.

## GitHub Actions Workflows

### combine-daily-snapshots.yml

**Trigger**: `workflow_dispatch` from deanfi-collectors `daily-news.yml` after it pushes catalysts (timed by the deanfi-actions-backstop Worker in deanfi-workers from 21:00 ET on NYSE trading days); the Worker's trading-day recovery dispatches every 15 min from 22:00 to 23:30 ET (evening) and at 04:30/05:30 ET (morning); fallback cron `10 5 * * 2-6` (00:10 EST / 01:10 EDT), which skips when the breadth session has not closed or is already built (`dailycombined/scheduled_skip.py`). Conditions: `dailycombined/README.md` (Update Schedule)  
**Fallback stats**: `dailycombined/archive/<market_date>/fallback_stats.json` whenever the core numbers are valid, even if the main input is blocked (`dailycombined/fallback_stats.py`)  
**Market date**: from `advance-decline/daily_breadth.json`, not the clock, so a start after midnight ET builds the session it follows  
**Concurrency**: `combine-daily-snapshots` group with `queue: max` and `cancel-in-progress: false`; pending runs wait their turn (up to GitHub's cap of 100) and none is cancelled  
**Outputs and publishing**: see `dailycombined/README.md` (Automation)

### sync-to-r2.yml

**Trigger**: On push to `main` when `*.json` files change (no schedule; `combine-daily-snapshots.yml` uploads its own outputs); manual dispatch  
**Runs**: `scripts/r2_mirror.py sync` — upload the push's added/changed JSON, then delete the keys of JSON deleted in it (`git diff -z --no-renames`, paths verbatim)  
**Retries**: each wrangler put/delete is retried twice (after 5s, then 15s) before it counts as failed (`WRANGLER_RETRY_DELAYS`)  
**Upload exclusions**: `cache/`, any path containing `/tests/`, and combine's outputs (`dailycombined/market_snapshot.json`, `dailycombined/market_pulse_input.json`, `dailycombined/archive/`)  
**Deletes only when**: every planned upload succeeded; the push's before SHA was verified (else it uploads `HEAD^..HEAD` only, deletes nothing and warns); the key passes `guarded_delete` (below); the push deletes at most 200 keys  
**Manual dispatch**: no inputs uploads every tracked JSON file and deletes nothing. `replay_from_sha` (full SHA, `main` only) replays one push; `allow_large_delete` lifts the 200 cap  
**Concurrency**: Single sync at a time (`r2-sync` group, shared with `r2-reconcile.yml`)

### r2-reconcile.yml

**Trigger**: Manual dispatch on `main` only. Inputs: `apply` (default false = dry run), `confirm_large_delete` (needed to delete more than 500)  
**Plan** (`r2_mirror.py plan`): list the bucket (`GET /accounts/{account_id}/r2/buckets/{bucket_name}/objects`, `per_page=1000`, following `result_info.cursor` while `is_truncated`) and record the planned `main` SHA  
**Orphan**: a `.json` key under `OWNED_PREFIXES`/`RETIRED_PREFIXES` or in `OWNED_ROOT_KEYS`, not tracked in the repo, not protected, passing the safe-key allowlist  
**Report only**: unowned keys, protected keys, "excluded but present" (tracked but not mirrored, e.g. test fixtures), allowlist refusals, non-JSON keys, and repo JSON missing from R2  
**Apply** (`r2_mirror.py apply`): aborts if `origin/main` moved since the plan, then `guarded_delete`  
**Output**: job summary plus the `r2-reconcile-plan` artifact (`orphans.txt`, `report.json`, `summary.md`)

### Delete guards (`guarded_delete` in `scripts/r2_mirror.py`)

The only code path that deletes, used by both workflows. A key is deleted only if it:
- matches the safe-key allowlist: `/`-separated segments of `[A-Za-z0-9_-]` with single dots inside; no empty, `.` or `..` segment, whitespace, `%`, `?` or `#` (wrangler puts keys into the API URL unencoded);
- ends in `.json`, is under a deanfi-data owned prefix and is not protected;
- is not tracked in `origin/main`, fetched immediately before deleting (kept keys are logged);
- is within the run's cap (200 for sync, 500 for reconcile) unless the dispatch input allows more.

Before each delete it checks `git ls-remote origin refs/heads/main`. If `main` moved since the vetted snapshot, it stops deleting, skips the rest and fails the job; re-run `r2-reconcile.yml` (dry run first). Git runs from the repository root (`git rev-parse --show-toplevel`), so the script works from any subdirectory.

wrangler 4 treats a 404 on delete as success, so any non-zero exit is a real failure and fails the job.

### Owned and protected R2 prefixes

Both lists live in `scripts/r2_mirror.py`:
- `OWNED_PREFIXES` / `OWNED_ROOT_KEYS`: the top-level data directories and root JSON files of this repo. **Adding a data directory**: add it to `OWNED_PREFIXES` (a test fails until you do). **Removing one**: move it to `RETIRED_PREFIXES` so reconcile can still clean its keys.
- `PROTECTED_PREFIXES` (never uploaded over or deleted by the mirror):
  - `marketpulse/` — deanfi-website `market-pulse-daily.yml` and `market-pulse-card-upload.yml` write `marketpulse/cards/<date>.png`
  - `defaults/` — deanfi-website default images
  - `dailycombined/market_snapshot.json`, `dailycombined/market_pulse_input.json`, `dailycombined/archive/` — `combine-daily-snapshots.yml`

deanfi-collectors writes to R2 only by pushing to this repo. Add any new external writer's prefix to `PROTECTED_PREFIXES`.

**Required Secrets** (Organization or Repository level), used by all three workflows:
- `CLOUDFLARE_ACCOUNT_ID` - Cloudflare account ID
- `CLOUDFLARE_API_TOKEN` - API token with R2 read and write permissions (reconcile needs to list objects)
- `R2_BUCKET_NAME` - Target R2 bucket name (e.g., `deanfi-data`)

**Optional, `combine-daily-snapshots.yml` only**:
- Secret `OPENAI_API_KEY` - AI catalyst ranker; unset skips the ranker
- Secret `MARKET_PULSE_DISPATCH_TOKEN` - fine-grained PAT with Actions read/write on `DeanFinancials/deanfi-website`, to dispatch `market-pulse-daily.yml`; unset leaves the website's scheduled run
- Repository variable `MARKET_PULSE_RANKER_MODEL` - ranker model ID; unset uses the default in `dailycombined/catalyst_ranker.py`

## Cloudflare R2 Configuration

### Bucket Setup

- **Bucket Name**: `deanfi-data`
- **Public Access**: Enabled (for direct fetching)
- **CORS Policy**: Allow all origins for JSON files
- **Public Domain**: `r2.deanfi.com`

### R2 API Token Permissions

Required permissions for the API token:
- Account: `R2 Read & Write`
- Scope: Specific bucket (`deanfi-data`)

## Data Access Patterns

### Option 1: R2 (Recommended)
```javascript
const response = await fetch('https://r2.deanfi.com/daily-news/top_news.json');
const data = await response.json();
```

### Option 2: Via GitHub Raw (Legacy)
```javascript
const response = await fetch('https://raw.githubusercontent.com/DeanFinancials/deanfi-data/main/daily-news/top_news.json');
const data = await response.json();
```

## Best Practices

### For AI Assistants

1. **Never modify data files directly** - Only deanfi-collectors and this repo's `combine-daily-snapshots.yml` (which writes `dailycombined/` outputs) update JSON files; `metadata.json` is the one exception (see For Manual Updates)
2. **Always update README.md** and `metadata.json` (see For Manual Updates) when adding new data sources or endpoints
3. **Maintain metadata consistency** across all JSON files
4. **Document new workflows** in this file and CHANGELOG_AND_IMPLEMENTATION_LOG.md
5. **Test R2 sync** after modifying sync-to-r2.yml workflow

### For Manual Updates

1. Only update documentation files (README.md, this file, etc.) and `metadata.json`
2. Do not manually edit other JSON files - let collectors handle it. No code generates `metadata.json`: when a dataset, file or schedule changes, edit its `categories` entry (`files`: the dataset directory's top-level data JSON, not schemas or subdirectories; `update_frequency`: from the owning workflow and Worker slot), its providers in `data_sources` (every category under each source its collector uses, fallbacks included) and `stats` by hand. Leave the root `last_updated` to deanfi-collectors `daily-news.yml`, which rewrites every quoted `"last_updated": "..."` value with `sed`, so keep each category's `last_updated` null
3. Verify R2 sync succeeded after pushing changes
4. Check Cloudflare R2 dashboard for upload confirmation

## Monitoring & Debugging

### Verify R2 Sync Status

1. Check GitHub Actions tab for `sync-to-r2.yml` workflow runs
2. Review workflow logs for upload confirmation
3. Check Cloudflare R2 dashboard for file timestamps
4. Test data access via `https://r2.deanfi.com/<path>`

### Common Issues

**Issue**: R2 sync fails with authentication error  
**Solution**: Verify `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` secrets are set correctly

**Issue**: Some files not syncing to R2  
**Solution**: Check if files actually changed in the push (only changed files sync); `cache/` and `/tests/` paths are never mirrored

**Issue**: R2 holds JSON that no longer exists in the repo  
**Solution**: Run `r2-reconcile.yml` as a dry run, review the plan, then run it with `apply`

**Issue**: R2 bucket not accessible publicly  
**Solution**: Enable public access in R2 bucket settings

## External Documentation

- [Cloudflare R2 Documentation](https://developers.cloudflare.com/r2/)
- [Cloudflare R2 API Reference](https://developers.cloudflare.com/api/operations/r2-get-bucket)
- [Wrangler CLI Documentation](https://developers.cloudflare.com/workers/wrangler/)
- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [GitHub Actions Secrets](https://docs.github.com/en/actions/security-guides/using-secrets-in-github-actions)
