# Mean Reversion Indicators

**Statistical analysis of price deviations from moving averages and MA spread patterns**

This dataset provides comprehensive mean reversion metrics for major US market ETFs, enabling traders and analysts to identify overbought/oversold conditions and potential mean reversion opportunities using institutional-grade statistical measures.

## 📊 Overview

Mean reversion is a financial theory suggesting that asset prices and historical returns eventually revert to their long-term mean or average level. This dataset tracks two primary mean reversion strategies used by professional traders:

1. **Price vs Moving Average**: How far current price has deviated from key moving averages
2. **Moving Average Spreads**: How wide the gap between MA pairs has become

## 📁 Data Files

### Price vs Moving Average
- **`price_vs_ma_snapshot.json`** - Current price deviation from 20/50/200-day MAs
- **`price_vs_ma_historical.json`** - 504-day historical price vs MA metrics

### Moving Average Spreads  
- **`ma_spreads_snapshot.json`** - Current spreads between MA pairs
- **`ma_spreads_historical.json`** - 504-day historical MA spread metrics

## 🎯 ETFs Tracked

| Symbol | ETF Name | Tracks Index | Market Segment |
|--------|----------|--------------|----------------|
| **SPY** | SPDR S&P 500 ETF Trust | S&P 500 | Large-cap benchmark |
| **QQQ** | Invesco QQQ Trust | Nasdaq-100 | Tech-heavy growth stocks |
| **IWM** | iShares Russell 2000 ETF | Russell 2000 | Small-cap benchmark |

## 📈 Moving Averages

All calculations use Simple Moving Averages (SMA):
- **20-day MA** - Short-term trend (~1 month)
- **50-day MA** - Intermediate trend (~2.5 months)
- **200-day MA** - Long-term trend (~1 year)

## 🧮 Metrics Explained

### Price vs MA Metrics

#### 1. Distance (Points)
```
Formula: current_price - ma_value
```
- **Positive** = Price above MA (bullish)
- **Negative** = Price below MA (bearish)
- **Large magnitude** = Extended from MA (potential reversion)

#### 2. Distance Percent
```
Formula: (current_price - ma_value) / ma_value × 100
```
- **>5%** = Significantly overbought
- **2% to 5%** = Moderately overbought
- **-2% to 2%** = Normal range
- **-5% to -2%** = Moderately oversold
- **<-5%** = Significantly oversold

#### 3. Z-Score (Statistical)
```
Formula: (current_price - ma) / std_dev(price - ma)
Lookback: 252 days (1 trading year)
```
- **>2** = Statistically overbought (>95th percentile) ⚠️ **Strong mean reversion signal**
- **1 to 2** = Moderately overbought
- **-1 to 1** = Normal statistical range
- **-2 to -1** = Moderately oversold
- **<-2** = Statistically oversold (<5th percentile) ⚠️ **Strong mean reversion signal**

### MA Spread Metrics

#### 1. Spread (Points)
```
Formula: ma_short - ma_long
```
- **Positive** = Bullish alignment (short MA above long MA)
- **Negative** = Bearish alignment (short MA below long MA)
- **Large magnitude** = Wide spread suggests potential snapback

#### 2. Spread Percent
```
Formula: (ma_short - ma_long) / ma_long × 100
```
Normalizes spread for comparison across different price levels and instruments.

#### 3. Spread Z-Score
```
Formula: (current_spread - mean_spread) / std_dev(spread)
Lookback: 252 days
```
- **>2** = Extremely wide spread - **Mean reversion likely** (spread will narrow)
- **1 to 2** = Moderately wide spread
- **-1 to 1** = Normal spread range
- **-2 to -1** = Moderately narrow spread
- **<-2** = Extremely narrow spread - Potential breakout or trend reversal

## 🎯 MA Pairs Analyzed

### 20-day vs 50-day (short_term_vs_intermediate)
- **Timeframe**: Swing trading (days to weeks)
- **Use**: Short-term entries/exits
- **Crossover**: Quick trend change signals

### 20-day vs 200-day (short_term_vs_long_term)  
- **Timeframe**: Trend validation (weeks to months)
- **Use**: Confirm major trend direction
- **Extreme spreads**: Strong overbought/oversold signals

### 50-day vs 200-day (intermediate_vs_long_term)
- **Timeframe**: Major trend changes (months to years)
- **Use**: Golden Cross / Death Cross signals
- **Golden Cross**: 50-day crosses above 200-day (bullish)
- **Death Cross**: 50-day crosses below 200-day (bearish)

## 📅 Data Specifications

- **Instruments**: ETFs (SPY, QQQ, IWM) tracking major US indices
- **Update Frequency**: Every 15 minutes on weekdays, 8:00am - 5:00pm ET, plus post-close runs (~5:05pm ET on NYSE trading days, and Mon–Fri at 4:20pm EST / 5:20pm EDT by cron)
- **Historical Period**: 504 trading days (~2 years of clean data)
- **Fetch Period**: 956 trading days (includes 452-day warmup for calculations)
- **Z-Score Lookback**: 252 trading days (1 year)
- **Data Source**: Yahoo Finance (yfinance)
- **Calculation Method**: Simple Moving Averages (SMA)
- **Price Data**: Adjusted closing prices

## 🔧 Data Quality

All calculations require minimum data points:
- **20-day MA**: 20 days minimum
- **50-day MA**: 50 days minimum
- **200-day MA**: 200 days minimum (warmup begins here)
- **Z-Scores**: 252 days minimum after MA stabilization

**Warmup Period**: The system fetches 956 days of data but outputs only the most recent 504 days: the first 200 days stabilize the 200-day MA and the next 252 build z-score history, so every output row has complete z-scores with no nulls.

## 📖 Example Usage

### Identifying Overbought Conditions
```javascript
// Price vs MA approach
const spy = price_vs_ma.indices.SPY;
if (spy.metrics_by_ma.ma_50.zscore > 2) {
  console.log(`${spy.tracks_index} (${spy.symbol}) is statistically overbought vs 50-day MA`);
  console.log("Mean reversion likely - consider profit taking or shorts");
}

// MA spread approach  
if (ma_spreads.indices.SPY.ma_pairs.short_term_vs_intermediate.zscore > 2) {
  console.log("20/50-day MA spread extremely wide");
  console.log("Expect spread to narrow (potential pullback)");
}
```

### Detecting Golden Cross
```javascript
const spy = ma_spreads.indices.SPY;
const spread_50_200 = spy.ma_pairs.intermediate_vs_long_term;

if (spread_50_200.spread > 0 && spread_50_200.alignment === 'bullish') {
  console.log(`Golden Cross detected for ${spy.tracks_index} (${spy.symbol})!`);
  console.log("50-day above 200-day - Long-term bullish signal");
}
```

## 🔗 Related Datasets

- **major-indexes/** - Base price data and technical indicators
- **advance-decline/** - Market breadth indicators
- **implied-volatility/** - Volatility metrics (VIX)

---

**Questions or Issues?** See the main [deanfi-data README](../README.md) or visit [DeanFinancials.com](https://deanfinancials.com)
