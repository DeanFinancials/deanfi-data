# Analyst Trends

Analyst recommendation trends, updated weeknights (Monday–Friday) at 10:00pm ET.

## Files

- **`recommendation_trends.json`** - Buy/hold/sell recommendation counts for S&P 500 stocks
- **`sector_recommendation_trends.json`** - Recommendations aggregated by GICS sector, keyed by sector ETF ticker (`sector_name`, `trend_analysis`, `periods`)

## Data Format

```json
{
  "metadata": {
    "generated_at": "2026-11-28T11:22:58.821309Z",
    "source": "Finnhub Recommendation Trends API",
    "endpoint": "https://finnhub.io/docs/api/recommendation-trends",
    "num_periods_per_ticker": 3,
    "statistics": { "total_tickers": 500, "tickers_with_data": 499, "tickers_without_data": 1, "errors": 0 }
  },
  "field_descriptions": { ... },
  "data": {
    "AAPL": [
      {
        "symbol": "AAPL",
        "period": "2026-11-01",
        "strongBuy": 15,
        "buy": 25,
        "hold": 10,
        "sell": 2,
        "strongSell": 0,
        "total_recommendations": 52,
        "bullish_ratio": 76.92
      }
    ]
  }
}
```

## Update Schedule

- **Frequency:** Weeknights
- **Time:** 10:00pm ET

## Access

```javascript
const url = 'https://r2.deanfi.com/analyst-trends/recommendation_trends.json';
```

## Collector Script

Data is collected by: [`deanfi-collectors/analysttrends`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/analysttrends)
