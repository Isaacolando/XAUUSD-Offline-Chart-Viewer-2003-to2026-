# XAUUSD Offline Backtester

A local Django app that turns your `XAUUSD.csv` (1-minute data, 2003–2026) into
a fast, scrollable, TradingView-style candlestick chart — 1m / 5m / 15m / 1h /
4h / Day, smooth zoom & pan, infinite scroll-back through 23 years of history,
jump-to-date, dark/light theme. No commands needed once it's running — just
click timeframe buttons and scroll.

## How it works

- Your CSV is parsed **once** per server run and kept in memory.
- Each timeframe (5m, 15m, 1h, 4h, 1D) is built by resampling the 1‑minute
  data with pandas, then cached to `data/cache/*.parquet` so it's instant on
  every run after the first.
- The chart only ever loads a window of ~1,500 bars at a time. When you
  scroll/zoom toward the left edge, it silently fetches the next older chunk
  and stitches it in — that's what gives you smooth scrolling through 23
  years without loading everything into the browser at once.
- Charting is done with **lightweight-charts** (the open-source library
  TradingView itself publishes), loaded from a CDN.

## Setup

```bash
cd xauusd_backtester
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Put your file here (or point XAUUSD_CSV_PATH at wherever it already lives):
cp /path/to/XAUUSD.csv data/XAUUSD.csv

# Optional but recommended — pre-builds all timeframe caches up front
# instead of paying the resample cost on the first click of each button:
python manage.py build_cache

python manage.py runserver
```

Then open **http://127.0.0.1:8000/** in your browser.

If your CSV lives somewhere else, skip the `cp` and instead run:

```bash
export XAUUSD_CSV_PATH=/full/path/to/XAUUSD.csv     # Windows: set XAUUSD_CSV_PATH=...
```

## CSV format expected

```
<TICKER>,<DTYYYYMMDD>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>
XAUUSD,20030506,000100,341.534,341.95,341.453,341.695,9920
```

`TIME` should be `HHMMSS`, zero-padded to 6 digits. This matches the file
shown in your screenshots exactly — no reformatting needed.

## Using it

- **Timeframe buttons** (top center) switch between 1m/5m/15m/1h/4h/Day —
  each button reloads the most recent chunk for that timeframe.
- **Scroll / drag** the chart left to go back in time — older bars load
  automatically as you approach the edge of what's loaded.
- **Scroll wheel / pinch** zooms; drag to pan. Both are native to
  lightweight-charts, so it feels the same as TradingView.
- **Date picker + Go** jumps straight to a specific day, at the currently
  selected timeframe.
- **Latest** snaps back to the most recent data.
- **Sun/moon icon** toggles dark/light theme.
- Hovering the chart updates the price readout in the top bar to the
  candle under your cursor (crosshair), like a normal trading terminal.

## Notes on scale

23 years of 1‑minute XAUUSD data is a lot of rows (millions). The first
`build_cache` run may take a little while and use a few hundred MB of RAM
while it parses the raw CSV — that's normal and only happens once per
timeframe, ever (the parquet cache is reused on every future run unless you
delete `data/cache/`). If you ever replace `XAUUSD.csv` with an updated
file, delete `data/cache/*.parquet` so it rebuilds from the new data.

## Fully offline use

The chart library currently loads from a CDN
(`unpkg.com/lightweight-charts`). If you want the page to work with zero
internet access, download
`https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js`
once, save it as
`charts/static/charts/js/lightweight-charts.js`, and change the `<script
src=...>` tag in `charts/templates/charts/index.html` to
`{% static 'charts/js/lightweight-charts.js' %}`.

## Drawing tools

A toolbar on the left edge of the chart gives you:

- **Cursor** — default mode, chart pans/zooms normally, and lets you grab
  and move any existing drawing.
- **Trend line** — click a start point, click an end point.
- **Horizontal line** — one click, drawn at that price across the full width.
- **Horizontal ray** — one click; extends horizontally to the right from
  that point only (unlike Horizontal line, which spans both directions).
- **Fibonacci retracement** — click the first swing point, click the
  second; draws the standard 0 / 23.6 / 38.2 / 50 / 61.8 / 78.6 / 100%
  levels between them, extended to the right edge.
- **Rectangle** — click one corner, click the opposite corner.
- **Text label** — click a point, type the label text.

**Selecting a tool arms it for exactly one shape** — once you finish
placing it (or click the same tool button again), it automatically
switches back to Cursor, so you won't accidentally drop several shapes in
a row.

**Every drawing is movable and resizable** while in Cursor mode:
- Trend lines / rectangles / Fibonacci: drag an endpoint or corner to
  resize, or drag the middle of the shape to move the whole thing.
- Horizontal lines / horizontal rays: drag anywhere on the line to change
  its price level (rays also relocate their start point).
- Text labels: drag to reposition.

Press **Esc** to cancel a shape mid-draw. Use the **undo** icon to remove
the last drawing, or the **trash** icon to clear everything on the current
timeframe. Drawings are kept separately per timeframe and saved to your
browser's local storage, so they're still there next time you open the app
(they're per-browser, not synced anywhere).

## Extending it

- The API is plain JSON at `/api/candles?tf=1h&limit=1500` (plus optional
  `before=<unix_seconds>` / `after=<unix_seconds>`), so it's straightforward
  to add your own overlays (moving averages, markers for trade entries/exits,
  drawing tools) in `app.js` using lightweight-charts' `addLineSeries`,
  `setMarkers`, etc.
- `charts/data_engine.py` is the one place that knows about the CSV —
  everything else just calls `query_candles()`.
