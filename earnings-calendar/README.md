# Earnings Calendar

S&P 500 earnings releases, updated each NYSE trading-day evening (about 8:00pm ET).

## Files

- **`earnings_calendar.json`** - Earnings releases from 30 days back to 30 days forward, with EPS and revenue estimates; past events carry actuals

## Data Format

Events are sorted newest date first.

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
  "timing_legend": { ... },
  "earnings_calendar": [
    {
      "symbol": "CCL",
      "companyName": "...",
      "date": "2026-12-18",
      "hour": "amc",
      "quarter": 4,
      "year": 2026,
      "epsEstimate": 0.2215,
      "epsActual": null,
      "revenueEstimate": 6457063320,
      "revenueActual": null
    }
  ]
}
```

`generated_at` is UTC without a zone suffix. `companyName` comes from the Schwab ticker list and is null when the ticker is not listed there.

## Timing Codes

- **`bmo`** - Before Market Open
- **`amc`** - After Market Close  
- **`dmh`** - During Market Hours
- **`""`** (empty string) - Time Not Specified

## Update Schedule

- **Frequency:** Each NYSE trading day, dispatched about 8:00pm ET (fallback cron weeknights at 03:45 UTC)
- **Range:** 30 days back to 30 days forward

## Access

```javascript
const url = 'https://r2.deanfi.com/earnings-calendar/earnings_calendar.json';
```

## Collector Script

Data is collected by: [`deanfi-collectors/earningscalendar`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/earningscalendar)
