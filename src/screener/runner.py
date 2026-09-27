from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path

import pandas as pd

from .canonical import canonicalize
from .ledger import atomic_csv, atomic_json, read_csv, read_json
from .report import write_pick_report
from .strategies import run_alpha_strategies, select_tiers


RUN_COLUMNS = [
    "run_id",
    "snapshot_type",
    "snapshot_timestamp_et",
    "signal_date",
    "entry_session",
    "entry_method",
    "csv_filename",
    "csv_sha256",
    "strategy_id",
    "tier",
    "picks_count",
    "status",
    "frozen_at_utc",
    "regime",
    "top_sectors",
    "qqq_entry_reference",
]

PICK_COLUMNS = [
    "run_id",
    "snapshot_type",
    "signal_date",
    "entry_session",
    "entry_method",
    "strategy_id",
    "tier",
    "ticker",
    "rank",
    "score",
    "sector",
    "entry_reference_price",
    "qqq_entry_reference",
    "csv_filename",
    "csv_sha256",
    "frozen_at_utc",
]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _timestamp(raw: pd.DataFrame) -> str:
    if "Snapshot Timestamp ET" in raw and raw["Snapshot Timestamp ET"].notna().any():
        return str(raw["Snapshot Timestamp ET"].dropna().iloc[0])
    if "Run Timestamp ET" in raw and raw["Run Timestamp ET"].notna().any():
        return str(raw["Run Timestamp ET"].dropna().iloc[0])
    return pd.Timestamp.now(tz="America/New_York").isoformat()


def _result_frame(frame: pd.DataFrame, score_column: str) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=["Ticker", "Sector", "Rank", "Score", "Entry_Reference_Price", "QQQ_Entry_Reference"])
    result = pd.DataFrame(index=frame.index)
    result["Ticker"] = frame["Ticker"]
    result["Sector"] = frame["Sector"]
    result["Rank"] = frame.get("Rank", pd.Series(range(1, len(frame) + 1), index=frame.index))
    result["Score"] = frame.get(score_column, pd.Series("", index=frame.index))
    result["Entry_Reference_Price"] = frame.get("Entry_Reference_Price", pd.Series("", index=frame.index))
    result["QQQ_Entry_Reference"] = frame.get("QQQ_Entry_Reference", pd.Series("", index=frame.index))
    return result


def run_snapshot(csv_path: str | Path, root: str | Path, snapshot_type: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    path = Path(csv_path).resolve()
    root_path = Path(root).resolve()
    canonical, raw = canonicalize(path, snapshot_type)
    kind = str(canonical["Snapshot_Type"].iloc[0])
    signal_date = str(canonical["Run_Date"].iloc[0].date())
    entry_session = str(canonical["Entry_Session"].iloc[0].date())
    file_hash = _sha256(path)
    run_id = hashlib.sha256(f"{kind}|{signal_date}|{file_hash}".encode()).hexdigest()[:20]
    runs_path = root_path / "data/ledgers/runs.csv"
    picks_path = root_path / "data/ledgers/picks.csv"
    existing_runs = read_csv(runs_path, RUN_COLUMNS)
    existing_picks = read_csv(picks_path, PICK_COLUMNS)

    same_slot = existing_runs[
        existing_runs["snapshot_type"].eq(kind) & existing_runs["signal_date"].eq(signal_date)
    ]
    if len(same_slot):
        if same_slot["csv_sha256"].eq(file_hash).all():
            ids = set(same_slot["run_id"])
            return same_slot.copy(), existing_picks[existing_picks["run_id"].isin(ids)].copy()
        raise RuntimeError(f"Immutable {kind} run already exists for {signal_date}")

    alpha = run_alpha_strategies(canonical)
    streak_path = root_path / "state/mechanical_bull_sector_streak.json"
    all_streaks = read_json(streak_path, {"EVENING": {}, "MORNING": {}})
    previous = Counter(dict(all_streaks.get(kind, {})))
    mb_tiers, new_streak, audit = select_tiers(canonical, previous)
    all_streaks[kind] = dict(new_streak)

    outputs: dict[str, tuple[str, pd.DataFrame, str]] = {}
    for strategy_id, selected in alpha.items():
        outputs[strategy_id] = ("ALPHA", _result_frame(selected, "Score"), "Score")
    for tier, selected in mb_tiers.items():
        strategy_id = f"MECHANICAL_BULL_V6_{tier}"
        outputs[strategy_id] = (tier, _result_frame(selected, "CMS"), "CMS")

    frozen_at = datetime.now(timezone.utc).isoformat()
    entry_method = "SNAPSHOT_PRICE" if kind == "MORNING" else "NEXT_SESSION_OPEN"
    run_rows: list[dict] = []
    pick_rows: list[dict] = []
    for strategy_id, (tier, selected, _) in outputs.items():
        run_rows.append(
            {
                "run_id": run_id,
                "snapshot_type": kind,
                "snapshot_timestamp_et": _timestamp(raw),
                "signal_date": signal_date,
                "entry_session": entry_session,
                "entry_method": entry_method,
                "csv_filename": path.name,
                "csv_sha256": file_hash,
                "strategy_id": strategy_id,
                "tier": tier,
                "picks_count": len(selected),
                "status": "PENDING_SCORE",
                "frozen_at_utc": frozen_at,
                "regime": audit["Regime"] if strategy_id.startswith("MECHANICAL_BULL") else "",
                "top_sectors": audit["Top_Sectors"] if strategy_id.startswith("MECHANICAL_BULL") else "",
                "qqq_entry_reference": pd.to_numeric(canonical["QQQ_Entry_Reference"], errors="coerce").dropna().iloc[0]
                if pd.to_numeric(canonical["QQQ_Entry_Reference"], errors="coerce").notna().any()
                else "",
            }
        )
        for item in selected.itertuples(index=False):
            pick_rows.append(
                {
                    "run_id": run_id,
                    "snapshot_type": kind,
                    "signal_date": signal_date,
                    "entry_session": entry_session,
                    "entry_method": entry_method,
                    "strategy_id": strategy_id,
                    "tier": tier,
                    "ticker": item.Ticker,
                    "rank": item.Rank,
                    "score": item.Score,
                    "sector": item.Sector,
                    "entry_reference_price": item.Entry_Reference_Price,
                    "qqq_entry_reference": item.QQQ_Entry_Reference,
                    "csv_filename": path.name,
                    "csv_sha256": file_hash,
                    "frozen_at_utc": frozen_at,
                }
            )

    new_runs = pd.DataFrame(run_rows, columns=RUN_COLUMNS)
    new_picks = pd.DataFrame(pick_rows, columns=PICK_COLUMNS)
    atomic_csv(pd.concat([existing_runs, new_runs], ignore_index=True), runs_path)
    atomic_csv(pd.concat([existing_picks, new_picks], ignore_index=True), picks_path)
    atomic_json(all_streaks, streak_path)
    write_pick_report(new_runs, new_picks, kind, root_path / f"outputs/latest/{kind.lower()}_picks.md")
    return new_runs, new_picks
