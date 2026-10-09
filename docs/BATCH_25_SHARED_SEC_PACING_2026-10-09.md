# Batch25: one shared SEC request gate with durable late-document recovery

All seven legacy SEC GET sites now share one thread-safe gate with at most
8 request starts per second across SEC www/data hosts. This repairs an actual
process gap: per-worker sleeps did not enforce a shared access rate. It is not
asserted to explain the original375 generic failures. Other providers and
request counts are unchanged; no retries or source substitutions were added.

Root routes ticker mapping, company facts, fundamental/sector submission data,
insider indices, continuation pages and raw ownership XML through this one
client. Issuer-bound adapters retain the existing20-second issuer deadline and
90-second stage limit. Wait time reduces the original request timeout; expired
requests do not start or consume future slots. Redirects cannot add unpaced
requests. Standalone use without the repository helper retains its prior path.

An already-started XML response may arrive late. The document-cache adapter
returns that response only for normal identity/XML validation and saving before
the cache raises timeout. Invalid late XML is not saved, late indices are
rejected, and no late response releases a partial numerical aggregate. This
preserves the previously implemented durable recovery rather than discarding
all work at the end of a time budget. Root now labels that case time budget.

24 dedicated tests cover concurrent shared spacing, timeout/deadline inclusion,
abandoned waiters, source validation, cache hits, late verified and invalid XML,
and actual collector cold→warm and late→resumed complete processing. A cold
2-document issuer uses index+2XML; warm processing uses only its index. A late
first document is saved while totals remain blank; the next pass downloads only
the missing XML and completes unchanged totals. No real sleeps/network are used
by these deterministic tests. Full local validation passed: **574 tests + 31
subtests**, changed production modules compile, and all eight frozen prompts
remain unchanged. Remote verification follows after publishing.

Official access policy checked: https://www.sec.gov/about/webmaster-frequently-asked-questions
(Developers/programmatic downloads).

Remote verification passed at5480b1a506347a3dce02563f4c794c59a2ccc0ca:
Daily37965210118 and Quick37965210141 each574 tests+31subtests; all3 SEC
probes verifiedHTTP200 and bounded source errors empty. Nine published blobs
match local Git hashes; three critical files have exact plaintext readback.
Daily reused October8; source population still needs a genuinely new run.
