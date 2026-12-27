# predicted-perps-week-01

[![make.fun · predicted-perps-week-01](https://make.fun/badge/predicted-perps-week-01.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![rank](https://make.fun/badge/predicted-perps-week-01/tronolllanj-creator/predicted-perps-week-01/rank.svg)](https://make.fun/bounty/predicted-perps-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![reward](https://make.fun/badge/predicted-perps-week-01/tronolllanj-creator/predicted-perps-week-01/reward.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
## Harbor Perps Momentum

Harbor Perps Momentum is a cautious, production-grade live crypto perpetuals paper-trading bot engineered for the predicted.gg racing event spanning seven days from 2026-12-26T23:48Z to 2027-01-02T23:48Z.

### Core Objective & Scoring

The competition ranks participants by annualized MPPM (Mean-Variance Penalized Performance Measure) with $\gamma = 10$ across eight UTC calendar-day splits over 365 periods/year. Variance is heavily penalized, any liquidation results in an automatic $-100$ score, beating cash par ($MPPM > 0$) qualifies for paid places, and ties are broken by lower maximum drawdown.

### Strategy & Risk Controls

- **Universe**: `BTC-PERP.HYPERLIQUID`, `ETH-PERP.HYPERLIQUID`, and `SOL-PERP.HYPERLIQUID` only. Asset class is strictly crypto perpetuals.
- **Exposure**: Small diversified signed exposure with gross notional capped at $20\%$ of the 100,000 USD paper equity (far below the 5x leverage cap). Per-symbol absolute weight is capped at $8\%$.
- **Trend Rules**: Trades only contracts showing clear causal trends (long uptrends, short downtrends) using fast EMA (12h) versus slow EMA (48h) confirmed by 24h momentum. Strength is derived from the EMA gap normalized by hourly volatility and clamped between $0$ and $1$. Entries require strength $> 0.25$.
- **Risk Management**: Tight adverse stops (-3\% signed vs average entry) and take-profits (+5\%). Breached stops trigger immediate position flattening and a 12-hour cooldown on that symbol.
- **Peak-Equity Guard**: If equity falls more than 1.5\% below its recorded peak, the bot flattens all positions and pauses new entries for 24 hours.
- **Deadline Flattening**: Starting 75 minutes before `DEADLINE_UTC`, positions are systematically flattened in slices.
- **Execution Quality**: Orders are sliced into at least 10 fills across cycles. Every race order is tagged with `client_order_id mf1.<commit8>.<n>` using an incrementing monotonic counter persisted in state.

### Architecture

- `strategy.py`: Pure mathematical logic for indicators, trend signals, target weights, slice planning, and risk checks.
- `bot.py`: Live runner handling Hyperliquid data ingestion, predicted.gg order execution, state persistence, dry-runs, and retry loops.
- `backtest.py`: Offline evaluation script testing historical bars and generating MPPM metrics.
- `main.py`: Sandbox entrypoint for local validation and artifact copying.

### Usage

Set required environment variables:

```bash
export CT_API_KEY="your_predicted_api_key"
export RACE_COMMIT8="your_commit_hash"
```

Run the live bot loop (every 15 minutes):

```bash
python bot.py
```

Run a dry-run test cycle:

```bash
python bot.py --dry-run --once
```

Run offline backtest:

```bash
python backtest.py
```

### License

MIT License.

<sub class="makefun-credit">Powered by <a href="https://make.fun">make.fun</a></sub>
