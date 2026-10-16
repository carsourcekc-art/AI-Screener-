import gzip
import json
import pandas as pd

from screener.bulk_prices import fetch_bulk_prices, merge_seed_histories


class Response:
    ok = True
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def bars(close=3):
    return [{"t": d.tz_localize("America/New_York").isoformat(), "o": 3, "h": 4, "l": 2, "c": close, "v": 1000}
            for d in pd.bdate_range("2026-09-01", "2026-10-15")]


def selected():
    return pd.DataFrame([{"Yahoo Ticker": t, "Quote Session": "2026-10-15", "Price": 3, "Volume": 1000}
                         for t in ["AAA", "BBB"]])


def test_pages_must_complete_and_conflicting_prices_fall_back(tmp_path, monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "test")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "test")
    replies = iter([{"bars": {"AAA": bars()}, "next_page_token": "next"},
                    {"bars": {"BBB": bars(9)}, "next_page_token": None}])
    class HTTP:
        def get(self, *a, **kwargs):
            assert kwargs["params"]["feed"] == "sip"
            return Response(next(replies))
    seed, report = fetch_bulk_prices(selected(), "2026-10-15", tmp_path, http=HTTP())
    assert report["requests"] == 2
    assert report["accepted_symbols"] == 1
    assert report["rejected"]["BBB"] == "CLOSE_CONFLICT"
    assert set(pd.read_csv(seed)["Yahoo Ticker"]) == {"AAA"}
    with gzip.open(tmp_path / "source_current_bars.json.gz", "rt") as handle:
        saved = json.load(handle)
    assert set(saved["bars"]) == {"AAA", "BBB"}
    assert saved["rejections_for_normal_calculations"]["BBB"] == "CLOSE_CONFLICT"


def test_partial_batch_and_access_failure_never_supply_seed(tmp_path, monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "test")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "test")
    class HTTP:
        calls = 0
        def get(self, *a, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return Response({"bars": {"AAA": bars()}, "next_page_token": "next"})
            r = Response({})
            r.ok, r.status_code = False, 403
            return r
    seed, report = fetch_bulk_prices(selected(), "2026-10-15", tmp_path, http=HTTP())
    assert seed is None
    assert report["accepted_symbols"] == 0
    assert report["requests"] == 2
    assert set(report["rejected"]) == {"AAA", "BBB"}


def test_missing_key_uses_no_requests(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    seed, report = fetch_bulk_prices(selected(), "2026-10-15", tmp_path)
    assert seed is None
    assert report["requests"] == 0
    assert report["status"] == "NO_CONFIGURED_KEY"


def test_seed_only_replaces_requested_current_histories_and_keeps_other_cache(tmp_path):
    old = pd.DataFrame({"Close": [1]}, index=pd.to_datetime(["2026-09-01"]))
    current = pd.DataFrame({"Date": pd.bdate_range("2026-09-01", "2026-10-15"), "Close": 3, "Yahoo Ticker": "AAA"})
    stale = current.assign(**{"Yahoo Ticker": "BBB"}).iloc[:-1]
    unrelated = current.assign(**{"Yahoo Ticker": "CCC"})
    path = tmp_path / "seed.csv.gz"
    pd.concat([current, stale, unrelated]).to_csv(path, index=False, compression="gzip")
    histories, sources = {"OLD": old}, {}
    def merge(a, b):
        return pd.concat([a, b]).groupby(level=0).last()
    count = merge_seed_histories(histories, sources, path, ["AAA", "BBB"], "2026-10-15", normalizer=lambda f: f, merger=merge)
    assert count == 1
    assert set(histories) == {"OLD", "AAA"}
    assert "Alpaca" in sources["AAA"]
    assert histories["AAA"].index[-1] == pd.Timestamp("2026-10-15")
