from __future__ import annotations

import ast
import copy
import importlib.util
import json
from pathlib import Path
import subprocess

import pandas as pd
import pytest

from screener.archive import begin_capture, complete_capture, publish_archive, read_archive, write_frame
from screener.profiles import load_settings, evaluate_filters, float_mask, fingerprint, cache_identity, profile_view

ROOT = Path(__file__).resolve().parents[1]


def settings():
    return load_settings(ROOT / "config/system.json")


def candidates():
    # One original candidate, a falling stock, and a larger-float microcap.
    frame = pd.DataFrame({
        "Yahoo Ticker": ["AAA", "BBB", "CCC"], "Ticker": ["AAA", "BBB", "CCC"],
        "Listing Exchange": ["NASDAQ", "NYSE", "NASDAQ"],
        "Country": ["United States"] * 3, "Foreign Issuer Flag": [False] * 3,
        "Market Cap": [200e6, 300e6, 50e6], "Shares Float": [20e6, 30e6, 200e6],
        "Price": [3., 4., 5.], "Average Volume": [200000., 200000., 200000.],
        "Relative Volume": [.7, .4, 1.], "Performance (Week)": [1., -20., 1.],
        "Performance (Month)": [2., -30., 2.], "Dollar Volume": [600000., 800000., 1e6],
        "Working Value": [10., 20., 30.], "Data Date": ["2026-10-07"] * 3,
    })
    for name in ["current", "expanded"]:
        mask, reasons = evaluate_filters(frame, settings()["profiles"][name])
        frame[f"{name.title()} Filter Match"] = mask
        frame[f"{name.title()} Filter Exclusion Reasons"] = reasons
    return frame


def captured(tmp_path):
    frame = candidates()
    universe = pd.DataFrame({"Yahoo Ticker": ["AAA", "BBB", "CCC", "DDD"],
                             "Ticker": ["AAA", "BBB", "CCC", "DDD"],
                             "Security Name": ["Common Stock"] * 4,
                             "Prefilter Exchange": ["NASDAQ", "NYSE", "NASDAQ", "NYSE"]})
    dates = pd.to_datetime(["2026-10-06", "2026-10-07"])
    histories = {symbol: pd.DataFrame({"Open": [2., 3.], "High": [4., 4.], "Low": [1., 2.],
                                       "Close": [3., 3.5], "Volume": [100., 200.]}, index=dates)
                 for symbol in universe["Yahoo Ticker"]}
    context = begin_capture(tmp_path, "2026-10-07", settings(), universe, frame, histories, {}, "offline fixture")
    return complete_capture(context, frame, universe)


def test_current_matches_original_thresholds_and_expanded_retains_rebounds():
    frame = candidates()
    p = settings()["profiles"]["current"]
    original = ((frame["Price"] > 2) & (frame["Average Volume"] > 100000) &
                (frame["Relative Volume"] >= .7) & (frame["Performance (Month)"] > 0) &
                (frame["Performance (Week)"] > -5) & frame["Market Cap"].between(100e6, 10e9) &
                (frame["Shares Float"].isna() | frame["Shares Float"].between(7.5e6, 140e6)) &
                ~frame["Foreign Issuer Flag"])
    actual, _ = evaluate_filters(frame, p)
    pd.testing.assert_series_equal(actual, original, check_names=False)
    assert frame.loc[actual, "Ticker"].tolist() == ["AAA"]
    broad, _ = evaluate_filters(frame, settings()["profiles"]["expanded"])
    assert broad.all()


@pytest.mark.parametrize("field,value,accepted", [
    ("Price", 2., False), ("Average Volume", 100000., False), ("Relative Volume", .7, True),
    ("Performance (Week)", -5., False), ("Performance (Month)", 0., False),
    ("Market Cap", 100e6, True), ("Market Cap", 10e9, True), ("Market Cap", None, False),
    ("Shares Float", 7.5e6, True), ("Shares Float", 140e6, True), ("Shares Float", None, True),
    ("Foreign Issuer Flag", True, False),
])
def test_original_boundary_and_missing_policies(field, value, accepted):
    frame = candidates().iloc[:1].copy()
    frame[field] = value
    mask, _ = evaluate_filters(frame, settings()["profiles"]["current"])
    assert bool(mask.iloc[0]) == accepted


def test_null_removes_cuts_and_missing_float_can_be_disallowed():
    p = copy.deepcopy(settings()["profiles"]["current"])
    p["allow_missing_float"] = False
    frame = candidates().iloc[:1].copy()
    frame["Shares Float"] = float("nan")
    assert not float_mask(frame, p).iloc[0]
    p["allow_missing_float"] = True
    assert float_mask(frame, p).iloc[0]
    p["min_month_performance_pct"] = None
    frame["Performance (Month)"] = float("nan")
    assert evaluate_filters(frame, p)[0].iloc[0]


def test_bad_settings_fail_before_collection_and_cache_keys_change(tmp_path):
    raw = json.loads((ROOT / "config/system.json").read_text())
    raw["universe"]["min_market_cap"] = 20e9
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="exceeds"):
        load_settings(path)
    original = settings()
    changed = copy.deepcopy(original)
    changed["profiles"]["expanded"]["min_market_cap"] = 10e6
    assert cache_identity(original, True) != cache_identity(changed, True)
    assert cache_identity(original, True) != cache_identity(original, False)


def test_exchange_aliases_and_profile_exclusion_reasons():
    frame = candidates()
    frame["Listing Exchange"] = ["NMS", "NYQ", "NASDAQGS"]
    p = settings()["profiles"]["expanded"]
    assert evaluate_filters(frame, p)[0].all()
    p["exchanges"] = ["NASDAQ"]
    mask, reasons = evaluate_filters(frame, p)
    assert not mask.iloc[1] and reasons.iloc[1] == "exchange"


def test_archive_retains_missing_names_bars_settings_and_working_fields(tmp_path):
    context = captured(tmp_path)
    directory = Path(context["capture_directory"])
    full = pd.read_csv(context["collector_file"])
    assert len(full) == 4
    assert full.loc[full.Ticker.eq("DDD"), "Archive Data Status"].iloc[0] == "TECHNICAL_UNAVAILABLE_OR_SHORT_HISTORY"
    assert pd.read_csv(directory / "daily_bars.csv.gz")["Ticker"].tolist() == ["AAA", "BBB", "CCC", "DDD"]
    # Original values and captured dates survive; settings are exact, not just a name.
    assert full.loc[full.Ticker.eq("BBB"), "Working Value"].iloc[0] == 20.
    saved = json.loads((directory / "settings.json").read_text())
    assert saved["settings"] == settings()
    views = publish_archive(tmp_path, context, full)
    assert views["current"].Ticker.tolist() == ["AAA"]
    assert set(views["expanded"].Ticker) == {"AAA", "BBB", "CCC"}
    restored, manifest = read_archive(tmp_path / "2026-10-07/manifest.json")
    assert set(restored.Ticker) == {"AAA", "BBB", "CCC", "DDD"}
    assert manifest["field_coverage"]["Working Value"] == 3
    assert manifest["settings_sha256"] == fingerprint(settings())


def test_filter_changes_reuse_archive_without_sources_and_do_not_overwrite(tmp_path):
    context = captured(tmp_path)
    full = pd.read_csv(context["collector_file"])
    publish_archive(tmp_path, context, full)
    frame, _ = read_archive(tmp_path / "2026-10-07/manifest.json")
    changed = settings()
    changed["profiles"]["current"]["min_market_cap"] = 25e6
    changed["profiles"]["current"]["max_float"] = None
    assert set(profile_view(frame, changed, "current").Ticker) == {"AAA", "CCC"}
    path = tmp_path / "immutable.csv"
    write_frame(path, frame)
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_frame(path, frame.iloc[:1])
    assert path.read_bytes() == before


def test_archive_refuses_missing_security_and_detects_damage(tmp_path):
    context = captured(tmp_path)
    frame = pd.read_csv(context["collector_file"])
    with pytest.raises(ValueError, match="complete captured security"):
        publish_archive(tmp_path, context, frame.iloc[:1])
    publish_archive(tmp_path, context, frame)
    archive = Path(context["capture_directory"]) / "archive_full.csv.gz"
    archive.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="checksum"):
        read_archive(tmp_path / "2026-10-07/manifest.json")


def test_actual_collector_price_stage_saves_before_selection(tmp_path):
    tree = ast.parse((ROOT / "collectors/smcolab_extended.py").read_text())
    branch = next(node for node in tree.body if isinstance(node, ast.If) and isinstance(node.test, ast.Name)
                  and node.test.id == "ARCHIVE_CAPTURE" and "_current_price_mask" in ast.unparse(node))
    frame = candidates()
    universe = frame[["Yahoo Ticker", "Ticker"]].copy()
    universe["Current Prefilter Match"] = True
    seen = []
    def capture(*args):
        seen.append(args[4].copy())
        return {}
    namespace = {"ARCHIVE_CAPTURE": True, "CURRENT_PROFILE": settings()["profiles"]["current"],
                 "COLLECTION_SETTINGS": settings(), "evaluate_filters": evaluate_filters,
                 "technical_df": frame, "universe_df": universe, "begin_capture": capture,
                 "os": __import__("os"), "RESULTS_DIR": tmp_path, "TARGET_DATE_STR": "2026-10-07",
                 "history_by_symbol": {}, "price_source_map": {}, "universe_source": "offline"}
    exec(compile(ast.Module(body=[branch], type_ignores=[]), "<actual price branch>", "exec"), namespace)
    assert len(seen[0]) == 3 and len(namespace["price_filtered"]) == 3
    assert namespace["price_filtered"].Ticker.iloc[0] == "AAA"


def test_actual_universe_records_prefilter_instead_of_discarding_other_names():
    tree = ast.parse((ROOT / "collectors/smcolab_extended.py").read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "build_starting_universe")
    broad = pd.DataFrame({"Yahoo Ticker": ["AAA", "BBB"], "Ticker": ["AAA", "BBB"], "Prefilter Exchange": ["NASDAQ", "NYSE"]})
    namespace = {"ARCHIVE_CAPTURE": True, "COLLECTION_SETTINGS": settings(), "pd": pd,
                 "USE_YAHOO_PREFILTER": True, "nasdaq_trader_fallback": lambda: broad.copy(),
                 "yahoo_prefilter": lambda: broad.iloc[:1].copy(), "utc_now_iso": lambda: "2026-10-07T21:30:00Z"}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<actual universe>", "exec"), namespace)
    result, _ = namespace["build_starting_universe"]()
    assert result.Ticker.tolist() == ["AAA", "BBB"]
    assert result["Current Prefilter Match"].tolist() == [True, False]


def test_evening_integration_freezes_current_only_and_reuses_completed_archive(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("archive_evening_test", ROOT / "scripts/run_evening.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "ROOT", tmp_path)
    monkeypatch.setattr(script, "latest_completed_session", lambda: pd.Timestamp("2026-10-07"))
    monkeypatch.setattr(script, "inside_window", lambda _: True)
    monkeypatch.setattr(script.sys, "argv", ["run_evening.py"])
    calls = []
    def collect(*args, **kwargs):
        calls.append("collector")
        context = captured(tmp_path / "data/archives/evening")
        Path(kwargs["env"]["SCREENER_CAPTURE_MANIFEST"]).write_text(json.dumps(context))
    def digest(frame):
        calls.append("digest")
        assert frame.Ticker.tolist()[0] == "AAA"
        return frame
    frozen = []
    def freeze(path, root, kind):
        frozen.append(pd.read_csv(path).Ticker.tolist())
        return pd.DataFrame([{}]), pd.DataFrame()
    monkeypatch.setattr(script.subprocess, "run", collect)
    monkeypatch.setattr(script, "enrich_from_environment", digest)
    monkeypatch.setattr(script, "run_snapshot", freeze)
    script.main()
    current = tmp_path / "data/snapshots/evening/2026-10-07_evening_full.csv"
    expanded = tmp_path / "data/snapshots/expanded/2026-10-07_evening_expanded.csv"
    assert frozen == [["AAA"]]
    assert set(pd.read_csv(expanded).Ticker) == {"AAA", "BBB", "CCC"}
    first_bytes = current.read_bytes()
    script.main()
    assert calls == ["collector", "digest"] and current.read_bytes() == first_bytes
    current.unlink()  # Simulate interrupted publishing; complete archive is preserved.
    script.main()
    assert calls == ["collector", "digest"] and current.read_bytes() == first_bytes


def test_archive_export_command_is_offline_and_saves_effective_filters(tmp_path):
    context = captured(tmp_path)
    publish_archive(tmp_path, context, pd.read_csv(context["collector_file"]))
    output = tmp_path / "view.csv"
    subprocess.run([__import__("sys").executable, str(ROOT / "scripts/export_archive_view.py"),
                    "--manifest", str(tmp_path / "2026-10-07/manifest.json"), "--output", str(output)], check=True)
    assert set(pd.read_csv(output).Ticker) == {"AAA", "BBB", "CCC"}
    assert json.loads(output.with_suffix(".settings.json").read_text())["effective_filters"] == settings()["profiles"]["expanded"]
