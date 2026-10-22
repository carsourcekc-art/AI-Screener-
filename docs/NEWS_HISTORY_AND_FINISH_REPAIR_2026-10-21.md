# News history and finish repairs — 2026-10-21

## Delivered and checked offline

The user authorized production repairs and small checks while reserving credits for a later large run. Four GPT-6.1 Sol high agents handled collection, import/contracts, reviewed digests and GitHub diagnostics; one GPT-6 Luna low agent updated operating prompts. The GPT-6.1 Sol coordinator integrated the work and saved it. No new stock collection, full/live screener run, ticker research, Gemini/market-provider call, manual workflow dispatch, payment change or schedule activation occurred. Local test dependencies were installed from the project's declared requirements; no repository dependency was added.

| Period | Headline | Date | Age | Calendar age at saved New York cutoff |
|---|---|---|---|---|
| Current | News Title | News Date | News Days Old | 0–7 days inclusive |
| Second week | News 2w | News 2w Date | News 2w Days Old | 8–14 days |
| Third week | News 3w | News 3w Date | News 3w Days Old | 15–21 days |
| Fourth week | News 4w | News 4w Date | News 4w Days Old | 22–28 days |

Example for an October21 file: `News Date=10/20/26`, `News Days Old=1d`. These are separate fields, fixed to the file's saved cutoff. Calendar days include weekends. A story is assigned to one period using its original publication; the latest eligible distinct story is selected for each period. Stories older than28 days stay outside the four fields. An original date never becomes a fetch/update time.

Both CSV exports contain the fields, including empty columns where nothing eligible was found. Extended evidence retains links, original publication values, period statuses and unresolved candidates. A blank is not proof that no news existed. Page-verified publication and dated source metadata have different statuses. Date-only stories at a partial-day cutoff remain unresolved until the whole publication day is eligible; no clock time is invented. Existing Title2/Title3 ancillary slots remain recent-news only.

Collection scans the same28-day history once within existing request/time budgets, with shared caching and35-day ledger retention. It does not run four complete source searches per ticker. Live request/runtime/coverage effects have not yet been measured. Sources can return less than28 days of history; the field definition does not manufacture historical coverage. Undated, conflicting and future candidates remain saved as unresolved evidence rather than causing a whole-run failure.

New research contracts explicitly store `news_contract_version=2`, `news_window_days=28` and `primary_news_window_days=7`. Missing weekly fields enter the saved queue. Reviewed imports derive the period from publication dates, reject conflicting labels or duplicate URLs individually and preserve other valid imports. An actual per-company28-day search can declare a `fields` array for all four news periods; its receipt counts as one source call. Original-date findings are evaluated for the relevant period. Report counts now distinguish total news additions, current-news additions and additions by period. Historical four-day contracts and outputs remain unchanged and resumable.

## ChatGPT digest fallback

The finish step accepts a reviewed ChatGPT artifact without making an OpenAI API call. It considers every eligible missing recent-news digest, including original source headlines and newly imported headlines. It preserves existing digests, updates both exports, and saves the submitted artifact plus acceptance/rejection report in the output manifest. ChatGPT/headline-only provenance is explicit; this does not claim that full articles were read. Historical news periods are not silently mixed into a recent-news digest.

Run, cutoff, baseline hashes, exact pre-digest export bytes, ticker and news signatures bind the artifact to its sources. Missing/foreign citations, unknown or duplicate tickers, changed inputs and unreviewed entries are rejected without losing valid peer digests. Sparse short CSVs need not contain the full export's source metadata; the full export supplies the evidence while shared title/date fields must agree.

Available finish options:

- `--digest-provider auto|gemini|chatgpt|skip`
- `--digest-evidence PATH` for the reviewed artifact
- `--digest-template PATH` to prepare only a bound blank review artifact offline

`auto` uses a supplied reviewed artifact first. Otherwise it uses Gemini when available; a missing key records that ChatGPT review evidence is needed and keeps useful output. This script does not itself invoke conversation agents. The operating prompt must perform the ChatGPT review step below.

### Exact conversation finishing sequence

1. Finish the saved per-ticker research, merge real receipts and freeze the cumulative reviewed evidence. Choose a new reviewed output directory; never overwrite the source or a prior revision.
2. Run the finish command with the same source/evidence/log/output arguments and add `--digest-template PATH_TO_NEW_TEMPLATE`. It stages the reviewed news and writes the template only; it neither calls a model nor finalizes the run.
3. ChatGPT/Luna reviews the template's saved headline evidence in batches of at most20 tickers, filling only `digest`, `reviewed`, `reviewed_by`, and `reviewed_at_utc`. Use factual concise sentences with the supplied bracketed evidence IDs. Save cumulative review progress every batch. Preserve the original metadata, signatures and source evidence. Leave unsupported summaries unreviewed. Do not claim Gemini identity or full-article verification.
4. Run `scripts/finish_full_screener_run.py` with the same source/evidence/log/output arguments plus `--digest-provider chatgpt --digest-evidence PATH_TO_REVIEWED_TEMPLATE`. The command makes no ChatGPT API request. When Actions is unavailable, execute locally from verified saved sources and use the working GitHub connector for publication.
5. Publish both CSVs and every manifest sidecar, fetch the exact committed bytes, verify them and save the final receipt. Report unresolved fields/digests honestly. Do not recollect stocks to finish this sequence.

Example structure (replace each PATH with the saved run's actual path, all under outputs/research):

```bash
python scripts/finish_full_screener_run.py \
  --run-directory SOURCE_PATH --evidence EVIDENCE_PATH \
  --research-log LOG_PATH --output NEW_OUTPUT_PATH \
  --digest-template NEW_TEMPLATE_PATH

# Conversation workers review and save NEW_TEMPLATE_PATH, then:
python scripts/finish_full_screener_run.py \
  --run-directory SOURCE_PATH --evidence EVIDENCE_PATH \
  --research-log LOG_PATH --output NEW_OUTPUT_PATH \
  --digest-provider chatgpt --digest-evidence NEW_TEMPLATE_PATH
```

The completion request schema and manual completion workflow accept the digest provider/evidence path. Old request identities remain unchanged when new options are omitted. No request was submitted by this implementation. Current entry instructions distinguish an authorized new run from continuing an existing one; a verified complete-with-gaps run is finished and its optional gaps do not automatically force an old research retry.

## GitHub issue: diagnosed, account resolution still required

The existing run39484731640 summary explicitly says its job was not started because recent account payments failed or the spending limit needs to increase. The combined wording does not identify which condition applies. This was read in the signed-in GitHub UI after the connector could not expose the two annotations. The other annotation is an Ubuntu runner migration notice, not the stated error.

File connector access and local finishing work. Future GitHub-hosted source collection still requires resolving the account condition. No code repair can change it; no payment or spending limit was changed. Do not repeat identical job probes while this condition is unchanged. See [exact diagnostic](diagnostics/GITHUB_READINESS_2026-10-21.md). Gemini key/provider readiness is separate and remains unproved live.

## Additional workflow syntax repair

Saving the code exposed an existing invalid `run-name` in research-screener.yml. GitHub automatically created validation-only failure39666197256 with zero jobs; it did not execute collection or use a runner. Its exact error was an unclosed expression on line2. The unquoted YAML title contained a space followed by `#`, which truncated the expression as a comment. The title now uses a folded scalar, preserving both request-ID and run-number names. Two added offline checks cover the parsed title and manual-only trigger. The943-test pass below includes them. No workflow was manually dispatched.

## Actual verification

- Final offline suite: **943 tests passed, 125 subtests passed**, 39.53 seconds, six non-failing warnings.
- Command: `PYTHONPATH=src python -m pytest -o addopts='' -q --junitxml=...`.
- Eight frozen strategy prompt hashes verified unchanged.
- Changed Python modules compile; `git diff --check` passes.
- Tests cover0/7/8/14/15/21/22/28/29-day boundaries, New York/DST dates, future timestamps, partial-day date-only uncertainty, old headline migration, blank-present exports, source cache/retention, no duplicate stories, checkpoint recovery, legacy/new contracts, field ownership/receipts, both-CSV reviewed digest finalization, sparse short metadata, provider choice, template-only CLI and pinned saved-window rejection.
- Initial expanded checks exposed two incomplete local fixture downloads and three absent saved evidence files; these were restored from the pinned repository before the final pass. Existing mocked readback fixtures were updated to include the historical cutoff/window now checked by the verifier. No source values were altered to clear a test.

These checks use small saved fixtures and mocked HTTP/model responses; they are not a fresh live run or an assurance that external accounts/providers will never fail.

## Still pending

- Account payment/spending condition for GitHub Actions; no authorized financial/account changes made.
- Live Gemini key/provider validation and a later authorized full run; schedules remain paused.
- Wider source coverage/benchmarking, missing financial-data entitlements and transaction-field definition work from the repair list. Do not repeatedly call a known empty-balance/restricted source.
- Optional indicators, sentiment and historical backtesting remain deferred.

Saved run39392576802 and its500 rows/79 accepted additions remain at their original verified output commit `ef34716e66703a20b5b2fd26f224fcbc76a9846e`. None of today's fixture findings was imported into it.
