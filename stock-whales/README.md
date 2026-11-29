# Stock Whales Data

Large stock trade ("whale trade") data for S&P 500 constituents with focus on dark pool (institutional) activity.

## Overview

This directory contains whale trade data collected by the `stockwhales` collector from `deanfi-collectors` (methodology: [`stockwhales/README.md`](https://github.com/DeanFinancials/deanfi-collectors/tree/main/stockwhales)). Data is updated hourly at :20, 8:20am–5:20pm EST / 9:20am–6:20pm EDT on weekdays, plus evening runs (two on NYSE trading days; see Update Schedule).

## Data Files

### `stock_whale_summary.json`

High-level aggregates and sentiment analysis including:

- **Overall Sentiment**: Net buying vs selling across all whale trades
- **Dark Pool Sentiment**: Institutional-specific sentiment (Exchange D trades)
- **Sector Sentiment**: Aggregated by GICS sector
- **Top Bullish/Bearish Trades**: Largest BUY/SELL trades by ticker
- **Exchange Breakdown**: Volume by exchange (dark pool vs lit)
- **Tier Breakdown**: Counts by trade size tier

### `stock_whale_trades.json`

Per-ticker whale trade details including:

- Sentiment analysis per ticker
- Dark pool trade counts and values
- Individual trade records with:
  - Timestamp, price, shares, value
  - Exchange and dark pool indicator
  - Inferred direction and confidence
  - Size tier classification

### `sessions/`

The collector's per-session store, `sessions/YYYY-MM-DD.json`, one file per NYSE session (the last 10 are kept, up to 25 trades per ticker each). The collector reads it back to build the 5-session view; consumers should use the two files above.

## Key Concepts

### Dark Pool Trades

Dark pool trades (Exchange D = FINRA ADF) are off-exchange transactions typically executed by institutional investors. High dark pool activity indicates significant institutional positioning.

| Exchange | Description |
|----------|-------------|
| D | Dark Pool (FINRA ADF) - **Institutional** |
| N | NYSE |
| Q | NASDAQ |
| P | NYSE Arca |
| V | IEX |
| ... | Other lit exchanges |

### Direction Inference

Trade direction is inferred using the Lee-Ready algorithm:

- **BUY (95% confidence)**: Trade at/above ask price
- **SELL (95% confidence)**: Trade at/below bid price
- **BUY/SELL (50–95% confidence)**: Trade inside the spread, nearer the ask or bid; confidence scales with distance from the midpoint
- **NEUTRAL (50%)**: Trade at midpoint
- **UNKNOWN (0%)**: Not yet classified or no valid quote; counted as NEUTRAL. `direction_basis` says why

### High Confidence Trades

Trades with ≥80% direction confidence are considered "high confidence" and tracked separately for more reliable sentiment signals.

### Size Tiers

| Tier | Value Range | Description |
|------|-------------|-------------|
| Notable | $1M - $2.5M | Notable institutional activity |
| Large | $2.5M - $5M | Large block trade |
| Whale | $5M - $10M | Whale-sized institutional trade |
| Mega Whale | $10M+ | Major institutional positioning |

## Collection Parameters

- **Lookback**: 5 NYSE sessions, each the 4:00am–8:00pm ET extended-hours day
- **Minimum Threshold**: $1,000,000 trade value (share counts are not used); auction, average-price and other non-ordinary prints are excluded (`metadata.excluded_trade_conditions`)
- **Dynamic Scaling**: Thresholds increase until ≤10 trades per ticker; if even the top tier leaves more, up to the 20 largest are kept
- **Max per Ticker**: 20 trades

## Update Schedule

| Time | Description |
|------|-------------|
| Hourly at :20, 8:20am–5:20pm EST / 9:20am–6:20pm EDT, weekdays | Session reads during the day |
| ~8:20pm ET on NYSE trading days (Worker dispatch), and Mon–Fri at 8:30pm EST / 9:30pm EDT (cron) | Evening runs that read the rest of the extended-hours session; a run cut by its scan budget publishes partial progress (`metadata.sessions`) |

## Schema Reference

### Summary JSON Structure

```json
{
  "_README": { /* Field documentation */ },
  "metadata": {
    "collection_timestamp": "ISO timestamp",
    "lookback_start": "ISO date",
    "lookback_end": "ISO date",
    "trading_days": 5,
    "sessions": [ { "date": "ISO date", "complete": true, "in_view": true, "tickers_read": 500 } ],
    "tickers_scanned": 500,
    "tickers_skipped": 0,
    "tickers_rejected": 0,
    "tickers_cut_by_budget": 0,
    "total_whale_trades": 2608,
    "direction_pending": 0,
    "direction_unknown": { "closing_price": 0, "late_report": 0, "no_quote": 0 },
    "minimum_value_threshold": 1000000,
    "excluded_trade_conditions": [ "4", "5", "..." ]
  },
  "overall_sentiment": {
    "direction": "BULLISH|BEARISH|NEUTRAL",
    "high_confidence_direction": "...",
    "buy_value": 0,
    "sell_value": 0,
    "net_value": 0,
    "buy_sell_ratio": 1.5
  },
  "dark_pool_sentiment": {
    "direction": "...",
    "trade_count": 0,
    "total_value": 0,
    "pct_of_whale_volume": 50.0
  },
  "sector_sentiment": {
    "Information Technology": { /* sentiment stats */ },
    "Financials": { /* ... */ }
  }
}
```

Other top-level blocks: `lit_exchange_sentiment`, `top_bullish_trades`, `top_bearish_trades`, `tier_breakdown`, `exchange_breakdown` and `top_sectors`.

### Trades JSON Structure

```json
{
  "_README": { /* Field documentation */ },
  "metadata": { /* Same as summary */ },
  "by_ticker": {
    "AAPL": {
      "sentiment": "BULLISH",
      "high_confidence_sentiment": "BULLISH",
      "buy_value": 0,
      "sell_value": 0,
      "net_value": 0,
      "buy_sell_ratio": 0,
      "trade_count": 0,
      "dark_pool_count": 5,
      "dark_pool_value": 40000000,
      "dark_pool_pct": 0,
      "sector": "Information Technology",
      "effective_threshold": { "shares": 0, "value": 1000000 },
      "trades": [
        {
          "timestamp": "2026-11-25T19:33:45.222846103Z",
          "price": 175.50,
          "shares": 50000,
          "value": 8775000,
          "exchange": "D",
          "is_dark_pool": true,
          "direction": "BUY",
          "direction_confidence": 95,
          "direction_basis": "quote",
          "tier": "Whale"
        }
      ]
    }
  }
}
```

## Related Data

- `options-whales/`: Large options trades with sweep detection
- `analyst-trends/`: Analyst recommendations and revisions
- `major-indexes/`: Market indices
