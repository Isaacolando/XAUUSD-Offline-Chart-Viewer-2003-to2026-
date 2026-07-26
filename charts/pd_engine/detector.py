"""
Deterministic, rules-based PD array detector.

This layer is NOT the RL agent. It is the "eyes": it scans OHLC candles and
outputs labeled PDArray instances from the fixed vocabulary in models.py.
The RL agent (built later) observes this output; it never invents new zone
types and neither does this detector.

Expected input dataframe columns: time (datetime), open, high, low, close,
volume (volume optional).
"""
import pandas as pd
import numpy as np
from .models import PDArray, PDArrayType


# ---------------------------------------------------------------------------
# Swing points (fractals) -> STH / STL
# ---------------------------------------------------------------------------
def detect_swing_points(df, timeframe, symbol, left=2, right=2):
    """A bar is a swing high if its high is the max within [i-left, i+right],
    swing low if its low is the min within that window. Standard fractal swing
    detection."""
    highs = df["high"].values
    lows = df["low"].values
    n = len(df)
    swings = []

    for i in range(left, n - right):
        window_h = highs[i - left:i + right + 1]
        window_l = lows[i - left:i + right + 1]

        if highs[i] == window_h.max() and np.argmax(window_h) == left:
            swings.append(PDArray(
                type=PDArrayType.STH, timeframe=timeframe, symbol=symbol,
                high=highs[i], low=highs[i], formed_index=i,
                formed_time=df["time"].iloc[i], direction="bearish",
                meta={"role": "swing_high"},
            ))
        if lows[i] == window_l.min() and np.argmin(window_l) == left:
            swings.append(PDArray(
                type=PDArrayType.STL, timeframe=timeframe, symbol=symbol,
                high=lows[i], low=lows[i], formed_index=i,
                formed_time=df["time"].iloc[i], direction="bullish",
                meta={"role": "swing_low"},
            ))
    swings.sort(key=lambda p: p.formed_index)
    return swings


def detect_higher_order_swings(swings, timeframe, symbol, base_type, higher_type,
                                left=2, right=2):
    """Apply fractal detection again on a sequence of same-side swings to get
    the next structural order (STH sequence -> ITH, ITH sequence -> LTH; same
    for lows)."""
    same_side = [s for s in swings if s.type == base_type]
    if len(same_side) < left + right + 1:
        return []
    vals = np.array([s.high if base_type in (PDArrayType.STH, PDArrayType.ITH)
                      else s.low for s in same_side])
    out = []
    is_high = base_type in (PDArrayType.STH, PDArrayType.ITH)
    n = len(vals)
    for i in range(left, n - right):
        window = vals[i - left:i + right + 1]
        if is_high and vals[i] == window.max() and np.argmax(window) == left:
            src = same_side[i]
            out.append(PDArray(
                type=higher_type, timeframe=timeframe, symbol=symbol,
                high=src.high, low=src.high, formed_index=src.formed_index,
                formed_time=src.formed_time, direction="bearish",
                meta={"role": "higher_order_swing", "source_id": src.id},
            ))
        if not is_high and vals[i] == window.min() and np.argmin(window) == left:
            src = same_side[i]
            out.append(PDArray(
                type=higher_type, timeframe=timeframe, symbol=symbol,
                high=src.low, low=src.low, formed_index=src.formed_index,
                formed_time=src.formed_time, direction="bullish",
                meta={"role": "higher_order_swing", "source_id": src.id},
            ))
    return out


# ---------------------------------------------------------------------------
# Equal highs / lows -> EQH / EQL
# ---------------------------------------------------------------------------
def detect_equal_highs_lows(swings, timeframe, symbol, tolerance_pct=0.0005):
    """Group STH/STL whose prices sit within tolerance_pct of each other."""
    out = []
    sth = sorted([s for s in swings if s.type == PDArrayType.STH], key=lambda p: p.high)
    stl = sorted([s for s in swings if s.type == PDArrayType.STL], key=lambda p: p.low)

    def group(points, price_attr, pd_type, direction):
        used = set()
        for i, p in enumerate(points):
            if p.id in used:
                continue
            cluster = [p]
            base = getattr(p, price_attr)
            for q in points[i + 1:]:
                if q.id in used:
                    continue
                if abs(getattr(q, price_attr) - base) / base <= tolerance_pct:
                    cluster.append(q)
            if len(cluster) >= 2:
                for c in cluster:
                    used.add(c.id)
                prices = [getattr(c, price_attr) for c in cluster]
                out.append(PDArray(
                    type=pd_type, timeframe=timeframe, symbol=symbol,
                    high=max(prices), low=min(prices),
                    formed_index=max(c.formed_index for c in cluster),
                    formed_time=max(c.formed_time for c in cluster),
                    direction=direction,
                    meta={"member_ids": [c.id for c in cluster], "count": len(cluster)},
                ))
    group(sth, "high", PDArrayType.EQH, "bearish")
    group(stl, "low", PDArrayType.EQL, "bullish")
    return out


# ---------------------------------------------------------------------------
# Liquidity pools -> BSL / SSL (resting above STH/EQH, below STL/EQL)
# ---------------------------------------------------------------------------
def detect_liquidity(swings, eqhl, timeframe, symbol):
    out = []
    for s in swings:
        if s.type == PDArrayType.STH:
            out.append(PDArray(type=PDArrayType.BSL, timeframe=timeframe, symbol=symbol,
                                high=s.high, low=s.high, formed_index=s.formed_index,
                                formed_time=s.formed_time, direction="bearish",
                                meta={"source_id": s.id, "source_type": "STH"}))
        elif s.type == PDArrayType.STL:
            out.append(PDArray(type=PDArrayType.SSL, timeframe=timeframe, symbol=symbol,
                                high=s.low, low=s.low, formed_index=s.formed_index,
                                formed_time=s.formed_time, direction="bullish",
                                meta={"source_id": s.id, "source_type": "STL"}))
    for e in eqhl:
        if e.type == PDArrayType.EQH:
            out.append(PDArray(type=PDArrayType.BSL, timeframe=timeframe, symbol=symbol,
                                high=e.high, low=e.high, formed_index=e.formed_index,
                                formed_time=e.formed_time, direction="bearish",
                                meta={"source_id": e.id, "source_type": "EQH"}))
        elif e.type == PDArrayType.EQL:
            out.append(PDArray(type=PDArrayType.SSL, timeframe=timeframe, symbol=symbol,
                                high=e.low, low=e.low, formed_index=e.formed_index,
                                formed_time=e.formed_time, direction="bullish",
                                meta={"source_id": e.id, "source_type": "EQL"}))
    return out


# ---------------------------------------------------------------------------
# Fair Value Gaps -> FVG, tagged BISI (bullish) / SIBI (bearish)
# ---------------------------------------------------------------------------
def detect_fvg(df, timeframe, symbol):
    """3-candle imbalance: bullish FVG (BISI) when candle1.high < candle3.low;
    bearish FVG (SIBI) when candle1.low > candle3.high."""
    out = []
    highs, lows = df["high"].values, df["low"].values
    for i in range(2, len(df)):
        c1_high, c1_low = highs[i - 2], lows[i - 2]
        c3_high, c3_low = highs[i], lows[i]
        if c3_low > c1_high:
            out.append(PDArray(
                type=PDArrayType.FVG, timeframe=timeframe, symbol=symbol,
                high=c3_low, low=c1_high, formed_index=i,
                formed_time=df["time"].iloc[i], direction="bullish",
                meta={"tag": PDArrayType.BISI.value},
            ))
        elif c3_high < c1_low:
            out.append(PDArray(
                type=PDArrayType.FVG, timeframe=timeframe, symbol=symbol,
                high=c1_low, low=c3_high, formed_index=i,
                formed_time=df["time"].iloc[i], direction="bearish",
                meta={"tag": PDArrayType.SIBI.value},
            ))
    return out


# ---------------------------------------------------------------------------
# Displacement -> large-range candle vs ATR, used to validate OBs
# ---------------------------------------------------------------------------
def compute_atr(df, period=14):
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        (high - low).abs(),
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=1).mean()


def detect_displacement(df, timeframe, symbol, atr_mult=1.5, atr_period=14):
    atr = compute_atr(df, atr_period)
    out = []
    for i in range(1, len(df)):
        body = abs(df["close"].iloc[i] - df["open"].iloc[i])
        if atr.iloc[i] > 0 and body >= atr_mult * atr.iloc[i]:
            direction = "bullish" if df["close"].iloc[i] > df["open"].iloc[i] else "bearish"
            out.append(PDArray(
                type=PDArrayType.DISPLACEMENT, timeframe=timeframe, symbol=symbol,
                high=df["high"].iloc[i], low=df["low"].iloc[i], formed_index=i,
                formed_time=df["time"].iloc[i], direction=direction,
                meta={"body": body, "atr": atr.iloc[i]},
            ))
    return out


# ---------------------------------------------------------------------------
# Order Blocks -> OB (last opposite-color candle before displacement)
# ---------------------------------------------------------------------------
def detect_order_blocks(df, displacements, timeframe, symbol):
    out = []
    for d in displacements:
        i = d.formed_index
        if i - 1 < 0:
            continue
        j = i - 1
        # walk back over same-direction candles to find the last opposite one
        while j > 0:
            candle_bullish = df["close"].iloc[j] > df["open"].iloc[j]
            if d.direction == "bullish" and not candle_bullish:
                break
            if d.direction == "bearish" and candle_bullish:
                break
            j -= 1
        ob_direction = d.direction  # OB takes the displacement's directional bias
        out.append(PDArray(
            type=PDArrayType.OB, timeframe=timeframe, symbol=symbol,
            high=df["high"].iloc[j], low=df["low"].iloc[j], formed_index=j,
            formed_time=df["time"].iloc[j], direction=ob_direction,
            meta={"displacement_id": d.id},
        ))
    return out


# ---------------------------------------------------------------------------
# Breaker Block / Mitigation Block -> derived from OB once price returns
# ---------------------------------------------------------------------------
def classify_ob_outcomes(df, obs, timeframe, symbol):
    """For each OB, check subsequent price action:
    - If close fully breaches through the OB and price later returns to it,
      it becomes a Breaker Block (opposite polarity zone).
    - If price returns into the OB and closes back through the block's
      origin candle open without a full breach, it's flagged as Mitigation.
    Returns updated list (OBs may be relabeled BB/MB) — originals are not
    duplicated, they are reclassified in place.
    """
    closes = df["close"].values
    out = []
    for ob in obs:
        i = ob.formed_index
        breached = False
        for k in range(i + 1, len(df)):
            if ob.direction == "bullish" and closes[k] < ob.low:
                breached = True
                break
            if ob.direction == "bearish" and closes[k] > ob.high:
                breached = True
                break
        if breached:
            new_type = PDArrayType.BB
            new_direction = "bearish" if ob.direction == "bullish" else "bullish"
            ob.type = new_type
            ob.direction = new_direction
            ob.meta["reclassified_from"] = "OB"
        else:
            # mitigation check: price returned into the zone at least once
            touched = False
            for k in range(i + 1, len(df)):
                if ob.low <= df["low"].iloc[k] <= ob.high or ob.low <= df["high"].iloc[k] <= ob.high:
                    touched = True
                    break
            if touched:
                ob.mitigated = True
                ob.mitigated_time = df["time"].iloc[k]
        out.append(ob)
    return out


# ---------------------------------------------------------------------------
# Market Structure Shift / Break of Structure -> MSS / BOS
# ---------------------------------------------------------------------------
def detect_mss_bos(df, swings, timeframe, symbol):
    """BOS: close breaks beyond the most recent swing high/low IN the
    prevailing trend direction (continuation).
    MSS: close breaks beyond the most recent swing high/low AGAINST the
    prevailing trend direction (first sign of reversal)."""
    out = []
    sth = [s for s in swings if s.type == PDArrayType.STH]
    stl = [s for s in swings if s.type == PDArrayType.STL]
    trend = None  # 'up' | 'down'
    closes = df["close"].values

    last_sth = None
    last_stl = None
    sth_iter, stl_iter = iter(sth), iter(stl)
    next_sth = next(sth_iter, None)
    next_stl = next(stl_iter, None)

    for i in range(len(df)):
        while next_sth and next_sth.formed_index <= i:
            last_sth = next_sth
            next_sth = next(sth_iter, None)
        while next_stl and next_stl.formed_index <= i:
            last_stl = next_stl
            next_stl = next(stl_iter, None)

        if last_sth and closes[i] > last_sth.high:
            event_type = PDArrayType.BOS if trend == "up" else PDArrayType.MSS
            out.append(PDArray(
                type=event_type, timeframe=timeframe, symbol=symbol,
                high=closes[i], low=last_sth.high, formed_index=i,
                formed_time=df["time"].iloc[i], direction="bullish",
                meta={"broke_swing_id": last_sth.id},
            ))
            trend = "up"
            last_sth = None
        if last_stl and closes[i] < last_stl.low:
            event_type = PDArrayType.BOS if trend == "down" else PDArrayType.MSS
            out.append(PDArray(
                type=event_type, timeframe=timeframe, symbol=symbol,
                high=last_stl.low, low=closes[i], formed_index=i,
                formed_time=df["time"].iloc[i], direction="bearish",
                meta={"broke_swing_id": last_stl.id},
            ))
            trend = "down"
            last_stl = None
    return out


# ---------------------------------------------------------------------------
# Premium / Discount zones for a given active range
# ---------------------------------------------------------------------------
def compute_premium_discount(range_high, range_low, timeframe, symbol, formed_index, formed_time):
    mid = (range_high + range_low) / 2
    premium = PDArray(type=PDArrayType.PREMIUM, timeframe=timeframe, symbol=symbol,
                       high=range_high, low=mid, formed_index=formed_index,
                       formed_time=formed_time, direction="bearish",
                       meta={"range_high": range_high, "range_low": range_low})
    discount = PDArray(type=PDArrayType.DISCOUNT, timeframe=timeframe, symbol=symbol,
                        high=mid, low=range_low, formed_index=formed_index,
                        formed_time=formed_time, direction="bullish",
                        meta={"range_high": range_high, "range_low": range_low})
    return [premium, discount]


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
def detect_all(df, timeframe, symbol, swing_left=2, swing_right=2,
               eq_tolerance_pct=0.0005, atr_mult=1.5):
    """Run the full detection pipeline on one timeframe's OHLC dataframe.
    Returns a flat list of PDArray instances (unsorted mix of types)."""
    df = df.reset_index(drop=True)

    swings = detect_swing_points(df, timeframe, symbol, swing_left, swing_right)
    ith = detect_higher_order_swings(swings, timeframe, symbol,
                                      PDArrayType.STH, PDArrayType.ITH, swing_left, swing_right)
    itl = detect_higher_order_swings(swings, timeframe, symbol,
                                      PDArrayType.STL, PDArrayType.ITL, swing_left, swing_right)
    lth = detect_higher_order_swings(ith, timeframe, symbol,
                                      PDArrayType.ITH, PDArrayType.LTH, swing_left, swing_right)
    ltl = detect_higher_order_swings(itl, timeframe, symbol,
                                      PDArrayType.ITL, PDArrayType.LTL, swing_left, swing_right)

    eqhl = detect_equal_highs_lows(swings, timeframe, symbol, eq_tolerance_pct)
    liquidity = detect_liquidity(swings, eqhl, timeframe, symbol)
    fvgs = detect_fvg(df, timeframe, symbol)
    displacements = detect_displacement(df, timeframe, symbol, atr_mult)
    obs = detect_order_blocks(df, displacements, timeframe, symbol)
    obs = classify_ob_outcomes(df, obs, timeframe, symbol)
    structure_events = detect_mss_bos(df, swings, timeframe, symbol)

    all_arrays = (swings + ith + itl + lth + ltl + eqhl + liquidity +
                  fvgs + displacements + obs + structure_events)

    # Premium/Discount computed off the most recent STH/STL range, if available
    recent_sth = [s for s in swings if s.type == PDArrayType.STH]
    recent_stl = [s for s in swings if s.type == PDArrayType.STL]
    if recent_sth and recent_stl:
        rng_high = recent_sth[-1].high
        rng_low = recent_stl[-1].low
        if rng_high > rng_low:
            pd_zones = compute_premium_discount(
                rng_high, rng_low, timeframe, symbol,
                len(df) - 1, df["time"].iloc[-1])
            all_arrays += pd_zones

    all_arrays.sort(key=lambda p: p.formed_index)
    return all_arrays


def prune_older_than(pd_arrays, current_time, max_days=60):
    """Drop instances older than the lookback window (spec v2 §4)."""
    cutoff = current_time - pd.Timedelta(days=max_days)
    return [p for p in pd_arrays if p.formed_time >= cutoff]
