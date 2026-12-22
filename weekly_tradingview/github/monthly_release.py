"""Publish and restore verified monthly files in the screener's private GitHub Releases."""
import json
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory

from monthly import CAP_GROUPS, file_hash


def gh(*arguments, missing=False):
    result = subprocess.run(["gh", *map(str, arguments)], capture_output=True, text=True, timeout=600)
    if result.returncode:
        if missing and ("HTTP 404" in result.stderr or "release not found" in result.stderr.lower()):
            return None
        raise RuntimeError(f"GitHub command failed at {arguments[0]} {arguments[1]}")
    return result.stdout


def release_tag(month):
    if not re.fullmatch(r"\d{4}_(0[1-9]|1[0-2])", month):
        raise ValueError("Invalid month")
    return "tradingview-month-" + month.replace("_", "-")


def release_info(month, missing=False):
    release = gh("release", "view", release_tag(month), "--json", "body,url,assets", missing=missing)
    return json.loads(release) if release is not None else None


def identity(release):
    match = re.search(r"^Verified revision ([a-f0-9]{64})$", (release or {}).get("body") or "", re.M)
    return match[1] if match else None


def dates(release):
    match = re.search(r"^Verified trading dates ([0-9, -]+)$", (release or {}).get("body") or "", re.M)
    return set(match[1].split(", ")) if identity(release) and match else set()


def versioned(filename, revision):
    target = Path(filename)
    return f"{target.stem}_{revision}{target.suffix}"


def restore(month, release, destination):
    revision = identity(release)
    if revision is None:
        return None
    destination.mkdir()
    tag = release_tag(month)
    with TemporaryDirectory() as temporary:
        source = Path(temporary)
        gh("release", "download", tag, "--dir", source,
           "--pattern", f"*_{revision}.*")
        manifest = source / versioned("manifest.json", revision)
        if file_hash(manifest) != revision:
            raise RuntimeError("GitHub monthly manifest failed readback")
        body = json.loads(manifest.read_text())
        if body.get("month") != month:
            raise RuntimeError("GitHub monthly manifest has the wrong month")
        names = [f"{month}_{group}.{extension}" for group in CAP_GROUPS for extension in ("csv", "parquet")]
        supplemental = body.get("supplemental", {})
        if supplemental.keys() - {"news.json", "runs.json"}:
            raise RuntimeError("Unexpected supplemental archive file")
        for name in ["manifest.json", *names, *supplemental]:
            path = source / versioned(name, revision)
            if name in supplemental and file_hash(path) != supplemental[name]:
                raise RuntimeError(f"GitHub archive verification failed for {name}")
            path.rename(destination / name)
    return destination


def publish(month, release, bundle, trading_dates):
    if json.loads(gh("repo", "view", "--json", "isPrivate")).get("isPrivate") is not True:
        raise RuntimeError("Refusing to upload monthly data to a public repository")
    tag = release_tag(month)
    revision = file_hash(bundle / "manifest.json")
    if release is None:
        gh("release", "create", tag, "--title", f"TradingView monthly files {month.replace('_', '-')} ",
           "--notes", "Monthly files are being verified.", "--latest=false")
        release = release_info(month)
    prior = identity(release)
    known = {asset["name"] for asset in release["assets"]}
    files = {versioned(path.name, revision): path for path in sorted(bundle.iterdir())}
    with TemporaryDirectory() as temporary:
        stage = Path(temporary)
        upload = stage / "upload"
        upload.mkdir()
        readback = stage / "readback"
        pending = []
        for name, path in files.items():
            if name not in known:
                target = upload / name
                copyfile(path, target)
                pending.append(target)
        if pending:
            gh("release", "upload", tag, *pending)
        gh("release", "download", tag, "--dir", readback, "--pattern", f"*_{revision}.*")
        if any(file_hash(readback / name) != file_hash(path) for name, path in files.items()):
            raise RuntimeError("Monthly files did not match after GitHub download")
        notes = "\n".join([f"Verified revision {revision}",
                          f"Verified trading dates {', '.join(sorted(trading_dates))}", "",
                          "Current monthly downloads", "",
                          *(f"* [{path.name}]({release['url'].split('/tag/')[0]}/download/{tag}/{name})"
                            for name, path in files.items())])
        gh("release", "edit", tag, "--notes", notes)
    visible = release_info(month)
    if identity(visible) != revision or dates(visible) != trading_dates:
        raise RuntimeError("Monthly GitHub release pointer failed verification")
    if prior and prior != revision:
        pattern = re.compile(rf"(?:{month}_(?:Nano_Mid|Large_Mega|Unresolved)|manifest|news|runs)_([0-9a-f]{{64}})\.(?:csv|parquet|json)")
        for asset in visible["assets"]:
            match = pattern.fullmatch(asset["name"])
            if match and match[1] not in {revision, prior}:
                try:
                    gh("release", "delete-asset", tag, asset["name"], "--yes")
                except RuntimeError:
                    print("Monthly results verified. An older redundant revision could not be removed.")
    return visible["url"]
