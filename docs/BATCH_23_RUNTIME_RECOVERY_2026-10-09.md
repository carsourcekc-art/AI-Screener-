# Batch23: current-file source recovery and insider cache repairs

The new October8 final375-row file had zero insider aggregates and zero six
five-year high/low outputs. Final-file population is a separate check from
accepted definitions, source comparisons and unit tests.

## Five-year failure and bounded recovery

The original job113718199092 requested4873 five-year histories. Logs identify
1576 distinct tickers with YFRateLimitError, including every one of the375 final
current candidates. The archive contains3297 populated extrema, exactly the
remaining4873 minus1576. The archive/export path retained available values;
there was no demonstrated exporter loss.

Current candidates ran early while the provider was rate-limited. The new
shared helper retries only missing current-profile histories once after the
broad pass, one outer batch at a time, up to15 batches of25 and90 seconds before
starting another batch. An already-started callback retains its existing
request timeout. Exact snapshot dates, split-adjusted OHLC definition and valid
existing values stay unchanged. Completed recovered batches save immediately.
No stale values, unconstrained retries or archived-file overwrites are used.

Five tests cover actual collector code through immutable capture/archive/current
CSV export, preservation of unrelated working values, exact dates, future and
outside-window exclusion, time/batch limits, provider failure and cache saves.

A bounded local live check used one25-symbol batch from the actual current file.
All25 were rate-limited again, so it recovered zero. The retry process is
implemented and tested; Yahoo availability and fresh-file population remain
unresolved. Do not claim this live pass filled fields. Persistent raw history
with safely checked incremental updates remains a possible later improvement.

## Insider shared process repairs

- Fresh but empty/malformed ticker-to-CIK caches must refresh. Valid cached
  identities and extra source metadata are preserved without extra requests.
- Only explicitly successful/check-complete activity flags can reuse an
  aggregate. Unknown flags and future exceptions retry within existing budgets.
- Missing mapping, invalid identity, submission HTTP status, request/JSON
  failure and processing exception type are distinct flags. No raw response or
  exception content is exposed, and failures do not become zero or partial totals.
- Fresh status replaces an old failed placeholder; existing verified working
  flags, counts and amounts are preserved if the refresh is unavailable.

The original all375 generic flags could reflect missing identity, blocked
index access or a processing failure. Its precise underlying cause was not
recorded; no one of these is asserted proven. The fixes prevent known process
failures and expose the next run's actual failure surface.

A20-second, three-request SEC access probe is now included in GitHub Quick
Verification. It checks two exact issuer indices and one immutable XML, never
fills individual ticker values, and saves status/validated identity without
response bodies or contact/exception text. All three checks returned HTTP200
with verified data locally; local connectivity does not prove GitHub connectivity.

## Validation and limits

550 tests+31subtests passed locally; all changed Python modules compile and eight
frozen prompts verify unchanged. No strategy filter, accepted ratio, ownership
value or archived snapshot changed. No daily GPT calls were added. Daily news
coverage and ownership accuracy remain their existing separate source problems.

Evidence: docs/evidence/batch23_runtime_rate_limits_2026-10-09.json,
batch23_five_year_live_recovery_2026-10-09.json and
batch23_sec_access_local_2026-10-09.json. The save-race correction is batch24.

## Saved and remote-verified follow-through

Implementation be52c9874358cebb586d980bf69dc7c4d98ea95f saved17 files verified by
Git blob hashes and five exact readbacks. Quick37963380501 and Daily37963380511
both succeeded on GitHub:550 tests+31subtests. The quick source check had no
source errors, and all three SEC probes returnedHTTP200 with verified identities.
Daily startup recorded the correct implementation and reused the saved October8
snapshot, avoiding duplicate collection/save conflict. This replay does not
verify new-field population.

A bounded actual-collector check on the first three current-file rows saved nine
verified immutable XML documents but did not complete any issuer window within
the existing20-second budgets. Totals correctly remain blank; cached source
identities/hashes are recorded in batch23_insider_live_process_2026-10-09.json.
Neither this sample nor the SEC connectivity probe establishes overall coverage
or Finviz equivalence. Shared request pacing follows as batch25.
