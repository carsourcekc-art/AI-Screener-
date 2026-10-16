import json
import pandas as pd

import collectors.keyless_fields as keyless_fields


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        self.now += 1.0
        return self.now


class FakeClient:
    def __init__(self):
        self.requests = 0

    def report(self):
        return {"requests": self.requests}


class FakeObserved:
    status = "checked"
    coverage_scope = "test"
    pending = 0
    items = []
    successes = ["test feed"]
    failures = []


class FakeSource:
    def __init__(self, clock, client):
        self.clock = clock
        self.client = client

    def items_for(self, *_args):
        self.clock.now += 3.0
        self.client.requests += 1
        return FakeObserved()


def test_news_stage_returns_partial_and_marks_unvisited_rows_pending(tmp_path, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(keyless_fields.time, "monotonic", clock.monotonic)
    client = FakeClient()
    source = FakeSource(clock, client)
    frame = pd.DataFrame({
        "Yahoo Ticker": ["AAA", "BBB", "CCC"],
        "Company": ["A Inc", "B Inc", "C Inc"],
        "Current Filter Match": [True, True, True],
    })

    result, report = keyless_fields.enrich_keyless_news(
        frame, cache_dir=tmp_path, cutoff=pd.Timestamp("2026-10-13T20:00:00Z").to_pydatetime(),
        keyword_groups={}, max_elapsed_seconds=4, source=source, client=client,
        progress=None,
    )

    assert report["status"] == "PARTIAL"
    assert report["visited"] == 1
    assert report["pending"] == 2
    assert result.loc[0, "News Keyless Status"] == "checked"
    assert result.loc[1:, "News Keyless Status"].tolist() == ["pending_next_pass", "pending_next_pass"]
    assert result.loc[1:, "News Keyless Pending"].tolist() == [True, True]
    assert json.loads((tmp_path / "news_candidate_cursor.json").read_text())["cursor"] == 1


def test_production_http_layers_receive_only_remaining_soft_budget(tmp_path, monkeypatch):
    captured = {}

    class ConstructedClient(FakeClient):
        def __init__(self, **kwargs):
            super().__init__()
            captured["client_deadline"] = kwargs["deadline_seconds"]

    class ConstructedSource:
        def __init__(self, **kwargs):
            captured["source_deadline"] = kwargs["deadline"]

        def items_for(self, *_args):
            return FakeObserved()

    class Clock:
        now = 10.0

        def monotonic(self):
            return self.now

    clock = Clock()

    class TimedClient(ConstructedClient):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            clock.now += 3.0

    class TimedSource(ConstructedSource):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            clock.now += 3.0

    monkeypatch.setattr(keyless_fields.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(keyless_fields, "BoundedHttpClient", TimedClient)
    monkeypatch.setattr(keyless_fields, "RollingNewsSources", TimedSource)
    frame = pd.DataFrame({"Yahoo Ticker": ["AAA"], "Company": ["A Inc"],
                          "Current Filter Match": [True]})

    keyless_fields.enrich_keyless_news(
        frame, cache_dir=tmp_path,
        cutoff=pd.Timestamp("2026-10-13T20:00:00Z").to_pydatetime(),
        keyword_groups={}, stage_seconds=480, max_elapsed_seconds=420, progress=None,
    )

    assert captured["client_deadline"] == 420.0
    assert captured["source_deadline"] == 417.0


def test_research_checks_all_retained_rows_and_checkpoints_partial_results(tmp_path, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(keyless_fields.time, "monotonic", clock.monotonic)
    client = FakeClient()
    frame = pd.DataFrame({"Yahoo Ticker": ["AAA", "BBB"], "Company": ["A Inc", "B Inc"],
                          "Current Filter Match": [False, True]})
    saved = []
    result, report = keyless_fields.enrich_keyless_news(frame, cache_dir=tmp_path,
        cutoff=pd.Timestamp("2026-10-13T20:00:00Z").to_pydatetime(), keyword_groups={},
        source=FakeSource(clock, client), client=client, max_elapsed_seconds=4,
        include_all_rows=True, on_checkpoint=lambda value: saved.append(value.copy()), progress=None)
    assert report["total"] == 2 and report["visited"] == 1
    assert result.loc[0, "News Keyless Status"] == "checked"
    assert result.loc[1, "News Keyless Status"] == "pending_next_pass"
    assert saved and saved[-1]["Yahoo Ticker"].tolist() == ["AAA", "BBB"]
