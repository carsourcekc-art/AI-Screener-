from pathlib import Path
import shutil

import pandas as pd
import pytest

from screener.calendar import next_session
from screener.canonical import canonicalize
from screener.runner import run_snapshot
from screener.scoring import score_pending
from screener.schema import validate_frame
from screener.morning import build_morning_snapshot


FIXTURE = Path(__file__).parent / "fixtures/924smcolab.csv"


def _project_root(tmp_path: Path) -> Path:
    for relative in ["data/ledgers", "outputs/latest", "state"]:
        (tmp_path / relative).mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_market_calendar_skips_thanksgiving() -> None:
    assert next_session("2026-11-25") == pd.Timestamp("2026-11-27")


def test_schema_rejects_missing_required_column() -> None:
    frame = pd.read_csv(FIXTURE, nrows=3)
    with pytest.raises(ValueError, match="Insider Transactions"):
        validate_frame(frame.drop(columns=["Insider Transactions"]))


def test_saved_924_regression_and_immutable_rerun(tmp_path: Path) -> None:
    root = _project_root(tmp_path)
    source = root / "924smcolab.csv"
    shutil.copy2(FIXTURE, source)
    canonical, _ = canonicalize(source, "EVENING")
    assert canonical["Entry_Session"].iloc[0] == pd.Timestamp("2026-09-25")

    runs, picks = run_snapshot(source, root, "EVENING")
    by_strategy = {
        strategy: group.sort_values("rank")["ticker"].tolist()
        for strategy, group in picks.groupby("strategy_id")
    }
    assert by_strategy.get("V3R18-0213", []) == []
    assert by_strategy["V3R17-0313"] == ["WTI"]
    assert by_strategy["V3R8-1073"] == ["ENR", "EAF", "EBS"]
    assert by_strategy["MECHANICAL_BULL_V6_BUY"] == ["VFF", "OLLI", "MH"]
    assert len(runs) == 7

    rerun_runs, rerun_picks = run_snapshot(source, root, "EVENING")
    assert len(rerun_runs) == 7
    assert len(rerun_picks) == len(picks)
    assert len(pd.read_csv(root / "data/ledgers/runs.csv")) == 7


def test_scoring_keeps_zero_pick_as_zero(tmp_path: Path) -> None:
    root = _project_root(tmp_path)
    source = root / "924smcolab.csv"
    shutil.copy2(FIXTURE, source)
    run_snapshot(source, root, "EVENING")

    def prices(symbols: list[str], session: str):
        return {symbol: ((100.0, 101.0) if symbol == "QQQ" else (10.0, 11.0)) for symbol in symbols}

    _, results = score_pending(root, price_provider=prices, completed_through="2026-09-25")
    leader = results[results["strategy_id"].eq("V3R18-0213")].iloc[0]
    bull = results[results["strategy_id"].eq("MECHANICAL_BULL_V6_BUY")].iloc[0]
    assert float(leader["strategy_return_pct"]) == 0.0
    assert float(bull["strategy_return_pct"]) == pytest.approx(10.0)
    assert float(bull["qqq_return_pct"]) == pytest.approx(1.0)
    assert float(bull["edge_pct"]) == pytest.approx(9.0)


def test_morning_overlay_saves_actionable_snapshot_prices(tmp_path: Path) -> None:
    evening = pd.read_csv(FIXTURE, nrows=2)
    evening_path = tmp_path / "evening.csv"
    morning_path = tmp_path / "morning.csv"
    evening.to_csv(evening_path, index=False)
    index = pd.DatetimeIndex(["2026-09-25 09:30", "2026-09-25 09:55"], tz="America/New_York")

    def bars(symbols: list[str]):
        result = {}
        for symbol in symbols:
            start = 100.0 if symbol == "QQQ" else 27.0
            result[symbol] = pd.DataFrame(
                {"Open": [start, start + 0.1], "Close": [start + 0.1, start + 0.2], "Volume": [1000, 1200]},
                index=index,
            )
        return result

    result = build_morning_snapshot(
        evening_path,
        morning_path,
        bars_provider=bars,
        now=pd.Timestamp("2026-09-25 09:56", tz="America/New_York"),
    )
    assert result["Snapshot Type"].eq("MORNING").all()
    assert result["Data Date"].eq("2026-09-25").all()
    assert result["Snapshot Price"].notna().all()
    assert result["QQQ Snapshot Price"].eq(100.2).all()
    assert result["Performance (4 Hours) Source"].eq("Prior completed regular-session last 4 hours").all()
