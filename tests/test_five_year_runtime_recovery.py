"""Offline five-year provider recovery through actual capture/profile exports."""
from __future__ import annotations

import ast
import copy
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from collectors.five_year_recovery import recover_priority_histories
from screener.archive import begin_capture, complete_capture, publish_archive, read_archive, write_frame
from screener.profiles import load_settings

ROOT = Path(__file__).resolve().parents[1]
TARGET = "2026-10-08"


def history():
    # Old spike and future row must not contaminate the accepted five-year range.
    return pd.DataFrame({"High": [999., 20., 12., 777.],
                         "Low": [.01, 5., 8., .02]},
                        index=pd.to_datetime(["2021-10-07", "2022-03-01", TARGET, "2026-10-09"]))


def functions():
    tree = ast.parse((ROOT / "collectors/smcolab_extended.py").read_text())
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                and node.name in {"safe_number", "five_year_extremes", "five_year_history_request",
                                  "five_year_cache_for_date", "_extract_symbol_frame"}]
    ns = {"pd": pd, "np": np}
    exec(compile(ast.Module(body=selected, type_ignores=[]), "<actual five-year functions>", "exec"), ns)
    return ns


def cache():
    return {"__meta__": {"schema_version": 1, "target_date": TARGET}}


def invoke(frame, saved, fetch, **kwargs):
    ns = functions()
    return recover_priority_histories(
        frame, saved, TARGET, archive_capture=True, fetch_batch=fetch,
        extract_frame=lambda downloaded, symbol: downloaded.get(symbol, pd.DataFrame()),
        calculate_extremes=ns["five_year_extremes"], save_cache=lambda value: None,
        updated_at=lambda: "2026-10-09T10:00:00Z", **kwargs)


def test_missing_current_priorities_are_retried_once_through_real_capture_and_export(tmp_path):
    tree = ast.parse((ROOT / "collectors/smcolab_extended.py").read_text())
    start = next(i for i, node in enumerate(tree.body)
                 if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "all_time_cache"
                                                        for t in node.targets))
    finish = next(i for i, node in enumerate(tree.body)
                  if isinstance(node, ast.Assign) and any(isinstance(t, ast.Subscript)
                    and isinstance(t.slice, ast.Constant) and t.slice.value == "From All-Time Low %"
                    for t in node.targets))
    body = tree.body[start:finish + 1]
    # This executes the production stage, including its late retry call. A
    # missing integration must fail rather than silently exercising a mock.
    assert any(isinstance(n, ast.Name) and n.id == "recover_priority_histories"
               for node in body for n in ast.walk(node)), "Production stage must wire the late retry"
    symbols = [f"CURRENT{i:02d}" for i in range(25)] + ["ARCHIVE_ONLY"]
    frame = pd.DataFrame({"Yahoo Ticker": symbols, "Ticker": symbols,
                          "Current Filter Match": [True] * 25 + [False],
                          "Expanded Filter Match": [True] * 26,
                          "Price": [10.] * 26, "Performance (Week)": [1.] * 26,
                          "Performance (Month)": [2.] * 26, "Relative Volume": [.8] * 25 + [.4],
                          "Market Cap": [200e6] * 26, "Shares Float": [20e6] * 26,
                          "Average Volume": [200001.] * 26, "Dollar Volume": [2e6] * 26,
                          "Exchange": ["NASDAQ"] * 26, "Foreign Issuer Flag": [False] * 26,
                          "Data Date": [TARGET] * 26, "Working Value": [42.] * 26})
    calls = []
    saves = []

    def download(**kwargs):
        batch = kwargs["tickers"]
        calls.append(list(batch))
        assert kwargs["start"] == "2021-10-08"
        assert kwargs["end"] == "2026-10-09"
        assert kwargs["auto_adjust"] is False
        if len(calls) == 1:
            return pd.DataFrame()  # Yahoo reports rate limits as an empty frame.
        return pd.concat({symbol: history() for symbol in batch}, axis=1)

    ns = functions()
    ns.update({"result_df": frame, "TARGET_DATE": pd.Timestamp(TARGET), "TARGET_DATE_STR": TARGET,
               "FIVE_YEAR_CACHE_FILE": tmp_path / "five_year.pkl", "ARCHIVE_CAPTURE": True,
               "yf": SimpleNamespace(download=download), "DOWNLOAD_BATCH_WORKERS": 1,
               "ThreadPoolExecutor": ThreadPoolExecutor, "as_completed": as_completed,
               "tqdm": lambda iterable, **kwargs: iterable,
               "load_pickle_file": lambda path, default: {},
               "save_pickle_file": lambda path, value: saves.append(copy.deepcopy(value)),
               "utc_now_iso": lambda: "2026-10-09T10:00:00Z",
               "recover_priority_histories": recover_priority_histories})
    exec(compile(ast.Module(body=body, type_ignores=[]), "<actual production five-year stage>", "exec"), ns)
    recovered = ns["result_df"]
    assert calls == [symbols[:25], symbols[25:], symbols[:25]]
    assert all(symbol in saves[-1] for symbol in symbols)
    assert recovered["All-Time High"].eq(20.).all()
    assert recovered["All-Time Low"].eq(5.).all()
    assert recovered["All-Time High Date"].eq("2022-03-01").all()
    assert recovered["All-Time Low Date"].eq("2022-03-01").all()
    assert recovered["From All-Time High %"].eq(-50.).all()
    assert recovered["From All-Time Low %"].eq(100.).all()
    assert recovered["Working Value"].eq(42.).all()
    settings = load_settings(ROOT / "config/system.json")
    universe = pd.DataFrame({"Yahoo Ticker": symbols, "Ticker": symbols,
                             "Security Name": symbols, "Prefilter Exchange": ["NASDAQ"] * 26})
    context = begin_capture(tmp_path / "archive", TARGET, settings, universe, frame, {}, {}, "offline fixture")
    context = complete_capture(context, recovered, universe)
    views = publish_archive(tmp_path / "archive", context, pd.read_csv(context["collector_file"]))
    final = tmp_path / "daily.csv"
    write_frame(final, views["current"])
    current = pd.read_csv(final)
    assert len(current) == 25
    assert current["All-Time High"].eq(20.).all()
    assert current["All-Time Low"].eq(5.).all()
    assert current["From All-Time High %"].eq(-50.).all()
    archived, _ = read_archive(tmp_path / "archive" / TARGET / "manifest.json")
    assert len(archived) == 26 and archived["All-Time High"].notna().all()


def test_batch_limit_preserves_saved_success_and_does_not_loop():
    symbols = [f"S{i}" for i in range(380)]
    frame = pd.DataFrame({"Yahoo Ticker": symbols, "Current Filter Match": True})
    saved = cache()
    calls = []
    report = invoke(frame, saved, lambda batch: (calls.append(batch) or batch,
                    {symbol: history() for symbol in batch}, None))
    assert len(calls) == 15
    assert report["requested_symbols"] == report["recovered_symbols"] == 375
    assert report["remaining_symbols"] == 5 and report["stop_reason"] == "BATCH_LIMIT"


def test_time_limit_keeps_completed_batch_and_does_not_begin_next_request():
    frame = pd.DataFrame({"Yahoo Ticker": ["ONE", "TWO"], "Current Filter Match": True})
    saved = cache()
    now = [0.]
    persisted = []
    def fetch(batch):
        now[0] = 91.
        return batch, {symbol: history() for symbol in batch}, None
    ns = functions()
    report = recover_priority_histories(frame, saved, TARGET, archive_capture=True,
        fetch_batch=fetch, extract_frame=lambda data, symbol: data[symbol],
        calculate_extremes=ns["five_year_extremes"], save_cache=lambda value: persisted.append(copy.deepcopy(value)),
        updated_at=lambda: "now", batch_size=1, clock=lambda: now[0])
    assert report["stop_reason"] == "TIME_LIMIT" and report["batches"] == 1
    assert persisted[0]["ONE"]["All-Time High"] == 20.
    assert "TWO" not in saved


def test_preserve_existing_finite_half_exclude_archive_only_and_deduplicate():
    frame = pd.DataFrame({"Yahoo Ticker": ["PART", "PART", "DONE", "ARCHIVE"],
                          "Current Filter Match": [True, True, True, False]})
    saved = cache()
    saved["PART"] = {"All-Time High": 30., "All-Time High Date": "2024-01-01"}
    saved["DONE"] = {"All-Time High": 40., "All-Time Low": 3.}
    report = invoke(frame, saved, lambda batch: (batch, {s: history() for s in batch}, None))
    assert report["requested_symbols"] == 1
    assert saved["PART"]["All-Time High"] == 30.
    assert saved["PART"]["All-Time High Date"] == "2024-01-01"
    assert saved["PART"]["All-Time Low"] == 5.
    assert "ARCHIVE" not in saved


def test_provider_failure_stays_missing_and_stale_cache_rejected():
    frame = pd.DataFrame({"Yahoo Ticker": ["MISSING"], "Current Filter Match": True})
    saved = cache()
    report = invoke(frame, saved, lambda batch: (batch, {}, RuntimeError("offline provider failure")))
    assert report["remaining_symbols"] == 1 and report["stop_reason"] == "PROVIDER_INCOMPLETE"
    assert "MISSING" not in saved
    saved["__meta__"]["target_date"] = "2026-10-07"
    with pytest.raises(ValueError, match="exact-session"):
        invoke(frame, saved, lambda batch: pytest.fail("Must not request with stale cache"))
