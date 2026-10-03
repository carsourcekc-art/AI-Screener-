import ast
import json
import pickle
from pathlib import Path
import numpy as np
import pandas as pd


def test_actual_price_cache_roundtrip(tmp_path):
    source = Path('collectors/smcolab_extended.py').read_text()
    tree = ast.parse(source)
    names = {'normalize_price_frame', 'save_price_history_cache', 'load_price_history_cache', 'load_pickle_file', 'save_pickle_file'}
    definitions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    env = {'pd': pd, 'np': np, 'json': json, 'pickle': pickle, '_BootstrapPath': Path,
           'PRICE_CACHE_KEEP_ROWS': 320, 'TARGET_DATE_STR': '2026-10-02',
           'utc_now_iso': lambda: '2026-10-03T20:00:00Z'}
    for key, filename in [('PRICE_CACHE_FILE','prices.pkl.gz'), ('PRICE_SOURCE_FILE','sources.pkl'), ('PRICE_META_FILE','meta.json')]:
        env[key] = tmp_path / filename
    exec(compile(ast.Module(body=definitions, type_ignores=[]), '<actual collector cache>', 'exec'), env)
    dates = pd.date_range('2025-01-01', periods=325)
    frames = {symbol: pd.DataFrame({'Open': np.arange(325)+1., 'High': np.arange(325)+2., 'Low': np.arange(325)+.5, 'Close': np.arange(325)+1.5, 'Volume': np.arange(325)+100}, index=dates) for symbol in ['WTTR','CRCT','LFCR']}
    sources = dict.fromkeys(frames, 'Yahoo Cache + Update')
    env['save_price_history_cache'](frames, sources)
    loaded, loaded_sources, asof = env['load_price_history_cache']()
    assert loaded_sources == sources
    assert asof == pd.Timestamp('2026-10-02')
    for symbol, frame in frames.items():
        pd.testing.assert_frame_equal(loaded[symbol], frame.tail(320), check_names=False, check_freq=False)
