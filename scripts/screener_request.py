#!/usr/bin/env python3
"""Validated, resumable completion requests. This module never collects stocks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent))
from screener_branch import target_branch

PREFIX = "outputs/research/requests/"
RESULTS = PREFIX + "results/"
PREPARED = Path(".screener-request.json")


def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


def validate_request(path, data):
    if not re.fullmatch(re.escape(PREFIX) + r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.json", path):
        raise ValueError("Invalid request path")
    if data.get("enabled") is not True:
        raise ValueError("Request must explicitly set enabled=true")
    request_id = data.get("request_id", "")
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", request_id):
        raise ValueError("Invalid request ID")
    if Path(path).stem != request_id:
        raise ValueError("Request ID must match its filename")
    action = data.get("action")
    if action not in {"self_test", "finish"}:
        raise ValueError("Unsupported action")
    run_id = str(data.get("run_id", ""))
    source = str(data.get("source_directory", ""))
    if not re.fullmatch(r"[0-9]{8,16}", run_id):
        raise ValueError("Invalid run ID")
    if not re.fullmatch(r"outputs/research/[0-9]{4}-[0-9]{2}-[0-9]{2}/" + run_id, source):
        raise ValueError("Source directory must match run ID")
    result = dict(enabled=True, request_id=request_id, action=action, run_id=run_id, source_directory=source)
    if action == "finish":
        for key, suffix in (("evidence_path", "approved_evidence.json"), ("research_log_path", "research_log.json")):
            expected = source + "/chatgpt/" + suffix
            if data.get(key) != expected:
                raise ValueError("Evidence and log must belong to this source run")
            result[key] = expected
        output = str(data.get("output_directory", ""))
        if not re.fullmatch(re.escape(source) + r"/chatgpt/reviewed-[0-9]{3}", output):
            raise ValueError("Output must be reviewed-NNN under this run")
        result["output_directory"] = output
        result["skip_gemini"] = data.get("skip_gemini", False)
        if not isinstance(result["skip_gemini"], bool):
            raise ValueError("skip_gemini must be boolean")
        if "digest_provider" in data:
            provider = data["digest_provider"]
            if not isinstance(provider, str) or provider not in {"auto", "gemini", "chatgpt", "skip"}:
                raise ValueError("Unsupported digest provider")
            result["digest_provider"] = provider
        if data.get("digest_evidence_path"):
            path = str(data["digest_evidence_path"])
            relative = Path(path)
            if (not path.startswith(source + "/chatgpt/") or relative.suffix != ".json"
                    or ".." in relative.parts or "\\" in path):
                raise ValueError("Digest evidence must belong to this source run")
            if result.get("digest_provider", "auto") in {"gemini", "skip"}:
                raise ValueError("Digest evidence requires auto or chatgpt")
            result["digest_evidence_path"] = path
        if result.get("digest_provider") == "chatgpt" and not result.get("digest_evidence_path"):
            raise ValueError("ChatGPT digest provider requires saved evidence")
    return result


def digest(request):
    return hashlib.sha256(json.dumps({k: v for k, v in request.items() if not k.startswith("_")}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def output(**values):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as handle:
            for key, value in values.items():
                handle.write(f"{key}={str(value).lower() if isinstance(value, bool) else value}\n")


def write_result(request, status, **extra):
    path = Path(RESULTS + request["request_id"] + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(request_id=request["request_id"], run_id=request["run_id"],
                   code_branch=target_branch(),
                   request_sha256=digest(request), status=status,
                   workflow_run_id=os.environ.get("GITHUB_RUN_ID"),
                   updated_utc=datetime.now(timezone.utc).isoformat(), **extra)
    path.write_text(json.dumps(payload, indent=2) + "\n")
    return path


def push_request_path(sha):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Missing event commit")
    changed = run("git", "diff-tree", "--root", "--no-commit-id", "--name-status", "-r", sha,
                  capture_output=True).stdout.splitlines()
    expected = re.escape(PREFIX) + r"[^/]+\.json"
    if len(changed) != 1 or not re.fullmatch(r"A\t" + expected, changed[0]):
        raise ValueError("Push must add exactly one new completion request and change no other files")
    return changed[0].split("\t", 1)[1]


def prepare():
    branch = target_branch()
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        path = os.environ.get("REQUEST_PATH_INPUT", "")
    elif os.environ.get("GITHUB_EVENT_NAME") == "push":
        path = push_request_path(os.environ.get("GITHUB_SHA", ""))
    else:
        raise ValueError("Unsupported request event")
    request = validate_request(path, json.loads(Path(path).read_text()))
    result_path = RESULTS + request["request_id"] + ".json"
    run("git", "fetch", "--quiet", "origin", branch)
    previous = subprocess.run(["git", "show", "origin/" + branch + ":" + result_path], text=True, capture_output=True)
    skip = False
    if previous.returncode == 0:
        prior = json.loads(previous.stdout)
        if prior.get("request_sha256") != digest(request):
            raise ValueError("A request ID cannot be reused with different settings")
        skip = prior.get("status") in {"VERIFIED", "VERIFIED_PARTIAL", "SELF_TEST_PASSED"}
        if prior.get("status") == "IMPORTED":
            # The saved output already exists. Retry remote verification only.
            request["_resume_commit"] = run("git", "log", "-1", "--format=%H",
                                             "origin/" + branch, "--", result_path,
                                             capture_output=True).stdout.strip()
        elif prior.get("status") == "FAILED" and request["action"] == "finish":
            for suffix in ("/chatgpt/gemini_checkpoint.json",
                           "/chatgpt/production_digest_checkpoint.json", "/gemini_request_usage.json"):
                checkpoint = request["source_directory"] + suffix
                saved = subprocess.run(["git", "show", "origin/" + branch + ":" + checkpoint],
                                       text=True, capture_output=True)
                if saved.returncode == 0:
                    Path(checkpoint).parent.mkdir(parents=True, exist_ok=True)
                    Path(checkpoint).write_text(saved.stdout)
    PREPARED.write_text(json.dumps(request, indent=2) + "\n")
    output(action=request["action"], request_id=request["request_id"], run_id=request["run_id"],
           source_directory=request["source_directory"], output_directory=request.get("output_directory", ""),
           result_path=result_path, skip=skip,
           digest_quota_required=(not skip and request["action"] == "finish"
                and not request.get("_resume_commit") and not request.get("skip_gemini")
                and request.get("digest_provider", "auto") in {"auto", "gemini"}))
    print("Validated request", request["request_id"], "(already complete)" if skip else "")


def execute():
    request = json.loads(PREPARED.read_text())
    if request["action"] == "self_test":
        write_result(request, "SELF_TEST_PASSED", source_collections=0, gemini_calls=0)
        print("Synthetic checks passed; no source collection or Gemini calls.")
        return
    if request.get("_resume_commit"):
        print("Import already saved; retry committed-output verification only.")
        return
    for key in ("evidence_path", "research_log_path", "digest_evidence_path"):
        if key not in request:
            continue
        if not Path(request[key]).is_file():
            raise ValueError("Missing saved input: " + request[key])
    env = dict(os.environ)
    if request.get("skip_gemini"):
        env["SCREENER_SKIP_GEMINI"] = "true"
    digest_args = []
    if "digest_provider" in request:
        digest_args.extend(["--digest-provider", request["digest_provider"]])
    if "digest_evidence_path" in request:
        digest_args.extend(["--digest-evidence", request["digest_evidence_path"]])
    try:
        run(sys.executable, "scripts/finish_full_screener_run.py",
            "--run-directory", request["source_directory"], "--evidence", request["evidence_path"],
            "--research-log", request["research_log_path"], "--output", request["output_directory"],
            *digest_args, env=env)
    except Exception as exc:
        write_result(request, "FAILED", error=str(exc), source_collections=0)
        raise
    write_result(request, "IMPORTED", output_directory=request["output_directory"], source_collections=0)


def publish(receipt=False):
    branch = target_branch()
    request = json.loads(PREPARED.read_text())
    if request.get("_resume_commit") and not receipt:
        output(commit=request["_resume_commit"])
        return
    paths = [RESULTS + request["request_id"] + ".json"]
    if receipt:
        paths += ["outputs/research/full_runs/" + request["run_id"] + ".json", "docs/SCREENER_STATE.json"]
    elif request["action"] == "finish":
        paths += [request["output_directory"], request["source_directory"] + "/chatgpt/gemini_checkpoint.json",
                  request["source_directory"] + "/chatgpt/production_digest_checkpoint.json",
                  request["source_directory"] + "/gemini_request_usage.json"]
    paths = [p for p in paths if Path(p).exists()]
    if not paths:
        raise ValueError("No completion progress to save")
    run("git", "config", "user.name", "github-actions[bot]")
    run("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    run("git", "add", "-f", "--", *paths)
    clean = subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0
    if not clean:
        run("git", "commit", "-m", "Save screener completion " + request["request_id"])
    for attempt in range(3):
        pushed = subprocess.run(["git", "push", "origin", "HEAD:" + branch])
        if pushed.returncode == 0:
            output(commit=run("git", "rev-parse", "HEAD", capture_output=True).stdout.strip())
            return
        run("git", "fetch", "origin", branch)
        run("git", "rebase", "origin/" + branch)
    raise RuntimeError("Could not save completion after three pushes")


def finalize():
    request = json.loads(PREPARED.read_text())
    receipt = Path("outputs/research/full_runs/" + request["run_id"] + ".json")
    if not receipt.is_file():
        raise ValueError("No verified completion receipt")
    value = json.loads(receipt.read_text())
    if (str(value.get("run_id")) != request["run_id"] or
            value.get("request_id") != request["request_id"] or
            value.get("output_directory") != request["output_directory"]):
        raise ValueError("Completion receipt does not match this request")
    status = "VERIFIED" if value.get("complete") is True else "VERIFIED_PARTIAL"
    write_result(request, status, receipt_path=str(receipt),
                 output_directory=request["output_directory"], source_collections=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "execute", "publish", "finalize"])
    parser.add_argument("--receipt", action="store_true")
    args = parser.parse_args()
    if args.command == "publish":
        publish(args.receipt)
    else:
        globals()[args.command]()
