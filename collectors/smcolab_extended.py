# FINVIZ-STYLE FREE MULTI-SOURCE SAME-DAY SCREENER — EXTENDED
# Copy and paste this entire file into ONE Google Colab cell, then run it.
# Compatible with current Colab runtimes; no forced package downgrade/restart.
#
# No account, API key, date entry, existing CSV, or manual filter changes are required.
#
# Output examples:
#   July 23 -> 723smcolab.csv
#   July 1  -> 701smcolab.csv
#
# Weekend/holiday behavior:
#   Uses the latest fully completed NYSE session.
#   Saturday, Sunday, holidays, and pre-close runs use the prior completed session.
#
# Core filters:
#   NASDAQ or NYSE
#   U.S. issuer/listing checks
#   Market cap: $100 million to $10 billion
#   Average volume: over 100,000
#   Float: 7.5 million to 140 million when a real float value is available
#   Price: over $2
#   Relative volume: 0.70 or higher
#   Monthly performance: positive
#   Weekly performance: above -5%
#
# Free sources requiring no registration:
#   Nasdaq Trader: official exchange/security universe
#   Yahoo/yfinance: primary prices, technicals, fundamentals, estimates, and news
#   Stooq: backup daily OHLCV for Yahoo failures
#   SEC EDGAR: fallback identity/shares data and foreign-issuer checks
#
# Google Drive cache:
#   Daily price history is updated instead of redownloaded in full.
#   Fundamentals are cached for 7 days.
#   SEC identity data is cached for 30 days.
#   News is cached only for the same market session.
#
# Final output:
#   One downloaded CSV only: MDDsmcolab.csv
#
# No Finviz scraping is used.

# Colab bootstrap.
# Do NOT downgrade Colab's built-in NumPy, pandas, or requests versions.
# Older versions of this screener used a repair/restart loop that is no
# longer appropriate for current Colab runtimes.
import os
import sys
import subprocess
import importlib.util
from pathlib import Path as _BootstrapPath

_required_packages = {
    "yfinance": "yfinance",
    "pandas_market_calendars": "pandas_market_calendars",
}

_missing_packages = [
    pip_name
    for module_name, pip_name in _required_packages.items()
    if importlib.util.find_spec(module_name) is None
]

if _missing_packages:
    print("Installing missing market-data packages...")
    subprocess.check_call([
        sys.executable,
        "-m",
        "pip",
        "install",
        "-q",
        *_missing_packages,
    ])

import os
import re
import time
import math
import json
import pickle
import shutil
import logging
import warnings
from datetime import datetime, time as dtime
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import StringIO
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import yfinance as yf
import pandas_market_calendars as mcal
from tqdm.auto import tqdm as _tqdm
from yfinance import EquityQuery

# Hide large progress bars to reduce phone/browser memory use.
def tqdm(iterable=None, *args, **kwargs):
    kwargs.setdefault("disable", True)
    bar = _tqdm(iterable, *args, **kwargs)
    if iterable is None:
        return bar
    def monitored():
        last = time.monotonic()
        for count, item in enumerate(bar, 1):
            yield item
            if time.monotonic() - last >= 60:
                print(f"Collection progress: {kwargs.get('desc', 'stage')}: {count} completed", flush=True)
                last = time.monotonic()
    return monitored()

warnings.filterwarnings("ignore")
# Keep provider warnings visible: empty price downloads must be diagnosable.
logging.getLogger("yfinance").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)
pd.set_option("display.max_columns", 150)


# ============================================================
# LOCKED SCREENER SETTINGS FROM THE FINVIZ LINK
# ============================================================

MIN_PRICE = 2.00
MIN_MARKET_CAP = 100_000_000
MAX_MARKET_CAP = 10_000_000_000
MIN_AVG_VOLUME = 100_000
MIN_FLOAT = 7_500_000
MAX_FLOAT = 140_000_000
MIN_RELATIVE_VOLUME = 0.70

MIN_MONTH_PERFORMANCE = 0.00
MIN_WEEK_PERFORMANCE = -5.00

# Repository runs use one effective settings file. Standalone Colab copies
# retain the original defaults when the repository modules are unavailable.
COMPACT_MODE = os.environ.get("SCREENER_COLLECTION_MODE") == "compact"
RESEARCH_MODE = os.environ.get("SCREENER_RESEARCH_MODE") == "1"
RESEARCH_NEWS_SECONDS = int(os.environ.get("SCREENER_RESEARCH_NEWS_SECONDS", "2700")) if RESEARCH_MODE else 420
RESEARCH_NEWS_REQUESTS = int(os.environ.get("SCREENER_RESEARCH_NEWS_REQUESTS", "3000")) if RESEARCH_MODE else 1200

def _research_checkpoint(frame):
    if globals().get("RESEARCH_MODE", False):
        from screener.research import save_checkpoint
        client = globals().get("_YAHOO_CLIENT")
        frame = frame.copy()
        if "Yahoo Ticker" in frame:
            for label, name in (("Fundamental", "fundamental_cache"), ("News", "news_cache"), ("SEC", "sec_cache")):
                records = globals().get(name)
                if isinstance(records, dict):
                    frame[f"{label} Cache Updated At UTC"] = frame["Yahoo Ticker"].map(
                        lambda symbol: records.get(symbol, {}).get("updated_at"))
        save_checkpoint(os.environ["SCREENER_RESEARCH_CHECKPOINT"], frame,
                        request_report=client.gate.report() if client else None,
                        cutoff=globals().get("SOURCE_SNAPSHOT_CUTOFF"))
        print(f"Research checkpoint: {len(frame)} useful records saved", flush=True)

COLLECTION_SETTINGS = None
ARCHIVE_CAPTURE = False
try:
    if "__file__" in globals():
        _repository_root = _BootstrapPath(__file__).resolve().parents[1]
        sys.path.insert(0, str(_repository_root))
        sys.path.insert(0, str(_repository_root / "src"))
        from screener.profiles import load_settings, evaluate_filters, float_mask, cache_identity, fingerprint
        from screener.archive import begin_capture, complete_capture
        _settings_path = os.environ.get("SCREENER_SETTINGS_FILE", str(_repository_root / "config/system.json"))
        COLLECTION_SETTINGS = load_settings(_settings_path)
        CURRENT_PROFILE = COLLECTION_SETTINGS["profiles"]["current"]
        EXPANDED_PROFILE = COLLECTION_SETTINGS["profiles"]["expanded"]
        MIN_PRICE = CURRENT_PROFILE["min_price"]
        MIN_MARKET_CAP = CURRENT_PROFILE["min_market_cap"]
        MAX_MARKET_CAP = CURRENT_PROFILE["max_market_cap"]
        MIN_AVG_VOLUME = CURRENT_PROFILE["min_average_volume"]
        MIN_FLOAT = CURRENT_PROFILE["min_float"]
        MAX_FLOAT = CURRENT_PROFILE["max_float"]
        MIN_RELATIVE_VOLUME = CURRENT_PROFILE["min_relative_volume"]
        MIN_MONTH_PERFORMANCE = CURRENT_PROFILE["min_month_performance_pct"]
        MIN_WEEK_PERFORMANCE = CURRENT_PROFILE["min_week_performance_pct"]
        ARCHIVE_CAPTURE = True
        if globals().get("COMPACT_MODE", False) and not globals().get("RESEARCH_MODE", False) and CURRENT_PROFILE["allow_missing_float"]:
            raise ValueError("Compact mode requires known float")
except ImportError:
    print("Repository profile/archive modules unavailable; using standalone defaults.")

if os.environ.get("SCREENER_VERIFY_SOURCE_WIRING") == "1":
    from collectors.keyless_fields import enrich_keyless_news
    from collectors.insider_catchup import run_insider_catchup
    from screener.source_runtime import BoundedHttpClient
    from screener.collection_supervisor import run_supervised
    print("Verified source connections from the collector working directory", flush=True)
    raise SystemExit(0)

# Runtime / reliability settings.
DAILY_BATCH_SIZE = 40
DOWNLOAD_BATCH_WORKERS = min(
    2,
    max(1, int(os.environ.get("SCREENER_DOWNLOAD_WORKERS", "1"))),
)
FUNDAMENTAL_WORKERS = 2
STOOQ_WORKERS = 4
STOOQ_MAX_FALLBACK_SYMBOLS = 150
SEC_WORKERS = 8
DOWNLOAD_PAUSE_SECONDS = 0.20
MARKET_CLOSE_BUFFER_MINUTES = 10

# All Yahoo endpoints, including cookies and news, share one HTTP start gate.
# Standalone copies lacking these repository modules retain their fallback.
_YAHOO_CLIENT = None
try:
    from screener.collection_policy import validate_collection_policy
    from screener.yahoo_requests import PacedYahooClient
    _request_policy = validate_collection_policy(
        COLLECTION_SETTINGS.get("request_policy") if COLLECTION_SETTINGS else None)
    _YAHOO_CLIENT = PacedYahooClient(yf, _request_policy)
    yf = _YAHOO_CLIENT
except ImportError:
    if ARCHIVE_CAPTURE:
        raise
    print("Repository Yahoo pacing unavailable; standalone defaults retained.")


def submit_detail_jobs(executor, function, arguments):
    client = globals().get("_YAHOO_CLIENT")
    if client is not None:
        return client.submit_details(executor, function, arguments)
    return {executor.submit(function, *args): args for args in arguments}

def env_bool(name, default):
    """Read an optional automation flag without changing Colab defaults."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# Extra data switches. These are already enabled.
ADD_NEWS_AND_CATALYSTS = env_bool("SCREENER_ADD_NEWS", True)
NEWS_LOOKBACK_DAYS = 28
MAX_NEWS_HEADLINES = 3

# Full-universe mode prioritizes coverage over speed.
# Nasdaq Trader is used directly instead of Yahoo's prefilter.
USE_YAHOO_PREFILTER = env_bool("SCREENER_USE_YAHOO_PREFILTER", False)
USE_STOOQ_PRICE_BACKUP = env_bool("SCREENER_USE_STOOQ_BACKUP", True)
USE_SEC_FALLBACK = env_bool("SCREENER_USE_SEC_FALLBACK", True)

# SEC requires a descriptive identity with a real contact address.
# No SEC account or API key is needed; GitHub supplies SEC_CONTACT_EMAIL.
SEC_USER_AGENT = os.environ.get("SEC_USER_AGENT", "").strip() or (
    "AI-Screener/1.0 " + os.environ.get("SEC_CONTACT_EMAIL", "michaelmt8665@gmail.com").strip()
)

# Optional FMP enrichment:
# The screener works without an FMP key. For stronger float, earnings, and
# standardized financial-statement coverage, place a key in either:
#   Google Drive/MyDrive/smcolab_fmp_api_key.txt
# or the Colab environment variable FMP_API_KEY.
FMP_API_KEY = os.environ.get("FMP_API_KEY", "").strip()
FMP_BASE_URL = "https://financialmodelingprep.com/stable"
FMP_TIMEOUT_SECONDS = 30
FMP_WORKERS = 5

CACHE_FUNDAMENTALS_DAYS = 7
CACHE_SEC_DAYS = 30
CACHE_UNIVERSE_DAYS = 7
PRICE_CACHE_MAX_STALE_DAYS = 45
PRICE_CACHE_KEEP_ROWS = 320
NEWS_CACHE_SAME_SESSION_ONLY = True
NEWS_CACHE_HOURS = 6

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")


# ============================================================
# DATE AND MARKET-SESSION HANDLING
# ============================================================

def latest_completed_market_session():
    """Return the latest fully completed NYSE session.

    Handles normal days, early closes, weekends, and market holidays.
    If run before today's market close, it uses the prior completed session.
    """
    now_et = pd.Timestamp.now(tz="America/New_York")
    nyse = mcal.get_calendar("NYSE")

    start_date = (now_et - pd.Timedelta(days=20)).date()
    end_date = (now_et + pd.Timedelta(days=1)).date()
    schedule = nyse.schedule(start_date=start_date, end_date=end_date)

    if schedule.empty:
        raise RuntimeError("NYSE calendar returned no sessions.")

    now_utc = now_et.tz_convert("UTC")
    completed = schedule[
        schedule["market_close"] <=
        (now_utc - pd.Timedelta(minutes=MARKET_CLOSE_BUFFER_MINUTES))
    ]

    if completed.empty:
        raise RuntimeError("No completed market session was found.")

    session_key = completed.index[-1]
    session_date = pd.Timestamp(session_key).tz_localize(None)
    market_open_et = completed.loc[session_key, "market_open"].tz_convert("America/New_York")
    market_close_et = completed.loc[session_key, "market_close"].tz_convert("America/New_York")

    today_is_open_session = now_et.normalize().tz_localize(None) in [
        pd.Timestamp(x).tz_localize(None) for x in schedule.index
    ]

    return {
        "session_date": session_date,
        "now_et": now_et,
        "market_open_et": market_open_et,
        "market_close_et": market_close_et,
        "today_is_open_session": today_is_open_session,
        "schedule": schedule,
    }


session_info = latest_completed_market_session()
TARGET_DATE = session_info["session_date"]
TARGET_DATE_STR = TARGET_DATE.strftime("%Y-%m-%d")
NOW_ET = session_info["now_et"]
MARKET_OPEN_ET = session_info["market_open_et"]
MARKET_CLOSE_ET = session_info["market_close_et"]
SOURCE_SNAPSHOT_CUTOFF = min(
    pd.Timestamp(NOW_ET),
    pd.Timestamp(datetime.combine(TARGET_DATE.date(), dtime(23, 59, 59), tzinfo=ET)),
).tz_convert("UTC").to_pydatetime()
if os.getenv("SCREENER_SOURCE_CUTOFF"):
    _requested_cutoff = pd.Timestamp(os.environ["SCREENER_SOURCE_CUTOFF"])
    if _requested_cutoff.tzinfo is None or _requested_cutoff > pd.Timestamp(SOURCE_SNAPSHOT_CUTOFF):
        raise ValueError("Source cutoff must be timezone aware and no later than the saved session cutoff")
    SOURCE_SNAPSHOT_CUTOFF = _requested_cutoff.tz_convert("UTC").to_pydatetime()
SOURCE_SNAPSHOT_CUTOFF_ISO = SOURCE_SNAPSHOT_CUTOFF.isoformat()

# One local calendar for the three adjusted-close research windows.
DRAWDOWN_SESSIONS = mcal.get_calendar("NYSE").schedule(
    start_date=(TARGET_DATE - pd.Timedelta(days=400)).date(),
    end_date=TARGET_DATE.date(),
).index

# User-requested filename format: month without leading zero + two-digit day.
DATE_CODE = f"{TARGET_DATE.month}{TARGET_DATE.day:02d}"
OUTPUT_STEM = f"{DATE_CODE}smcolab"
OUTPUT_CSV = f"{OUTPUT_STEM}.csv"

print("=" * 70)
print("MODE: EXTENDED — adds slower Finviz-like enrichment fields")
print("FINVIZ-STYLE FREE MULTI-SOURCE SAME-DAY SCREENER — EXPANDED FINVIZ FIELDS V2")
print(f"Current Eastern time: {NOW_ET.strftime('%Y-%m-%d %I:%M %p %Z')}")
print(f"Market session used: {TARGET_DATE_STR}")
print(f"Official session close: {MARKET_CLOSE_ET.strftime('%I:%M %p %Z')}")
print(f"Output file: {OUTPUT_CSV}")
print("=" * 70)


# ============================================================
# GOOGLE DRIVE CACHE
# ============================================================

_automation_cache = os.environ.get("SCREENER_CACHE_DIR", "").strip()
_automation_results = os.environ.get("SCREENER_RESULTS_DIR", "").strip()

if _automation_cache:
    CACHE_DIR = _BootstrapPath(_automation_cache).expanduser().resolve()
    CACHE_PERSISTENT = True
    print(f"Using automation cache: {CACHE_DIR}")
else:
    try:
        from google.colab import drive
        drive.mount("/content/drive", force_remount=False)
        CACHE_DIR = _BootstrapPath("/content/drive/MyDrive/smcolab_cache")
        CACHE_PERSISTENT = True
    except Exception as exc:
        print(f"Google Drive cache unavailable: {exc}")
        print("Using a local temporary cache for this session.")
        CACHE_DIR = _BootstrapPath.cwd() / ".smcolab_cache"
        CACHE_PERSISTENT = False

CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Final CSV copies are saved separately from the internal cache.
if _automation_results:
    RESULTS_DIR = _BootstrapPath(_automation_results).expanduser().resolve()
elif CACHE_PERSISTENT and not _automation_cache:
    RESULTS_DIR = _BootstrapPath("/content/drive/MyDrive/smcolab_results")
else:
    RESULTS_DIR = _BootstrapPath.cwd() / "smcolab_results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

if not FMP_API_KEY and CACHE_PERSISTENT and not _automation_cache:
    _fmp_key_file = _BootstrapPath(
        "/content/drive/MyDrive/smcolab_fmp_api_key.txt"
    )
    if _fmp_key_file.exists():
        try:
            FMP_API_KEY = _fmp_key_file.read_text(
                encoding="utf-8"
            ).strip()
        except Exception:
            FMP_API_KEY = ""

UNIVERSE_CACHE_FILE = CACHE_DIR / "universe_cache.pkl"
PRICE_CACHE_FILE = CACHE_DIR / "daily_price_history.pkl.gz"
PRICE_META_FILE = CACHE_DIR / "daily_price_history_meta.json"
PRICE_SOURCE_FILE = CACHE_DIR / "daily_price_sources.pkl"
FUNDAMENTAL_CACHE_FILE = CACHE_DIR / "fundamentals_cache.pkl"
NEWS_CACHE_FILE = CACHE_DIR / "news_cache_v2.pkl"
SEC_CACHE_FILE = CACHE_DIR / "sec_cache.pkl"
SEC_TICKER_MAP_CACHE_FILE = CACHE_DIR / "sec_ticker_map.pkl"
SECTOR_CACHE_FILE = CACHE_DIR / "sector_industry_cache.pkl"
SELECTED_ENRICHMENT_CACHE_FILE = CACHE_DIR / "selected_enrichment_cache.pkl"
FMP_EARNINGS_CACHE_FILE = CACHE_DIR / "fmp_earnings_calendar_cache.pkl"
INSIDER_CACHE_FILE = CACHE_DIR / "insider_form4_cache.pkl"
FIVE_YEAR_CACHE_FILE = CACHE_DIR / "five_year_high_low_cache.pkl"
ADVANCED_FINVIZ_CACHE_FILE = CACHE_DIR / "advanced_finviz_cache.pkl"


def utc_now_iso():
    return datetime.now(tz=UTC).isoformat()


def load_pickle_file(path, default):
    try:
        if path.exists():
            with open(path, "rb") as handle:
                return pickle.load(handle)
    except Exception as exc:
        print(f"Cache read warning for {path.name}: {exc}")
    return default


def save_pickle_file(path, value):
    temp_path = path.with_suffix(path.suffix + ".tmp")
    try:
        with open(temp_path, "wb") as handle:
            pickle.dump(value, handle, protocol=pickle.HIGHEST_PROTOCOL)
        temp_path.replace(path)
    except Exception as exc:
        print(f"Cache save warning for {path.name}: {exc}")
        try:
            if temp_path.exists():
                temp_path.unlink()
        except Exception:
            pass


def cache_record_is_fresh(record, max_age_days):
    if not isinstance(record, dict):
        return False

    updated_at = pd.to_datetime(
        record.get("updated_at"),
        utc=True,
        errors="coerce",
    )
    if pd.isna(updated_at):
        return False

    age = pd.Timestamp.now(tz="UTC") - updated_at
    return age <= pd.Timedelta(days=max_age_days)


def same_session_cache_record(record):
    if not (
        isinstance(record, dict) and
        record.get("target_date") == TARGET_DATE_STR and
        isinstance(record.get("data"), dict)
    ):
        return False

    updated_at = pd.to_datetime(
        record.get("updated_at"),
        utc=True,
        errors="coerce",
    )
    if pd.isna(updated_at):
        return False

    age = pd.Timestamp.now(tz="UTC") - updated_at
    return age <= pd.Timedelta(hours=NEWS_CACHE_HOURS)


# ============================================================
# SMALL HELPERS
# ============================================================


def migrate_yahoo_label_cache(cache):
    """Remove legacy quarterly values from annual/report-announcement labels."""
    for record in cache.values():
        if not isinstance(record, dict) or record.get("label_schema_version") == 1:
            continue
        data = record.get("data")
        if not isinstance(data, dict):
            continue
        data["EPS Growth This Year"] = np.nan
        data.setdefault("EPS Fiscal Period End", data.get("Last Earnings Report Date", np.nan))
        data["Last Earnings Report Date"] = np.nan
        record["label_schema_version"] = 1
    return cache


def migrate_yahoo_quarterly_eps_cache_record(record):
    """Separate legacy Yahoo earnings growth from the per-share EPS field.

    This cache contains only fetch_company_bundle Yahoo inputs. Explicit EPS
    candidates from later TradingView/SEC enrichment are not stored here.
    """
    if not isinstance(record, dict) or not isinstance(record.get("data"), dict):
        return False
    if record.get("quarterly_eps_definition_version") == 1:
        return False
    data = record["data"]
    data.setdefault("Earnings Growth Quarter YoY", data.get("EPS Growth Quarter Over Quarter", np.nan))
    data["Earnings Growth Quarter YoY Source"] = "Yahoo earningsQuarterlyGrowth; total earnings, not per-share EPS"
    data["EPS Growth Quarter Over Quarter"] = np.nan
    record["quarterly_eps_definition_version"] = 1
    return True


def verified_yahoo_extended_volume(values):
    """Yahoo zero-filled extended bars do not verify a zero-volume session."""
    total = pd.to_numeric(values, errors="coerce").sum(min_count=1)
    return float(total) if pd.notna(total) and total > 0 else np.nan

def safe_number(value):
    try:
        if value is None:
            return np.nan
        number = float(value)
        return number if np.isfinite(number) else np.nan
    except Exception:
        return np.nan


def safe_percent(value):
    number = safe_number(value)
    return number * 100 if pd.notna(number) else np.nan


def first_value(mapping, *keys):
    if not isinstance(mapping, dict):
        return np.nan
    for key in keys:
        value = mapping.get(key)
        if value is not None:
            return value
    return np.nan


def yahoo_symbol(symbol):
    return str(symbol).strip().upper().replace(".", "-")


def output_symbol(symbol):
    return str(symbol).strip().upper().replace("-", ".")


def normalize_timestamp(value):
    try:
        ts = pd.Timestamp(value)
        if ts.tzinfo is None:
            ts = ts.tz_localize("America/New_York")
        else:
            ts = ts.tz_convert("America/New_York")
        return ts
    except Exception:
        return pd.NaT


def pct_change_from_latest(series, periods):
    s = pd.to_numeric(series, errors="coerce").dropna()
    if len(s) <= periods:
        return np.nan
    prior = s.iloc[-periods - 1]
    current = s.iloc[-1]
    if prior == 0:
        return np.nan
    return (current / prior - 1) * 100


def distance_percent(price, reference):
    price = safe_number(price)
    reference = safe_number(reference)
    if pd.isna(price) or pd.isna(reference) or reference == 0:
        return np.nan
    return (price / reference - 1) * 100


def wilder_rsi(close, period=14):
    close = pd.to_numeric(close, errors="coerce")
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    # A rising series has zero average loss and a defined RSI of 100.
    # Keep the warm-up and completely flat 0/0 case unavailable.
    return rsi.mask(avg_loss.eq(0) & avg_gain.gt(0), 100.0)


def wilder_atr(frame, period=14):
    prev_close = frame["Close"].shift(1)
    true_range = pd.concat(
        [
            frame["High"] - frame["Low"],
            (frame["High"] - prev_close).abs(),
            (frame["Low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()


def consecutive_days(close):
    diff = pd.to_numeric(close, errors="coerce").diff().dropna()
    if diff.empty:
        return 0, 0

    up = 0
    down = 0

    for value in diff.iloc[::-1]:
        if value > 0 and down == 0:
            up += 1
        else:
            break

    for value in diff.iloc[::-1]:
        if value < 0 and up == 0:
            down += 1
        else:
            break

    return up, down


# ============================================================
# FAST YAHOO MARKET PREFILTER
# ============================================================

def yahoo_prefilter():
    """Use Yahoo's equity screener to reduce the market universe quickly."""
    allowed = CURRENT_PROFILE["exchanges"] if ARCHIVE_CAPTURE else ["NASDAQ", "NYSE"]
    exchange_codes = [code for exchange in allowed for code in
                      ({"NASDAQ": ["NMS", "NGM", "NCM"], "NYSE": ["NYQ"]}[exchange])]
    terms = [EquityQuery("eq", ["region", "us"]),
             EquityQuery("is-in", ["exchange", *exchange_codes])]
    for field, cutoff, comparison in [
        ("intradayprice", MIN_PRICE, "gt"), ("avgdailyvol3m", MIN_AVG_VOLUME, "gt"),
        ("intradaymarketcap", MIN_MARKET_CAP, "gte"), ("intradaymarketcap", MAX_MARKET_CAP, "lte"),
    ]:
        if cutoff is not None:
            terms.append(EquityQuery(comparison, [field, cutoff]))
    query = EquityQuery("and", terms)

    all_quotes = []
    page_size = 250
    max_pages = 30

    for page in range(max_pages):
        offset = page * page_size
        response = yf.screen(
            query,
            offset=offset,
            size=page_size,
            sortField="ticker",
            sortAsc=True,
        )

        quotes = response.get("quotes", []) if isinstance(response, dict) else []
        if not quotes:
            break

        all_quotes.extend(quotes)
        if len(quotes) < page_size:
            break
        if page == max_pages - 1:
            raise RuntimeError("Yahoo prefilter page limit reached; use the full exchange fallback")

        time.sleep(0.15)

    if not all_quotes:
        raise RuntimeError("Yahoo screener returned no symbols.")

    frame = pd.DataFrame(all_quotes)
    if "symbol" not in frame.columns:
        raise RuntimeError("Yahoo screener response did not include symbols.")

    result = pd.DataFrame(
        {
            "Yahoo Ticker": frame["symbol"].map(yahoo_symbol),
            "Ticker": frame["symbol"].map(output_symbol),
            "Prefilter Company": frame.get("shortName", frame.get("longName")),
            "Prefilter Exchange": frame.get("exchange"),
            "Prefilter Market Cap": pd.to_numeric(
                frame.get("marketCap", frame.get("intradaymarketcap")),
                errors="coerce",
            ),
            "Prefilter Price": pd.to_numeric(
                frame.get("regularMarketPrice", frame.get("intradayprice")),
                errors="coerce",
            ),
            "Prefilter Average Volume": pd.to_numeric(
                frame.get("averageDailyVolume3Month", frame.get("avgdailyvol3m")),
                errors="coerce",
            ),
        }
    )

    result = result.dropna(subset=["Yahoo Ticker"])
    result = result.drop_duplicates("Yahoo Ticker").reset_index(drop=True)
    print(f"Yahoo prefilter returned {len(result):,} candidates.")
    return result


# ============================================================
# FALLBACK EXCHANGE UNIVERSE
# ============================================================

def nasdaq_trader_fallback():
    """Fallback used only if Yahoo's built-in screener fails."""
    nasdaq_url = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
    other_url = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"

    nasdaq = pd.read_csv(nasdaq_url, sep="|")
    other = pd.read_csv(other_url, sep="|")

    nasdaq = nasdaq[
        nasdaq["Test Issue"].eq("N") &
        nasdaq["ETF"].eq("N")
    ].copy()

    if "NextShares" in nasdaq.columns:
        nasdaq = nasdaq[nasdaq["NextShares"].eq("N")]

    # Exchange code N = NYSE. Excludes NYSE American and NYSE Arca.
    other = other[
        other["Test Issue"].eq("N") &
        other["ETF"].eq("N") &
        other["Exchange"].eq("N")
    ].copy()

    nasdaq_symbols = pd.DataFrame(
        {
            "Ticker": nasdaq["Symbol"],
            "Security Name": nasdaq["Security Name"],
            "Prefilter Exchange": "NASDAQ",
        }
    )

    nyse_symbols = pd.DataFrame(
        {
            "Ticker": other["ACT Symbol"],
            "Security Name": other["Security Name"],
            "Prefilter Exchange": "NYSE",
        }
    )

    result = pd.concat([nasdaq_symbols, nyse_symbols], ignore_index=True)
    result["Security Name"] = result["Security Name"].fillna("")

    bad_security = (
        r"\b(WARRANT|WARRANTS|RIGHT|RIGHTS|UNIT|UNITS|"
        r"PREFERRED|PREFERENCE|DEPOSITARY SHARE|DEPOSITARY SHARES|"
        r"ADR|ADS|AMERICAN DEPOSITARY|ORDINARY SHARE|ORDINARY SHARES|"
        r"FOREIGN SHARE|FOREIGN SHARES|NEXTSHARES|TEST ISSUE)\b"
    )

    result = result[
        ~result["Security Name"].str.upper().str.contains(
            bad_security,
            regex=True,
            na=False,
        )
    ].copy()

    result["Yahoo Ticker"] = result["Ticker"].map(yahoo_symbol)
    result["Ticker"] = result["Ticker"].map(output_symbol)

    result = result[
        result["Yahoo Ticker"].str.match(r"^[A-Z][A-Z0-9-]{0,8}$", na=False)
    ]

    result = result.drop_duplicates("Yahoo Ticker").reset_index(drop=True)
    print(f"Fallback exchange universe returned {len(result):,} candidates.")
    return result


def build_starting_universe():
    if globals().get("COMPACT_MODE", False):
        from screener.compact import discovery_frame
        record = json.loads(_BootstrapPath(os.environ["SCREENER_COMPACT_DISCOVERY"]).read_text())
        frame = discovery_frame(record, TARGET_DATE_STR)
        test_limit = os.environ.get("SCREENER_COMPACT_TEST_UNIVERSE_LIMIT")
        if test_limit:
            from screener.compact import deterministic_candidate_sample
            discovered = len(frame)
            limit = int(test_limit)
            frame = deterministic_candidate_sample(frame, limit)
            globals()["_COMPACT_TEST_UNIVERSE"] = {
                "limit": limit, "discovered": discovered, "selected": len(frame),
                "selection": "stable SHA-256 ticker sample",
            }
            print(f"LIVE TEST first-pass sample: {len(frame)}/{discovered} tickers", flush=True)
            return frame, record["source"] + "; test-only sampled first pass"
        return frame, record["source"]
    if ARCHIVE_CAPTURE:
        # Numeric cuts must never constrain archive capture. Keep the current
        # Yahoo candidate set separately to preserve its production gating.
        broad = nasdaq_trader_fallback()
        allowed = COLLECTION_SETTINGS["profiles"]["archive"]["exchanges"]
        broad = broad[broad["Prefilter Exchange"].isin(allowed)].copy()
        prefilter = None
        source = "Nasdaq Trader broad exchange universe"
        if USE_YAHOO_PREFILTER:
            try:
                prefilter = yahoo_prefilter()
                broad = pd.concat([prefilter, broad], ignore_index=True).drop_duplicates("Yahoo Ticker", keep="last")
                source += "; current Yahoo prefilter recorded separately"
            except Exception as exc:
                print(f"Current Yahoo prefilter failed; current view uses exchange fallback: {type(exc).__name__}")
                source += "; current Yahoo prefilter unavailable"
        broad["Current Prefilter Match"] = (broad["Yahoo Ticker"].isin(prefilter["Yahoo Ticker"])
                                             if prefilter is not None else True)
        broad["Listing Retrieved At UTC"] = utc_now_iso()
        return broad.reset_index(drop=True), source
    if USE_YAHOO_PREFILTER:
        try:
            return yahoo_prefilter(), "Yahoo EquityQuery prefilter"
        except Exception as exc:
            print(f"Yahoo prefilter failed: {exc}")
            print("Using Nasdaq Trader fallback.")

    return nasdaq_trader_fallback(), "Nasdaq Trader full exchange universe"


universe_cache = load_pickle_file(UNIVERSE_CACHE_FILE, {})
_universe_identity = cache_identity(COLLECTION_SETTINGS, USE_YAHOO_PREFILTER) if ARCHIVE_CAPTURE else "standalone-v1"
if (not globals().get("COMPACT_MODE", False) and cache_record_is_fresh(universe_cache, CACHE_UNIVERSE_DAYS) and
        universe_cache.get("settings_identity") == _universe_identity and
        (not ARCHIVE_CAPTURE or universe_cache.get("target_date") == TARGET_DATE_STR)):
    universe_df = universe_cache["data"].copy()
    universe_source = universe_cache.get("source", "Nasdaq Trader cached universe")
    print(f"Loaded {len(universe_df):,} universe symbols from cache.")
else:
    universe_df, universe_source = build_starting_universe()
    save_pickle_file(
        UNIVERSE_CACHE_FILE,
        {
            "updated_at": utc_now_iso(),
            "data": universe_df,
            "source": universe_source,
            "settings_identity": _universe_identity,
            "target_date": TARGET_DATE_STR,
        },
    )

symbols = universe_df["Yahoo Ticker"].tolist()
if globals().get("COMPACT_MODE", False):
    from screener.compact import mark_stage as _compact_mark_stage
    _compact_mark_stage("prices", 1200 if globals().get("RESEARCH_MODE", False) else 600, CACHE_DIR / "compact_stage.json")


# ============================================================
# DAILY PRICE DOWNLOAD
# ============================================================

def extract_symbol_frame(downloaded, symbol, batch_symbols):
    try:
        data = downloaded

        if isinstance(data.columns, pd.MultiIndex):
            level0 = data.columns.get_level_values(0)
            level1 = data.columns.get_level_values(1)

            if symbol in level0:
                frame = data[symbol].copy()
            elif symbol in level1:
                frame = data.xs(symbol, axis=1, level=1).copy()
            else:
                return pd.DataFrame()
        else:
            if len(batch_symbols) != 1:
                return pd.DataFrame()
            frame = data.copy()

        frame.columns = [str(column).title() for column in frame.columns]
        frame = frame.dropna(how="all")
        return frame
    except Exception:
        return pd.DataFrame()


def download_price_batches(
    symbol_list,
    start_date,
    end_date,
    description,
    on_success,
    threads=False,
):
    failed_batches = []
    batches = [
        symbol_list[start:start + DAILY_BATCH_SIZE]
        for start in range(0, len(symbol_list), DAILY_BATCH_SIZE)
    ]

    def fetch_batch(batch):
        try:
            downloaded = yf.download(
                tickers=batch,
                start=start_date,
                end=end_date,
                interval="1d",
                auto_adjust=False,
                repair=False,
                actions=False,
                group_by="ticker",
                threads=threads,
                progress=False,
                timeout=45,
            )
            if downloaded is None or downloaded.empty:
                return batch, None, "Yahoo returned no price rows"
            return batch, downloaded, None
        except Exception as exc:
            return batch, None, exc

    print(
        f"{description}: {len(symbol_list):,} stocks in {len(batches):,} "
        f"batches; using {DOWNLOAD_BATCH_WORKERS} workers."
    )
    with ThreadPoolExecutor(max_workers=DOWNLOAD_BATCH_WORKERS) as executor:
        futures = [executor.submit(fetch_batch, batch) for batch in batches]
        for future in tqdm(
            as_completed(futures),
            total=len(futures),
            desc=description,
        ):
            batch, downloaded, error = future.result()
            if error is not None:
                print(f"Daily batch failed ({len(batch)} symbols): {error}")
            if downloaded is None:
                failed_batches.extend(batch)
            else:
                on_success(batch, downloaded)
            time.sleep(DOWNLOAD_PAUSE_SECONDS)

    return failed_batches


def normalize_price_frame(frame):
    if frame is None or frame.empty:
        return pd.DataFrame()

    result = frame.copy()
    result.index = pd.to_datetime(result.index, errors="coerce")

    if result.index.tz is not None:
        result.index = result.index.tz_convert(
            "America/New_York"
        ).tz_localize(None)

    result = result[~result.index.isna()]
    result.columns = [str(column).title() for column in result.columns]

    keep = [
        column
        for column in ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
        if column in result.columns
    ]
    result = result[keep].copy()
    result = result[~result.index.duplicated(keep="last")]
    result = result.sort_index()
    return result


def check_yahoo_price_access(sample_symbols, start_date, end_date):
    """Fail early when Yahoo's history endpoint returns no usable prices."""
    sample = list(dict.fromkeys([*sample_symbols[:3], "QQQ"]))
    try:
        downloaded = yf.download(
            tickers=sample,
            start=start_date,
            end=end_date,
            interval="1d",
            auto_adjust=False,
            repair=False,
            actions=False,
            group_by="ticker",
            threads=False,
            progress=False,
            timeout=30,
        )
    except Exception as exc:
        raise RuntimeError(
            f"Yahoo price check failed for {', '.join(sample)}: {exc}"
        ) from exc

    usable = []
    if downloaded is not None and not downloaded.empty:
        for symbol in sample:
            frame = normalize_price_frame(
                extract_symbol_frame(downloaded, symbol, sample)
            )
            if not frame.empty and {"Open", "High", "Low", "Close", "Volume"}.issubset(frame.columns):
                usable.append(symbol)

    if not usable:
        raise RuntimeError(
            "Yahoo price check returned no usable daily prices for "
            f"{', '.join(sample)}. Stopping before the full scan; "
            "no picks were produced. Check the Yahoo price-data connection "
            "and retry."
        )
    print(
        f"Yahoo price check passed: {len(usable)} of {len(sample)} "
        "sample symbols returned usable daily prices."
    )


def merge_price_frames(old_frame, new_frame):
    old_frame = normalize_price_frame(old_frame)
    new_frame = normalize_price_frame(new_frame)

    if old_frame.empty:
        combined = new_frame
    elif new_frame.empty:
        combined = old_frame
    else:
        combined = pd.concat([old_frame, new_frame], axis=0)
        combined = combined[
            ~combined.index.duplicated(keep="last")
        ].sort_index()

    return combined.tail(PRICE_CACHE_KEEP_ROWS)


def load_price_history_cache():
    histories = {}
    source_map = load_pickle_file(PRICE_SOURCE_FILE, {})
    cache_as_of = pd.NaT

    try:
        if PRICE_META_FILE.exists():
            metadata = json.loads(
                PRICE_META_FILE.read_text(encoding="utf-8")
            )
            cache_as_of = pd.to_datetime(
                metadata.get("as_of"),
                errors="coerce",
            )
    except Exception:
        cache_as_of = pd.NaT

    if not PRICE_CACHE_FILE.exists():
        return histories, source_map, cache_as_of

    try:
        cache_frame = pd.read_pickle(
            PRICE_CACHE_FILE,
            compression="gzip",
        )

        required = {"Yahoo Ticker", "Date"}
        if cache_frame.empty or not required.issubset(cache_frame.columns):
            return histories, source_map, cache_as_of

        cache_frame["Date"] = pd.to_datetime(
            cache_frame["Date"],
            errors="coerce",
        )
        cache_frame = cache_frame.dropna(subset=["Date", "Yahoo Ticker"])

        for symbol, group in cache_frame.groupby(
            "Yahoo Ticker",
            sort=False,
        ):
            frame = (
                group
                .drop(columns=["Yahoo Ticker"])
                .set_index("Date")
            )
            histories[str(symbol)] = normalize_price_frame(frame)

        print(
            f"Loaded cached daily history for {len(histories):,} symbols."
        )
    except Exception as exc:
        print(f"Price cache read warning: {exc}")
        histories = {}

    return histories, source_map, cache_as_of


def save_price_history_cache(histories, source_map):
    frames = []

    for symbol, frame in histories.items():
        normalized = normalize_price_frame(frame).tail(
            PRICE_CACHE_KEEP_ROWS
        )
        if normalized.empty:
            continue

        export = normalized.reset_index()
        export = export.rename(
            columns={export.columns[0]: "Date"}
        )
        export.insert(0, "Yahoo Ticker", symbol)
        frames.append(export)

    if not frames:
        return

    cache_frame = pd.concat(
        frames,
        ignore_index=True,
        sort=False,
    )

    temp_path = _BootstrapPath(str(PRICE_CACHE_FILE) + ".tmp")
    try:
        cache_frame.to_pickle(
            temp_path,
            compression={"method": "gzip", "compresslevel": 1},
        )
        temp_path.replace(PRICE_CACHE_FILE)

        _price_meta_temp = _BootstrapPath(str(PRICE_META_FILE) + ".tmp")
        _price_meta_temp.write_text(
            json.dumps(
                {
                    "as_of": TARGET_DATE_STR,
                    "updated_at": utc_now_iso(),
                    "symbols": len(histories),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        _price_meta_temp.replace(PRICE_META_FILE)
        save_pickle_file(PRICE_SOURCE_FILE, source_map)
        print(
            f"Updated Google Drive price cache through {TARGET_DATE_STR}."
        )
    except Exception as exc:
        print(f"Price cache save warning: {exc}")
        try:
            if temp_path.exists():
                temp_path.unlink()
        except Exception:
            pass


# ============================================================
# TECHNICAL CALCULATIONS
# ============================================================

def technical_snapshot(frame, symbol, price_source="Yahoo"):
    required = {"Open", "High", "Low", "Close", "Volume"}
    if frame.empty or not required.issubset(frame.columns):
        return None

    frame = frame.copy()
    frame.index = pd.to_datetime(frame.index)

    if frame.index.tz is not None:
        frame.index = frame.index.tz_convert("America/New_York").tz_localize(None)

    frame = frame[frame.index.normalize() <= TARGET_DATE.normalize()]
    try:
        try:
            from drawdown_fields import drawdown_fields
        except ImportError:
            from collectors.drawdown_fields import drawdown_fields
        drawdowns = drawdown_fields(
            frame, TARGET_DATE, globals().get("DRAWDOWN_SESSIONS")
        )
    except ImportError:
        # Standalone Colab copies can still emit all existing working fields.
        drawdowns = {f"Maximum Drawdown ({n}D)": np.nan for n in (20, 63, 126)}
    # Capture the original 20-session window before dropping bad OHLC rows.
    # Otherwise missing prices could silently extend the liquidity lookback.
    dollar_window = frame.tail(20)
    dollar_close = pd.to_numeric(dollar_window["Close"], errors="coerce")
    dollar_volume = pd.to_numeric(dollar_window["Volume"], errors="coerce")
    dollar_valid = (
        np.isfinite(dollar_close) & (dollar_close > 0)
        & np.isfinite(dollar_volume) & (dollar_volume >= 0)
    )
    average_dollar_volume_20 = (
        safe_number((dollar_close * dollar_volume).mean())
        if len(dollar_window) == 20 and dollar_valid.all() else np.nan
    )
    frame = frame.dropna(subset=["Close"])

    if frame.empty:
        return None

    last_date = pd.Timestamp(frame.index[-1]).normalize()
    if last_date != TARGET_DATE.normalize():
        return None

    if len(frame) < 22:
        return None

    for column in ["Open", "High", "Low", "Close", "Volume"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    frame = frame.dropna(subset=["Open", "High", "Low", "Close"])
    if len(frame) < 22:
        return None

    close = frame["Close"]
    high = frame["High"]
    low = frame["Low"]
    volume = frame["Volume"].fillna(0)

    latest = frame.iloc[-1]
    previous = frame.iloc[-2]

    current_price = safe_number(latest["Close"])
    current_open = safe_number(latest["Open"])
    current_high = safe_number(latest["High"])
    current_low = safe_number(latest["Low"])
    current_volume = safe_number(latest["Volume"])
    previous_close = safe_number(previous["Close"])

    sma20 = close.rolling(20, min_periods=20).mean()
    sma50 = close.rolling(50, min_periods=50).mean()
    sma200 = close.rolling(200, min_periods=200).mean()

    rsi14 = wilder_rsi(close, 14)
    atr14 = wilder_atr(frame, 14)

    current_atr = safe_number(atr14.iloc[-1])

    # Finviz defines Average Volume and Relative Volume using a recent
    # three-month average. 63 trading sessions is used here.
    average_volume_63 = volume.shift(1).rolling(
        63,
        min_periods=20,
    ).mean()

    average_volume_20 = volume.shift(1).rolling(
        20,
        min_periods=10,
    ).mean()

    average_volume_5 = volume.shift(1).rolling(
        5,
        min_periods=3,
    ).mean()

    daily_range_percent = (
        (high - low) / close.replace(0, np.nan) * 100
    )

    volatility_week = daily_range_percent.rolling(
        5,
        min_periods=3,
    ).mean()

    volatility_month = daily_range_percent.rolling(
        21,
        min_periods=10,
    ).mean()

    high20 = high.rolling(20, min_periods=10).max()
    low20 = low.rolling(20, min_periods=10).min()
    high50 = high.rolling(50, min_periods=20).max()
    low50 = low.rolling(50, min_periods=20).min()
    high252 = high.rolling(252, min_periods=60).max()
    low252 = low.rolling(252, min_periods=60).min()

    up_days, down_days = consecutive_days(close)

    average_volume = safe_number(average_volume_63.iloc[-1])
    relative_volume = (
        current_volume / average_volume
        if pd.notna(average_volume) and average_volume > 0
        else np.nan
    )

    close_location = (
        (current_price - current_low) /
        (current_high - current_low) * 100
        if pd.notna(current_high) and pd.notna(current_low)
        and current_high != current_low
        else np.nan
    )

    prior_year = frame[frame.index.year < TARGET_DATE.year]
    ytd_performance = (
        (current_price / prior_year["Close"].iloc[-1] - 1) * 100
        if not prior_year.empty and prior_year["Close"].iloc[-1] > 0
        else np.nan
    )

    return {
        "Yahoo Ticker": symbol,
        "Ticker": output_symbol(symbol),
        "Price Source": price_source,
        "Data Date": TARGET_DATE_STR,
        **drawdowns,
        "Performance (Week)": pct_change_from_latest(close, 5),
        "Performance (Month)": pct_change_from_latest(close, 21),
        "Performance (Quarter)": pct_change_from_latest(close, 63),
        "Performance (Half Year)": pct_change_from_latest(close, 126),
        "Performance (YTD)": ytd_performance,
        # A 252-observation inclusive window matches six of seven same-session
        # reference values; the seventh has an unresolved distribution basis.
        "Performance (Year)": pct_change_from_latest(close, 251),
        "Average True Range": safe_number(atr14.iloc[-1]),
        "ATR %": (
            current_atr / current_price * 100
            if pd.notna(current_atr) and pd.notna(current_price)
            and current_price > 0 else np.nan
        ),
        "Volatility (Week)": safe_number(volatility_week.iloc[-1]),
        "Volatility (Month)": safe_number(volatility_month.iloc[-1]),
        "20-Day Simple Moving Average": distance_percent(
            current_price,
            sma20.iloc[-1],
        ),
        "50-Day Simple Moving Average": distance_percent(
            current_price,
            sma50.iloc[-1],
        ),
        "200-Day Simple Moving Average": distance_percent(
            current_price,
            sma200.iloc[-1],
        ),
        "20-Day High": distance_percent(current_price, high20.iloc[-1]),
        "20-Day Low": distance_percent(current_price, low20.iloc[-1]),
        "50-Day High": distance_percent(current_price, high50.iloc[-1]),
        "50-Day Low": distance_percent(current_price, low50.iloc[-1]),
        "52-Week High": distance_percent(current_price, high252.iloc[-1]),
        "52-Week Low": distance_percent(current_price, low252.iloc[-1]),
        "Relative Strength Index (14)": safe_number(rsi14.iloc[-1]),
        "Change from Open": (
            (current_price / current_open - 1) * 100
            if pd.notna(current_open) and current_open != 0
            else np.nan
        ),
        "Gap": (
            (current_open / previous_close - 1) * 100
            if pd.notna(previous_close) and previous_close != 0
            else np.nan
        ),
        "Average Volume": average_volume,
        "Average Volume (20D)": safe_number(average_volume_20.iloc[-1]),
        "Average Dollar Volume (20D)": safe_number(
            average_dollar_volume_20
        ),
        "Relative Volume": relative_volume,
        "Volume": int(current_volume) if pd.notna(current_volume) else np.nan,
        "Volume vs 5D Average": (
            current_volume / safe_number(average_volume_5.iloc[-1])
            if pd.notna(safe_number(average_volume_5.iloc[-1]))
            and safe_number(average_volume_5.iloc[-1]) > 0
            else np.nan
        ),
        "Highest Volume 20D": bool(
            current_volume >= volume.tail(20).max()
        ) if len(volume.tail(20)) else False,
        "Dollar Volume": (
            current_price * current_volume
            if pd.notna(current_price) and pd.notna(current_volume)
            else np.nan
        ),
        "Daily Range %": (
            (current_high - current_low) / previous_close * 100
            if pd.notna(previous_close) and previous_close != 0
            else np.nan
        ),
        "Close Location %": close_location,
        "Consecutive Up Days": up_days,
        "Consecutive Down Days": down_days,
        "Prev Close": previous_close,
        "Open": current_open,
        "High": current_high,
        "Low": current_low,
        "Price": current_price,
        "Change": (
            (current_price / previous_close - 1) * 100
            if pd.notna(previous_close) and previous_close != 0
            else np.nan
        ),
    }



# ============================================================
# CACHED DAILY PRICE UPDATE
# ============================================================

history_by_symbol, price_source_map, price_cache_as_of = (
    load_price_history_cache()
)

if globals().get("RESEARCH_MODE", False) and os.environ.get("SCREENER_RESEARCH_PRICE_SEED"):
    from screener.bulk_prices import merge_seed_histories
    _seeded = merge_seed_histories(history_by_symbol, price_source_map,
        os.environ["SCREENER_RESEARCH_PRICE_SEED"], symbols, TARGET_DATE_STR,
        normalizer=normalize_price_frame, merger=merge_price_frames)
    print(f"Saved checked bulk histories into price cache: {_seeded} stocks", flush=True)

current_symbol_set = set(symbols)
history_by_symbol = {
    symbol: frame
    for symbol, frame in history_by_symbol.items()
    if globals().get("COMPACT_MODE", False) or symbol in current_symbol_set
}
price_source_map = {
    symbol: source
    for symbol, source in price_source_map.items()
    if globals().get("COMPACT_MODE", False) or symbol in current_symbol_set
}

cache_usable = (
    pd.notna(price_cache_as_of) and
    abs((TARGET_DATE - pd.Timestamp(price_cache_as_of)).days)
    <= PRICE_CACHE_MAX_STALE_DAYS
)

if globals().get("COMPACT_MODE", False) and history_by_symbol:
    # Each symbol is validated below; partial metadata cannot invalidate saved bytes.
    cache_usable = True

if not cache_usable:
    history_by_symbol = {}
    price_source_map = {}
    full_download_symbols = symbols
    update_symbols = []
    print("No usable price cache. Running first full-history download.")
else:
    cached_symbols = set(history_by_symbol)
    full_download_symbols = [
        symbol
        for symbol in symbols
        if (
            symbol not in cached_symbols or
            len(history_by_symbol.get(symbol, pd.DataFrame())) < (22 if globals().get("COMPACT_MODE", False) else 220) or
            (globals().get("COMPACT_MODE", False) and not history_by_symbol.get(symbol, pd.DataFrame()).empty and
             pd.Timestamp(history_by_symbol[symbol].index[-1]) < TARGET_DATE - pd.Timedelta(days=PRICE_CACHE_MAX_STALE_DAYS))
        )
    ]
    update_symbols = [
        symbol
        for symbol in symbols
        if symbol not in set(full_download_symbols)
        and not (globals().get("RESEARCH_MODE", False)
                 and not history_by_symbol.get(symbol, pd.DataFrame()).empty
                 and pd.Timestamp(history_by_symbol[symbol].index[-1]).normalize() >= TARGET_DATE.normalize())
    ]

    print(
        f"Price cache as of {pd.Timestamp(price_cache_as_of).date()}: "
        f"{len(update_symbols):,} update-only symbols and "
        f"{len(full_download_symbols):,} full-history symbols."
    )

failed_download_symbols = []

end_date = (TARGET_DATE + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

if full_download_symbols:
    full_start = (
        TARGET_DATE - pd.Timedelta(days=400)
    ).strftime("%Y-%m-%d")

    check_yahoo_price_access(
        full_download_symbols,
        full_start,
        end_date,
    )

    full_batch_count = 0

    def save_full_price_batch(batch, downloaded):
        global full_batch_count
        for symbol in batch:
            frame = normalize_price_frame(
                extract_symbol_frame(downloaded, symbol, batch)
            )
            if frame.empty:
                failed_download_symbols.append(symbol)
                continue
            history_by_symbol[symbol] = merge_price_frames(
                history_by_symbol.get(symbol, pd.DataFrame()), frame
            )
            price_source_map[symbol] = "Yahoo"

        if globals().get("RESEARCH_MODE", False):
            _rows = [technical_snapshot(history_by_symbol.get(sym, pd.DataFrame()), sym, price_source=price_source_map.get(sym, "Yahoo")) for sym in batch]
            _rows = [row for row in _rows if row is not None]
            if _rows:
                _research_checkpoint(pd.DataFrame(_rows))

        full_batch_count += 1
        if full_batch_count % (5 if globals().get("COMPACT_MODE", False) else 20) == 0:
            print(
                f"Saving price checkpoint after {full_batch_count} "
                "completed batches."
            )
            save_price_history_cache(history_by_symbol, price_source_map)

    full_failed = download_price_batches(
        full_download_symbols,
        full_start,
        end_date,
        "Downloading missing full price histories",
        on_success=save_full_price_batch,
    )
    failed_download_symbols.extend(full_failed)
    save_price_history_cache(history_by_symbol, price_source_map)

if update_symbols:
    if ((all(not history_by_symbol.get(s, pd.DataFrame()).empty and pd.Timestamp(history_by_symbol[s].index[-1]).normalize() >= TARGET_DATE.normalize() for s in update_symbols)) if globals().get("COMPACT_MODE", False) else pd.Timestamp(price_cache_as_of).normalize() >= TARGET_DATE.normalize()):
        print("Price cache already contains the selected market session.")
    else:
        update_start = (max(TARGET_DATE - pd.Timedelta(days=400), min(pd.Timestamp(history_by_symbol[s].index[-1]) for s in update_symbols) - pd.Timedelta(days=7)) if globals().get("COMPACT_MODE", False) else max(TARGET_DATE - pd.Timedelta(days=20), pd.Timestamp(price_cache_as_of) - pd.Timedelta(days=7))).strftime("%Y-%m-%d")

        check_yahoo_price_access(
            update_symbols,
            update_start,
            end_date,
        )

        update_batch_count = 0

        def save_update_price_batch(batch, downloaded):
            global update_batch_count
            updated_symbols = set()
            for symbol in batch:
                frame = normalize_price_frame(
                    extract_symbol_frame(downloaded, symbol, batch)
                )
                if frame.empty:
                    continue
                history_by_symbol[symbol] = merge_price_frames(
                    history_by_symbol.get(symbol, pd.DataFrame()), frame
                )
                price_source_map[symbol] = "Yahoo Cache + Update"
                updated_symbols.add(symbol)

            if globals().get("RESEARCH_MODE", False):
                _rows = [technical_snapshot(history_by_symbol.get(sym, pd.DataFrame()), sym, price_source=price_source_map.get(sym, "Yahoo")) for sym in batch]
                _rows = [row for row in _rows if row is not None]
                if _rows:
                    _research_checkpoint(pd.DataFrame(_rows))

            update_batch_count += 1
            if update_batch_count % (5 if globals().get("COMPACT_MODE", False) else 20) == 0:
                print(
                    f"Saving price checkpoint after {update_batch_count} "
                    "update batches."
                )
                save_price_history_cache(history_by_symbol, price_source_map)

        update_failed = download_price_batches(
            update_symbols,
            update_start,
            end_date,
            "Updating cached daily prices",
            on_success=save_update_price_batch,
        )
        failed_download_symbols.extend(update_failed)
        save_price_history_cache(history_by_symbol, price_source_map)
        updated_symbols = {
            symbol for symbol in update_symbols
            if (
                symbol in history_by_symbol
                and not history_by_symbol[symbol].empty
                and history_by_symbol[symbol].index.max().normalize()
                >= TARGET_DATE.normalize()
            )
        }

        failed_download_symbols.extend(
            symbol
            for symbol in update_symbols
            if symbol not in updated_symbols and
            (
                symbol not in history_by_symbol or
                history_by_symbol[symbol].empty or
                history_by_symbol[symbol].index.max().normalize()
                < TARGET_DATE.normalize()
            )
        )


# First calculate from cache and batch downloads.
technical_rows = []
failed_individual_symbols = []

for symbol in tqdm(
    symbols,
    desc="Calculating daily technical fields",
):
    frame = history_by_symbol.get(symbol, pd.DataFrame())
    result = technical_snapshot(
        frame,
        symbol,
        price_source=price_source_map.get(symbol, "Yahoo Cache"),
    )

    if result is None:
        failed_individual_symbols.append(symbol)
        continue

    technical_rows.append(result)


def fetch_stooq_history(symbol):
    """Download daily OHLCV from Stooq for one U.S. symbol."""
    try:
        start_date = (TARGET_DATE - pd.Timedelta(days=400)).strftime("%Y%m%d")
        end_date = TARGET_DATE.strftime("%Y%m%d")
        stooq_symbol = f"{symbol.lower()}.us"

        response = requests.get(
            "https://stooq.com/q/d/l/",
            params={
                "s": stooq_symbol,
                "d1": start_date,
                "d2": end_date,
                "i": "d",
            },
            timeout=25,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()

        body = response.text.strip()
        if not body or "No data" in body or body.startswith("<"):
            return symbol, pd.DataFrame()

        frame = pd.read_csv(StringIO(body))
        if frame.empty or "Date" not in frame.columns:
            return symbol, pd.DataFrame()

        frame.columns = [str(column).title() for column in frame.columns]
        frame["Date"] = pd.to_datetime(frame["Date"], errors="coerce")
        frame = frame.dropna(subset=["Date"]).set_index("Date").sort_index()

        required = {"Open", "High", "Low", "Close", "Volume"}
        if not required.issubset(frame.columns):
            return symbol, pd.DataFrame()

        return symbol, frame
    except Exception:
        return symbol, pd.DataFrame()



# Retry failures with a fresh Yahoo full-history request, then Stooq.
yahoo_missing = sorted(
    set(failed_download_symbols + failed_individual_symbols)
)
recovered_on_yahoo_retry = set()
recovered_from_stooq = set()

if yahoo_missing:
    retry_start = (
        TARGET_DATE - pd.Timedelta(days=400)
    ).strftime("%Y-%m-%d")
    retry_batches = [
        yahoo_missing[start:start + 40]
        for start in range(0, len(yahoo_missing), 40)
    ]

    def fetch_retry_batch(batch):
        try:
            downloaded = yf.download(
                tickers=batch,
                start=retry_start,
                end=end_date,
                interval="1d",
                auto_adjust=False,
                repair=False,
                actions=False,
                group_by="ticker",
                threads=False,
                progress=False,
                timeout=45,
            )
        except Exception:
            downloaded = pd.DataFrame()
        return batch, downloaded

    with ThreadPoolExecutor(max_workers=DOWNLOAD_BATCH_WORKERS) as executor:
        future_map = {
            executor.submit(fetch_retry_batch, batch): batch
            for batch in retry_batches
        }
        for future in tqdm(
            as_completed(future_map),
            total=len(future_map),
            desc="Small-batch Yahoo retry",
        ):
            batch, downloaded = future.result()
            for symbol in batch:
                frame = extract_symbol_frame(downloaded, symbol, batch)
                frame = normalize_price_frame(frame)
                result = technical_snapshot(
                    frame,
                    symbol,
                    price_source="Yahoo Retry",
                )
                if result is None:
                    continue

                history_by_symbol[symbol] = merge_price_frames(
                    history_by_symbol.get(symbol, pd.DataFrame()),
                    frame,
                )
                price_source_map[symbol] = "Yahoo Retry"
                technical_rows.append(result)
                recovered_on_yahoo_retry.add(symbol)


remaining_missing = [
    symbol
    for symbol in yahoo_missing
    if symbol not in recovered_on_yahoo_retry
]

if not technical_rows:
    raise RuntimeError(
        "Yahoo returned no usable candidate price histories after the "
        "initial download and retry. Stopping before the Stooq backup; "
        "no picks were produced."
    )

if USE_STOOQ_PRICE_BACKUP and remaining_missing:
    if len(remaining_missing) > STOOQ_MAX_FALLBACK_SYMBOLS:
        print(
            f"Skipping Stooq for {len(remaining_missing):,} missing "
            f"symbols (limit {STOOQ_MAX_FALLBACK_SYMBOLS}); this looks "
            "like a broad Yahoo price-data failure."
        )
        remaining_missing = []

if USE_STOOQ_PRICE_BACKUP and remaining_missing:
    print(
        f"Retrying {len(remaining_missing):,} remaining price "
        "failures with Stooq."
    )

    with ThreadPoolExecutor(max_workers=STOOQ_WORKERS) as executor:
        futures = {
            executor.submit(fetch_stooq_history, symbol): symbol
            for symbol in remaining_missing
        }

        for future in tqdm(
            as_completed(futures),
            total=len(futures),
            desc="Stooq price backup",
        ):
            symbol, frame = future.result()
            frame = normalize_price_frame(frame)
            if frame.empty:
                continue

            result = technical_snapshot(
                frame,
                symbol,
                price_source="Stooq",
            )
            if result is None:
                continue

            history_by_symbol[symbol] = merge_price_frames(
                history_by_symbol.get(symbol, pd.DataFrame()),
                frame,
            )
            price_source_map[symbol] = "Stooq"
            technical_rows.append(result)
            recovered_from_stooq.add(symbol)

failed_daily_symbols = [
    symbol
    for symbol in yahoo_missing
    if symbol not in recovered_on_yahoo_retry
    and symbol not in recovered_from_stooq
]
failed_individual_symbols = failed_daily_symbols.copy()

# Remove accidental duplicate technical rows after retries.
technical_df = pd.DataFrame(technical_rows)
if technical_df.empty:
    raise RuntimeError("No technical rows were calculated.")

technical_df = (
    technical_df
    .drop_duplicates("Yahoo Ticker", keep="last")
    .reset_index(drop=True)
)

print(f"Calculated technical data for {len(technical_df):,} stocks.")
if globals().get("RESEARCH_MODE", False):
    technical_df["Price History Status"] = "COLLECTED"
    _research_checkpoint(technical_df)

# Save updated histories before the slower fundamental stage.
save_price_history_cache(history_by_symbol, price_source_map)


# ============================================================
# QQQ RELATIVE-STRENGTH BENCHMARK
# ============================================================

def get_qqq_snapshot():
    start_date = (TARGET_DATE - pd.Timedelta(days=100)).strftime("%Y-%m-%d")
    end_date = (TARGET_DATE + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

    try:
        qqq = yf.download(
            "QQQ",
            start=start_date,
            end=end_date,
            interval="1d",
            auto_adjust=False,
            repair=False,
            progress=False,
            timeout=30,
        )

        if isinstance(qqq.columns, pd.MultiIndex):
            if "QQQ" in qqq.columns.get_level_values(1):
                qqq = qqq.xs("QQQ", axis=1, level=1)
            elif "QQQ" in qqq.columns.get_level_values(0):
                qqq = qqq["QQQ"]

        qqq.columns = [str(c).title() for c in qqq.columns]
        close = pd.to_numeric(qqq["Close"], errors="coerce").dropna()

        return {
            "QQQ Change": pct_change_from_latest(close, 1),
            "QQQ Performance (Week)": pct_change_from_latest(close, 5),
            "QQQ Performance (Month)": pct_change_from_latest(close, 21),
        }
    except Exception:
        return {
            "QQQ Change": np.nan,
            "QQQ Performance (Week)": np.nan,
            "QQQ Performance (Month)": np.nan,
        }


qqq_snapshot = get_qqq_snapshot()

for key, value in qqq_snapshot.items():
    technical_df[key] = value

technical_df["Relative Strength vs QQQ (Day)"] = (
    technical_df["Change"] - technical_df["QQQ Change"]
)
technical_df["Relative Strength vs QQQ (Week)"] = (
    technical_df["Performance (Week)"] -
    technical_df["QQQ Performance (Week)"]
)
technical_df["Relative Strength vs QQQ (Month)"] = (
    technical_df["Performance (Month)"] -
    technical_df["QQQ Performance (Month)"]
)


# ============================================================
# APPLY PRICE-BASED FINVIZ FILTERS
# ============================================================

if ARCHIVE_CAPTURE:
    _current_price_mask, _ = evaluate_filters(technical_df, CURRENT_PROFILE, stage="price")
    _current_prefilter = universe_df.set_index("Yahoo Ticker")["Current Prefilter Match"]
    technical_df["Current Price Filter Match"] = (True if globals().get("RESEARCH_MODE", False) else _current_price_mask & technical_df["Yahoo Ticker"].map(_current_prefilter).fillna(False))
    from screener.collection_policy import plan_details
    technical_df, price_filtered, _detail_report = plan_details(
        technical_df, universe_df["Yahoo Ticker"],
        COLLECTION_SETTINGS["request_policy"]["research_detail_limit"])
    _client = globals().get("_YAHOO_CLIENT")
    if _client is not None:
        _client.set_detail_priority(technical_df.loc[
            technical_df["Current Price Filter Match"], "Yahoo Ticker"])
    print(f"Detail plan: {_detail_report['current_candidate_rows']} daily candidates, "
          f"{_detail_report['research_detail_rows']} research rows; "
          f"{_detail_report['price_only_rows']} retain basic prices only.")
    if globals().get("COMPACT_MODE", False):
        from screener.research_runtime import fundamental_stage_limits
        _fundamental_stage_seconds, _fundamental_gate_seconds = fundamental_stage_limits(len(price_filtered))
        _compact_mark_stage("fundamentals", _fundamental_stage_seconds, CACHE_DIR / "compact_stage.json")
    # Save immutable cheap inputs before the slower provider stages. Failed
    # attempts still leave a security list and bars in the Actions backup.
    _archive_root = os.environ.get("SCREENER_ARCHIVE_DIR", str(RESULTS_DIR / "archives/evening"))
    _capture_context = {} if globals().get("COMPACT_MODE", False) else begin_capture(_archive_root, TARGET_DATE_STR, COLLECTION_SETTINGS,
                                     universe_df, technical_df, history_by_symbol, price_source_map, universe_source)
    _capture_context["detail_collection"] = _detail_report
else:
    price_filtered = technical_df[
        (technical_df["Price"] > MIN_PRICE) &
        (technical_df["Average Volume"] > MIN_AVG_VOLUME) &
        (technical_df["Relative Volume"] >= MIN_RELATIVE_VOLUME) &
        (technical_df["Performance (Month)"] > MIN_MONTH_PERFORMANCE) &
        (technical_df["Performance (Week)"] > MIN_WEEK_PERFORMANCE)
    ].copy()

_test_sample_limit = os.environ.get("SCREENER_COMPACT_MAX_CANDIDATES")
_test_sample_total = len(price_filtered)
_test_sample_selected = None
if ARCHIVE_CAPTURE and globals().get("COMPACT_MODE", False) and _test_sample_limit:
    from screener.compact import deterministic_candidate_sample
    _test_sample_limit = int(_test_sample_limit)
    price_filtered = deterministic_candidate_sample(price_filtered, _test_sample_limit)
    _test_sample_selected = len(price_filtered)
    _detail_report["test_sample"] = {
        "limit": _test_sample_limit,
        "eligible_candidates": _test_sample_total,
        "selected_candidates": _test_sample_selected,
        "selection": "stable SHA-256 ticker sample",
    }
    _capture_context["detail_collection"] = _detail_report
    print(f"LIVE TEST sample: {_test_sample_selected}/{_test_sample_total} candidates selected", flush=True)

print(
    f"Stocks proceeding to detailed data collection: "
    f"{len(price_filtered):,}"
)

if price_filtered.empty:
    raise RuntimeError(
        "No stocks passed the price-based filters for the selected session."
    )


# ============================================================
# FUNDAMENTALS, OWNERSHIP, EARNINGS, NEWS, AND CATALYSTS
# ============================================================

OFFERING_WORDS = [
    "offering",
    "registered direct",
    "private placement",
    "at-the-market",
    "shelf registration",
    "warrant",
    "dilution",
]

FDA_WORDS = [
    "fda",
    "pdufa",
    "clinical trial",
    "phase 1",
    "phase 2",
    "phase 3",
    "topline",
    "top-line",
    "drug approval",
]

EARNINGS_WORDS = [
    "earnings",
    "quarter results",
    "quarterly results",
    "revenue",
    "guidance",
    "profit",
]

MA_WORDS = [
    "acquisition",
    "acquire",
    "merger",
    "buyout",
    "strategic alternatives",
]

CONTRACT_WORDS = [
    "contract",
    "award",
    "order",
    "partnership",
    "agreement",
    "customer",
]

ANALYST_WORDS = [
    "upgrade",
    "downgrade",
    "price target",
    "initiates",
    "maintains",
    "rating",
]


def contains_any(text, words):
    haystack = str(text).lower()
    return any(word in haystack for word in words)


def news_company_alias(company_name):
    """Normalize legal suffix truncation without shortening the issuer's core name."""
    name = str(company_name or "").strip()
    name = re.sub(r"\s*\(the\)\s*$", "", name, flags=re.I)
    name = re.sub(r"^the\s+", "", name, flags=re.I)
    # Yahoo names may end at the start of a comma-delimited legal suffix.
    name = re.sub(r",\s*(?:i|in|inc|incorporated|corporation|corp|limited|ltd|plc)\.?\s*$", "", name, flags=re.I)
    alias = re.sub(r"\b(?:incorporated|inc|corporation|corp|limited|ltd|plc)\.?\b", "", name, flags=re.I)
    alias = re.sub(r"[^a-z0-9 ]+", " ", alias.lower())
    return re.sub(r"\s+", " ", alias).strip()


def parse_news_items(raw_items, symbol, company_name=None):
    """Keep direct issuer headlines with dated publication evidence and URL.

    relatedTickers alone is unsafe: live APPS results label Similarweb news
    with APPS as a peer. Such headlines must not set APPS catalyst flags.
    """
    from urllib.parse import urlparse
    alias = news_company_alias(company_name)
    parsed = []
    for item in raw_items or []:
        if not isinstance(item, dict):
            continue
        content = item.get("content") or item
        if not isinstance(content, dict):
            continue
        title = content.get("title") or item.get("title")
        if not title:
            continue
        normalized = re.sub(r"[^a-z0-9 ]+", " ", str(title).lower())
        normalized = re.sub(r"\s+", " ", normalized).strip()
        direct_name = len(alias) >= 5 and re.search(r"\b" + re.escape(alias) + r"\b", normalized)
        direct_symbol = re.search(r"(?:\(|\b(?:NASDAQ|NYSE)\s*:\s*)" + re.escape(symbol) + r"(?:\)|\b)", str(title))
        if not direct_name and not direct_symbol:
            continue
        urls = [content.get("canonicalUrl"), content.get("clickThroughUrl"), item.get("link")]
        url = next((u.get("url") if isinstance(u, dict) else u for u in urls if u), "")
        if not url or urlparse(url).scheme not in {"http", "https"} or not urlparse(url).hostname:
            continue
        published = content.get("pubDate") or content.get("displayTime") or item.get("providerPublishTime") or item.get("pubDate")
        if isinstance(published, (int, float)):
            published = pd.to_datetime(published, unit="s", utc=True, errors="coerce")
        else:
            try:
                if pd.Timestamp(published).tzinfo is None:
                    continue
            except (TypeError, ValueError):
                continue
        timestamp = normalize_timestamp(published)
        if pd.notna(timestamp):
            parsed.append((timestamp, str(title).strip(), url))
    return parsed

try:
    from news_sources import SharedNewsFeeds
except ImportError:
    try:
        from collectors.news_sources import SharedNewsFeeds
    except ImportError:
        SharedNewsFeeds = None
_shared_news_feeds = SharedNewsFeeds(issuer_request_budget=30) if SharedNewsFeeds else None
_issuer_news_recovery_enabled = False
_keyless_news_primary = ARCHIVE_CAPTURE and os.environ.get("SCREENER_KEYLESS_NEWS_PRIMARY", "0") == "1"


def fetch_recent_news(symbol, company_name=None):
    try:
        from news_status import NewsAttempts
    except ModuleNotFoundError:
        try:
            from collectors.news_status import NewsAttempts
        except ModuleNotFoundError:
            # Bundled copy of collectors/news_status.py for standalone Colab.
            from dataclasses import dataclass, field
            from typing import Any


            UNAVAILABLE_NEWS_STATUSES = frozenset({
                "NEWS_SOURCE_FAILED", "NEWS_SOURCE_PARTIAL_NO_MATCH",
                "NEWS_SOURCE_UNVERIFIED", "NEWS_DISABLED",
            })


            @dataclass
            class NewsAttempts:
                enabled: bool = True
                successes: list[str] = field(default_factory=list)
                failures: list[str] = field(default_factory=list)

                def success(self, method: str, items: Any) -> list:
                    """Validate the provider's collection before counting it as a success."""
                    if not isinstance(items, (list, tuple)):
                        raise ValueError("News response is not a collection")
                    if any(not isinstance(item, dict) for item in items):
                        raise ValueError("News response contains malformed items")
                    self.successes.append(method)
                    return list(items)

                def failure(self, method: str) -> None:
                    # Method labels only: never persist credentials or provider error payloads.
                    self.failures.append(method)

                def search_success(self, method: str, search: Any) -> list:
                    # Current yfinance can swallow malformed JSON into response={} even
                    # with raise_errors=True. Inspect its public raw-response property when
                    # available; a legitimate empty search contains an explicit news list.
                    if hasattr(search, "response"):
                        response = search.response
                        if not isinstance(response, dict) or not isinstance(response.get("news"), list):
                            raise ValueError("Yahoo Search response has no valid news collection")
                    return self.success(method, search.news)

                def fields(self, lookback_count: int = 0, count_24h: int = 0) -> dict:
                    if count_24h < 0 or lookback_count < count_24h:
                        raise ValueError("Invalid observed headline counts")
                    if not self.enabled:
                        status = "NEWS_DISABLED"
                    elif lookback_count:
                        status = "EXISTING_SOURCE_PARTIAL" if self.failures else "EXISTING_SOURCE"
                    elif not self.successes:
                        status = "NEWS_SOURCE_FAILED" if self.failures else "NEWS_SOURCE_UNVERIFIED"
                    elif self.failures:
                        status = "NEWS_SOURCE_PARTIAL_NO_MATCH"
                    else:
                        status = "NO_QUALIFYING_NEWS"

                    unavailable = status in UNAVAILABLE_NEWS_STATUSES
                    methods = list(dict.fromkeys(self.successes))
                    methods.extend(f"FAILED:{method}" for method in dict.fromkeys(self.failures))
                    return {
                        "News Status": status,
                        "News Source Method": ", ".join(methods) or "None",
                        "News Count Lookback": None if unavailable else lookback_count,
                        "News Count 24H": None if unavailable else count_24h,
                    }
    try:
        from screener.news_history import (NEWS_HISTORY_COLUMNS, bucket_fields,
                                           eligible_stories, history_start)
    except ModuleNotFoundError:
        # A pasted standalone Colab cell has no repository history helper.
        # Keep its dated current headlines usable; weekly exports need the repo.
        NEWS_HISTORY_COLUMNS = ()
        def history_start(cutoff):
            return cutoff - pd.Timedelta(days=28)
        def bucket_fields(*args, **kwargs):
            return {}
        def eligible_stories(records, cutoff, **kwargs):
            accepted, titles, urls = [], set(), set()
            for record in sorted(records, key=lambda row: pd.Timestamp(row["published_at"]), reverse=True):
                stamp = pd.Timestamp(record["published_at"])
                age = (cutoff.tz_convert(ET).date() - stamp.tz_convert(ET).date()).days
                title, url = record["title"].strip().lower(), record["url"]
                if stamp > cutoff or not 0 <= age <= 7 or title in titles or url in urls:
                    continue
                accepted.append(dict(record, age=age))
                titles.add(title); urls.add(url)
            return accepted
    attempts = NewsAttempts(enabled=ADD_NEWS_AND_CATALYSTS)
    result = {
        "Yahoo Ticker": symbol,
        "News Time": np.nan,
        "News Title": np.nan,
        "News Title 2": np.nan,
        "News Title 3": np.nan,
        "News URL": np.nan,
        "News URL 2": np.nan,
        "News URL 3": np.nan,
        "News Published At": np.nan,
        "News Published At 2": np.nan,
        "News Published At 3": np.nan,
        "News Count 24H": 0,
        "News Count Lookback": 0,
        "Offering/Dilution Flag": False,
        "FDA/Clinical Flag": False,
        "Earnings/Guidance Flag": False,
        "M&A Flag": False,
        "Contract/Partnership Flag": False,
        "Analyst News Flag": False,
        "Catalyst Flags": "",
        "Daily Digest": "",
        "News Source Method": "None",
    }

    result.update({column: None for column in NEWS_HISTORY_COLUMNS if column not in result})

    if not ADD_NEWS_AND_CATALYSTS:
        result.update(attempts.fields())
        return result

    # The keyless combination is additive until broader coverage is measured.
    # An explicit diagnostic setting may run it without the Yahoo fallback.
    if globals().get("_keyless_news_primary", False):
        result.update(attempts.fields())
        return result

    if globals().get("ARCHIVE_CAPTURE", False) and "_news_current_price_symbols" in globals() and symbol not in _news_current_price_symbols:
        result.update(attempts.fields())
        result["News Source Method"] = "Research news deferred"
        return result
    def news_budget_available():
        return "LEGACY_NEWS_STAGE_DEADLINE" not in globals() or time.monotonic() < LEGACY_NEWS_STAGE_DEADLINE
    if not news_budget_available():
        attempts.failure("Yahoo news stage budget")
        result.update(attempts.fields())
        return result

    target_end = pd.Timestamp(
        datetime.combine(
            TARGET_DATE.date(),
            dtime(23, 59, 59),
            tzinfo=ET,
        )
    )
    target_end = min(target_end, pd.Timestamp(NOW_ET))
    lookback_start = history_start(target_end)

    raw_items = []

    try:
        ticker_object = yf.Ticker(symbol)
        raw_items.extend(attempts.success(
            "Ticker.get_news", ticker_object.get_news(count=12, tab="all")
        ))
    except Exception:
        attempts.failure("Ticker.get_news")
        try:
            raw_items.extend(attempts.success("Ticker.news", yf.Ticker(symbol).news))
        except Exception:
            attempts.failure("Ticker.news")

    parsed = parse_news_items(raw_items, symbol, company_name)

    recent_count = sum(
        lookback_start <= timestamp <= target_end
        for timestamp, _, _ in parsed
    )

    if recent_count < 2 and news_budget_available():
        try:
            search_result = yf.Search(
                symbol,
                max_results=1,
                news_count=12,
                lists_count=0,
                include_cb=False,
                include_nav_links=False,
                include_research=False,
                timeout=8,
                raise_errors=True,
            )
            items = attempts.search_success("Yahoo Search ticker", search_result)
            parsed.extend(parse_news_items(items, symbol, company_name))
        except Exception:
            attempts.failure("Yahoo Search ticker")

    recent_count = sum(
        lookback_start <= timestamp <= target_end
        for timestamp, _, _ in parsed
    )

    if (
        recent_count < 2 and news_budget_available() and
        company_name and
        str(company_name).strip() and
        str(company_name).lower() != "nan"
    ):
        try:
            search_result = yf.Search(
                str(company_name),
                max_results=1,
                news_count=12,
                lists_count=0,
                include_cb=False,
                include_nav_links=False,
                include_research=False,
                timeout=8,
                raise_errors=True,
            )
            items = attempts.search_success("Yahoo Search company", search_result)
            parsed.extend(parse_news_items(items, symbol, company_name))
        except Exception:
            attempts.failure("Yahoo Search company")

    # Public feeds are shared across workers; issuer discovery uses an already
    # returned website, never another fundamental lookup or a guessed domain.
    feed_source = globals().get("_shared_news_feeds")
    if feed_source is not None:
        try:
            feed_results = [feed_source.items_for(symbol, company_name)]
            recent_count = sum(lookback_start <= stamp <= target_end for stamp, _, _ in parsed)
            if recent_count < 2 and globals().get("_issuer_news_recovery_enabled", True):
                cached_fundamentals = globals().get("fundamental_cache", {}).get(symbol, {})
                website = cached_fundamentals.get("data", {}).get("Company Website")
                if not isinstance(website, str) or not website.strip():
                    cached_selection = globals().get("selected_cache", {}).get(symbol, {})
                    website = cached_selection.get("data", {}).get("Company Website Enriched")
                feed_results.append(feed_source.issuer_items_for(symbol, company_name, website))
            for feed_result in feed_results:
                for method in feed_result.successes:
                    attempts.success(method, [])
                for method in feed_result.failures:
                    attempts.failure(method)
                parsed.extend(parse_news_items(list(feed_result.items), symbol, company_name))
        except Exception:
            # Feed recovery cannot discard otherwise valid Yahoo evidence.
            attempts.failure("Public RSS recovery")

    # Scan the same source response once for all calendar buckets. Ancillary
    # Title2/3 remain additional current stories, never historical stand-ins.
    history_records = [{"title": title, "url": url, "published_at": stamp.isoformat()}
                       for stamp, title, url in parsed]
    result.update(bucket_fields(history_records, target_end, require_verified=False,
                               empty_status="OBSERVED_SOURCES_NO_MATCH" if attempts.successes else "NEWS_SOURCE_UNVERIFIED"))
    history = eligible_stories(history_records, target_end, require_verified=False)
    recent = [(pd.Timestamp(row["published_at"]), row["title"], row["url"])
              for row in history if row["age"] <= 7]

    if not recent:
        result.update(attempts.fields())
        return result

    titles = [title for _, title, _ in recent[:MAX_NEWS_HEADLINES]]
    urls = [url for _, _, url in recent[:MAX_NEWS_HEADLINES]]
    result["News URL"] = urls[0]
    result["News URL 2"] = urls[1] if len(urls) > 1 else np.nan
    result["News URL 3"] = urls[2] if len(urls) > 2 else np.nan
    result["News Published At"] = recent[0][0].isoformat()
    for slot in range(1, min(len(recent), MAX_NEWS_HEADLINES)):
        result[f"News Published At {slot + 1}"] = recent[slot][0].isoformat()
    result["News Time"] = recent[0][0].strftime(
        "%Y-%m-%d %I:%M %p ET"
    )
    result["News Title"] = titles[0]
    result["News Title 2"] = (
        titles[1] if len(titles) > 1 else np.nan
    )
    result["News Title 3"] = (
        titles[2] if len(titles) > 2 else np.nan
    )
    result["News Count Lookback"] = len(recent)

    day_start = target_end - pd.Timedelta(hours=24)
    result["News Count 24H"] = sum(
        timestamp >= day_start
        for timestamp, _, _ in recent
    )

    combined_titles = " | ".join(
        title for _, title, _ in recent
    )

    result["Offering/Dilution Flag"] = contains_any(
        combined_titles,
        OFFERING_WORDS,
    )
    result["FDA/Clinical Flag"] = contains_any(
        combined_titles,
        FDA_WORDS,
    )
    result["Earnings/Guidance Flag"] = contains_any(
        combined_titles,
        EARNINGS_WORDS,
    )
    result["M&A Flag"] = contains_any(
        combined_titles,
        MA_WORDS,
    )
    result["Contract/Partnership Flag"] = contains_any(
        combined_titles,
        CONTRACT_WORDS,
    )
    result["Analyst News Flag"] = contains_any(
        combined_titles,
        ANALYST_WORDS,
    )

    flags = []
    if result["Offering/Dilution Flag"]:
        flags.append("Offering/Dilution")
    if result["FDA/Clinical Flag"]:
        flags.append("FDA/Clinical")
    if result["Earnings/Guidance Flag"]:
        flags.append("Earnings/Guidance")
    if result["M&A Flag"]:
        flags.append("M&A")
    if result["Contract/Partnership Flag"]:
        flags.append("Contract/Partnership")
    if result["Analyst News Flag"]:
        flags.append("Analyst Action")

    result["Catalyst Flags"] = ", ".join(flags)
    # Daily Digest is filled later by the optional evidence-only Gemini step.
    result.update(attempts.fields(
        lookback_count=len(recent), count_24h=result["News Count 24H"]
    ))
    return result


def latest_earnings_surprise(ticker_object):
    result = {
        "EPS Surprise": np.nan,
        "EPS Estimate Last Report": np.nan,
        "EPS Actual Last Report": np.nan,
        "Last Earnings Report Date": np.nan,
    }

    try:
        earnings_history = ticker_object.get_earnings_history()
        if earnings_history is None or earnings_history.empty:
            return result

        history = earnings_history.copy()
        history.index = pd.to_datetime(history.index)

        if history.index.tz is None:
            history.index = history.index.tz_localize("America/New_York")
        else:
            history.index = history.index.tz_convert("America/New_York")

        target_end = pd.Timestamp(
            datetime.combine(
                TARGET_DATE.date(),
                dtime(23, 59, 59),
                tzinfo=ET,
            )
        )

        history = history[history.index <= target_end]
        if history.empty:
            return result

        row = history.sort_index().iloc[-1]
        report_date = history.sort_index().index[-1]

        result["EPS Surprise"] = safe_percent(row.get("surprisePercent"))
        result["EPS Estimate Last Report"] = safe_number(
            row.get("epsEstimate")
        )
        result["EPS Actual Last Report"] = safe_number(
            row.get("epsActual")
        )
        result["EPS Fiscal Period End"] = report_date.strftime("%Y-%m-%d")
    except Exception:
        pass

    return result


def earnings_estimates(ticker_object):
    result = {
        "EPS Next Q": np.nan,
        "Revenue Estimate Next Q": np.nan,
        "EPS Revisions 30D Net": np.nan,
    }

    try:
        estimate = ticker_object.get_earnings_estimate()
        from field_enrichment import yahoo_current_fy_eps_growth
        current_fy = yahoo_current_fy_eps_growth(estimate)
        result['EPS Growth This Year'] = current_fy.get('value')
        for key in ('status', 'source', 'basis', 'definition'):
            result['EPS Growth This Year ' + key.title()] = current_fy.get(key)
        if estimate is not None and not estimate.empty and "0q" in estimate.index:
            result["EPS Next Q"] = safe_number(
                estimate.loc["0q"].get("avg")
            )
    except Exception:
        pass

    try:
        revenue = ticker_object.get_revenue_estimate()
        if revenue is not None and not revenue.empty and "0q" in revenue.index:
            result["Revenue Estimate Next Q"] = safe_number(
                revenue.loc["0q"].get("avg")
            )
    except Exception:
        pass

    try:
        revisions = ticker_object.get_eps_revisions()
        if revisions is not None and not revisions.empty and "0q" in revisions.index:
            row = revisions.loc["0q"]
            up = safe_number(row.get("upLast30days"))
            down = safe_number(row.get("downLast30days"))
            if pd.notna(up) or pd.notna(down):
                result["EPS Revisions 30D Net"] = (
                    (0 if pd.isna(up) else up) -
                    (0 if pd.isna(down) else down)
                )
    except Exception:
        pass

    return result


def analyst_actions(ticker_object):
    result = {
        "Analyst Target Low": np.nan,
        "Analyst Target Mean": np.nan,
        "Analyst Target High": np.nan,
        "Latest Analyst Action Date": np.nan,
        "Latest Analyst Firm": np.nan,
        "Latest Analyst Action": np.nan,
        "Analyst Actions 30D": 0,
    }

    try:
        targets = ticker_object.get_analyst_price_targets() or {}
        result["Analyst Target Low"] = safe_number(targets.get("low"))
        result["Analyst Target Mean"] = safe_number(targets.get("mean"))
        result["Analyst Target High"] = safe_number(targets.get("high"))
    except Exception:
        pass

    try:
        actions = ticker_object.get_upgrades_downgrades()
        if actions is None or actions.empty:
            return result

        actions = actions.copy()
        actions.index = pd.to_datetime(actions.index)

        if actions.index.tz is None:
            actions.index = actions.index.tz_localize("America/New_York")
        else:
            actions.index = actions.index.tz_convert("America/New_York")

        target_end = pd.Timestamp(
            datetime.combine(
                TARGET_DATE.date(),
                dtime(23, 59, 59),
                tzinfo=ET,
            )
        )
        start_30d = target_end - pd.Timedelta(days=30)

        actions = actions[
            (actions.index <= target_end) &
            (actions.index >= start_30d)
        ]

        result["Analyst Actions 30D"] = len(actions)

        if not actions.empty:
            actions = actions.sort_index()
            latest = actions.iloc[-1]
            latest_date = actions.index[-1]

            result["Latest Analyst Action Date"] = latest_date.strftime(
                "%Y-%m-%d"
            )
            result["Latest Analyst Firm"] = latest.get("Firm", latest.get("firm"))
            result["Latest Analyst Action"] = latest.get(
                "Action",
                latest.get("action"),
            )
    except Exception:
        pass

    return result


def next_earnings_date(info, ticker_object):
    candidates = []

    for key in [
        "earningsTimestamp",
        "earningsTimestampStart",
        "earningsTimestampEnd",
    ]:
        value = info.get(key)
        if isinstance(value, (int, float)):
            timestamp = pd.to_datetime(value, unit="s", utc=True, errors="coerce")
            if pd.notna(timestamp):
                candidates.append(timestamp.tz_convert("America/New_York"))

    try:
        calendar = ticker_object.get_calendar() or {}
        earnings_date = calendar.get("Earnings Date")

        if isinstance(earnings_date, (list, tuple, np.ndarray, pd.Series)):
            values = earnings_date
        else:
            values = [earnings_date]

        for value in values:
            timestamp = normalize_timestamp(value)
            if pd.notna(timestamp):
                candidates.append(timestamp)
    except Exception:
        pass

    if not candidates:
        return np.nan, np.nan

    target_start = pd.Timestamp(
        datetime.combine(
            TARGET_DATE.date(),
            dtime(0, 0),
            tzinfo=ET,
        )
    )

    future_dates = [date for date in candidates if date >= target_start]
    chosen = min(future_dates) if future_dates else max(candidates)

    days_to_earnings = (chosen.date() - TARGET_DATE.date()).days
    return chosen.strftime("%Y-%m-%d"), days_to_earnings


def fetch_company_bundle(symbol):
    base = {"Yahoo Ticker": symbol}

    try:
        if globals().get("COMPACT_MODE", False) and time.monotonic() >= globals().get("COMPACT_FUNDAMENTAL_DEADLINE", float("inf")):
            return {**base, "Fundamental Error": "Compact metadata time budget; resumable catch-up deferred", "Compact Metadata Deferred": True}
        ticker_object = yf.Ticker(symbol)
        info = ticker_object.get_info() or {}
        if globals().get("COMPACT_MODE", False) and not info:
            raise RuntimeError("No usable Yahoo company info")

        float_shares = safe_number(info.get("floatShares"))
        shares_outstanding = safe_number(info.get("sharesOutstanding"))

        effective_float = float_shares

        market_cap = safe_number(info.get("marketCap"))
        price = safe_number(info.get("currentPrice"))
        if pd.isna(price):
            price = safe_number(info.get("regularMarketPrice"))

        if pd.isna(market_cap) and pd.notna(price) and pd.notna(shares_outstanding):
            market_cap = price * shares_outstanding

        earnings_date, days_to_earnings = next_earnings_date(
            info,
            ticker_object,
        )

        base.update(
            {
                "Company": first_value(info, "shortName", "longName"),
                "Company Website": info.get("website"),
                "Sector": info.get("sector"),
                "Industry": info.get("industry"),
                "Country": info.get("country"),
                "Exchange": first_value(
                    info,
                    "fullExchangeName",
                    "exchange",
                ),
                "Market Cap": market_cap,
                "Fundamental Reference Price": price,
                "Shares Outstanding": shares_outstanding,
                "Shares Float": effective_float,
                "Float Is Approximate": False,
                "Float Source": (
                    "Yahoo"
                    if pd.notna(float_shares)
                    else "Missing"
                ),
                "Float %": (
                    effective_float / shares_outstanding * 100
                    if pd.notna(effective_float)
                    and pd.notna(shares_outstanding)
                    and shares_outstanding != 0
                    else np.nan
                ),
                "EPS (ttm)": safe_number(info.get("trailingEps")),
                # Quarterly growth is not an annual EPS-growth estimate.
                "EPS Growth This Year": np.nan,
                "Sales Growth Quarter Over Quarter": safe_percent(
                    info.get("revenueGrowth")
                ),
                # Yahoo's aggregate earnings growth is not diluted EPS growth.
                # Explicit per-share candidates may fill EPS during enrichment.
                "EPS Growth Quarter Over Quarter": np.nan,
                "Earnings Growth Quarter YoY": safe_percent(
                    info.get("earningsQuarterlyGrowth")
                ),
                "Earnings Growth Quarter YoY Source": "Yahoo earningsQuarterlyGrowth; total earnings, not per-share EPS",
                "Sales": safe_number(info.get("totalRevenue")),
                "EV/EBITDA": safe_number(info.get("enterpriseToEbitda")),
                "P/E": safe_number(info.get("trailingPE")),
                "Forward P/E": safe_number(info.get("forwardPE")),
                "Price/Sales": safe_number(
                    info.get("priceToSalesTrailing12Months")
                ),
                "Price/Book": safe_number(info.get("priceToBook")),
                "Enterprise Value": safe_number(info.get("enterpriseValue")),
                "Free Cash Flow": safe_number(info.get("freeCashflow")),
                "Operating Cash Flow": safe_number(info.get("operatingCashflow")),
                "Total Cash": safe_number(info.get("totalCash")),
                "Total Debt": safe_number(info.get("totalDebt")),
                "Insider Ownership": safe_percent(
                    info.get("heldPercentInsiders")
                ),
                "Institutional Ownership": safe_percent(
                    info.get("heldPercentInstitutions")
                ),
                "Short Float": safe_percent(
                    info.get("shortPercentOfFloat")
                ),
                "Short Ratio": safe_number(info.get("shortRatio")),
                "Short Interest": safe_number(info.get("sharesShort")),
                "Short Interest Previous Month": safe_number(
                    info.get("sharesShortPriorMonth")
                ),
                "Current Ratio": safe_number(info.get("currentRatio")),
                "Quick Ratio": safe_number(info.get("quickRatio")),
                "LT Debt/Equity": np.nan,
                "Total Debt/Equity": safe_number(info.get("debtToEquity")) / 100,
                "Gross Margin": safe_percent(info.get("grossMargins")),
                "Operating Margin": safe_percent(info.get("operatingMargins")),
                "Profit Margin": safe_percent(info.get("profitMargins")),
                "Return on Assets": safe_percent(info.get("returnOnAssets")),
                "Return on Equity": safe_percent(info.get("returnOnEquity")),
                "Beta": safe_number(info.get("beta")),
                "Analyst Recom": safe_number(info.get("recommendationMean")),
                "Analyst Count": safe_number(info.get("numberOfAnalystOpinions")),
                "Earnings Date": earnings_date,
                "Days to Earnings": days_to_earnings,
            }
        )

        if globals().get("COMPACT_MODE", False):
            # The existing accepted bulk final enrichment supplies EPS estimates
            # and surprises. Individual analyst-action history is an optional
            # extended field, not part of the requested 72-column export.
            # Keep existing cached values; never invent replacement estimates.
            base["Compact Optional Detail Status"] = "Individual Yahoo EPS/actions deferred to existing bulk final enrichment"
        else:
            base.update(latest_earnings_surprise(ticker_object))
            base.update(earnings_estimates(ticker_object))
            base.update(analyst_actions(ticker_object))

        return base

    except Exception as exc:
        base["Fundamental Error"] = str(exc)[:200]
        return base


# ============================================================
# CACHED YAHOO FUNDAMENTALS
# ============================================================

def migrate_primary_debt_equity_cache_record(record):
    """Primary fundamental cache is Yahoo-only; normalize its legacy percent once."""
    if not isinstance(record, dict) or not isinstance(record.get("data"), dict):
        return False
    if record.get("debt_equity_unit_version") == 2:
        return False
    if "Total Debt/Equity" in record["data"]:
        record["data"]["Total Debt/Equity"] = safe_number(
            record["data"]["Total Debt/Equity"]
        ) / 100
    record["debt_equity_unit_version"] = 2
    return True


def migrate_selected_debt_equity_cache_record(record):
    """Legacy enrichment can mix Yahoo/FMP; discard only the ambiguous ratio."""
    if not isinstance(record, dict) or not isinstance(record.get("data"), dict):
        return False
    if record.get("debt_equity_unit_version") == 2:
        return False
    record["data"].pop("Debt Equity Enriched", None)
    record["debt_equity_unit_version"] = 2
    return True


fundamental_cache = load_pickle_file(
    FUNDAMENTAL_CACHE_FILE,
    {},
)
primary_cache_migrated = False
for cached_record in fundamental_cache.values():
    primary_cache_migrated = migrate_primary_debt_equity_cache_record(cached_record) or primary_cache_migrated
    primary_cache_migrated = migrate_yahoo_quarterly_eps_cache_record(cached_record) or primary_cache_migrated
if primary_cache_migrated:
    save_pickle_file(FUNDAMENTAL_CACHE_FILE, fundamental_cache)
fundamental_cache = migrate_yahoo_label_cache(fundamental_cache)
save_pickle_file(FUNDAMENTAL_CACHE_FILE, fundamental_cache)
fundamental_rows = []
fundamental_fetch_symbols = []
compact_metadata_deferred = []

for symbol in price_filtered["Yahoo Ticker"].tolist():
    record = fundamental_cache.get(symbol)

    if (
        cache_record_is_fresh(
            record,
            CACHE_FUNDAMENTALS_DAYS,
        ) and
        isinstance(record.get("data"), dict) and
        (not globals().get("COMPACT_MODE", False) or "Fundamental Error" not in record["data"])
    ):
        cached_data = dict(record["data"])
        cached_data["Fundamental Cache Status"] = "Cached"
        fundamental_rows.append(cached_data)
    else:
        fundamental_fetch_symbols.append(symbol)

if fundamental_fetch_symbols:
    _compact_gate = globals().get("_YAHOO_CLIENT") if globals().get("COMPACT_MODE", False) else None
    _previous_gate_deadline = _compact_gate.gate.deadline if _compact_gate is not None else None
    if globals().get("COMPACT_MODE", False):
        # Stop admitting HTTP before the hard stage cap; completed rows can
        # proceed and unknown filter inputs remain excluded at publication.
        COMPACT_FUNDAMENTAL_DEADLINE = time.monotonic() + _fundamental_gate_seconds
        if _compact_gate is not None:
            _compact_gate.gate.deadline = COMPACT_FUNDAMENTAL_DEADLINE
    try:
        with ThreadPoolExecutor(
            max_workers=FUNDAMENTAL_WORKERS
        ) as executor:
            future_map = {future: args[0] for future, args in submit_detail_jobs(
                executor, fetch_company_bundle, [(symbol,) for symbol in fundamental_fetch_symbols]).items()}

            for future in tqdm(
                as_completed(future_map),
                total=len(future_map),
                desc="Adding uncached fundamentals",
            ):
                symbol = future_map[future]

                previous_record = fundamental_cache.get(symbol, {})

                try:
                    data = future.result()
                except Exception as exc:
                    data = {
                        "Yahoo Ticker": symbol,
                        "Fundamental Error": str(exc)[:200],
                    }

                fetch_failed = (
                    "Fundamental Error" in data or
                    len(data) <= 2
                )
                if globals().get("COMPACT_MODE", False) and (data.get("Compact Metadata Deferred") or
                    (fetch_failed and time.monotonic() >= COMPACT_FUNDAMENTAL_DEADLINE)):
                    data["Compact Metadata Deferred"] = True
                    compact_metadata_deferred.append(symbol)

                if globals().get("COMPACT_MODE", False) and not fetch_failed:
                    from screener.compact import preserve_deferred_details
                    data = preserve_deferred_details(data, previous_record)

                if (
                    fetch_failed and
                    isinstance(previous_record.get("data"), dict)
                ):
                    data = dict(previous_record["data"])
                    data["Fundamental Cache Status"] = "Stale cache fallback"
                    fundamental_rows.append(data)
                else:
                    data["Fundamental Cache Status"] = "Deferred" if data.get("Compact Metadata Deferred") else "Fresh"
                    fundamental_rows.append(data)
                    if not data.get("Compact Metadata Deferred"):
                        fundamental_cache[symbol] = {
                            "debt_equity_unit_version": 2,
                            "quarterly_eps_definition_version": 1,
                            "updated_at": utc_now_iso(),
                            "data": {
                                key: value
                                for key, value in data.items()
                                if key != "Fundamental Cache Status"
                            },
                        }

                if globals().get("COMPACT_MODE", False) and len(fundamental_rows) % 10 == 0:
                    save_pickle_file(FUNDAMENTAL_CACHE_FILE, fundamental_cache)
                    _research_checkpoint(pd.DataFrame(fundamental_rows))
                    print(f"Saved fundamentals checkpoint: {len(fundamental_rows)} completed rows", flush=True)

    finally:
        if _compact_gate is not None:
            _compact_gate.gate.deadline = _previous_gate_deadline
    save_pickle_file(
        FUNDAMENTAL_CACHE_FILE,
        fundamental_cache,
    )
    if globals().get("COMPACT_MODE", False):
        from screener.compact import atomic_json
        atomic_json(CACHE_DIR / "compact_metadata_catchup.json", {"deferred_symbols": compact_metadata_deferred,
            "status": "PARTIAL" if compact_metadata_deferred else "COMPLETE", "collected_utc": utc_now_iso()})

print(
    f"Fundamentals: "
    f"{len(fundamental_rows) - len(fundamental_fetch_symbols):,} cached, "
    f"{len(fundamental_fetch_symbols):,} refreshed."
)

fundamental_df = pd.DataFrame(fundamental_rows)
result_df = price_filtered.merge(
    fundamental_df,
    on="Yahoo Ticker",
    how="left",
)


# ============================================================
# SAME-SESSION NEWS CACHE WITH SEARCH FALLBACK
# ============================================================

if globals().get("COMPACT_MODE", False):
    _research_checkpoint(result_df)
    _compact_mark_stage("bulk_filters_and_cached_fallbacks", 240, CACHE_DIR / "compact_stage.json")

_news_current_price_symbols = set(result_df.loc[
    result_df["Current Price Filter Match"].fillna(False).astype(bool), "Yahoo Ticker"])
LEGACY_NEWS_STAGE_DEADLINE = time.monotonic() + 300.0

news_cache = load_pickle_file(
    NEWS_CACHE_FILE,
    {},
)
news_rows = []
news_fetch_requests = []

company_lookup = (
    result_df
    .set_index("Yahoo Ticker")["Company"]
    .to_dict()
    if "Company" in result_df.columns
    else {}
)

for symbol in result_df["Yahoo Ticker"].tolist():
    record = news_cache.get(symbol)

    if same_session_cache_record(record) and record.get("news_status_schema_version") == 2:
        cached_data = dict(record["data"])
        cached_data["News Cache Status"] = "Cached same session"
        news_rows.append(cached_data)
    else:
        news_fetch_requests.append(
            (symbol, company_lookup.get(symbol))
        )

if globals().get("COMPACT_MODE", False):
    # Fresh verified news uses the later accepted bulk/issuer pipeline.
    # Retain same-session cached headlines; don't spend another ticker loop.
    news_rows.extend({"Yahoo Ticker": symbol, "News Status": "NEWS_DEFERRED_TO_VERIFIED_STAGE",
                      "News Count 24H": np.nan, "News Count Lookback": np.nan}
                     for symbol, _ in news_fetch_requests)
    news_fetch_requests = []

if news_fetch_requests:
    # Archive rows stay recorded, but daily candidates use the source first.
    # The price-stage flag already includes the unchanged current prefilter.
    if ARCHIVE_CAPTURE:
        _news_priority = result_df.set_index("Yahoo Ticker")["Current Price Filter Match"].to_dict()
        news_fetch_requests.sort(key=lambda item: not bool(_news_priority.get(item[0], False)))
    with ThreadPoolExecutor(
        max_workers=FUNDAMENTAL_WORKERS
    ) as executor:
        future_map = {future: args[0] for future, args in submit_detail_jobs(
            executor, fetch_recent_news, news_fetch_requests).items()}

        for future in tqdm(
            as_completed(future_map),
            total=len(future_map),
            desc="Adding recent news titles",
        ):
            symbol = future_map[future]

            try:
                data = future.result()
            except Exception as exc:
                data = {
                    "Yahoo Ticker": symbol,
                    "News Error": str(exc)[:200],
                    "News Status": "NEWS_SOURCE_FAILED",
                    "News Count 24H": np.nan,
                    "News Count Lookback": np.nan,
                }

            data["News Cache Status"] = "Fresh"
            news_rows.append(data)
            news_cache[symbol] = {
                "news_status_schema_version": 2,
                "updated_at": utc_now_iso(),
                "target_date": TARGET_DATE_STR,
                "data": {
                    key: value
                    for key, value in data.items()
                    if key != "News Cache Status"
                },
            }

    save_pickle_file(
        NEWS_CACHE_FILE,
        news_cache,
    )

news_df = pd.DataFrame(news_rows)
if not news_df.empty:
    result_df = result_df.merge(
        news_df,
        on="Yahoo Ticker",
        how="left",
    )

# ============================================================
# SEC EDGAR FALLBACK FUNDAMENTALS AND FILING CATALYSTS
# ============================================================

SEC_HEADERS = {
    "User-Agent": SEC_USER_AGENT,
    "Accept-Encoding": "gzip, deflate",
}

try:
    from sec_request_limiter import SecRequestClient
except ImportError:
    try:
        from collectors.sec_request_limiter import SecRequestClient
    except ImportError:
        SecRequestClient = None
_SEC_HTTP = SecRequestClient(requests) if SecRequestClient is not None else None

def load_sec_ticker_map():
    try:
        response = (globals().get("_SEC_HTTP") or requests).get(
            "https://www.sec.gov/files/company_tickers.json",
            headers=SEC_HEADERS,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()

        rows = []
        for item in payload.values():
            ticker = output_symbol(item.get("ticker", ""))
            if not ticker:
                continue
            rows.append(
                {
                    "Ticker": ticker,
                    "SEC CIK": int(item["cik_str"]),
                    "SEC Company": item.get("title"),
                }
            )

        return (
            pd.DataFrame(rows)
            .drop_duplicates("Ticker")
            .set_index("Ticker")
            .to_dict("index")
        )
    except Exception as exc:
        print(f"SEC ticker map unavailable: {exc}")
        return {}


def sec_ticker_map_is_valid(data):
    """A recent timestamp cannot make an empty or malformed identity map usable."""
    if not isinstance(data, dict) or not data:
        return False
    for ticker, record in data.items():
        if not isinstance(ticker, str) or not ticker.strip() or not isinstance(record, dict):
            return False
        value = record.get("SEC CIK")
        if isinstance(value, (bool, np.bool_)):
            return False
        try:
            cik = int(value)
            if cik <= 0 or cik >= 10**10 or cik != float(value):
                return False
        except (TypeError, ValueError, OverflowError):
            return False
    return True


sec_ticker_map_cache = load_pickle_file(
    SEC_TICKER_MAP_CACHE_FILE,
    {},
)

if (
    USE_SEC_FALLBACK and
    sec_ticker_map_is_valid(sec_ticker_map_cache.get("data") if isinstance(sec_ticker_map_cache, dict) else None) and
    cache_record_is_fresh(
        sec_ticker_map_cache,
        CACHE_SEC_DAYS,
    )
):
    SEC_TICKER_MAP = sec_ticker_map_cache["data"]
else:
    SEC_TICKER_MAP = (
        load_sec_ticker_map()
        if USE_SEC_FALLBACK
        else {}
    )
    if SEC_TICKER_MAP:
        save_pickle_file(
            SEC_TICKER_MAP_CACHE_FILE,
            {
                "updated_at": utc_now_iso(),
                "data": SEC_TICKER_MAP,
            },
        )


import datetime as _sec_dt

def _sec_fact_date(s): return _sec_dt.date.fromisoformat(s)
def _sec_period_days(r):return (_sec_fact_date(r['end'])-_sec_fact_date(r['start'])).days+1

def sec_ttm_sales(payload, target_date=None):
    target_date = target_date if target_date is not None else TARGET_DATE.date()
    cutoff = target_date.isoformat() if hasattr(target_date, "isoformat") else str(target_date)[:10]
    tags = ['RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax']
    for tag in tags:
        records=[r for r in payload.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).get('USD',[]) if r.get('start') and r.get('end') and r.get('filed','9999')<=cutoff and r.get('form') in ['10-K','10-K/A','10-Q','10-Q/A']]
        if not records: continue
        # Latest filing for each exact interval; reject conflicts rather than guess.
        groups={}
        for r in records: groups.setdefault((r['start'],r['end']),[]).append(r)
        canonical=[]
        for interval, rows in groups.items():
            last=max(r['filed'] for r in rows); current=[r for r in rows if r['filed']==last]
            if len({r['val'] for r in current})!=1: continue
            canonical.append(current[-1])
        annuals=[r for r in canonical if 350<=_sec_period_days(r)<=380]
        if not annuals:continue
        annual=max(annuals,key=lambda r:r['end'])
        ytds=[r for r in canonical if r['start']==(_sec_fact_date(annual['end'])+_sec_dt.timedelta(days=1)).isoformat() and 60<=_sec_period_days(r)<=300]
        if not ytds:continue # A fiscal year-only case needs separate freshness validation.
        current=max(ytds,key=lambda r:r['end'])
        if not 0 <= (_sec_fact_date(cutoff) - _sec_fact_date(current['end'])).days <= 200: continue
        prior=[r for r in canonical if r['start']==annual['start'] and abs(_sec_period_days(r)-_sec_period_days(current))<=7 and 350<=(_sec_fact_date(current['end'])-_sec_fact_date(r['end'])).days<=380]
        if len(prior)!=1:continue
        prior=prior[0]
        return dict(value=annual['val']+current['val']-prior['val'],tag=tag,unit='USD',method='prior_fiscal_year + current_YTD - prior_comparable_YTD',start=(_sec_fact_date(prior['end'])+_sec_dt.timedelta(days=1)).isoformat(),end=current['end'],filed=max(annual['filed'],current['filed'],prior['filed']),source_url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(payload.get('cik',0)):010}.json",components=dict(prior_fiscal_year=annual,current_YTD=current,prior_comparable_YTD=prior))
    return None


def latest_sec_fact(companyfacts, namespaces, tags, preferred_units):
    facts_root = companyfacts.get("facts", {})

    for namespace in namespaces:
        namespace_facts = facts_root.get(namespace, {})

        for tag in tags:
            fact = namespace_facts.get(tag, {})
            units = fact.get("units", {})

            for unit in preferred_units:
                records = units.get(unit, [])
                usable = []

                for record in records:
                    filed = pd.to_datetime(
                        record.get("filed"),
                        errors="coerce",
                    )
                    end = pd.to_datetime(
                        record.get("end"),
                        errors="coerce",
                    )
                    value = safe_number(record.get("val"))

                    if pd.isna(filed) or filed.date() > TARGET_DATE.date():
                        continue
                    if pd.isna(value):
                        continue

                    usable.append(
                        (
                            end if pd.notna(end) else filed,
                            filed,
                            value,
                            record.get("form"),
                        )
                    )

                if usable:
                    usable.sort(key=lambda item: (item[0], item[1]))
                    end, filed, value, form = usable[-1]
                    return value, str(end.date()), form

    return np.nan, np.nan, np.nan


def fetch_sec_bundle(symbol, need_facts=True):
    base = {
        "Yahoo Ticker": symbol,
        "SEC Data Available": False,
        "SEC Facts Complete": False,
        "SEC CIK": np.nan,
        "SEC Company": np.nan,
        "SEC SIC": np.nan,
        "SEC SIC Description": np.nan,
        "SEC Quick Ratio Evidence": None,
        "SEC LT Debt/Equity Evidence": None,
        "SEC EPS Fiscal Transition Evidence": None,
        "SEC Shares Outstanding": np.nan,
        "SEC Shares Outstanding Basis": np.nan,
        "SEC Shares Outstanding As Of": np.nan,
        "SEC Shares Outstanding Filed": np.nan,
        "SEC Shares Outstanding Status": np.nan,
        "SEC Sales Latest": np.nan,
        "SEC Sales TTM Period End": np.nan,
        "SEC Sales TTM Filed": np.nan,
        "SEC Sales TTM Source URL": np.nan,
        "SEC Net Income Latest": np.nan,
        "SEC Cash Latest": np.nan,
        "SEC Total Debt Latest": np.nan,
        "Latest SEC Filing Date": np.nan,
        "Latest SEC Filing Form": np.nan,
        "Latest SEC Filing URL": np.nan,
        "SEC Foreign Issuer Flag": False,
    }

    lookup = SEC_TICKER_MAP.get(output_symbol(symbol))
    if not lookup:
        return base

    cik = int(lookup["SEC CIK"])
    cik_padded = f"{cik:010d}"
    base["SEC CIK"] = cik
    base["SEC Company"] = lookup.get("SEC Company")

    if need_facts:
        try:
            facts_response = (globals().get("_SEC_HTTP") or requests).get(
                f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json",
                headers=SEC_HEADERS,
                timeout=35,
            )

            if facts_response.ok:
                companyfacts = facts_response.json()
                if output_symbol(symbol) == "LFCR":
                    from sec_fiscal_eps import sec_fiscal_transition_eps
                    fiscal_candidate = sec_fiscal_transition_eps(companyfacts, TARGET_DATE.date().isoformat(), "LFCR")
                    base["SEC EPS Fiscal Transition Evidence"] = {
                        "candidate": fiscal_candidate,
                        "metadata": {"source_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json", "fetched_at": utc_now_iso(), "source_asof": fiscal_candidate.get("end")},
                    }
                try:
                    from sec_fields import sec_quick_ratio, sec_long_term_debt_equity
                    quick_candidate = sec_quick_ratio(companyfacts, TARGET_DATE.date().isoformat())
                    base["SEC Quick Ratio Evidence"] = {
                        "candidate": quick_candidate,
                        "metadata": {
                            "source_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json",
                            "fetched_at": utc_now_iso(),
                            "source_asof": quick_candidate.get("period_end"),
                            "filed": quick_candidate.get("filed"),
                        },
                    }
                    debt_candidate = sec_long_term_debt_equity(companyfacts, TARGET_DATE.date().isoformat())
                    base["SEC LT Debt/Equity Evidence"] = {
                        "candidate": debt_candidate,
                        "metadata": {
                            "source_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json",
                            "fetched_at": utc_now_iso(),
                            "source_asof": debt_candidate.get("period_end"),
                            "filed": debt_candidate.get("filed"),
                        },
                    }
                except ImportError:
                    pass
                base["SEC Data Available"] = True
                base["SEC Facts Complete"] = True

                try:
                    from ownership_fields import sec_outstanding_shares
                    share_candidate = sec_outstanding_shares(companyfacts, TARGET_DATE.date())
                except ImportError:
                    share_candidate = {"value": np.nan, "status": "SHARE_HELPER_UNAVAILABLE"}
                shares = safe_number(share_candidate.get("value"))
                base["SEC Shares Outstanding Basis"] = share_candidate.get("basis")
                base["SEC Shares Outstanding As Of"] = share_candidate.get("as_of")
                base["SEC Shares Outstanding Filed"] = share_candidate.get("filed")
                base["SEC Shares Outstanding Status"] = share_candidate.get("status")
                sales_ttm = sec_ttm_sales(companyfacts, TARGET_DATE.date())
                sales = sales_ttm["value"] if sales_ttm else np.nan
                if sales_ttm:
                    base["SEC Sales TTM Period End"] = sales_ttm["end"]
                    base["SEC Sales TTM Filed"] = sales_ttm["filed"]
                    base["SEC Sales TTM Source URL"] = sales_ttm["source_url"]
                net_income, _, _ = latest_sec_fact(
                    companyfacts,
                    ["us-gaap"],
                    ["NetIncomeLoss", "ProfitLoss"],
                    ["USD"],
                )
                cash, _, _ = latest_sec_fact(
                    companyfacts,
                    ["us-gaap"],
                    [
                        "CashAndCashEquivalentsAtCarryingValue",
                        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
                    ],
                    ["USD"],
                )
                debt_noncurrent, _, _ = latest_sec_fact(
                    companyfacts,
                    ["us-gaap"],
                    [
                        "LongTermDebtNoncurrent",
                        "LongTermDebtAndFinanceLeaseObligationsNoncurrent",
                    ],
                    ["USD"],
                )
                debt_current, _, _ = latest_sec_fact(
                    companyfacts,
                    ["us-gaap"],
                    [
                        "LongTermDebtCurrent",
                        "LongTermDebtAndFinanceLeaseObligationsCurrent",
                        "ShortTermBorrowings",
                    ],
                    ["USD"],
                )

                total_debt = np.nan
                debt_values = [
                    value
                    for value in [
                        debt_noncurrent,
                        debt_current,
                    ]
                    if pd.notna(value)
                ]
                if debt_values:
                    total_debt = sum(debt_values)

                base.update(
                    {
                        "SEC Shares Outstanding": shares,
                        "SEC Sales Latest": sales,
                        "SEC Net Income Latest": net_income,
                        "SEC Cash Latest": cash,
                        "SEC Total Debt Latest": total_debt,
                    }
                )
        except Exception:
            pass

    try:
        submissions_response = (globals().get("_SEC_HTTP") or requests).get(
            f"https://data.sec.gov/submissions/CIK{cik_padded}.json",
            headers=SEC_HEADERS,
            timeout=35,
        )

        if submissions_response.ok:
            base["SEC Data Available"] = True
            submissions = submissions_response.json()
            base["SEC SIC"] = safe_number(submissions.get("sic"))
            base["SEC SIC Description"] = submissions.get("sicDescription")
            recent = submissions.get(
                "filings",
                {},
            ).get(
                "recent",
                {},
            )
            recent_df = pd.DataFrame(recent)

            if (
                not recent_df.empty and
                "filingDate" in recent_df.columns
            ):
                recent_df["filingDate"] = pd.to_datetime(
                    recent_df["filingDate"],
                    errors="coerce",
                )
                recent_df = recent_df[
                    recent_df["filingDate"].notna() &
                    (
                        recent_df["filingDate"].dt.date
                        <= TARGET_DATE.date()
                    )
                ].copy()

                if not recent_df.empty:
                    recent_df = recent_df.sort_values(
                        "filingDate",
                        ascending=False,
                    )
                    latest = recent_df.iloc[0]
                    accession = str(
                        latest.get(
                            "accessionNumber",
                            "",
                        )
                    )
                    accession_clean = accession.replace("-", "")
                    primary_document = str(
                        latest.get(
                            "primaryDocument",
                            "",
                        )
                    )

                    base["Latest SEC Filing Date"] = latest[
                        "filingDate"
                    ].strftime("%Y-%m-%d")
                    base["Latest SEC Filing Form"] = latest.get(
                        "form"
                    )

                    if accession_clean and primary_document:
                        base["Latest SEC Filing URL"] = (
                            f"https://www.sec.gov/Archives/edgar/data/"
                            f"{cik}/{accession_clean}/{primary_document}"
                        )

                    forms = (
                        recent_df["form"]
                        .astype(str)
                        .str.upper()
                    )
                    base["SEC Foreign Issuer Flag"] = bool(
                        forms.str.match(
                            r"^(20-F|20-F/A|40-F|40-F/A|6-K|6-K/A)$"
                        ).any()
                    )
    except Exception:
        pass

    time.sleep(0.10)
    return base


# ============================================================
# CACHED SEC FALLBACK FOR SIZE AND FOREIGN-ISSUER CHECKS
# ============================================================

for sec_required_column in [
    "Company",
    "Country",
    "Market Cap",
    "Shares Outstanding",
    "Sales",
    "Total Cash",
    "Total Debt",
]:
    if sec_required_column not in result_df.columns:
        result_df[sec_required_column] = np.nan

sec_cache = load_pickle_file(
    SEC_CACHE_FILE,
    {},
)
sec_rows = []
sec_fetch_symbols = []

if USE_SEC_FALLBACK and SEC_TICKER_MAP:
    sec_candidates = result_df[
        (
            result_df[
                [
                    "Company",
                    "Market Cap",
                    "Shares Outstanding",
                    "Sales",
                ]
            ].isna().any(axis=1)
        ) |
        result_df["Country"].isna() |
        result_df["Yahoo Ticker"].eq("LFCR")
    ][
        [
            "Yahoo Ticker",
            "Company",
            "Market Cap",
            "Shares Outstanding",
            "Sales",
        ]
    ].drop_duplicates("Yahoo Ticker")

    sec_fetch_requests = []

    for _, candidate in sec_candidates.iterrows():
        symbol = candidate["Yahoo Ticker"]
        need_facts = bool(
            pd.isna(candidate["Company"]) or
            pd.isna(candidate["Market Cap"]) or
            pd.isna(candidate["Shares Outstanding"]) or
            pd.isna(candidate["Sales"]) or
            output_symbol(symbol) == "LFCR"
        )
        record = sec_cache.get(symbol)

        record_is_usable = (
            cache_record_is_fresh(
                record,
                CACHE_SEC_DAYS,
            ) and
            record.get("schema_version") in (3, 4) and
            (output_symbol(symbol) != "LFCR" or record.get("schema_version") == 4) and
            isinstance(record.get("data"), dict) and
            (
                not need_facts or
                bool(record.get("facts_complete", False))
            )
        )

        if record_is_usable:
            try:
                from ownership_fields import sanitize_sec_share_cache
                cached_data = sanitize_sec_share_cache(record["data"])
            except ImportError:
                cached_data = dict(record["data"])
                cached_data["SEC Shares Outstanding"] = np.nan
            cached_data["SEC Cache Status"] = "Cached"
            sec_rows.append(cached_data)
        else:
            sec_fetch_requests.append(
                (symbol, need_facts)
            )

    if globals().get("COMPACT_MODE", False):
        # Reuse valid SEC fallback records; new per-stock fundamentals are a
        # separate cold catch-up. Unknown country/cap cannot pass final filters.
        print(f"Compact SEC fallback: {len(sec_fetch_requests)} uncached rows deferred", flush=True)
        sec_fetch_requests = []
    if sec_fetch_requests:
        print(
            f"Refreshing SEC fallback for "
            f"{len(sec_fetch_requests):,} candidates."
        )

        with ThreadPoolExecutor(
            max_workers=SEC_WORKERS
        ) as executor:
            future_map = {
                executor.submit(
                    fetch_sec_bundle,
                    symbol,
                    need_facts,
                ): (symbol, need_facts)
                for symbol, need_facts in sec_fetch_requests
            }

            for future in tqdm(
                as_completed(future_map),
                total=len(future_map),
                desc="SEC identity and size backup",
            ):
                symbol, need_facts = future_map[future]

                try:
                    data = future.result()
                except Exception:
                    data = {
                        "Yahoo Ticker": symbol,
                        "SEC Facts Complete": False,
                    }

                data["SEC Cache Status"] = "Fresh"
                sec_rows.append(data)
                sec_cache[symbol] = {
                    "schema_version": 4,
                    "updated_at": utc_now_iso(),
                    "facts_complete": bool(
                        data.get("SEC Facts Complete", False)
                    ),
                    "data": {
                        key: value
                        for key, value in data.items()
                        if key != "SEC Cache Status"
                    },
                }

        save_pickle_file(
            SEC_CACHE_FILE,
            sec_cache,
        )

    print(
        f"SEC fallback: "
        f"{len(sec_rows) - len(sec_fetch_requests):,} cached, "
        f"{len(sec_fetch_requests):,} refreshed."
    )

if sec_rows:
    sec_df = (
        pd.DataFrame(sec_rows)
        .drop_duplicates("Yahoo Ticker", keep="last")
    )
    result_df = result_df.merge(
        sec_df,
        on="Yahoo Ticker",
        how="left",
    )
else:
    sec_df = pd.DataFrame(columns=["Yahoo Ticker"])

for required_column in [
    "SEC Company",
    "SEC Shares Outstanding",
    "SEC Sales Latest",
    "SEC Sales TTM Period End",
    "SEC Sales TTM Filed",
    "SEC Sales TTM Source URL",
    "SEC Cash Latest",
    "SEC Total Debt Latest",
    "SEC Foreign Issuer Flag",
    "SEC Data Available",
    "SEC Facts Complete",
]:
    if required_column not in result_df.columns:
        result_df[required_column] = np.nan

result_df["Company"] = result_df["Company"].fillna(
    result_df["SEC Company"]
)
result_df["Shares Outstanding"] = result_df[
    "Shares Outstanding"
].fillna(result_df["SEC Shares Outstanding"])
result_df["Sales Source"] = np.where(result_df["Sales"].notna(), "Yahoo", "Missing")
sec_sales_fill_mask = result_df["Sales"].isna() & result_df["SEC Sales Latest"].notna()
result_df.loc[sec_sales_fill_mask, "Sales"] = result_df.loc[sec_sales_fill_mask, "SEC Sales Latest"]
result_df.loc[sec_sales_fill_mask, "Sales Source"] = "SEC TTM"
result_df["Sales Period End"] = result_df["SEC Sales TTM Period End"].where(sec_sales_fill_mask)
result_df["Sales Filed"] = result_df["SEC Sales TTM Filed"].where(sec_sales_fill_mask)
result_df["Sales Source URL"] = result_df["SEC Sales TTM Source URL"].where(sec_sales_fill_mask)
result_df["Total Cash"] = result_df["Total Cash"].fillna(
    result_df["SEC Cash Latest"]
)
result_df["Total Debt"] = result_df["Total Debt"].fillna(
    result_df["SEC Total Debt Latest"]
)

result_df["Market Cap Source"] = np.where(
    result_df["Market Cap"].notna(),
    "Yahoo",
    "Missing",
)

sec_market_cap_mask = (
    result_df["Market Cap"].isna() &
    result_df["Shares Outstanding"].notna() &
    result_df["Price"].notna()
)

result_df.loc[sec_market_cap_mask, "Market Cap"] = (
    result_df.loc[sec_market_cap_mask, "Shares Outstanding"] *
    result_df.loc[sec_market_cap_mask, "Price"]
)
result_df.loc[sec_market_cap_mask, "Market Cap Source"] = (
    "Shares Outstanding x Price"
)

if "Fundamental Reference Price" not in result_df.columns:
    result_df["Fundamental Reference Price"] = np.nan

reference_price_adjusted_market_cap = (
    result_df["Market Cap"] *
    result_df["Price"] /
    result_df["Fundamental Reference Price"].replace(0, np.nan)
)

use_reference_price_adjustment = (
    result_df["Shares Outstanding"].isna() &
    result_df["Market Cap"].notna() &
    result_df["Price"].notna() &
    result_df["Fundamental Reference Price"].notna()
)

result_df.loc[
    use_reference_price_adjustment,
    "Market Cap",
] = reference_price_adjusted_market_cap[
    use_reference_price_adjustment
]
result_df.loc[
    use_reference_price_adjustment,
    "Market Cap Source",
] = "Yahoo Market Cap Adjusted for Daily Price"

daily_calculated_market_cap = (
    result_df["Shares Outstanding"] *
    result_df["Price"]
)

market_cap_difference = (
    (result_df["Market Cap"] - daily_calculated_market_cap).abs() /
    daily_calculated_market_cap.replace(0, np.nan)
)

use_daily_calculated_market_cap = (
    daily_calculated_market_cap.notna() &
    (
        result_df["Market Cap"].isna() |
        (market_cap_difference > 0.20)
    )
)

result_df.loc[
    use_daily_calculated_market_cap,
    "Market Cap",
] = daily_calculated_market_cap[
    use_daily_calculated_market_cap
]
result_df.loc[
    use_daily_calculated_market_cap,
    "Market Cap Source",
] = "Daily Price x Shares Outstanding"


# Tested float shares must be applied before the existing float filter.
try:
    from ownership_fields import annotate_ownership_sources
    result_df = annotate_ownership_sources(result_df, fundamental_cache, sec_cache)
except ImportError:
    pass
_tested_enrichment = None
try:
    from field_enrichment import TestedEnrichment
    _tested_enrichment = TestedEnrichment(
        TARGET_DATE, NOW_ET, CACHE_DIR,
        os.environ.get("SCREENER_EVIDENCE_DIR", str(RESULTS_DIR / "source_snapshots")),
        market_close=MARKET_CLOSE_ET,
    )
    result_df = _tested_enrichment.apply_tradingview(result_df, float_only=True)
    from ownership_fields import apply_current_share_basis
    result_df = apply_current_share_basis(result_df, _tested_enrichment)
    from sec_share_snapshots import apply_share_exceptions
    result_df = apply_share_exceptions(result_df, _tested_enrichment)
except ImportError:
    # Standalone Colab copies still run with their original free-source fallbacks.
    print("Tested-field module unavailable; using existing collector sources.")
except Exception as exc:
    print(f"Tested float enrichment unavailable: {type(exc).__name__}")

# ============================================================
# FINAL U.S. SMALL-CAP FILTER
# ============================================================

for required_column in [
    "Company",
    "Country",
    "Market Cap",
    "Market Cap Source",
    "Shares Outstanding",
    "Shares Float",
    "Float Source",
    "Analyst Target Mean",
    "Short Interest",
    "Short Interest Previous Month",
    "SEC Foreign Issuer Flag",
]:
    if required_column not in result_df.columns:
        result_df[required_column] = np.nan

universe_merge_columns = [
    column
    for column in [
        "Yahoo Ticker",
        "Ticker",
        "Security Name",
        "Prefilter Exchange",
        "Current Prefilter Match",
        "Listing Retrieved At UTC",
    ]
    if column in universe_df.columns
]

if universe_merge_columns:
    result_df = result_df.merge(
        universe_df[
            universe_merge_columns
        ].drop_duplicates("Yahoo Ticker"),
        on="Yahoo Ticker",
        how="left",
        suffixes=("", "_Universe"),
    )

if "Security Name" in result_df.columns:
    result_df["Company"] = result_df["Company"].fillna(
        result_df["Security Name"]
    )

if "Prefilter Exchange" in result_df.columns:
    result_df["Listing Exchange"] = result_df["Prefilter Exchange"]
    if "Exchange" not in result_df.columns:
        result_df["Exchange"] = np.nan
    result_df["Exchange"] = result_df["Exchange"].fillna(
        result_df["Prefilter Exchange"]
    )

country_text = (
    result_df["Country"]
    .fillna("")
    .astype(str)
    .str.strip()
    .str.lower()
)

security_name_text = (
    result_df.get(
        "Security Name",
        pd.Series("", index=result_df.index),
    )
    .fillna("")
    .astype(str)
    .str.upper()
)

foreign_name_pattern = (
    r"\b(ADR|ADS|AMERICAN DEPOSITARY|"
    r"ORDINARY SHARE|ORDINARY SHARES|"
    r"FOREIGN SHARE|FOREIGN SHARES)\b"
)

result_df["Foreign Name Flag"] = security_name_text.str.contains(
    foreign_name_pattern,
    regex=True,
    na=False,
)

result_df["Foreign Country Flag"] = (
    country_text.ne("") &
    ~country_text.isin(
        ["united states", "usa", "us"]
    )
)

result_df["SEC Foreign Issuer Flag"] = (
    result_df["SEC Foreign Issuer Flag"]
    .fillna(False)
    .astype(bool)
)

result_df["Foreign Issuer Flag"] = (
    result_df["Foreign Name Flag"] |
    result_df["Foreign Country Flag"] |
    result_df["SEC Foreign Issuer Flag"]
)

result_df["Foreign Check"] = np.select(
    [
        result_df["Foreign Issuer Flag"],
        country_text.isin(["united states", "usa", "us"]),
        result_df["SEC Data Available"].fillna(False).astype(bool),
    ],
    [
        "Foreign - Excluded",
        "USA Verified",
        "No Foreign Evidence",
    ],
    default="No Foreign Evidence",
)

result_df["Market Cap Verified"] = result_df["Market Cap"].notna()
result_df["Float Verified"] = result_df["Shares Float"].notna()

if ARCHIVE_CAPTURE:
    for _name, _profile in [("Current", CURRENT_PROFILE), ("Expanded", EXPANDED_PROFILE)]:
        _mask, _reasons = evaluate_filters(result_df, _profile)
        if _name == "Current":
            _mask &= result_df["Current Price Filter Match"].fillna(False)
            _reasons.loc[~result_df["Current Prefilter Match"].fillna(False)] += ";yahoo_prefilter"
        result_df[f"{_name} Preliminary Match"] = _mask
        result_df[f"{_name} Filter Match"] = _mask
        result_df[f"{_name} Filter Exclusion Reasons"] = _reasons.str.strip(";")
    # Spend existing bounded enrichment budgets on current candidates first.
    result_df = result_df.sort_values(["Current Preliminary Match", "Expanded Preliminary Match"],
                                     ascending=[False, False], kind="stable").reset_index(drop=True)
else:
    market_cap_in_range = result_df["Market Cap"].between(
        MIN_MARKET_CAP,
        MAX_MARKET_CAP,
        inclusive="both",
    )
    float_in_range_or_missing = (
        result_df["Shares Float"].isna() |
        result_df["Shares Float"].between(MIN_FLOAT, MAX_FLOAT, inclusive="both")
    )
    final_mask = (~result_df["Foreign Issuer Flag"] & market_cap_in_range & float_in_range_or_missing)
    result_df = result_df[final_mask].copy()

result_df["Float Status"] = np.where(
    result_df["Shares Float"].isna(),
    "Float Unavailable",
    "Float Verified In Range",
)

result_df["Size Status"] = np.where(result_df["Current Filter Match"],
    "Market Cap Verified In Range", "Archive - See Profile Eligibility") if ARCHIVE_CAPTURE else "Market Cap Verified In Range"

print(
    f"Final U.S. small-cap results: {len(result_df):,}"
)

if result_df.empty:
    raise RuntimeError(
        "No stocks passed the final U.S. small-cap filters."
    )


# ============================================================
# POST-SELECTION SECTOR / INDUSTRY ENRICHMENT
# ============================================================

def sic_to_sector(sic_value):
    """Map SEC SIC codes to broad market sectors."""
    sic = safe_number(sic_value)
    if pd.isna(sic):
        return np.nan

    sic = int(sic)

    if 100 <= sic <= 999:
        return "Basic Materials"
    if 1000 <= sic <= 1499:
        return "Energy"
    if 1500 <= sic <= 1799:
        return "Industrials"
    if 2000 <= sic <= 2399:
        return "Consumer Defensive"
    if 2400 <= sic <= 2799:
        return "Industrials"
    if 2800 <= sic <= 2899:
        return "Healthcare"
    if 2900 <= sic <= 2999:
        return "Energy"
    if 3000 <= sic <= 3999:
        return "Industrials"
    if 4000 <= sic <= 4999:
        return "Industrials"
    if 5000 <= sic <= 5199:
        return "Consumer Cyclical"
    if 5200 <= sic <= 5999:
        return "Consumer Cyclical"
    if 6000 <= sic <= 6799:
        return "Financial Services"
    if 7000 <= sic <= 7399:
        return "Technology"
    if 7400 <= sic <= 7999:
        return "Consumer Cyclical"
    if 8000 <= sic <= 8099:
        return "Healthcare"
    if 8100 <= sic <= 8999:
        return "Industrials"
    if 9100 <= sic <= 9999:
        return "Industrials"

    return np.nan


def fetch_sector_industry(symbol):
    result = {
        "Yahoo Ticker": symbol,
        "Sector Enriched": np.nan,
        "Industry Enriched": np.nan,
        "Sector Source": np.nan,
        "SEC SIC Enriched": np.nan,
        "SEC SIC Description Enriched": np.nan,
    }

    # First retry Yahoo only for this final selected ticker.
    try:
        info = yf.Ticker(symbol).get_info() or {}
        sector = info.get("sector")
        industry = info.get("industry")

        if sector:
            result["Sector Enriched"] = sector
            result["Sector Source"] = "Yahoo Retry"
        if industry:
            result["Industry Enriched"] = industry

        if sector or industry:
            return result
    except Exception:
        pass

    # SEC submissions provide SIC and SIC description without an API key.
    lookup = SEC_TICKER_MAP.get(output_symbol(symbol))
    if not lookup:
        return result

    try:
        cik = int(lookup["SEC CIK"])
        response = (globals().get("_SEC_HTTP") or requests).get(
            f"https://data.sec.gov/submissions/CIK{cik:010d}.json",
            headers=SEC_HEADERS,
            timeout=30,
        )

        if response.ok:
            submissions = response.json()
            sic = safe_number(submissions.get("sic"))
            sic_description = submissions.get("sicDescription")

            result["SEC SIC Enriched"] = sic
            result["SEC SIC Description Enriched"] = sic_description

            broad_sector = sic_to_sector(sic)
            if pd.notna(broad_sector):
                result["Sector Enriched"] = broad_sector
                result["Sector Source"] = "SEC SIC"

            if sic_description:
                result["Industry Enriched"] = sic_description
    except Exception:
        pass

    time.sleep(0.08)
    return result


for column in ["Sector", "Industry"]:
    if column not in result_df.columns:
        result_df[column] = np.nan

sector_cache = load_pickle_file(SECTOR_CACHE_FILE, {})
sector_rows = []
sector_fetch_symbols = []

missing_sector_mask = (
    result_df["Sector"].isna() |
    result_df["Industry"].isna()
)

for symbol in result_df.loc[
    missing_sector_mask,
    "Yahoo Ticker",
].drop_duplicates().tolist():
    record = sector_cache.get(symbol)

    # Cache only successful sector/industry results.
    if (
        cache_record_is_fresh(record, 30) and
        isinstance(record.get("data"), dict) and
        (
            pd.notna(record["data"].get("Sector Enriched")) or
            pd.notna(record["data"].get("Industry Enriched"))
        )
    ):
        sector_rows.append(dict(record["data"]))
    else:
        sector_fetch_symbols.append(symbol)

if globals().get("COMPACT_MODE", False):
    print(f"Compact sector fallback: {len(sector_fetch_symbols)} uncached rows deferred", flush=True)
    sector_fetch_symbols = []
if sector_fetch_symbols:
    with ThreadPoolExecutor(max_workers=FUNDAMENTAL_WORKERS) as executor:
        future_map = {future: args[0] for future, args in submit_detail_jobs(
            executor, fetch_sector_industry, [(symbol,) for symbol in sector_fetch_symbols]).items()}

        for future in tqdm(
            as_completed(future_map),
            total=len(future_map),
            desc="Filling missing sector and industry",
        ):
            symbol = future_map[future]
            try:
                data = future.result()
            except Exception:
                data = {"Yahoo Ticker": symbol}

            sector_rows.append(data)

            # Never cache a blank result. It will be retried next run.
            if (
                pd.notna(data.get("Sector Enriched")) or
                pd.notna(data.get("Industry Enriched"))
            ):
                sector_cache[symbol] = {
                    "updated_at": utc_now_iso(),
                    "data": data,
                }

    save_pickle_file(SECTOR_CACHE_FILE, sector_cache)

if sector_rows:
    sector_df = (
        pd.DataFrame(sector_rows)
        .drop_duplicates("Yahoo Ticker", keep="last")
    )

    result_df = result_df.merge(
        sector_df,
        on="Yahoo Ticker",
        how="left",
    )

    result_df["Sector"] = result_df["Sector"].fillna(
        result_df["Sector Enriched"]
    )
    result_df["Industry"] = result_df["Industry"].fillna(
        result_df["Industry Enriched"]
    )

    if "Sector Source" not in result_df.columns:
        result_df["Sector Source"] = np.nan

    result_df["Sector Source"] = np.where(
        result_df["Sector Source"].notna(),
        result_df["Sector Source"],
        np.where(
            result_df["Sector"].notna(),
            "Yahoo Fundamental",
            "Unavailable",
        ),
    )
else:
    result_df["Sector Source"] = np.where(
        result_df["Sector"].notna(),
        "Yahoo Fundamental",
        "Unavailable",
    )

print(
    "Sector coverage after enrichment: "
    f"{result_df['Sector'].notna().mean() * 100:.1f}%"
)
print(
    "Industry coverage after enrichment: "
    f"{result_df['Industry'].notna().mean() * 100:.1f}%"
)


# ============================================================
# POST-SELECTION FLOAT / EARNINGS / NEWS / FINANCIAL ENRICHMENT
# ============================================================

def first_valid(mapping, keys, default=np.nan):
    if not isinstance(mapping, dict):
        return default
    for key in keys:
        value = mapping.get(key)
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return default


def fmp_get(endpoint, params=None):
    if not FMP_API_KEY:
        return None

    request_params = dict(params or {})
    request_params["apikey"] = FMP_API_KEY

    try:
        response = requests.get(
            f"{FMP_BASE_URL}/{endpoint.lstrip('/')}",
            params=request_params,
            timeout=FMP_TIMEOUT_SECONDS,
        )
        if not response.ok:
            return None

        payload = response.json()
        if isinstance(payload, dict) and (
            payload.get("Error Message") or
            payload.get("error")
        ):
            return None
        return payload
    except Exception:
        return None


def first_payload_row(payload):
    if isinstance(payload, list):
        return payload[0] if payload else {}
    if isinstance(payload, dict):
        return payload
    return {}


def normalize_date_string(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return np.nan
    try:
        timestamp = pd.Timestamp(value)
        if timestamp.tzinfo is not None:
            timestamp = timestamp.tz_convert("America/New_York")
        return timestamp.strftime("%Y-%m-%d")
    except Exception:
        return np.nan


def yahoo_earnings_retry(ticker_object):
    result = {
        "Earnings Date Enriched": np.nan,
        "Days to Earnings Enriched": np.nan,
        "Last Earnings Date Enriched": np.nan,
        "Earnings Source Enriched": np.nan,
    }

    try:
        dates = ticker_object.get_earnings_dates(limit=12)
        if dates is None or dates.empty:
            return result

        frame = dates.copy()
        frame.index = pd.to_datetime(frame.index, errors="coerce")
        frame = frame[frame.index.notna()]
        if frame.empty:
            return result

        index = frame.index
        if getattr(index, "tz", None) is None:
            index = index.tz_localize(
                "America/New_York",
                ambiguous="NaT",
                nonexistent="shift_forward",
            )
        else:
            index = index.tz_convert("America/New_York")

        target = pd.Timestamp(TARGET_DATE).tz_localize(
            "America/New_York"
        )
        future_dates = index[index.normalize() >= target.normalize()]
        past_dates = index[index.normalize() < target.normalize()]

        if len(future_dates):
            next_date = future_dates.min()
            result["Earnings Date Enriched"] = next_date.strftime(
                "%Y-%m-%d"
            )
            result["Days to Earnings Enriched"] = int(
                (next_date.normalize() - target.normalize()).days
            )

        if len(past_dates):
            result["Last Earnings Date Enriched"] = (
                past_dates.max().strftime("%Y-%m-%d")
            )

        if (
            pd.notna(result["Earnings Date Enriched"]) or
            pd.notna(result["Last Earnings Date Enriched"])
        ):
            result["Earnings Source Enriched"] = "Yahoo Earnings Retry"
    except Exception:
        pass

    return result


def fetch_selected_enrichment(symbol):
    result = {
        "Yahoo Ticker": symbol,
        "Company Website Enriched": np.nan,
        "Shares Float Enriched": np.nan,
        "Float Source Enriched": np.nan,
        "Float Date Enriched": np.nan,
        "Shares Outstanding Enriched": np.nan,
        "Earnings Date Enriched": np.nan,
        "Days to Earnings Enriched": np.nan,
        "Last Earnings Date Enriched": np.nan,
        "Earnings Source Enriched": np.nan,
        "Sales Enriched": np.nan,
        "Sales Source Enriched": np.nan,
        "EPS TTM Enriched": np.nan,
        "Gross Margin Enriched": np.nan,
        "Operating Margin Enriched": np.nan,
        "Profit Margin Enriched": np.nan,
        "Total Debt Enriched": np.nan,
        "Total Cash Enriched": np.nan,
        "Operating Cash Flow Enriched": np.nan,
        "Free Cash Flow Enriched": np.nan,
        "Current Ratio Enriched": np.nan,
        "Quick Ratio Enriched": np.nan,
        "Debt Equity Enriched": np.nan,
        "Sales Growth QoQ Enriched": np.nan,
        "Financial Source Enriched": np.nan,
    }

    ticker_object = yf.Ticker(symbol)

    # Yahoo retry for slow/missing company fields.
    try:
        info = ticker_object.get_info() or {}
        result["Company Website Enriched"] = info.get("website")

        float_value = safe_number(info.get("floatShares"))
        if pd.notna(float_value):
            result["Shares Float Enriched"] = float_value
            result["Float Source Enriched"] = "Yahoo Retry"
            result["Float Date Enriched"] = TARGET_DATE_STR

        result["Shares Outstanding Enriched"] = safe_number(
            info.get("sharesOutstanding")
        )
        result["Sales Enriched"] = safe_number(info.get("totalRevenue"))
        if pd.notna(result["Sales Enriched"]):
            result["Sales Source Enriched"] = "Yahoo Retry"
        result["EPS TTM Enriched"] = safe_number(info.get("trailingEps"))
        result["Gross Margin Enriched"] = safe_percent(
            info.get("grossMargins")
        )
        result["Operating Margin Enriched"] = safe_percent(
            info.get("operatingMargins")
        )
        result["Profit Margin Enriched"] = safe_percent(
            info.get("profitMargins")
        )
        result["Total Debt Enriched"] = safe_number(
            info.get("totalDebt")
        )
        result["Total Cash Enriched"] = safe_number(
            info.get("totalCash")
        )
        result["Operating Cash Flow Enriched"] = safe_number(
            info.get("operatingCashflow")
        )
        result["Free Cash Flow Enriched"] = safe_number(
            info.get("freeCashflow")
        )
        result["Current Ratio Enriched"] = safe_number(
            info.get("currentRatio")
        )
        result["Quick Ratio Enriched"] = safe_number(
            info.get("quickRatio")
        )
        result["Debt Equity Enriched"] = safe_number(
            info.get("debtToEquity")
        ) / 100
        result["Sales Growth QoQ Enriched"] = safe_percent(
            info.get("revenueGrowth")
        )

        if any(
            pd.notna(result[key])
            for key in [
                "Sales Enriched",
                "EPS TTM Enriched",
                "Gross Margin Enriched",
                "Operating Margin Enriched",
                "Profit Margin Enriched",
                "Total Debt Enriched",
                "Total Cash Enriched",
            ]
        ):
            result["Financial Source Enriched"] = "Yahoo Retry"
    except Exception:
        pass

    earnings_retry = yahoo_earnings_retry(ticker_object)
    result.update(earnings_retry)

    # Optional FMP exact float fallback.
    if FMP_API_KEY and pd.isna(result["Shares Float Enriched"]):
        float_payload = fmp_get(
            "shares-float",
            {"symbol": output_symbol(symbol)},
        )
        float_row = first_payload_row(float_payload)
        fmp_float = safe_number(
            first_valid(
                float_row,
                ["floatShares", "float", "freeFloatShares"],
            )
        )
        if pd.notna(fmp_float):
            result["Shares Float Enriched"] = fmp_float
            result["Float Source Enriched"] = "FMP"
            result["Float Date Enriched"] = normalize_date_string(
                first_valid(
                    float_row,
                    ["date", "reportedDate", "updatedAt"],
                    TARGET_DATE_STR,
                )
            )

        if pd.isna(result["Shares Outstanding Enriched"]):
            result["Shares Outstanding Enriched"] = safe_number(
                first_valid(
                    float_row,
                    [
                        "outstandingShares",
                        "sharesOutstanding",
                    ],
                )
            )

    # Optional standardized FMP trailing-twelve-month statements.
    if FMP_API_KEY:
        income_row = first_payload_row(
            fmp_get(
                "income-statement-ttm",
                {"symbol": output_symbol(symbol)},
            )
        )
        balance_row = first_payload_row(
            fmp_get(
                "balance-sheet-statement-ttm",
                {"symbol": output_symbol(symbol)},
            )
        )
        cash_row = first_payload_row(
            fmp_get(
                "cash-flow-statement-ttm",
                {"symbol": output_symbol(symbol)},
            )
        )
        ratio_row = first_payload_row(
            fmp_get(
                "ratios-ttm",
                {"symbol": output_symbol(symbol)},
            )
        )
        growth_row = first_payload_row(
            fmp_get(
                "income-statement-growth",
                {
                    "symbol": output_symbol(symbol),
                    "limit": 1,
                },
            )
        )

        fmp_values = {
            "Sales Enriched": safe_number(
                first_valid(
                    income_row,
                    ["revenue", "revenueTTM"],
                )
            ),
            "EPS TTM Enriched": safe_number(
                first_valid(
                    income_row,
                    ["epsDiluted", "eps", "epsDilutedTTM"],
                )
            ),
            "Gross Margin Enriched": safe_percent(
                first_valid(
                    ratio_row,
                    [
                        "grossProfitMarginTTM",
                        "grossProfitMargin",
                    ],
                )
            ),
            "Operating Margin Enriched": safe_percent(
                first_valid(
                    ratio_row,
                    [
                        "operatingProfitMarginTTM",
                        "operatingProfitMargin",
                    ],
                )
            ),
            "Profit Margin Enriched": safe_percent(
                first_valid(
                    ratio_row,
                    [
                        "netProfitMarginTTM",
                        "netProfitMargin",
                    ],
                )
            ),
            "Total Debt Enriched": safe_number(
                first_valid(
                    balance_row,
                    ["totalDebt", "totalDebtTTM"],
                )
            ),
            "Total Cash Enriched": safe_number(
                first_valid(
                    balance_row,
                    [
                        "cashAndCashEquivalents",
                        "cashAndCashEquivalentsTTM",
                        "cashAndShortTermInvestments",
                    ],
                )
            ),
            "Operating Cash Flow Enriched": safe_number(
                first_valid(
                    cash_row,
                    [
                        "operatingCashFlow",
                        "operatingCashFlowTTM",
                        "netCashProvidedByOperatingActivities",
                    ],
                )
            ),
            "Free Cash Flow Enriched": safe_number(
                first_valid(
                    cash_row,
                    ["freeCashFlow", "freeCashFlowTTM"],
                )
            ),
            "Current Ratio Enriched": safe_number(
                first_valid(
                    ratio_row,
                    ["currentRatioTTM", "currentRatio"],
                )
            ),
            "Quick Ratio Enriched": safe_number(
                first_valid(
                    ratio_row,
                    ["quickRatioTTM", "quickRatio"],
                )
            ),
            "Debt Equity Enriched": safe_number(
                first_valid(
                    ratio_row,
                    [
                        "debtToEquityRatioTTM",
                        "debtEquityRatioTTM",
                        "debtToEquityRatio",
                    ],
                )
            ),
            "Sales Growth QoQ Enriched": safe_percent(
                first_valid(
                    growth_row,
                    [
                        "growthRevenue",
                        "revenueGrowth",
                    ],
                )
            ),
        }

        fmp_used = False
        for key, value in fmp_values.items():
            if pd.isna(result.get(key)) and pd.notna(value):
                result[key] = value
                if key == "Sales Enriched":
                    result["Sales Source Enriched"] = "FMP TTM"
                fmp_used = True

        if fmp_used:
            result["Financial Source Enriched"] = "FMP TTM"

    return result


def build_fmp_earnings_map(symbols):
    if not FMP_API_KEY:
        return {}

    start_date = (
        pd.Timestamp(TARGET_DATE) - pd.Timedelta(days=7)
    ).strftime("%Y-%m-%d")
    end_date = (
        pd.Timestamp(TARGET_DATE) + pd.Timedelta(days=120)
    ).strftime("%Y-%m-%d")

    cache = load_pickle_file(FMP_EARNINGS_CACHE_FILE, {})
    cache_key = f"{start_date}_{end_date}"

    if (
        isinstance(cache, dict) and
        cache.get("cache_key") == cache_key and
        cache.get("updated_session") == TARGET_DATE_STR and
        isinstance(cache.get("data"), list)
    ):
        payload = cache["data"]
    else:
        payload = fmp_get(
            "earnings-calendar",
            {
                "from": start_date,
                "to": end_date,
            },
        )
        if not isinstance(payload, list):
            payload = []
        if payload:
            save_pickle_file(
                FMP_EARNINGS_CACHE_FILE,
                {
                    "cache_key": cache_key,
                    "updated_session": TARGET_DATE_STR,
                    "data": payload,
                },
            )

    wanted = {output_symbol(symbol) for symbol in symbols}
    earnings_map = {}

    for row in payload:
        if not isinstance(row, dict):
            continue

        symbol = str(
            first_valid(row, ["symbol", "ticker"], "")
        ).upper()
        if symbol not in wanted:
            continue

        event_date = normalize_date_string(
            first_valid(row, ["date", "fiscalDateEnding"])
        )
        if pd.isna(event_date):
            continue

        event_timestamp = pd.Timestamp(event_date)
        target_timestamp = pd.Timestamp(TARGET_DATE_STR)

        record = earnings_map.setdefault(
            symbol,
            {
                "future": [],
                "past": [],
            },
        )
        if event_timestamp >= target_timestamp:
            record["future"].append(event_date)
        else:
            record["past"].append(event_date)

    return earnings_map


for column in [
    "Shares Float",
    "Float Source",
    "Shares Outstanding",
    "Earnings Date",
    "Days to Earnings",
    "Last Earnings Report Date",
    "Sales",
    "EPS (ttm)",
    "Gross Margin",
    "Operating Margin",
    "Profit Margin",
    "Total Debt",
    "Total Cash",
    "Operating Cash Flow",
    "Free Cash Flow",
    "Current Ratio",
    "Quick Ratio",
    "Total Debt/Equity",
    "Sales Growth Quarter Over Quarter",
    "News Title",
]:
    if column not in result_df.columns:
        result_df[column] = np.nan

selected_cache = load_pickle_file(
    SELECTED_ENRICHMENT_CACHE_FILE,
    {},
)
selected_cache_migrated = False
for cached_record in selected_cache.values():
    selected_cache_migrated = migrate_selected_debt_equity_cache_record(cached_record) or selected_cache_migrated
if selected_cache_migrated:
    save_pickle_file(SELECTED_ENRICHMENT_CACHE_FILE, selected_cache)
enrichment_rows = []
fetch_symbols = []

slow_field_pairs = {
    "Shares Float": "Shares Float Enriched",
    "Float Source": "Float Source Enriched",
    "Shares Outstanding": "Shares Outstanding Enriched",
    "Sales": "Sales Enriched",
    "EPS (ttm)": "EPS TTM Enriched",
    "Gross Margin": "Gross Margin Enriched",
    "Operating Margin": "Operating Margin Enriched",
    "Profit Margin": "Profit Margin Enriched",
    "Total Debt": "Total Debt Enriched",
    "Total Cash": "Total Cash Enriched",
    "Operating Cash Flow": "Operating Cash Flow Enriched",
    "Free Cash Flow": "Free Cash Flow Enriched",
    "Current Ratio": "Current Ratio Enriched",
    "Quick Ratio": "Quick Ratio Enriched",
    "Total Debt/Equity": "Debt Equity Enriched",
    "Sales Growth Quarter Over Quarter": "Sales Growth QoQ Enriched",
}

for symbol in result_df["Yahoo Ticker"].drop_duplicates().tolist():
    record = selected_cache.get(symbol)
    cached_data = (
        record.get("data", {})
        if isinstance(record, dict)
        else {}
    )

    if (
        cache_record_is_fresh(record, 7) and
        isinstance(cached_data, dict) and
        any(
            pd.notna(value)
            for key, value in cached_data.items()
            if key != "Yahoo Ticker"
        )
    ):
        enrichment_rows.append(dict(cached_data))

    row = result_df.loc[
        result_df["Yahoo Ticker"] == symbol
    ].iloc[0]

    needs_slow_data = any(
        pd.isna(row.get(destination)) and
        pd.isna(cached_data.get(source))
        for destination, source in slow_field_pairs.items()
    )

    # Earnings and news blanks are retried each completed session.
    needs_earnings = (
        pd.isna(row.get("Earnings Date")) or
        pd.isna(row.get("Last Earnings Report Date"))
    )
    needs_news = pd.isna(row.get("News Title"))

    if needs_slow_data or needs_earnings or needs_news:
        fetch_symbols.append(symbol)

if globals().get("COMPACT_MODE", False):
    print(f"Compact individual fallback: {len(fetch_symbols)} rows deferred to accepted bulk enrichment", flush=True)
    fetch_symbols = []
if fetch_symbols:
    with ThreadPoolExecutor(
        max_workers=FMP_WORKERS if FMP_API_KEY else FUNDAMENTAL_WORKERS
    ) as executor:
        future_map = {future: args[0] for future, args in submit_detail_jobs(
            executor, fetch_selected_enrichment, [(symbol,) for symbol in fetch_symbols]).items()}

        for future in tqdm(
            as_completed(future_map),
            total=len(future_map),
            desc="Filling missing selected-ticker fields",
        ):
            symbol = future_map[future]
            try:
                data = future.result()
            except Exception:
                data = {"Yahoo Ticker": symbol}

            enrichment_rows.append(data)

            slow_data = {
                key: value
                for key, value in data.items()
                if key not in {
                    "Earnings Date Enriched",
                    "Days to Earnings Enriched",
                    "Last Earnings Date Enriched",
                    "Earnings Source Enriched",
                }
            }

            # Save only successful values. Blank values are retried later.
            if any(
                pd.notna(value)
                for key, value in slow_data.items()
                if key != "Yahoo Ticker"
            ):
                selected_cache[symbol] = {
                    "debt_equity_unit_version": 2,
                    "updated_at": utc_now_iso(),
                    "data": slow_data,
                }

    save_pickle_file(
        SELECTED_ENRICHMENT_CACHE_FILE,
        selected_cache,
    )

if enrichment_rows:
    enrichment_df = (
        pd.DataFrame(enrichment_rows)
        .drop_duplicates("Yahoo Ticker", keep="last")
    )
    result_df = result_df.merge(
        enrichment_df,
        on="Yahoo Ticker",
        how="left",
    )

    for destination, source in slow_field_pairs.items():
        if source in result_df.columns:
            if destination == "Sales":
                sales_retry_mask = result_df[destination].isna() & result_df[source].notna()
                result_df.loc[sales_retry_mask, "Sales Source"] = result_df.get(
                    "Sales Source Enriched", pd.Series("Selected enrichment (provider unverified)", index=result_df.index)
                ).fillna("Selected enrichment (provider unverified)").loc[sales_retry_mask]
            result_df[destination] = result_df[destination].fillna(
                result_df[source]
            )

    if "Float Date Enriched" in result_df.columns:
        result_df["Float Date"] = result_df.get(
            "Float Date",
            pd.Series(np.nan, index=result_df.index),
        ).fillna(result_df["Float Date Enriched"])

    if "Earnings Date Enriched" in result_df.columns:
        result_df["Earnings Date"] = result_df[
            "Earnings Date"
        ].fillna(result_df["Earnings Date Enriched"])

    if "Days to Earnings Enriched" in result_df.columns:
        result_df["Days to Earnings"] = result_df[
            "Days to Earnings"
        ].fillna(result_df["Days to Earnings Enriched"])

    if "Last Earnings Date Enriched" in result_df.columns:
        result_df["Last Earnings Report Date"] = result_df[
            "Last Earnings Report Date"
        ].fillna(result_df["Last Earnings Date Enriched"])

    result_df["Earnings Source"] = result_df.get(
        "Earnings Source",
        pd.Series(np.nan, index=result_df.index),
    )
    if "Earnings Source Enriched" in result_df.columns:
        result_df["Earnings Source"] = result_df[
            "Earnings Source"
        ].fillna(result_df["Earnings Source Enriched"])

    result_df["Financial Data Source"] = result_df.get(
        "Financial Data Source",
        pd.Series(np.nan, index=result_df.index),
    )
    if "Financial Source Enriched" in result_df.columns:
        result_df["Financial Data Source"] = result_df[
            "Financial Data Source"
        ].fillna(result_df["Financial Source Enriched"])

# Apply FMP earnings calendar as a final date fallback.
fmp_earnings_map = build_fmp_earnings_map(
    result_df["Yahoo Ticker"].tolist()
)

if fmp_earnings_map:
    for index, row in result_df.iterrows():
        symbol = output_symbol(row["Yahoo Ticker"])
        record = fmp_earnings_map.get(symbol)
        if not record:
            continue

        if pd.isna(row.get("Earnings Date")) and record["future"]:
            next_date = min(record["future"])
            result_df.at[index, "Earnings Date"] = next_date
            result_df.at[index, "Days to Earnings"] = int(
                (
                    pd.Timestamp(next_date) -
                    pd.Timestamp(TARGET_DATE_STR)
                ).days
            )
            result_df.at[index, "Earnings Source"] = "FMP Calendar"

        if (
            pd.isna(row.get("Last Earnings Report Date")) and
            record["past"]
        ):
            result_df.at[
                index,
                "Last Earnings Report Date",
            ] = max(record["past"])
            if pd.isna(result_df.at[index, "Earnings Source"]):
                result_df.at[index, "Earnings Source"] = "FMP Calendar"

# Collect verified current news for every current candidate, including rows
# that already have cached articles. New adverse headlines must still be checked.
if ADD_NEWS_AND_CATALYSTS and ARCHIVE_CAPTURE:
    if globals().get("COMPACT_MODE", False):
        _research_checkpoint(result_df)
        _compact_mark_stage("verified_news", RESEARCH_NEWS_SECONDS + 60, CACHE_DIR / "compact_stage.json")
    try:
        from collectors.keyless_fields import enrich_keyless_news, checkpoint as _source_checkpoint
        _news_groups = {
            "Offering/Dilution Flag": (OFFERING_WORDS, "Offering/Dilution"),
            "FDA/Clinical Flag": (FDA_WORDS, "FDA/Clinical"),
            "Earnings/Guidance Flag": (EARNINGS_WORDS, "Earnings/Guidance"),
            "M&A Flag": (MA_WORDS, "M&A"),
            "Contract/Partnership Flag": (CONTRACT_WORDS, "Contract/Partnership"),
            "Analyst News Flag": (ANALYST_WORDS, "Analyst Action"),
        }
        result_df, _news_stage_report = enrich_keyless_news(
            result_df, cache_dir=CACHE_DIR, cutoff=SOURCE_SNAPSHOT_CUTOFF,
            keyword_groups=_news_groups,
            stage_seconds=RESEARCH_NEWS_SECONDS + 60, max_elapsed_seconds=RESEARCH_NEWS_SECONDS,
            request_limit=RESEARCH_NEWS_REQUESTS,
            min_interval_seconds=float(os.getenv("SCREENER_RESEARCH_NEWS_SPACING", ".5")) if RESEARCH_MODE else .2,
            provider_request_caps={
                "newsdata": int(os.getenv("SCREENER_RESEARCH_NEWSDATA_CAP", "20")),
                "alpaca": int(os.getenv("SCREENER_RESEARCH_ALPACA_NEWS_CAP", "8")),
            } if RESEARCH_MODE else None,
            include_all_rows=RESEARCH_MODE,
            on_checkpoint=_research_checkpoint if RESEARCH_MODE else None,
        )
        _source_checkpoint(CACHE_DIR / "keyless_news_report.json", _news_stage_report)
    except Exception as exc:
        print(f"Keyless news stage unavailable: {type(exc).__name__}", flush=True)
        _current_news_mask = result_df["Current Filter Match"].fillna(False).astype(bool)
        result_df.loc[_current_news_mask, "News Keyless Status"] = "stage_failed"
        result_df.loc[_current_news_mask, "News Coverage Scope"] = "unverified"

missing_news_symbols = result_df.loc[
    result_df["News Title"].isna() & (
        result_df["Current Filter Match"].fillna(False).astype(bool)
        if ARCHIVE_CAPTURE else True
    ),
    "Yahoo Ticker",
].drop_duplicates().tolist()

if not ARCHIVE_CAPTURE:
    # Retry missing news after final selection. The existing function already
    # uses ticker news, Yahoo Search by symbol, and company-name search.


    if ADD_NEWS_AND_CATALYSTS and missing_news_symbols:
        # Reserve the bounded issuer-discovery budget for missing final selections.
        _issuer_news_recovery_enabled = True
        retry_company_lookup = result_df.set_index("Yahoo Ticker")["Company"].to_dict()
        retry_news_rows = []
        with ThreadPoolExecutor(max_workers=FUNDAMENTAL_WORKERS) as executor:
            future_map = {future: args[0] for future, args in submit_detail_jobs(
                executor, fetch_recent_news,
                [(symbol, retry_company_lookup.get(symbol)) for symbol in missing_news_symbols]).items()}
            for future in tqdm(
                as_completed(future_map),
                total=len(future_map),
                desc="Retrying missing selected-ticker news",
            ):
                symbol = future_map[future]
                try:
                    retry_news_rows.append(future.result())
                except Exception:
                    retry_news_rows.append(
                        {"Yahoo Ticker": symbol}
                    )

        if retry_news_rows:
            retry_news_df = (
                pd.DataFrame(retry_news_rows)
                .drop_duplicates("Yahoo Ticker", keep="last")
            )
            result_df = result_df.merge(
                retry_news_df,
                on="Yahoo Ticker",
                how="left",
                suffixes=("", " Retry"),
            )

            news_retry_fields = [
                "News Time",
                "News Title",
                "News Title 2",
                "News Title 3",
                "News Count 24H",
                "News Count Lookback",
                "Daily Digest",
                "Catalyst Flags",
                "Offering/Dilution Flag",
                "FDA/Clinical Flag",
                "Earnings/Guidance Flag",
                "M&A Flag",
                "Contract/Partnership Flag",
                "Analyst News Flag",
                "News Source Method",
                "News Status",
                "News URL", "News URL 2", "News URL 3", "News Published At",
                "News Published At 2", "News Published At 3",
            ]
            try:
                from screener.news_history import NEWS_HISTORY_COLUMNS
            except ModuleNotFoundError:
                NEWS_HISTORY_COLUMNS = ()
            news_retry_fields = list(dict.fromkeys(news_retry_fields + list(NEWS_HISTORY_COLUMNS)))
            retry_success = result_df["News Title"].isna() & (
                result_df.get("News Title Retry", pd.Series(np.nan, index=result_df.index)).notna()
                | result_df.get("News Status Retry", pd.Series("", index=result_df.index)).eq("NO_QUALIFYING_NEWS")
            )
            for column in news_retry_fields:
                retry_column = f"{column} Retry"
                if retry_column not in result_df.columns:
                    continue
                if column not in result_df.columns:
                    result_df[column] = np.nan
                if result_df[retry_column].dtype == object and result_df[column].dtype != object:
                    result_df[column] = result_df[column].astype(object)
                use_retry = retry_success
                if column.startswith(("News 2w", "News 3w", "News 4w")):
                    use_retry = result_df[column].isna() & result_df[retry_column].notna()
                result_df.loc[use_retry, column] = result_df.loc[use_retry, retry_column]
            result_df = result_df.drop(columns=[f"{column} Retry" for column in news_retry_fields], errors="ignore")


# Calculate beta locally from adjusted daily closing returns against QQQ.
def calculate_local_beta(symbol, benchmark_returns):
    frame = history_by_symbol.get(symbol)
    if frame is None or frame.empty or "Close" not in frame.columns:
        return np.nan

    stock_close = pd.to_numeric(
        frame["Close"],
        errors="coerce",
    ).dropna()
    stock_returns = stock_close.pct_change().dropna()

    aligned = pd.concat(
        [
            stock_returns.rename("stock"),
            benchmark_returns.rename("benchmark"),
        ],
        axis=1,
        join="inner",
    ).dropna().tail(252)

    if len(aligned) < 60:
        return np.nan

    benchmark_variance = aligned["benchmark"].var(ddof=1)
    if pd.isna(benchmark_variance) or benchmark_variance == 0:
        return np.nan

    covariance = aligned["stock"].cov(aligned["benchmark"])
    return covariance / benchmark_variance


try:
    qqq_beta_history = yf.download(
        "QQQ",
        start=(
            pd.Timestamp(TARGET_DATE) -
            pd.Timedelta(days=500)
        ).strftime("%Y-%m-%d"),
        end=(
            pd.Timestamp(TARGET_DATE) +
            pd.Timedelta(days=2)
        ).strftime("%Y-%m-%d"),
        progress=False,
        auto_adjust=True,
        threads=False,
    )

    if isinstance(qqq_beta_history.columns, pd.MultiIndex):
        if "QQQ" in qqq_beta_history.columns.get_level_values(1):
            qqq_beta_history = qqq_beta_history.xs(
                "QQQ",
                axis=1,
                level=1,
            )
        elif "QQQ" in qqq_beta_history.columns.get_level_values(0):
            qqq_beta_history = qqq_beta_history["QQQ"]

    qqq_beta_close = pd.to_numeric(
        qqq_beta_history["Close"],
        errors="coerce",
    ).dropna()
    qqq_beta_returns = qqq_beta_close.pct_change().dropna()

    result_df["Beta Calculated"] = result_df[
        "Yahoo Ticker"
    ].map(
        lambda symbol: calculate_local_beta(
            symbol,
            qqq_beta_returns,
        )
    )

    # Keep Yahoo's provider beta in the Finviz-comparable Beta field.
    # The separately retained short-window QQQ calculation uses a different
    # benchmark and period, so it must not overwrite the provider value.
    result_df["Beta Source"] = np.where(
        result_df["Beta"].notna(),
        "Yahoo provider beta",
        "Unavailable",
    )
except Exception:
    result_df["Beta Calculated"] = np.nan
    result_df["Beta Source"] = np.where(
        result_df["Beta"].notna(),
        "Yahoo",
        "Unavailable",
    )

# Recalculate float checks after enrichment. A known out-of-range float is
# removed; unknown float remains allowed and clearly marked.
result_df["Float Verified"] = result_df["Shares Float"].notna()
if ARCHIVE_CAPTURE:
    for _name, _profile in [("Current", CURRENT_PROFILE), ("Expanded", EXPANDED_PROFILE)]:
        _float_ok = float_mask(result_df, _profile)
        result_df[f"{_name} Filter Match"] = result_df[f"{_name} Preliminary Match"] & _float_ok
        result_df.loc[~_float_ok, f"{_name} Filter Exclusion Reasons"] += ";float_after_enrichment"
else:
    result_df = result_df[
        result_df["Shares Float"].isna() |
        result_df["Shares Float"].between(MIN_FLOAT, MAX_FLOAT, inclusive="both")
    ].copy()

result_df["Float Status"] = np.where(
    result_df["Shares Float"].isna(),
    "Float Unavailable",
    "Float Verified In Range",
)

if globals().get("COMPACT_MODE", False) and not globals().get("RESEARCH_MODE", False):
    # Keep all price-qualified candidates until the later share/float recovery.
    # An early missing float must neither pass publication nor prevent recovery.
    _compact_price_mask, _compact_price_reasons = evaluate_filters(result_df, CURRENT_PROFILE, stage="price")
    _compact_price_mask &= result_df["Current Price Filter Match"].fillna(False).astype(bool)
    from screener.compact import atomic_json as _compact_atomic_json
    _compact_atomic_json(RESULTS_DIR / "compact_preselection_exclusions.json", {
        "counts": _compact_price_reasons[_compact_price_reasons.ne("")].value_counts().to_dict()})
    result_df = result_df.loc[_compact_price_mask].copy()
    if result_df.empty:
        raise RuntimeError("No compact price-qualified candidates after enrichment")

def validate_float_percentage(float_shares, shares_outstanding):
    """Validate float percentages for every ticker; never hard-code symbols."""
    float_value = safe_number(float_shares)
    outstanding_value = safe_number(shares_outstanding)
    if pd.isna(float_value) or pd.isna(outstanding_value):
        return np.nan, "Missing float or shares outstanding"
    if float_value < 0 or outstanding_value <= 0:
        return np.nan, "Invalid share count"
    percentage = float_value / outstanding_value * 100.0
    if percentage > 100.0:
        return np.nan, "Conflict: float exceeds shares outstanding"
    return percentage, "Valid"


float_validation = result_df.apply(
    lambda row: validate_float_percentage(
        row["Shares Float"],
        row["Shares Outstanding"],
    ),
    axis=1,
)
result_df["Float %"] = [value for value, _ in float_validation]
result_df["Float % Status"] = [status for _, status in float_validation]

print(
    "Float coverage after enrichment: "
    f"{result_df['Shares Float'].notna().mean() * 100:.1f}%"
)
print(
    "Earnings-date coverage after enrichment: "
    f"{result_df['Earnings Date'].notna().mean() * 100:.1f}%"
)
print(
    "News coverage after enrichment: "
    f"{result_df['News Title'].notna().mean() * 100:.1f}%"
)
print(
    "Calculated beta coverage: "
    f"{result_df['Beta'].notna().mean() * 100:.1f}%"
)
print(
    "FMP enrichment: "
    f"{'Enabled' if FMP_API_KEY else 'Not enabled (optional)'}"
)


# ============================================================
# POST-SELECTION INSIDER OWNERSHIP / SEC FORM 4 ENRICHMENT
# ============================================================

INSIDER_LOOKBACK_DAYS = 180
INSIDER_MAX_FORM4_FILINGS = 20
INSIDER_MAX_FORM4_HISTORY_FILINGS = 150


def _xml_value(node, path):
    try:
        found = node.find(path)
        if found is not None and found.text is not None:
            return found.text.strip()
    except Exception:
        pass
    return None


def _form4_raw_document(document):
    """Remove SEC's display stylesheet directory, preserving the raw filename."""
    return re.sub(r"^xslF345X\d+/", "", str(document))


def _form4_xml_root(xml_text):
    """Validate raw ownership XML and support its optional default namespace."""
    # ET is the collector's Eastern timezone. Keep XML parsing local so the
    # actual runtime and standalone Colab cannot shadow this module name.
    from xml.etree import ElementTree
    try:
        root = ElementTree.fromstring(xml_text)
    except Exception:
        return None
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    return root if root.tag == "ownershipDocument" else None


def _parse_form4_transactions(xml_text, *, filing_date=None, filing_accession=None, is_amendment=False):
    rows = []
    root = _form4_xml_root(xml_text)
    if root is None:
        return rows

    owner_name = _xml_value(
        root,
        ".//reportingOwner/reportingOwnerId/rptOwnerName",
    )

    relationship = root.find(
        ".//reportingOwner/reportingOwnerRelationship"
    )
    relation_parts = []
    if relationship is not None:
        for tag, label in [
            ("isDirector", "Director"),
            ("isOfficer", "Officer"),
            ("isTenPercentOwner", "10% Owner"),
            ("isOther", "Other"),
        ]:
            value = _xml_value(relationship, tag)
            if str(value).lower() in {"1", "true"}:
                relation_parts.append(label)
        title = _xml_value(relationship, "officerTitle")
        if title:
            relation_parts.append(title)

    relation = ", ".join(dict.fromkeys(relation_parts))

    for tx in root.findall(".//nonDerivativeTransaction"):
        code = _xml_value(tx, "transactionCoding/transactionCode")
        tx_date = _xml_value(tx, "transactionDate/value")
        shares = safe_number(
            _xml_value(
                tx,
                "transactionAmounts/transactionShares/value",
            )
        )
        price = safe_number(
            _xml_value(
                tx,
                "transactionAmounts/transactionPricePerShare/value",
            )
        )
        post_shares = safe_number(
            _xml_value(
                tx,
                "postTransactionAmounts/sharesOwnedFollowingTransaction/value",
            )
        )

        rows.append({
            "Insider Name": owner_name,
            "Insider Relation": relation,
            "Transaction Code": code,
            "Transaction Date": tx_date,
            "Shares": shares,
            "Price": price,
            "Post Shares": post_shares,
            "Filing Date": filing_date,
            "Filing Accession": filing_accession,
            "Amended Filing": bool(is_amendment),
            "Security Title": _xml_value(tx, "securityTitle/value"),
            "Acquired Disposed": _xml_value(
                tx, "transactionAmounts/transactionAcquiredDisposedCode/value"
            ),
        })

    return rows


def _filter_form4_transactions_by_date(transactions, cutoff, target_date):
    """Keep transaction dates inside the requested lookback and as-of date."""
    tx = pd.DataFrame(transactions)
    if tx.empty:
        return tx
    tx["Date Parsed"] = pd.to_datetime(
        tx["Transaction Date"], errors="coerce"
    )
    start_date = pd.Timestamp(cutoff).date()
    end_date = pd.Timestamp(target_date).date()
    tx = tx[
        tx["Date Parsed"].notna()
        & (tx["Date Parsed"].dt.date >= start_date)
        & (tx["Date Parsed"].dt.date <= end_date)
    ].copy()
    return tx


def _summarize_form4_transactions(transactions, cutoff, target_date,
                                  ownership_pct, shares_out):
    """Summarize verified Table I P/S rows without inventing missing amounts.

    Counts are transaction-line counts, not distinct people or filings.
    Identical lines are retained; only duplicate accession documents are removed
    by the fetcher. Unknown or mixed security classes cannot share a denominator.
    """
    result = {"Insider Source": "SEC Form 4"}
    raw = pd.DataFrame(transactions)
    if not raw.empty:
        codes = raw["Transaction Code"].fillna("").astype(str).str.strip().str.upper()
        if codes.eq("").any():
            result["Insider Activity Flag"] = "Not Verified (transaction code missing)"
            return result
        raw = raw.assign(**{"Transaction Code": codes})
        ps = raw[codes.isin(["P", "S"])].copy()
        dates = pd.to_datetime(ps["Transaction Date"], errors="coerce")
        if dates.isna().any():
            result["Insider Activity Flag"] = "Not Verified (P/S transaction date missing or invalid)"
            return result
        tx = _filter_form4_transactions_by_date(ps.to_dict("records"), cutoff, target_date)
    else:
        tx = pd.DataFrame()

    if tx.empty:
        for side in ("Buy", "Sell"):
            result[f"Insider {side} Count 180D"] = 0
            result[f"Insider {side} Shares 180D"] = 0.0
            result[f"Insider {side} Value 180D"] = 0.0
        result["Insider Net Shares 180D"] = 0.0
        result["Insider Net Value 180D"] = 0.0
        result["Insider Activity Flag"] = "No non-derivative P/S transactions in lookback"
        result["Insider Transactions % Basis"] = "No Table I P/S; total insider ownership change unknown"
        return result

    buy = tx["Transaction Code"].eq("P")
    sell = tx["Transaction Code"].eq("S")
    result["Insider Buy Count 180D"] = int(buy.sum())
    result["Insider Sell Count 180D"] = int(sell.sum())
    shares = pd.to_numeric(tx["Shares"], errors="coerce")
    prices = pd.to_numeric(tx["Price"], errors="coerce")
    valid_shares = np.isfinite(shares) & shares.ge(0)
    valid_prices = np.isfinite(prices) & prices.ge(0)
    disposition = tx.get("Acquired Disposed", pd.Series(None, index=tx.index, dtype=object))
    disposition = disposition.fillna("").astype(str).str.strip().str.upper()
    direction_ok = disposition.eq("") | (buy & disposition.eq("A")) | (sell & disposition.eq("D"))
    valid_shares &= direction_ok
    titles = tx.get("Security Title", pd.Series(None, index=tx.index, dtype=object))
    titles = titles.fillna("").astype(str).str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    same_class = titles.ne("").all() and titles.nunique() == 1

    for side, mask in (("Buy", buy), ("Sell", sell)):
        total_shares = (
            float(shares[mask].sum()) if not mask.any() or (same_class and valid_shares[mask].all()) else np.nan
        )
        result[f"Insider {side} Shares 180D"] = total_shares if np.isfinite(total_shares) else np.nan
        # Dollar values can combine classes; share counts cannot. Missing price
        # invalidates value only, rather than losing valid count/share evidence.
        products = shares * prices
        value_ok = valid_shares & valid_prices & np.isfinite(products)
        total_value = float(products[mask].sum()) if value_ok[mask].all() else np.nan
        result[f"Insider {side} Value 180D"] = total_value if np.isfinite(total_value) else np.nan
    net_shares = result["Insider Buy Shares 180D"] - result["Insider Sell Shares 180D"]
    net_value = result["Insider Buy Value 180D"] - result["Insider Sell Value 180D"]
    result["Insider Net Shares 180D"] = net_shares if np.isfinite(net_shares) else np.nan
    result["Insider Net Value 180D"] = net_value if np.isfinite(net_value) else np.nan
    latest = tx.sort_values("Date Parsed", ascending=False, kind="stable").iloc[0]
    result["Latest Insider Transaction Date"] = latest["Date Parsed"].strftime("%Y-%m-%d")
    result["Latest Insider Transaction Type"] = "Purchase" if latest["Transaction Code"] == "P" else "Sale"
    result["Latest Insider Name"] = latest.get("Insider Name", np.nan)
    result["Latest Insider Relation"] = latest.get("Insider Relation", np.nan)
    if not same_class:
        result["Insider Activity Flag"] = "Verified P/S counts; share class missing or mixed"
    elif not valid_shares.all():
        result["Insider Activity Flag"] = "Verified P/S counts; share amount missing/invalid or direction conflict"
    elif not np.isfinite(net_value):
        result["Insider Activity Flag"] = "Verified P/S counts/shares; transaction value unavailable"
    else:
        result["Insider Activity Flag"] = (
            "Net Insider Buying" if net_value > 0 else
            "Net Insider Selling" if net_value < 0 else "Mixed/Flat Insider Activity"
        )
    result["Insider Transactions % Basis"] = (
        "SEC Table I P/S (open-market or private), 180D; "
        "current ownership/share inputs; excludes awards, gifts, conversions and derivatives; "
        "share-class/report-date alignment unverified; not total ownership change"
    )
    # Retain the canonical directional estimate, with its limitations explicit.
    # Do not label it Finviz-equivalent or fabricate a historical owner baseline.
    common_class = same_class and titles.str.contains(r"\b(?:common|ordinary)\b", regex=True).all()
    if (common_class and np.isfinite(ownership_pct) and 0 < ownership_pct <= 100
            and np.isfinite(shares_out) and shares_out > 0 and np.isfinite(net_shares)):
        current = ownership_pct / 100.0 * shares_out
        prior = current - net_shares
        if np.isfinite(prior) and prior > 0:
            estimate = net_shares / prior * 100.0
            if np.isfinite(estimate):
                result["Insider Transactions % Est"] = estimate
    return result


try:
    from insider_access import InsiderDocumentCache, InsiderDocumentRequestLimit
except ImportError:
    try:
        from collectors.insider_access import InsiderDocumentCache, InsiderDocumentRequestLimit
    except ImportError:
        InsiderDocumentCache = None
        InsiderDocumentRequestLimit = ()
_insider_document_cache = InsiderDocumentCache(CACHE_DIR) if InsiderDocumentCache else None
try:
    from insider_amendments import reconcile_verified_history as _insider_amendment_resolver
except ImportError:
    try:
        from collectors.insider_amendments import reconcile_verified_history as _insider_amendment_resolver
    except ImportError:
        _insider_amendment_resolver = None


def fetch_insider_data(symbol, known_ownership_pct=np.nan, known_shares_out=np.nan):
    result = {
        "Yahoo Ticker": symbol,
        "Insider Ownership Retry": np.nan,
        "Insider Ownership Source": np.nan,
        "Insider Transactions % Est": np.nan,
        "Insider Transactions % Basis": np.nan,
        # Keep unavailable SEC data blank; zero means SEC was checked and found none.
        "Insider Buy Count 180D": np.nan,
        "Insider Sell Count 180D": np.nan,
        "Insider Buy Shares 180D": np.nan,
        "Insider Sell Shares 180D": np.nan,
        "Insider Net Shares 180D": np.nan,
        "Insider Buy Value 180D": np.nan,
        "Insider Sell Value 180D": np.nan,
        "Insider Net Value 180D": np.nan,
        "Latest Insider Transaction Date": np.nan,
        "Latest Insider Transaction Type": np.nan,
        "Latest Insider Name": np.nan,
        "Latest Insider Relation": np.nan,
        "Insider Activity Flag": "Not Verified (SEC data unavailable or unparsed)",
        "Insider Source": np.nan,
    }

    if time.monotonic() >= INSIDER_STAGE_DEADLINE:
        result["Insider Activity Flag"] = "Not Verified (SEC time budget exhausted)"
        return result
    issuer_deadline = min(INSIDER_STAGE_DEADLINE, time.monotonic() + 20.0)

    sec_http = globals().get("_SEC_HTTP") or requests
    document_http = sec_http
    if hasattr(sec_http, "with_deadline"):
        document_http = sec_http.with_deadline(issuer_deadline, retain_late_response=True)
        sec_http = sec_http.with_deadline(issuer_deadline)

    ownership_pct = safe_number(known_ownership_pct)
    shares_out = safe_number(known_shares_out)

    # Existing ownership is retained. Do not issue another unbounded Yahoo retry.
    if pd.notna(ownership_pct):
        result["Insider Ownership Source"] = "Yahoo"

    sec_lookup = SEC_TICKER_MAP.get(output_symbol(symbol))
    if not sec_lookup:
        result["Insider Activity Flag"] = "Not Verified (SEC ticker mapping unavailable)"
        return result
    try:
        cik = int(sec_lookup["SEC CIK"])
        if cik <= 0:
            raise ValueError("invalid CIK")
    except (KeyError, TypeError, ValueError, OverflowError):
        result["Insider Activity Flag"] = "Not Verified (invalid CIK mapping)"
        return result
    try:
        cached_submission = None
        if globals().get("SOURCE_SNAPSHOT_CUTOFF") is not None:
            from collectors.insider_catchup import get_cached_submission
            cached_submission = get_cached_submission(CACHE_DIR, cik, SOURCE_SNAPSHOT_CUTOFF)
        response = None if cached_submission is not None else sec_http.get(
            f"https://data.sec.gov/submissions/CIK{cik:010d}.json",
            headers=SEC_HEADERS,
            timeout=min(10.0, max(0.1, issuer_deadline - time.monotonic())),
        )
        if response is not None and not response.ok:
            result["Insider Activity Flag"] = (
                "Not Verified (submission index HTTP " + str(getattr(response, "status_code", "unknown")) + ")"
            )
            return result
        submission_filings = (cached_submission if cached_submission is not None else response.json()).get("filings", {})
        if globals().get("SOURCE_SNAPSHOT_CUTOFF") is not None:
            from collectors.insider_history import submission_filings_at_cutoff
            submission_filings = submission_filings_at_cutoff(submission_filings, SOURCE_SNAPSHOT_CUTOFF)
    except Exception as exc:
        result["Insider Activity Flag"] = (
            "Not Verified (submission index unavailable: " + type(exc).__name__ + ")"
        )
        return result

    try:

        cutoff = (
            pd.Timestamp(TARGET_DATE_STR) -
            pd.Timedelta(days=INSIDER_LOOKBACK_DAYS)
        ).date()

        try:
            from insider_history import form4_history_candidates
        except ImportError:
            try:
                from collectors.insider_history import form4_history_candidates
            except ImportError:
                from types import SimpleNamespace

                def form4_history_candidates(submission_filings, cutoff, target_date,
                                             cik, load_page, *, max_pages=2, max_filings=20,
                                             allow_amendments=False, snapshot_cutoff=None):
                    # Single-cell Colab retains the verified recent-only path.
                    # Continuations stay explicitly unavailable without module.
                    def finish(reason="", candidates=()):
                        return SimpleNamespace(reason=reason, candidates=candidates)

                    try:
                        if snapshot_cutoff is not None:
                            return finish("exact SEC acceptance unavailable (standalone mode)")
                        start = pd.Timestamp(cutoff).date()
                        end = pd.Timestamp(target_date).date()
                        recent = submission_filings["recent"]
                        required_keys = ("form", "accessionNumber", "primaryDocument", "filingDate")
                        if not isinstance(recent, dict) or any(key not in recent for key in required_keys):
                            return finish("incomplete SEC submission index")
                        for page in submission_filings.get("files", []):
                            page_start = pd.Timestamp(page["filingFrom"])
                            page_end = pd.Timestamp(page["filingTo"])
                            if pd.isna(page_start) or pd.isna(page_end) or page_start > page_end:
                                return finish("older SEC submission coverage unknown")
                            if page_start.date() <= end and page_end.date() >= start:
                                return finish("older SEC submission page required (standalone mode)")
                        arrays = [recent.get(key, []) for key in
                                  ("form", "accessionNumber", "primaryDocument", "filingDate")]
                        if any(not isinstance(a, list) for a in arrays) or len({len(a) for a in arrays}) != 1:
                            return finish("incomplete SEC submission index")
                        seen = {}
                        for form, accession, doc, filed in zip(*arrays):
                            form = str(form).strip()
                            if form not in {"4", "4/A"}:
                                continue
                            filed = pd.Timestamp(filed)
                            if pd.isna(filed):
                                return finish("SEC Form 4 filing date unavailable")
                            if not start <= filed.date() <= end:
                                continue
                            if not accession or not doc:
                                return finish("incomplete SEC Form 4 history; missing document")
                            key = str(accession).replace("-", "")
                            signature = (filed.date(), _form4_raw_document(doc), form)
                            if key in seen and seen[key][0] != signature:
                                return finish("conflicting duplicate SEC accession")
                            seen.setdefault(key, (signature, (filed.date(), accession, doc, form)))
                        candidates = tuple(sorted((value[1] for value in seen.values()), reverse=True))
                        if not allow_amendments and any(row[3] == "4/A" for row in candidates):
                            return finish("SEC Form 4/A requires original-line reconciliation")
                        if len(candidates) > max_filings:
                            return finish("SEC Form 4 history exceeds filing limit")
                        return finish(candidates=candidates)
                    except Exception:
                        return finish("incomplete SEC submission index or older coverage unavailable")

        def load_submission_page(name):
            if time.monotonic() >= issuer_deadline:
                raise TimeoutError("SEC issuer time budget")
            if globals().get("SOURCE_SNAPSHOT_CUTOFF") is not None:
                from collectors.insider_catchup import get_cached_submission_page
                cached_page = get_cached_submission_page(CACHE_DIR, cik, SOURCE_SNAPSHOT_CUTOFF, name)
                if cached_page is not None:
                    return cached_page
            page_response = sec_http.get(
                f"https://data.sec.gov/submissions/{name}",
                headers=SEC_HEADERS,
                timeout=min(5.0, max(0.1, issuer_deadline - time.monotonic())),
            )
            if not page_response.ok:
                raise RuntimeError("SEC continuation request failed")
            payload = page_response.json()
            if time.monotonic() >= issuer_deadline:
                raise TimeoutError("SEC issuer time budget")
            return payload

        amendment_resolver = globals().get("_insider_amendment_resolver")
        allow_amendments = amendment_resolver is not None and submission_filings.get("files") == []
        history = form4_history_candidates(
            submission_filings, cutoff, pd.Timestamp(TARGET_DATE_STR).date(),
            cik, load_submission_page, max_pages=2,
            max_filings=globals().get("INSIDER_MAX_FORM4_HISTORY_FILINGS", 150),
            allow_amendments=allow_amendments,
            snapshot_cutoff=globals().get("SOURCE_SNAPSHOT_CUTOFF"),
        )
        if history.reason:
            result["Insider Activity Flag"] = "Not Verified (" + history.reason + ")"
            return result
        if time.monotonic() >= issuer_deadline:
            result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; time budget)"
            return result
        candidates = list(history.candidates)

        if not candidates:
            result["Insider Source"] = "SEC Form 4 checked"
            result["Insider Buy Count 180D"] = 0
            result["Insider Sell Count 180D"] = 0
            result["Insider Buy Shares 180D"] = 0.0
            result["Insider Sell Shares 180D"] = 0.0
            result["Insider Net Shares 180D"] = 0.0
            result["Insider Buy Value 180D"] = 0.0
            result["Insider Sell Value 180D"] = 0.0
            result["Insider Net Value 180D"] = 0.0
            result["Insider Activity Flag"] = "No Form 4 filings in lookback"
            return result

        transactions = []
        filing_documents = {}
        new_xml_requests = 0
        for filing_date_obj, accession, doc, form in candidates:
            if time.monotonic() >= issuer_deadline:
                result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; time budget)"
                return result
            if not accession or not doc:
                result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; missing document)"
                return result
            accession_clean = str(accession).replace("-", "")
            raw_doc = _form4_raw_document(doc)
            url = (
                f"https://www.sec.gov/Archives/edgar/data/"
                f"{cik}/{accession_clean}/{raw_doc}"
            )
            try:
                document_cache = globals().get("_insider_document_cache")
                document_from_cache = False
                if document_cache is not None:
                    document = document_cache.fetch(
                        cik, accession, doc, http=document_http, headers=SEC_HEADERS,
                        deadline=issuer_deadline, request_timeout=10.0,
                        allow_network=new_xml_requests < INSIDER_MAX_FORM4_FILINGS,
                        expected_form=str(form).strip(),
                    )
                    filing_text = document.text
                    document_from_cache = document.from_cache
                    if not document_from_cache:
                        new_xml_requests += 1
                else:
                    if new_xml_requests >= INSIDER_MAX_FORM4_FILINGS:
                        result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; XML request limit)"
                        return result
                    new_xml_requests += 1
                    filing = sec_http.get(
                        url, headers=SEC_HEADERS,
                        timeout=min(5.0, max(0.1, issuer_deadline - time.monotonic())),
                    )
                    if not filing.ok:
                        result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; filing request failed)"
                        return result
                    filing_text = filing.text
                if filing_text:
                    filing_root = _form4_xml_root(filing_text)
                    if filing_root is None:
                        result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; invalid ownership XML)"
                        return result
                    if (filing_root.find("nonDerivativeTable") is None
                            and filing_root.find("derivativeTable") is None):
                        result["Insider Activity Flag"] = "Not Verified (ownership transaction tables unavailable)"
                        return result
                    filing_documents[accession] = filing_text
            except Exception as exc:
                request_limited = isinstance(exc, globals().get("InsiderDocumentRequestLimit", ()))
                if request_limited:
                    reason = "XML request limit"
                elif time.monotonic() >= issuer_deadline:
                    reason = "time budget"
                else:
                    reason = "filing request failed"
                result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; " + reason + ")"
                return result
            if not document_from_cache:
                time.sleep(0.10)

        has_amendments = any(str(row[3]).strip() == "4/A" for row in candidates)
        if has_amendments:
            if time.monotonic() >= issuer_deadline:
                result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; time budget)"
                return result
            resolution = amendment_resolver(
                submission_filings, filing_documents, candidates, cik,
                TARGET_DATE_STR, cutoff=cutoff.isoformat(),
            )
            if resolution.reason:
                result["Insider Activity Flag"] = "Not Verified (SEC amendment reconciliation: " + resolution.reason + ")"
                return result
            effective = [(r.filed, r.accession, r.xml) for r in resolution.records]
        else:
            effective = [(filed, accession, filing_documents[accession])
                         for filed, accession, doc, form in candidates]
        for filed, accession, xml in effective:
            if time.monotonic() >= issuer_deadline:
                result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; time budget)"
                return result
            transactions.extend(_parse_form4_transactions(
                xml, filing_date=filed.isoformat(), filing_accession=accession,
                is_amendment=False,  # amendments enter only after complete verified replacement
            ))
        if time.monotonic() >= issuer_deadline:
            result["Insider Activity Flag"] = "Not Verified (incomplete SEC Form 4 history; time budget)"
            return result
        result.update(_summarize_form4_transactions(
            transactions, cutoff, TARGET_DATE_STR, ownership_pct, shares_out
        ))
        if has_amendments:
            result["Insider Source"] = "SEC Form 4; uniquely linked full restatements"

    except Exception as exc:
        result["Insider Activity Flag"] = (
            "Not Verified (SEC processing unavailable: " + type(exc).__name__ + ")"
        )

    return result


insider_columns = [
    "Insider Ownership Source",
    "Insider Transactions % Est",
    "Insider Transactions % Basis",
    "Insider Buy Count 180D",
    "Insider Sell Count 180D",
    "Insider Buy Shares 180D",
    "Insider Sell Shares 180D",
    "Insider Net Shares 180D",
    "Insider Buy Value 180D",
    "Insider Sell Value 180D",
    "Insider Net Value 180D",
    "Latest Insider Transaction Date",
    "Latest Insider Transaction Type",
    "Latest Insider Name",
    "Latest Insider Relation",
    "Insider Activity Flag",
    "Insider Source",
]

for column in insider_columns:
    if column not in result_df.columns:
        result_df[column] = np.nan

insider_cache = load_pickle_file(INSIDER_CACHE_FILE, {})
try:
    from ownership_fields import insider_input_basis
except ImportError:
    def insider_input_basis(ownership_percent, shares_outstanding):
        values = [safe_number(ownership_percent), safe_number(shares_outstanding)]
        return [value if pd.notna(value) else None for value in values]
insider_rows = []
fetch_jobs = []

if globals().get("ARCHIVE_CAPTURE", False):
    if globals().get("COMPACT_MODE", False):
        _research_checkpoint(result_df)
        _compact_mark_stage("insiders", 240, CACHE_DIR / "compact_stage.json")
    try:
        from screener.source_runtime import BoundedHttpClient
        from collectors.insider_catchup import run_insider_catchup
        from collectors.keyless_fields import checkpoint as _source_checkpoint
        _sec_bounded = BoundedHttpClient(request_limit=400, deadline_seconds=300,
                                        min_interval_seconds=.18, max_body_bytes=5_000_000)
        _SEC_HTTP = SecRequestClient(_sec_bounded)
        _insider_candidates = result_df.loc[
            result_df["Current Filter Match"].fillna(False).astype(bool), "Yahoo Ticker"].tolist()
        _last_insider_log = [0.0]
        def _insider_progress(record):
            _source_checkpoint(CACHE_DIR / "insider_stage_progress.json", record)
            if time.monotonic() - _last_insider_log[0] >= 30:
                print(f"Insiders: {record['symbol']}: {record.get('available', 0)}/{record.get('required', 0)} filings saved", flush=True)
                _last_insider_log[0] = time.monotonic()
        _catchup_report = run_insider_catchup(
            _insider_candidates, SEC_TICKER_MAP, http=_SEC_HTTP, headers=SEC_HEADERS,
            snapshot_cutoff=SOURCE_SNAPSHOT_CUTOFF, cache_dir=CACHE_DIR,
            deadline=time.monotonic()+180, max_requests=100, progress=_insider_progress)
        _source_checkpoint(CACHE_DIR / "insider_catchup_report.json", _catchup_report)
        print(f"Insider catch-up: {_catchup_report['documents_saved']} new filings saved; {_catchup_report['stop_reason']}", flush=True)
    except Exception as exc:
        print(f"Insider catch-up unavailable: {type(exc).__name__}", flush=True)


for _, row in result_df.iterrows():
    symbol = row["Yahoo Ticker"]
    if globals().get("ARCHIVE_CAPTURE", False) and not bool(row.get("Current Filter Match", False)):
        insider_rows.append({"Yahoo Ticker": symbol, "Insider Activity Flag": "Not Verified (research history deferred)"})
        continue
    record = insider_cache.get(symbol)
    if (
        isinstance(record, dict) and
        record.get("target_date") == TARGET_DATE_STR and
        record.get("schema_version") == 7 and
        record.get("snapshot_cutoff") == globals().get("SOURCE_SNAPSHOT_CUTOFF_ISO") and
        record.get("input_basis") == insider_input_basis(
            row.get("Insider Ownership"), row.get("Shares Outstanding")
        ) and
        isinstance(record.get("data"), dict) and
        (
            str(record["data"].get("Insider Activity Flag", "")).startswith((
                "No Form 4 filings", "No non-derivative P/S transactions", "Verified P/S counts"
            )) or str(record["data"].get("Insider Activity Flag", "")) in {
                "Net Insider Buying", "Net Insider Selling", "Mixed/Flat Insider Activity"
            }
        )
    ):
        insider_rows.append(dict(record["data"]))
    else:
        fetch_jobs.append((
            symbol,
            row.get("Insider Ownership", np.nan),
            row.get("Shares Outstanding", np.nan),
        ))

if fetch_jobs:
    INSIDER_STAGE_DEADLINE = time.monotonic() + 90.0
    print(f"Checking SEC insider activity for {len(fetch_jobs):,} tickers (90-second budget).", flush=True)
    with ThreadPoolExecutor(max_workers=2) as executor:
        future_map = {
            executor.submit(
                fetch_insider_data,
                symbol,
                ownership_pct,
                shares_out,
            ): (symbol, ownership_pct, shares_out)
            for symbol, ownership_pct, shares_out in fetch_jobs
        }

        for future in tqdm(
            as_completed(future_map),
            total=len(future_map),
            desc="Adding SEC insider activity",
        ):
            symbol, ownership_pct, shares_out = future_map[future]
            try:
                data = future.result()
            except Exception:
                data = {
                    "Yahoo Ticker": symbol,
                    "Insider Activity Flag": "Insider Data Unavailable",
                }
            insider_rows.append(data)
            insider_cache[symbol] = {
                "target_date": TARGET_DATE_STR,
                "schema_version": 7,
                "snapshot_cutoff": globals().get("SOURCE_SNAPSHOT_CUTOFF_ISO"),
                "input_basis": insider_input_basis(ownership_pct, shares_out),
                "updated_at": utc_now_iso(),
                "data": data,
            }
            save_pickle_file(INSIDER_CACHE_FILE, insider_cache)

    save_pickle_file(INSIDER_CACHE_FILE, insider_cache)

if insider_rows:
    insider_df = (
        pd.DataFrame(insider_rows)
        .drop_duplicates("Yahoo Ticker", keep="last")
    )
    result_df = result_df.merge(
        insider_df,
        on="Yahoo Ticker",
        how="left",
        suffixes=("", " SECInsider"),
    )

    if "Insider Ownership Retry" in result_df.columns:
        result_df["Insider Ownership"] = result_df[
            "Insider Ownership"
        ].fillna(result_df["Insider Ownership Retry"])

    for column in insider_columns:
        sec_column = f"{column} SECInsider"
        if sec_column in result_df.columns:
            if column == "Insider Activity Flag":
                _prior_flag = result_df[column].fillna("").astype(str)
                _failed_flag = (
                    _prior_flag.str.startswith("Not Verified") |
                    _prior_flag.isin(["", "Insider Data Unavailable"])
                )
                _promote_flag = _failed_flag & result_df[sec_column].notna()
                result_df.loc[_promote_flag, column] = result_df.loc[_promote_flag, sec_column]
            result_df[column] = result_df[column].where(
                result_df[column].notna(),
                result_df[sec_column],
            )

print(
    "Insider ownership coverage: "
    f"{result_df['Insider Ownership'].notna().mean() * 100:.1f}%"
)
print(
    "SEC Form 4 coverage: "
    f"{result_df['Insider Source'].notna().mean() * 100:.1f}%"
)


# ============================================================
# ADVANCED FINVIZ-LIKE FIELDS
# Revenue surprise, institutional transactions, LT debt/equity,
# 4-hour performance, five-year high/low, and after-hours data.
# ============================================================

if globals().get("COMPACT_MODE", False):
    _research_checkpoint(result_df)
    _compact_mark_stage("advanced_fields", 360, CACHE_DIR / "compact_stage.json")

def _find_col(df, candidates):
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return None
    normalized = {
        re.sub(r"[^a-z0-9]+", "", str(c).lower()): c
        for c in df.columns
    }
    for candidate in candidates:
        key = re.sub(r"[^a-z0-9]+", "", candidate.lower())
        if key in normalized:
            return normalized[key]
    return None


def _find_index_label(series_or_df, candidates):
    if series_or_df is None:
        return None
    labels = series_or_df.index
    normalized = {
        re.sub(r"[^a-z0-9]+", "", str(x).lower()): x
        for x in labels
    }
    for candidate in candidates:
        key = re.sub(r"[^a-z0-9]+", "", candidate.lower())
        if key in normalized:
            return normalized[key]
    return None


def fetch_advanced_fundamental_fields(symbol, cached_fields=None, institutional_only=False, ratio_only=False, refresh_ratios=False):
    out = {
        "Yahoo Ticker": symbol,
        "Revenue Surprise %": np.nan,
        "Revenue Surprise Estimate": np.nan,
        "Revenue Surprise Actual": np.nan,
        "Revenue Surprise Date": np.nan,
        "Revenue Surprise Source": np.nan,
        "Institutional Transactions % Est": np.nan,
        "Institutional Transactions Source": np.nan,
        "LT Debt/Equity": np.nan,
        "LT Debt/Equity Source": np.nan,
    }

    if isinstance(cached_fields, dict):
        out.update(cached_fields)
    if not ratio_only:
        out["_institutional_holder_input"] = None
    try:
        from institutional_fields import institutional_transactions
    except ImportError:
        institutional_transactions = None

    t = yf.Ticker(symbol)

    # A revenue pair needs its own quarter and currency context; EPS rows and
    # unrelated sales-growth values cannot establish a revenue surprise.
    if not institutional_only and not ratio_only:
        out["Revenue Surprise Status"] = "SOURCE_UNAVAILABLE"
        try:
            ed = t.get_earnings_dates(limit=12)
            if isinstance(ed, pd.DataFrame) and not ed.empty:
                rev_est_col = _find_col(ed, ["Revenue Estimate", "RevenueEstimate", "Revenue Est."])
                rev_actual_col = _find_col(ed, ["Reported Revenue", "ReportedRevenue", "Revenue Actual", "Actual Revenue"])
                period_col = _find_col(ed, ["Fiscal Period End", "FiscalDateEnding", "Period End"])
                currency_col = _find_col(ed, ["Currency", "Revenue Currency"])
                if all(column is not None for column in (rev_est_col, rev_actual_col, period_col, currency_col)):
                    from field_enrichment import revenue_surprise_candidate
                    work = ed.copy()
                    work.index = pd.to_datetime(work.index, utc=True, errors="coerce")
                    work = work[work.index.notna()].sort_index(ascending=False)
                    for reported, row in work.iterrows():
                        if reported > pd.Timestamp(SOURCE_SNAPSHOT_CUTOFF):
                            continue
                        est, actual = safe_number(row.get(rev_est_col)), safe_number(row.get(rev_actual_col))
                        if pd.isna(est) or pd.isna(actual) or est <= 0 or actual < 0:
                            continue
                        candidate = revenue_surprise_candidate({
                            "revenue_fq": actual, "revenue_forecast_fq": est,
                            "fiscal_period_end_fq": row.get(period_col),
                            "currency": row.get(currency_col),
                            "earnings_release_trading_date_fq": reported.isoformat(),
                            "revenue_surprise_percent_fq": 100 * (actual - est) / est,
                        }, cutoff=TARGET_DATE_STR)
                        out["Revenue Surprise Status"] = candidate["status"]
                        if candidate.get("value") is None:
                            continue
                        out.update({"Revenue Surprise %": candidate["value"],
                            "Revenue Surprise Estimate": est, "Revenue Surprise Actual": actual,
                            "Revenue Surprise Date": candidate["release_date"],
                            "Revenue Surprise Source": "Yahoo earnings table matched revenue pair",
                            "Revenue Surprise Period": candidate["period"],
                            "Revenue Surprise Currency": candidate["currency"],
                            "Revenue Surprise Unit": "Same-source reported currency units",
                            "Revenue Surprise Retrieved At": utc_now_iso()})
                        break
                else:
                    out["Revenue Surprise Status"] = "MATCHED_REVENUE_PERIOD_AND_CURRENCY_UNAVAILABLE"
        except Exception as exc:
            out["Revenue Surprise Status"] = "SOURCE_FAILED_" + type(exc).__name__

    # Yahoo listed-holder sample only; explicit units/date checks, no total
    # ownership-change claim and no fabricated previous-quarter baseline.
    if not ratio_only:
        if institutional_transactions is None:
            out["Institutional Transactions % Est"] = np.nan
            out["Institutional Transactions Source"] = "Unavailable"
            out["Institutional Transactions Status"] = "PROCESS_MODULE_UNAVAILABLE"
        else:
            retrieved_at = utc_now_iso()
            out.update(institutional_transactions(None, TARGET_DATE_STR, retrieved_at))
            try:
                ih = t.get_institutional_holders()
                out.update(institutional_transactions(ih, TARGET_DATE_STR, retrieved_at))
                if isinstance(ih, pd.DataFrame):
                    out["_institutional_holder_input"] = ih.to_dict("records")
            except Exception:
                out["Institutional Transactions Status"] = "SOURCE_REQUEST_FAILED"

    # Use the already requested balance-sheet source, selecting an as-of
    # period rather than trusting the first provider column.
    if not institutional_only or refresh_ratios:
        out["_ratio_balance_input"] = None
        try:
            from balance_ratios import long_term_debt_equity, total_debt_equity
            retrieved_at = utc_now_iso()
            out.update(long_term_debt_equity(None, TARGET_DATE_STR, retrieved_at))
            out.update(total_debt_equity(None, TARGET_DATE_STR, retrieved_at))
            try:
                bs = t.get_balance_sheet(freq="quarterly")
                out.update(long_term_debt_equity(bs, TARGET_DATE_STR, retrieved_at))
                out.update(total_debt_equity(bs, TARGET_DATE_STR, retrieved_at))
                if isinstance(bs, pd.DataFrame):
                    out["_ratio_balance_input"] = bs.to_dict("split")
            except Exception:
                out["LT Debt/Equity Status"] = "SOURCE_REQUEST_FAILED"
        except ImportError:
            out["LT Debt/Equity"] = np.nan
            out["LT Debt/Equity Status"] = "PROCESS_MODULE_UNAVAILABLE"

    return out


# Retry/cache the slower fundamental additions.
try:
    from institutional_fields import institutional_cached_result
except ImportError:
    institutional_cached_result = None
try:
    from balance_ratios import ratio_cached_result
except ImportError:
    ratio_cached_result = None
advanced_cache = load_pickle_file(
    ADVANCED_FINVIZ_CACHE_FILE,
    {},
)
advanced_rows = []
advanced_fetch = []

for symbol in result_df["Yahoo Ticker"].drop_duplicates().tolist():
    record = advanced_cache.get(symbol)
    if cache_record_is_fresh(record, 7):
        data = record.get("data", {})
        if isinstance(data, dict):
            checked = (institutional_cached_result(record, TARGET_DATE_STR)
                       if institutional_cached_result is not None else None)
            ratio_checked = (ratio_cached_result(record, TARGET_DATE_STR, checked or data)
                             if ratio_cached_result is not None else None)
            if checked is not None and ratio_checked is not None:
                advanced_rows.append(ratio_checked)
                continue
            need_institutional = checked is None
            need_ratio = ratio_checked is None
            # Refresh only the stale field processes. Accepted revenue/debt
            # values outside this source are preserved without repeated calls.
            retained = ratio_checked if ratio_checked is not None else checked or dict(data)
            advanced_fetch.append((symbol, retained, need_institutional,
                                   not need_institutional, need_ratio))
            continue
    advanced_fetch.append((symbol, None, False, False, True))

if globals().get("RESEARCH_MODE", False) and advanced_fetch:
    # A single optional Yahoo detail job stalled the live 500-stock validation.
    # Reuse validated cached fields, but keep new slow requests off this path.
    # Do not refresh cache timestamps or carry a value needing revalidation.
    print(f"Deferring {len(advanced_fetch):,} optional advanced requests; keeping validated cached fields.", flush=True)
    for symbol, cached_fields, institutional_only, ratio_only, refresh_ratios in advanced_fetch:
        data = dict(cached_fields) if isinstance(cached_fields, dict) else {}
        data["Yahoo Ticker"] = symbol
        for field, attempted in (("Institutional Transactions", not ratio_only),
                                 ("LT Debt/Equity", not institutional_only or refresh_ratios)):
            if attempted:
                data.update({key: np.nan for key in data if key.startswith(field)})
                data[field + " Status"] = "DEFERRED_RESEARCH_OPTIONAL_REQUEST"
        advanced_rows.append(data)
    advanced_fetch = []

if advanced_fetch:
    print(f"Adding advanced fundamentals for {len(advanced_fetch):,} tickers.", flush=True)
    with ThreadPoolExecutor(max_workers=FUNDAMENTAL_WORKERS) as executor:
        future_map = submit_detail_jobs(executor, fetch_advanced_fundamental_fields, advanced_fetch)

        for future in tqdm(
            as_completed(future_map),
            total=len(future_map),
            desc="Adding advanced Finviz-like fundamentals",
        ):
            symbol, cached_fields, institutional_only, ratio_only, refresh_ratios = future_map[future]
            try:
                data = future.result()
            except Exception:
                data = dict(cached_fields) if isinstance(cached_fields, dict) else {}
                data["Yahoo Ticker"] = symbol
                for field, attempted in (("Institutional Transactions", not ratio_only),
                                         ("LT Debt/Equity", not institutional_only or refresh_ratios)):
                    if attempted:
                        data.update({key: np.nan for key in data if key.startswith(field)})
                        data.update({field + (" % Est" if field == "Institutional Transactions" else ""): np.nan,
                                     field + " Status": "SOURCE_REQUEST_FAILED",
                                     field + " Retrieved At": utc_now_iso()})
                        data["_institutional_holder_input" if field == "Institutional Transactions"
                             else "_ratio_balance_input"] = None

            previous = advanced_cache.get(symbol, {})
            holder_input = data.pop("_institutional_holder_input", previous.get("institutional_holder_input"))
            balance_input = data.pop("_ratio_balance_input", previous.get("ratio_balance_input"))
            advanced_rows.append(data)
            advanced_cache[symbol] = {
                "updated_at": utc_now_iso(),
                "institutional_schema_version": 1,
                "institutional_holder_input": holder_input,
                "ratio_schema_version": 1,
                "ratio_balance_input": balance_input,
                "data": data,
            }

    save_pickle_file(
        ADVANCED_FINVIZ_CACHE_FILE,
        advanced_cache,
    )

if advanced_rows:
    adv_df = (
        pd.DataFrame(advanced_rows)
        .drop_duplicates("Yahoo Ticker", keep="last")
    )

    # Keep the existing screener columns intact and place any duplicate
    # enrichment fields under an " Advanced" suffix. Then fill blanks
    # from the advanced source. This avoids pandas creating _x/_y names.
    result_df = result_df.merge(
        adv_df,
        on="Yahoo Ticker",
        how="left",
        suffixes=("", " Advanced"),
    )

    advanced_fields = [
        "Revenue Surprise %",
        "Revenue Surprise Estimate",
        "Revenue Surprise Actual",
        "Revenue Surprise Date",
        "Revenue Surprise Source",
        "Revenue Surprise Status", "Revenue Surprise Period", "Revenue Surprise Currency",
        "Revenue Surprise Unit", "Revenue Surprise Retrieved At",
        "Institutional Transactions % Est",
        "Institutional Transactions Source",
        "Institutional Transactions Basis",
        "Institutional Transactions Status",
        "Institutional Transactions Report Date",
        "Institutional Transactions Holder Count",
        "Institutional Transactions Retrieved At",
        "LT Debt/Equity",
        "LT Debt/Equity Source",
        "LT Debt/Equity Basis",
        "LT Debt/Equity Status",
        "LT Debt/Equity Period End",
        "LT Debt/Equity Retrieved At",
        "Total Debt/Equity", "Total Debt/Equity Source", "Total Debt/Equity Basis",
        "Total Debt/Equity Status", "Total Debt/Equity Period End", "Total Debt/Equity Retrieved At",
    ]

    for field in advanced_fields:
        advanced_field = f"{field} Advanced"

        if field not in result_df.columns:
            if advanced_field in result_df.columns:
                result_df[field] = result_df[advanced_field]
            else:
                result_df[field] = np.nan

        elif advanced_field in result_df.columns:
            result_df[field] = result_df[field].where(
                result_df[field].notna(),
                result_df[advanced_field],
            )

        if advanced_field in result_df.columns:
            result_df.drop(
                columns=[advanced_field],
                inplace=True,
            )

# Guarantee every advanced field exists even when every provider lookup
# is blank or a cached result has an older schema.
for _field in [
    "Revenue Surprise %",
    "Revenue Surprise Estimate",
    "Revenue Surprise Actual",
    "Revenue Surprise Date",
    "Revenue Surprise Source",
    "Institutional Transactions % Est",
    "Institutional Transactions Source",
    "Institutional Transactions Basis",
    "Institutional Transactions Status",
    "Institutional Transactions Report Date",
    "Institutional Transactions Holder Count",
    "Institutional Transactions Retrieved At",
    "LT Debt/Equity",
    "LT Debt/Equity Source",
    "LT Debt/Equity Basis",
    "LT Debt/Equity Status",
    "LT Debt/Equity Period End",
    "LT Debt/Equity Retrieved At",
]:
    if _field not in result_df.columns:
        result_df[_field] = np.nan


# ------------------------------------------------------------
# FIVE-YEAR HIGH / LOW
# ------------------------------------------------------------
# Keep legacy output headers for downstream compatibility. Values now mean
# split-adjusted daily highs/lows within the rolling five-year window ending
# on TARGET_DATE; the adjacent period field makes the changed meaning explicit.

def five_year_extremes(frame, as_of):
    """Return split-adjusted OHLC extremes for the preceding five years."""
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return {"high": np.nan, "low": np.nan, "start": np.nan,
                "end": np.nan, "period": "rolling five years; unavailable"}
    data = frame.copy()
    index = pd.to_datetime(data.index, errors="coerce")
    if getattr(index, "tz", None) is not None:
        index = index.tz_localize(None)
    data.index = index
    data = data.loc[~data.index.isna()]
    end = pd.Timestamp(as_of).normalize()
    start = end - pd.DateOffset(years=5)
    data = data.loc[(data.index.normalize() >= start) &
                    (data.index.normalize() <= end)]
    highs = pd.to_numeric(data.get("High", pd.Series(dtype=float)), errors="coerce")
    lows = pd.to_numeric(data.get("Low", pd.Series(dtype=float)), errors="coerce")
    highs = highs[ np.isfinite(highs) & (highs > 0) ]
    lows = lows[ np.isfinite(lows) & (lows > 0) ]
    high = float(highs.max()) if not highs.empty else np.nan
    low = float(lows.min()) if not lows.empty else np.nan
    high_date = highs.idxmax().strftime("%Y-%m-%d") if not highs.empty else np.nan
    low_date = lows.idxmin().strftime("%Y-%m-%d") if not lows.empty else np.nan
    first_date = data.index.min().strftime("%Y-%m-%d") if not data.empty else np.nan
    last_date = data.index.max().strftime("%Y-%m-%d") if not data.empty else np.nan
    period = (f"rolling five years ({start:%Y-%m-%d} to {end:%Y-%m-%d}); "
              f"available {first_date} to {last_date}" if not data.empty else
              f"rolling five years ({start:%Y-%m-%d} to {end:%Y-%m-%d}); unavailable")
    return {"high": high, "low": low, "high_date": high_date,
            "low_date": low_date, "start": first_date, "end": last_date,
            "period": period}


def five_year_history_request(as_of):
    end_date = pd.Timestamp(as_of).normalize()
    start_date = end_date - pd.DateOffset(years=5)
    return start_date.strftime("%Y-%m-%d"), (end_date + pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def five_year_cache_for_date(cache, as_of, schema_version=1):
    if not isinstance(cache, dict):
        cache = {}
    meta = cache.get("__meta__", {})
    if not isinstance(meta, dict):
        meta = {}
    if (meta.get("schema_version") != schema_version or
            meta.get("target_date") != pd.Timestamp(as_of).strftime("%Y-%m-%d")):
        return {"__meta__": {"schema_version": schema_version,
                             "target_date": pd.Timestamp(as_of).strftime("%Y-%m-%d")}}
    return cache

all_time_cache = five_year_cache_for_date(
    load_pickle_file(FIVE_YEAR_CACHE_FILE, {}), TARGET_DATE
)

selected_symbols = (
    result_df["Yahoo Ticker"]
    .dropna()
    .drop_duplicates()
    .tolist()
)

# Reuse only data fetched for this exact snapshot date and schema. The
# dedicated cache prevents migration of the old lifetime extrema file.
missing_all_time = [
    symbol for symbol in selected_symbols
    if not isinstance(all_time_cache.get(symbol), dict)
]

if globals().get("COMPACT_MODE", False) and not globals().get("RESEARCH_MODE", False):
    # Lifetime ranges are unsupported; five-year bootstrap is an optional legacy
    # extra, not a prerequisite for this exact-schema daily file. Keep cached data.
    missing_all_time = []

def _extract_symbol_frame(downloaded, symbol):
    if downloaded is None or not isinstance(downloaded, pd.DataFrame):
        return pd.DataFrame()
    if downloaded.empty:
        return pd.DataFrame()

    if isinstance(downloaded.columns, pd.MultiIndex):
        level0 = downloaded.columns.get_level_values(0)
        level1 = downloaded.columns.get_level_values(1)

        if symbol in level0:
            frame = downloaded[symbol].copy()
        elif symbol in level1:
            frame = downloaded.xs(
                symbol,
                axis=1,
                level=1,
                drop_level=True,
            ).copy()
        else:
            return pd.DataFrame()
    else:
        frame = downloaded.copy()

    return frame


if missing_all_time:
    if globals().get("COMPACT_MODE", False):
        _compact_mark_stage("five_year_ranges", 1800, CACHE_DIR / "compact_stage.json")
    print(
        f"Building five-year high/low history for "
        f"{len(missing_all_time):,} uncached tickers..."
    )

    batch_size = 5 if globals().get("RESEARCH_MODE", False) else 25
    batches = [
        missing_all_time[start:start + batch_size]
        for start in range(0, len(missing_all_time), batch_size)
    ]

    def fetch_all_time_batch(batch):
        try:
            history_start, history_end = five_year_history_request(TARGET_DATE)
            hist = yf.download(
                tickers=batch,
                start=history_start,
                end=history_end,
                interval="1d",
                auto_adjust=False,
                actions=False,
                threads=False,
                progress=False,
                group_by="ticker",
                timeout=20,
            )
            return batch, hist, None
        except Exception as exc:
            return batch, pd.DataFrame(), exc

    print(
        f"Fetching all-time price extremes in {len(batches):,} batches "
        f"with {DOWNLOAD_BATCH_WORKERS} workers."
    )
    with ThreadPoolExecutor(max_workers=DOWNLOAD_BATCH_WORKERS) as executor:
        future_map = {
            executor.submit(fetch_all_time_batch, batch): batch
            for batch in batches
        }
        for future in tqdm(
            as_completed(future_map),
            total=len(future_map),
            desc="Fetching five-year high/low data",
        ):
            batch, hist, error = future.result()
            if error is not None:
                print(f"All-time history batch failed: {error}")
            for symbol in batch:
                frame = _extract_symbol_frame(hist, symbol)
                if frame.empty:
                    continue

                values = five_year_extremes(frame, TARGET_DATE)
                if pd.notna(values["high"]) or pd.notna(values["low"]):
                    all_time_cache[symbol] = {
                        "All-Time High": values["high"],
                        "All-Time Low": values["low"],
                        "All-Time High Date": values.get("high_date"),
                        "All-Time Low Date": values.get("low_date"),
                        "period": values["period"],
                        "schema_version": 1,
                        "target_date": TARGET_DATE_STR,
                        "updated_at": utc_now_iso(),
                        "source": "Yahoo 5-year daily history (split-adjusted OHLC)",
                    }

            # Preserve completed batches if a later request fails.
            save_pickle_file(FIVE_YEAR_CACHE_FILE, all_time_cache)
            if globals().get("RESEARCH_MODE", False):
                _range_progress = result_df.copy()
                for _range_column in ("All-Time High", "All-Time Low", "All-Time High Date", "All-Time Low Date"):
                    _range_progress[_range_column] = _range_progress["Yahoo Ticker"].map(
                        lambda ticker: all_time_cache.get(ticker, {}).get(_range_column))
                _range_progress["All-Time High/Low Period"] = _range_progress["Yahoo Ticker"].map(
                    lambda ticker: all_time_cache.get(ticker, {}).get("period", "rolling five years; unavailable"))
                _range_progress["All-Time High/Low Source"] = _range_progress["Yahoo Ticker"].map(
                    lambda ticker: all_time_cache.get(ticker, {}).get("source"))
                _range_progress["5-Year High"] = _range_progress["All-Time High"]
                _range_progress["5-Year Low"] = _range_progress["All-Time Low"]
                _research_checkpoint(_range_progress)
            print(f"Collection progress: Five-year batch saved; {len(all_time_cache) - 1} histories cached", flush=True)

# Current candidates that hit provider rate limits early get one bounded late pass.
# Existing values and the exact five-year/session definition remain unchanged.
try:
    from five_year_recovery import recover_priority_histories
except ImportError:
    try:
        from collectors.five_year_recovery import recover_priority_histories
    except ImportError:
        recover_priority_histories = None
if recover_priority_histories is not None and missing_all_time:
    _five_year_recovery = recover_priority_histories(
        result_df, all_time_cache, TARGET_DATE, archive_capture=ARCHIVE_CAPTURE,
        fetch_batch=fetch_all_time_batch, extract_frame=_extract_symbol_frame,
        calculate_extremes=five_year_extremes,
        save_cache=lambda cache: save_pickle_file(FIVE_YEAR_CACHE_FILE, cache),
        updated_at=utc_now_iso,
    )
    print("Five-year current-profile recovery:", _five_year_recovery, flush=True)

all_time_rows = []
for _, row in result_df.iterrows():
    symbol = row["Yahoo Ticker"]
    cached = all_time_cache.get(symbol, {})

    ath = safe_number(cached.get("All-Time High"))
    atl = safe_number(cached.get("All-Time Low"))

    all_time_rows.append({
        "Yahoo Ticker": symbol,
        "All-Time High": ath,
        "All-Time Low": atl,
        "All-Time High Date": cached.get("All-Time High Date", np.nan),
        "All-Time Low Date": cached.get("All-Time Low Date", np.nan),
        "All-Time High/Low Period": cached.get("period", "rolling five years; unavailable"),
        "All-Time High/Low Source": cached.get(
            "source",
            "Yahoo 5-year daily history (split-adjusted OHLC)"
            if pd.notna(ath) or pd.notna(atl) else np.nan,
        ),
    })

save_pickle_file(
    FIVE_YEAR_CACHE_FILE,
    all_time_cache,
)

all_time_df = pd.DataFrame(all_time_rows)
result_df = result_df.merge(
    all_time_df,
    on="Yahoo Ticker",
    how="left",
)

_range_price = pd.to_numeric(result_df["Price"], errors="coerce")
_range_high = pd.to_numeric(result_df["All-Time High"], errors="coerce")
_range_low = pd.to_numeric(result_df["All-Time Low"], errors="coerce")
result_df["From All-Time High %"] = np.where(
    np.isfinite(_range_high) & (_range_high > 0) & np.isfinite(_range_price),
    ((_range_price / _range_high) - 1) * 100.0, np.nan)
result_df["From All-Time Low %"] = np.where(
    np.isfinite(_range_low) & (_range_low > 0) & np.isfinite(_range_price),
    ((_range_price / _range_low) - 1) * 100.0, np.nan)


result_df["5-Year High"] = result_df["All-Time High"]
result_df["5-Year Low"] = result_df["All-Time Low"]
result_df["From 5-Year High %"] = result_df["From All-Time High %"]
result_df["From 5-Year Low %"] = result_df["From All-Time Low %"]
_research_checkpoint(result_df)

def performance_4_hours_from_bars(
    frame,
    target_date,
    snapshot_asof=None,
    regular_open_time="09:30",
    regular_close_time="16:00",
):
    """Calculate 4-hour change from completed target-date regular-session bars.

    Yahoo 5-minute timestamps label bar starts. Only starts in [09:30, 16:00)
    are regular-session bars; each close timestamp is start + 5 minutes. The
    endpoint must have closed by snapshot_asof. The baseline is the last finite,
    positive Close at/before endpoint - 4h and no more than 5 minutes stale.
    """
    source = (
        "Yahoo 5-minute bars within the target-date NYSE calendar session; "
        "close time=start+5m; endpoint=last completed close at/before snapshot "
        "as-of; baseline=last finite positive Close at/before endpoint minus "
        "4 hours, no more than 5 minutes stale"
    )
    result = {
        "value": np.nan,
        "status": "NO_ELIGIBLE_REGULAR_SESSION_BARS",
        "endpoint_timestamp": "",
        "baseline_timestamp": "",
        "source": source,
    }
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return result
    if "Close" not in frame.columns:
        result["status"] = "CLOSE_COLUMN_MISSING"
        return result

    start_index = pd.to_datetime(frame.index, errors="coerce")
    valid_index = start_index.notna()
    if not valid_index.any():
        return result
    bars = frame.loc[valid_index].copy()
    start_index = start_index[valid_index]
    if getattr(start_index, "tz", None) is None:
        # yfinance multi-symbol intraday downloads normally use UTC when naive.
        start_index = start_index.tz_localize("UTC")
    bars.index = start_index.tz_convert("America/New_York")

    target_day = pd.Timestamp(target_date).date()
    session_open = pd.Timestamp(regular_open_time).time()
    session_close = pd.Timestamp(regular_close_time).time()
    in_target_session = (
        (bars.index.date == target_day) &
        (bars.index.time >= session_open) &
        (bars.index.time < session_close)
    )
    bars = bars.loc[in_target_session].sort_index()
    close_times = bars.index + pd.Timedelta(minutes=5)

    if snapshot_asof is not None:
        try:
            asof = pd.Timestamp(snapshot_asof)
            if asof.tzinfo is None:
                asof = asof.tz_localize("America/New_York")
            else:
                asof = asof.tz_convert("America/New_York")
        except (TypeError, ValueError):
            result["status"] = "INVALID_SNAPSHOT_AS_OF"
            return result
        completed_by_snapshot = close_times <= asof
        bars = bars.loc[completed_by_snapshot]
        close_times = close_times[completed_by_snapshot]
    if bars.empty:
        return result

    bars.index = close_times
    endpoint_ts = bars.index[-1]
    result["endpoint_timestamp"] = endpoint_ts.isoformat()
    endpoint_close = pd.to_numeric(
        bars["Close"],
        errors="coerce",
    ).iloc[-1]
    if (
        pd.isna(endpoint_close) or
        not np.isfinite(float(endpoint_close)) or
        float(endpoint_close) <= 0
    ):
        result["status"] = "ENDPOINT_PRICE_INVALID"
        return result

    baseline_target = endpoint_ts - pd.Timedelta(hours=4)
    closes = pd.to_numeric(bars["Close"], errors="coerce")
    finite = pd.Series(
        np.isfinite(closes.to_numpy(dtype=float)),
        index=closes.index,
    )
    positive = finite & closes.gt(0)
    candidates = closes.loc[(closes.index <= baseline_target) & positive]
    if candidates.empty:
        result["status"] = "BASELINE_NOT_FOUND"
        return result

    baseline_ts = candidates.index[-1]
    baseline_close = float(candidates.iloc[-1])
    result["baseline_timestamp"] = baseline_ts.isoformat()
    if baseline_target - baseline_ts > pd.Timedelta(minutes=5):
        result["status"] = "BASELINE_TOO_OLD"
        return result

    result["value"] = (
        (float(endpoint_close) / baseline_close) - 1.0
    ) * 100.0
    result["status"] = "OK"
    return result

# 4-HOUR PERFORMANCE + AFTER-HOURS CLOSE / CHANGE / VOLUME
# ------------------------------------------------------------
# Yahoo supports intraday bars with pre/post market data. 5-minute bars
# give a practical free approximation to Finviz's intraday fields.

for col in [
    "Performance (4 Hours)",
    "Performance (4 Hours) Source",
    "Performance (4 Hours) Status",
    "Performance (4 Hours) Endpoint Timestamp",
    "Performance (4 Hours) Baseline Timestamp",
    "After-Hours Close",
    "After-Hours Change",
    "After-Hours Volume",
    "After-Hours Source",
    "Trades",
    "Trades Source",
]:
    if col not in result_df.columns:
        result_df[col] = np.nan

# Do not invent "Trades". Yahoo OHLCV bars do not expose an official
# daily transaction-count field.
result_df["Trades Source"] = (
    "Unavailable from free Yahoo OHLCV; not substituted"
)

if globals().get("COMPACT_MODE", False):
    _compact_mark_stage("intraday_performance", 1800, CACHE_DIR / "compact_stage.json")
target_date_obj = pd.Timestamp(TARGET_DATE_STR).date()
market_close_clock = MARKET_CLOSE_ET.time()
_intraday_batch_size = 5 if globals().get("RESEARCH_MODE", False) else 25
for _offset in range(0, len(selected_symbols), _intraday_batch_size):
    _batch_symbols = selected_symbols[_offset:_offset + _intraday_batch_size]
    try:
        intraday = yf.download(
            tickers=_batch_symbols, period="5d", interval="5m", prepost=True,
            auto_adjust=False, actions=False, threads=False, progress=False,
            group_by="ticker", timeout=12,
        )
    except Exception:
        intraday = pd.DataFrame()
    for idx, row in result_df.loc[result_df["Yahoo Ticker"].isin(_batch_symbols)].iterrows():
        symbol = row["Yahoo Ticker"]
        frame = _extract_symbol_frame(intraday, symbol)
        performance_4h = performance_4_hours_from_bars(
            frame,
            TARGET_DATE_STR,
            NOW_ET,
            MARKET_OPEN_ET.strftime("%H:%M"),
            MARKET_CLOSE_ET.strftime("%H:%M"),
        )
        result_df.at[idx, "Performance (4 Hours)"] = performance_4h["value"]
        result_df.at[idx, "Performance (4 Hours) Source"] = performance_4h["source"]
        result_df.at[idx, "Performance (4 Hours) Status"] = performance_4h["status"]
        result_df.at[idx, "Performance (4 Hours) Endpoint Timestamp"] = (
            performance_4h["endpoint_timestamp"]
        )
        result_df.at[idx, "Performance (4 Hours) Baseline Timestamp"] = (
            performance_4h["baseline_timestamp"]
        )
        if frame.empty:
            continue

        try:
            dt_index = pd.to_datetime(
                frame.index,
                errors="coerce",
            )
            frame = frame.loc[dt_index.notna()].copy()
            dt_index = dt_index[dt_index.notna()]

            if getattr(dt_index, "tz", None) is None:
                # yfinance multi-symbol intraday downloads normally use UTC
                # when tz is absent.
                dt_index = dt_index.tz_localize("UTC")
            dt_index = dt_index.tz_convert("America/New_York")
            frame.index = dt_index

            day = frame[
                pd.Series(
                    frame.index.date == target_date_obj,
                    index=frame.index,
                )
            ].copy()
            if day.empty:
                continue

            regular = day[
                (day.index.time >= MARKET_OPEN_ET.time()) &
                (day.index.time <= market_close_clock)
            ].copy()

            if not regular.empty:
                close_series = pd.to_numeric(
                    regular["Close"],
                    errors="coerce",
                ).dropna()

                if not close_series.empty:
                    last_ts = close_series.index[-1]
                    last_close = float(close_series.iloc[-1])
                    after = day[
                        day.index > MARKET_CLOSE_ET
                    ].copy()

                    # Cap at 8 PM Eastern.
                    after = after[
                        after.index.time <=
                        pd.Timestamp("20:00").time()
                    ]

                    if not after.empty:
                        ah_close_series = pd.to_numeric(
                            after["Close"],
                            errors="coerce",
                        ).dropna()

                        if not ah_close_series.empty:
                            ah_close = float(
                                ah_close_series.iloc[-1]
                            )
                            result_df.at[
                                idx,
                                "After-Hours Close",
                            ] = ah_close

                            if last_close != 0:
                                result_df.at[
                                    idx,
                                    "After-Hours Change",
                                ] = (
                                    (ah_close / last_close) - 1
                                ) * 100.0

                        if "Volume" in after.columns:
                            ah_volume = verified_yahoo_extended_volume(after["Volume"])
                            result_df.at[
                                idx,
                                "After-Hours Volume",
                            ] = float(ah_volume)

                        result_df.at[
                            idx,
                            "After-Hours Source",
                        ] = "Yahoo 5-minute pre/post bars"
        except Exception:
            continue
    _research_checkpoint(result_df)
    print(f"Collection progress: Intraday {_offset + len(_batch_symbols)}/{len(selected_symbols)} saved", flush=True)


print(
    "Revenue surprise coverage: "
    f"{result_df['Revenue Surprise %'].notna().mean() * 100:.1f}%"
)
print(
    "Institutional transactions estimate coverage: "
    f"{result_df['Institutional Transactions % Est'].notna().mean() * 100:.1f}%"
)
print(
    "LT Debt/Equity coverage: "
    f"{result_df.get('LT Debt/Equity', pd.Series(np.nan, index=result_df.index)).notna().mean() * 100:.1f}%"
)
print(
    "All-time high/low coverage: "
    f"{result_df['All-Time High'].notna().mean() * 100:.1f}%"
)
print(
    "4-hour performance coverage: "
    f"{result_df['Performance (4 Hours)'].notna().mean() * 100:.1f}%"
)
print(
    "After-hours close coverage: "
    f"{result_df['After-Hours Close'].notna().mean() * 100:.1f}%"
)


# Promote tested source fields after legacy enrichment so retries cannot overwrite them.
if _tested_enrichment is not None:
    try:
        result_df = _tested_enrichment.apply_tradingview(result_df)
        _tested_enrichment.deadline = time.monotonic() + 120
        ticker_column = result_df.get("Yahoo Ticker", result_df.get("Ticker", pd.Series(dtype=object)))
        market_tickers = list(dict.fromkeys(
            str(value).upper().replace("-", ".")
            for value in ticker_column.dropna()
            if str(value).strip()
        ))
        alpaca_market_data = _tested_enrichment.alpaca_volume(market_tickers)
        result_df = _tested_enrichment.apply_short_interest(result_df)
        from balance_ratios import annotate_ratio_sources
        result_df = annotate_ratio_sources(result_df, fundamental_cache, selected_cache)
        from sec_fields import apply_sec_quick_ratios, apply_sec_long_term_debt_equity
        result_df = apply_sec_quick_ratios(result_df, _tested_enrichment)
        result_df = apply_sec_long_term_debt_equity(result_df, _tested_enrichment)
        from ratio_source_candidates import apply_tradingview_ratio_candidates
        result_df = apply_tradingview_ratio_candidates(result_df, _tested_enrichment)
        from sec_fiscal_eps import apply_sec_fiscal_eps
        result_df = apply_sec_fiscal_eps(result_df, _tested_enrichment)
        from sec_share_snapshots import apply_share_exceptions
        result_df = apply_share_exceptions(result_df, _tested_enrichment)
        from ownership_fields import apply_current_share_basis
        result_df = apply_current_share_basis(result_df, _tested_enrichment)
        from short_history_fields import apply_short_history
        result_df = apply_short_history(result_df, _tested_enrichment)
        from market_fields import apply_sip_after_hours
        _tested_enrichment.deadline = time.monotonic() + 35
        result_df = apply_sip_after_hours(result_df, _tested_enrichment)
        result_df = _tested_enrichment.finalize(result_df)
        print("Tested field enrichment saved with source records and conflict flags.")
    except Exception as exc:
        result_df["Enrichment Source Status"] = "INTEGRATION_FAILED_" + type(exc).__name__
        print(f"Tested enrichment retained available fallbacks: {type(exc).__name__}")

# The new screener's bounded financial stage fills only real remaining gaps.
# Each Yahoo ticker request is isolated and checkpoints survive later failure.
if globals().get("RESEARCH_MODE", False):
    _financial_seconds = int(os.environ.get("SCREENER_FINANCIAL_SECONDS", "600"))
    _financial_output = _BootstrapPath(os.environ.get("SCREENER_SOURCE_OUTPUT_DIR", os.environ.get("SCREENER_RESULTS_DIR", "results"))) / "financial_apis"
    _research_checkpoint(result_df)
    _compact_mark_stage("financial_fields", _financial_seconds + 60, CACHE_DIR / "compact_stage.json")
    try:
        from collectors.financial_enrichment import enrich_financial_fields
        _ownership_snapshots = {symbol: record.get("total_ownership_snapshots", {})
            for symbol, record in advanced_cache.items() if isinstance(record, dict)}
        result_df, _financial_report = enrich_financial_fields(
            result_df, TARGET_DATE_STR, _financial_output,
            cache_dir=CACHE_DIR, seconds=_financial_seconds, env=os.environ,
            on_checkpoint=_research_checkpoint, progress=lambda message: print(message, flush=True),
            snapshot_cache=_ownership_snapshots)
    except Exception as exc:
        result_df["Financial Enrichment Status"] = "PARTIAL_" + type(exc).__name__
        print(f"Financials: optional stage stopped; saved values preserved ({type(exc).__name__})", flush=True)
    finally:
        _research_checkpoint(result_df)
        _compact_mark_stage("final_fields_and_exports", 180, CACHE_DIR / "compact_stage.json")

# ============================================================
# FINAL DERIVED FIELDS
# ============================================================

result_df["Analyst Target Upside"] = (
    (
        result_df["Analyst Target Mean"] /
        result_df["Price"] - 1
    ) * 100
)

result_df["Float Turnover"] = (
    result_df["Volume"] /
    result_df["Shares Float"]
)

result_df["Short Interest Change %"] = (
    (
        result_df["Short Interest"] /
        result_df["Short Interest Previous Month"] - 1
    ) * 100
)

last_earnings_date = pd.to_datetime(
    result_df.get(
        "Last Earnings Report Date",
        pd.Series(pd.NaT, index=result_df.index),
    ),
    errors="coerce",
)

days_since_earnings = (
    TARGET_DATE.normalize() -
    last_earnings_date.dt.normalize()
).dt.days

days_to_earnings = pd.to_numeric(
    result_df.get(
        "Days to Earnings",
        pd.Series(np.nan, index=result_df.index),
    ),
    errors="coerce",
)

result_df["Earnings Risk"] = np.select(
    [
        days_to_earnings.between(0, 7, inclusive="both"),
        days_since_earnings.between(0, 3, inclusive="both"),
        result_df.get(
            "Earnings/Guidance Flag",
            pd.Series(False, index=result_df.index),
        ).fillna(False).astype(bool),
        days_to_earnings.notna() | last_earnings_date.notna(),
    ],
    [
        "Upcoming Earnings Within 7 Days",
        "Reported Within Past 3 Days",
        "Recent Earnings/Guidance News",
        "No Immediate Earnings Risk",
    ],
    default="Earnings Timing Unknown",
)

# Missing extended volume is not a verified zero.
_ah_volume_missing = result_df["After-Hours Volume"].isna()
result_df.loc[_ah_volume_missing, "After-Hours Source"] = (
    "Yahoo pre/post bars; after-hours volume unavailable"
)
result_df["Run Timestamp ET"] = NOW_ET.strftime(
    "%Y-%m-%d %I:%M:%S %p %Z"
)
result_df["Universe Source"] = universe_source
result_df["Filter Match"] = result_df["Current Filter Match"] if ARCHIVE_CAPTURE else True

_core_metadata_columns = [
    "Company",
    "Sector",
    "Industry",
    "Sector Source",
    "SEC SIC Enriched",
    "SEC SIC Description Enriched",
    "Market Cap",
    "Shares Float",
    "Sales",
    "Short Float",
    "Earnings Date",
    "Earnings Source",
    "News Title",
]
_existing_core_metadata = [
    column
    for column in _core_metadata_columns
    if column in result_df.columns
]

if _existing_core_metadata:
    result_df["Core Metadata Coverage %"] = (
        result_df[_existing_core_metadata]
        .notna()
        .mean(axis=1)
        * 100
    ).round(1)
else:
    result_df["Core Metadata Coverage %"] = np.nan

result_df["Data Quality Notes"] = (
    "Daily prices use Yahoo with Stooq backup. Nasdaq Trader supplies the "
    "listing universe. Tested TradingView fields and FINRA reported short "
    "interest are used where available; Short Ratio uses 63 completed Alpaca "
    "SIP volume sessions. Other fields retain existing provider definitions. "
    "See Field Provenance File for selected and prior values, source dates, "
    "missing candidates and conflicts."
)


# ============================================================
# FINAL COLUMN ORDER
# ============================================================

primary_columns = [
    "Ticker",
    "Company",
    "Sector",
    "Industry",
    "Exchange",
    "Market Cap",
    "Market Cap Source",
    "Size Status",
    "Shares Float",
    "Float Status",
    "Float Source",
    "Float Date",
    "Float %",
    "Float % Status",
    "Shares Outstanding",
    "Shares Outstanding Source",
    "Shares Outstanding Basis",
    "Shares Outstanding As Of",
    "Shares Outstanding Filed",
    "Shares Outstanding Retrieved At",
    "Float % Source",
    "Float % Basis",
    "Float Denominator Shares",
    "Price",
    "Change",
    "Performance (Week)",
    "Performance (Month)",
    "Performance (Quarter)",
    "Performance (Half Year)",
    "Performance (YTD)",
    "Performance (Year)",
    "Performance (4 Hours)",
    "Performance (4 Hours) Source",
    "All-Time High",
    "From All-Time High %",
    "All-Time Low",
    "From All-Time Low %",
    "All-Time High Date",
    "All-Time Low Date",
    "All-Time High/Low Period",
    "All-Time High/Low Source",
    "Relative Volume",
    "Volume",
    "Average Volume",
    "Dollar Volume",
    "Relative Strength Index (14)",
    "Average True Range",
    "20-Day Simple Moving Average",
    "50-Day Simple Moving Average",
    "200-Day Simple Moving Average",
    "50-Day High",
    "50-Day Low",
    "52-Week High",
    "52-Week Low",
    "Gap",
    "Change from Open",
    "Open",
    "High",
    "Low",
    "Prev Close",
    "Trades",
    "Trades Source",
    "After-Hours Close",
    "After-Hours Change",
    "After-Hours Volume",
    "After-Hours Source",
]

fundamental_columns = [
    "EPS (ttm)",
    "EPS Next Q",
    "EPS Growth This Year",
    "Sales Growth Quarter Over Quarter",
    "EPS Growth Quarter Over Quarter",
    "EPS Surprise",
    "Revenue Surprise %",
    "Revenue Surprise Estimate",
    "Revenue Surprise Actual",
    "Revenue Surprise Date",
    "Revenue Surprise Source",
    "Sales",
    "Financial Data Source",
    "EV/EBITDA",
    "P/E",
    "Forward P/E",
    "Price/Sales",
    "Price/Book",
    "Current Ratio",
    "Quick Ratio",
    "Quick Ratio Source",
    "Quick Ratio Basis",
    "Quick Ratio Retrieved At",
    "Total Debt/Equity",
    "Total Debt/Equity Source",
    "Total Debt/Equity Basis",
    "Total Debt/Equity Retrieved At",
    "LT Debt/Equity",
    "LT Debt/Equity Source",
    "LT Debt/Equity Basis",
    "LT Debt/Equity Status",
    "LT Debt/Equity Period End",
    "LT Debt/Equity Retrieved At",
    "Gross Margin",
    "Operating Margin",
    "Profit Margin",
    "Return on Assets",
    "Return on Equity",
    "Free Cash Flow",
    "Operating Cash Flow",
    "Total Cash",
    "Total Debt",
    "Insider Ownership",
    "Insider Ownership Source",
    "Insider Ownership Basis",
    "Insider Ownership Retrieved At",
    "Insider Transactions % Est",
    "Insider Transactions % Basis",
    "Insider Buy Count 180D",
    "Insider Sell Count 180D",
    "Insider Buy Shares 180D",
    "Insider Sell Shares 180D",
    "Insider Net Shares 180D",
    "Insider Buy Value 180D",
    "Insider Sell Value 180D",
    "Insider Net Value 180D",
    "Latest Insider Transaction Date",
    "Latest Insider Transaction Type",
    "Latest Insider Name",
    "Latest Insider Relation",
    "Insider Activity Flag",
    "Insider Source",
    "Institutional Ownership",
    "Institutional Ownership Source",
    "Institutional Ownership Basis",
    "Institutional Ownership Retrieved At",
    "Institutional Transactions % Est",
    "Institutional Transactions Source",
    "Institutional Transactions Basis",
    "Institutional Transactions Status",
    "Institutional Transactions Report Date",
    "Institutional Transactions Holder Count",
    "Institutional Transactions Retrieved At",
    "Short Float",
    "Short Ratio",
    "Short Interest",
    "Short Interest Previous Month",
    "Short Interest Change %",
    "Beta",
    "Beta Source",
]

earnings_analyst_columns = [
    "Earnings Risk",
    "Earnings Date",
    "Earnings Source",
    "Days to Earnings",
    "Last Earnings Report Date",
    "EPS Estimate Last Report",
    "EPS Actual Last Report",
    "Revenue Estimate Next Q",
    "EPS Revisions 30D Net",
    "Analyst Recom",
    "Analyst Count",
    "Analyst Target Low",
    "Analyst Target Mean",
    "Analyst Target High",
    "Analyst Target Upside",
    "Latest Analyst Action Date",
    "Latest Analyst Firm",
    "Latest Analyst Action",
    "Analyst Actions 30D",
]

news_columns = [
    "News Time",
    "News Title",
    "News Date", "News Days Old",
    "News 2w", "News 2w Date", "News 2w Days Old",
    "News 3w", "News 3w Date", "News 3w Days Old",
    "News 4w", "News 4w Date", "News 4w Days Old",
    "News 2w URL", "News 2w Published At", "News 2w Status",
    "News 3w URL", "News 3w Published At", "News 3w Status",
    "News 4w URL", "News 4w Published At", "News 4w Status",
    "News Title 2",
    "News Title 3",
    "News URL", "News URL 2", "News URL 3", "News Published At",
    "News Published At 2", "News Published At 3",
    "News Count 24H",
    "News Count Lookback",
    "Daily Digest",
    "Catalyst Flags",
    "Offering/Dilution Flag",
    "FDA/Clinical Flag",
    "Earnings/Guidance Flag",
    "M&A Flag",
    "Contract/Partnership Flag",
    "Analyst News Flag",
    "News Source Method",
    "News Status",
]

added_technical_columns = [
    "Maximum Drawdown (20D)",
    "Maximum Drawdown (63D)",
    "Maximum Drawdown (126D)",
    "Data Date",
    "Price Source",
    "Average Volume (20D)",
    "Average Dollar Volume (20D)",
    "ATR %",
    "Volume vs 5D Average",
    "Highest Volume 20D",
    "Float Turnover",
    "Daily Range %",
    "Close Location %",
    "Consecutive Up Days",
    "Consecutive Down Days",
    "20-Day High",
    "20-Day Low",
    "QQQ Change",
    "QQQ Performance (Week)",
    "QQQ Performance (Month)",
    "Relative Strength vs QQQ (Day)",
    "Relative Strength vs QQQ (Week)",
    "Relative Strength vs QQQ (Month)",
    "Volatility (Week)",
    "Volatility (Month)",
]

quality_columns = [
    "Foreign Check",
    "Market Cap Verified",
    "Float Verified",
    "Core Metadata Coverage %",
    "Fundamental Cache Status",
    "News Cache Status",
    "SEC Cache Status",
    "Universe Source",
    "Run Timestamp ET",
    "Data Quality Notes",
]

try:
    from screener.news_history import rebucket_news_frame
except ModuleNotFoundError:
    print("Weekly news exports require the repository history helper; standalone current news retained.")
else:
    result_df = rebucket_news_frame(result_df, SOURCE_SNAPSHOT_CUTOFF)
ordered_columns = []
for column in (
    primary_columns +
    fundamental_columns +
    earnings_analyst_columns +
    news_columns +
    added_technical_columns +
    quality_columns
):
    if (
        column in result_df.columns and
        column not in ordered_columns
    ):
        ordered_columns.append(column)

if globals().get("COMPACT_MODE", False):
    _research_checkpoint(result_df)
    _compact_mark_stage("export", 120, CACHE_DIR / "compact_stage.json")
    _full = result_df.copy()
    _full.to_csv(RESULTS_DIR / "compact_extended.csv", index=False)
    from screener.compact import atomic_json as _compact_json
    _compact_json(RESULTS_DIR / "compact_collection_report.json", {
        "session": TARGET_DATE_STR, "discovered": len(symbols),
        "technical_rows": len(technical_df), "detail_rows": len(price_filtered),
        "test_sample_limit": _test_sample_limit,
        "test_sample_eligible_candidates": _test_sample_total if _test_sample_limit else None,
        "test_sample_selected_candidates": _test_sample_selected,
        "test_only": bool(_test_sample_limit),
        "test_universe": globals().get("_COMPACT_TEST_UNIVERSE"),
        "failed_price_symbols": failed_daily_symbols,
        "metadata_deferred_symbols": compact_metadata_deferred,
        "compact_fallback_policy": "Valid cached fallbacks reused; uncached per-stock SEC/sector/selected duplicate requests deferred; final bulk adapters retained",
        "price_session": TARGET_DATE_STR, "news_insider_cutoff_utc": SOURCE_SNAPSHOT_CUTOFF_ISO,
        "collected_utc": utc_now_iso(), "research_mode": RESEARCH_MODE, "yahoo_request_report": _YAHOO_CLIENT.gate.report() if _YAHOO_CLIENT else None})

if ARCHIVE_CAPTURE and not globals().get("COMPACT_MODE", False):
    if _YAHOO_CLIENT is not None:
        _capture_context["yahoo_request_report"] = _YAHOO_CLIENT.gate.report()
        result_df["Detail Collection Status"] = "DETAILS_ATTEMPTED"
        if _capture_context["yahoo_request_report"]["optional_stops"]:
            result_df.loc[result_df["Detail Collection Tier"].eq("RESEARCH_SAMPLE"),
                          "Detail Collection Status"] = "RESEARCH_YAHOO_BUDGET_OR_RATE_LIMIT"
        print(f"Yahoo request report: {_capture_context['yahoo_request_report']}")
    for _label, _cache in [("Fundamental", fundamental_cache), ("News", news_cache), ("SEC", sec_cache)]:
        result_df[f"{_label} Cache Updated At UTC"] = result_df["Yahoo Ticker"].map(
            lambda symbol: _cache.get(symbol, {}).get("updated_at"))
    _capture_context = complete_capture(_capture_context, result_df, universe_df)
    _pointer = os.environ.get("SCREENER_CAPTURE_MANIFEST")
    if _pointer:
        from screener.ledger import atomic_json as _write_capture_pointer
        _write_capture_pointer(_capture_context, _BootstrapPath(_pointer))
    # Existing standalone-style export stays the current filtered view.
    result_df = result_df[result_df["Current Filter Match"]].copy()

internal_columns = {
    "Yahoo Ticker",
    "Country",
    "Known Non-USA",
    "USA Status",
    "Strict Match",
    "Inclusive Match",
    "Verification Notes",
    "Filter Match",
    "Foreign Name Flag",
    "Foreign Country Flag",
    "SEC Foreign Issuer Flag",
    "Foreign Issuer Flag",
    "Security Name",
    "Ticker_Universe",
    "Prefilter Exchange",
    "Prefilter Company",
    "Prefilter Market Cap",
    "Prefilter Price",
    "Prefilter Average Volume",
    "Float Is Approximate",
    "Fundamental Reference Price",
    "SEC CIK",
    "SEC Company",
    "SEC Quick Ratio Evidence",
    "SEC LT Debt/Equity Evidence",
    "SEC EPS Fiscal Transition Evidence",
    "SEC Shares Outstanding",
    "SEC Sales Latest",
    "SEC Net Income Latest",
    "SEC Cash Latest",
    "SEC Total Debt Latest",
    "SEC Data Available",
    "SEC Facts Complete",
    "Latest SEC Filing Date",
    "Latest SEC Filing Form",
    "Latest SEC Filing URL",
    "LT Debt/Equity",
    "Fundamental Error",
    "News Error",
    "Sector Enriched",
    "Industry Enriched",
    "Shares Float Enriched",
    "Float Source Enriched",
    "Float Date Enriched",
    "Shares Outstanding Enriched",
    "Earnings Date Enriched",
    "Days to Earnings Enriched",
    "Last Earnings Date Enriched",
    "Earnings Source Enriched",
    "Sales Enriched",
    "EPS TTM Enriched",
    "Gross Margin Enriched",
    "Operating Margin Enriched",
    "Profit Margin Enriched",
    "Total Debt Enriched",
    "Total Cash Enriched",
    "Operating Cash Flow Enriched",
    "Free Cash Flow Enriched",
    "Current Ratio Enriched",
    "Quick Ratio Enriched",
    "Debt Equity Enriched",
    "Sales Growth QoQ Enriched",
    "Financial Source Enriched",
    "Beta Calculated",
    "Insider Ownership Retry",
}

remaining_columns = [
    column
    for column in result_df.columns
    if (
        column not in ordered_columns and
        column not in internal_columns
    )
]

result_df = result_df[
    ordered_columns + remaining_columns
].copy()

result_df = result_df.sort_values(
    by=[
        "Performance (Week)",
        "Relative Volume",
        "Dollar Volume",
    ],
    ascending=[True, False, False],
    na_position="last",
).reset_index(drop=True)

result_df.insert(
    0,
    "No.",
    np.arange(1, len(result_df) + 1),
)


# ============================================================
# SAVE AND DOWNLOAD ONE CSV
# ============================================================

result_df.to_csv(
    OUTPUT_CSV,
    index=False,
)

# Save an identical permanent copy in Google Drive.
DRIVE_OUTPUT_CSV = RESULTS_DIR / OUTPUT_CSV
shutil.copy2(OUTPUT_CSV, DRIVE_OUTPUT_CSV)

print()
print("=" * 70)
print("RUN COMPLETE")
print(f"Market session: {TARGET_DATE_STR}")
print(f"Final U.S. small-cap stocks: {len(result_df):,}")
print(f"Colab file: {OUTPUT_CSV}")
print(f"Permanent Drive copy: {DRIVE_OUTPUT_CSV}")
print(f"Cache location: {CACHE_DIR}")
print("=" * 70)

# Attempt the normal phone/computer download.
# If the browser blocks or misses the prompt, the Drive copy is already safe.
if not _automation_results:
    try:
        from google.colab import files
        files.download(OUTPUT_CSV)
    except Exception as exc:
        print(f"Automatic download did not open: {exc}")
        print(f"Use the permanent copy: {DRIVE_OUTPUT_CSV}")


