# Strategy Groups

All groups read the same dated GitHub screener file. They do not each scrape
the market again. This keeps experimental work from multiplying the slow live
data collection.

## 1. Current Benchmarks

- Run the frozen production strategies on every new GitHub daily file.
- Keep each strategy's picks and results separate.
- These remain the live baseline until a challenger earns promotion.

## 2. Retired Benchmarks

- Preserve demoted strategies and their historical results.
- Run them against new daily files as comparison-only strategies when their
  inputs are available.
- Never let a retired strategy replace a current benchmark on its own.

## 3. Live Upgrades

Create one small experimental basket from the day's combined candidates:

- Include current picks and a defined number of near-misses from each benchmark.
- Promote agreement across strategies, strong market/sector conditions, and
  useful, dated catalysts.
- Downgrade candidates with dated risk flags, weak context, or conflicting
  signals.
- Set the near-miss cutoff and basket size before the run. Explain each change.
- Keep this list separate from production picks until it passes the same tests.

AI may summarize dated news and explain the ranking. It must not invent missing
history, change frozen strategy rules, or use future outcomes.

## 4. Strategy Builder

- Use discovery dates to find and test new strategies.
- Use validation dates to choose which candidates deserve a final test.
- Use an advanced model for the scheduled research review; keep daily scoring
  automatic and inexpensive.
- Keep every candidate separate from the current benchmarks until it passes
  validation, blind testing, and forward testing.

## How to compare strategies

The main goal is higher return than the existing benchmarks and QQQ. Also show
win rate, worst day, drawdown, and results with the biggest winning day removed.
This makes it clear whether a high average came from a repeatable edge or one
unusual winner. Use the same dates, entry rules, and equal-weight basket method
for every strategy.
