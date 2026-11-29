# Earnings Surprises

Historical earnings surprises (actual vs estimate), updated each NYSE trading-day evening (about 8:00pm ET).

## Files

- **`earnings_surprises.json`** - Last 4 quarters of EPS surprises for S&P 500 companies

## Data Format

```json
{
  "metadata": {
    "data_source": "Finnhub Earnings Surprises API",
    "api_endpoint": "https://finnhub.io/api/v1/stock/earnings",
    "generated_at": "2026-11-28 13:02:28",
    "total_tickers": 500,
    "quarters_per_ticker": 4,
    "data_description": "Quarterly earnings surprises for S&P 500 companies"
  },
  "field_descriptions": { ... },
  "data": {
    "AAPL": [
      {
        "symbol": "AAPL",
        "estimate": 1.39,
        "actual": 1.46,
        "period": "2026-09-30",
        "surprise": 0.07,
        "surprisePercent": 5.04,
        "year": 2026,
        "quarter": 3
      }
    ]
  }
}
```

## Metrics

- **`actual`** - Reported EPS
- **`estimate`** - Analyst consensus estimate
- **`surprise`** - Difference (actual - estimate)
- **`surprisePercent`** - Percentage surprise ((actual - estimate) / |estimate| * 100)

## Update Schedule

- **Frequency:** On NYSE trading days the deanfi-actions-backstop Worker dispatches the workflow at about 8:00pm ET; it also runs on cron `5 4 * * 2-6` (11:05pm EST Mon–Fri / 12:05am EDT Tue–Sat)
- **History:** Last 4 quarters

## Access

```javascript
const url = 'https://r2.deanfi.com/earnings-surprises/earnings_surprises.json';
```

## Collector Script

Data is collected by: [`deanfi-collectors/earningssurprises`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/earningssurprises)
