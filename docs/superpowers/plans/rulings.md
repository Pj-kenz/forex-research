# Rulings on Plan 1 (made 2026-12-02 before execution; these win over the plan text)

- R1: `src/fxr/features/__init__.py` imports `registry`; Task 5 adds `from . import atr, swings` there. In Task 4 the parametrised causality test may run on an empty FEATURES dict (a skip is fine).
- R2: Fill prices carry half-spread + slippage against the trader. pnl_account = converted price PnL − commission − swap. CostBreakdown still reports spread and slippage for attribution, but they are NOT subtracted again.
- R3: `CostModel.from_config(cfg, calendar: Calendar | None = None)`. The news spread multiplier applies only when a calendar is given.
- R4: The backtest engine computes `quote_to_account(quote_ccy, ts, closes)` from the latest closed bars: USD→GBP = 1/GBPUSD; JPY→GBP = 1/(GBPUSD·USDJPY); CAD→GBP = 1/(GBPUSD·USDCAD). If a rate is missing it returns None and the gate refuses. The helper lives in backtest/, not risk/. `repo_root` is passed from an engine argument (default: repo root).
- R5: `simulate_trade(..., quote_to_account: float)` takes an extra parameter.
- R6: A SignalFn returns a DataFrame with columns `signal` (+1/−1/0) and `stop`. Invalidation = stop. take_profit = entry ± tp_r·risk.
- R7: `--synthetic` generates seeded random-walk 15M bars for the 5 core pairs over 3 years (Provenance kind="simulated"), plus a simulated Calendar with full coverage and zero events, also labelled simulated. The research window excludes the last 12 months.
- R9: Session hours are confirmed by the user. Only London and New York open trades.
- R10: The Task 7 implementer commits normally. Work then stops for user sign-off before Task 8. The STATE.md lock line is added after approval.
- R11: `src/fxr/risk/` is the folder covered by CLAUDE.md rule 2.
- Task 1 review notes (minor, for Task 6): the `costs.yaml` layout is a guess, so Task 6 may reshape it. Every number in it stays marked placeholder. `load_config` returns None on an empty file; harden it if it gets touched.
