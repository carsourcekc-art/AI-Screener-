# Field test fieldlab-100-20261108T082242Z

Status: **FINISHED_WITH_ERRORS**  
Source run: `41422503234`  
Cutoff: `2026-10-30T23:59:59-04:00`  
Tickers: 100; fields: Digest 1w, Digest 2w, Digest 3w, Digest 4w

GitHub run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/42462680007

| Provider | Status | Terminal | Calls | Metered attempts | Tokens | Delivered | Failed | Format valid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| nvidia | FINISHED_WITH_ERRORS | 400/400 | 93 | 10 | 0 | 0 | 273 | 0 |
| groq | FINISHED_WITH_ERRORS | 400/400 | 93 | 14 | 16971 | 39 | 242 | 31 |
| gemini | FINISHED_WITH_ERRORS | 400/400 | 93 | 16 | 21458 | 45 | 236 | 37 |
| cerebras | FINISHED_WITH_ERRORS | 400/400 | 93 | 1 | 0 | 0 | 273 | 0 |
| mistral | FINISHED_WITH_ERRORS | 400/400 | 93 | 1 | 0 | 0 | 273 | 0 |
| summarize | FINISHED_WITH_ERRORS | 400/400 | 93 | 20 | 0 | 273 | 262 | 11 |
| openrouter | FINISHED_WITH_ERRORS | 400/400 | 93 | 50 | 162258 | 126 | 158 | 115 |
| github | FINISHED_WITH_ERRORS | 400/400 | 93 | 273 | 0 | 273 | 9 | 264 |
| sumy | FINISHED_WITH_ERRORS | 400/400 | 93 | 273 | 0 | 273 | 9 | 264 |

groq blocked: `HTTP_400`; cooldown until `0.0`.
gemini blocked: `HTTP_503`; cooldown until `1794126455.1666503`.
cerebras blocked: `HTTP_401`; cooldown until `0.0`.
mistral blocked: `HTTP_400`; cooldown until `0.0`.


Source metadata verification: PENDING publisher recheck. Factual support review: PENDING.
Format checks cover citation structure and the 600-character limit only; they do not certify facts.

Files: [results.csv](results.csv), [summary.json](summary.json), [completion.json](completion.json).

Saved evidence: 93/100 tickers; 273/400 ticker/weeks; 397 records. 6 cutoff-day records were kept with their saved dates and explicitly marked as lacking a publication time; see uncertain_evidence.json.

| Provider | Metered attempts / cap | Chat tickers attempted | Publisher HTTP hops | Publisher text | URL summary | Saved snippet | Headline only |
|---|---:|---:|---:|---:|---:|---:|---:|
| nvidia | 10 / 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| groq | 14 / 100 | 14 | 0 | 0 | 0 | 0 | 0 |
| gemini | 16 / 100 | 16 | 0 | 0 | 0 | 0 | 0 |
| cerebras | 1 / 10 | 1 | 0 | 0 | 0 | 0 | 0 |
| mistral | 1 / 10 | 1 | 0 | 0 | 0 | 0 | 0 |
| summarize | 20 / 20 | 0 | 0 | 0 | 11 | 0 | 0 |
| openrouter | 50 / 50 | 50 | 0 | 0 | 0 | 0 | 0 |
| github | 273 / 300 | 0 | 412 | 137 | 0 | 72 | 55 |
| sumy | 273 / 300 | 0 | 412 | 135 | 0 | 74 | 55 |

Chat providers received identical saved headlines and available snippets. Summarize.Free received URLs only; its article access could not be verified. GitHub and Sumy tried publisher text first and recorded snippet or headline fallbacks separately. The last four columns count format-valid results by input type; that check does not establish factual support. Metered attempts are provider HTTP calls or local article URL attempts, whose redirect hops are counted separately. See coverage.json for quota, credential, URL and format outcomes.
