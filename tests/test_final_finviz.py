import importlib.util
import json
from pathlib import Path
import shutil

import pandas as pd

from screener.finviz_backup import enrich_retained_finviz, fetch_finviz_fields
from screener.research import save_checkpoint


def test_final_pass_visits_no_history_row_and_preserves_existing(tmp_path):
    calls = []
    frame = pd.DataFrame([{"Ticker": "CTY", "Price History Status": "MISSING", "Shares Float": None},
                          {"Ticker": "AAA", "Shares Float": 123, "Insider Ownership": 7,
                           "Institutional Ownership": 8, "Short Float": 9, "Short Ratio": 10,
                           "Insider Transactions": 0, "Institutional Transactions": 1}])
    def fetch(ticker, **kwargs):
        calls.append(ticker)
        return {"Shares Float": 5000000, "Insider Ownership": 2}, "OK"
    result, report = enrich_retained_finviz(frame, "2026-10-30", tmp_path,
        fetcher=fetch, current_session="2026-10-30", sleep=lambda _: None)
    saved = result.set_index("Ticker")
    assert calls == ["CTY"]
    assert saved.at["AAA", "Shares Float"] == 123
    assert saved.at["CTY", "Shares Float"] == 5000000
    assert saved.at["CTY", "Shares Float Source Date"] == ""
    assert saved.at["CTY", "Shares Float Available At UTC"]
    assert report["attempted"] == 1


def test_historical_session_never_fetches_current_snapshot(tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("No current snapshot for past session")
    result, report = enrich_retained_finviz(pd.DataFrame([{"Ticker": "CTY"}]),
        "2026-10-15", tmp_path, current_session="2026-10-30", fetcher=forbidden)
    assert report["attempted"] == 0
    assert report["status"] == "HISTORICAL_SESSION_SKIPPED"
    assert "Shares Float" not in result


def test_block_stops_remaining_tickers_and_logs_reason(tmp_path):
    calls = []
    def blocked(ticker, **kwargs):
        calls.append(ticker)
        return {}, "HTTP_429"
    _, report = enrich_retained_finviz(pd.DataFrame([{"Ticker": "AAA"}, {"Ticker": "BBB"}]),
        "2026-10-30", tmp_path, current_session="2026-10-30", fetcher=blocked)
    assert calls == ["AAA"]
    assert report["skipped"] == [{"ticker": "BBB", "reason": "SOURCE_BLOCKED_OR_RATE_LIMITED"}]
    assert report["coverage_status"] == "ROWS_UNVISITED"
    assert report["unvisited_rows"] == 1


def test_wrapper_has_hard_timeout(monkeypatch):
    import subprocess
    import screener.finviz_backup as module
    def timeout(*args, **kwargs):
        assert kwargs["timeout"] <= 2
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(module.subprocess, "run", timeout)
    assert fetch_finviz_fields("CTY", timeout_seconds=2) == ({}, "SOURCE_TIMEOUT")


def test_real_entrypoint_fills_late_retained_row_once(tmp_path, monkeypatch):
    repo = Path(__file__).parents[1]
    spec = importlib.util.spec_from_file_location("run_research_final_finviz", repo / "scripts/run_research.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("config/research.json", "docs/reference/research_export_schema.json"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / name, target)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "latest_completed_session", lambda: pd.Timestamp("2026-10-15"))
    monkeypatch.setenv("GITHUB_RUN_ID", "final-finviz-fixture")
    monkeypatch.setattr(module.sys, "argv", ["run_research.py", "--target", "2"])
    def simulate(command, **kwargs):
        if "compact_discovery.py" in command[1]:
            Path(command[command.index("--output") + 1]).write_text(json.dumps({
                "status": "COMPLETE", "session": "2026-10-15", "source": "fixture",
                "collected_utc": "2026-10-15T23:00:00Z", "reported_total": 2,
                "quotes": [{"symbol": t, "shortName": t, "exchange": "NMS", "regularMarketPrice": 3,
                            "regularMarketTime": 1792094400} for t in ["AAA", "CTY"]]}))
        else:
            save_checkpoint(kwargs["env"]["SCREENER_RESEARCH_CHECKPOINT"], pd.DataFrame([
                {"Yahoo Ticker": "AAA", "Price": 3, "Data Date": "2026-10-15", "Shares Float": 123}]))
            raise RuntimeError("fixture partial collection")
    monkeypatch.setattr(module, "run_supervised", simulate)
    calls = []
    def fetch(ticker, **kwargs):
        calls.append(ticker)
        return {"Shares Float": 1000000, "Insider Ownership": 2}, "OK"
    def enrich(frame, session, output):
        return enrich_retained_finviz(frame, session, output, fetcher=fetch,
            current_session=session, sleep=lambda _: None)
    monkeypatch.setattr(module, "enrich_retained_finviz", enrich)
    module.main()
    output = tmp_path / "outputs/research/2026-10-15/final-finviz-fixture"
    rows = pd.read_csv(output / "extended.csv").set_index("Ticker")
    assert rows.at["CTY", "Shares Float"] == 1000000
    assert rows.at["AAA", "Shares Float"] == 123
    assert calls.count("CTY") == 1
    assert set(rows.index) == {"AAA", "CTY"}
    exported = pd.read_csv(output / "screener.csv").set_index("Ticker")
    assert exported.at["CTY", "Shares Float"] == 1.0  # CSV uses millions
    assert exported.at["CTY", "Shares Float Source"] == "Finviz (finvizfinance scraper)"
    assert exported.at["CTY", "Shares Float Available At UTC"]
    assert json.loads((output / "finviz_final_report.json").read_text())["attempted"] == 2


def test_wrapper_rejects_wrong_ticker_and_recognizes_block():
    class Wrong:
        def __init__(self, _):
            pass
        def ticker_fundament(self, **kwargs):
            return {"Ticker": "OTHER", "Float": "1M"}
    assert fetch_finviz_fields("CTY", quote_factory=Wrong) == ({}, "TICKER_MISMATCH")
    class FinvizBlockedError(Exception):
        pass
    class Blocked:
        def __init__(self, _):
            raise FinvizBlockedError("blocked")
    assert fetch_finviz_fields("CTY", quote_factory=Blocked) == ({}, "SOURCE_BLOCKED")


def test_zero_float_is_unavailable_but_zero_ownership_is_valid():
    from screener.finviz_backup import map_fundamentals
    assert map_fundamentals({"Float": "0", "Insider Own": "0%", "Inst Own": "0%"}) == {
        "Insider Ownership": 0.0, "Institutional Ownership": 0.0}


def test_reporting_failure_keeps_accepted_finviz_values(tmp_path, monkeypatch):
    import screener.compact
    def failed_report(*args, **kwargs):
        raise OSError('report storage unavailable')
    monkeypatch.setattr(screener.compact, 'atomic_json', failed_report)
    result, report = enrich_retained_finviz(
        pd.DataFrame([{'Ticker': 'ABC'}]), '2026-10-30', tmp_path,
        current_session='2026-10-30',
        fetcher=lambda *args, **kwargs: ({'Shares Float': 1000000}, 'OK'))
    assert result.at[0, 'Shares Float'] == 1000000
    assert report['report_write_errors'] > 0


def test_direct_transactions_record_source_definition_without_invented_period(tmp_path):
    from screener.finviz_backup import TRANSACTION_STATUS, map_fundamentals
    from screener.finviz_export import finviz_compatible_exports
    frame = pd.DataFrame([{'Ticker': 'ABC', 'Insider Form4 Net P/S Activity % Est': 9}])
    result, report = enrich_retained_finviz(frame, '2026-10-30', tmp_path,
        current_session='2026-10-30', fetcher=lambda *args, **kwargs: (
            map_fundamentals({'Insider Trans': '-2.5%', 'Inst Trans': '0%'}), 'OK'))
    assert result.at[0, 'Insider Transactions'] == -2.5
    assert result.at[0, 'Institutional Transactions'] == 0
    for field, definition in (
        ('Insider Transactions', 'Percent change in total insider ownership'),
        ('Institutional Transactions', 'Percent change in total institutional ownership')):
        assert result.at[0, field + ' Status'] == TRANSACTION_STATUS
        assert result.at[0, field + ' Source Definition'] == definition
        assert result.at[0, field + ' Source Date'] == ''
        assert result.at[0, field + ' Period Start'] == ''
        assert result.at[0, field + ' Period End'] == ''
        assert result.at[0, field + ' Source URL'] == 'https://finviz.com/quote.ashx?t=ABC'
        assert result.at[0, field + ' Retrieved At']
    primary, extras = finviz_compatible_exports(result)
    assert primary.at[0, 'Insider Transactions'] == '-2.50%'
    assert primary.at[0, 'Institutional Transactions'] == '0.00%'
    assert extras.at[0, 'Insider Form4 Net P/S Activity % Est'] == 9
    assert len(report['filled']) == 2
    assert report['status'] == 'PARTIAL'  # Other optional quote fields absent.
    assert report['coverage_status'] == 'ALL_ROWS_VISITED_WITH_FIELD_GAPS'
    assert report['unvisited_rows'] == 0
    assert report['unavailable_field_pairs'] == len(report['unavailable'])


def test_missing_transaction_fallback_visits_previously_complete_ownership_row(tmp_path):
    calls = []
    frame = pd.DataFrame([{'Ticker': 'ABC', 'Shares Float': 1_000_000,
        'Insider Ownership': 10, 'Institutional Ownership': 40, 'Short Float': 1,
        'Short Ratio': 2, 'Insider Transactions': -3,
        'Insider Transactions Source': 'existing accepted source'}])
    def fetch(ticker, **kwargs):
        calls.append(ticker)
        return {'Insider Transactions': 9, 'Institutional Transactions': 5}, 'OK'
    result, report = enrich_retained_finviz(frame, '2026-10-30', tmp_path,
        current_session='2026-10-30', fetcher=fetch)
    assert calls == ['ABC']
    assert result.at[0, 'Insider Transactions'] == -3
    assert result.at[0, 'Insider Transactions Source'] == 'existing accepted source'
    assert result.at[0, 'Institutional Transactions'] == 5
    assert report['attempted'] == 1
