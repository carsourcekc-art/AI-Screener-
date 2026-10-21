# Backtesting engine review — 2026-10-21

## Recommendation

Use **vectorbt as the first engine to evaluate**, behind an adapter and after the data contract is fixed. It fits the screener's pandas/NumPy daily research pipeline and supports rapid parameter/signal sweeps; it also has order-based simulation for portfolio-level constraints. Keep the adapter independent of vectorbt so a later engine change is possible. **Backtrader is a reasonable alternative for event-driven order/portfolio simulations**, particularly where explicit order lifecycle and broker behavior matter, but its project release history appears much quieter and its GPL-3.0 license needs an explicit compatibility decision. Neither engine supplies point-in-time fundamentals/news/universes or makes current historical bars into survivorship-free data.

This is a tooling review only. No live or historical backtest was run. No package was installed and no provider/API was called.

## What exists locally

The checkout at `screener/` is partial and has no `.git`, `.github` workflow tree, or full archive of daily snapshots. `screener/pyproject.toml` currently requires Python >=3.11, NumPy, pandas, pandas-market-calendars, requests, tqdm and yfinance; `requirements.txt` just installs the project and pytest. Neither `vectorbt`, `backtrader`, `yfinance`, nor `pytest` is importable in the inspected Python environment; pandas is present. This is a **local-checkout/runtime absence**, not evidence that these are absent from the upstream GitHub repository or that its workflow lacks dependencies.

The code presently includes daily signal/ranking logic (`src/screener/strategies/active.py`, `mechanical_bull.py`) and a price collector (`src/screener/bulk_prices.py`). The latter requests Alpaca daily bars with `adjustment=split`, requires a fresh Yahoo quote for its latest close/volume check, and saves a bounded history. That is useful price infrastructure, but not a research-grade backtest dataset: current visible implementation does not retrieve dividend-adjusted total-return series, PIT/delisted symbol histories, historical universe membership, or historical versions of fundamental/news fields. Project goals explicitly state past ticker lists and point-in-time facts must be preserved and that a 3–12 month backtest cannot be claimed until historical records and later outcomes exist (`docs/SCREENER_GOALS.md`).

No Actions workflow files are present in this partial checkout, so repository workflow minutes/runtime cannot be estimated from configuration. Vectorbt's vectorized pandas/NumPy/Numba approach is likely a better fit for short CI jobs that screen many parameter combinations; actual runtime and memory must be measured on a frozen, representative data fixture. Backtrader iterates events/orders and should be benchmarked only on the finalists. These are architectural expectations, not measured timings. Avoid full parameter grids in Actions; save reproducible runs/artifacts and reserve the full robustness suite for an explicitly budgeted job.

## Comparison

| Area | vectorbt (community package) | Backtrader |
|---|---|---|
| Best fit | Fast vectorized signal and parameter research; pandas/NumPy data, with Numba and optional Rust acceleration. Portfolio can be simulated from signals, orders or custom order callbacks. | Event-driven daily/intraday feeds, strategy callbacks, broker/order lifecycle, commission/slippage settings, bracket/OCO orders and analyzers. |
| Portfolio realism | Supports cash, fees, slippage, sizing and shared/grouped portfolios. Signal helpers are convenient for independent per-symbol tests; cross-sectional top-N selection, cash competition, turnover limits and portfolio constraints should use one portfolio simulation/custom order function. | Natural expression of shared cash, order sequencing, position sizing and order state. Still only as realistic as supplied bars and broker rules; daily bars cannot reveal intraday path. |
| Timing hazards | Signals must be shifted to the first executable timestamp after their inputs become known. A close-derived signal paired with same-close fill is lookahead unless the data/signals were known before that close or a closing-auction rule is modeled explicitly. | Default market orders created after a completed bar execute at next bar open, matching a close-known signal. Cheat-on-close/open modes intentionally change timing and can create lookahead if used casually. |
| Costs/stops | `fees` and `slippage` are parameters, and stop behavior has configurable execution assumptions. Calibrate costs to liquidity/turnover, include entry and exit, and test adverse cost scenarios. If daily OHLC crosses both stop and target, the intraday order is unknown: use conservative tie-breaking or finer bars. | Broker supports percentage/fixed commission and slippage controls; market/stop orders generally execute on next available/open, with documented OHLC approximations. Slippage matching/capping defaults matter. If both stop and target are reachable in one daily bar, use an adverse assumption or finer data; order engine cannot infer the path. |
| Licensing | Official upstream says Apache-2.0 plus Commons Clause (“fair-code”): free for use, but restrictions apply to selling a product/service whose value substantially derives from the software. Optional dependencies may have other terms. Review exact license and commercial/internal distribution plans before adopting. | Upstream identifies GPL-3.0. Copyleft obligations can affect distribution; obtain a project-specific legal review if this is embedded/distributed in a proprietary product. |
| Maintenance evidence | Official release page shows recent 1.1.1 / 1.1.0 releases and recent API/docs/packaging work, which is positive evidence of active maintenance as of the review. | Official changelog records release 1.9.78.123 on 2023-04-19; this suggests a slower cadence. Do not infer abandonment, but validate Python/pandas compatibility and test current issues before choosing it. |
| Additional dependency/runtime | More dependencies than the current minimal project: at minimum vectorbt's numerical stack includes NumPy, pandas and Numba, with optional Rust engine and integrations. Pin versions and check install/build behavior on the exact GitHub runner. | Pure Python core is comparatively lightweight; plotting/data connectors may add optional dependencies. Test exact Python/pandas versions and avoid installing plotting extras in CI unless needed. |

## Data and validity requirements before backtesting

1. **Build an immutable, dated daily universe.** Every date must include eligible tickers, ticker changes, IPO entry dates, delistings, suspensions and selection/screen inputs as actually known at that time. A present-day ticker list creates survivorship and lookahead bias. Keep delisted securities through their final return and explicit delisting/cash-out outcome. Never backfill current company/news/earnings/fundamental facts into past snapshots.
2. **Use point-in-time features.** Fundamentals need publication/availability timestamps and vintage values; news and earnings need actual publication/announcement timestamps. The signal timestamp must be later than all feature availability timestamps. Store source and as-of time rather than only current snapshot values.
3. **Choose price convention deliberately.** The current Alpaca seed requests split-adjusted bars. Official Alpaca documentation distinguishes split-only adjustment from dividend and combined adjustment. Split-adjusted OHLCV is useful for indicators across splits but does not provide dividend-reinvested total returns. Prefer raw executable prices plus explicit corporate-action cash/share flows, or a clearly defined total-return series for performance. Check spin-offs, mergers, symbol changes and delisting proceeds, too. Avoid mixing adjusted entry prices with raw fills.
4. **Freeze timing and order rules.** For end-of-day screens, compute on data available after close and execute no earlier than next session open by default. Define rebalance schedule, opening gaps, partial fills/volume limits, cash allocation, tie-breaks, stale prices, missing bars, halts and fractional-share policy. Daily OHLC stops need a conservative rule when both target/stop levels are hit.
5. **Report costs and portfolio metrics.** Include commissions/fees, spread/slippage, liquidity caps and sensitivity runs. Test the actual top-N portfolio with cash constraints, sector/position limits, turnover and overlap; separately test each signal's predictive behavior. A signal-only return series is not a realizable portfolio result. Compare with an appropriate benchmark, report drawdown/turnover/exposure and out-of-sample results, and avoid repeated tuning on the holdout.

The existing strategy functions should first be refactored to a deterministic interface that accepts one as-of date and emits ranked intents plus the exact source columns used. Then add a small dated fixture proving signal timestamps and next-open orders. Historical outcome testing should remain blocked until the PIT universe and feature archives are sufficiently complete; the screen goals already make that limitation explicit.

## Actual checks performed

- Read `screener/AGENTS.md` and `screener/docs/RESEARCH_SOURCE_QUALITY.md` as required.
- Inspected project dependencies, strategy modules, price collector, goals and local file inventory.
- Checked import availability with `importlib.util.find_spec`: vectorbt, backtrader, yfinance and pytest absent; pandas present.
- Attempted `cd screener && python -m pytest -q`; it did not run because this runtime has no pytest module (`No module named pytest`). No test passed or failed; this is an environment limitation.
- No conceptual trade smoke test was useful because neither candidate engine is installed. No strategy/backtest was executed.

## Official primary sources consulted

Each source below is an official project/API page. Search references are included to preserve the retrieval receipts.

- Vectorbt repository and current license summary: https://github.com/polakowo/vectorbt — `turn594search0`, `turn594search4`.
- Vectorbt license and Commons Clause text: https://github.com/polakowo/vectorbt/blob/master/LICENSE.md — `turn594search2`, `turn594search3`.
- Vectorbt release history: https://github.com/polakowo/vectorbt/releases — `turn597search0`.
- Vectorbt docs: portfolio API (fees/slippage/signals/orders): https://vectorbt.dev/api/portfolio/base/ — `turn595search2`, `turn594search27`.
- Vectorbt docs: installation, features, and upgrade/community vs PRO: https://vectorbt.dev/getting-started/installation/ ; https://vectorbt.dev/getting-started/features/ ; https://vectorbt.dev/getting-started/upgrade/ — `turn597search45`, `turn594search33`, `turn594search17`.
- Backtrader repository/license: https://github.com/mementum/backtrader — repository metadata surfaced as `turn595search4` (GPL-3.0).
- Backtrader changelog/release record: https://github.com/mementum/backtrader/blob/master/changelog.txt — `turn597search1`, `turn597search2`.
- Backtrader docs: order timing/execution: https://www.backtrader.com/docu/order-creation-execution/order-creation-execution/ — `turn595search3`.
- Backtrader docs: broker commission/slippage: https://www.backtrader.com/docu/broker/ ; https://www.backtrader.com/docu/slippage/slippage/ — `turn594search8`, `turn595search10`.
- Alpaca official historical bars API: https://docs.alpaca.markets/us/reference/stockbars — `turn597search8`.
