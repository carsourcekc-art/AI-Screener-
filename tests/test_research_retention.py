import importlib.util
import gzip
import json
import os
from pathlib import Path
import shutil

import pandas as pd
import pytest

from screener.research import add_vwap_fields, discovery_values, merge_useful, retain_research_rows, save_checkpoint


def test_six_hundred_rows_survive_two_hundred_missing_details():
    base = pd.DataFrame({"Ticker": [f"T{i}" for i in range(600)], "Price": 3.0})
    details = pd.DataFrame({"Ticker": [f"T{i}" for i in range(400)], "News Title": "Useful story", "Future Field": 7.0})
    out = retain_research_rows(base, details, "2026-10-15")
    assert len(out) == 600
    assert out["News Title"].notna().sum() == 0
    assert out["News Unresolved Candidates"].notna().sum() == 400
    assert json.loads(out.loc[out["News Unresolved Candidates"].notna(), "News Unresolved Candidates"].iloc[0])[0]["title"] == "Useful story"
    assert out["Future Field"].notna().sum() == 400
    assert out["Price"].eq(3).all()


def test_blanks_do_not_erase_zero_false_or_earlier_populated_fields():
    old = pd.DataFrame([{"Ticker": "TEST", "Price": 3, "Extra": 0, "Flag": False, "News Title": "Saved news"}])
    newer = pd.DataFrame([{"Ticker": "TEST", "Price": None, "Extra": "", "Flag": None, "News Title": ""}])
    result = merge_useful(old, newer).iloc[0]
    assert result["Price"] == 3
    assert result["Extra"] == 0
    assert not result["Flag"]
    assert result["News Title"] == "Saved news"


def test_partial_rows_outside_old_filters_are_retained():
    frame = pd.DataFrame([
        {"Ticker": "TEST", "Country": "", "Price": 3, "Shares Float": None},
        {"Ticker": "OTHER", "Country": "Canada", "Price": 3, "Performance (Week)": -20},
    ])
    assert len(retain_research_rows(frame, pd.DataFrame(), "2026-10-15")) == 2
    with pytest.raises(ValueError, match="Duplicate"):
        merge_useful(frame, pd.concat([frame, frame]))
    assert merge_useful(frame, pd.DataFrame([{"Ticker": "<error>"}]))["Ticker"].nunique() == 2


def test_stale_quote_is_saved_without_becoming_current_price():
    record = {"status": "COMPLETE", "session": "2026-10-15", "source": "test",
              "collected_utc": "2026-10-15T23:00:00Z", "reported_total": 1,
              "quotes": [{"symbol": "TEST", "exchange": "NMS", "shortName": "Test Co",
                          "regularMarketPrice": 3, "regularMarketTime": 1792008000}]}
    result = discovery_values(record, "2026-10-15")
    assert result["Price"].isna().all()
    assert result["Source Quote Price"].iloc[0] == 3
    assert result["Company"].iloc[0] == "Test Co"


def test_checkpoint_combines_partial_batches_and_preserves_extra_columns(tmp_path):
    path = tmp_path / "checkpoint.csv"
    save_checkpoint(path, pd.DataFrame([{"Yahoo Ticker": "AAA", "Price": 3, "Extra": 9}]))
    save_checkpoint(path, pd.DataFrame([{"Yahoo Ticker": "BBB", "Price": 4}]))
    save_checkpoint(path, pd.DataFrame([{"Yahoo Ticker": "AAA", "News Title": "New story"}]))
    saved = pd.read_csv(path).set_index("Ticker")
    assert len(saved) == 2
    assert saved.at["AAA", "Extra"] == 9
    assert saved.at["AAA", "News Title"] == "New story"
    assert saved.at["BBB", "Price"] == 4


def test_interrupted_real_entrypoint_publishes_all_selected_basic_and_finished_fields(tmp_path, monkeypatch):
    repo = Path(__file__).parents[1]
    spec = importlib.util.spec_from_file_location("run_research_test", repo / "scripts/run_research.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for path in ("config/research.json", "docs/reference/finviz_reference.json", "docs/reference/research_export_schema.json"):
        dest = tmp_path / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / path, dest)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "latest_completed_session", lambda: pd.Timestamp("2026-10-15"))
    monkeypatch.setenv("GITHUB_RUN_ID", "retention-test")
    monkeypatch.setattr(module.sys, "argv", ["run_research.py", "--target", "3"])
    def simulate(command, **kwargs):
        if "compact_discovery.py" in command[1]:
            out = Path(command[command.index("--output") + 1])
            out.write_text(json.dumps({"status": "COMPLETE", "session": "2026-10-15",
                "source": "fixture", "collected_utc": "2026-10-15T23:00:00Z", "reported_total": 3,
                "quotes": [{"symbol": t, "shortName": t, "exchange": "NMS", "regularMarketPrice": 3,
                            "regularMarketTime": 1792094400} for t in ["AAA", "BBB", "CCC"]]}))
        else:
            save_checkpoint(kwargs["env"]["SCREENER_RESEARCH_CHECKPOINT"], pd.DataFrame([
                {"Yahoo Ticker": "AAA", "Price": 3, "Data Date": "2026-10-15", "Extra Field": 7, "Performance (Week)": 0},
                {"Yahoo Ticker": "BBB", "News Title": "Verified story"}]))
            raise RuntimeError("optional stage deadline")
    monkeypatch.setattr(module, "run_supervised", simulate)
    module.main()
    root = tmp_path / "outputs/research/2026-10-15/retention-test"
    saved = pd.read_csv(root / "extended.csv").set_index("Ticker")
    assert set(saved.index) == {"AAA", "BBB", "CCC"}
    assert saved.at["AAA", "Extra Field"] == 7
    assert saved.at["AAA", "Price History Status"] == "COLLECTED"
    assert pd.isna(saved.at["BBB", "News Title"])
    assert json.loads(saved.at["BBB", "News Rejected Associations"])[0]["title"] == "Verified story"
    assert len(pd.read_csv(root / "screener.csv")) == 3
    display = pd.read_csv(root / "finviz.csv", dtype=str, keep_default_na=False)
    assert len(display.columns) == 72
    assert display["Ticker"].tolist() == saved.index.tolist()
    assert display.set_index("Ticker").at["AAA", "Price"] == "3.00"
    details = pd.read_csv(root / "screener_details.csv").set_index("Ticker")
    assert details.at["AAA", "Extra Field"] == 7
    receipt = json.loads((root / "source_delivery.json").read_text())
    assert receipt["primary_csv"] == "finviz.csv"
    assert receipt["details_csv"] == "screener_details.csv"
    health = json.loads((root / "health.json").read_text())
    assert health["status"] == "PARTIAL"
    assert health["collector_completed"] is False
    assert health["collector_error"]["error_type"] == "RuntimeError"
    assert "manifest.json" in {p.name for p in root.iterdir()}


def test_vwap_fields_use_only_accepted_same_session_source_bars(tmp_path):
    path = tmp_path / "source_current_bars.json.gz"
    payload = {
        "session": "2026-10-15",
        "bars": {
            "AAA": {"bar": {"t": "2026-10-15T20:00:00Z", "c": 12, "vw": 10}},
            "BBB": {"bar": {"t": "2026-10-15T20:00:00Z", "c": 8, "vw": 10}},
            "CCC": {"bar": {"t": "2026-10-15T20:00:00Z", "c": 8, "vw": 10}},
        },
    }
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle)
    frame = pd.DataFrame({"Ticker": ["AAA", "BBB", "CCC"], "VWAP Distance %": [None, None, 99]})

    result = add_vwap_fields(frame, path, ["AAA", "BBB"], "2026-10-15").set_index("Ticker")

    assert result.at["AAA", "VWAP"] == 10
    assert result.at["AAA", "VWAP Distance %"] == pytest.approx(20)
    assert result.at["AAA", "VWAP Status"] == "OK"
    assert result.at["BBB", "VWAP Distance %"] == pytest.approx(-20)
    assert result.at["CCC", "VWAP Status"] == "BULK_SOURCE_NOT_ACCEPTED"
    assert result.at["CCC", "VWAP Distance %"] == 99


def test_vwap_fields_reject_wrong_session_and_unavailable_vwap(tmp_path):
    path = tmp_path / "source_current_bars.json.gz"
    payload = {
        "session": "2026-10-15",
        "bars": {
            "AAA": {"bar": {"t": "2026-10-14T20:00:00Z", "c": 12, "vw": 10}},
            "BBB": {"bar": {"t": "2026-10-15T20:00:00Z", "c": 12, "vw": 0}},
        },
    }
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle)
    frame = pd.DataFrame({"Ticker": ["AAA", "BBB"]})

    result = add_vwap_fields(frame, path, ["AAA", "BBB"], "2026-10-15").set_index("Ticker")

    assert pd.isna(result.at["AAA", "VWAP"])
    assert result.at["AAA", "VWAP Status"] == "INVALID_OR_WRONG_SESSION_BAR"
    assert pd.isna(result.at["BBB", "VWAP Distance %"])
    assert result.at["BBB", "VWAP Status"] == "INVALID_OR_WRONG_SESSION_BAR"
