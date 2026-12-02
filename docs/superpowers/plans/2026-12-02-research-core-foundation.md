# Research Core Foundation — Implementation Plan (Plan 1 of 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A tested Python core that loads FX bars with provenance, derives UTC sessions, builds look-ahead-safe multi-timeframe features, sizes and gates orders through a risk module, simulates fills with realistic costs, backtests baseline strategies, and logs every experiment to an append-only registry. All of this runs before any real data source or broker is chosen.

**Architecture:** Plain Python package `src/` with one folder per CLAUDE.md §9 module. Pure functions over pandas DataFrames indexed by bar-open UTC timestamps. All limits live in YAML under `config/`. Synthetic fixtures under `tests/fixtures/` stand in for market data until the user picks a data source.

**Tech Stack:** Python 3.13, pandas 3.0, numpy 2.5, scipy 1.18, PyYAML 6.0, pytest 9.1. All of these are already installed. **No new dependencies** (CLAUDE.md rule 7).

**Spec:** Project CLAUDE.md ("Forex Research & Demo-Trading System"), §0–§10. The executor must read it before Task 1.

**Later plans (not in scope here):** Plan 2: validation gates (`config/validation.yaml`, bootstrap CI, deflated Sharpe, walk-forward, robustness and cost stress, `scripts/holdout_check.py`). Plan 3: real data ingest (blocked on the user's data-source choice), news calendar source, Pine v6 cross-check. Plan 4: `pipeline/` research loop, demo execution (blocked on the broker choice), `monitor/`.

## Global Constraints

- Hard rules §0 apply to every task. Nothing in this plan connects to any broker or paid API.
- Store all timestamps as tz-aware UTC. A naive timestamp anywhere raises `ValueError`.
- Index bars by **bar open time**. A bar is closed at `open_time + timeframe`.
- Core pairs: `EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD`. Pip size is 0.0001, except for JPY-quoted pairs, which use 0.01.
- Account currency: `GBP` (from the project build prompt). It is configurable in `config/account.yaml`.
- Risk values (`config/risk_limits.yaml`), **set by the user on 2026-12-02, superseding the CLAUDE.md §8 defaults**: `risk_per_trade_pct: 1.0`, `max_total_open_risk_pct: 3.0`, `max_single_currency_risk_pct: 2.0`, `max_daily_loss_pct: 3.0` (day = Europe/London calendar day; realised plus open loss), `one_position_per_instrument: true`, `kill_switch_file: "KILL"` (if this file exists at the repo root, every order is rejected).
- Entry sessions (`config/trading.yaml`), set by the user: `allowed_entry_sessions: ["london", "newyork"]`. Asia is still labelled but never opens trades.
- News blackout: 30 min before to 30 min after a high-impact event. Missing calendar coverage means trading is blocked.
- Fills: entry at the next bar open. When the stop and the target are both inside one bar, the stop fills.
- No silent forward-fill across a gap longer than one bar.
- Do not invent cost numbers. `config/costs.yaml` ships with `source: placeholder`. Any backtest run on placeholder costs is labelled `costs_placeholder=True` in its output and its registry row.
- After the user approves Task 7, `src/risk/`, `config/risk_limits.yaml` and `tests/test_risk_*` become read-only to Claude (rule 2).

## Review Focus

1. **DST mismatch weeks.** In March and October, the US and UK change clocks on different dates. London/NY overlap must shift correctly (test in Task 3).
2. **Weekend gap.** The Friday-close to Sunday-open gap is not a data error and must not be forward-filled. A real midweek gap must be flagged (test in Task 2).
3. **JPY pairs and GBP account conversion.** USDJPY sizing must use pip 0.01 and convert JPY to GBP. If the conversion rate is missing, refuse the trade rather than guess (test in Task 7).
4. **Gap through the stop.** When the next bar opens beyond the stop, fill at the open, which is worse than the stop, not at the stop price (test in Task 8).
5. **Event exactly on the blackout boundary.** An entry at event −30:00 and an entry at event +30:00 are both blocked (inclusive). An entry at +30:01 is allowed (test in Task 6).

---

### Task 1: Project scaffold, config loader, session files

**Files:**
- Create: `pyproject.toml` (package `fxr`, `src/` layout, pytest config `testpaths=["tests"]`), `.gitignore` (`.env`, `__pycache__/`, `data/raw/`, `data/holdout/`), `src/fxr/__init__.py`, `src/fxr/config.py`
- Create: `config/risk_limits.yaml`, `config/trading.yaml`, `config/account.yaml`, `config/costs.yaml`, `config/instruments.yaml` (pip size, lot step 1000, min units 1000 per core pair)
- Create: `STATE.md` (champion: none; open experiments: none; known issues: "no data source chosen"), `experiments/registry.jsonl` (empty)
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `load_config(name: str) -> dict` (reads `config/<name>.yaml`, raises `FileNotFoundError`), `Instrument` dataclass `(symbol, base, quote, pip_size, lot_step, min_units)`, `load_instruments() -> dict[str, Instrument]`

- [ ] **Step 1:** Run `git init` in `/home/claude/forex-research` and create the files above.
- [ ] **Step 2: Write the failing tests.** `test_risk_limits_match_spec` asserts every risk value in Global Constraints exactly, and `test_entry_sessions` asserts `load_config("trading")["allowed_entry_sessions"] == ["london","newyork"]`. `test_usdjpy_pip_is_0_01` asserts `load_instruments()["USDJPY"].pip_size == 0.01` and `.base == "USD"`, `.quote == "JPY"`. `test_costs_marked_placeholder` asserts `load_config("costs")["source"] == "placeholder"`.
- [ ] **Step 3:** Run `pytest tests/test_config.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 4:** Implement `src/fxr/config.py`. Resolve paths from the repo root found by walking up to `pyproject.toml`.
- [ ] **Step 5:** Run `pytest -q`. Expected: 3 passed.
- [ ] **Step 6:** Commit with message `chore: scaffold project, configs, state files`.

### Task 2: Bar schema, CSV loader with provenance, quality checks

**Files:**
- Create: `src/fxr/data/schema.py`, `src/fxr/data/loader.py`, `src/fxr/data/quality.py`
- Test: `tests/test_data_loader.py`, `tests/fixtures/eurusd_15m_sample.csv` (hand-built: 1 week, contains one duplicate row, one 3-bar midweek gap, one bar with high < low, and the normal weekend gap)

**Interfaces:**
- Produces: `Provenance` dataclass `(source: str, retrieved_at: datetime, timezone: str, kind: Literal["historical","delayed","live","simulated"])`
- `load_bars_csv(path, symbol, timeframe: str, provenance: Provenance) -> BarSet`. `BarSet` is a dataclass `(symbol, timeframe, df, provenance, issues: list[DataIssue])`. `df` columns: `open, high, low, close, tick_volume`, indexed by UTC open time.
- `DataIssue(kind: Literal["duplicate","gap","bad_tick"], at: pd.Timestamp, detail: str)`
- `check_quality(df, timeframe) -> list[DataIssue]`. Drops duplicates (keeps first) and bad ticks (high<low, close outside [low,high], non-positive price). Never fills gaps. Treats Fri 22:00 UTC → Sun 21:00 UTC (±2h) as market closed, not a gap.

- [ ] **Step 1: Write the failing tests.** `test_naive_timestamps_rejected` (raises `ValueError`). `test_issues_detected` (exactly 1 duplicate, 1 gap, 1 bad_tick). `test_weekend_not_a_gap`. `test_no_forward_fill` (row count equals unique valid rows; no rows were synthesised).
- [ ] **Step 2:** Run `pytest tests/test_data_loader.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the three modules.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 5:** Commit with message `feat(data): bar loader with provenance and quality checks`.

### Task 3: Session derivation (UTC, DST-correct)

**Files:**
- Create: `src/fxr/data/sessions.py`
- Test: `tests/test_sessions.py`

**Interfaces:**
- Produces: `sessions_at(ts: pd.Timestamp) -> frozenset[str]` with labels from `{"asia","london","newyork","overlap"}`, and `session_labels(index: pd.DatetimeIndex) -> pd.Series[str]` (labels joined by `+`, `""` if none).
- **Definitions** (local time via `zoneinfo`, start inclusive and end exclusive). *Assumption, user to confirm:* asia 09:00–18:00 `Asia/Tokyo`; london 08:00–17:00 `Europe/London`; newyork 08:00–17:00 `America/New_York`; overlap = london ∩ newyork.

- [ ] **Step 1: Write the failing tests.** `test_london_open_winter` (2026-01-14 08:00Z gives `london`). `test_london_open_summer` (2026-07-14 07:00Z gives `london`). `test_overlap_dst_mismatch_week` (2026-03-10 12:00Z: US is on DST, UK is not, so NY opened 12:00Z and the result contains `overlap`; 2026-03-03 12:00Z does not contain `newyork`). `test_naive_raises`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the functions.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass.
- [ ] **Step 5:** Commit with message `feat(data): DST-correct session derivation`.

### Task 4: Resampling, higher-timeframe join, look-ahead guard

**Files:**
- Create: `src/fxr/data/timeframes.py`, `src/fxr/features/registry.py`
- Test: `tests/test_timeframes.py`, `tests/test_no_lookahead.py`

**Interfaces:**
- Produces: `resample(df, rule: Literal["30min","1h","4h"]) -> DataFrame`. OHLC aggregation, labelled by open time. A partial final bar is dropped.
- `join_htf(ltf: DataFrame, htf: DataFrame, ltf_tf: str, htf_tf: str, prefix: str) -> DataFrame`. For each LTF bar, use the latest HTF row whose close time (`open + htf_tf`) is ≤ the LTF bar's close time. Implement with `pd.merge_asof` on close times, `direction="backward"`.
- `FEATURES: dict[str, Callable[[DataFrame], DataFrame | Series]]` and a `register_feature(name)` decorator.
- `assert_no_lookahead(fn, df, check_points: int = 20) -> None`. For random cut points `t`, `fn(df.loc[:t]).loc[t]` must equal `fn(df).loc[t]` (NaN-equal). On mismatch it raises `AssertionError` naming the feature and the timestamp.

- [ ] **Step 1: Write the failing tests.** `test_4h_value_not_visible_before_close` (the 15M bar at 11:45 open sees the 4H bar opened 04:00, not 08:00; the 12:00 bar sees 08:00). `test_guard_catches_future_leak` (a deliberately leaky `df.close.shift(-1)` raises). `test_all_registered_features_are_causal` (parametrised over `FEATURES`, run on the Task 2 fixture).
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the functions.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass.
- [ ] **Step 5:** Commit with message `feat: HTF join and no-look-ahead guard`.

### Task 5: First features — ATR and confirmed swing points

**Files:**
- Create: `src/fxr/features/atr.py`, `src/fxr/features/swings.py`
- Test: `tests/test_features_atr.py`, `tests/test_features_swings.py`, `tests/fixtures/swings_fixture.csv` (12 hand-built bars with known pivots)

**Interfaces:**
- Produces: `@register_feature("atr") atr(df, period: int = 14) -> Series` (Wilder smoothing; first `period-1` values are NaN).
- `@register_feature("swings") swings(df, left: int = 2, right: int = 2) -> DataFrame` with columns `swing_high: float|NaN` and `swing_low: float|NaN`. **A pivot at bar i is recorded at bar i+right**, the first bar at which it is knowable. That is what keeps it causal.

- [ ] **Step 1: Write the failing tests.** `test_atr_matches_hand_calc` (3-bar TR values on the fixture, with a tolerance of 1e-10). `test_swing_high_reported_after_right_bars` (fixture pivot at bar 5 appears at row 7 with value equal to bar 5's high, and row 5 is NaN). The Task 4 parametrised causality test now covers both features automatically.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the features.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass, including `test_all_registered_features_are_causal[atr]` and `[swings]`.
- [ ] **Step 5:** Commit with message `feat(features): ATR and causal swing points`.

### Task 6: Cost model and news blackout

**Files:**
- Create: `src/fxr/execution_sim/costs.py`, `src/fxr/risk/news_filter.py`
- Test: `tests/test_costs.py`, `tests/test_risk_news.py`, `tests/fixtures/calendar_sample.csv` (columns `time_utc,currency,impact,title`, with coverage window in the header comment)

**Interfaces:**
- Produces: `CostModel.from_config(cfg: dict) -> CostModel` with methods `spread_pips(symbol, ts) -> float` (base spread × hour-of-day multiplier × news multiplier if within ±30 min of a high-impact event), `round_trip_cost(symbol, ts_entry, ts_exit, units, side) -> CostBreakdown(spread, commission, slippage, swap)` (all in account currency), and `stressed(spread_mult: float, extra_slip_pips: float) -> CostModel` (used by Plan 2's cost-stress gate). Swap is charged per 22:00 UTC rollover crossed, ×3 on Wednesday.
- `Calendar(events: DataFrame, coverage: tuple[pd.Timestamp, pd.Timestamp], provenance: Provenance)` and `is_blocked(cal: Calendar | None, symbol: str, ts) -> tuple[bool, str]`. The result is blocked if `cal is None`, if `ts` is outside coverage, or if a high-impact event in the base or quote currency falls within `[ts-30m, ts+30m]` (inclusive).

- [ ] **Step 1: Write the failing tests.** `test_swap_triple_wednesday`. `test_spread_widens_near_news`. `test_stressed_doubles_spread`. `test_blocked_when_no_calendar`. `test_blocked_outside_coverage`. `test_boundary_inclusive` (−30:00 and +30:00 are blocked, +30:01 is not). `test_other_currency_event_ignored` (a JPY event does not block EURUSD).
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the cost model and the filter.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass.
- [ ] **Step 5:** Commit with message `feat: cost model and fail-closed news filter`.

### Task 7: Risk module — sizing, currency exposure, final gate ⚠ USER SIGN-OFF

This task creates files that rule 2 then locks. The executor builds them and **stops for the user to review `src/risk/` and `tests/test_risk_*` before the commit**. After approval, Claude never edits them again.

**Files:**
- Create: `src/fxr/risk/sizing.py`, `src/fxr/risk/exposure.py`, `src/fxr/risk/gate.py`
- Test: `tests/test_risk_sizing.py`, `tests/test_risk_exposure.py`, `tests/test_risk_gate.py`

**Interfaces:**
- Consumes: `Instrument`, `load_config("risk_limits")`, `is_blocked`
- Produces: `OrderIntent(symbol, side: Literal["long","short"], entry, stop, invalidation, take_profit: float|None, ts)`, `OpenPosition(symbol, side, risk_pct)`, `Decision(approved: bool, units: int, risk_pct: float, reasons: list[str])`
- `position_units(equity, risk_pct, entry, stop, instrument, quote_to_account: float|None) -> int`. Floor to `lot_step`. Return 0 (refuse) if `quote_to_account` is None or ≤0, if the stop distance is 0, or if the result is below `min_units`.
- `currency_exposure(positions) -> dict[str, float]`. A long on BASE/QUOTE adds `+risk_pct` to BASE and `−risk_pct` to QUOTE. A short does the reverse.
- `approve(intent, equity, open_positions, quote_to_account, calendar, limits, instruments, day_pnl_pct: float, repo_root: Path) -> Decision`. This is the only path to an order. Checks run in this order: kill-switch file absent, `day_pnl_pct > -max_daily_loss_pct`, stop present and on the correct side, invalidation present, news blocked, existing position on the instrument, sizing > 0, total open risk after the trade ≤ 3.0, every |currency net| after the trade ≤ 2.0.

- [ ] **Step 1: Write the failing tests.** Values come from Global Constraints and the GBP account.
  - `test_eurusd_size`: equity 10 000 GBP, risk 1%, entry 1.1000, stop 1.0980, quote_to_account 0.8 gives `units == 62000`.
  - `test_usdjpy_size`: entry 150.00, stop 149.70, quote_to_account 1/190 gives `units == 63000`.
  - `test_missing_conversion_refuses` gives 0. `test_zero_stop_refuses` gives 0.
  - `test_third_usd_bet_rejected`: open long EURUSD 1.0 and long GBPUSD 1.0; a short USDJPY intent is rejected with a reason mentioning `USD`.
  - `test_total_open_risk_cap`: three 1% positions open whose currency nets stay ≤ 2.0 (long EURUSD, short GBPUSD, long USDJPY); a fourth (long AUDUSD) is rejected for total risk.
  - `test_daily_loss_stop`: `day_pnl_pct=-3.0` rejects; `-2.99` passes that check.
  - `test_kill_switch`: create `KILL` in `tmp_path` used as `repo_root`, and every intent is rejected.
  - `test_second_position_same_instrument_rejected`. `test_stop_wrong_side_rejected`. `test_news_block_propagates`.
- [ ] **Step 2:** Run `pytest tests/test_risk_*.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the three modules.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass.
- [ ] **Step 5: STOP.** Show the user the risk files and test output and wait for explicit approval.
- [ ] **Step 6:** Commit with message `feat(risk): sizing, currency exposure caps, final order gate`. Add a line to `STATE.md`: "risk module locked (rule 2) at commit <sha>".

### Task 8: Execution simulator

**Files:**
- Create: `src/fxr/execution_sim/fills.py`
- Test: `tests/test_fills.py`

**Interfaces:**
- Consumes: `OrderIntent`, `Decision`, `CostModel`
- Produces: `ExitSpec(kind: Literal["fixed"], tp_r: float = 2.0, time_stop_bars: int|None = None)` (only fixed exits in Plan 1; partials, break-even and trailing come in Plan 2), and `simulate_trade(bars: DataFrame, signal_ts, intent, decision, exit_spec, costs) -> Trade`. `Trade` is a dataclass `(symbol, side, entry_ts, entry_px, exit_ts, exit_px, exit_reason: Literal["stop","target","time","gap_stop"], units, r_multiple, pnl_account, costs: CostBreakdown)`.
- Rules: enter at the open of the bar after `signal_ts`, plus half the spread against you. Within a bar, if the low ≤ stop and the high ≥ target (for a long), the stop fills. If the bar opens beyond the stop, fill at the open with `gap_stop`.

- [ ] **Step 1: Write the failing tests.** `test_entry_next_bar_open`. `test_stop_first_when_both_in_bar`. `test_gap_through_stop_fills_at_open` (r_multiple < −1). `test_target_hit_r_equals_2_before_costs`. `test_time_stop`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the simulator.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass.
- [ ] **Step 5:** Commit with message `feat(sim): conservative fill simulator`.

### Task 9: Backtest engine and metrics

**Files:**
- Create: `src/fxr/backtest/engine.py`, `src/fxr/backtest/metrics.py`
- Test: `tests/test_backtest.py`

**Interfaces:**
- Consumes: everything from Tasks 2–8
- Produces: `SignalFn = Callable[[DataFrame], Series]` (values `+1/−1/0` per closed bar, plus a stop price column via `DataFrame` return `{"signal","stop"}`)
- `run_backtest(bars: dict[str, DataFrame], signal_fn, exit_spec, costs, calendar, start, end, equity0=10_000.0) -> BacktestResult(trades: DataFrame, equity: Series, rejected: DataFrame, costs_placeholder: bool)`. It walks bars chronologically across all pairs. Signals on bars whose `session_labels` hold none of `allowed_entry_sessions` are dropped first, with reason `session`. Every other intent goes through `risk.gate.approve`, with `day_pnl_pct` tracked per Europe/London day. Rejected intents are kept with their reasons.
- `summarize(result) -> dict` with keys `trades, win_rate, expectancy_r, profit_factor, max_dd_pct, sharpe, sortino, recovery_factor, avg_win_r, avg_loss_r, max_consec_losses, by_pair, by_session`.

- [ ] **Step 1: Write the failing tests.** `test_engine_never_bypasses_gate` (monkeypatch `approve` to reject everything, so 0 trades and the rejected count equals the signal count). `test_metrics_on_known_trades` (R list `[2,−1,−1,2,−1]` gives expectancy 0.2, profit factor 4/3, max_consec_losses 2). `test_placeholder_flag_propagates`. `test_asia_signal_dropped` (a signal at 02:00 UTC is in `rejected` with reason `session` and never reaches `approve`).
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the engine and metrics.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass.
- [ ] **Step 5:** Commit with message `feat(backtest): engine routed through risk gate, metrics`.

### Task 10: Baselines, registry, holdout guard, end-to-end run

**Files:**
- Create: `src/fxr/signals/baselines.py`, `src/fxr/experiments/registry.py`, `src/fxr/data/holdout.py`, `scripts/run_baselines.py`
- Test: `tests/test_baselines.py`, `tests/test_registry.py`, `tests/test_holdout.py`

**Interfaces:**
- Produces: `random_entries(seed: int, p: float = 0.02, atr_stop_mult: float = 1.5) -> SignalFn` and `ema_trend(fast=20, slow=50, atr_stop_mult=1.5) -> SignalFn`.
- `register(hypothesis: str, search_space: dict, trial_count: int, path=...) -> str` (returns `exp_id`, writes a `status: "registered"` row) and `record_result(exp_id, status: Literal["completed","failed","rejected"], metrics: dict, costs_placeholder: bool, reason: str)`. Each row carries `prev_hash` (SHA-256 of the previous line). `verify_chain(path) -> bool`. There is **no update or delete function**.
- `research_window(index, holdout_months=12) -> pd.Timestamp` gives the cutoff. `load_research_bars(...)` raises `HoldoutAccessError` if the requested end date is after the cutoff.
- `scripts/run_baselines.py --data <csv dir> --synthetic` registers, runs both baselines, records the results, and prints `summarize()`.

- [ ] **Step 1: Write the failing tests.** `test_baseline_signals_causal` (both pass `assert_no_lookahead`). `test_registry_append_only` (editing line 1 makes `verify_chain` False). `test_result_requires_prior_registration` (raises). `test_holdout_access_raises`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the modules and the script.
- [ ] **Step 4:** Run `pytest -q`, then `python scripts/run_baselines.py --synthetic`. Expected: all tests pass, and the script prints two summaries labelled `costs_placeholder=True` and `data=simulated`, with 4 new registry rows.
- [ ] **Step 5:** Update `STATE.md` and commit with message `feat: baselines, append-only registry, holdout guard`.

---

## Decisions needed from the user (blocking later plans, not this one)

1. **Historical data source** (Plan 3). Candidates to evaluate: Dukascopy historical ticks, OANDA practice-account REST history, HistData.com M1 files. Real spreads and costs depend on this choice.
2. **Economic calendar source** (Plan 3). Without one, every period is blocked, by design.
3. ~~Session hours~~ Decided 2026-12-02: London and New York entries only.
4. ~~Risk limits~~ Decided 2026-12-02: 1% per trade, 3% total open, 2% per currency, 3% daily loss stop, kill switch. **The CLAUDE.md §8 text still says 0.5%/1.5%/1.0%, and the user should update it to match.**
5. **Note:** at 1% per trade, the §7 gate "max drawdown < 8%" allows about 8 full losses in a row, which is half the slack it had at 0.5%.
