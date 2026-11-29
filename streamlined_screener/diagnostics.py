"""Shared reporting of source failures, qualified fields and missing coverage."""

KEY_FIELDS = ('Price', 'Performance (4 Hours)', 'Trades', 'After-Hours Close',
              'After-Hours Change', 'After-Hours Volume', 'News Title')
FIELD_DEFINITIONS = {
    'Performance (4 Hours)': 'Percentage change between completed regular session prices four hours apart; Alpaca preferred, Yahoo fallback. Not a verified Finviz equivalent.',
    'Trades': 'Alpaca SIP daily bar trade count for the aligned completed session. Provider trade conditions may differ from Finviz.',
    'After-Hours Close': 'Last qualifying completed extended session bar close; no regular close substitution when extended trading is unverified.',
    'After-Hours Change': 'Percentage change from the regular session close to the reported extended session close.',
    'After-Hours Volume': 'Alpaca extended session five minute window sum with documented closing boundary treatment; not a verified Finviz equivalent.',
}


def present(value):
    return value is not None and not (isinstance(value, str) and value.strip().upper() in ('', 'NA', 'N/A', 'NULL', 'NONE', '-'))


def source_issues(status):
    """Retain all issue classes; collapse repeated identical source messages."""
    issues, seen = [], set()
    for key in ('collection_errors', 'market_report_errors', 'errors'):
        for entry in status.get(key, []) or []:
            if not isinstance(entry, dict):
                continue
            source = str(entry.get('source', 'Unknown'))
            reason = str(entry.get('reason', entry.get('error', 'Unavailable')))
            kind = entry.get('kind', 'SOURCE_ERROR')
            marker = (source, reason, kind)
            if marker not in seen:
                seen.add(marker)
                issues.append({'source': source, 'reason': reason, 'kind': kind})
    for source, reason in (status.get('source_stops') or {}).items():
        issues.append({'source': str(source), 'reason': 'Source stopped: ' + str(reason), 'kind': 'SOURCE_STOPPED'})
    for entry in status.get('rejected_symbols', []) or []:
        issues.append({'source': 'Alpaca', 'reason': 'Rejected symbol ' + str(entry.get('ticker', 'Unknown')) + ': ' + str(entry.get('reason', 'Unavailable')),
                       'kind': 'REJECTED_SYMBOL'})
    if status.get('budget_exhausted'):
        issues.append({'source': 'Run limit', 'reason': 'The runtime or request budget was exhausted.', 'kind': 'BUDGET_EXHAUSTED'})
    return issues


def coverage_notes(status):
    total = status.get('counts', {}).get('finviz', 0)
    coverage = status.get('field_coverage', {})
    if not total or not coverage:
        return []
    return [f'{field}: {coverage.get(field, 0)} of {total}' for field in KEY_FIELDS
            if coverage.get(field, 0) < total]


def issue_summary(status):
    state = str(status.get('status', 'UNKNOWN')).replace('_', ' ').title()
    issues = source_issues(status)
    sources = list(dict.fromkeys(item['source'] for item in issues))
    stopped = list((status.get('source_stops') or {}).keys())
    if stopped:
        details = 'Stopped sources: ' + ', '.join(stopped) + '.'
        other = [source for source in sources if source not in stopped]
        if other:
            details = details[:-1] + '; other reported issues: ' + ', '.join(other) + '.'
    elif sources:
        details = 'Issues reported by ' + ', '.join(sources) + '.'
    else:
        details = 'No source errors recorded.'
    missing = coverage_notes(status)
    if missing:
        coverage = 'Incomplete fields: ' + '; '.join(missing) + '.'
    else:
        coverage = 'Missing values, if any, are shown in the workbook coverage tab.'
    return state + '. ' + details + ' ' + coverage


def completion_status(has_rows, status, interrupted=False):
    if not has_rows:
        return 'FAILED'
    # RSS is optional enrichment. Its outage stays in the workbook and summary,
    # while completed stock collection still succeeds with explicitly reported gaps.
    required_stops = set(status.get('source_stops') or {}) - {'Yahoo News'}
    if interrupted or status.get('collection_errors') or status.get('budget_exhausted') or required_stops:
        return 'PARTIAL'
    return 'COMPLETE_WITH_GAPS'
