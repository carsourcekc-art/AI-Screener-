# Saved screener API comparison results

Source run 41175802767, saved 25 ticker file. Twenty two tickers had supplied news and three had no usable news. No ticker collection was repeated. All models received exactly the same saved evidence and prompt, in batches of five, with a 300 character limit. Every comparison output is separate from the original data.

| Provider and model | Digests returned | Successful digest calls | Average HTTP response seconds |
| --- | ---: | ---: | ---: |
| Groq GPT OSS 120B | 15 of 22 | 5 of 5 | 0.908 |
| NVIDIA GPT OSS 20B | 15 of 22 | 5 of 5 | 6.428 |
| Gemini 3.1 Flash Lite | 19 of 22 | 5 of 5 | 1.059 |

These are returned summaries passing length and exact evidence reference checks, not a count of independently verified facts. Speed is per batch HTTP time and excludes deliberate quota pacing. Models differ, so this is a comparison of the tested configurations, not a universal ranking of the companies.

## Digest quality review

Groq was concise and omitted more low value ratings and technical commentary. Gemini returned more summaries, including several analyst ratings and generic outlook items. NVIDIA worked with the corrected model, but included unrelated crypto headlines for QMCO and had some attribution or timing issues. All had access to the same flawed inputs. Flags for specific outputs appear in the CSV.

The evidence builder can incorrectly substitute a weekly summary when a current article summary is missing. Confirmed cases: ABG cites a current analyst headline while its supplied summary describes an older Kia dealership sale; HTB director appointment evidence contains an older earnings summary; HLF earnings preview evidence contains an older share repurchase summary. These are screener input defects, not proof that a model invented those facts. QMCO also has unrelated quantum and cryptocurrency news in its saved input. NVIDIA included this unrelated topic; Groq and Gemini omitted it.

The LGN source distinguishes a release before market open from a 10 am conference call. Some generated text improperly places the call before the open. These examples need correction before generated summaries are treated as reliable screener data.

## Groq web search

Fourteen companies with 32 missing fields were assigned in five groups. Four groups received attempted requests; the last group remained pending when the time budget ended. Eight HTTP attempts produced four server errors, one output parsing error, one empty final answer despite HTTP success, and two daily token limit errors. Zero completed field answers were available, so zero new fields were verified or imported.

The HTTP success with empty final text performed 31 internal tool calls and reported 352162 total tokens, including 138752 cached input tokens. Subsequent errors explicitly reported a daily limit of 200000 tokens. Actual observed account headers also reported 1000 requests per day and 8000 tokens per minute. A limit of 30 requests per minute is not the only restriction. Server side browser research can read a large amount of text inside a single API request; a prompt alone did not enforce the intended source budget.

## Corrections during this comparison

The initial NVIDIA model meta/llama-3.3-70b-instruct was retired and returned HTTP 410 in five calls. This was a model selection error. Only the NVIDIA portion was repeated, using the currently available free openai/gpt-oss-20b model. It then completed all five digest calls. Both original and corrected receipts remain saved. Groq and Gemini were not called again for this correction.

The initial format checker counted only 7 Gemini digests because it rejected valid grouped references such as [ACRS-2, ACRS-3]. Offline regrading accepted the exact individual IDs and recovered all 19 returned digests. No new Gemini calls were needed. The comparison checker has been corrected. The main screener checker still requires the same correction.

Gemini returned no service errors in this test. Smaller batches and different service conditions coincided with success; this test does not prove the earlier 503 errors were caused by batch size.

## Suggested next changes

1. Keep each article summary tied to its own exact URL and publication date. Never borrow a weekly summary to fill a different current story.
2. Tighten company association for news before sending it to any model.
3. Correct grouped evidence reference handling in the production screener.
4. Use active model selection and a short provider check before larger jobs.
5. Keep digest writing separate from web research. Restrict search to small individual company tasks, stop immediately on daily quota exhaustion, and investigate empty or failed tool replies before allowing broad research.
6. Compare the cleaned summaries again before choosing a permanent provider order. Groq and NVIDIA are working digest options; Gemini remains useful rather than being ruled out by the earlier failed run.

No automatic schedule was enabled. The saved source CSV remains unchanged.

Original comparison: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41188203213

NVIDIA corrected comparison: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/41189426371

Original raw outputs: outputs/ai_comparisons/compare3-20261031T091551Z

Corrected NVIDIA raw outputs: outputs/ai_comparisons/compare3-20261031T093658Z
