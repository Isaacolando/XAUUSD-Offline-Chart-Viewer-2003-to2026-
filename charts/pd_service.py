"""
Bridges the pd_engine detector (charts/pd_engine/) to the chart's windowed
candle API. Detection is run fresh on exactly the window of bars the chart
currently has loaded — same before/after/limit cursor as /api/candles — so
it stays fast (never scans the full 23-year history) and always matches
what's on screen for whichever timeframe is active.

Also derives two overlay concepts that aren't in the base detector's
vocabulary:
  - CE  (Consequent Encroachment): the 50% midpoint of every imbalance /
    inefficiency (FVG, tagged BISI or SIBI by the detector).
  - MT  (Mean Threshold): the 50% midpoint of every other range-based zone
    — order blocks, breaker blocks, displacement candles ("wicks"), and
    equal-high/equal-low clusters ("ranges").

And caps every extending line/box at the bar where price actually returns
to it: an FVG, order block, breaker, displacement box, equal-high/low or
liquidity level, CE or MT line only keeps extending into "the future"
(the right edge of the loaded window) while price hasn't come back to it
yet. The moment price trades back into that range/level, the drawing
stops there — it doesn't keep drawing across bars that already navigated
through it.
"""
import hashlib

from .pd_engine.detector import detect_all
from .pd_engine.models import PDArrayType

SYMBOL = "XAUUSD"

CE_SOURCE_TYPES = {PDArrayType.FVG}
MT_SOURCE_TYPES = {PDArrayType.OB, PDArrayType.BB, PDArrayType.DISPLACEMENT,
                    PDArrayType.EQH, PDArrayType.EQL}

# Types rendered as extending boxes/rays — these are the ones that need a
# "stop at first touch" cap. Everything else (swing pivots, MSS/BOS,
# premium/discount) is rendered as a fixed marker/band and isn't affected.
CAP_TYPES = {PDArrayType.FVG, PDArrayType.OB, PDArrayType.BB, PDArrayType.DISPLACEMENT,
             PDArrayType.EQH, PDArrayType.EQL, PDArrayType.BSL, PDArrayType.SSL}


def _ts(dt):
    return int(dt.timestamp()) if dt is not None else None


def _first_touch_time(d, formed_index, high, low):
    """First bar strictly after formed_index whose range overlaps
    [low, high] — i.e. the first time price actually comes back and
    trades through this level/zone. None if price never returns to it
    within the loaded window (still "unnavigated" — keeps extending)."""
    highs = d["high"].values
    lows = d["low"].values
    n = len(d)
    for k in range(formed_index + 1, n):
        if lows[k] <= high and highs[k] >= low:
            return d["time"].iloc[k]
    return None


def _serialize(p, cap_time):
    return {
        "id": p.id,
        "type": p.type.value,
        "direction": p.direction,
        "high": float(p.high),
        "low": float(p.low),
        "time": _ts(p.formed_time),
        "mitigated": bool(p.mitigated),
        "cap_time": _ts(cap_time),
        "tag": p.meta.get("tag"),
    }


def _derived(kind, source, label, d):
    price = (source.high + source.low) / 2
    cap = _first_touch_time(d, source.formed_index, price, price)
    return {
        "id": hashlib.sha256(f"{kind}|{source.id}".encode()).hexdigest()[:16],
        "type": kind,
        "direction": source.direction,
        "price": float(price),
        "time": _ts(source.formed_time),
        "cap_time": _ts(cap),
        "label": label,
        "source_type": source.type.value,
    }


def detect_window(df_window, timeframe, symbol=SYMBOL,
                   swing_left=2, swing_right=2, eq_tolerance_pct=0.0005, atr_mult=1.5):
    """Run the detector on one already-fetched candle window (a DataFrame
    indexed by UTC datetime, columns open/high/low/close[/volume]) and
    return {"arrays": [...], "ce": [...], "mt": [...]} JSON-ready."""
    if df_window is None or df_window.empty or len(df_window) < (swing_left + swing_right + 1):
        return {"arrays": [], "ce": [], "mt": []}

    d = df_window.reset_index()
    idx_col = d.columns[0]
    if idx_col != "time":
        d = d.rename(columns={idx_col: "time"})

    pd_arrays = detect_all(
        d, timeframe, symbol,
        swing_left=swing_left, swing_right=swing_right,
        eq_tolerance_pct=eq_tolerance_pct, atr_mult=atr_mult,
    )

    caps = {}
    for p in pd_arrays:
        if p.type not in CAP_TYPES:
            continue
        # OB/BB may already carry a mitigated_time from classify_ob_outcomes
        # (a specific "touched but not breached" check) — respect that if
        # present, otherwise fall back to the generic first-touch scan.
        cap = p.mitigated_time or _first_touch_time(d, p.formed_index, p.high, p.low)
        caps[p.id] = cap

    arrays = [_serialize(p, caps.get(p.id)) for p in pd_arrays]
    ce = [_derived("CE", p, f"CE {p.meta.get('tag', p.type.value)}", d)
          for p in pd_arrays if p.type in CE_SOURCE_TYPES]
    mt = [_derived("MT", p, f"MT {p.type.value}", d)
          for p in pd_arrays if p.type in MT_SOURCE_TYPES]

    return {"arrays": arrays, "ce": ce, "mt": mt}
