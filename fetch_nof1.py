"""
nof1.ai Alpha Arena Data Collector
Fetches all available data from the nof1.ai public API and stores it in SQLite.

Endpoints covered:
  /api/trades              - Completed trades (API limit: ~100 per competition)
  /api/analytics           - Per-run trading statistics
  /api/account-totals      - Hourly equity curve for every run
  /api/since-inception-values - Run inception metadata
  /api/conversations       - Model decision logs (prompt + CoT + response)
  /api/crypto-prices       - Current asset prices

Database views created:
  season1_leaderboard   - Season 1 (crypto) final rankings by Dec 3 equity
  season1_aggregate     - Season 1 per-model aggregate return
  season15_leaderboard  - Season 1.5 (equities) rankings by latest equity
  season15_aggregate    - Season 1.5 per-model aggregate return

Usage:
  pip install requests
  python fetch_nof1.py
"""

import sqlite3
import requests
import json
import time
import os
from datetime import datetime

BASE_URL = "https://nof1.ai"
DB_PATH = os.path.join(os.path.dirname(__file__), "nof1_arena.db")

COMPETITION_MODES = {
    1: "New Baseline",
    2: "Monk Mode",
    3: "Situational Awareness",
    4: "Max Leverage",
}

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://nof1.ai/leaderboard",
    "Accept": "application/json",
})


# ─────────────────────────────────────────
# 数据获取
# ─────────────────────────────────────────

def fetch(path, params=None, retries=3):
    url = BASE_URL + path
    for attempt in range(retries):
        try:
            r = SESSION.get(url, params=params, timeout=30)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            if attempt == retries - 1:
                raise
            print(f"  [重试 {attempt+1}] {path}: {e}")
            time.sleep(2 ** attempt)


def fetch_all():
    print("📡 正在从 nof1.ai 获取全部数据...")

    print("  → /api/trades")
    trades_data = fetch("/api/trades")

    print("  → /api/analytics")
    analytics_data = fetch("/api/analytics")

    print("  → /api/account-totals")
    acct_data = fetch("/api/account-totals")

    print("  → /api/since-inception-values")
    since_data = fetch("/api/since-inception-values")

    print("  → /api/conversations")
    conv_data = fetch("/api/conversations")

    print("  → /api/crypto-prices")
    prices_data = fetch("/api/crypto-prices")

    return {
        "trades": trades_data.get("trades", []),
        "analytics": analytics_data.get("analytics", []),
        "account_totals": acct_data.get("accountTotals", []),
        "since_inception": since_data.get("sinceInceptionValues", []),
        "conversations": conv_data.get("conversations", []),
        "crypto_prices": prices_data,
        "fetched_at": datetime.utcnow().isoformat(),
    }


# ─────────────────────────────────────────
# 数据库创建
# ─────────────────────────────────────────

SCHEMA = """
-- 竞赛模式元数据
CREATE TABLE IF NOT EXISTS competitions (
    competition_id   INTEGER PRIMARY KEY,
    mode_name        TEXT NOT NULL,
    description      TEXT
);

-- 模型元数据
CREATE TABLE IF NOT EXISTS models (
    model_id         TEXT PRIMARY KEY,
    display_name     TEXT,
    provider         TEXT
);

-- run = 模型 × 竞赛模式 的一次完整参赛记录
CREATE TABLE IF NOT EXISTS runs (
    run_id           INTEGER PRIMARY KEY,
    model_id         TEXT NOT NULL,
    competition_id   INTEGER NOT NULL,
    competition_name TEXT,
    FOREIGN KEY (model_id)       REFERENCES models(model_id),
    FOREIGN KEY (competition_id) REFERENCES competitions(competition_id)
);

-- 完成的交易记录（API 限制：每竞赛最近 100 笔）
CREATE TABLE IF NOT EXISTS trades (
    id                    TEXT PRIMARY KEY,
    run_id                INTEGER NOT NULL,
    model_id              TEXT NOT NULL,
    competition_id        INTEGER NOT NULL,
    competition_name      TEXT,
    coin                  TEXT,
    symbol                TEXT,
    side                  INTEGER,          -- 1=做多, -1=做空
    entry_price           REAL,
    exit_price            REAL,
    quantity              REAL,
    leverage              REAL,
    entry_time            INTEGER,
    exit_time             INTEGER,
    holding_time_mins     REAL,
    notional_entry        REAL,
    notional_exit         REAL,
    entry_fee             REAL,
    exit_fee              REAL,
    total_commission      REAL,
    realized_gross_pnl    REAL,
    realized_net_pnl      REAL,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

-- 每小时净值曲线（完整数据，16000+ 条）
CREATE TABLE IF NOT EXISTS account_totals (
    id                             TEXT PRIMARY KEY,
    run_id                         INTEGER NOT NULL,
    model_id                       TEXT NOT NULL,
    competition_id                 INTEGER NOT NULL,
    timestamp                      REAL NOT NULL,
    timestamp_utc                  TEXT,
    dollar_equity                  REAL NOT NULL,
    since_inception_hourly_marker  INTEGER,
    aggregation_id                 INTEGER,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

-- 每个 run 的统计分析（完整32条）
CREATE TABLE IF NOT EXISTS analytics (
    run_id                        INTEGER PRIMARY KEY,
    model_id                      TEXT NOT NULL,
    competition_id                INTEGER NOT NULL,
    updated_at                    REAL,
    last_trade_exit_time          INTEGER,
    -- 盈亏概况
    win_rate                      REAL,
    avg_winners_net_pnl           REAL,
    avg_losers_net_pnl            REAL,
    overall_pnl_with_fees         REAL,
    overall_pnl_without_fees      REAL,
    total_fees_paid               REAL,
    biggest_net_gain              REAL,
    biggest_net_loss              REAL,
    -- 交易概况
    total_trades                  INTEGER,
    avg_holding_period_mins       REAL,
    median_holding_period_mins    REAL,
    avg_trade_size_notional       REAL,
    median_trade_size_notional    REAL,
    avg_convo_leverage            REAL,
    median_convo_leverage         REAL,
    -- 信号分析
    total_signals                 INTEGER,
    num_long_signals              INTEGER,
    num_short_signals             INTEGER,
    num_hold_signals              INTEGER,
    num_close_signals             INTEGER,
    avg_confidence                REAL,
    median_confidence             REAL,
    pct_mins_long                 REAL,
    pct_mins_short                REAL,
    pct_mins_flat                 REAL,
    -- 多空分布
    pct_long_trades               REAL,
    avg_long_net_pnl              REAL,
    avg_short_net_pnl             REAL,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

-- 每个 run 的起始状态
CREATE TABLE IF NOT EXISTS since_inception (
    run_id              INTEGER PRIMARY KEY,
    model_id            TEXT NOT NULL,
    competition_id      INTEGER NOT NULL,
    competition_name    TEXT,
    inception_date      REAL,
    inception_date_utc  TEXT,
    nav_since_inception REAL,
    num_invocations     INTEGER,
    aggregation_id      INTEGER,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

-- 模型决策对话（含完整 prompt、response、chain-of-thought）
CREATE TABLE IF NOT EXISTS conversations (
    id                TEXT PRIMARY KEY,
    run_id            INTEGER NOT NULL,
    model_id          TEXT NOT NULL,
    run_name          TEXT,
    competition_id    INTEGER NOT NULL,
    competition_name  TEXT,
    timestamp         REAL,
    timestamp_utc     TEXT,
    prompt_name       TEXT,
    skill             TEXT,
    strategy_id       TEXT,
    strategy_name     TEXT,
    user_prompt       TEXT,
    llm_response      TEXT,           -- JSON 字符串（含各资产操作指令）
    cot_trace_summary TEXT,           -- 模型决策摘要
    cot_trace         TEXT,           -- 完整思维链
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

-- 抓取元数据
CREATE TABLE IF NOT EXISTS fetch_metadata (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

# Season boundary timestamps (UTC)
# Season 1 (crypto):   Nov 19 – Dec 3  2025  → cutoff "2025-12-04"
# Season 1.5 (equities): Dec 6 2025+        → cutoff "2025-12-06"
SEASON1_END   = "2025-12-04"   # last second before Dec 4 00:00 UTC
SEASON15_START = "2025-12-06"  # first second of Dec 6 UTC

VIEWS = f"""
-- ═══════════════════════════════════════════════════════════
-- Season 1 (crypto, Nov 19 – Dec 3 2025) per-run leaderboard
-- Return is computed from account_totals equity at season end,
-- assuming a $10,000 starting balance for every run.
-- ═══════════════════════════════════════════════════════════
CREATE VIEW IF NOT EXISTS season1_leaderboard AS
WITH season1_final AS (
  SELECT at.run_id,
         at.dollar_equity                      AS final_equity,
         datetime(at.timestamp, "unixepoch")   AS final_ts
  FROM account_totals at
  WHERE at.timestamp = (
    SELECT MAX(at2.timestamp) FROM account_totals at2
    WHERE at2.run_id = at.run_id
      AND at2.timestamp <= strftime("%s", "{SEASON1_END}")
  )
)
SELECT
  r.run_id,
  r.model_id,
  c.mode_name                                                AS competition_mode,
  ROUND(sf.final_equity, 2)                                  AS final_equity,
  ROUND(sf.final_equity - 10000, 2)                          AS net_pnl,
  ROUND((sf.final_equity - 10000) / 10000.0 * 100, 2)        AS return_pct,
  sf.final_ts,
  a.total_trades,
  ROUND(a.win_rate, 4)                                       AS win_rate,
  ROUND(a.avg_convo_leverage, 2)                             AS avg_leverage,
  ROUND(a.avg_holding_period_mins, 1)                        AS avg_hold_mins,
  ROUND(a.biggest_net_gain, 2)                               AS biggest_gain,
  ROUND(a.biggest_net_loss, 2)                               AS biggest_loss
FROM runs r
JOIN competitions c  ON r.competition_id = c.competition_id
JOIN season1_final sf ON r.run_id = sf.run_id
LEFT JOIN analytics a ON r.run_id = a.run_id
ORDER BY return_pct DESC;

-- Season 1 per-model aggregate (average across all 4 competition modes)
CREATE VIEW IF NOT EXISTS season1_aggregate AS
WITH season1_final AS (
  SELECT at.run_id, at.dollar_equity AS final_equity
  FROM account_totals at
  WHERE at.timestamp = (
    SELECT MAX(at2.timestamp) FROM account_totals at2
    WHERE at2.run_id = at.run_id
      AND at2.timestamp <= strftime("%s", "{SEASON1_END}")
  )
)
SELECT
  r.model_id,
  COUNT(DISTINCT r.run_id)                                        AS num_modes,
  ROUND(AVG(sf.final_equity), 2)                                  AS avg_equity,
  ROUND(SUM(sf.final_equity - 10000), 2)                          AS total_net_pnl,
  ROUND((AVG(sf.final_equity) - 10000) / 10000.0 * 100, 2)        AS aggregate_return_pct,
  ROUND(MIN(sf.final_equity - 10000), 2)                          AS worst_mode_pnl,
  ROUND(MAX(sf.final_equity - 10000), 2)                          AS best_mode_pnl
FROM runs r
JOIN season1_final sf ON r.run_id = sf.run_id
GROUP BY r.model_id
ORDER BY aggregate_return_pct DESC;

-- ═══════════════════════════════════════════════════════════
-- Season 1.5 (US equities, Dec 6 2025+) per-run leaderboard
-- Start equity = last account_totals value before Dec 6 UTC
-- Current equity = most recent account_totals value
-- ═══════════════════════════════════════════════════════════
CREATE VIEW IF NOT EXISTS season15_leaderboard AS
WITH s15_start AS (
  SELECT at.run_id, at.dollar_equity AS start_equity
  FROM account_totals at
  WHERE at.timestamp = (
    SELECT MAX(at2.timestamp) FROM account_totals at2
    WHERE at2.run_id = at.run_id
      AND at2.timestamp <= strftime("%s", "{SEASON15_START}")
  )
),
s15_current AS (
  SELECT at.run_id,
         at.dollar_equity                     AS current_equity,
         datetime(at.timestamp, "unixepoch")  AS current_ts
  FROM account_totals at
  WHERE at.timestamp = (
    SELECT MAX(at2.timestamp) FROM account_totals at2
    WHERE at2.run_id = at.run_id
  )
)
SELECT
  r.run_id,
  r.model_id,
  c.mode_name                                                           AS competition_mode,
  ROUND(ss.start_equity, 2)                                             AS s15_start_equity,
  ROUND(sc.current_equity, 2)                                           AS s15_current_equity,
  ROUND(sc.current_equity - ss.start_equity, 2)                         AS s15_net_pnl,
  ROUND((sc.current_equity - ss.start_equity) / ss.start_equity * 100, 2) AS s15_return_pct,
  sc.current_ts
FROM runs r
JOIN competitions c  ON r.competition_id = c.competition_id
JOIN s15_start ss   ON r.run_id = ss.run_id
JOIN s15_current sc ON r.run_id = sc.run_id
ORDER BY s15_return_pct DESC;

-- Season 1.5 per-model aggregate
CREATE VIEW IF NOT EXISTS season15_aggregate AS
WITH s15_start AS (
  SELECT at.run_id, at.dollar_equity AS start_equity
  FROM account_totals at
  WHERE at.timestamp = (
    SELECT MAX(at2.timestamp) FROM account_totals at2
    WHERE at2.run_id = at.run_id
      AND at2.timestamp <= strftime("%s", "{SEASON15_START}")
  )
),
s15_current AS (
  SELECT at.run_id, at.dollar_equity AS current_equity
  FROM account_totals at
  WHERE at.timestamp = (
    SELECT MAX(at2.timestamp) FROM account_totals at2
    WHERE at2.run_id = at.run_id
  )
)
SELECT
  r.model_id,
  COUNT(DISTINCT r.run_id)                                                       AS num_modes,
  ROUND(AVG(sc.current_equity - ss.start_equity), 2)                             AS avg_s15_pnl,
  ROUND(SUM(sc.current_equity - ss.start_equity), 2)                             AS total_s15_pnl,
  ROUND(AVG((sc.current_equity - ss.start_equity) / ss.start_equity) * 100, 2)  AS aggregate_s15_return_pct
FROM runs r
JOIN s15_start ss   ON r.run_id = ss.run_id
JOIN s15_current sc ON r.run_id = sc.run_id
GROUP BY r.model_id
ORDER BY aggregate_s15_return_pct DESC;
"""


def create_db(conn):
    conn.executescript(SCHEMA)
    conn.executescript(VIEWS)
    conn.commit()
    print("✅ 数据库 schema 创建完成")


# ─────────────────────────────────────────
# 数据插入
# ─────────────────────────────────────────

def ts_to_utc(ts):
    if ts is None:
        return None
    try:
        return datetime.utcfromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return None


def insert_competitions(conn):
    rows = [(cid, name) for cid, name in COMPETITION_MODES.items()]
    conn.executemany(
        "INSERT OR REPLACE INTO competitions (competition_id, mode_name) VALUES (?,?)",
        rows,
    )


MODEL_DISPLAY = {
    # short IDs (used in trades / account_totals)
    "gpt-5.1":             ("GPT-5.1",            "OpenAI"),
    "kimi-k2-thinking":    ("Kimi-K2-Thinking",   "Moonshot AI"),
    "grok-4":              ("Grok-4",             "xAI"),
    "deepseek-chat-v3.1":  ("DeepSeek-Chat-V3.1", "DeepSeek"),
    "claude-sonnet-4-5":   ("Claude-Sonnet-4.5",  "Anthropic"),
    "qwen3-max":           ("Qwen3-Max",          "Alibaba"),
    "gemini-3-pro":        ("Gemini-3-Pro",       "Google"),
    "mystery-model":       ("Mystery Model",      "Unknown"),
    # full provider-prefixed IDs (used in analytics)
    "x-ai/grok-4":                   ("Grok-4",             "xAI"),
    "deepseek/deepseek-chat-v3.1":   ("DeepSeek-Chat-V3.1", "DeepSeek"),
    "qwen/qwen3-max":                ("Qwen3-Max",          "Alibaba"),
    "gemini-3-pro-preview":          ("Gemini-3-Pro",       "Google"),
    "typhoon":                       ("Typhoon",            "SCB 10X"),
}


def normalize_model_id(raw_id):
    """统一 model_id（去掉 provider 前缀）"""
    mapping = {
        "x-ai/grok-4":                 "grok-4",
        "deepseek/deepseek-chat-v3.1": "deepseek-chat-v3.1",
        "qwen/qwen3-max":              "qwen3-max",
        "gemini-3-pro-preview":        "gemini-3-pro",
    }
    return mapping.get(raw_id, raw_id)


def insert_models(conn, data):
    model_ids = set()
    for t in data["trades"]:
        model_ids.add(t.get("run_name", ""))
    for a in data["analytics"]:
        model_ids.add(normalize_model_id(a.get("model_id", "")))

    rows = []
    for mid in model_ids:
        if not mid:
            continue
        display, provider = MODEL_DISPLAY.get(mid, (mid, "Unknown"))
        rows.append((mid, display, provider))

    conn.executemany(
        "INSERT OR REPLACE INTO models (model_id, display_name, provider) VALUES (?,?,?)",
        rows,
    )


def insert_runs(conn, data):
    run_map = {}
    for t in data["trades"]:
        rid = t.get("run_id")
        if rid and rid not in run_map:
            run_map[rid] = {
                "run_id": rid,
                "model_id": t.get("run_name"),
                "competition_id": t.get("competition_id"),
                "competition_name": t.get("competition_name"),
            }
    for a in data["analytics"]:
        rid = a.get("run_id")
        if rid and rid not in run_map:
            run_map[rid] = {
                "run_id": rid,
                "model_id": normalize_model_id(a.get("model_id", "")),
                "competition_id": a.get("competition_id"),
                "competition_name": f"Competition {a.get('competition_id')}",
            }

    rows = [(v["run_id"], v["model_id"], v["competition_id"], v["competition_name"])
            for v in run_map.values()]
    conn.executemany(
        "INSERT OR REPLACE INTO runs (run_id, model_id, competition_id, competition_name) VALUES (?,?,?,?)",
        rows,
    )
    return run_map


def insert_trades(conn, trades):
    rows = []
    for t in trades:
        entry_t = t.get("entry_time")
        exit_t  = t.get("exit_time")
        hold_mins = None
        if entry_t and exit_t:
            hold_mins = (exit_t - entry_t) / 60.0

        rows.append((
            t.get("id"),
            t.get("run_id"),
            t.get("run_name"),
            t.get("competition_id"),
            t.get("competition_name"),
            t.get("coin"),
            t.get("symbol"),
            t.get("side"),
            t.get("entry_price"),
            t.get("exit_price"),
            t.get("quantity"),
            t.get("leverage"),
            entry_t,
            exit_t,
            hold_mins,
            t.get("entry_pnl"),          # 作为 notional_entry 的代理（实为入场费用基础）
            t.get("exit_pnl"),
            t.get("entry_fee"),
            t.get("exit_fee"),
            t.get("total_commission_dollars"),
            t.get("realized_gross_pnl"),
            t.get("realized_net_pnl"),
        ))

    conn.executemany("""
        INSERT OR REPLACE INTO trades
        (id, run_id, model_id, competition_id, competition_name,
         coin, symbol, side, entry_price, exit_price, quantity, leverage,
         entry_time, exit_time, holding_time_mins,
         notional_entry, notional_exit,
         entry_fee, exit_fee, total_commission,
         realized_gross_pnl, realized_net_pnl)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    print(f"  ✓ trades: {len(rows)} 条")


def insert_account_totals(conn, account_totals):
    rows = []
    for a in account_totals:
        ts = a.get("timestamp")
        rows.append((
            a.get("id"),
            a.get("run_id"),
            a.get("model_id"),
            a.get("competition_id"),
            ts,
            ts_to_utc(ts),
            a.get("dollar_equity"),
            a.get("since_inception_hourly_marker"),
            a.get("aggregation_id"),
        ))

    conn.executemany("""
        INSERT OR REPLACE INTO account_totals
        (id, run_id, model_id, competition_id,
         timestamp, timestamp_utc, dollar_equity,
         since_inception_hourly_marker, aggregation_id)
        VALUES (?,?,?,?,?,?,?,?,?)
    """, rows)
    print(f"  ✓ account_totals: {len(rows)} 条")


def insert_analytics(conn, analytics):
    rows = []
    for a in analytics:
        wl  = a.get("winners_losers_breakdown_table", {}) or {}
        ot  = a.get("overall_trades_overview_table", {}) or {}
        sig = a.get("signals_breakdown_table", {}) or {}
        fp  = a.get("fee_pnl_moves_breakdown_table", {}) or {}
        ls  = a.get("longs_shorts_breakdown_table", {}) or {}

        rows.append((
            a.get("run_id"),
            normalize_model_id(a.get("model_id", "")),
            a.get("competition_id"),
            a.get("updated_at"),
            a.get("last_trade_exit_time"),
            # 盈亏
            wl.get("win_rate"),
            wl.get("avg_winners_net_pnl"),
            wl.get("avg_losers_net_pnl"),
            fp.get("overall_pnl_with_fees"),
            fp.get("overall_pnl_without_fees"),
            fp.get("total_fees_paid"),
            fp.get("biggest_net_gain"),
            fp.get("biggest_net_loss"),
            # 交易
            ot.get("total_trades"),
            ot.get("avg_holding_period_mins"),
            ot.get("median_holding_period_mins"),
            ot.get("avg_size_of_trade_notional"),
            ot.get("median_size_of_trade_notional"),
            ot.get("avg_convo_leverage"),
            ot.get("median_convo_leverage"),
            # 信号
            sig.get("total_signals"),
            sig.get("num_long_signals"),
            sig.get("num_short_signals"),
            sig.get("num_hold_signals"),
            sig.get("num_close_signals"),
            sig.get("avg_confidence"),
            sig.get("median_confidence"),
            sig.get("pct_mins_long_combined"),
            sig.get("pct_mins_short_combined"),
            sig.get("pct_mins_flat_combined"),
            # 多空
            ls.get("long_short_trades_ratio"),
            ls.get("avg_long_net_pnl"),
            ls.get("avg_short_net_pnl"),
        ))

    conn.executemany("""
        INSERT OR REPLACE INTO analytics
        (run_id, model_id, competition_id, updated_at, last_trade_exit_time,
         win_rate, avg_winners_net_pnl, avg_losers_net_pnl,
         overall_pnl_with_fees, overall_pnl_without_fees, total_fees_paid,
         biggest_net_gain, biggest_net_loss,
         total_trades, avg_holding_period_mins, median_holding_period_mins,
         avg_trade_size_notional, median_trade_size_notional,
         avg_convo_leverage, median_convo_leverage,
         total_signals, num_long_signals, num_short_signals,
         num_hold_signals, num_close_signals,
         avg_confidence, median_confidence,
         pct_mins_long, pct_mins_short, pct_mins_flat,
         pct_long_trades, avg_long_net_pnl, avg_short_net_pnl)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    print(f"  ✓ analytics: {len(rows)} 条")


def insert_since_inception(conn, since_inception):
    rows = []
    for s in since_inception:
        ts = s.get("inception_date")
        rows.append((
            s.get("run_id"),
            normalize_model_id(s.get("model_id", "")),
            s.get("competition_id"),
            s.get("competition_name"),
            ts,
            ts_to_utc(ts),
            s.get("nav_since_inception"),
            s.get("num_invocations"),
            s.get("aggregation_id"),
        ))

    conn.executemany("""
        INSERT OR REPLACE INTO since_inception
        (run_id, model_id, competition_id, competition_name,
         inception_date, inception_date_utc,
         nav_since_inception, num_invocations, aggregation_id)
        VALUES (?,?,?,?,?,?,?,?,?)
    """, rows)
    print(f"  ✓ since_inception: {len(rows)} 条")


def insert_conversations(conn, conversations):
    rows = []
    for c in conversations:
        ts = c.get("timestamp")
        llm = c.get("llm_response")
        rows.append((
            c.get("id"),
            c.get("run_id"),
            normalize_model_id(c.get("model_id", c.get("model_type", ""))),
            c.get("run_name"),
            c.get("competition_id"),
            c.get("competition_name"),
            ts,
            ts_to_utc(ts),
            c.get("prompt_name"),
            c.get("skill"),
            c.get("strategy_id"),
            c.get("strategy_name"),
            c.get("user_prompt"),
            json.dumps(llm, ensure_ascii=False) if isinstance(llm, dict) else llm,
            c.get("cot_trace_summary"),
            json.dumps(c.get("cot_trace"), ensure_ascii=False) if c.get("cot_trace") else None,
        ))

    conn.executemany("""
        INSERT OR REPLACE INTO conversations
        (id, run_id, model_id, run_name, competition_id, competition_name,
         timestamp, timestamp_utc, prompt_name, skill,
         strategy_id, strategy_name,
         user_prompt, llm_response, cot_trace_summary, cot_trace)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    print(f"  ✓ conversations: {len(rows)} 条")


def insert_metadata(conn, fetched_at, data):
    meta = [
        ("fetched_at",         fetched_at),
        ("trades_count",       str(len(data["trades"]))),
        ("analytics_count",    str(len(data["analytics"]))),
        ("account_totals_count", str(len(data["account_totals"]))),
        ("since_inception_count", str(len(data["since_inception"]))),
        ("conversations_count", str(len(data["conversations"]))),
        ("note_trades",        "API 每竞赛限制最近 100 笔，共 4 竞赛 × ~100 = ~400 条"),
        ("competitions",       "1=New Baseline, 2=Monk Mode, 3=Situational Awareness, 4=Max Leverage"),
    ]
    conn.executemany(
        "INSERT OR REPLACE INTO fetch_metadata (key, value) VALUES (?,?)", meta
    )


# ─────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────

def main():
    print("=" * 60)
    print("  nof1.ai Alpha Arena 数据采集")
    print("=" * 60)

    # 获取数据
    data = fetch_all()

    print(f"\n📊 获取数据量:")
    print(f"  trades:          {len(data['trades'])} 条")
    print(f"  analytics:       {len(data['analytics'])} 条")
    print(f"  account_totals:  {len(data['account_totals'])} 条")
    print(f"  since_inception: {len(data['since_inception'])} 条")
    print(f"  conversations:   {len(data['conversations'])} 条")

    # 建库
    print(f"\n🗄️  写入数据库: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    create_db(conn)

    print("\n📥 插入数据...")
    insert_competitions(conn)
    insert_models(conn, data)
    insert_runs(conn, data)
    insert_trades(conn, data["trades"])
    insert_account_totals(conn, data["account_totals"])
    insert_analytics(conn, data["analytics"])
    insert_since_inception(conn, data["since_inception"])
    insert_conversations(conn, data["conversations"])
    insert_metadata(conn, data["fetched_at"], data)

    conn.commit()

    # 验证
    print("\n✅ 数据验证:")
    tables = ["competitions", "models", "runs", "trades",
              "account_totals", "analytics", "since_inception", "conversations"]
    for tbl in tables:
        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  {tbl:25s}: {cnt} 条")

    print("\n📈 Season 1 综合排行:")
    rows = conn.execute("""
        SELECT model_id, aggregate_return_pct, total_net_pnl, num_modes
        FROM season1_aggregate
    """).fetchall()
    print(f"  {'模型':<25} {'综合回报%':>11} {'总PnL':>10} {'模式数':>6}")
    print("  " + "-" * 58)
    for r in rows:
        print(f"  {str(r[0]):<25} {r[1]:>+10.2f}% {r[2]:>10.2f} {r[3]:>6}")

    conn.close()
    print(f"\n🎉 完成！数据库保存至: {DB_PATH}")
    db_size = os.path.getsize(DB_PATH) / 1024
    print(f"   文件大小: {db_size:.1f} KB")


if __name__ == "__main__":
    main()
