# Automated Screener

Automated U.S. small/mid-cap aggressive-momentum system built from the frozen
Run List 620 Alpha and Mechanical Bull rules.

## What runs

- Evening snapshot after the completed session for next-session open entry.
- Morning snapshot near 9:55 a.m. Eastern for snapshot-price-to-close tracking.
- Frozen strategies: `V3R18-0213`, `V3R17-0313`, `V3R8-1073`.
- Mechanical Bull V6 tiers tracked separately: BUY, HOLD, MICRO, COMBINED.
- Frozen immutable picks, QQQ comparison, and incomplete-price protection.
- Separate evening and morning results. They are never blended silently.

## Automatic schedule

GitHub Actions runs two UTC alternatives for each Eastern-time schedule so DST
does not shift the actual run. The dispatcher exits unless the current Eastern
time is inside the correct window.

## Manual commands

```bash
pip install -e .
python scripts/run_evening.py --force
python scripts/run_morning.py --force
python scripts/score_due.py
pytest
```

## Data rules

- Picks are saved before outcomes are available.
- A repeated identical run is a no-op; changed picks under the same run ID fail.
- Missing outcome prices remain incomplete and are never changed to zero.
- Genuine zero-pick strategy runs score `0.00%`.
- Evening return: next regular-session open to close.
- Morning return: saved snapshot price to the same session close.
- QQQ uses the matching entry method and session.
- Strategy tiers are never pooled merely because they share a prompt.

The large collector in `collectors/smcolab_extended.py` is the latest Run List
620 multi-source collector. The smaller package around it owns validation,
snapshot separation, frozen execution, ledgers, and scoring.

