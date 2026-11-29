# Earnings Calendar

Earnings release dates for S&P 500 companies from the Finnhub Earnings Calendar API, with EPS and revenue estimates and, once reported, actuals.

## Files

- **`earnings_calendar.json`** - Earnings events from 30 days before to 30 days after the run date

## Data Format

```json
{
  "_README": { ... },
  "metadata": {
    "data_source": "Finnhub Earnings Calendar API",
    "generated_at": "2026-11-28 12:29:33",
    "date_range": { "from": "2026-10-29", "to": "2026-12-28" },
    "total_tickers_queried": 503,
    "tickers_with_data": 294,
    "total_earnings_events": 296,
    "api_calls_made": 503
  },
  "timing_legend": { "bmo": "...", "amc": "...", "dmh": "..." },
  "earnings_calendar": [
    {
      "symbol": "CCL",
      "date": "2026-12-18",
      "hour": "amc",
      "quarter": 4,
      "year": 2026,
      "epsEstimate": 0.2215,
      "epsActual": null,
      "revenueEstimate": 6457063320,
      "revenueActual": null,
      "companyName": "..."
    }
  ]
}
```

- `_README` holds field descriptions, usage notes and the Finnhub free-tier note (one month of history).
- `generated_at` is UTC without a zone suffix.
- `earnings_calendar` is sorted by `date`, newest first. Tickers with no event in the range are left out.
- Values pass through from Finnhub as returned: `epsActual` and `revenueActual` are null until Finnhub has the reported figures (which can lag the report), and estimates can also be null. EPS is non-GAAP; revenue is in dollars.
- `quarter` and `year` are the fiscal quarter and year.
- `companyName` comes from the live S&P 500 constituents table, falling back to the Schwab ticker list; null when neither has the ticker.

## Timing Codes (`hour`)

- **`bmo`** - Before Market Open
- **`amc`** - After Market Close
- **`dmh`** - During Market Hours
- **`""`** (empty string) - Time not specified (not listed in `timing_legend`)

## Coverage and Schedule

- **Universe:** the current S&P 500 list (Wikipedia, falling back to the Schwab CSV, a GitHub dataset, then a built-in list), one Finnhub call per ticker
- **Schedule:** on NYSE trading days the deanfi-actions-backstop Worker dispatches the workflow at 8:00pm ET; it also runs on cron `45 3 * * 2-6` (10:45pm EST / 11:45pm EDT, Monday-Friday nights)

## Access

```javascript
const url = 'https://r2.deanfi.com/earnings-calendar/earnings_calendar.json';
```

## Collector Script

[`deanfi-collectors/earningscalendar`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/earningscalendar), run by `.github/workflows/earnings-calendar.yml`
