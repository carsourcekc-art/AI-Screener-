#!/usr/bin/env python3
"""Create a research CSV from a captured day using original or changed filters."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener.archive import read_archive, write_frame, write_json
from screener.profiles import load_settings, profile_view, fingerprint


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--profile", choices=["current", "expanded"], default="expanded")
    parser.add_argument("--settings", type=Path, help="New settings; omitted means use the day’s original filters")
    parser.add_argument("--output", type=Path, help="Optional research output path")
    args = parser.parse_args()
    frame, manifest = read_archive(args.manifest)
    settings = load_settings(args.settings) if args.settings else manifest["settings"]
    if not set(settings["profiles"][args.profile]["exchanges"]) <= set(manifest["settings"]["profiles"]["archive"]["exchanges"]):
        raise ValueError("Requested exchanges were not captured in this archive")
    view = profile_view(frame, settings, args.profile)
    digest = fingerprint(settings["profiles"][args.profile])
    output = args.output or ROOT / f"outputs/research/views/{manifest['session_date']}_{args.profile}_{digest[:12]}.csv"
    write_frame(output, view)
    write_json(output.with_suffix(".settings.json"), {
        "session_date": manifest["session_date"], "source_archive_sha256": manifest["files"]["archive_full.csv.gz"]["sha256"],
        "profile": args.profile, "effective_filters": settings["profiles"][args.profile],
        "profile_sha256": digest, "rows": len(view),
    })
    print(f"Saved {len(view)} rows: {output}")


if __name__ == "__main__":
    main()
