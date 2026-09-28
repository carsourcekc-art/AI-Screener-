# Ongoing Strategy Groups

These are ongoing daily lanes. Each new GitHub screener file feeds all three;
the system must not repeat the market-data scrape for each lane.

## 1. Current benchmark list

- Run the frozen production strategies on every new GitHub daily file.
- Show each strategy's picks and results separately.
- Keep demoted strategies as comparison-only historical benchmarks.
- Do not change the frozen strategies just because a challenger has one good day.

## 2. Live Upgrades list

Create one small experimental basket from that same day's candidates:

- Start with benchmark picks and a fixed number of near-misses.
- Combine agreement across strategies, market and sector conditions, and dated
  news or catalyst information.
- Downgrade candidates with dated risk flags or conflicting signals.
- Set the near-miss cutoff and basket size before each test period; show why
  each ticker was upgraded or downgraded.
- Keep this as one concise list, separate from benchmark picks.

## 3. Alpha Lab

- Keep testing challengers against the current benchmarks as new daily files
  and next-session results arrive.
- Use the 68-date archive as a historical starting point, then continue
  building evidence from every new GitHub day. The archive is not the end of
  the test.
- Use discovery dates to develop ideas, validation dates to select candidates,
  and the reserved blind dates once for a final historical check.
- Record each challenger's daily picks before its outcome is known. Compare
  those forward results with the frozen benchmarks and QQQ.
- Keep every challenger separate from production until it passes historical
  checks and enough forward tests.

## Fair comparison

The main goal is higher return than the current benchmarks and QQQ. Also show
win rate, worst day, drawdown, and performance with the biggest winning day
removed, so an isolated jump does not look like a durable edge. Give all
strategies the same daily files, entry/exit rules, and equal-weight basket
method.

AI can summarize saved, dated headlines and explain the experimental ranking.
It cannot invent missing history, use future outcomes to select today's picks,
or rewrite frozen benchmark rules.
