# Implied Volatility

At-the-money option implied volatility, updated every 15 minutes on weekdays from 8:00am to 5:00pm ET, plus post-close runs (~5:05pm ET on NYSE trading days, and Mon–Fri at 4:20pm EST / 5:20pm EDT by cron).

## Files

- **`vix_options_snapshot.json`** - VIX (`^VIX`) options
- **`major_indices_iv_snapshot.json`** - Index ETFs: SPY, QQQ, IWM, DIA
- **`sector_etfs_iv_snapshot.json`** - The 11 SPDR sector ETFs (XLK, XLV, XLF, ...)

## Data Format

Each file has `_README` (description, symbols, option selection criteria) and `data` keyed by symbol. Options are chosen 7–60 days to expiration, nearest the money. Trimmed:

```json
{
  "_README": { ... },
  "data": {
    "SPY": {
      "symbol": "SPY",
      "current_price": 0,
      "timestamp": "...",
      "expiration_date": "YYYY-MM-DD",
      "days_to_expiration": 0,
      "atm_call": { "strike": 0, "implied_volatility": 0, "bid": 0, "ask": 0, "mid_price": 0, "volume": 0, "open_interest": 0, ... },
      "atm_put": { ... },
      "average_iv": 0,
      "average_iv_formatted": "0%",
      "iv_level": "...",
      "iv_stale": false,
      "iv_as_of": "..."
    }
  }
}
```

Outside the session, IV that cannot be read is carried forward from the last snapshot and flagged with `iv_stale` and `iv_as_of`.

## Update Schedule

- **Frequency:** Every 15 minutes, plus post-close runs (~5:05pm ET on NYSE trading days, and 4:20pm EST / 5:20pm EDT by cron)
- **Hours:** 8:00am - 5:00pm ET
- **Days:** Monday - Friday

## Access

```javascript
const url = 'https://r2.deanfi.com/implied-volatility/vix_options_snapshot.json';
```

## Collector Script

Data is collected by: [`deanfi-collectors/impliedvol`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/impliedvol)
