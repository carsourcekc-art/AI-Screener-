"""Explicitly authorized comparison over an immutable saved source run."""
import concurrent.futures
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import time
from datetime import datetime, timezone

import requests

ROOT = Path(__file__).resolve().parents[1]
REQUEST = json.loads((ROOT / os.environ['COMPARISON_REQUEST']).read_text())
SOURCE = ROOT / REQUEST['source_directory']
OUT = ROOT / 'outputs/ai_comparisons' / REQUEST['request_id']
OUT.mkdir(parents=True, exist_ok=True)


def save(name, obj):
    path = OUT / name
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2))
    temp.replace(path)


def read_verified(name):
    data = (SOURCE / name).read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    assert actual == REQUEST['hashes'][name], (name, actual)
    return data


def parse_json(text):
    text = text.strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
    return json.loads(text)


class Provider:
    def __init__(self, name, model, key, url, spacing=0):
        self.name, self.model, self.key, self.url = name, model, key, url
        self.spacing, self.last = spacing, 0
        self.receipts = []
        self.deadline = time.monotonic() + min(650, int(REQUEST.get('provider_budget_seconds', 650)))

    def call(self, prompt, label, search=False):
        if not self.key:
            return {'status': 'KEY_MISSING', 'text': ''}
        final = {'status': 'TIME_BUDGET_EXHAUSTED', 'text': ''}
        for attempt in range(2):
            delay = max(0, self.spacing - (time.monotonic() - self.last))
            if time.monotonic() + delay + 65 > self.deadline:
                break
            time.sleep(delay)
            self.last = time.monotonic()
            start = self.last
            rec = {'provider': self.name, 'model': self.model, 'task': label,
                   'attempt': attempt + 1, 'started_utc': datetime.now(timezone.utc).isoformat()}
            try:
                if self.name == 'gemini':
                    payload = {'contents': [{'parts': [{'text': prompt}]}],
                               'generationConfig': {'responseMimeType': 'application/json', 'maxOutputTokens': 2048, 'temperature': 0.2}}
                    headers = {'x-goog-api-key': self.key}
                else:
                    payload = {'model': self.model, 'messages': [{'role': 'user', 'content': prompt}],
                               'temperature': 0.2, 'stream': False,
                               'max_completion_tokens' if self.name == 'groq' else 'max_tokens': 4096 if search else 2048}
                    if self.name == 'groq':
                        payload['reasoning_effort'] = 'medium' if search else 'low'
                        if search:
                            payload['tools'] = [{'type': 'browser_search'}]
                            payload['tool_choice'] = 'required'
                        else:
                            payload['response_format'] = {'type': 'json_object'}
                    else:
                        payload['response_format'] = {'type': 'json_object'}
                        if self.model == 'openai/gpt-oss-20b':
                            payload['reasoning_effort'] = 'low'
                    headers = {'Authorization': 'Bearer ' + self.key}
                response = requests.post(self.url, headers=headers, json=payload, timeout=(8, 55))
                rec['http_status'] = response.status_code
                rec['rate_limits'] = {k: v for k, v in response.headers.items()
                                      if k.lower().startswith('x-ratelimit') or k.lower() == 'retry-after'}
                if response.ok:
                    raw = response.json()
                    if self.name == 'gemini':
                        parts = raw.get('candidates', [{}])[0].get('content', {}).get('parts', [])
                        answer = '\n'.join(p.get('text', '') for p in parts if not p.get('thought'))
                        usage = raw.get('usageMetadata', {})
                        rec['finish_reason'] = raw.get('candidates', [{}])[0].get('finishReason')
                    else:
                        choice = raw.get('choices', [{}])[0]
                        answer = choice.get('message', {}).get('content') or ''
                        usage = raw.get('usage', {})
                        rec['finish_reason'] = choice.get('finish_reason')
                        rec['executed_tools'] = choice.get('message', {}).get('executed_tools', [])
                    rec.update(status='OK', text=answer, usage=usage)
                else:
                    # Only the response body is retained; credentials and request headers never are.
                    error = response.text[:4000]
                    for secret in [self.key]:
                        error = error.replace(secret, '[REDACTED]')
                    rec.update(status='HTTP_' + str(response.status_code), text='', error=error)
            except Exception as exc:
                rec.update(status=type(exc).__name__, text='', error=str(exc).replace(self.key, '[REDACTED]')[:1000])
            rec['seconds'] = round(time.monotonic() - start, 3)
            self.receipts.append(rec)
            save(self.name + '_receipts.json', self.receipts)
            final = rec
            if rec['status'] == 'OK':
                break
            if rec.get('http_status') not in (429, 500, 502, 503, 504) and rec['status'] not in ('ReadTimeout', 'ConnectTimeout'):
                break
            if attempt == 0:
                try:
                    wait = min(60, max(8, float(rec.get('rate_limits', {}).get('retry-after', 8))))
                except ValueError:
                    wait = 8
                time.sleep(wait)
        return final


DIGEST_PROMPT = '''Use only the dated company headlines and source summaries supplied below. No web search or outside knowledge. Write one concise factual Daily Digest per ticker with a concrete useful company development. Prioritize earnings, guidance, financing, products, contracts, clinical, regulatory and management news. Omit generic price chatter and routine holdings. Do not invent facts or claim to have read the linked articles. Maximum 300 characters per digest INCLUDING evidence references. Every digest must cite one or more exact supplied evidence IDs in brackets, such as [ABC-1]. Omit the ticker when the evidence has no useful company development. Return JSON only: {"digests":[{"ticker":"ABC","digest":"Development [ABC-1]"}]}. Evidence follows:\n'''


def benchmark(provider, evidence, research_rows):
    start = time.monotonic()
    rows = []
    items = list(evidence.items())
    for batchno, offset in enumerate(range(0, len(items), 5), 1):
        batch = dict(items[offset:offset + 5])
        rec = provider.call(DIGEST_PROMPT + json.dumps(batch, ensure_ascii=False), 'digest_' + str(batchno))
        parsed, invalid = {}, {}
        if rec['status'] == 'OK':
            try:
                for entry in parse_json(rec['text']).get('digests', []):
                    ticker, digest = str(entry.get('ticker', '')), str(entry.get('digest', '')).strip()
                    if ticker not in batch:
                        continue
                    # Multiple original IDs in one bracket are valid references too.
                    refs = {ref.strip() for group in re.findall(r'\[([^\[\]]+)\]', digest)
                            for ref in re.split(r'[,;]', group) if ref.strip()}
                    allowed = {r['evidence_id'] for r in batch[ticker]}
                    if digest and len(digest) <= 300 and refs and refs.issubset(allowed):
                        parsed[ticker] = digest
                    else:
                        invalid[ticker] = digest
            except (ValueError, TypeError, AttributeError):
                rec = dict(rec, status='INVALID_JSON')
        for ticker in batch:
            rows.append({'provider': provider.name, 'model': provider.model, 'ticker': ticker,
                         'status': 'VALID_FORMAT_AND_REFERENCES' if ticker in parsed else
                                   'INVALID_DIGEST' if ticker in invalid else
                                   'OMITTED_BY_MODEL' if rec['status'] == 'OK' else rec['status'],
                         'digest': parsed.get(ticker, ''), 'rejected_text': invalid.get(ticker, '')})
        save(provider.name + '_digests.json', rows)
    search_results = []
    if provider.name == 'groq':
        for offset in range(0, len(research_rows), 3):
            batch = research_rows[offset:offset + 3]
            prompt = ('Search the web for ONLY the requested missing fields for these companies. Cover multiple missing fields per company search. '
                      'Use at most 3 sources per company with up to 2 backup sources. Use only information available by ' + REQUEST['cutoff'] + '. '
                      'For news use original dated company associated articles, ages 0 to 7 days for News Title, 8 to 14 for News 2w, 15 to 21 for News 3w, 22 to 28 for News 4w as of the cutoff New York calendar date. '
                      'Read at most the first 300 words of each news article. Include its direct URL, title and original date. '
                      'Financial fields require exact definitions and matching reporting periods. Revenue Surprise % requires actual versus consensus revenue for the same period and currency, (actual minus consensus)/absolute(consensus)*100. '
                      'Do not substitute estimates for exact ownership changes or calculate facts from incomplete inputs. Return no result when unavailable. '
                      'Return JSON text with results array entries containing ticker, field, value, source_url, published_date, reporting_period, supporting_excerpt. '
                      'Include a separate no_result array listing unresolved ticker/field pairs. These are unverified research candidates for review, not final data. Assignments: ' + json.dumps(batch))
            rec = provider.call(prompt, 'search_' + str(offset // 3 + 1), search=True)
            search_results.append({'assignments': batch, 'response': rec})
            save('groq_research_candidates.json', search_results)
    summary = {'provider': provider.name, 'model': provider.model,
               'eligible_tickers': len(evidence), 'digests_with_valid_format_and_refs': sum(bool(r['digest']) for r in rows),
               'status_counts': {s: sum(r['status'] == s for r in rows) for s in sorted({r['status'] for r in rows})},
               'requests': len(provider.receipts), 'http_successes': sum(r.get('http_status') == 200 for r in provider.receipts),
               'seconds': round(time.monotonic() - start, 2),
               'search_company_assignments': len(research_rows) if provider.name == 'groq' else 0,
               'quality_note': 'Reference and format validation is automatic. Factual support and usefulness require review; omitted news is not automatically an error.'}
    save(provider.name + '_summary.json', summary)
    return summary, rows


def main():
    assert REQUEST['enabled'] is True and REQUEST['authorization'] == 'compare_saved_data'
    assert REQUEST['source_run_id'] == '41175802767'
    frame = list(csv.DictReader(io.StringIO(read_verified('extended.csv').decode('utf-8-sig'))))
    read_verified('screener.csv')
    queue = json.loads(read_verified('chatgpt_work_queue.json'))
    evidence = {}
    for row in frame:
        records = json.loads(row.get('News Evidence JSON') or '[]')
        if records:
            evidence[row['Ticker']] = records
    save('input_manifest.json', {**REQUEST, 'rows': len(frame), 'eligible': len(evidence),
                               'no_usable_news': [r['Ticker'] for r in frame if r['Ticker'] not in evidence],
                               'workflow_run_id': os.getenv('GITHUB_RUN_ID'),
                               'started_utc': datetime.now(timezone.utc).isoformat(), 'source_recollected': False})
    save('shared_digest_evidence.json', evidence)
    providers = [Provider('groq', 'openai/gpt-oss-120b', os.getenv('GROQ_API_KEY'), 'https://api.groq.com/openai/v1/chat/completions', 40),
                 Provider('nvidia', 'openai/gpt-oss-20b', os.getenv('NVIDIA_API_KEY'), 'https://integrate.api.nvidia.com/v1/chat/completions', 2),
                 Provider('gemini', 'gemini-3.1-flash-lite', os.getenv('GEMINI_API_KEY'), 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent', 7)]
    selected = REQUEST.get('providers', ['groq', 'nvidia', 'gemini'])
    assert selected and len(selected) == len(set(selected)) and set(selected) <= {'groq', 'nvidia', 'gemini'}
    providers = [provider for provider in providers if provider.name in selected]
    results, allrows = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(benchmark, p, evidence, queue['rows']): p.name for p in providers}
        for future in concurrent.futures.as_completed(futures):
            try:
                summary, rows = future.result()
                results.append(summary)
                allrows.extend(rows)
            except Exception as exc:
                results.append({'provider': futures[future], 'status': 'BENCHMARK_ERROR', 'error_type': type(exc).__name__})
            save('summary.json', results)
    with (OUT / 'digest_comparison.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['provider', 'model', 'ticker', 'status', 'digest', 'rejected_text'])
        w.writeheader()
        w.writerows(allrows)
    save('completion.json', {'complete': True, 'finished_utc': datetime.now(timezone.utc).isoformat(),
                            'source_recollected': False, 'provider_summaries': results})
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
