from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

from .calendar import latest_completed_session
from .ledger import atomic_csv, read_csv
from .runner import PICK_COLUMNS, RUN_COLUMNS


TICKER_RESULT_COLUMNS = [
    "run_id",
    "snapshot_type",
    "entry_session",
    "entry_method",
    "strategy_id",
    "ticker",
    "entry_price",
    "close_price",
    "return_pct",
    "price_source",
]

STRATEGY_RESULT_COLUMNS = [
    "run_id",
    "snapshot_type",
    "signal_date",
    "entry_session",
    "entry_method",
    "strategy_id",
    "picks_count",
    "strategy_return_pct",
    "qqq_return_pct",
    "edge_pct",
    "status",
]


def _extract_daily(download: pd.DataFrame, ticker: str) -> tuple[float, float] | None:
    if download.empty:
        return None
    try:
        if isinstance(download.columns, pd.MultiIndex):
            if ticker in download.columns.get_level_values(0):
                frame = download[ticker]
            elif ticker in download.columns.get_level_values(1):
                frame = download.xs(ticker, axis=1, level=1)
            else:
                return None
        else:
            frame = download
        frame = frame.dropna(how="all")
        if frame.empty:
            return None
        row = frame.iloc[-1]
        opened = float(row["Open"])
        closed = float(row["Close"])
        if not np.isfinite(opened) or not np.isfinite(closed) or opened <= 0 or closed <= 0:
            return None
        return opened, closed
    except (KeyError, TypeError, ValueError):
        return None


def fetch_daily_prices(tickers: list[str], session: str) -> dict[str, tuple[float, float]]:
    day = pd.Timestamp(session)
    downloaded = yf.download(
        sorted(set(tickers)),
        start=day.strftime("%Y-%m-%d"),
        end=(day + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
        auto_adjust=False,
        actions=False,
        group_by="ticker",
        threads=True,
        progress=False,
    )
    return {ticker: prices for ticker in sorted(set(tickers)) if (prices := _extract_daily(downloaded, ticker)) is not None}


def score_pending(
    root: str | Path,
    price_provider: Callable[[list[str], str], dict[str, tuple[float, float]]] = fetch_daily_prices,
    completed_through: str | pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    root_path = Path(root).resolve()
    runs_path = root_path / "data/ledgers/runs.csv"
    picks_path = root_path / "data/ledgers/picks.csv"
    runs = read_csv(runs_path, RUN_COLUMNS)
    picks = read_csv(picks_path, PICK_COLUMNS)
    ticker_path = root_path / "data/ledgers/ticker_results.csv"
    strategy_path = root_path / "data/ledgers/strategy_results.csv"
    ticker_results = read_csv(ticker_path, TICKER_RESULT_COLUMNS)
    strategy_results = read_csv(strategy_path, STRATEGY_RESULT_COLUMNS)
    if runs.empty:
        return ticker_results, strategy_results

    through = pd.Timestamp(completed_through).normalize() if completed_through is not None else latest_completed_session()
    pending = runs[runs["status"].isin(["PENDING_SCORE", "INCOMPLETE_PRICE"])].copy()
    pending = pending[pd.to_datetime(pending["entry_session"], errors="coerce") <= through]
    if pending.empty:
        return ticker_results, strategy_results

    ticker_rows: list[dict] = []
    strategy_rows: list[dict] = []
    completed_keys: set[tuple[str, str]] = set()
    incomplete_keys: set[tuple[str, str]] = set()

    for (run_id, session), session_runs in pending.groupby(["run_id", "entry_session"], sort=True):
        session_picks = picks[picks["run_id"].eq(run_id)]
        symbols = session_picks["ticker"].tolist() + ["QQQ"]
        prices = price_provider(symbols, session)
        qqq = prices.get("QQQ")
        for run in session_runs.itertuples(index=False):
            key = (run.run_id, run.strategy_id)
            selected = session_picks[session_picks["strategy_id"].eq(run.strategy_id)].copy()
            if run.entry_method == "NEXT_SESSION_OPEN":
                qqq_return = ((qqq[1] / qqq[0]) - 1) * 100 if qqq else np.nan
            else:
                qqq_ref = pd.to_numeric(pd.Series([run.qqq_entry_reference]), errors="coerce").iloc[0]
                qqq_return = ((qqq[1] / qqq_ref) - 1) * 100 if qqq and np.isfinite(qqq_ref) and qqq_ref > 0 else np.nan

            returns: list[float] = []
            local_rows: list[dict] = []
            missing = not np.isfinite(qqq_return)
            for pick in selected.itertuples(index=False):
                daily = prices.get(pick.ticker)
                reference = pd.to_numeric(pd.Series([pick.entry_reference_price]), errors="coerce").iloc[0]
                entry = daily[0] if daily and run.entry_method == "NEXT_SESSION_OPEN" else reference
                close = daily[1] if daily else np.nan
                if not np.isfinite(entry) or not np.isfinite(close) or entry <= 0:
                    missing = True
                    continue
                return_pct = ((close / entry) - 1) * 100
                returns.append(return_pct)
                local_rows.append(
                    {
                        "run_id": run.run_id,
                        "snapshot_type": run.snapshot_type,
                        "entry_session": run.entry_session,
                        "entry_method": run.entry_method,
                        "strategy_id": run.strategy_id,
                        "ticker": pick.ticker,
                        "entry_price": entry,
                        "close_price": close,
                        "return_pct": return_pct,
                        "price_source": "Yahoo daily OHLC",
                    }
                )
            if missing or len(returns) != len(selected):
                incomplete_keys.add(key)
                continue
            strategy_return = float(np.mean(returns)) if returns else 0.0
            ticker_rows.extend(local_rows)
            strategy_rows.append(
                {
                    "run_id": run.run_id,
                    "snapshot_type": run.snapshot_type,
                    "signal_date": run.signal_date,
                    "entry_session": run.entry_session,
                    "entry_method": run.entry_method,
                    "strategy_id": run.strategy_id,
                    "picks_count": len(selected),
                    "strategy_return_pct": strategy_return,
                    "qqq_return_pct": qqq_return,
                    "edge_pct": strategy_return - qqq_return,
                    "status": "COMPLETE",
                }
            )
            completed_keys.add(key)

    if ticker_rows:
        additions = pd.DataFrame(ticker_rows, columns=TICKER_RESULT_COLUMNS)
        ticker_results = additions.copy() if ticker_results.empty else pd.concat([ticker_results, additions], ignore_index=True)
        ticker_results = ticker_results.drop_duplicates(["run_id", "strategy_id", "ticker"], keep="last")
        atomic_csv(ticker_results, ticker_path)
    if strategy_rows:
        additions = pd.DataFrame(strategy_rows, columns=STRATEGY_RESULT_COLUMNS)
        strategy_results = additions.copy() if strategy_results.empty else pd.concat([strategy_results, additions], ignore_index=True)
        strategy_results = strategy_results.drop_duplicates(["run_id", "strategy_id"], keep="last")
        atomic_csv(strategy_results, strategy_path)

    for idx, row in runs.iterrows():
        key = (row["run_id"], row["strategy_id"])
        if key in completed_keys:
            runs.at[idx, "status"] = "SCORED"
        elif key in incomplete_keys:
            runs.at[idx, "status"] = "INCOMPLETE_PRICE"
    atomic_csv(runs, runs_path)
    return ticker_results, strategy_results
