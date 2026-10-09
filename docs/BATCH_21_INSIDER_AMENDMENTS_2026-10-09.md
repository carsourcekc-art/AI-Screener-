# Batch 21: SEC Form 4/A linkage and replacement scope

Three real 2026 amendments and their original filing candidates were inspected
in six bounded web calls. A follow-up of four live SEC requests proved the OMDA
original link through complete-date enumeration and exact XML identities,
without an explicit original accession in the amendment. A narrow deterministic full-restatement resolver is now integrated into the
collector. It requires a complete index with no continuation pages, exact
original identities, explicit full replacement scope and resolution of every
amendment in the complete window. Partial corrections and uncertain chains
remain blocked. No ticker rules or request/time limits were increased. Evidence is recorded in
`docs/evidence/batch21_insider_amendments_2026-10-09.json` and
`docs/evidence/batch21_insider_unique_link_probe_2026-10-09.json`.

## Source findings

The SEC's March 2026 Form 4, General Instruction 9(a)-(c), permits additions of
transaction lines, amendments of selected complete lines, and other changes
explained in footnotes. For additions and selected-line amendments, unchanged
original lines are omitted. Consequently, a Form 4/A is not generally a complete
replacement transaction set.

The historical SEC Ownership XML Technical Specification Version 3, section 3.5
and Appendix C, types `dateOfOriginalSubmission` as a date and maps it to the
printed date-original-filed field. It is not an accession identifier. The later
official Version 5.2 index was also inspected, but its compressed taxonomy was
not downloaded within this pass. This review makes no claim that the historical
schema is the current taxonomy or that all current schema fields were checked.
The observed 2026 filings themselves identify originals by date in their
footnotes; none of these three references names the original accession.

## Actual filing comparisons

These are source comparisons, not complete issuer-window aggregates or
Finviz-equivalence evidence. The initial search identified manual candidates.
The follow-up verified OMDA filing dates and source identity through the live
submissions index and raw ownership XML; MSTR and YSS remain manual candidates.

| Filing pair | Original sale shares | Amendment sale shares | Observed change and blocker |
| --- | ---: | ---: | --- |
| OMDA, Steven L. Cook; June 24 original, July 8 amendment | 17,950 | 17,950 | Explicit full restatement adds exercise lines and changes post-sale ownership from 169,259 to 187,209. The original accession is not stated; subsequent complete-date/CIK enumeration verifies the original link, and the filing family resolves at the July 8 historical cutoff. The complete current issuer window remains unverified. |
| MSTR, Andrew Kang; May 20 original, May 21 amendment | 5,597 | 5,597 | Price correction splits one sale into 565 and 5,032 shares. Other original items remain unchanged; the original includes an exercise, derivative transaction and three preferred stock holdings omitted from the amendment. |
| YSS, BlackRock Portfolio Management; August 6 original, August 10 amendment | 661,999 | 674,604 | Footnote describes omitted sales totaling 12,605 shares; displayed grouped rows change, and one unchanged sale quantity repeats with changed remaining ownership. This is not an add-only collection of missing lines. No full restatement or original accession is stated. |

All six displayed sale-table sums were checked arithmetically. For OMDA and
MSTR, equal P/S quantities show only that this particular sales-share sum is
unchanged. They do not prove complete filing equivalence, security-class scope,
owner identity, or that an amendment chain is fully covered. Footnotes and
holdings can change even when transaction totals agree.

Adding original and amendment transactions would double the OMDA and MSTR sale
counts. Replacing every original with the entire amendment would discard
unchanged MSTR data. Matching individual rows only by date, person, quantity or
price cannot reliably handle splits, corrections, legitimately identical rows,
grouped trades or changed ownership explanations. An original date or a single observed date match alone does not establish a
unique source link. Complete candidate enumeration plus exact XML identity can
establish such a link without an explicit accession reference.

## Next implementable path

A narrow deterministic resolver can identify an original through either an
explicit accession reference or complete checked original-date enumeration.
The latter requires every original candidate on that date, exact issuer CIK and
reporting-owner CIK set, matched report period and relevant security identity,
and no other matching original. It also needs explicit full replacement scope,
complete amendment-chain coverage and security-class provenance. Date-only or
nearest-accession matching remains unsupported.

The follow-up fetched OMDA's live submissions JSON and three raw XML documents
in four requests, taking approximately 10 seconds of network time. The checked
index contains 232 entries spanning June 2014 through October 7, 2026, with no
continuation files. On June 24, 2026 it lists exactly two original Form 4s:
`0001610717-26-000292` and `0001610717-26-000291`. The amendment and original 292
share issuer CIK `0001611115`, owner CIK set `{0002067605}`, report period
`2026-06-22` and Common Stock identity. Original 291 instead has owner CIK
`0002021724`. The amendment XML contains `dateOfOriginalSubmission=2026-06-24`
and an explicit full restatement declaration. This proves the unique original
link for the inspected pair; an explicit accession is not an indispensable rule.

The first follow-up did not inspect the complete amendment chain. A subsequent
bounded fixture pass fetched every amendment filed between the original date
and July 8, 2026, plus both original-date candidates. At that historical cutoff,
all nine amendment XML documents are present and checked. Only accession 328
matches the exact original owner, period and original filing date. The complete
family therefore resolves to 328, with its XML retained unchanged. This is a
filing-family proof, not a complete issuer activity aggregate.

The current October 9 family remains blocked because later amendment XMLs are
missing from this fixture set. The historical July 8 proof neither fills current
production values nor changes archived outputs.

A separate runtime provider could resolve this limitation if its licensed API
returns complete dated insider transactions or aggregates and documents
amendment reconciliation, duplicate reporter treatment, security-class scope and
window completeness. GitHub Actions also needs deployable runtime credentials;
connected plugin access alone does not provide them. A provider result without
these checks must not fill the missing fields.

Manual or AI-assisted review can prepare a reviewed reconciliation record with
original/amendment accessions, changed-line mapping, source evidence and scope.
That review produces a reviewed dataset, not an unattended collector fill.
No numerical guesses, fake zeros or partial activity totals were introduced.

## Official sources inspected

- Form 4 instructions, revision March 2026: https://www.sec.gov/files/form4.pdf
- Historical Ownership XML Version 3: https://www.sec.gov/info/edgar/ownershipxmltechspec-v3.pdf
- Later Ownership XML Version 5.2 index: https://www.sec.gov/files/info/edgar/specifications/ownershipxmltechspec.htm
- OMDA amendment: https://www.sec.gov/Archives/edgar/data/1611115/000161071726000328/xslF345X06/form4a.xml
- OMDA original candidate: https://www.sec.gov/Archives/edgar/data/1611115/000161071726000292/xslF345X06/form4.xml
- MSTR amendment: https://www.sec.gov/Archives/edgar/data/1050446/000182517026000004/xslF345X06/ownership.xml
- MSTR original candidate: https://www.sec.gov/Archives/edgar/data/1050446/000182517026000002/xslF345X06/ownership.xml
- YSS amendment: https://www.sec.gov/Archives/edgar/data/2086587/000205211326000810/xslF345X06/primary_doc.xml
- YSS original candidate: https://www.sec.gov/Archives/edgar/data/2086587/000205211326000809/xslF345X03/primary_doc.xml

Follow-up official sources: https://data.sec.gov/submissions/CIK0001611115.json and https://www.sec.gov/Archives/edgar/data/1611115/000161071726000291/form4.xml . The OMDA pair was fetched from the raw XML URLs recorded in the follow-up evidence.

## Pure helper and real fixtures

`collectors/insider_amendments.py` exports
`resolve_full_restatement_family(submission_filings, documents,
original_accession, issuer_cik, as_of)`. Its result contains the original and
effective accession, the exact effective XML, replaced accessions, or a blocker.
It performs no requests or numeric aggregation. It currently requires an SEC
index with no unchecked continuation pages, every original-date candidate XML,
and every amendment XML filed between that date and the target date. It rejects
multiple original matches, multiple same-family amendments, partial declarations,
changed owner/period linkage, changed non-derivative titles, footnote-qualified
security titles, unsupported derivative underlying classes, malformed identity
and missing source XML. All unrelated source rows and footnotes remain intact;
only a proved complete replacement supersedes the original within this family.

The caller must already verify each XML's exact immutable SEC URL and index
provenance. Resolving one family does not authorize summing an issuer history
with unresolved other amendments. Production now invokes the whole-window
wrapper only when the index has no unchecked continuation pages. It fetches and
validates exact document types under the existing cache/request budgets and
parses effective records only after all required families resolve. A single
unresolved amendment blocks the aggregate. Standalone use without the resolver
and histories with continuation pages retain the original amendment rejection.

Public raw SEC fixtures are under `tests/fixtures/amendments_oct9/`: eleven XML
files and the complete submissions JSON. They were fetched in twelve requests,
with at most six concurrent XML requests; the XML pass took about nine seconds.
Hashes, URLs and the historical success/current-cutoff rejection are recorded in
`docs/evidence/batch21_insider_fixture_fetch_2026-10-09.json`. The 30 focused tests
passed; the module compiled. The tests preserve the real sale, both added
exercise rows and both derivative transactions, and verify missing unrelated
amendments, future-date exclusion, ambiguous originals, partial statements,
scope changes, invalid identities and unresolved chains. Mutated fixtures are
negative safeguards, not new numerical source evidence.


The same module also provides
`reconcile_verified_history(submission_filings, documents, candidates,
issuer_cik, as_of, cutoff=...)`. It verifies the exact candidate set against all
eligible index records in the inclusive window, requires every eligible XML,
uniquely identifies each amendment's original from complete original-date
candidates, requires the original within the window, and consumes every
amendment through the family resolver. It returns no records if any amendment
remains unresolved. Effective records carry the original accession and an
explicit `full_restatement_verified` flag while preserving source XML exactly.
Unrelated originals remain separate records.

A positive whole-window mechanics test uses a clearly synthetic complete
three-record index together with the real OMDA original, competing original and
amendment XML. It verifies one replacement plus retention of the unrelated
original. This is not a live whole-window coverage result. The actual issuer
index contains 24 eligible filings from June 24 through July 8 and includes a
partial amendment tied to an outside-window original; the real window correctly
rejects with the bounded fixture set. No additional source requests were made
for the wrapper tests. Successful family reconciliation does not justify
publishing a partial issuer aggregate.

## Collector integration verification

The actual collector passes a synthetic complete three-record index using real
SEC XML: the original is replaced once, the unrelated owner remains, and a warm
repeat needs only the submissions request. Actual collector tests also reject
partial replacement declarations and missing amendment XML with blank totals.
These are process tests, not a live population or Finviz-accuracy claim. The
current complete-window source problem remains open. Document cache schema1
remains reusable; an explicit expected document type permits checked Form4/A
while default Form4 validation still rejects amendments. Full local validation
and the saved workflow result are recorded in AUTONOMOUS_PROGRESS_2026-10-09.md.
