"""Validate an explicit field comparison request and retain its final receipt."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess


REQUEST_RE = re.compile(r"outputs/field_test_requests/(fieldlab-[0-9]{8}T[0-9]{6}Z)\.json")
REGISTER = Path("docs/SCREENER_CHANGE_REGISTER_2026-11-02.md")


def read_record(path: Path, fallback_status: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("Expected an object")
        return value
    except (OSError, ValueError):
        return {"status": fallback_status}


def validate_request(root: Path, relative: str) -> dict:
    match = REQUEST_RE.fullmatch(relative)
    if not match:
        raise ValueError("Expected one named field comparison request")
    path = root / relative
    if path.is_symlink() or root.resolve() not in path.resolve().parents:
        raise ValueError("Request path must stay in the repository")
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("enabled") is not True or config.get("authorization") != "compare_saved_data":
        raise ValueError("Request requires explicit comparison authorization")
    if config.get("test_id") != match.group(1):
        raise ValueError("Request filename and test ID differ")
    if config.get("output_directory") != f"outputs/field_tests/{match.group(1)}":
        raise ValueError("Output directory must match the test ID")
    if config.get("max_tickers") != 10 or len(config.get("tickers", [])) != 10:
        raise ValueError("This authorized test is limited to ten tickers")
    providers = config.get("providers", [])
    supported = {"nvidia", "groq", "gemini", "cerebras", "mistral", "summarize", "openrouter", "github", "sumy"}
    if not providers or len(set(providers)) != len(providers) or not set(providers) <= supported:
        raise ValueError("Unsupported provider selection")
    floors = {"nvidia": 2, "groq": 10, "gemini": 15, "cerebras": 4,
              "mistral": 4, "summarize": 2, "openrouter": 4, "github": 1, "sumy": 1}
    ceilings = {"max_requests": 12, "max_attempts_per_call": 1,
                "max_input_chars": 14000, "max_output_tokens": 4096,
                "max_total_tokens": 100000, "timeout_seconds": 180,
                "provider_deadline_seconds": 1800}
    for name in providers:
        settings = config.get("provider_settings", {}).get(name, {})
        provider_ceilings = dict(ceilings)
        if name == "nvidia":
            provider_ceilings.update(max_requests=40)
        if name in {"summarize", "github", "sumy"}:
            provider_ceilings.update(max_requests=30, max_attempts_per_call=1)
        if name in {"groq", "gemini", "cerebras", "mistral", "openrouter"}:
            provider_ceilings.update(max_total_tokens=70000, max_output_tokens=1024)
        for key, maximum in provider_ceilings.items():
            value = settings.get(key)
            if type(value) not in (int, float) or not 0 < value <= maximum:
                raise ValueError(f"Invalid local spending cap: {name}.{key}")
        if type(settings.get("min_interval_seconds")) not in (int, float) or settings["min_interval_seconds"] < floors[name]:
            raise ValueError(f"Provider pacing is below the local floor: {name}")
        if name == "openrouter" and settings.get("model") != "openrouter/free" and not str(settings.get("model", "")).endswith(":free"):
            raise ValueError("OpenRouter comparison requires a free model")
    return config


def prepare(root: Path) -> dict:
    before, head = os.environ.get("BEFORE_SHA", ""), os.environ.get("GITHUB_SHA", "")
    if not re.fullmatch(r"[a-f0-9]{40}", before) or not re.fullmatch(r"[a-f0-9]{40}", head):
        raise ValueError("A real push range is required")
    result = subprocess.run(["git", "diff", "--name-status", before, head],
                            cwd=root, check=True, capture_output=True, text=True)
    changes = [line.split("\t") for line in result.stdout.splitlines()]
    if len(changes) != 1 or len(changes[0]) != 2 or changes[0][0] != "A":
        raise ValueError("Exactly one newly added request in its own commit is required")
    paths = [changes[0][1]]
    config = validate_request(root, paths[0])
    env_path = os.environ.get("GITHUB_ENV")
    if env_path:
        with open(env_path, "a", encoding="utf-8") as handle:
            handle.write(f"FIELD_LAB_CONFIG={paths[0]}\nFIELD_LAB_ID={config['test_id']}\nFIELD_LAB_OUTPUT={config['output_directory']}\n")
    return config


def record(root: Path, relative: str) -> None:
    config = validate_request(root, relative)
    output = root / config["output_directory"]
    cursor = root
    for part in Path(config["output_directory"]).parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("Output must not traverse a symlink")
    if root.resolve() not in output.resolve().parents or any(p.is_symlink() for p in output.rglob("*")):
        raise ValueError("Output tree must remain inside the repository without symlinks")
    output.mkdir(parents=True, exist_ok=True)
    summary_path = output / "summary.json"
    summary = read_record(summary_path, "SUMMARY_UNREADABLE") if summary_path.exists() else {"status": "FAILED_BEFORE_SUMMARY", "providers": {}}
    stats_by_provider = summary.get("providers")
    if not isinstance(stats_by_provider, dict):
        stats_by_provider = {}
    run_url = f"{os.getenv('GITHUB_SERVER_URL', 'https://github.com')}/{os.getenv('GITHUB_REPOSITORY', 'carsourcekc-art/AI-Screener-')}/actions/runs/{os.getenv('GITHUB_RUN_ID', 'unknown')}"
    now = datetime.now(timezone.utc).isoformat()
    receipt = {"test_id": config["test_id"], "run_url": run_url, "recorded_utc": now,
               "status": summary.get("status"), "input_file": config["input_file"],
               "input_sha256": config["input_sha256"], "source_run_id": config["source_run_id"],
               "source_recollected": False, "production_screener_modified": False,
               "factual_support_review": "PENDING", "provider_usage": {}}
    for name in config["providers"]:
        ledger = output / f"provider_usage_{name}.json"
        if ledger.exists():
            data = read_record(ledger, "USAGE_LEDGER_UNREADABLE")
            receipt["provider_usage"][name] = {key: data.get(key) for key in
                ("status", "request_attempts", "reserved_token_upper_bound", "actual_usage_tokens", "effective_local_caps", "blocked_status", "cooldown_until_epoch", "next_allowed_epoch")}
    (output / "run_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    marker = f"<!-- field-lab:{config['test_id']} -->"
    register = root / REGISTER
    previous = register.read_text(encoding="utf-8")
    # Workflow reruns refresh the same entry instead of duplicating it.
    if marker in previous:
        start = previous.index(marker)
        end = previous.find("<!-- /field-lab -->", start)
        if end >= 0:
            previous = previous[:start] + previous[end + len("<!-- /field-lab -->"):]
    lines = ["", marker, f"## Isolated digest comparison {config['test_id']}", "", f"Recorded UTC: {now}",
             f"Run: {run_url}", f"Status: {summary.get('status', 'UNKNOWN')}",
             "Stage: Isolated test. Production integration and factual quality review are pending.",
             "Tickers: " + ", ".join(config["tickers"]), "Fields: " + ", ".join(config["fields"]),
             f"Saved source run: {config['source_run_id']}; input SHA256: {config['input_sha256']}", "",
             "| Provider | Case outcomes | Format valid | HTTP attempts | Reserved token upper bound |",
             "| --- | --- | --- | --- | --- |"]
    for name in config["providers"]:
        stats = stats_by_provider.get(name, {})
        if not isinstance(stats, dict):
            stats = {}
        use = receipt["provider_usage"].get(name, {})
        counts = json.dumps(stats.get("status_counts", {}), sort_keys=True)
        lines.append(f"| {name} | {counts} | {stats.get('format_valid_count', 0)} | {use.get('request_attempts', 'UNKNOWN')} | {use.get('reserved_token_upper_bound', 'UNKNOWN')} |")
    lines += ["", "Reservations are local spending guards, not measured provider credits. Source account allowance remains separately documented.",
              f"Detailed results: {config['output_directory']}/REPORT.md and results.csv. Raw responses and quota headers are saved beside them.",
              "No field is marked resolved or completed by this automated record.", "<!-- /field-lab -->", ""]
    register.write_text(previous.rstrip() + "\n" + "\n".join(lines), encoding="utf-8")
    step_summary = os.getenv("GITHUB_STEP_SUMMARY")
    if step_summary:
        report = output / "REPORT.md"
        with open(step_summary, "a", encoding="utf-8") as handle:
            handle.write(report.read_text() if report.exists() else f"Field comparison failed before a report. {run_url}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "record"])
    parser.add_argument("--config")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.action == "prepare":
        result = prepare(root)
        print("Prepared field comparison " + result["test_id"])
    else:
        record(root, args.config or os.environ["FIELD_LAB_CONFIG"])
