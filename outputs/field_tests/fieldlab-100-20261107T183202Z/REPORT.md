# Field test fieldlab-100-20261107T183202Z

Status: **FINISHED_WITH_ERRORS**  
Source run: `41422503234`  
Cutoff: `2026-10-30T23:59:59-04:00`  
Tickers: 100; fields: Digest 1w, Digest 2w, Digest 3w, Digest 4w

GitHub run: https://github.com/carsourcekc-art/AI-Screener-/actions/runs/42401761028

| Provider | Status | Terminal | Calls | Metered attempts | Tokens | Delivered | Failed | Format valid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| nvidia | FINISHED_WITH_ERRORS | 400/400 | 93 | 10 | 4976 | 11 | 267 | 6 |
| groq | FINISHED_WITH_ERRORS | 400/400 | 93 | 21 | 24631 | 56 | 226 | 47 |
| gemini | FINISHED_WITH_ERRORS | 400/400 | 93 | 89 | 111450 | 256 | 25 | 248 |
| cerebras | FINISHED_WITH_ERRORS | 400/400 | 93 | 1 | 0 | 0 | 273 | 0 |
| mistral | FINISHED_WITH_ERRORS | 400/400 | 93 | 1 | 0 | 0 | 273 | 0 |
| summarize | FINISHED_WITH_ERRORS | 400/400 | 93 | 20 | 0 | 273 | 262 | 11 |
| openrouter | FINISHED_WITH_ERRORS | 400/400 | 93 | 20 | 55572 | 11 | 262 | 11 |
| github | FINISHED_WITH_ERRORS | 400/400 | 93 | 273 | 0 | 273 | 14 | 259 |
| sumy | FINISHED_WITH_ERRORS | 400/400 | 93 | 273 | 0 | 273 | 15 | 258 |

groq blocked: `HTTP_400`; cooldown until `0.0`.
gemini blocked: `HTTP_503`; cooldown until `1794077686.4717472`.
cerebras blocked: `HTTP_401`; cooldown until `0.0`.
mistral blocked: `UNKNOWN_429_STOPPED`; cooldown until `0.0`.


Source metadata verification: PENDING publisher recheck. Factual support review: PENDING.
Format checks cover citation structure and the 600-character limit only; they do not certify facts.

Files: [results.csv](results.csv), [summary.json](summary.json), [completion.json](completion.json).

Saved evidence: 93/100 tickers; 273/400 ticker/weeks; 397 records. 6 cutoff-day records were kept with their saved dates and explicitly marked as lacking a publication time; see uncertain_evidence.json.

| Provider | Metered attempts / cap | Chat tickers attempted | Publisher HTTP hops | Publisher text | URL summary | Saved snippet | Headline only |
|---|---:|---:|---:|---:|---:|---:|---:|
| nvidia | 10 / 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| groq | 21 / 100 | 21 | 0 | 0 | 0 | 0 | 0 |
| gemini | 89 / 100 | 89 | 0 | 0 | 0 | 0 | 0 |
| cerebras | 1 / 10 | 1 | 0 | 0 | 0 | 0 | 0 |
| mistral | 1 / 10 | 1 | 0 | 0 | 0 | 0 | 0 |
| summarize | 20 / 20 | 0 | 0 | 0 | 11 | 0 | 0 |
| openrouter | 20 / 20 | 20 | 0 | 0 | 0 | 0 | 0 |
| github | 273 / 300 | 0 | 412 | 61 | 0 | 143 | 55 |
| sumy | 273 / 300 | 0 | 412 | 0 | 0 | 179 | 79 |

Chat providers received identical saved headlines and available snippets. Summarize.Free received URLs only; its article access could not be verified. GitHub and Sumy tried publisher text first and recorded snippet or headline fallbacks separately. The last four columns count format-valid results by input type; that check does not establish factual support. Metered attempts are provider HTTP calls or local article URL attempts, whose redirect hops are counted separately. See coverage.json for quota, credential, URL and format outcomes.
