# DeanFi Data

**Public market data API: market data every 15 minutes on weekdays, other datasets daily or weekly**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Data Updates](https://img.shields.io/badge/updates-every%2015min-brightgreen)](https://github.com/DeanFinancials/deanfi-collectors)

Automated market data collection updated by the [deanfi-collectors](https://github.com/DeanFinancials/deanfi-collectors) automation scripts. Free JSON data for developers building financial applications.

## 📊 Available Data

| Dataset | File | Update Frequency | Last Updated |
|---------|------|------------------|--------------|
| **📦 Combined Snapshot** | [`dailycombined/market_snapshot.json`](dailycombined/market_snapshot.json) | Trading-day evenings, after daily-news (from ~9pm ET) | See metadata |
| **Daily News** | [`daily-news/top_news.json`](daily-news/top_news.json) | Trading-day evenings (from ~9pm ET) | See metadata |
| **Sector News** | [`daily-news/sector_news.json`](daily-news/sector_news.json) | Trading-day evenings (from ~9pm ET) | See metadata |
| **Market Catalysts** | [`daily-news/market_catalysts.json`](daily-news/market_catalysts.json) | Trading-day evenings (from ~9pm ET) | See metadata |
| **Major Indexes** | [`major-indexes/`](major-indexes/) | Every 15 min, weekdays 8am–5pm ET, plus ~5:05pm ET and 4:20pm EST / 5:20pm EDT | See metadata |
| **Advance/Decline** | [`advance-decline/daily_breadth.json`](advance-decline/daily_breadth.json) | Every 15 min, weekdays 8am–5pm ET, plus ~5:05pm ET and 4:20pm EST / 5:20pm EDT | See metadata |
| **A/D Line Historical** | [`advance-decline/ad_line_historical.json`](advance-decline/ad_line_historical.json) | Every 15 min, weekdays 8am–5pm ET, plus ~5:05pm ET and 4:20pm EST / 5:20pm EDT | See metadata |
| **MA % Historical** | [`advance-decline/ma_percentage_historical.json`](advance-decline/ma_percentage_historical.json) | Every 15 min, weekdays 8am–5pm ET, plus ~5:05pm ET and 4:20pm EST / 5:20pm EDT | See metadata |
| **Mean Reversion** | [`meanreversion/`](meanreversion/) | Every 15 min, weekdays 8am–5pm ET, plus ~5:05pm ET and 4:20pm EST / 5:20pm EDT | See metadata |
| **Implied Volatility** | [`implied-volatility/`](implied-volatility/) | Every 15 min, weekdays 8am–5pm ET, plus ~5:05pm ET and 4:20pm EST / 5:20pm EDT | See metadata |
| **Analyst Trends** | [`analyst-trends/recommendation_trends.json`](analyst-trends/recommendation_trends.json) | Weeknights (10pm ET) | See metadata |
| **Sector Analysis** | [`analyst-trends/sector_recommendation_trends.json`](analyst-trends/sector_recommendation_trends.json) | Weeknights (10pm ET) | See metadata |
| **Earnings Calendar** | [`earnings-calendar/earnings_calendar.json`](earnings-calendar/earnings_calendar.json) | Trading-day evenings (~8pm ET), plus 10:45pm EST / 11:45pm EDT | See metadata |
| **Earnings Surprises** | [`earnings-surprises/earnings_surprises.json`](earnings-surprises/earnings_surprises.json) | Trading-day evenings (~8pm ET), plus 11:05pm EST / 12:05am EDT | See metadata |
| **SP100 Growth** | [`sp100growth/sp100growth.json`](sp100growth/sp100growth.json) | Weekdays after the close (4:40pm EST / 5:40pm EDT) | See metadata |
| **SP500 Growth** | [`sp500growth/sp500growth.json`](sp500growth/sp500growth.json) | Weekdays after the close (4:40pm EST / 5:40pm EDT) | See metadata |
| **Economy Indicators** | [`economy-breadth/`](economy-breadth/) | Weekdays, 9am & 12pm EST / 10am & 1pm EDT | See metadata |
| **Consumer Credit** | [`consumer-credit/consumer_credit.json`](consumer-credit/consumer_credit.json) | Weekdays, 9am & 12pm EST / 10am & 1pm EDT | See metadata |
| **Housing Affordability** | [`housing-affordability/housing_affordability.json`](housing-affordability/housing_affordability.json) | Weekdays, 9am & 12pm EST / 10am & 1pm EDT | See metadata |
| **Options Whales** | [`options-whales/`](options-whales/) | Weekdays after the close (4:15pm EST / 5:15pm EDT), plus ~5:10pm ET on trading days (retry ~5:15pm ET) | See metadata |
| **Stock Whales** | [`stock-whales/`](stock-whales/) | Hourly, 8:20am–5:20pm EST / 9:20am–6:20pm EDT, plus ~8:20pm ET and 8:30pm EST / 9:30pm EDT | See metadata |
| **ETF Fund Flows** | `etf-fund-flows/etf_flows_latest.json`, `etf_flows_history.json`, `daily/` | Nightly when ETFIQ publishes a new edition (data: [ETFIQ](https://etfiq.com/flows/), covered funds only; schema in deanfi-collectors `etffundflows/README.md`) | See metadata |
| **Support / Resistence** | [`supportresistence/support_resistence.json`](supportresistence/support_resistence.json) | Weekdays (5am ET) | See metadata |
| **Education Facts** | [`education/facts.json`](education/facts.json) | Weekly (Wednesday night) | — |
| **Education Topics** | [`education/topics.json`](education/topics.json) | Sunday and Wednesday nights | — |

Schedules are set in deanfi-collectors (`docs/workflows.md`); evening times are when the deanfi-actions-backstop Worker dispatches the run on NYSE trading days. Each workflow's weekday cron also runs whether or not the Worker did.

## 🚀 Quick Start

### 📦 Combined Daily Snapshot (Easiest!)

Get all daily market data in a single API call:

```javascript
// Single request for all market data
const url = 'https://r2.deanfi.com/dailycombined/market_snapshot.json';
const response = await fetch(url);
const snapshot = await response.json();

// Access everything
console.log(snapshot.data.market_breadth);    // S&P 500 breadth
console.log(snapshot.data.major_indexes);     // All index prices
console.log(snapshot.data.news);              // Latest news
console.log(snapshot.data.economy);           // Economic indicators
console.log(snapshot.data.support_resistence); // Pivot points + SMAs (support/resistence)
```

**Includes:** Market breadth, major indexes, mean reversion, support/resistence, implied volatility, news, economy data, fund flows, options and stock whales, weekly earnings data, market catalysts and writer-ready tables. Updated each trading-day evening after daily-news (from about 9pm ET).

See [`dailycombined/README.md`](dailycombined/README.md) for full documentation, including the Market Pulse input's `metadata.next_market_date`, `catalysts.events` (the next session's scheduled releases and before-open earnings), `catalysts.ranker_outcome`, `catalysts.stale_demoted_count` and `validation.warnings` (e.g. the macro release calendar expiry warning).

---

### Cloudflare R2 Access (Recommended)

**Base URL:** `https://r2.deanfi.com/` followed by the file's path in this repository (for example `daily-news/top_news.json`).

```javascript
// Fetch individual datasets from R2
const url = 'https://r2.deanfi.com/daily-news/top_news.json';
const response = await fetch(url);
const data = await response.json();

console.log(data.metadata); // Check last update time
console.log(data.articles); // Array of news articles
```

### Direct JSON Access (GitHub Raw)

Fallback base URL: `https://raw.githubusercontent.com/DeanFinancials/deanfi-data/main/`, with the same paths.

```javascript
// Fetch latest news from GitHub
const url = 'https://raw.githubusercontent.com/DeanFinancials/deanfi-data/main/daily-news/top_news.json';
const response = await fetch(url);
const data = await response.json();

console.log(data.metadata); // Check last update time
console.log(data.articles); // Array of news articles
```

### Python Example

```python
import requests

# Fetch earnings calendar
url = 'https://r2.deanfi.com/earnings-calendar/earnings_calendar.json'
response = requests.get(url)
earnings = response.json()

print(f"Last updated: {earnings['metadata']['generated_at']}")
print(f"Total events: {earnings['metadata']['total_earnings_events']}")
```

### With Edge Caching (Production)

Fetch from R2 with Cloudflare edge caching (recommended for production):

```javascript
// Cloudflare Worker or Pages Function
async function fetchMarketData(category, file) {
  // Prefer R2 for better performance
  const r2Url = `https://r2.deanfi.com/${category}/${file}`;
  const githubUrl = `https://raw.githubusercontent.com/DeanFinancials/deanfi-data/main/${category}/${file}`;
  
  try {
    // Try R2 first with 15-min cache
    const response = await fetch(r2Url, {
      cf: { 
        cacheTtl: 900,  // 15 minutes
        cacheEverything: true 
      }
    });
    
    if (response.ok) return response;
  } catch (error) {
    console.warn('R2 fetch failed, falling back to GitHub:', error);
  }
  
  // Fallback to GitHub if R2 unavailable
  return fetch(githubUrl, {
    cf: { cacheTtl: 900 }
  });
}

// Use it
const response = await fetchMarketData('daily-news', 'top_news.json');
const data = await response.json();
```

## 📈 Data Formats

Files do not share one schema. Most have a `metadata` object; the payload key varies by dataset, for example:

| File | Top-level keys |
|------|----------------|
| `daily-news/top_news.json` | `metadata`, `articles` |
| `earnings-calendar/earnings_calendar.json` | `_README`, `metadata`, `timing_legend`, `earnings_calendar` |
| `advance-decline/daily_breadth.json` | `metadata`, `field_descriptions`, `data` |
| `implied-volatility/*_snapshot.json` | `_README`, `data` |

For fields, see each directory's README and the file's own `_README` or `field_descriptions` block.

## 📊 Data Freshness

Most files record their update time in `metadata.generated_at`; [`data_freshness.json`](data_freshness.json) holds the `last_updated` time of most collector sections.

```javascript
const response = await fetch('https://r2.deanfi.com/daily-news/top_news.json');
const data = await response.json();

console.log(`Data updated: ${data.metadata.generated_at}`);
```

## 🔄 Historical Data

All historical data is available via git history:

```bash
# Clone the repository
git clone https://github.com/DeanFinancials/deanfi-data.git

# View history of a specific file
git log --follow earnings-calendar/earnings_calendar.json

# Get data from a specific date
git checkout `git rev-list -n 1 --before="2025-11-01" main`
cat daily-news/top_news.json
```

## 🛠️ How It Works

1. **Data Collection:** [deanfi-collectors](https://github.com/DeanFinancials/deanfi-collectors) runs on GitHub Actions
2. **Processing:** Python scripts fetch, validate, and format data
3. **Git Storage:** Automated commits push JSON files to this repository (only changed files)
4. **R2 Sync:** GitHub Action uploads changed files to Cloudflare R2 bucket; `combine-daily-snapshots.yml` builds and uploads `dailycombined/` itself
5. **Distribution:** R2 serves files via global edge network (primary) + GitHub raw URLs (fallback)
6. **Consumption:** Your app fetches JSON from R2 for optimal performance

### R2 Sync and Reconcile

`.github/workflows/sync-to-r2.yml` runs `scripts/r2_mirror.py sync` on each push to `main` that changes JSON: it uploads the added and changed files and deletes the R2 keys of deleted ones, behind delete guards. `.github/workflows/r2-reconcile.yml` (manual, `main` only) finds and deletes orphaned JSON in R2. Triggers, exclusions, protected prefixes, caps and dispatch inputs are in [DEVELOPER_REQUIREMENTS.md](DEVELOPER_REQUIREMENTS.md#github-actions-workflows).

To clean up orphans:

1. Actions → **R2 Reconcile** → Run workflow on `main` with `apply` unchecked (dry run). Read the job summary; the full plan is in the `r2-reconcile-plan` artifact (`orphans.txt`, `report.json`, `summary.md`).
2. If the orphan list is right, run it again with `apply` checked. More than 500 orphans also needs `confirm_large_delete`. Apply aborts if `main` moved between planning and deleting; re-run it.

The API token must be able to list objects (R2 read) as well as write. A 403 on listing fails the run with that message.

### Cloudflare R2 Authentication (Important)

Wrangler's `r2` commands (e.g. `wrangler r2 object put`) use **Cloudflare API Tokens**, *not* the S3-style R2 Access Keys.

| Use Case | Credential Type | How to Generate | Example Var |
|----------|-----------------|-----------------|-------------|
| CI Uploads via `wrangler r2` | Cloudflare API Token | Dashboard → My Profile → API Tokens → Create Custom Token | `CLOUDFLARE_API_TOKEN` |
| Direct S3 SDK / AWS CLI access | R2 Access Key ID + Secret | R2 Dashboard → Manage Access Keys | `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` |

If you pass an R2 Secret Access Key as `CLOUDFLARE_API_TOKEN`, Wrangler authentication will fail with `403` or error code `10000`.

#### Minimum API Token Permissions (Least Privilege)
Grant: `Account R2 Storage:Edit` (includes read & write). Optionally add `Account R2 Storage:Read` explicitly if UI lists separately.

No Workers or Zone permissions are required for pure bucket/object operations.

#### Create the Correct API Token
1. Cloudflare Dashboard → My Profile → API Tokens → Create Token
2. Select "Create Custom Token"
3. Add permission: `Account R2 Storage:Edit`
4. (Optional) Add `Account R2 Storage:Read`
5. Scope: The target account containing the `deanfi-data` bucket
6. Create & copy token → store as GitHub Secret `CLOUDFLARE_API_TOKEN`

#### CI Secrets and Variables
| Name | Kind | Used by | Description |
|------|------|---------|-------------|
| `CLOUDFLARE_ACCOUNT_ID` | Secret | all three workflows | Account ID (from dashboard URL) |
| `CLOUDFLARE_API_TOKEN` | Secret | all three workflows | Cloudflare API Token (not R2 access key) |
| `R2_BUCKET_NAME` | Secret | all three workflows | Bucket name (e.g. `deanfi-data`) |
| `OPENAI_API_KEY` | Secret (optional) | `combine-daily-snapshots.yml` | AI catalyst ranker; unset skips the ranker |
| `MARKET_PULSE_DISPATCH_TOKEN` | Secret (optional) | `combine-daily-snapshots.yml` | Fine-grained PAT with Actions read/write on `DeanFinancials/deanfi-website`, to dispatch `market-pulse-daily.yml`; unset leaves the website's scheduled run |
| `MARKET_PULSE_RANKER_MODEL` | Variable (optional) | `combine-daily-snapshots.yml` | Ranker model ID; unset uses the default in `dailycombined/catalyst_ranker.py` |

#### Troubleshooting Matrix
| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| `403 Forbidden` on every upload | Using R2 access key instead of API token | Create proper API Token (see above) |
| `Authentication error 10000` listing buckets | Token lacks R2 Storage scope | Recreate token with `Account R2 Storage:Edit` |
| Uploads show success but objects missing | Missing `--remote` flag (local mode) | Ensure `--remote` is present |
| Bucket not listed | Wrong account or bucket name | Verify `CLOUDFLARE_ACCOUNT_ID` and bucket exists |


## 🤝 Contributing

This is a data repository - automated commits only. To improve the data collection:

- **See the code repository:** [deanfi-collectors](https://github.com/DeanFinancials/deanfi-collectors)
- **Report data issues or request new datasets:** [Open an issue](https://github.com/DeanFinancials/deanfi-data/issues)

## ⚠️ Disclaimers

### Data Attribution
- **Finnhub API:** News, earnings, analyst data - [Finnhub Terms](https://finnhub.io/terms)
- **Yahoo Finance (yfinance):** Market data, indexes, breadth, implied volatility - [Yahoo Terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html)
- **FRED (Federal Reserve Bank of St. Louis):** Economy, consumer credit and housing affordability data
- **Alpaca:** Options and stock whale trades, support/resistence bars
- **ETFIQ:** ETF fund flows
- **SEC EDGAR:** S&P 100/500 growth fundamentals
- **U.S. Treasury, BLS and BEA:** Education facts
- **RSS feeds:** News and catalysts, alongside Finnhub

### Usage Terms
- ✅ Free for personal and commercial use
- ✅ No authentication required
- ⚠️ No guarantees of uptime or accuracy
- ⚠️ Data is provided as-is for informational purposes
- ❌ Not financial advice - do your own research
- Please be respectful: cache responses (60s recommended), use conditional requests (`If-Modified-Since`), and don't hammer the endpoints every second

## 📜 License

- **Code:** MIT License (see [LICENSE](LICENSE))
- **Data:** Subject to original providers' terms (see Data Attribution)

## 📞 Support & Contact

- **Website:** [DeanFinancials.com](https://deanfinancials.com)
- **Code Repository:** [deanfi-collectors](https://github.com/DeanFinancials/deanfi-collectors)
- **Issues:** [GitHub Issues](https://github.com/DeanFinancials/deanfi-data/issues)

## 🌟 Powered By

- [deanfi-collectors](https://github.com/DeanFinancials/deanfi-collectors) - Data collection automation
- [GitHub Actions](https://github.com/features/actions) - Scheduled data updates
- [Finnhub](https://finnhub.io) - Financial data API
- [Yahoo Finance](https://finance.yahoo.com) - Market data
- [DeanFinancials.com](https://deanfinancials.com) - Market analysis platform

---

**⭐ Star this repo if you find it useful! Market data updates every 15 minutes on weekdays.**
