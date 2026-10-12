from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

from .calendar import current_session
from .profiles import load_settings
from .yahoo_requests import PacedYahooClient

ET = "America/New_York"


def _symbol_frame(download: pd.DataFrame, symbol: str) -> pd.DataFrame:
    if download.empty:
        return pd.DataFrame()
    if isinstance(download.columns, pd.MultiIndex):
        if symbol in download.columns.get_level_values(0):
            frame = download[symbol].copy()
        elif symbol in download.columns.get_level_values(1):
            frame = download.xs(symbol, axis=1, level=1).copy()
        else:
            return pd.DataFrame()
    else:
        frame = download.copy()
    frame = frame.dropna(how="all")
    if frame.empty:
        return frame
    index = pd.DatetimeIndex(frame.index)
    if index.tz is None:
        index = index.tz_localize("UTC")
    frame.index = index.tz_convert(ET)
    return frame


def download_intraday(symbols: list[str]) -> dict[str, pd.DataFrame]:
    result: dict[str, pd.DataFrame] = {}
    unique = sorted(set(symbols))
    settings = load_settings(Path(__file__).resolve().parents[2] / "config/system.json")
    client = PacedYahooClient(yf, settings["request_policy"])
    client.set_detail_priority(unique)
    for start in range(0, len(unique), 40):
        batch = unique[start : start + 40]
        downloaded = client.download(
            batch,
            period="2d",
            interval="5m",
            prepost=True,
            auto_adjust=False,
            actions=False,
            group_by="ticker",
            threads=False,
            progress=False,
        )
        for symbol in batch:
            frame = _symbol_frame(downloaded, symbol)
            if not frame.empty:
                result[symbol] = frame
    return result


def build_morning_snapshot(
    evening_csv: str | Path,
    output_csv: str | Path,
    bars_provider: Callable[[list[str]], dict[str, pd.DataFrame]] = download_intraday,
    now: pd.Timestamp | None = None,
) -> pd.DataFrame:
    source = Path(evening_csv)
    output = Path(output_csv)
    frame = pd.read_csv(source, low_memory=False, encoding_errors="replace")
    now_et = now if now is not None else pd.Timestamp.now(tz=ET)
    if now_et.tzinfo is None:
        now_et = now_et.tz_localize(ET)
    else:
        now_et = now_et.tz_convert(ET)
    session = current_session(now_et)
    symbols = frame["Ticker"].fillna("").astype(str).str.upper().tolist()
    bars = bars_provider(symbols + ["QQQ"])

    qqq_price = np.nan
    qqq_frame = bars.get("QQQ", pd.DataFrame())
    if not qqq_frame.empty:
        qqq_today = qqq_frame[qqq_frame.index.date == session.date()]
        qqq_today = qqq_today[qqq_today.index <= now_et]
        if not qqq_today.empty:
            qqq_price = float(pd.to_numeric(qqq_today["Close"], errors="coerce").dropna().iloc[-1])

    snapshot_price: list[float] = []
    snapshot_open: list[float] = []
    snapshot_volume: list[float] = []
    snapshot_change: list[float] = []
    snapshot_gap: list[float] = []
    snapshot_change_open: list[float] = []
    snapshot_rvol: list[float] = []
    statuses: list[str] = []
    elapsed_minutes = max(1.0, min(390.0, (now_et.hour * 60 + now_et.minute) - (9 * 60 + 30)))
    expected_fraction = elapsed_minutes / 390.0

    for index, row in frame.iterrows():
        symbol = str(row["Ticker"]).upper()
        symbol_bars = bars.get(symbol, pd.DataFrame())
        today = symbol_bars[symbol_bars.index.date == session.date()] if not symbol_bars.empty else pd.DataFrame()
        today = today[today.index <= now_et] if not today.empty else today
        regular = today.between_time("09:30", "16:00") if not today.empty else today
        close_values = pd.to_numeric(today.get("Close", pd.Series(dtype=float)), errors="coerce").dropna()
        open_values = pd.to_numeric(regular.get("Open", pd.Series(dtype=float)), errors="coerce").dropna()
        volume_values = pd.to_numeric(regular.get("Volume", pd.Series(dtype=float)), errors="coerce").fillna(0)
        latest = float(close_values.iloc[-1]) if len(close_values) else np.nan
        opened = float(open_values.iloc[0]) if len(open_values) else np.nan
        volume = float(volume_values.sum()) if len(volume_values) else np.nan
        prior_close = pd.to_numeric(pd.Series([row.get("Price")]), errors="coerce").iloc[0]
        average_volume = pd.to_numeric(pd.Series([row.get("Average Volume")]), errors="coerce").iloc[0]
        change = ((latest / prior_close) - 1) * 100 if np.isfinite(latest) and np.isfinite(prior_close) and prior_close > 0 else np.nan
        gap = ((opened / prior_close) - 1) * 100 if np.isfinite(opened) and np.isfinite(prior_close) and prior_close > 0 else np.nan
        change_open = ((latest / opened) - 1) * 100 if np.isfinite(latest) and np.isfinite(opened) and opened > 0 else np.nan
        rvol = volume / (average_volume * expected_fraction) if np.isfinite(volume) and np.isfinite(average_volume) and average_volume > 0 else np.nan
        snapshot_price.append(latest)
        snapshot_open.append(opened)
        snapshot_volume.append(volume)
        snapshot_change.append(change)
        snapshot_gap.append(gap)
        snapshot_change_open.append(change_open)
        snapshot_rvol.append(rvol)
        statuses.append("OK" if np.isfinite(latest) else "MISSING_INTRADAY")

    prior_price = pd.to_numeric(frame["Price"], errors="coerce")
    frame["Snapshot Price"] = snapshot_price
    live_price = pd.to_numeric(frame["Snapshot Price"], errors="coerce")
    price_factor = live_price / prior_price
    for column in [
        "Performance (Week)",
        "Performance (Month)",
        "Performance (Quarter)",
        "Performance (Half Year)",
        "Performance (YTD)",
        "Performance (Year)",
        "52-Week High",
        "52-Week Low",
        "From All-Time High %",
        "From All-Time Low %",
    ]:
        if column in frame:
            old_return = pd.to_numeric(frame[column], errors="coerce") / 100.0
            updated = (((1.0 + old_return) * price_factor) - 1.0) * 100.0
            frame[column] = updated.where(updated.notna(), frame[column])
    if "Market Cap" in frame:
        updated_cap = pd.to_numeric(frame["Market Cap"], errors="coerce") * price_factor
        frame["Market Cap"] = updated_cap.where(updated_cap.notna(), frame["Market Cap"])
    frame["Price"] = live_price.where(live_price.notna(), frame["Price"])
    frame["Open"] = pd.Series(snapshot_open).where(pd.Series(snapshot_open).notna(), frame["Open"])
    frame["Volume"] = pd.Series(snapshot_volume).where(pd.Series(snapshot_volume).notna(), frame["Volume"])
    frame["Change"] = pd.Series(snapshot_change).where(pd.Series(snapshot_change).notna(), frame["Change"])
    frame["Gap"] = pd.Series(snapshot_gap).where(pd.Series(snapshot_gap).notna(), frame["Gap"])
    frame["Change from Open"] = pd.Series(snapshot_change_open).where(pd.Series(snapshot_change_open).notna(), frame["Change from Open"])
    frame["Relative Volume"] = pd.Series(snapshot_rvol).where(pd.Series(snapshot_rvol).notna(), frame["Relative Volume"])
    frame["Dollar Volume"] = pd.to_numeric(frame["Price"], errors="coerce") * pd.to_numeric(frame["Volume"], errors="coerce")
    frame["Snapshot Type"] = "MORNING"
    frame["Snapshot Timestamp ET"] = now_et.isoformat()
    frame["Snapshot Status"] = statuses
    frame["Data Date"] = session.strftime("%Y-%m-%d")
    frame["Run Timestamp ET"] = now_et.isoformat()
    frame["QQQ Snapshot Price"] = qqq_price
    frame["Performance (4 Hours) Source"] = "Prior completed regular-session last 4 hours"
    frame["Morning Relative Volume Definition"] = "Intraday volume / expected average volume at elapsed regular-session fraction"
    frame["Source Evening CSV"] = source.name
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    return frame

