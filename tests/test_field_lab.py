import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

import pytest

from screener import field_lab


TICKERS = ["ABG", "AYI", "BV", "HLI", "ITRI", "JAKK", "LCII", "PSBD", "SITC", "TUSK"]
FIELDS = ["Digest 1w", "Digest 2w", "Digest 3w", "Digest 4w"]
CUTOFF = "2026-10-30T23:59:59-04:00"
SOURCE_RUN_ID = "run-41422503234"
SOURCE_DIRECTORY = f"outputs/research/2026-10-30/{SOURCE_RUN_ID}"
INPUT_PATH = "config/field_lab/inputs/frozen.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_bundle(root: Path, evidence_fields=FIELDS, *, test_id="test-one"):
    source_dir = root / SOURCE_DIRECTORY
    source_dir.mkdir(parents=True)
    source_file = source_dir / "screener.csv"
    source_file.write_text("Ticker,Close\nABG,1\n", encoding="utf-8")
    source_file_hash = _sha(source_file)
    cases = []
    cutoff = datetime.fromisoformat(CUTOFF)
    ages = {"Digest 1w": 1, "Digest 2w": 9, "Digest 3w": 16, "Digest 4w": 23}
    for ticker in TICKERS:
        for field in FIELDS:
            evidence = []
            if field in evidence_fields:
                published = cutoff - timedelta(days=ages[field])
                evidence = [{
                    "evidence_id": f"{ticker}-{field.replace(' ', '-')}-1",
                    "title": f"{ticker} saved headline",
                    "url": f"https://news.example/{ticker.lower()}/{ages[field]}",
                    "published_at_utc": published.astimezone(timezone.utc).isoformat(),
                    "source_summary": f"A saved summary for {ticker}.",
                    "verification_status": "SAVED_SOURCE_METADATA_ONLY_PUBLISHER_NOT_RECHECKED",
                }]
            cases.append({"ticker": ticker, "field": field, "evidence": evidence})
    frozen = {
        "version": 1,
        "source_run_id": SOURCE_RUN_ID,
        "source_directory": SOURCE_DIRECTORY,
        "source_file": f"{SOURCE_DIRECTORY}/screener.csv",
        "source_file_sha256": source_file_hash,
        "cutoff": CUTOFF,
        "tickers": TICKERS,
        "cases": cases,
    }
    input_path = root / INPUT_PATH
    input_path.parent.mkdir(parents=True)
    input_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    config = {
        "version": 1,
        "enabled": True,
        "test_id": test_id,
        "authorization": "compare_saved_data",
        "input_file": INPUT_PATH,
        "input_sha256": _sha(input_path),
        "cutoff": CUTOFF,
        "tickers": TICKERS,
        "fields": FIELDS,
        "providers": ["nvidia"],
        "provider_settings": {
            "nvidia": {
                "model": "openai/gpt-oss-20b",
                "endpoint": "https://integrate.api.nvidia.com/v1/chat/completions",
                "key_env": "NVIDIA_API_KEY",
                "max_output_tokens": 2048,
                "max_total_tokens": 100000,
            }
        },
        "output_directory": f"outputs/field_tests/{test_id}",
        "source_run_id": SOURCE_RUN_ID,
        "source_directory": SOURCE_DIRECTORY,
        "max_tickers": 10,
    }
    config_path = root / "config/field_lab/test.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return config_path, config, frozen


def response_for(prompt: str, *, digest_style="good") -> dict:
    evidence_json = prompt.split("Evidence JSON:\n", 1)[1]
    payload = json.loads(evidence_json)
    digests = []
    for window in payload["windows"]:
        evidence_id = window["evidence"][0]["evidence_id"]
        if digest_style == "invalid_reference":
            digest = "Saved headline summary [NOT-SUPPLIED]."
        elif digest_style == "long":
            digest = "x" * 301 + f" [{evidence_id}]"
        else:
            digest = f"Saved headline summary [{evidence_id}]."
        digests.append({"ticker": payload["ticker"], "field": window["field"], "digest": digest})
    return {"digests": digests}


class FakeProvider:
    def __init__(self, name, settings, output_directory, *, calls, fail_tickers=(), crash=False):
        self.name = name
        self.calls = calls
        self.fail_tickers = set(fail_tickers)
        self.crash = crash
        # Verify the case state was checkpointed before the call can deliver.
        assert (Path(output_directory) / "results.json").exists()

    def call(self, prompt, label):
        ticker = label.split(":")[2]
        self.calls.append((ticker, prompt, label))
        if self.crash:
            raise KeyboardInterrupt("simulate process loss after request start")
        if ticker in self.fail_tickers:
            return {"status": "HTTP_503", "text": "", "usage": {}, "seconds": 0.1,
                    "attempts": 2, "rate_limits": {}, "error": "provider unavailable"}
        return {"status": "OK", "text": json.dumps(response_for(prompt)), "usage": {"output_tokens": 20},
                "seconds": 0.1, "attempts": 1, "rate_limits": {}}


class FakeFactory:
    def __init__(self, *, fail_tickers=(), crash=False):
        self.calls = []
        self.fail_tickers = fail_tickers
        self.crash = crash

    def __call__(self, name, settings, output_directory):
        return FakeProvider(name, settings, output_directory, calls=self.calls,
                            fail_tickers=self.fail_tickers, crash=self.crash)


def _load_results(output_directory):
    return json.loads((output_directory / "results.json").read_text(encoding="utf-8"))["results"]


def test_preflight_real_frozen_input_and_source_hashes():
    root = Path(__file__).resolve().parents[1]
    config_path = root / "config/field_lab/digest_ten_template.json"
    config, input_path, source_path, _, cutoff = field_lab._validate_config(
        json.loads(config_path.read_text(encoding="utf-8")), root
    )
    cases, input_hash, source_hash, source_status = field_lab._load_and_validate_input(
        input_path, config, cutoff, root, source_path
    )
    assert input_hash == config["input_sha256"]
    assert source_hash == "564658570e1c8725368390e190c3937124b5bfba722b3296757236fd8bb76fb2"
    assert source_status == "AVAILABLE"
    assert len(cases) == 40
    assert sum(bool(case["evidence"]) for case in cases.values()) == 30


def test_default_run_only_prepares_and_saves_all_case_rows(tmp_path, monkeypatch):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=["Digest 1w"])
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret-that-must-not-be-saved")
    factory = FakeFactory()

    result = field_lab.run(config_path, root=tmp_path, provider_factory=factory)

    out = tmp_path / config["output_directory"]
    assert result["summary"]["status"] == "PREPARED_NOT_LIVE"
    assert factory.calls == []
    rows = _load_results(out)
    assert len(rows) == 40
    assert sum(row["status"] == "PREPARED_NOT_LIVE" for row in rows) == 10
    assert sum(row["status"] == "NO_SOURCE_EVIDENCE" for row in rows) == 30
    assert (out / "manifest.json").exists()
    assert (out / "results.csv").exists()
    assert "test-secret-that-must-not-be-saved" not in (out / "manifest.json").read_text()


def test_live_call_once_per_ticker_with_all_populated_windows_and_checkpoint(tmp_path, monkeypatch):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=["Digest 1w", "Digest 3w"])
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret")
    factory = FakeFactory()

    result = field_lab.run(config_path, live=True, root=tmp_path, provider_factory=factory)

    out = tmp_path / config["output_directory"]
    assert len(factory.calls) == 10
    assert all("Digest 1w" in prompt and "Digest 3w" in prompt for _, prompt, _ in factory.calls)
    assert result["summary"]["providers"]["nvidia"]["call_count"] == 10
    assert result["summary"]["providers"]["nvidia"]["http_attempt_count"] == 10
    assert result["summary"]["providers"]["nvidia"]["accepted_case_count"] == 20
    assert result["summary"]["providers"]["nvidia"]["factual_support_review"] == "PENDING"
    rows = _load_results(out)
    assert sum(row["status"] == "FORMAT_VALID" for row in rows) == 20
    assert sum(row["status"] == "NO_SOURCE_EVIDENCE" for row in rows) == 20
    receipts = list((out / "receipts/nvidia").rglob("*.json"))
    assert len(receipts) == 10
    receipt = json.loads(receipts[0].read_text(encoding="utf-8"))
    assert receipt["provider_result"]["status"] == "OK"
    assert "test-secret" not in receipts[0].read_text(encoding="utf-8")
    with (out / "results.csv").open(encoding="utf-8", newline="") as handle:
        assert len(list(csv.DictReader(handle))) == 40


def test_terminal_successes_and_failures_are_not_repeated_without_retry(tmp_path, monkeypatch):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=["Digest 1w", "Digest 2w"])
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret")
    first = FakeFactory(fail_tickers={"ABG"})
    field_lab.run(config_path, live=True, root=tmp_path, provider_factory=first)
    assert len(first.calls) == 10

    second = FakeFactory()
    resumed = field_lab.run(config_path, live=True, root=tmp_path, provider_factory=second)
    assert second.calls == []
    assert resumed["summary"]["providers"]["nvidia"]["status"] == "FINISHED_WITH_ERRORS"
    assert resumed["summary"]["providers"]["nvidia"]["call_count"] == 10

    config["retry_cases"] = [{"provider": "nvidia", "ticker": "ABG", "field": "Digest 1w"}]
    config["retry_reason"] = "Reviewing the saved 503 result after adapter recovery"
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    third = FakeFactory()
    retried = field_lab.run(config_path, live=True, root=tmp_path, provider_factory=third)
    assert len(third.calls) == 1
    assert "Digest 1w" in third.calls[0][1]
    assert "Digest 2w" not in third.calls[0][1]
    assert retried["summary"]["providers"]["nvidia"]["status"] == "FINISHED_WITH_ERRORS"
    stored = json.loads((tmp_path / config["output_directory"] / "results.json").read_text())
    assert any(row["status"] == "HTTP_503" for row in stored["history"])


def test_interrupted_call_is_marked_unknown_and_never_replayed_automatically(tmp_path, monkeypatch):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=["Digest 1w"])
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret")
    with pytest.raises(KeyboardInterrupt):
        field_lab.run(config_path, live=True, root=tmp_path, provider_factory=FakeFactory(crash=True))
    retrying_factory = FakeFactory()
    result = field_lab.run(config_path, live=True, root=tmp_path, provider_factory=retrying_factory)
    assert {ticker for ticker, _, _ in retrying_factory.calls} == set(TICKERS[1:])
    assert result["summary"]["providers"]["nvidia"]["status"] == "FINISHED_WITH_ERRORS"
    rows = _load_results(tmp_path / config["output_directory"])
    assert rows[0]["status"] == "CALL_INTERRUPTED_UNKNOWN"
    assert rows[0]["terminal"] is True


def test_format_validation_checks_reference_structure_not_factual_support():
    evidence = {"Digest 1w": [{"evidence_id": "E-1"}]}
    valid = json.dumps({"digests": [{"ticker": "ABG", "field": "Digest 1w", "digest": "Title reports a change [E-1]."}]})
    invalid = json.dumps({"digests": [{"ticker": "ABG", "field": "Digest 1w", "digest": "Title reports [OTHER]."}]})
    long = json.dumps({"digests": [{"ticker": "ABG", "field": "Digest 1w", "digest": "x" * 301 + " [E-1]"}]})
    assert field_lab._parse_model_text(valid, "ABG", ["Digest 1w"], evidence)["Digest 1w"]["status"] == "FORMAT_VALID"
    assert field_lab._parse_model_text(invalid, "ABG", ["Digest 1w"], evidence)["Digest 1w"]["status"] == "FORMAT_INVALID_REFERENCES"
    assert field_lab._parse_model_text(long, "ABG", ["Digest 1w"], evidence)["Digest 1w"]["status"] == "FORMAT_INVALID_LENGTH"


def test_missing_credentials_are_terminal_skip_statuses(tmp_path, monkeypatch):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=["Digest 1w"])
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    factory = FakeFactory()

    result = field_lab.run(config_path, live=True, root=tmp_path, provider_factory=factory)

    assert factory.calls == []
    assert result["summary"]["providers"]["nvidia"]["status"] == "FINISHED_WITH_ERRORS"
    rows = _load_results(tmp_path / config["output_directory"])
    assert sum(row["status"] == "MISSING_CREDENTIAL" for row in rows) == 10
    assert sum(row["status"] == "NO_SOURCE_EVIDENCE" for row in rows) == 30


def test_input_and_source_hash_mismatch_and_unsafe_config_are_rejected(tmp_path):
    config_path, config, _ = make_bundle(tmp_path)
    input_path = tmp_path / config["input_file"]
    input_path.write_text(input_path.read_text() + " ", encoding="utf-8")
    with pytest.raises(field_lab.FieldLabError, match="input_file SHA-256"):
        field_lab.run(config_path, root=tmp_path)

    config_path, config, _ = make_bundle(tmp_path / "other", test_id="unsafe")
    source_file = tmp_path / "other" / SOURCE_DIRECTORY / "screener.csv"
    source_file.write_text("tampered", encoding="utf-8")
    with pytest.raises(field_lab.FieldLabError, match="source_file SHA-256"):
        field_lab.run(config_path, root=tmp_path / "other")

    config_path, config, _ = make_bundle(tmp_path / "third", test_id="unsafe")
    config["output_directory"] = "outputs/research/2026-10-30/run-41422503234"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(field_lab.FieldLabError, match="output_directory must be"):
        field_lab.run(config_path, root=tmp_path / "third")


def test_unknown_field_and_arbitrary_endpoint_are_rejected(tmp_path):
    config_path, config, _ = make_bundle(tmp_path)
    config["fields"] = ["Digest 5w"]
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(field_lab.FieldLabError, match="unimplemented field adapter"):
        field_lab.run(config_path, root=tmp_path)

    config_path, config, _ = make_bundle(tmp_path / "other", test_id="other")
    config["provider_settings"]["nvidia"]["endpoint"] = "https://attacker.example/chat"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(field_lab.FieldLabError, match="fixed provider endpoint"):
        field_lab.run(config_path, root=tmp_path / "other")


def test_source_directory_missing_finishes_as_skip_not_exception(tmp_path, monkeypatch):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=["Digest 1w"])
    for child in (tmp_path / SOURCE_DIRECTORY).iterdir():
        child.unlink()
    (tmp_path / SOURCE_DIRECTORY).rmdir()
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret")
    factory = FakeFactory()

    result = field_lab.run(config_path, live=True, root=tmp_path, provider_factory=factory)

    assert factory.calls == []
    assert result["summary"]["status"] == "SOURCE_UNAVAILABLE"
    rows = _load_results(tmp_path / config["output_directory"])
    assert sum(row["status"] == "SOURCE_DIRECTORY_MISSING" for row in rows) == 10


def test_existing_symlink_inside_output_directory_is_rejected(tmp_path):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=[])
    field_lab.run(config_path, root=tmp_path)
    output = tmp_path / config["output_directory"]
    (output / "redirect").symlink_to(tmp_path / SOURCE_DIRECTORY, target_is_directory=True)

    with pytest.raises(field_lab.FieldLabError, match="must not contain symlinks"):
        field_lab.run(config_path, root=tmp_path)


def test_failed_provider_init_on_retry_clears_previous_digest(tmp_path, monkeypatch):
    config_path, config, _ = make_bundle(tmp_path, evidence_fields=["Digest 1w"])
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret")
    field_lab.run(config_path, live=True, root=tmp_path, provider_factory=FakeFactory())
    config["retry_cases"] = [{"provider": "nvidia", "ticker": "ABG", "field": "Digest 1w"}]
    config["retry_reason"] = "Check changed adapter initialization after saved success"
    config_path.write_text(json.dumps(config))

    def failed_factory(*args):
        raise ValueError("adapter unavailable")

    field_lab.run(config_path, live=True, root=tmp_path, provider_factory=failed_factory)
    rows = _load_results(tmp_path / config["output_directory"])
    target = next(row for row in rows if row["ticker"] == "ABG" and row["field"] == "Digest 1w")
    assert target["status"] == "PROVIDER_INIT_FAILED"
    assert target["digest"] == "" and target["reference_ids"] == [] and target["digest_chars"] == 0
