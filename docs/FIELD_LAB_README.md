# Small field and source tester
Updated November 3, 2026

Start here for small comparisons. Main screener outputs and schedules are unchanged.

1. Settings: config/field_lab/digest_ten_template.json. Select providers and weekly fields. Model names, pacing and local caps are editable.
2. Fixed evidence: config/field_lab/inputs/finviz_20261030_ten.json. Ten tickers from the supplied Finviz file and saved screener run41422503234. Source and input hashes prevent silent changes.
3. Source capabilities and limits: docs/SCREENER_SOURCE_DIRECTORY.md. Account allowance can be unknown; local caps do not prove entitlement. Saved metadata is evidence supplied to the model, not a fresh publisher verification.
4. Results: outputs/field_tests/TEST_ID/results.csv, REPORT.md, summary.json, completion.json, provider_usage_PROVIDER.json and run_receipt.json. The actual run link appears in the receipt and GitHub summary.
5. Permanent decisions: docs/SCREENER_CHANGE_REGISTER_2026-11-02.md. The workflow appends test outcomes automatically. Factual quality and production integration stay pending until reviewed.

## Current digest comparison

ABG, AYI, BV, HLI, ITRI, JAKK, LCII, PSBD, SITC and TUSK. There are40 weekly cases,30 with saved evidence. Empty cases are recorded without model calls. Weak or routine news can correctly produce an omission. Citation/length checks do not establish factual accuracy.

NVIDIA and Groq use openai/gpt-oss-20b; Gemini uses gemini-3.1-flash-lite. Each provider gets identical evidence and up to one request per ticker containing its populated weeks. Local maximum12 HTTP attempts including retries,100000 conservative reserved tokens,14000 input characters per request and2048 output tokens. Groq spacing65 seconds, Gemini15 seconds and NVIDIA4 seconds are local guards. Quota headers can require longer waits. The tool never enables provider browsing or search.

## Start and resume

Local validation without provider calls:

    PYTHONPATH=src python -m screener.field_lab --config config/field_lab/digest_ten_template.json

A live comparison requires explicit authorization and a separately committed new request at outputs/field_test_requests/fieldlab_TIMESTAMP.json. The field lab workflow validates the request, reuses saved cases if the same workflow is retried, then runs the selected providers. Keep request JSON in its own commit after the code review. Do not create duplicate requests if launch confirmation is slow.

The script records per case outcomes immediately. A workflow retry restores committed prior cases and durable provider counters. A crash before remote publication may leave only local runner checkpoints; ambiguous calls must not be replayed automatically. Successful responses are cached and budget reservations survive retries within the saved ledger.

Provide the actual GitHub run URL after launch and stop GPT monitoring. Results and the change register save automatically. No schedules are enabled.

## Add fields or sources

Use one common config and result format. Digest windows are implemented first. Another field requires a concrete adapter with a saved input/value contract and units/period checks; unsupported fields are rejected before calls. Reuse existing production collectors for structured data. A new source needs an explicit adapter and spending guards. Changing a field label alone does not implement that field.

Use saved problem tickers and source responses. Compare overall performance and unique gaps filled by each fallback. Solutions become resolved candidates only after quality review. Completed means added to the actual screener with date, commit and production caller.

## Prepared comparison update: November 5, 2026

The disabled template selects NVIDIA, Groq, Gemini, Cerebras, Mistral, Summarize.Free, OpenRouter and a GitHub local extractive option. No provider request is made until an explicitly authorized live request is committed separately.

NVIDIA has a 120 second request timeout and up to 40 total HTTP attempts including status polling. Pending results with a valid request ID use at most three bounded polls; unknown outcomes are not replayed. Groq, Gemini, Cerebras, Mistral and OpenRouter each have at most 12 attempts, 1,024 output tokens per call and a 70,000 token conservative reservation per run. The reservation counts input UTF-8 bytes conservatively and is not a measurement of actual tokens or credits. The pinned ten ticker prompts require about 57,364 reserved units before retries. OpenRouter permits only model IDs ending in :free. Summarize.Free and the local GitHub option each have at most 30 requests and one attempt per URL. Summarize.Free stops after a quota or authorization error. Caches and provider budgets are scoped to the saved test output; they are not a shared daily or monthly account quota.

Cerebras, Mistral, Summarize.Free and OpenRouter require their respective API keys mapped by the workflow. Account tier and current balance remain unknown; verify the configured keys are on free plans. A local cap cannot prevent billing if a different provider account has paid billing enabled.

The local option attempts bounded article retrieval and removes navigation and other page markup, then selects short source sentences. A blocked, redirected, mismatched or unreadable page falls back to the saved source snippet or headline, with the method saved in the receipt. Summarize.Free receives an article URL; the chat model comparison uses the saved headlines and source snippets. These routes use different evidence depths, so report that difference and inspect source accuracy before comparing quality. Summaries and dates are not publisher verified by this code. Results, failures, usage and sample text are retained for review. Do not mark production fields completed based on this test.

## Isolated 100 ticker digest comparison

The disabled `config/field_lab/digest_100_template.json` pins all 100 symbols from source run `41422503234`. It retains all 400 ticker/weeks: 273 have saved news (397 records across 93 tickers). Six records dated on the end-of-day cutoff have no publication time; they retain their original dates and are explicitly flagged. The same stable order and saved evidence are used for all nine candidates. Rebuild with `PYTHONPATH=src python -m screener.field_lab_100 freeze`; validate without calls with `PYTHONPATH=src python -m screener.field_lab_100 check`.

The separate `field-lab-100.yml` workflow runs from one explicitly authorized new request under `outputs/field_test_requests_100/`. Each provider has its own calls, ledger, receipts and deadline. Groq and Gemini are capped at 100 HTTP attempts with at least 10/15 seconds between requests, NVIDIA/Cerebras/Mistral at 10 each, and Summarize.Free and OpenRouter at 20 each. NVIDIA polls count toward its cap. OpenRouter is limited to free models. GitHub and Sumy can each try up to 300 local publisher URLs within their deadlines. The workflow uses the configured free accounts and never repeats a live request. Chat providers stop on their first HTTP error; Summarize.Free skips URL-specific rejections and stops on account, quota, or server errors. Account limits can be lower than these local ceilings.

`REPORT.md`, `coverage.json`, `results.csv`, `uncertain_evidence.json`, and raw receipts separate attempted coverage, source failures, fallback type, missing evidence and format validity. The six chat providers receive saved headlines and available snippets. Summarize.Free receives an article URL; its text retrieval is unverified. GitHub and Sumy identify publisher text versus saved snippet or headline fallback. Output remains available for quality review even if it fails a format check. No production provider settings are changed.
