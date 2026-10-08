"""Share bases and ownership provenance; no ticker policies or provider requests."""
from __future__ import annotations

from datetime import date
import math

import pandas as pd


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def sec_outstanding_shares(companyfacts, asof):
    """Use dated instant shares, never an EPS weighted-average denominator."""
    cutoff = date.fromisoformat(str(asof)[:10])
    for namespace, tag in [('dei', 'EntityCommonStockSharesOutstanding'),
                           ('us-gaap', 'CommonStockSharesOutstanding')]:
        records = companyfacts.get('facts', {}).get(namespace, {}).get(tag, {}).get('units', {}).get('shares', [])
        usable = []
        for row in records:
            try:
                filed = date.fromisoformat(row['filed'])
                end = date.fromisoformat(row['end'])
            except (KeyError, ValueError, TypeError):
                continue
            value = number(row.get('val'))
            if (row.get('start') or value is None or value <= 0
                    or filed > cutoff or end > cutoff or end > filed
                    or (cutoff - end).days > 200):
                continue
            usable.append((end, filed, value))
        if usable:
            latest = max((end, filed) for end, filed, _ in usable)
            values = {value for end, filed, value in usable if (end, filed) == latest}
            if len(values) != 1:
                return {'value': None, 'status': 'CONFLICTING_INSTANT_SHARE_FACTS'}
            return {'value': values.pop(), 'status': 'OK', 'basis': namespace + ':' + tag,
                    'as_of': latest[0].isoformat(), 'filed': latest[1].isoformat()}
    return {'value': None, 'status': 'NO_CURRENT_INSTANT_SHARE_FACT'}


def sanitize_sec_share_cache(data):
    """Keep other cached facts; unidentified legacy share bases stay missing."""
    result = dict(data)
    if result.get('SEC Shares Outstanding Basis') not in {
            'dei:EntityCommonStockSharesOutstanding', 'us-gaap:CommonStockSharesOutstanding'}:
        result['SEC Shares Outstanding'] = float('nan')
        result['SEC Shares Outstanding Status'] = 'LEGACY_SHARE_BASIS_UNVERIFIED'
    return result


def insider_input_basis(ownership_percent, shares_outstanding):
    """A cached derived percentage must match both of its denominator inputs."""
    return [number(ownership_percent), number(shares_outstanding)]


def annotate_ownership_sources(frame, fundamental_cache, sec_cache):
    """Attribute only values matching their actual saved input; no new values."""
    for column in ['Insider Ownership Source', 'Insider Ownership Basis',
                   'Insider Ownership Retrieved At', 'Institutional Ownership Source',
                   'Institutional Ownership Basis', 'Institutional Ownership Retrieved At',
                   'Shares Outstanding Source', 'Shares Outstanding Basis',
                   'Shares Outstanding As Of', 'Shares Outstanding Filed',
                   'Shares Outstanding Retrieved At']:
        if column not in frame:
            frame[column] = pd.Series(None, index=frame.index, dtype=object)
    for index, row in frame.iterrows():
        ticker = row.get('Yahoo Ticker', row.get('Ticker'))
        record = fundamental_cache.get(ticker, {})
        data = record.get('data', {})
        for field, key in [('Insider Ownership', 'heldPercentInsiders'),
                           ('Institutional Ownership', 'heldPercentInstitutions'),
                           ('Shares Outstanding', 'sharesOutstanding')]:
            current = number(row.get(field))
            original = number(data.get(field))
            if current is None:
                frame.loc[index, field + ' Source'] = 'Missing'
                continue
            if original is not None and math.isclose(current, original, rel_tol=1e-9, abs_tol=1e-8):
                frame.loc[index, field + ' Source'] = 'Yahoo'
                frame.loc[index, field + ' Basis'] = (
                    'Yahoo ' + key + (' × 100; holder report date unavailable'
                                     if field != 'Shares Outstanding' else '; provider share basis')
                )
                frame.loc[index, field + ' Retrieved At'] = record.get('updated_at')
            elif field == 'Shares Outstanding':
                sec = sanitize_sec_share_cache(sec_cache.get(ticker, {}).get('data', {}))
                candidate = number(sec.get('SEC Shares Outstanding'))
                if candidate is not None and math.isclose(current, candidate, rel_tol=1e-9):
                    frame.loc[index, field + ' Source'] = 'SEC instant share fact'
                    frame.loc[index, field + ' Basis'] = sec.get('SEC Shares Outstanding Basis')
                    frame.loc[index, field + ' As Of'] = sec.get('SEC Shares Outstanding As Of')
                    frame.loc[index, field + ' Filed'] = sec.get('SEC Shares Outstanding Filed')
            if pd.isna(frame.loc[index, field + ' Source']):
                frame.loc[index, field + ' Source'] = 'Existing provider; basis unverified'
    return frame


def apply_current_share_basis(frame, client):
    """Pair the accepted TV float with its same-response listed-share base."""
    for column in ['Shares Outstanding Source', 'Shares Outstanding Basis',
                   'Shares Outstanding Retrieved At', 'Float % Source', 'Float % Basis']:
        if column not in frame:
            frame[column] = pd.Series(None, index=frame.index, dtype=object)
    for index, row in frame.iterrows():
        ticker = str(row.get('Ticker') or row.get('Yahoo Ticker') or '').upper().replace('-', '.')
        values = client.tv.get(ticker, {})
        total = number(values.get('total_shares_outstanding_current'))
        floated = number(values.get('float_shares_outstanding_current'))
        current_float = number(row.get('Shares Float'))
        reviewed = row.get('Shares Outstanding Source') == 'SEC reviewed share classes'
        matching_float = (current_float is not None and floated is not None
                          and abs(current_float - floated) <= max(1, abs(floated) * 1e-6))
        eligible = (not reviewed and str(row.get('Float Source', '')).startswith('TradingView')
                    and total is not None and total > 0 and floated is not None
                    and 0 <= floated <= total and matching_float)
        if eligible:
            existing = client.fields.get(ticker, {}).get('Shares Outstanding', {})
            if (existing.get('definition_version') == 'same_response_listed_outstanding_and_float_v1'
                    and number(existing.get('value')) == total
                    and row.get('Shares Outstanding Source') == 'TradingView listed shares'):
                record = existing
            else:
                record = client.replace(frame, index, ticker, 'Shares Outstanding', total,
                    {**client.tv_meta.get(ticker, {}), 'source': 'TradingView scanner',
                     'source_field': 'total_shares_outstanding_current', 'unit': 'shares',
                     'paired_float_shares': floated, 'share_scope': 'listed security'},
                    'same_response_listed_outstanding_and_float_v1')
            if record['used_candidate']:
                frame.loc[index, 'Shares Outstanding Source'] = 'TradingView listed shares'
                frame.loc[index, 'Shares Outstanding Basis'] = 'total_shares_outstanding_current; listed security'
                frame.loc[index, 'Shares Outstanding Retrieved At'] = client.tv_meta.get(ticker, {}).get('fetched_at')
                # Old SEC/provider dates must not be attributed to this new value.
                for column in ['Shares Outstanding As Of', 'Shares Outstanding Filed']:
                    if column in frame:
                        frame.loc[index, column] = None
        outstanding = number(frame.loc[index, 'Shares Outstanding']) if 'Shares Outstanding' in frame else None
        # Preserve a reviewed, explicitly recorded quarter-end float denominator.
        denominator = number(row.get('Float Denominator Shares')) if reviewed else outstanding
        if current_float is None or denominator is None:
            percent, status = float('nan'), 'Missing float or shares outstanding'
        elif current_float < 0 or denominator <= 0:
            percent, status = float('nan'), 'Invalid share count'
        elif current_float > denominator:
            percent, status = float('nan'), 'Conflict: float exceeds shares outstanding'
        else:
            percent, status = 100 * current_float / denominator, 'Valid'
        if not reviewed and 'Float %' not in client.fields.get(ticker, {}):
            client.replace(frame, index, ticker, 'Float %', percent,
                {'source': 'Calculated float / output shares', 'unit': 'percentage_points',
                 'float_source': row.get('Float Source'), 'numerator_shares': current_float,
                 'denominator_source': frame.loc[index, 'Shares Outstanding Source'],
                 'denominator_shares': denominator},
                'float_over_explicit_output_share_basis_v1', status=status)
        frame.loc[index, 'Float %'] = percent
        frame.loc[index, 'Float % Status'] = status
        frame.loc[index, 'Float Denominator Shares'] = denominator
        frame.loc[index, 'Float % Source'] = ('SEC reviewed share classes' if reviewed
                                              else frame.loc[index, 'Shares Outstanding Source'])
        frame.loc[index, 'Float % Basis'] = ('Float shares / recorded SEC quarter-end listed shares × 100'
                                            if reviewed else 'Float shares / output Shares Outstanding × 100')
    return frame
