(function () {
  "use strict";

  const root = document.documentElement;
  const container = document.getElementById("chartContainer");
  const statusBar = document.getElementById("statusBar");
  const priceValueEl = document.getElementById("priceValue");
  const priceTimeEl = document.getElementById("priceTime");

  const EDGE_THRESHOLD = 25; // bars from the visible edge before we fetch more
  const PAGE_SIZE = 1500;

  let currentTf = "1h";
  let data = [];              // ascending array of {time, open, high, low, close, volume} currently in the series
  let loadingOlder = false;
  let loadingNewer = false;
  let noOlderData = false;
  let noNewerData = false;

  // ---------------- Chart setup ----------------

  function themeColors() {
    const dark = root.getAttribute("data-theme") === "dark";
    return {
      bg: dark ? "#0b0e11" : "#f7f6f2",
      text: dark ? "#7c8797" : "#6c6f76",
      grid: dark ? "#182028" : "#ececE5",
      border: dark ? "#212831" : "#dfdcd3",
      crosshair: dark ? "#4a5568" : "#a7a49a",
      bull: dark ? "#3fb68b" : "#157a5b",
      bear: dark ? "#e0575b" : "#c23b3f",
    };
  }

  function chartOptions() {
    const c = themeColors();
    return {
      layout: { background: { color: c.bg }, textColor: c.text, fontFamily: "ui-monospace, SF Mono, Menlo, Consolas, monospace" },
      grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal, vertLine: { color: c.crosshair, width: 1, style: 2 }, horzLine: { color: c.crosshair, width: 1, style: 2 } },
      rightPriceScale: { borderColor: c.border },
      timeScale: { borderColor: c.border, timeVisible: true, secondsVisible: false, rightOffset: 4, barSpacing: 8 },
      autoResize: true,
    };
  }

  const chart = LightweightCharts.createChart(container, chartOptions());

  const candleSeries = chart.addCandlestickSeries({
    upColor: themeColors().bull,
    downColor: themeColors().bear,
    borderVisible: false,
    wickUpColor: themeColors().bull,
    wickDownColor: themeColors().bear,
    priceFormat: { type: "price", precision: 3, minMove: 0.001 },
  });

  const volumeSeries = chart.addHistogramSeries({
    priceFormat: { type: "volume" },
    priceScaleId: "volume",
  });
  chart.priceScale("volume").applyOptions({
    scaleMargins: { top: 0.82, bottom: 0 },
  });
  candleSeries.priceScale().applyOptions({
    scaleMargins: { top: 0.06, bottom: 0.2 },
  });

  function applyTheme() {
    const c = themeColors();
    chart.applyOptions(chartOptions());
    candleSeries.applyOptions({ upColor: c.bull, downColor: c.bear, wickUpColor: c.bull, wickDownColor: c.bear });
  }

  new ResizeObserver(() => chart.resize(container.clientWidth, container.clientHeight)).observe(container);

  // ---------------- Data fetching ----------------

  async function fetchCandles(params) {
    const qs = new URLSearchParams({ tf: currentTf, limit: PAGE_SIZE, ...params });
    const res = await fetch(`/api/candles?${qs.toString()}`);
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.error || `Request failed (${res.status})`);
    }
    const body = await res.json();
    return body.candles;
  }

  function toVolumeBars(candles) {
    const c = themeColors();
    return candles.map((d) => ({
      time: d.time,
      value: d.volume,
      color: d.close >= d.open ? c.bull + "80" : c.bear + "80",
    }));
  }

  function setStatus(msg) {
    statusBar.textContent = msg;
  }

  function updateReadout() {
    if (!data.length) {
      priceValueEl.textContent = "—";
      priceValueEl.className = "price-value";
      priceTimeEl.textContent = "no data loaded";
      return;
    }
    const last = data[data.length - 1];
    const prev = data.length > 1 ? data[data.length - 2] : last;
    priceValueEl.textContent = last.close.toFixed(3);
    priceValueEl.className = "price-value " + (last.close >= prev.close ? "up" : "down");
    const d = new Date(last.time * 1000);
    priceTimeEl.textContent = d.toISOString().slice(0, 16).replace("T", "  ") + " UTC";
  }

  async function loadInitial(tf) {
    setStatus("Loading…");
    noOlderData = false;
    noNewerData = true; // initial load is always the most recent chunk
    try {
      data = await fetchCandles({});
    } catch (e) {
      setStatus(e.message);
      return;
    }
    candleSeries.setData(data);
    volumeSeries.setData(toVolumeBars(data));
    chart.timeScale().scrollToRealTime();
    updateReadout();
    setStatus(data.length ? `${data.length.toLocaleString()} bars loaded · ${tf}` : "No data for this timeframe");
  }

  async function loadOlder() {
    if (loadingOlder || noOlderData || !data.length) return;
    loadingOlder = true;
    const oldest = data[0].time;
    try {
      const older = await fetchCandles({ before: oldest });
      if (!older.length) {
        noOlderData = true;
      } else {
        data = older.concat(data);
        candleSeries.setData(data);
        volumeSeries.setData(toVolumeBars(data));
        setStatus(`${data.length.toLocaleString()} bars loaded · ${currentTf}`);
      }
    } catch (e) {
      setStatus(e.message);
    } finally {
      loadingOlder = false;
    }
  }

  async function loadNewer() {
    if (loadingNewer || noNewerData || !data.length) return;
    loadingNewer = true;
    const newest = data[data.length - 1].time;
    try {
      const newer = await fetchCandles({ after: newest + 1 });
      if (!newer.length) {
        noNewerData = true;
      } else {
        data = data.concat(newer);
        candleSeries.setData(data);
        volumeSeries.setData(toVolumeBars(data));
        updateReadout();
        setStatus(`${data.length.toLocaleString()} bars loaded · ${currentTf}`);
      }
    } catch (e) {
      setStatus(e.message);
    } finally {
      loadingNewer = false;
    }
  }

  chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
    if (!range || !data.length) return;
    if (range.from < EDGE_THRESHOLD) loadOlder();
    if (range.to > data.length - EDGE_THRESHOLD) loadNewer();
  });

  // ---------------- Controls ----------------

  document.getElementById("tfSelect").addEventListener("click", (e) => {
    const btn = e.target.closest(".tf-btn");
    if (!btn || btn.classList.contains("active")) return;
    document.querySelectorAll(".tf-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentTf = btn.dataset.tf;
    loadInitial(currentTf);
  });

  document.getElementById("latestBtn").addEventListener("click", () => loadInitial(currentTf));

  document.getElementById("jumpBtn").addEventListener("click", async () => {
    const val = document.getElementById("jumpDate").value;
    if (!val) return;
    const ts = Math.floor(new Date(val + "T00:00:00Z").getTime() / 1000);
    setStatus("Jumping to " + val + "…");
    noOlderData = false;
    noNewerData = false;
    try {
      data = await fetchCandles({ after: ts });
      if (!data.length) {
        setStatus("No data at or after " + val);
        return;
      }
      candleSeries.setData(data);
      volumeSeries.setData(toVolumeBars(data));
      chart.timeScale().fitContent();
      updateReadout();
      setStatus(`${data.length.toLocaleString()} bars loaded · ${currentTf}`);
    } catch (e) {
      setStatus(e.message);
    }
  });

  document.getElementById("themeToggle").addEventListener("click", () => {
    const dark = root.getAttribute("data-theme") === "dark";
    root.setAttribute("data-theme", dark ? "light" : "dark");
    document.getElementById("iconMoon").style.display = dark ? "none" : "block";
    document.getElementById("iconSun").style.display = dark ? "block" : "none";
    applyTheme();
    volumeSeries.setData(toVolumeBars(data));
  });

  chart.subscribeCrosshairMove((param) => {
    if (!param.time || !param.seriesData || !param.seriesData.get(candleSeries)) {
      updateReadout();
      return;
    }
    const bar = param.seriesData.get(candleSeries);
    priceValueEl.textContent = bar.close.toFixed(3);
    const d = new Date(param.time * 1000);
    priceTimeEl.textContent = d.toISOString().slice(0, 16).replace("T", "  ") + " UTC";
  });

  // ---------------- Drawing tools ----------------

  const drawCanvas = document.getElementById("drawCanvas");
  const dctx = drawCanvas.getContext("2d");
  const toolbar = document.getElementById("drawToolbar");
  const chartWrap = document.getElementById("chartWrap");

  const STORAGE_KEY = "xauusd_drawings_v1";
  const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
  const HIT_TOL = 9;       // px, general hit tolerance
  const HANDLE_TOL = 11;   // px, endpoint/corner handle tolerance (a bit larger, easier to grab)

  let drawingsByTf = {};
  try {
    drawingsByTf = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
  } catch (e) {
    drawingsByTf = {};
  }

  let activeTool = "cursor";
  let pending = null;     // in-progress new shape: { type, p1, p2 }
  let drag = null;        // in-progress edit of an existing shape: { shape, handle, orig }
  let idCounter = 1;

  function currentDrawings() {
    if (!drawingsByTf[currentTf]) drawingsByTf[currentTf] = [];
    return drawingsByTf[currentTf];
  }

  function saveDrawings() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(drawingsByTf));
    } catch (e) {
      /* storage full or unavailable — drawings still work for this session */
    }
  }

  function setTool(tool) {
    activeTool = tool;
    pending = null;
    toolbar.querySelectorAll(".draw-btn[data-tool]").forEach((b) => {
      b.classList.toggle("active", b.dataset.tool === tool);
    });
    drawCanvas.classList.toggle("drawing-active", tool !== "cursor");
    chartWrap.classList.toggle("drawing-active", tool !== "cursor");
  }

  toolbar.addEventListener("click", (e) => {
    const btn = e.target.closest(".draw-btn");
    if (!btn) return;
    if (btn.id === "undoDrawBtn") {
      currentDrawings().pop();
      saveDrawings();
      return;
    }
    if (btn.id === "clearDrawBtn") {
      drawingsByTf[currentTf] = [];
      saveDrawings();
      return;
    }
    if (btn.dataset.tool) {
      // clicking the already-active tool toggles back to cursor instead of
      // staying armed — avoids accidentally dropping several shapes in a row
      setTool(btn.dataset.tool === activeTool ? "cursor" : btn.dataset.tool);
    }
  });

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      pending = null;
      setTool("cursor");
    }
  });

  // -- coordinate <-> price/time helpers --

  function coordToPoint(x, y) {
    const time = chart.timeScale().coordinateToTime(x);
    const price = candleSeries.coordinateToPrice(y);
    return { time, price };
  }

  function pointToCoord(pt) {
    const x = chart.timeScale().timeToCoordinate(pt.time);
    const y = candleSeries.priceToCoordinate(pt.price);
    return { x, y };
  }

  function containerPos(evt) {
    const rect = container.getBoundingClientRect();
    return { x: evt.clientX - rect.left, y: evt.clientY - rect.top };
  }

  function dist(x1, y1, x2, y2) {
    return Math.hypot(x1 - x2, y1 - y2);
  }

  // -- placing new shapes --

  function finishPlacement() {
    saveDrawings();
    setTool("cursor"); // one shape per tool activation, then it disarms itself
  }

  function handlePlaceClick(pt) {
    if (activeTool === "horizontal") {
      currentDrawings().push({ id: idCounter++, type: "horizontal", price: pt.price });
      finishPlacement();
      return;
    }
    if (activeTool === "ray") {
      currentDrawings().push({ id: idCounter++, type: "ray", p1: pt });
      finishPlacement();
      return;
    }
    if (activeTool === "text") {
      const label = window.prompt("Label text:", "");
      if (label) {
        currentDrawings().push({ id: idCounter++, type: "text", p1: pt, text: label });
      }
      finishPlacement();
      return;
    }
    // two-click tools: trend, rect, fib
    if (!pending) {
      pending = { type: activeTool, p1: pt, p2: pt };
    } else {
      pending.p2 = pt;
      currentDrawings().push({ id: idCounter++, type: pending.type, p1: pending.p1, p2: pending.p2 });
      pending = null;
      finishPlacement();
    }
  }

  // -- hit-testing existing shapes (cursor mode) --

  function hitTestShape(shape, x, y) {
    if (shape.type === "horizontal") {
      const y0 = candleSeries.priceToCoordinate(shape.price);
      if (y0 === null) return null;
      return Math.abs(y - y0) < HIT_TOL ? { handle: "price" } : null;
    }

    if (shape.type === "ray") {
      const a = pointToCoord(shape.p1);
      if (a.x === null || a.y === null) return null;
      if (dist(x, y, a.x, a.y) < HANDLE_TOL) return { handle: "p1" };
      if (x >= a.x - HIT_TOL && Math.abs(y - a.y) < HIT_TOL) return { handle: "p1" };
      return null;
    }

    if (shape.type === "text") {
      const a = pointToCoord(shape.p1);
      if (a.x === null || a.y === null) return null;
      const w = Math.max(20, shape.text.length * 6.5);
      if (x >= a.x - 6 && x <= a.x + w && y >= a.y - 18 && y <= a.y + 8) return { handle: "p1" };
      return null;
    }

    // trend / rect / fib all use two anchor points
    const a = pointToCoord(shape.p1);
    const b = pointToCoord(shape.p2);
    if (a.x === null || a.y === null || b.x === null || b.y === null) return null;

    if (dist(x, y, a.x, a.y) < HANDLE_TOL) return { handle: "p1" };
    if (dist(x, y, b.x, b.y) < HANDLE_TOL) return { handle: "p2" };

    if (shape.type === "trend") {
      const d = pointToSegmentDist(x, y, a.x, a.y, b.x, b.y);
      return d < HIT_TOL ? { handle: "body" } : null;
    }

    if (shape.type === "rect") {
      const minX = Math.min(a.x, b.x), maxX = Math.max(a.x, b.x);
      const minY = Math.min(a.y, b.y), maxY = Math.max(a.y, b.y);
      if (dist(x, y, minX, minY) < HANDLE_TOL) return { handle: "tl" };
      if (dist(x, y, maxX, minY) < HANDLE_TOL) return { handle: "tr" };
      if (dist(x, y, minX, maxY) < HANDLE_TOL) return { handle: "bl" };
      if (dist(x, y, maxX, maxY) < HANDLE_TOL) return { handle: "br" };
      if (x >= minX - HIT_TOL && x <= maxX + HIT_TOL && y >= minY - HIT_TOL && y <= maxY + HIT_TOL) {
        return { handle: "body" };
      }
      return null;
    }

    if (shape.type === "fib") {
      const minX = Math.min(a.x, b.x);
      const minY = Math.min(a.y, b.y), maxY = Math.max(a.y, b.y);
      if (x >= minX - HIT_TOL && x <= container.clientWidth && y >= minY - HIT_TOL && y <= maxY + HIT_TOL) {
        return { handle: "body" };
      }
      return null;
    }

    return null;
  }

  function pointToSegmentDist(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1, dy = y2 - y1;
    const len2 = dx * dx + dy * dy;
    let t = len2 === 0 ? 0 : ((px - x1) * dx + (py - y1) * dy) / len2;
    t = Math.max(0, Math.min(1, t));
    return dist(px, py, x1 + dx * t, y1 + dy * t);
  }

  function findHit(x, y) {
    const list = currentDrawings();
    for (let i = list.length - 1; i >= 0; i--) {
      const hit = hitTestShape(list[i], x, y);
      if (hit) return { shape: list[i], handle: hit.handle };
    }
    return null;
  }

  // -- pointer handling: capture-phase on the chart wrapper so we only ever
  // steal events from the chart (pan / zoom / crosshair) when the user is
  // actually placing or editing a drawing; everything else passes straight
  // through to lightweight-charts untouched. --

  chartWrap.addEventListener("pointerdown", (evt) => {
    if (evt.button !== undefined && evt.button !== 0) return;
    const { x, y } = containerPos(evt);

    if (activeTool !== "cursor") {
      const pt = coordToPoint(x, y);
      if (pt.time === null || pt.price === null) return;
      evt.preventDefault();
      evt.stopPropagation();
      handlePlaceClick(pt);
      return;
    }

    const hit = findHit(x, y);
    if (!hit) return; // let the chart handle panning / crosshair as normal

    evt.preventDefault();
    evt.stopPropagation();
    const startPt = coordToPoint(x, y);
    drag = {
      shape: hit.shape,
      handle: hit.handle,
      startPt,
      origPrice: hit.shape.price,
      origP1: hit.shape.p1 ? { ...hit.shape.p1 } : null,
      origP2: hit.shape.p2 ? { ...hit.shape.p2 } : null,
    };
  }, true);

  chartWrap.addEventListener("pointermove", (evt) => {
    const { x, y } = containerPos(evt);

    if (pending) {
      const pt = coordToPoint(x, y);
      if (pt.time !== null && pt.price !== null) pending.p2 = pt;
      return;
    }

    if (drag) {
      evt.preventDefault();
      evt.stopPropagation();
      const cur = coordToPoint(x, y);
      if (cur.time === null || cur.price === null) return;
      applyDrag(cur);
      return;
    }
  }, true);

  chartWrap.addEventListener("pointerup", () => {
    if (drag) {
      saveDrawings();
      drag = null;
    }
  }, true);
  chartWrap.addEventListener("pointercancel", () => { drag = null; }, true);

  function applyDrag(cur) {
    const s = drag.shape;
    if (drag.handle === "price") {
      s.price = cur.price;
      return;
    }
    if (drag.handle === "p1") {
      s.p1 = cur;
      return;
    }
    if (drag.handle === "p2") {
      s.p2 = cur;
      return;
    }
    if (["tl", "tr", "bl", "br"].includes(drag.handle)) {
      // rectangle corner resize: move only the price/time on the dragged corner,
      // keep the opposite corner fixed
      const keepXFromP1 = drag.handle === "bl" || drag.handle === "tl";
      const keepYFromP1 = drag.handle === "tl" || drag.handle === "tr";
      s.p1 = {
        time: keepXFromP1 ? s.p1.time : cur.time,
        price: keepYFromP1 ? s.p1.price : cur.price,
      };
      s.p2 = {
        time: keepXFromP1 ? cur.time : s.p2.time,
        price: keepYFromP1 ? cur.price : s.p2.price,
      };
      return;
    }
    if (drag.handle === "body") {
      const dt = cur.time - drag.startPt.time;
      const dp = cur.price - drag.startPt.price;
      s.p1 = { time: drag.origP1.time + dt, price: drag.origP1.price + dp };
      s.p2 = { time: drag.origP2.time + dt, price: drag.origP2.price + dp };
    }
  }

  // -- rendering --

  function strokeStyleFor() {
    const dark = root.getAttribute("data-theme") === "dark";
    return dark ? "#d4a63a" : "#9c7519";
  }

  function resizeCanvas() {
    const dpr = window.devicePixelRatio || 1;
    const w = container.clientWidth;
    const h = container.clientHeight;
    if (drawCanvas.width !== Math.round(w * dpr) || drawCanvas.height !== Math.round(h * dpr)) {
      drawCanvas.width = Math.round(w * dpr);
      drawCanvas.height = Math.round(h * dpr);
      drawCanvas.style.width = w + "px";
      drawCanvas.style.height = h + "px";
    }
    dctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function drawHandle(x, y) {
    dctx.beginPath();
    dctx.arc(x, y, 3, 0, Math.PI * 2);
    dctx.fill();
  }

  function drawShape(shape) {
    dctx.strokeStyle = strokeStyleFor();
    dctx.fillStyle = strokeStyleFor();
    dctx.lineWidth = 1.5;

    if (shape.type === "horizontal") {
      const y = candleSeries.priceToCoordinate(shape.price);
      if (y === null) return;
      dctx.setLineDash([]);
      dctx.beginPath();
      dctx.moveTo(0, y);
      dctx.lineTo(container.clientWidth, y);
      dctx.stroke();
      dctx.font = "11px ui-monospace, monospace";
      dctx.fillText(shape.price.toFixed(3), container.clientWidth - 62, y - 4);
      return;
    }

    if (shape.type === "ray") {
      const a = pointToCoord(shape.p1);
      if (a.x === null || a.y === null) return;
      dctx.setLineDash([]);
      dctx.beginPath();
      dctx.moveTo(a.x, a.y);
      dctx.lineTo(container.clientWidth, a.y);
      dctx.stroke();
      dctx.font = "11px ui-monospace, monospace";
      dctx.fillText(shape.p1.price.toFixed(3), container.clientWidth - 62, a.y - 4);
      drawHandle(a.x, a.y);
      return;
    }

    if (shape.type === "text") {
      const c = pointToCoord(shape.p1);
      if (c.x === null || c.y === null) return;
      dctx.font = "12px ui-monospace, monospace";
      dctx.fillText(shape.text, c.x + 6, c.y - 6);
      drawHandle(c.x, c.y);
      return;
    }

    const a = pointToCoord(shape.p1);
    const b = pointToCoord(shape.p2);
    if (a.x === null || a.y === null || b.x === null || b.y === null) return;

    if (shape.type === "rect") {
      dctx.setLineDash([]);
      const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
      const w = Math.abs(b.x - a.x), h = Math.abs(b.y - a.y);
      dctx.globalAlpha = 0.12;
      dctx.fillRect(x, y, w, h);
      dctx.globalAlpha = 1;
      dctx.strokeRect(x, y, w, h);
      drawHandle(a.x, a.y);
      drawHandle(b.x, b.y);
      drawHandle(a.x, b.y);
      drawHandle(b.x, a.y);
      return;
    }

    if (shape.type === "fib") {
      const minX = Math.min(a.x, b.x);
      dctx.globalAlpha = 0.06;
      dctx.fillRect(minX, Math.min(a.y, b.y), container.clientWidth - minX, Math.abs(b.y - a.y));
      dctx.globalAlpha = 1;
      dctx.font = "10.5px ui-monospace, monospace";
      FIB_LEVELS.forEach((level) => {
        const price = shape.p1.price + (shape.p2.price - shape.p1.price) * level;
        const y = candleSeries.priceToCoordinate(price);
        if (y === null) return;
        dctx.setLineDash(level === 0 || level === 1 ? [] : [4, 3]);
        dctx.beginPath();
        dctx.moveTo(minX, y);
        dctx.lineTo(container.clientWidth, y);
        dctx.stroke();
        dctx.fillText(`${(level * 100).toFixed(1)}%  ${price.toFixed(3)}`, minX + 4, y - 3);
      });
      dctx.setLineDash([]);
      drawHandle(a.x, a.y);
      drawHandle(b.x, b.y);
      return;
    }

    // trend
    dctx.setLineDash([]);
    dctx.beginPath();
    dctx.moveTo(a.x, a.y);
    dctx.lineTo(b.x, b.y);
    dctx.stroke();
    drawHandle(a.x, a.y);
    drawHandle(b.x, b.y);
  }

  function redrawCanvas() {
    resizeCanvas();
    dctx.clearRect(0, 0, container.clientWidth, container.clientHeight);
    currentDrawings().forEach(drawShape);
    if (pending) drawShape(pending);
  }

  (function drawLoop() {
    redrawCanvas();
    requestAnimationFrame(drawLoop);
  })();

  // ---------------- Boot ----------------

  loadInitial(currentTf);
})();
