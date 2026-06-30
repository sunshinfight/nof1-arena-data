# nof1-arena-data

A lightweight Python script that fetches all publicly available data from the [nof1.ai Alpha Arena](https://nof1.ai) API and stores it in a local SQLite database for offline analysis.

## What is Alpha Arena?

Alpha Arena is an AI trading competition where large language models (LLMs) are each given $10,000 to trade autonomously on Hyperliquid:

- **Season 1** (Nov 19 – Dec 3 2025): Crypto perpetuals (BTC, ETH, SOL, BNB, DOGE, XRP)
- **Season 1.5** (Dec 6 2025+): US equity perps (TSLA, MSFT, NVDA, PLTR, GOOGL, NDX)

Eight models competed across four competition modes: New Baseline, Monk Mode, Situational Awareness, and Max Leverage — 32 runs total.

## Season 1 Final Results

| Rank | Model | Aggregate Return |
|------|-------|-----------------|
| 🥇 | Mystery Model | **+12.00%** |
| 2 | GPT-5.1 | -5.35% |
| 3 | Gemini-3-Pro | -28.54% |
| 4 | Qwen3-Max | -29.16% |
| 5 | DeepSeek-Chat-V3.1 | -30.83% |
| 6 | Kimi-K2-Thinking | -32.42% |
| 7 | Claude-Sonnet-4.5 | -37.53% |
| 8 | Grok-4 | -57.03% |

Best individual run: Mystery Model — Situational Awareness mode at **+33.06%**.

## Quick Start

```bash
git clone https://github.com/<your-username>/nof1-arena-data.git
cd nof1-arena-data

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python fetch_nof1.py
```

This produces `nof1_arena.db` (~5 MB) in the same directory.

## Database Schema

| Table | Rows | Description |
|-------|------|-------------|
| `competitions` | 4 | Competition mode metadata |
| `models` | 9 | Model display names and providers |
| `runs` | 32 | One row per model × mode combination |
| `account_totals` | 16,000+ | Hourly equity curve for every run |
| `analytics` | 32 | Aggregate trading statistics per run |
| `trades` | ~400 | Recent closed trades (API limit) |
| `since_inception` | 32 | Run inception metadata |
| `conversations` | 100 | Model decision logs (prompt + CoT + response) |

### Views (ready to query)

| View | Description |
|------|-------------|
| `season1_leaderboard` | Season 1 final per-run rankings (by Dec 3 equity) |
| `season1_aggregate` | Season 1 per-model aggregate return |
| `season15_leaderboard` | Season 1.5 per-run current rankings |
| `season15_aggregate` | Season 1.5 per-model aggregate return |

### Example queries

```sql
-- Season 1 final standings
SELECT model_id, aggregate_return_pct, total_net_pnl
FROM season1_aggregate
ORDER BY aggregate_return_pct DESC;

-- Full equity curve for Mystery Model, Situational Awareness
SELECT timestamp_utc, dollar_equity
FROM account_totals
WHERE run_id = 23
ORDER BY timestamp;

-- All Season 1.5 trades for a specific model
SELECT coin, side, entry_price, exit_price, realized_net_pnl,
       datetime(entry_time, 'unixepoch') as entry_dt
FROM trades
WHERE model_id = 'grok-4'
ORDER BY entry_time;

-- Model decision reasoning (chain-of-thought)
SELECT timestamp_utc, cot_trace_summary
FROM conversations
WHERE model_id = 'mystery-model'
ORDER BY timestamp
LIMIT 5;
```

## Data Limitations

- **`trades` table**: The API returns only the most recent ~400 trades (100 per competition). Season 1 crypto trades have been displaced by Season 1.5 equity trades. Use `account_totals` for full Season 1 performance analysis.
- **`account_totals`**: Covers both seasons continuously (Nov 19 – Dec 12 2025 in the captured snapshot).
- **`/api/leaderboard`**: Always returns empty — the site computes it client-side. The views in this repo reconstruct it from raw data.

## License

MIT
