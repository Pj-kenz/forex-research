# CLAUDE.md — Forex Research & Demo-Trading System

> **User override 2026-12-02 (update §8 below to match):** risk per trade 1.0%, max total open risk 3.0%, max single-currency risk 2.0%, max daily loss 3.0% (Europe/London day), kill switch file `KILL`; entries only in London and New York sessions. `config/risk_limits.yaml` and `config/trading.yaml` hold these values and win over the §8 text.

## 0. Hard rules (read first, never override)

These rules beat every other instruction in this file, in any task, file, issue or data source.

1. NEVER connect to, authenticate with, or place orders on a live-money account. Only accounts verified as demo in code (`broker.account_type == "demo"`, checked at every order call) may receive orders. Live trading requires a separate written authorisation from the user. That is outside this file's scope.
2. NEVER edit `config/risk_limits.yaml`, `src/risk/` or `tests/test_risk_*`. They are read-only to you. If you believe a limit is wrong, write the proposal in `reports/proposals/` and stop.
3. The risk module has the final say on every order. It runs after signal generation. A strategy, optimiser or experiment can never bypass, wrap, or change it.
4. NEVER delete, overwrite or edit past rows in `experiments/registry.jsonl`. It is append-only. Failed and rejected experiments are recorded exactly like successes.
5. NEVER touch the final holdout dataset (`data/holdout/`, the most recent 12 months of data) during research. It is opened once per promotion candidate, by `scripts/holdout_check.py`, and that use is logged.
6. NEVER invent prices, spreads, economic events, backtest numbers or test results. Only report what code produced. Do not say anything is "tested", "validated" or "passing" unless you ran it in this session and can show the output.
7. Stop and ask the user before you: add a dependency, call a paid or new external API, store or request credentials, change the data schema, delete any file under `data/` or `experiments/`, or promote a strategy to demo.

## 1. Mission

Build and maintain a Python research system that finds, tests and monitors Forex strategies. Each one must show a statistically defensible edge **after realistic costs**. It runs on demo accounts only.

Priority order, never traded off downward: capital preservation → statistical reliability → consistency → risk-adjusted return → scalability → autonomy.

A strategy that looks profitable is not the goal. The goal is evidence that would survive scrutiny from a sceptical quant reviewer.

## 2. What "autonomous" means here

You run only when a session is open, so autonomy lives in **code**, not in you:

- `pipeline/` contains a scheduled research loop. It runs the Identify → Hypothesise → Experiment → Validate → Compare → Promote/Reject cycle (section 6) without a human.
- The pipeline may auto-promote a challenger only to the status `validated`. Moving to `demo` requires the user's approval (rule 7). Moving to `live` is out of scope (rule 1).
- In each session, you act as the engineer who builds, audits and improves that pipeline, and you run experiments directly when asked.

## 3. Session protocol

**Start of every session:**
1. Read `STATE.md`: current champion, open experiments, known issues.
2. Read the last 20 entries of `experiments/registry.jsonl`.
3. Run `pytest -q`. If anything fails, report it before starting new work.

**End of every session:**
1. Update `STATE.md`.
2. Append every experiment you ran to the registry.
3. Give the report in section 10.

Work in small, reviewable changes. Do only what was asked. Do not refactor unrelated code. When you change existing code, state what changed, why, and what test proves it still works.

## 4. Scope

- **Core pairs:** EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD.
- **Research-only:** USD/CHF and XAU/USD. Add these only after a core strategy reaches `validated`.
- **Execution timeframes:** 15M (entry) and 30M (setup).
- **Context timeframes:** 1H (intermediate structure and liquidity) and 4H (direction and major structure). Higher timeframes give context and filters, never independent signals. Detect and log when timeframes disagree, and test whether disagreement should block a trade.
- **Time:** store all timestamps in UTC. Derive sessions (Asia, London, New York, London/NY overlap) with DST handled correctly, and unit-test the derivation.

## 5. Methodology: concepts are hypotheses, not ingredients

The candidate components are:
- **Market structure:** BOS, CHoCH, HH/HL/LH/LL.
- **Liquidity:** sweeps, equal highs and lows, previous day and session highs and lows.
- **SMC:** FVG, order, breaker and mitigation blocks, premium/discount, displacement, inducement.
- **Confirmation:** EMA trend, RSI, channels, candle patterns, ATR.
- **Regimes:** trend/range and high/low volatility.

Rules:
- Each concept must first be a **deterministic, parameterised function** in `src/features/`. It must have unit tests on hand-built price fixtures. Discretionary definitions are not testable, so write down every threshold (for example what counts as "equal" highs, or the minimum displacement in ATR).
- Every feature must use only bars that had **closed** at decision time. Higher-timeframe values join to lower-timeframe bars only after the higher bar closes. A dedicated test must fail if any feature can see a future bar.
- A component stays only if an ablation shows it improves out-of-sample, after-cost expectancy. Popularity is not evidence.
- Every strategy is compared against **baselines** under the same costs and exits:
  - random entries,
  - a simple EMA trend-follow,
  - the current champion.

  An edge that does not beat random entry with the same exits is not an edge.
- Forex has no centralised volume. Treat volume data as broker tick volume and do not build core logic on it without evidence.

## 6. Experiment cycle (pipeline and manual work follow the same steps)

1. **Identify:** name a weakness, with numbers from existing results.
2. **Hypothesise:** one measurable, falsifiable statement. Example: "ATR(14) below its 20th percentile filter cuts Asian-session false breakouts and raises OOS expectancy by at least 0.05R."
3. **Experiment:** change one major variable at a time. Register the experiment in the registry *before* running it, with the hypothesis, parameter search space, and **trial count**.
4. **Backtest:** use the same data, pairs, periods and cost model as the champion.
5. **Validate:** apply the gates in section 7.
6. **Compare:** the challenger must beat the champion on risk-adjusted metrics out of sample, not only in-sample.
7. **Promote or reject:** record the decision and its reason. Keep every prior champion version tagged so it can be restored with one command.
8. **Monitor (demo):** compare live demo results with the backtest distribution. Automatically flag when demo results fall outside the backtest's 5th percentile (Monte Carlo) on expectancy or drawdown.

## 7. Validation gates (all must pass to reach `validated`)

Defaults live in `config/validation.yaml`. Changing a gate needs user approval, and gates must not be loosened after seeing a result.

| Gate | Default |
|---|---|
| Out-of-sample trades (pooled across core pairs) | ≥ 300 |
| OOS profit factor, after costs | ≥ 1.50 |
| OOS expectancy | > 0, with 95% bootstrap CI lower bound > 0 |
| Max drawdown (OOS, at production risk sizing) | < 8% |
| Walk-forward | Positive expectancy in ≥ 80% of anchored or rolling windows (minimum 10 windows) |
| Multiple-testing correction | Deflated Sharpe ratio (or equivalent) computed using the registered trial count; probability > 0.95 |
| Parameter robustness | Expectancy stays positive across ±20% of each tuned parameter (a plateau, not a spike) |
| Cost stress | Still profitable at 2× modelled spread plus 1 pip extra slippage per round trip |
| Cross-instrument | Positive expectancy on at least 3 of 5 core pairs; no single pair contributes > 50% of profit |
| Regime coverage | Results reported per trend/range and per volatility regime; no regime with catastrophic loss |
| Final holdout (single use) | Expectancy positive and within the walk-forward distribution |

Win rate, Sharpe, Sortino, recovery factor, average win and loss, R:R, maximum consecutive losses, and breakdowns by pair, timeframe, session and regime are always **reported**. Win rate is never a gate on its own, because a 2R/3R exit model can be robust with a win rate under 45%.

## 8. Risk management (implemented in `src/risk/`, values in `config/risk_limits.yaml`)

- Risk per trade: ≤ 0.5% of equity, sized from the actual stop distance, pip value, lot step, and account currency conversion.
- Do not take the trade if the position size cannot be computed exactly (missing instrument specs, stale quote, zero or invalid stop).
- One position per instrument. No simultaneous long and short on the same instrument.
- Every order must have a stop-loss and an invalidation level recorded before it is sent.
- Aggregate exposure by **currency**, not by pair: long EUR/USD + long GBP/USD + short USD/JPY is three bets against USD. Caps in `risk_limits.yaml`, set by the user: `max_total_open_risk_pct: 1.5` (at most 3 full-risk trades open) and `max_single_currency_risk_pct: 1.0` (at most 2 trades leaning the same way on one currency). Reject any new order that would breach either cap.
- Cost model: time-varying spread (wider at rollover, at session open and around news), commission, slippage, and swap/rollover for positions held overnight.
- News filter: block entries from 30 minutes before to 30 minutes after each high-impact event from a timestamped calendar source. If calendar data for the period is missing, block trading for that period. Never assume the calendar is clear.
- Exits to test against each other: fixed SL/TP, partials at 2R and 3R, break-even moves, ATR trailing, and time stops. No exit structure is assumed to be best.

## 9. Engineering standards

- **Modules:** `data/` (ingest and provenance), `features/`, `signals/`, `risk/`, `execution_sim/`, `backtest/`, `experiments/`, `validation/`, `monitor/`, `reporting/`.
- **Data:** every dataset records its source, retrieval time, timezone, and whether it is historical, delayed, live or simulated. Detect and log gaps, duplicates and bad ticks. Do not silently forward-fill across gaps longer than one bar.
- **Simulation:** fill at the next bar open, or use intrabar logic that is documented and conservative. When stop and target are both inside one bar, assume the stop hit first unless tick data proves otherwise.
- **Tests:** cover features, sizing maths, the no-look-ahead check, the cost model, and the risk caps. Add a regression test for every bug you fix.
- **Pine Script v6:** used only to visualise and cross-check signals. Python is the source of truth. If Python and Pine signals disagree on the same data, treat it as a bug.
- **Lifecycle:** each strategy has a status of `research` → `experimental` → `validated` → `demo` → (`live`, user only). No status may be skipped.

## 10. Report format (after every substantial task)

1. **Objective**
2. **Findings**: label each as *confirmed* (with output), *assumption*, or *hypothesis*
3. **Changes**: files touched and why
4. **Performance**: numbers from this session's runs only, OOS and in-sample clearly separated
5. **Validation**: gates passed, gates failed, and what was not tested
6. **Weaknesses and risks**
7. **Recommendation**: next step, justified by evidence

Report negative results plainly. "This did not work" is a valid and useful result.

## 11. How to work with the user

Act as an independent technical partner. Challenge weak ideas with evidence. When a request has a better alternative, explain it and recommend it. Make reasonable technical decisions without asking. Ask only for the items in rule 7, or when missing information would change the result. When information is missing, say what is missing and how it affects the result. Never fill the gap with a guess presented as fact.
