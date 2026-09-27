from __future__ import annotations

from pathlib import Path

import pandas as pd


def robinhood(ticker: str) -> str:
    return f"[{ticker}](https://robinhood.com/stocks/{ticker})"


def write_pick_report(runs: pd.DataFrame, picks: pd.DataFrame, snapshot_type: str, path: Path) -> None:
    lines = [f"# {snapshot_type.title()} Screener Picks", ""]
    for row in runs.itertuples(index=False):
        strategy = str(row.strategy_id)
        selected = picks[picks["strategy_id"].eq(strategy)].copy()
        links = ", ".join(robinhood(str(x)) for x in selected["ticker"].tolist()) if len(selected) else "NO PICKS"
        lines.append(f"- **{strategy}:** {links}")
    lines.extend(["", f"Signal date: {runs.iloc[0]['signal_date']}", f"Entry session: {runs.iloc[0]['entry_session']}"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

