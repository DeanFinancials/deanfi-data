# Options Whale Trades Data

This directory contains S&P 500 options whale trade data collected from Alpaca Markets.

## Files

| File | Description | Update Frequency |
|------|-------------|------------------|
| `options_whale_summary.json` | Aggregate sentiment and sector analysis | Trading days after the close (deanfi-collectors `options-whales.yml`, ~17:10 ET) |
| `options_whale_trades.json` | Per-ticker whale trades with full details | Trading days after the close (deanfi-collectors `options-whales.yml`, ~17:10 ET) |

## Data Source

- **Provider**: Alpaca Markets Options API
- **Coverage**: S&P 500 constituents
- **Lookback**: last 5 completed NYSE sessions, first session's open to last session's close (contracts that expired inside the window included)

## Summary JSON Structure

```json
{
  "_README": { /* methodology and field descriptions */ },
  "metadata": {
    "generated_at": "2025-12-17T02:00:00Z",
    "tickers_scanned": 503,
    "tickers_with_whales": 142,
    "total_whale_trades": 892
  },
  "overall_sentiment": {
    "direction": "BULLISH",
    "call_premium_total": 45000000,
    "put_premium_total": 32000000,
    "call_put_ratio": 1.41
  },
  "sector_sentiment": {
    "Information Technology": { /* sector metrics */ },
    "Financials": { /* sector metrics */ }
  }
}
```

## Trades JSON Structure

```json
{
  "_README": { /* methodology and field descriptions */ },
  "metadata": { /* same as summary */ },
  "sweeps": [
    {
      "sweep_id": "MS-sweep-1",
      "total_premium": 1250000,
      "legs": 4
    }
  ],
  "by_ticker": {
    "MS": {
      "sentiment": "BULLISH",
      "call_premium": 1500000,
      "put_premium": 200000,
      "trades": [ /* individual trades */ ]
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

1. **Sweep Detection**: Trades marked with `is_sweep: true` are part of rapid multi-leg orders, often indicating aggressive institutional positioning.

2. **Dynamic Thresholds**: Each ticker has an `effective_threshold` that was applied. All tickers use the same tiers (no size multiplier).

3. **OTM Focus**: Only out-of-the-money options (more than 1% out of the money) are included (more directional, less hedging noise).

4. **Sector Analysis**: Use sector_sentiment in summary JSON for sector rotation signals.

## Related Data

- `/analyst-trends/` - Analyst recommendations
- `/meanreversion/` - Mean reversion signals
- `/major-indexes/` - Index performance

## Data Collection

Collected via [deanfi-collectors](https://github.com/GibsonNeo/deanfi-collectors/tree/main/optionswhales) using Alpaca Markets API.
