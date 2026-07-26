"""
Loads the raw XAUUSD 1-minute CSV once per process, resamples it to any of
the supported timeframes, and caches each resampled timeframe to a parquet
file on disk so subsequent requests (and future runs) are fast.

Expected CSV format (header row present, values comma separated):
    <TICKER>,<DTYYYYMMDD>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>
    XAUUSD,20030506,000100,341.534,341.95,341.453,341.695,9920

TIME is HHMMSS, zero padded to 6 digits.
"""
import threading
from pathlib import Path

import pandas as pd
from django.conf import settings

TIMEFRAMES = {
    "1m": "1min",
    "5m": "5min",
    "15m": "15min",
    "1h": "1h",
    "4h": "4h",
    "1D": "1D",
}

_lock = threading.Lock()
_raw_df = None  # cached in-memory copy of the finest-resolution data
_resampled_cache = {}  # tf -> DataFrame, cached in-memory per process


def _csv_path() -> Path:
    return Path(settings.XAUUSD_CSV_PATH)


def _cache_path(tf: str) -> Path:
    return Path(settings.CACHE_DIR) / f"XAUUSD_{tf}.parquet"


def _load_raw() -> pd.DataFrame:
    """Parse the source CSV once and keep it in memory for the life of the process."""
    global _raw_df
    if _raw_df is not None:
        return _raw_df

    with _lock:
        if _raw_df is not None:
            return _raw_df

        path = _csv_path()
        if not path.exists():
            raise FileNotFoundError(
                f"Couldn't find your data file at {path}. Set XAUUSD_CSV_PATH "
                "(env var) or drop XAUUSD.csv into the data/ folder."
            )

        df = pd.read_csv(
            path,
            header=0,
            names=["ticker", "date", "time", "open", "high", "low", "close", "volume"],
            dtype={"date": "string", "time": "string"},
        )

        # TIME sometimes loses leading zeros if the source ever writes it as a
        # number rather than a string — pad defensively either way.
        ts = (df["date"].str.zfill(8) + df["time"].str.zfill(6))
        df["dt"] = pd.to_datetime(ts, format="%Y%m%d%H%M%S", utc=True)

        df = df[["dt", "open", "high", "low", "close", "volume"]]
        df = df.sort_values("dt").drop_duplicates(subset="dt").set_index("dt")
        df["open"] = df["open"].astype("float32")
        df["high"] = df["high"].astype("float32")
        df["low"] = df["low"].astype("float32")
        df["close"] = df["close"].astype("float32")
        df["volume"] = df["volume"].astype("int32")

        _raw_df = df
        return _raw_df


def _resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    out = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    return out.dropna(subset=["open", "high", "low", "close"])


def get_timeframe(tf: str) -> pd.DataFrame:
    """Return the full OHLCV DataFrame for a timeframe, building/caching it if needed."""
    if tf not in TIMEFRAMES:
        raise ValueError(f"Unsupported timeframe: {tf}")

    if tf in _resampled_cache:
        return _resampled_cache[tf]

    cache_file = _cache_path(tf)
    if cache_file.exists():
        df = pd.read_parquet(cache_file)
        _resampled_cache[tf] = df
        return df

    with _lock:
        if tf in _resampled_cache:
            return _resampled_cache[tf]

        raw = _load_raw()
        if tf == "1m":
            df = raw.copy()
        else:
            df = _resample(raw, TIMEFRAMES[tf])

        cache_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            df.to_parquet(cache_file)
        except Exception:
            pass  # caching is a nice-to-have; serve from memory even if it fails

        _resampled_cache[tf] = df
        return df


def query_window_df(tf: str, before=None, after=None, limit: int = 1500):
    """
    Return the raw OHLCV DataFrame slice for a timeframe window — the exact
    same window `query_candles` builds, but as a DataFrame rather than
    JSON-ready dicts. Used to feed the PD-array detector so it always runs
    on precisely the bars currently on screen (same before/after/limit as
    the matching candle fetch), never the full history.
    """
    df = get_timeframe(tf)

    if before is not None:
        return df[df.index < before].iloc[-limit:]
    elif after is not None:
        return df[df.index >= after].iloc[:limit]
    else:
        return df.iloc[-limit:]


def query_candles(tf: str, before=None, after=None, limit: int = 1500):
    """
    Return up to `limit` candles for a timeframe as a list of dicts, ordered
    oldest -> newest, ready for lightweight-charts.

    - before: only rows strictly before this UTC pandas.Timestamp (older chunk,
      used for "scroll back in time").
    - after: only rows at/after this UTC pandas.Timestamp (used when jumping
      to a specific date).
    - If neither is given, returns the most recent `limit` rows.
    """
    window = query_window_df(tf, before=before, after=after, limit=limit)

    records = []
    for idx, row in window.iterrows():
        records.append(
            {
                "time": int(idx.timestamp()),
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": int(row["volume"]),
            }
        )
    return records


def data_bounds():
    """Earliest/latest timestamp available, from the 1m data (cheap: index min/max)."""
    df = get_timeframe("1m")
    if df.empty:
        return None, None
    return df.index.min().isoformat(), df.index.max().isoformat()
