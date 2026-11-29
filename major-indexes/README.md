# Major Indexes

Market index tracking, updated every 15 minutes on weekdays from 8:00am to 5:00pm ET, plus post-close runs (~5:05pm ET on NYSE trading days, and Mon–Fri at 4:20pm EST / 5:20pm EDT by cron).

## Files

Each snapshot has a `_historical.json` companion with 252 trading days (about 1 year).

- **`us_major_indices.json`** - S&P 500, Dow, Nasdaq Composite, Nasdaq 100, Russell 2000, VIX
- **`us_sector_indices.json`** - SPDR sector ETFs (XLK, XLF, XLV, etc.)
- **`us_growth_value_indices.json`** - Growth vs Value indexes
- **`international_major_indices.json`** - International market indexes
- **`bond_treasury_indices.json`** - Treasury and bond indexes, with yield curve analysis
- **`commodity_indices.json`** - Gold, oil, commodities
- **`us_major_etf_prices.json`** - Lightweight SPY, DIA, IWM, QQQ price snapshot

## Data Format

`us_major_indices.json`, trimmed (sector files use `sectors` instead of `indices`):

```json
{
  "_README": { ... },
  "metadata": {
    "generated_at": "2026-11-28T18:50:58Z",
    "market_date": "2026-11-28",
    "market_status": "closed",
    "indices_count": 6,
    "data_source": "Yahoo Finance (yfinance)",
    "data_quality": { ... }
  },
  "indices": {
    "^GSPC": {
      "name": "S&P 500",
      "symbol": "^GSPC",
      "current_price": 0,
      "daily_change": 0,
      "daily_change_percent": 0,
      "volume": 0,
      "52_week_high": 0,
      "52_week_low": 0,
      "year_to_date_percent": 0,
      "pivot_points": { ... },
      ...
    }
  },
  "market_summary": { "indices_up": 0, "indices_down": 0, "market_sentiment": "...", "breadth_score": 0, ... }
}
```

## Update Schedule

- **Frequency:** Every 15 minutes, plus post-close runs (~5:05pm ET on NYSE trading days, and 4:20pm EST / 5:20pm EDT by cron)
- **Hours:** 8:00am - 5:00pm ET
- **Days:** Monday - Friday

## Access

```javascript
const url = 'https://r2.deanfi.com/major-indexes/us_major_indices.json';
```

## Collector Script

Data is collected by: [`deanfi-collectors/majorindexes`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/majorindexes)
