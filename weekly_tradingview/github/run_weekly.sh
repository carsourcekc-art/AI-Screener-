#!/usr/bin/env bash
set -euo pipefail

started=$(date -u +'%Y-%m-%dT%H:%M:%S+00:00')
workspace=$(mktemp -d)
trap 'rm -rf "$workspace"' EXIT
mkdir "$workspace/results"

read -r file tag < <(PYTHONPATH=weekly_tradingview python - "$started" <<'PY'
from datetime import datetime
from pathlib import Path
import sys
from screener import session_date, workbook_path
path = workbook_path(Path('.'), session_date(datetime.fromisoformat(sys.argv[1])))
print(path.name, path.stem.lower())
PY
)

if gh release view "$tag" --json assets > "$workspace/assets.json" 2>"$workspace/release_error"; then
    previous=$(python - "$workspace/assets.json" <<'PY'
import json
import sys
with open(sys.argv[1]) as source:
    assets = [item for item in json.load(source)["assets"] if item["name"].endswith(".xlsx")]
print(max(assets, key=lambda item: item["name"])["name"] if assets else "")
PY
)
    if [[ -n "$previous" ]]; then
        gh release download "$tag" --pattern "$previous" --output "$workspace/results/$file"
    fi
    release_exists=1
elif grep -Eqi 'not found|404' "$workspace/release_error"; then
    release_exists=0
else
    cat "$workspace/release_error" >&2
    exit 1
fi

args=(--output "$workspace/results" --started-at "$started")
if [[ -n "${TICKER_LIMIT:-}" ]]; then args+=(--limit "$TICKER_LIMIT"); fi
if [[ -n "${NEWS_TICKERS:-}" ]]; then args+=(--news-tickers "$NEWS_TICKERS"); fi
if [[ -n "${NEWS_PER_TICKER:-}" ]]; then args+=(--news-per-ticker "$NEWS_PER_TICKER"); fi
python weekly_tradingview/screener.py "${args[@]}"

stamp=$(date -u -d "$started" +'%Y%m%d_%H%M%S')
asset="${file%.xlsx}_${stamp}_${GITHUB_RUN_ID}_${GITHUB_RUN_ATTEMPT}.xlsx"
mv "$workspace/results/$file" "$workspace/$asset"
python - "$workspace/results/latest.json" "$asset" > "$workspace/notes.md" <<'PY'
from pathlib import Path
import json
import os
import sys
receipt = json.loads(Path(sys.argv[1]).read_text())
asset = sys.argv[2]
print(f'**{receipt["trading_date"]}** · {receipt["status"]}')
print(f'\n{receipt["stocks"]:,} stocks · {receipt["news"]:,} headlines retained · '
      f'news attempted for {receipt["news_checked"]:,} of {receipt["news_target"]:,} tickers')
if receipt.get("field_fallback"):
    print('\nTradingView rejected optional columns. Available core data was preserved.')
if receipt["news_stop_codes"]:
    codes = ', '.join(f'HTTP {code}' for code in receipt['news_stop_codes'])
    print(f'\nTradingView stopped news collection ({codes}). The download is partial.')
run = f'{os.environ["GITHUB_SERVER_URL"]}/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
print(f'\n[Run details]({run})')
download = f'{os.environ["GITHUB_SERVER_URL"]}/{os.environ["GITHUB_REPOSITORY"]}/releases/download'
print(f'\n[Download weekly Excel]({download}/{Path(receipt["file"]).stem.lower()}/{asset})')
print('\n### Market Summary')
for section, item, change, details, url in receipt["market"]:
    if change is None and section != "Market headlines":
        continue
    label = item.replace("[", "\\[").replace("]", "\\]")
    if url and url.startswith("https://www.tradingview.com/"):
        label = f'[{label}]({url})'
    print(f'* {label}' + (f' · {change:+.2f}%' if change is not None else ''))
PY
if [[ "$release_exists" == 0 ]]; then
    gh release create "$tag" "$workspace/$asset" --title "${file%.xlsx}" --notes-file "$workspace/notes.md" --latest=false
else
    gh release upload "$tag" "$workspace/$asset"
    if ! gh release edit "$tag" --notes-file "$workspace/notes.md"; then
        echo "::warning::The workbook was uploaded, but the release summary could not be refreshed."
    fi
fi
cat "$workspace/notes.md" >> "$GITHUB_STEP_SUMMARY"

# Archive full runs only. The dated copy survives until the upload step finishes.
if [[ -z "${TICKER_LIMIT:-}${NEWS_TICKERS:-}${NEWS_PER_TICKER:-}" ]] &&
    python -c 'import json,sys; sys.exit(bool(json.load(open(sys.argv[1]))["news_stop_codes"]))' "$workspace/results/latest.json"; then
    run_date=$(python -c 'import json,sys; from datetime import date; print(date.fromisoformat(json.load(open(sys.argv[1]))["trading_date"]))' "$workspace/results/latest.json")
    archive="$RUNNER_TEMP/TradingView_Screener_$run_date.xlsx"
    mv "$workspace/$asset" "$archive"
    archive_receipt="$RUNNER_TEMP/TradingView_Screener_${run_date}_receipt.json"
    cp "$workspace/results/latest.json" "$archive_receipt"
    PYTHONPATH=weekly_tradingview python weekly_tradingview/github/export_month.py "$run_date" \
        --workbook "$archive" --started "$started" --run-id "$GITHUB_RUN_ID" \
        --news "$workspace/results/latest_news.json" >> "$GITHUB_STEP_SUMMARY"
    printf 'archive=%s\nreceipt=%s\nmonth=%s\ntrading_date=%s\n' "$archive" "$archive_receipt" "${run_date:0:7}" "$run_date" >> "$GITHUB_OUTPUT"
fi

update_results_index() {
    # Publish the dated index only after GitHub has accepted the workbook download.
    index_path=weekly_tradingview/past_runs/README.md
    index_worktree="$workspace/index"
    git config user.name 'github-actions[bot]' || return 1
    git config user.email '41898282+github-actions[bot]@users.noreply.github.com' || return 1
    git fetch --no-tags origin main || return 1
    git worktree add --detach "$index_worktree" FETCH_HEAD || return 1
    for attempt in 1 2 3; do
        git -C "$index_worktree" fetch --no-tags origin main || continue
        git -C "$index_worktree" reset --hard FETCH_HEAD || continue
        python weekly_tradingview/github/publish_results.py "$index_worktree/$index_path" \
            "$workspace/results/latest.json" "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" \
            "$tag" "$asset" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" || continue
        git -C "$index_worktree" add "$index_path" || continue
        if git -C "$index_worktree" diff --cached --quiet; then return 0; fi
        git -C "$index_worktree" commit -m "Index TradingView results for run $GITHUB_RUN_ID" || continue
        if git -C "$index_worktree" push origin HEAD:main; then return 0; fi
    done
    return 1
}
if ! update_results_index; then
    echo "::warning::Files were saved in Releases, but the run history page could not be updated."
fi

python - "$workspace/results/latest.json" <<'PY'
from pathlib import Path
import json
import sys
receipt = json.loads(Path(sys.argv[1]).read_text())
if receipt["news_stop_codes"]:
    codes = ', '.join(f'HTTP {code}' for code in receipt['news_stop_codes'])
    sys.exit(f'TradingView stopped news collection ({codes}) after '
             f'{receipt["news_checked"]:,} of {receipt["news_target"]:,} tickers. '
             'Partial results were published.')
PY

