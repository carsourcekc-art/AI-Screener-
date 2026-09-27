#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / "config/frozen_prompt_manifest.json").read_text(encoding="utf-8"))
failed = []
for name, expected in manifest.items():
    actual = hashlib.sha256((ROOT / "prompts" / name).read_bytes()).hexdigest()
    if actual != expected:
        failed.append(name)
if failed:
    raise SystemExit("Frozen prompt hash mismatch: " + ", ".join(failed))
print(f"Verified {len(manifest)} frozen prompt files")

