# Batch24: queued runs refresh already saved immutable outputs

Original daily run37899409617 saved the October8 snapshot, archive and pick
ledgers successfully. Queued run37903551470 checked out its older triggering
commit, which lacked those outputs, collected October8 again and then failed
its final rebase on conflicting immutable files. The first saved outputs remain
intact and the later artifact was retained. This was a save race, not evidence
that both collections failed.

Daily workflow startup now fetches and fast-forwards to latest saved main before
window checks or collection. Queued jobs see previously published snapshots and
reuse them. The actual collection checkout SHA is recorded in the job output
and summary. Complete history checkout makes ancestry verification explicit;
divergent histories are refused. Existing single-job concurrency and final
conflict refusal remain unchanged; no immutable overwrite is permitted.

Behavioral temporary Git tests start from an old detached checkout, publish
newer immutable outputs/code, run the exact refresh shell and the actual
evening runner, confirm provider collection is skipped, preserve snapshot
bytes, and publish subsequent output metadata cleanly. Divergent startup and
conflicting final outputs remain refused. Full local550 tests+31subtests passed.
Remote workflow validation follows after this batch is saved.
