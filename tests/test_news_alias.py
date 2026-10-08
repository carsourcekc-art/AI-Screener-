"""Exercise actual issuer parsing with sourced titles and generic negative cases."""
import ast
import json
from pathlib import Path
import re

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def parser():
    tree = ast.parse((ROOT / 'collectors/smcolab_extended.py').read_text())
    body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
            and node.name in {'news_company_alias', 'parse_news_items'}]
    ns = {'pd': pd, 're': re,
          'normalize_timestamp': lambda value: pd.to_datetime(value, utc=True, errors='coerce')}
    exec(compile(ast.Module(body=body, type_ignores=[]), '<actual news parser>', 'exec'), ns)
    return ns['parse_news_items']


def item(title, url='https://issuer.example/release', published='2026-10-07T19:30:00Z'):
    return {'content': {'title': title, 'canonicalUrl': {'url': url}, 'pubDate': published}}


@pytest.mark.parametrize('company,title', [
    ('Example Holdings, I', 'Example Holdings announces results'),
    ('Example Holdings, In', 'Example Holdings announces results'),
    ('Example Holdings, Inc.', 'Example Holdings announces results'),
    ('Example Company (The)', 'The Example Company announces results'),
    ('The Example Company', 'Example Company announces results'),
    ('Example Corporation', 'Example announces results'),
])
def test_legal_suffix_and_article_positions(company, title):
    assert len(parser()([item(title)], 'ZZZZ', company)) == 1


def test_sourced_missing_issuer_titles_now_parse():
    sample = json.loads((ROOT / 'tests/fixtures/news_alias_sources_2026-10-08.json').read_text())
    for row in sample['headlines']:
        result = parser()([item(row['title'], row['source_url'], row['published_at'])],
                          row['ticker'], row['saved_company_name'])
        assert len(result) == 1
        assert result[0][1:] == (row['title'], row['source_url'])


@pytest.mark.parametrize('company,title', [
    ('Example Holdings, In', 'Example Other Holdings announces results'),
    ('Example Holdings, In', 'Examples Holdings announces results'),
    ('Example Holdings, In', 'Example Holdingsworth announces results'),
    ('Digital Turbine, Inc.', 'Similarweb announces results'),
    ('AI, Inc.', 'AI transforms global markets'),
])
def test_core_name_boundaries_and_peer_tickers_remain_strict(company, title):
    record = item(title)
    record['relatedTickers'] = ['ZZZZ']
    assert parser()([record], 'ZZZZ', company) == []


@pytest.mark.parametrize('published,url', [
    ('2026-10-07', 'https://issuer.example/release'),
    ('not a date', 'https://issuer.example/release'),
    ('2026-10-07T19:30:00Z', 'javascript:alert(1)'),
])
def test_issuer_name_fix_does_not_bypass_date_or_link_checks(published, url):
    assert parser()([item('Example Holdings announces results', url, published)],
                    'ZZZZ', 'Example Holdings, In') == []
