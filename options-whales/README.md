# Options Whale Trades Data

This directory contains S&P 500 options whale trade data collected from Alpaca Markets.

## Files

| File | Description | Update Frequency |
|------|-------------|------------------|
| `options_whale_summary.json` | Aggregate sentiment and sector analysis | Mon–Fri at 4:15pm EST / 5:15pm EDT (cron), plus a Worker run on NYSE trading days at ~5:10pm ET (retry ~5:15pm ET; skipped when a recent run exists) (deanfi-collectors `options-whales.yml`) |
| `options_whale_trades.json` | Per-ticker whale trades with full details | Mon–Fri at 4:15pm EST / 5:15pm EDT (cron), plus a Worker run on NYSE trading days at ~5:10pm ET (retry ~5:15pm ET; skipped when a recent run exists) (deanfi-collectors `options-whales.yml`) |

## Data Source

- **Provider**: Alpaca Markets Options API
- **Coverage**: S&P 500 constituents
- **Lookback**: last 5 completed NYSE sessions, first session's open to last session's close (contracts that expired inside the window included)

## Summary JSON Structure

Trimmed. Other top-level blocks: `big_whale_sentiment`, `top_bullish_trades`, `top_bearish_trades`, `tier_breakdown`, `expiration_breakdown`, `top_sectors` and `sweeps_summary`.

```json
{
  "_README": { /* methodology and field descriptions */ },
  "metadata": {
    "generated_at": "2026-11-28T19:30:36Z",
    "lookback_start": "2026-11-20",
    "lookback_end": "2026-11-27",
    "trading_days": 5,
    "data_source": "Alpaca Markets Options API",
    "tickers_scanned": 500,
    "tickers_with_whales": 276,
    "total_whale_trades": 1178,
    "sweeps_detected": 31,
    "incomplete_tickers": [],
    "api_requests": 6252,
    "unqueryable_contracts": { "FOXA": 164 }
  },
  "overall_sentiment": {
    "direction": "BULLISH",
    "call_premium_total": 45000000,
    "put_premium_total": 32000000,
    "call_put_ratio": 1.41,
    "call_count": 0,
    "put_count": 0,
    "total_whale_trades": 1178,
    "net_premium": 13000000
  },
  "daily_premium": [
    { "date": "2026-11-20", "call_premium": 0, "put_premium": 0, "trade_count": 0 }
  ],
  "sector_sentiment": {
    "Information Technology": { /* sector metrics */ },
    "Financials": { /* sector metrics */ }
  }
}
```

`daily_premium` has one row per lookback session, oldest first, with zeros for a session without trades. A trade's session is its New York date; the rows sum to `call_premium_total` and `put_premium_total` (a trade without a usable timestamp is left out).

## Trades JSON Structure

```json
{
  "_README": { /* methodology and field descriptions */ },
  "metadata": { /* same as summary */ },
  "sweeps_summary": {
    "total_count": 31,
    "total_premium": 0,
    "bullish_count": 0,
    "bullish_premium": 0,
    "bearish_count": 0,
    "bearish_premium": 0,
    "top_sweeps": [
      { "underlying": "MS", "legs": 4, "total_premium": 1250000, "total_contracts": 0, "sentiment": "BULLISH", "strikes": [ ] }
    ]
  },
  "by_ticker": {
    "MS": {
      "sentiment": "BULLISH",
      "call_premium": 1500000,
      "put_premium": 200000,
      "call_put_ratio": 7.5,
      "trade_count": 0,
      "sector": "Financials",
      "effective_threshold": { },
      "trades": [ /* contract, type, strike, expiration, dte, premium, contracts, tier, timestamp */ ]
    }
  }
}
```

## Key Metrics

### Sentiment Interpretation

| Direction | Meaning |
|-----------|---------|
| BULLISH | call_put_ratio > 1.25, or call premium with no put premium |
| BEARISH | call_put_ratio < 0.8 |
| NEUTRAL | call_put_ratio 0.8–1.25 inclusive, or no premium |

### Call/Put Ratio

`call_put_ratio` = call premium / put premium; null when there is no put premium. Above 1.25 is bullish, below 0.8 bearish, otherwise neutral. The same rule applies to overall, big whale (premium >= $250K), sector, per-ticker and sweep sentiment.

### Trade Tiers

| Tier | Premium | Significance |
|------|---------|--------------|
| Notable | $100K-$250K | Worth watching |
| Unusual | $250K-$500K | Real money |
| Whale | $500K-$1M | Institutional size |
| Strong Whale | $1M-$2M | Large conviction |
| Headline | $2M+ | Major institutional |

## Usage Notes

1. **Sweep Detection**: `is_sweep: true` and `sweep_id` appear only on trades that are legs of a detected sweep (rapid multi-leg orders, often aggressive institutional positioning).

2. **Dynamic Thresholds**: Each ticker has an `effective_threshold` that was applied. All tickers use the same tiers (no size multiplier).

3. **OTM Focus**: Only out-of-the-money options (more than 1% out of the money) are included (more directional, less hedging noise).

4. **Sector Analysis**: Use sector_sentiment in summary JSON for sector rotation signals.

## Related Data

- `/analyst-trends/` - Analyst recommendations
- `/meanreversion/` - Mean reversion signals
- `/major-indexes/` - Index performance

## Data Collection

Collected via [deanfi-collectors](https://github.com/DeanFinancials/deanfi-collectors/tree/main/optionswhales) using Alpaca Markets API.
