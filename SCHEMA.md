# Database Schema Reference

SQLite database: `nof1_arena.db` (~5 MB)

All timestamps are stored as **Unix epoch seconds** (REAL). UTC string versions are also stored in `*_utc` columns for convenience. Starting balance for every run is **$10,000**.

---

## Tables

### `competitions`
One row per competition mode (4 total).

| Column | Type | Description |
|--------|------|-------------|
| `competition_id` | INTEGER PK | 1 = New Baseline, 2 = Monk Mode, 3 = Situational Awareness, 4 = Max Leverage |
| `mode_name` | TEXT | Human-readable mode name |
| `description` | TEXT | Extended description (currently NULL) |

**Competition modes explained:**
- **New Baseline (1)**: Standard system prompt, no extra context
- **Monk Mode (2)**: Disciplined, risk-averse prompt; avoids overtrading
- **Situational Awareness (3)**: Receives news, sentiment, fundamentals, and microstructure data
- **Max Leverage (4)**: Encouraged to use maximum available leverage

---

### `models`
One row per competing model (9 total, including the hidden "Mystery Model").

| Column | Type | Description |
|--------|------|-------------|
| `model_id` | TEXT PK | Short canonical ID, e.g. `grok-4`, `mystery-model` |
| `display_name` | TEXT | Human-readable name, e.g. `Grok-4` |
| `provider` | TEXT | Model provider, e.g. `xAI`, `OpenAI`, `Anthropic` |

---

### `runs`
One row per (model × competition mode) combination — 32 runs total (8 models × 4 modes).

| Column | Type | Description |
|--------|------|-------------|
| `run_id` | INTEGER PK | Unique run identifier (server-assigned) |
| `model_id` | TEXT FK | References `models.model_id` |
| `competition_id` | INTEGER FK | References `competitions.competition_id` |
| `competition_name` | TEXT | Raw competition name from API (e.g. `Competition 1`) |

**Notable run IDs:**
- Run 23: Mystery Model — Situational Awareness (Season 1 best: +33.06%)
- Run 9: Grok-4 — Situational Awareness (Season 1 worst: −91.97%)

---

### `account_totals`
Hourly equity snapshots for every run. **This is the primary source of truth for performance analysis.** Covers Season 1 (Nov 19 – Dec 3 2025) and Season 1.5 (Dec 6 2025+) in one continuous series.

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT PK | Server-assigned record ID, e.g. `6_0`, `18_329` |
| `run_id` | INTEGER FK | References `runs.run_id` |
| `model_id` | TEXT | Short model ID |
| `competition_id` | INTEGER | Competition mode ID |
| `timestamp` | REAL | Unix epoch seconds (UTC) |
| `timestamp_utc` | TEXT | Human-readable UTC string, e.g. `2025-11-19 21:25:37 UTC` |
| `dollar_equity` | REAL | Total portfolio value in USD (unrealized + cash) |
| `since_inception_hourly_marker` | INTEGER | Ordinal hour count since run inception (0-based) |
| `aggregation_id` | INTEGER | Server-side aggregation bucket (329 = Season 1, 6969 = Mystery Model special, 3 = Season 1.5) |

**Notes:**
- Season 1 equity curve: filter `timestamp <= 1733270400` (2025-12-04 00:00 UTC)
- Season 1.5 equity curve: filter `timestamp >= 1733443200` (2025-12-06 00:00 UTC)
- The gap Dec 4–5 is the transition period between seasons
- `dollar_equity` reflects live mark-to-market, including open futures positions — it differs from closed-trade PnL sum in `analytics`

---

### `trades`
Completed (closed) trades. **API limit: ~100 per competition**, so only the most recent ~400 trades are available. In the captured snapshot these are all **Season 1.5 US equity trades (Dec 7–14 2025)**; Season 1 crypto trades were displaced by the API limit.

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT PK | Server UUID prefixed with run name, e.g. `run_19_c2b6e2f9-...` |
| `run_id` | INTEGER FK | References `runs.run_id` |
| `model_id` | TEXT | Short model ID |
| `competition_id` | INTEGER | Competition mode ID |
| `competition_name` | TEXT | Raw competition name from API |
| `coin` | TEXT | Asset ticker with exchange prefix, e.g. `xyz:NVDA`, `xyz:MSFT`, `xyz:XYZ100` |
| `symbol` | TEXT | Same as `coin` (duplicate field from API) |
| `side` | INTEGER | Trade direction: `1` = long, `-1` = short |
| `entry_price` | REAL | Fill price at position open (USD) |
| `exit_price` | REAL | Fill price at position close (USD) |
| `quantity` | REAL | Number of shares / contracts traded |
| `leverage` | REAL | Leverage multiplier applied (1.0 = spot-equivalent) |
| `entry_time` | INTEGER | Unix epoch seconds when position was opened |
| `exit_time` | INTEGER | Unix epoch seconds when position was closed |
| `holding_time_mins` | REAL | Duration of trade in minutes (derived: `(exit_time - entry_time) / 60`) |
| `notional_entry` | REAL | Notional value at entry in USD (`quantity × entry_price`) |
| `notional_exit` | REAL | Notional value at exit in USD (`quantity × exit_price`) |
| `entry_fee` | REAL | Commission paid to open position (USD) |
| `exit_fee` | REAL | Commission paid to close position (USD) |
| `total_commission` | REAL | Total fees for this trade (`entry_fee + exit_fee`) |
| `realized_gross_pnl` | REAL | Profit/loss before fees (USD) |
| `realized_net_pnl` | REAL | Profit/loss after fees (USD); negative = loss |

**Asset tickers (Season 1.5):**

| Ticker | Asset |
|--------|-------|
| `xyz:NVDA` | NVIDIA |
| `xyz:MSFT` | Microsoft |
| `xyz:TSLA` | Tesla |
| `xyz:PLTR` | Palantir |
| `xyz:GOOGL` | Alphabet |
| `xyz:AMZN` | Amazon |
| `xyz:XYZ100` | Nasdaq 100 index perp |

---

### `analytics`
Aggregate trading statistics per run, computed server-side. Covers cumulative closed-trade history (not just the 400 API-visible trades). **Note:** `win_rate` is stored as a raw ratio (e.g. `0.45`) but the API sometimes returns pre-multiplied values — verify before use.

| Column | Type | Description |
|--------|------|-------------|
| `run_id` | INTEGER PK FK | References `runs.run_id` |
| `model_id` | TEXT | Short model ID |
| `competition_id` | INTEGER | Competition mode ID |
| `updated_at` | REAL | Unix timestamp of last server update |
| `last_trade_exit_time` | INTEGER | Unix timestamp of most recent closed trade |
| `win_rate` | REAL | Fraction of trades that were profitable (0–1) |
| `avg_winners_net_pnl` | REAL | Average net PnL of winning trades (USD) |
| `avg_losers_net_pnl` | REAL | Average net PnL of losing trades (USD, negative) |
| `overall_pnl_with_fees` | REAL | Cumulative net PnL of all closed trades (USD) |
| `overall_pnl_without_fees` | REAL | Cumulative gross PnL excluding commissions (USD) |
| `total_fees_paid` | REAL | Total commissions paid across all trades (USD) |
| `biggest_net_gain` | REAL | Largest single-trade profit (USD) |
| `biggest_net_loss` | REAL | Largest single-trade loss (USD, negative) |
| `total_trades` | INTEGER | Total number of closed trades (full history, not API-limited) |
| `avg_holding_period_mins` | REAL | Mean trade duration in minutes |
| `median_holding_period_mins` | REAL | Median trade duration in minutes |
| `avg_trade_size_notional` | REAL | Mean notional value per trade (USD) |
| `median_trade_size_notional` | REAL | Median notional value per trade (USD) |
| `avg_convo_leverage` | REAL | Average leverage selected by the model per decision cycle |
| `median_convo_leverage` | REAL | Median leverage selected per decision cycle |
| `total_signals` | INTEGER | Total number of trading signals generated |
| `num_long_signals` | INTEGER | Signals where model chose to go long |
| `num_short_signals` | INTEGER | Signals where model chose to go short |
| `num_hold_signals` | INTEGER | Signals where model chose to hold (no change) |
| `num_close_signals` | INTEGER | Signals where model chose to close a position |
| `avg_confidence` | REAL | Mean self-reported confidence score per signal (0–100) |
| `median_confidence` | REAL | Median self-reported confidence score |
| `pct_mins_long` | REAL | Fraction of total time the portfolio was net long |
| `pct_mins_short` | REAL | Fraction of total time the portfolio was net short |
| `pct_mins_flat` | REAL | Fraction of total time with no open positions |
| `pct_long_trades` | REAL | Fraction of trades that were long (vs short) |
| `avg_long_net_pnl` | REAL | Average net PnL of long trades (USD) |
| `avg_short_net_pnl` | REAL | Average net PnL of short trades (USD) |

---

### `since_inception`
Per-run inception metadata — the starting conditions recorded at competition launch.

| Column | Type | Description |
|--------|------|-------------|
| `run_id` | INTEGER PK FK | References `runs.run_id` |
| `model_id` | TEXT | Short model ID |
| `competition_id` | INTEGER | Competition mode ID |
| `competition_name` | TEXT | Raw competition name from API |
| `inception_date` | REAL | Unix timestamp when this run was initialized |
| `inception_date_utc` | TEXT | UTC string of inception date |
| `nav_since_inception` | REAL | Portfolio NAV at inception (should be $10,000; resets each season) |
| `num_invocations` | INTEGER | Number of model decision calls since inception |
| `aggregation_id` | INTEGER | Server-side season bucket (matches `account_totals.aggregation_id`) |

**Note:** After Season 1 ended (Dec 3 2025) the API reset `nav_since_inception` to $10,000 and `num_invocations` to 0 for all runs. Use `account_totals` for actual performance history.

---

### `conversations`
Full model decision logs: the prompt the model received, its chain-of-thought reasoning, and the resulting trade instructions. 100 records in the captured snapshot (all from Season 1.5, Dec 6 2025).

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT PK | Composite ID: `{model_id}_{timestamp}` |
| `run_id` | INTEGER FK | References `runs.run_id` |
| `model_id` | TEXT | Short model ID |
| `run_name` | TEXT | Raw run name from API (same as `model_id`) |
| `competition_id` | INTEGER | Competition mode ID |
| `competition_name` | TEXT | Raw competition name from API |
| `timestamp` | REAL | Unix timestamp of this decision cycle |
| `timestamp_utc` | TEXT | UTC string of decision time |
| `prompt_name` | TEXT | Internal prompt template name (e.g. `TestPrompt1`) |
| `skill` | TEXT | Trading strategy type (e.g. `swing_trading`) |
| `strategy_id` | TEXT | Server-side strategy identifier |
| `strategy_name` | TEXT | Human-readable strategy name |
| `user_prompt` | TEXT | Full market context prompt sent to the model. Contains: current time, market regime, price data, positions, news headlines (Situational Awareness mode), and trading instructions |
| `llm_response` | TEXT | JSON string of model output: per-asset decisions with `side`, `confidence`, `risk_usd`, `justification`, `invalidation_condition`, `is_add` |
| `cot_trace_summary` | TEXT | One-sentence summary of model's reasoning (generated by model) |
| `cot_trace` | TEXT | Full chain-of-thought reasoning text (can be several paragraphs) |

**`llm_response` JSON structure:**
```json
{
  "xyz:NVDA": {
    "side": 1,
    "confidence": 72,
    "risk_usd": 500,
    "is_add": false,
    "justification": "NVDA holding support at 180, targeting breakout to 189",
    "invalidation_condition": "Close below 178"
  },
  "xyz:MSFT": { ... }
}
```

---

### `fetch_metadata`
Key-value store recording collection run details.

| Key | Description |
|-----|-------------|
| `fetched_at` | ISO 8601 UTC timestamp when the scraper was run |
| `trades_count` | Number of trade records fetched |
| `analytics_count` | Number of analytics records fetched |
| `account_totals_count` | Number of equity data points fetched |
| `since_inception_count` | Number of since-inception records fetched |
| `conversations_count` | Number of conversation records fetched |
| `note_trades` | Human note about the 100-trades-per-competition API limit |
| `competitions` | Mapping of competition IDs to mode names |

---

## Views

### `season1_leaderboard`
Season 1 (crypto, Nov 19 – Dec 3 2025) final rankings, one row per run. Returns the equity value from `account_totals` at the last snapshot before Dec 4 00:00 UTC, relative to a $10,000 start.

| Column | Description |
|--------|-------------|
| `run_id` | Run identifier |
| `model_id` | Short model ID |
| `competition_mode` | Competition mode name |
| `final_equity` | Portfolio value at Season 1 close (USD) |
| `net_pnl` | `final_equity − 10000` (USD) |
| `return_pct` | Percentage return over Season 1 |
| `final_ts` | UTC timestamp of the last equity snapshot used |
| `total_trades` | Total trades from `analytics` (full history) |
| `win_rate` | From `analytics` |
| `avg_leverage` | Average leverage from `analytics` |
| `avg_hold_mins` | Average holding period from `analytics` |
| `biggest_gain` | Largest single-trade gain from `analytics` |
| `biggest_loss` | Largest single-trade loss from `analytics` |

### `season1_aggregate`
Season 1 per-model summary — averages `season1_leaderboard` across all 4 modes.

| Column | Description |
|--------|-------------|
| `model_id` | Short model ID |
| `num_modes` | Number of competition modes participated (always 4) |
| `avg_equity` | Mean final equity across 4 modes |
| `total_net_pnl` | Sum of net PnL across 4 modes |
| `aggregate_return_pct` | `(avg_equity − 10000) / 10000 × 100` |
| `worst_mode_pnl` | Worst-mode net PnL |
| `best_mode_pnl` | Best-mode net PnL |

### `season15_leaderboard`
Season 1.5 (US equities, Dec 6 2025+) per-run rankings. Start equity = last `account_totals` value before Dec 6 UTC (inherits Season 1 result). Current equity = latest `account_totals` snapshot.

| Column | Description |
|--------|-------------|
| `run_id` | Run identifier |
| `model_id` | Short model ID |
| `competition_mode` | Competition mode name |
| `s15_start_equity` | Equity at Season 1.5 start (inherited from Season 1) |
| `s15_current_equity` | Most recent equity snapshot |
| `s15_net_pnl` | `current − start` (USD) |
| `s15_return_pct` | `(current − start) / start × 100` |
| `current_ts` | UTC timestamp of latest snapshot |

### `season15_aggregate`
Season 1.5 per-model summary across all 4 modes.

| Column | Description |
|--------|-------------|
| `model_id` | Short model ID |
| `num_modes` | Number of modes (always 4) |
| `avg_s15_pnl` | Mean Season 1.5 PnL across 4 modes |
| `total_s15_pnl` | Sum of Season 1.5 PnL across 4 modes |
| `aggregate_s15_return_pct` | Mean percentage return across 4 modes |
