# Automated Screener Conversation Setup

All conversations stay inside the same ChatGPT project and use this repository
as the durable source of truth. Production strategies remain frozen until a
challenger passes backtest, holdback, and forward-validation gates.

| Conversation | Recommended model | Role |
|---|---|---|
| System Build | GPT-6 Sol High | Architecture, automation, fixes, and master status |
| Daily Evening Screener | GPT-6 Luna Medium | Evening picks and short run summary |
| Daily Morning Screener | GPT-6 Luna Medium | Morning picks and short run summary |
| Daily Performance | GPT-6 Sol Medium | Score completed runs and compare with QQQ |
| Alpha Lab | GPT-6 Sol High | Weekly challenger research; never edit production directly |
| Backtest Audit | GPT-6 Sol High | Leakage checks, holdbacks, and consistency metrics |
| Weekly System Review | GPT-6 Astra High | Review the complete system and propose prioritized improvements |

## Automation ownership

- GitHub Actions collects data, freezes picks, scores results, and stores ledgers.
- Routine ChatGPT tasks summarize existing outputs; they do not recreate data.
- Weekly research may create challengers in separate research outputs.
- Only an audited promotion changes the frozen production strategy list.
- Brokerage execution remains approval-only until explicitly enabled after
  sufficient forward validation.

## Shared operating rules

- Evening and morning snapshots remain separate.
- Never use outcome data when selecting picks.
- Never insert current float, news, earnings, insider, or extended-hours data
  into an older date.
- Keep Finviz and GitHub source results separate during the transition.
- Report missing fields and failed runs instead of silently filling values.
