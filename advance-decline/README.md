# Advance/Decline Data

S&P 500 market breadth indicators, updated every 15 minutes on weekdays from 8:00am to 5:00pm ET, plus post-close runs (~5:05pm ET on NYSE trading days, and Mon–Fri at 4:20pm EST / 5:20pm EDT by cron).

## Files

- **`daily_breadth.json`** - Latest session's advances, declines, volume, 52-week highs/lows and moving average participation
- **`ad_line_historical.json`** - Advance/decline line, about 2 years of sessions
- **`ma_percentage_historical.json`** - Percent of stocks above their 20-, 50- and 200-day moving averages
- **`highs_lows_historical.json`** - Stocks near 52-week highs and lows (within 1%)
- **`volume_metrics_historical.json`** - Advancing/declining volume, rolling 60 sessions

## Data Format

### daily_breadth.json

Trimmed; each block also has an `interpretation`, and `field_descriptions` explains every field.

```json
{
  "metadata": {
    "generated_at": "2026-11-28T18:50:42.522175+00:00",
    "data_source": "Yahoo Finance (yfinance)",
    "universe": "S&P 500",
    "total_stocks_analyzed": 503,
    "description": "...",
    "calculation_note": "..."
  },
  "field_descriptions": { ... },
  "data": {
    "date": "2026-11-27",
    "advances_declines": { "advances": 0, "declines": 0, "unchanged": 0, "total_stocks": 503, "advance_decline_ratio": 0, "advance_percentage": 0 },
    "volume_metrics": { "advancing_volume": 0, "declining_volume": 0, "total_volume": 0, "volume_ratio": 0, "advancing_volume_pct": 0, "excluded_tickers": [] },
    "new_highs_lows": { "stocks_near_52w_high": 0, "stocks_near_52w_low": 0, "pct_near_52w_high": 0, "pct_near_52w_low": 0, "high_low_ratio": 0 },
    "moving_averages": { "above_20_day_ma": { ... }, "above_50_day_ma": { ... }, "above_200_day_ma": { ... } }
  }
}
```

## Update Schedule

- **Frequency:** Every 15 minutes, plus post-close runs (~5:05pm ET on NYSE trading days, and 4:20pm EST / 5:20pm EDT by cron)
- **Hours:** 8:00am - 5:00pm ET
- **Days:** Monday - Friday

## Access

```javascript
const url = 'https://r2.deanfi.com/advance-decline/daily_breadth.json';
```

## Collector Script

Data is collected by: [`deanfi-collectors/advancedecline`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/advancedecline)
