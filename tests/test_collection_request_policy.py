"""Selection, transport and archive regressions for daily-first collection."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import ast
import json
import threading
import time

import pandas as pd
import pytest

from screener.yahoo_requests import (YahooRequestGate, YahooRequestsStopped,
                                       PacedYahooClient, PacedYahooSession)
from screener.collection_policy import plan_details, validate_collection_policy
from screener.profiles import load_settings
from screener.archive import begin_capture, complete_capture, publish_archive, read_archive

ROOT = Path(__file__).resolve().parents[1]


class Clock:
    def __init__(self):
        self.now = 0.
        self.delays = []

    def clock(self):
        return self.now

    def sleep(self, delay):
        self.delays.append(delay)
        self.now += delay


def gate(clock, **kwargs):
    return YahooRequestGate(clock=clock.clock, sleep=clock.sleep, **kwargs)


def technical(count=100, current=10):
    symbols = [f"T{i:04d}" for i in range(count)]
    return pd.DataFrame({"Yahoo Ticker": symbols, "Ticker": symbols,
                         "Price": 5., "Average Volume": 200000., "Volume": 230000.,
                         "Current Price Filter Match": [i < current for i in range(count)]})


def test_research_cap_never_caps_daily_candidates_and_cohort_is_stable():
    frame = technical(100, 70)
    original = frame.copy(deep=True)
    tagged, details, report = plan_details(frame, frame["Yahoo Ticker"], 5)
    assert set(frame.iloc[:70]["Ticker"]) <= set(details["Ticker"])
    assert report["current_candidate_rows"] == 70
    assert report["research_detail_rows"] <= 5
    assert len(tagged) == len(frame) == 100
    pd.testing.assert_frame_equal(frame, original)
    shuffled = frame.sample(frac=1., random_state=7)
    _, _, reordered = plan_details(shuffled, reversed(frame["Ticker"].tolist()), 5)
    assert reordered["research_cohort_symbols"] == report["research_cohort_symbols"]
    changed = frame.copy()
    changed["Current Price Filter Match"] = False
    assert plan_details(changed, frame["Ticker"], 5)[2]["research_cohort_symbols"] == report["research_cohort_symbols"]
    assert set(details.loc[details["Detail Collection Tier"].eq("RESEARCH_SAMPLE"), "Ticker"]) <= set(report["research_cohort_symbols"])


def test_zero_research_and_csv_boolean_flags_do_not_promote_false():
    frame = technical(3, 1)
    frame["Current Price Filter Match"] = ["True", "False", None]
    _, details, report = plan_details(frame, frame["Ticker"], 0)
    assert details["Ticker"].tolist() == ["T0000"]
    assert report["price_only_rows"] == 2


@pytest.mark.parametrize("raw", [[], {"unknown": 1}, {"research_detail_limit": True},
                                 {"yahoo_max_inflight": 8}, {"yahoo_spacing_seconds": 0},
                                 {"yahoo_cooldown_seconds": float("nan")},
                                 {"yahoo_optional_request_limit": -1}])
def test_invalid_policy_is_rejected_before_requests(raw):
    with pytest.raises(ValueError):
        validate_collection_policy(raw)


def test_spacing_applies_before_requests_not_after_results():
    clock = Clock()
    controller = gate(clock)
    starts = []
    for _ in range(3):
        controller.execute(lambda: starts.append(clock.now) or SimpleNamespace(status_code=200))
    assert starts == [0., 1., 2.]
    assert clock.delays == [1., 1.]


def test_rate_limit_cools_down_retries_once_and_stops_optional_research():
    clock = Clock()
    controller = gate(clock)
    starts = []
    def blocked():
        starts.append(clock.now)
        return SimpleNamespace(status_code=429)
    with controller.scope(True):
        assert controller.execute(blocked).status_code == 429
        with pytest.raises(YahooRequestsStopped):
            controller.execute(blocked)
    assert starts == [0., 60.]
    assert controller.report()["rate_limit_responses"] == 2
    controller.execute(lambda: starts.append(clock.now) or SimpleNamespace(status_code=200))
    assert starts[-1] == 120.


def test_optional_budget_does_not_block_daily_calls_or_leak_context():
    clock = Clock()
    controller = gate(clock, optional_request_limit=1)
    with controller.scope(True):
        controller.execute(lambda: SimpleNamespace(status_code=200))
        with pytest.raises(YahooRequestsStopped):
            controller.execute(lambda: pytest.fail("Research budget bypassed"))
    controller.execute(lambda: SimpleNamespace(status_code=200))
    assert controller.report()["requests"] == 2
    assert controller.report()["optional_requests"] == 1
    assert not hasattr(controller._context, "optional")


def test_repeated_blocking_has_a_run_wide_stop_and_access_errors_are_not_retried():
    clock = Clock()
    controller = gate(clock)
    for _ in range(2):
        controller.execute(lambda: SimpleNamespace(status_code=429))
    with pytest.raises(YahooRequestsStopped):
        controller.execute(lambda: pytest.fail("Persistent Yahoo block bypassed"))
    other = gate(Clock())
    assert other.execute(lambda: SimpleNamespace(status_code=401)).status_code == 401
    assert other.report()["requests"] == 1


def test_shared_gate_enforces_actual_maximum_inflight_across_workers():
    controller = YahooRequestGate(spacing_seconds=.001)
    state = {"active": 0, "peak": 0}
    lock = threading.Lock()
    starts = []
    def send():
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
            starts.append(time.monotonic())
        time.sleep(.01)
        with lock:
            state["active"] -= 1
        return SimpleNamespace(status_code=200)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: controller.execute(send), range(10)))
    assert state["peak"] == 2
    assert all(b - a >= .0008 for a, b in zip(starts, starts[1:]))


def test_paced_session_wraps_get_and_post_and_is_supported_by_yfinance(monkeypatch):
    from curl_cffi.requests import Session
    from yfinance.data import YfData
    clock = Clock()
    controller = gate(clock)
    calls = []
    monkeypatch.setattr(Session, "request", lambda self, method, url, **kw:
                        calls.append((method, clock.now)) or SimpleNamespace(status_code=200))
    session = PacedYahooSession(controller)
    YfData(session=session)  # Exercise yfinance's real session type validator.
    session.get("https://query1.finance.yahoo.com/test")
    session.post("https://query1.finance.yahoo.com/test", json={})
    assert calls == [("GET", 0.), ("POST", 1.)]


def test_download_chunks_current_first_with_one_shared_session_and_no_nested_threads():
    calls = []
    def download(tickers, **kwargs):
        calls.append((tickers, kwargs))
        columns = pd.MultiIndex.from_product([tickers, ["Close"]])
        return pd.DataFrame([[5.] * len(tickers)], columns=columns)
    client = PacedYahooClient(SimpleNamespace(download=download), validate_collection_policy(), session=object())
    symbols = [f"T{i:04d}" for i in range(90)]
    client.set_detail_priority(symbols[:42])
    result = client.download(tickers=list(reversed(symbols)), threads=True, group_by="ticker")
    assert [len(c[0]) for c in calls] == [40, 2, 40, 8]
    assert all(not kw["threads"] and kw["session"] is client.session for _, kw in calls)
    assert all(symbol in set(symbols[:42]) for group, _ in calls[:2] for symbol in group)
    assert set(result.columns.get_level_values(0)) == set(symbols)


def test_ticker_methods_properties_and_company_search_inherit_daily_or_research_scope():
    clock = Clock()
    controller = gate(clock, optional_request_limit=0)
    class Ticker:
        def get_info(self):
            return controller.execute(lambda: SimpleNamespace(status_code=200))
        @property
        def news(self):
            return self.get_info()
    raw = SimpleNamespace(Ticker=lambda symbol, **kw: Ticker(),
                          Search=lambda query, **kw: controller.execute(lambda: SimpleNamespace(status_code=200)))
    client = PacedYahooClient(raw, validate_collection_policy(), session=object(), gate=controller)
    client.set_detail_priority(["DAILY"])
    assert client.Ticker("DAILY").get_info().status_code == 200
    assert client.Ticker("DAILY").news.status_code == 200
    with controller.scope(False):
        assert client.Search("Daily Company Inc").status_code == 200
    with pytest.raises(YahooRequestsStopped):
        client.Ticker("RESEARCH").get_info()
    with controller.scope(True), pytest.raises(YahooRequestsStopped):
        client.Search("Research Company Inc")


def test_each_detail_stage_finishes_primary_jobs_before_research_jobs():
    client = PacedYahooClient(SimpleNamespace(), validate_collection_policy(), session=object())
    client.set_detail_priority(["D1", "D2"])
    events = []
    def task(symbol):
        events.append((symbol, "start"))
        time.sleep(.001)
        events.append((symbol, "end"))
        return symbol
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = client.submit_details(pool, task, [("R1",), ("D1",), ("R2",), ("D2",)])
        assert {future.result() for future in futures} == {"D1", "D2", "R1", "R2"}
    assert min(i for i, e in enumerate(events) if e[0].startswith("R")) > max(
        i for i, e in enumerate(events) if e[0].startswith("D") and e[1] == "end")


def test_archive_keeps_deferred_prices_and_labels_missing_details(tmp_path):
    settings = load_settings(ROOT / "config/system.json")
    frame = technical(20, 3)
    frame, chosen, report = plan_details(frame, frame["Ticker"], 2)
    universe = frame[["Yahoo Ticker", "Ticker"]].copy()
    universe["Prefilter Exchange"] = "NASDAQ"
    histories = {symbol: pd.DataFrame({"Close": [5.], "Volume": [230000.]},
                                      index=pd.to_datetime(["2026-10-09"])) for symbol in frame["Ticker"]}
    context = begin_capture(tmp_path, "2026-10-09", settings, universe, frame, histories, {}, "fixture")
    chosen["Current Filter Match"] = chosen["Current Price Filter Match"]
    chosen["Expanded Filter Match"] = True
    context["detail_collection"] = report
    context = complete_capture(context, chosen, universe)
    full = pd.read_csv(context["collector_file"])
    assert len(full) == 20 and full["Price"].eq(5.).all() and full["Volume"].eq(230000.).all()
    deferred = full.loc[full["Detail Collection Tier"].eq("PRICE_ONLY_ARCHIVE")]
    assert deferred["Archive Data Status"].eq("PRICE_VOLUME_ONLY_DETAILS_DEFERRED").all()
    assert not deferred["Current Filter Match"].any() and not deferred["Expanded Filter Match"].any()
    views = publish_archive(tmp_path, context, full)
    assert len(views["current"]) == 3
    saved, manifest = read_archive(tmp_path / "2026-10-09/manifest.json")
    assert len(saved) == 20 and manifest["detail_collection"] == report
    assert len(pd.read_csv(Path(context["capture_directory"]) / "daily_bars.csv.gz")) == 20


def test_archive_refuses_to_silently_drop_a_daily_candidate(tmp_path):
    settings = load_settings(ROOT / "config/system.json")
    frame = technical(2, 2)
    universe = frame[["Yahoo Ticker", "Ticker"]].copy()
    context = begin_capture(tmp_path, "2026-10-09", settings, universe, frame, {}, {}, "fixture")
    enriched = frame.iloc[:1].assign(**{"Current Filter Match": True, "Expanded Filter Match": True})
    with pytest.raises(ValueError, match="Daily candidate omitted"):
        complete_capture(context, enriched, universe)


def test_actual_collector_wires_gate_and_policy_before_provider_calls():
    source = (ROOT / "collectors/smcolab_extended.py").read_text()
    tree = ast.parse(source)
    client_init = source.index("_YAHOO_CLIENT = PacedYahooClient")
    assert client_init < source.index("def yahoo_prefilter")
    assert "yf = _YAHOO_CLIENT" in source
    assert "technical_df, price_filtered, _detail_report = plan_details" in source
    assert "_capture_context[\"yahoo_request_report\"]" in source
    # All detail Yahoo executors use daily-first submission; source fields
    # and the main price callback remain the production functions themselves.
    assert source.count("submit_detail_jobs(") >= 7
    assert any(isinstance(n, ast.FunctionDef) and n.name == "download_price_batches" for n in tree.body)


def test_morning_downloads_use_one_paced_session_and_small_batches(monkeypatch):
    from screener import morning
    calls = []
    def download(tickers, **kwargs):
        calls.append((tickers, kwargs))
        columns = pd.MultiIndex.from_product([tickers, ["Close", "Volume"]])
        return pd.DataFrame([[5.] * len(columns)], columns=columns,
                            index=pd.date_range("2026-10-12T13:55:00Z", periods=1))
    monkeypatch.setattr(morning.yf, "download", download)
    symbols = [f"T{i:04d}" for i in range(85)] + ["QQQ"]
    frames = morning.download_intraday(symbols)
    assert set(frames) == set(symbols)
    assert [len(tickers) for tickers, _ in calls] == [40, 40, 6]
    assert len({id(kwargs["session"]) for _, kwargs in calls}) == 1
    assert all(isinstance(kwargs["session"], PacedYahooSession) and not kwargs["threads"] for _, kwargs in calls)
