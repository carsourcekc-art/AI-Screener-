For each ticker, use only its verified, supplied News Records and saved cutoff.
Return JSON with symbol, digest, article URLs, publication timestamps, evidence
IDs and status. Summarize the company's actual developments in 1–2 short
sentences. Do not predict returns or turn industry news into company news.

Gemini and the reviewed ChatGPT digest fallback summarize supplied evidence;
neither step searches for new stories. The separate research worker first does
individual broad company searches, a distinct dated source check when no item
appears, original-source verification and saved evidence. An empty record means
no eligible item was supplied, not that the company had no news.

For the current contract, the daily digest uses verified recent 0–7 calendar-day
headlines. Keep 8–14, 15–21 and 22–28 day history in its separate weekly CSV
buckets. Existing saved four-day contracts keep their original lookback. Never
use material published after the run's cutoff. If only a headline is available,
paraphrase only that headline and flag HEADLINE_ONLY; do not infer revenue, deal
size, regulatory approval or financial impact. If date only is available on
the cutoff day, exclude it until its publication time is verified.
