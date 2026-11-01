"""Isolate a fresh source test without resetting shared provider limits."""
from pathlib import Path
import re


def source_cache_paths(root, run_id, fresh=False):
    if not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}', run_id):
        raise ValueError('Invalid run ID for source cache')
    root = Path(root)
    cache = root / '.cache/research_run' / run_id / 'fresh_sources' if fresh else root / '.cache/compact'
    news = cache / 'rolling_news_v1.json' if fresh else root / 'state/rolling_news_v1.json'
    usage = root / 'state/news_api_usage.json'
    return cache, news, usage


def fresh_source_option(value):
    if value is None:
        return False
    if str(value).lower() not in {'0', '1', 'true', 'false'}:
        raise ValueError('Fresh sources must be true or false')
    return str(value).lower() in {'1', 'true'}
