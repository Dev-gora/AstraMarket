"use strict";

(function () {
  // ------------------------------------------------------------------ auth and helpers
  const params = new URLSearchParams(window.location.search);
  const token = params.get("token") || "";
  if (token) {
    try { sessionStorage.setItem("financer_token", token); } catch (e) { /* ignore */ }
  }
  const storedToken = token || (function () {
    try { return sessionStorage.getItem("financer_token") || ""; } catch (e) { return ""; }
  })();

  const $ = (id) => document.getElementById(id);

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  async function api(path, options) {
    const opts = Object.assign({ method: "GET" }, options || {});
    opts.headers = Object.assign({ "X-App-Token": storedToken }, opts.headers || {});
    if (opts.body) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    const resp = await fetch(path, opts);
    let data = null;
    try { data = await resp.json(); } catch (e) { data = null; }
    if (!resp.ok) {
      const err = (data && data.error) || { code: "HTTP_" + resp.status, message: "The request failed." };
      throw new Error(err.code + ": " + err.message);
    }
    return data;
  }

  function num(v, digits) {
    if (v === null || v === undefined || v === "" || isNaN(Number(v))) return "-";
    const d = digits === undefined ? 2 : digits;
    return Number(v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function price(v) {
    if (v === null || v === undefined || isNaN(Number(v))) return "-";
    const n = Number(v);
    return n >= 1000 ? num(n, 2) : num(n, n < 1 ? 4 : 2);
  }
  function pct(v, digits) {
    if (v === null || v === undefined || v === "" || isNaN(Number(v))) return "-";
    const n = Number(v);
    return (n > 0 ? "+" : "") + n.toFixed(digits === undefined ? 2 : digits) + "%";
  }
  function pctClass(v) {
    if (v === null || v === undefined || isNaN(Number(v))) return "flat";
    return Number(v) > 0 ? "up" : (Number(v) < 0 ? "down" : "flat");
  }
  function pctSpan(v) { return '<span class="' + pctClass(v) + '">' + esc(pct(v)) + "</span>"; }
  function chip(label) {
    if (!label) return '<span class="muted">-</span>';
    const cls = String(label).replace(/\s+/g, "-");
    return '<span class="chip ' + esc(cls) + '">' + esc(label) + "</span>";
  }
  function daysAgo(iso) {
    if (!iso) return "";
    const t = Date.parse(iso);
    if (isNaN(t)) return String(iso);
    const s = Math.max(0, Math.round((Date.now() - t) / 1000));
    if (s < 3600) return Math.round(s / 60) + "m ago";
    if (s < 86400) return Math.round(s / 3600) + "h ago";
    return Math.round(s / 86400) + "d ago";
  }
  function table(headers, rows, numeric) {
    if (!rows.length) return '<div class="empty">Nothing to show yet.</div>';
    const numSet = new Set(numeric || []);
    let html = '<div class="table-wrap"><table><thead><tr>';
    headers.forEach((h, i) => { html += '<th class="' + (numSet.has(i) ? "num" : "") + '">' + esc(h) + "</th>"; });
    html += "</tr></thead><tbody>";
    rows.forEach((r) => {
      html += "<tr>";
      r.forEach((cell, i) => { html += '<td class="' + (numSet.has(i) ? "num" : "") + '">' + cell + "</td>"; });
      html += "</tr>";
    });
    return html + "</tbody></table></div>";
  }
  function msg(id, text, isError) {
    const el = $(id);
    if (!el) return;
    el.textContent = text || "";
    el.className = "msg" + (isError ? " error" : "");
  }
  function assetLink(id, symbol, name) {
    return '<span class="asset-cell"><a class="sym" href="#/asset/' + encodeURIComponent(id) + '">' + esc(symbol) + "</a>" + (name ? "<small>" + esc(name) + "</small>" : "") + "</span>";
  }
  function applyBars(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll("[data-w]"), (el) => {
      const n = parseFloat(el.dataset.w);
      el.style.width = (isNaN(n) ? 0 : Math.max(0, Math.min(100, n))) + "%";
    });
  }
  function setView(html) { $("view").innerHTML = html; applyBars($("view")); }

  // ------------------------------------------------------------------ navigation
  const NAV = [
    { group: "Overview", items: [["dashboard", "Dashboard", "Home"]] },
    { group: "Invest", items: [
      ["picks", "AI Stock Picks", "Picks"],
      ["markets", "Indian Markets", "Markets"], ["stocks", "All Stocks", "Stocks"], ["etfs", "ETFs", "ETFs"],
      ["funds", "Mutual Funds", "Funds"], ["indices", "Indices", "Indices"], ["crypto", "Cryptocurrency", "Crypto"],
      ["ipo", "IPO & New Listings", "IPO"], ["watchlists", "Watchlists", "Lists"],
      ["portfolio", "Portfolio / Holdings", "Portfolio"],
    ] },
    { group: "Discover", items: [
      ["movers", "Gainers, Losers & Trending", "Movers"], ["dividends", "Dividend Stocks", "Div"], ["high-growth", "High-Growth Companies", "Growth"],
      ["value", "Value Stocks", "Value"], ["compare", "Compare Stocks", "Compare"], ["coverage", "Data Sources & Coverage", "Data"],
    ] },
    { group: "Research", items: [
      ["ai", "AI Intelligence", "AI"], ["pick-performance", "Pick Performance", "Track"], ["screener", "Market Screener", "Screener"], ["sectors", "Sector Analysis", "Sectors"],
      ["lab", "Market Lab", "Lab"], ["news", "News & Sentiment", "News"],
    ] },
    { group: "Trading & Models", items: [
      ["paper", "Paper Trading", "Paper"], ["predictions", "Prediction History", "History"], ["models", "Model Performance", "Models"],
    ] },
    { group: "System", items: [["settings", "Settings & Profile", "Settings"]] },
  ];

  function renderNav(active) {
    let html = "";
    NAV.forEach((g) => {
      html += '<div class="group">' + esc(g.group) + "</div>";
      g.items.forEach((it) => {
        const href = "#/" + it[0];
        const isActive = active === it[0] || (active === "pick" && it[0] === "picks");
        html += '<a href="' + href + '" class="' + (isActive ? "active" : "") + '"><span class="ico">' + esc(it[2].slice(0, 1)) + "</span>" + esc(it[1]) + "</a>";
      });
    });
    $("sidebar").innerHTML = html;
    $("sidebar").classList.remove("open");
  }

  // ------------------------------------------------------------------ chart (canvas, real bars)
  function sma(values, period) {
    const out = new Array(values.length).fill(null);
    let sum = 0;
    for (let i = 0; i < values.length; i++) {
      sum += values[i];
      if (i >= period) sum -= values[i - period];
      if (i >= period - 1) out[i] = sum / period;
    }
    return out;
  }

  function drawChart(canvasId, candles) {
    const canvas = $(canvasId);
    if (!canvas || !candles || !candles.length) return;
    const dpr = window.devicePixelRatio || 1;
    const W = Math.max(300, canvas.clientWidth || 760);
    const H = 320;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, W, H);
    const padL = 54, padR = 10, padT = 12, padB = 24, volH = 48;
    const plotTop = padT, plotBottom = H - padB - volH - 10;
    const plotH = plotBottom - plotTop;
    const n = candles.length;
    const highs = candles.map((c) => c.h), lows = candles.map((c) => c.l), closes = candles.map((c) => c.c);
    let hi = Math.max.apply(null, highs), lo = Math.min.apply(null, lows);
    if (!(hi > lo)) { hi += 1; lo -= 1; }
    const range = hi - lo; hi += range * 0.04; lo -= range * 0.04;
    const plotW = W - padL - padR;
    const x = (i) => padL + (n === 1 ? plotW / 2 : (i / (n - 1)) * plotW);
    const y = (p) => plotTop + ((hi - p) / (hi - lo)) * plotH;

    ctx.font = "11px -apple-system, Segoe UI, Arial";
    ctx.fillStyle = "#64748b";
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 1;
    for (let g = 0; g <= 4; g++) {
      const p = hi - ((hi - lo) * g) / 4;
      const gy = y(p);
      ctx.beginPath(); ctx.moveTo(padL, gy); ctx.lineTo(W - padR, gy); ctx.stroke();
      ctx.fillText(price(p), 4, gy + 4);
    }
    // volume bars
    const maxVol = Math.max.apply(null, candles.map((c) => c.v || 0)) || 1;
    const volTop = plotBottom + 10;
    const bw = Math.max(1, Math.min(8, plotW / n - 1));
    for (let i = 0; i < n; i++) {
      const c = candles[i];
      const h = ((c.v || 0) / maxVol) * volH;
      ctx.fillStyle = c.c >= c.o ? "rgba(21,128,61,0.35)" : "rgba(185,28,28,0.3)";
      ctx.fillRect(x(i) - bw / 2, volTop + (volH - h), bw, h);
    }
    // price area and line
    const grad = ctx.createLinearGradient(0, plotTop, 0, plotBottom);
    grad.addColorStop(0, "rgba(14,124,102,0.22)");
    grad.addColorStop(1, "rgba(14,124,102,0.01)");
    ctx.beginPath();
    closes.forEach((c, i) => { if (i === 0) ctx.moveTo(x(i), y(c)); else ctx.lineTo(x(i), y(c)); });
    ctx.lineTo(x(n - 1), plotBottom);
    ctx.lineTo(x(0), plotBottom);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.beginPath();
    closes.forEach((c, i) => { if (i === 0) ctx.moveTo(x(i), y(c)); else ctx.lineTo(x(i), y(c)); });
    ctx.strokeStyle = "#0e7c66";
    ctx.lineWidth = 1.7;
    ctx.stroke();
    // moving averages
    [20, 50].forEach((period, idx) => {
      const line = sma(closes, period);
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < n; i++) {
        if (line[i] === null) continue;
        if (!started) { ctx.moveTo(x(i), y(line[i])); started = true; } else ctx.lineTo(x(i), y(line[i]));
      }
      if (started) {
        ctx.strokeStyle = idx === 0 ? "#f59e0b" : "#6366f1";
        ctx.lineWidth = 1.1;
        ctx.stroke();
      }
    });
    // x labels
    const ticks = n > 4 ? [0, Math.floor((n - 1) / 3), Math.floor((2 * (n - 1)) / 3), n - 1] : [0, n - 1];
    ticks.forEach((i, k) => {
      if (i === undefined || !candles[i]) return;
      const tx = Math.min(Math.max(x(i) - 26, padL), W - 70);
      ctx.fillStyle = "#64748b";
      ctx.fillText(candles[i].t, tx, H - 6);
      if (k === 0 && ticks[0] === ticks[1]) return;
    });
    // legend
    ctx.fillStyle = "#0e7c66"; ctx.fillText("Price", padL + 6, 12);
    ctx.fillStyle = "#f59e0b"; ctx.fillText("SMA 20", padL + 48, 12);
    ctx.fillStyle = "#6366f1"; ctx.fillText("SMA 50", padL + 96, 12);
  }

  // ------------------------------------------------------------------ shared renderers
  function instrumentsTable(rows, showClass) {
    const body = rows.map((r) => [
      assetLink(r.id, r.symbol, r.name),
      esc(r.sector || ""),
      '<span class="mono">' + esc(price(r.price)) + "</span>",
      pctSpan(r.change_pct),
      pctSpan(r.return_1m_pct),
      pctSpan(r.return_1y_pct),
      esc(r.rsi14 === null || r.rsi14 === undefined ? "-" : Number(r.rsi14).toFixed(1)),
      chip(r.trend),
      chip(r.label),
      '<button class="small-btn secondary" data-action="wl-toggle" data-id="' + esc(r.id) + '" data-symbol="' + esc(r.symbol) + '">+ Watch</button>',
      '<a class="small" href="#/compare?ids=' + encodeURIComponent(r.id) + '">Compare</a>',
    ]);
    const headers = ["Asset", "Sector", "Price", "Day", "1M", "1Y", "RSI", "Trend", "AI view", "", ""];
    return table(headers, body, [2, 3, 4, 5, 6]);
  }

  function recCard(r) {
    const plan = r.risk_plan || {};
    const details = [];
    if (r.entry_price) details.push("Entry zone " + r.entry_zone_low + " to " + r.entry_zone_high);
    if (r.stop_price) details.push("Stop " + r.stop_price);
    if (r.target_1) details.push("T1 " + r.target_1);
    if (r.target_2) details.push("T2 " + r.target_2);
    if (r.rr_primary) details.push("R:R " + r.rr_primary);
    if (r.suggested_units) details.push("Units " + r.suggested_units);
    if (r.max_loss) details.push("Max loss " + r.max_loss + " " + (r.currency || ""));
    let html = '<article class="rec"><div class="top"><div>' + assetLink(r.instrument_id, r.symbol, r.name) + "</div>" + chip(r.label) + "</div>";
    html += '<div class="small muted mt4">' + esc(r.market === "CRYPTO" ? "Crypto" : "Stock") + " | as of " + esc(r.as_of) + " | rule " + esc(r.rule_id || "-") +
      (r.score !== null && r.score !== undefined ? " | score " + esc(Number(r.score).toFixed(1)) : "") +
      (r.confidence !== null && r.confidence !== undefined ? " | confidence " + esc(Number(r.confidence).toFixed(0)) : "") + "</div>";
    if (r.data_origin === "DEMO_SYNTHETIC") html += '<div class="warn-note">Synthetic demo data. Not real market prices.</div>';
    if (details.length) html += '<div class="small mt6">' + esc(details.join(" | ")) + "</div>";
    html += '<div class="explain">' + esc(r.explanation_text || "") + "</div>";
    html += '<div class="row mt8"><a href="#/asset/' + encodeURIComponent(r.instrument_id) + '">Open full analysis</a></div></article>';
    return html;
  }

  // ------------------------------------------------------------------ quick actions
  const ACTIONS = {
    scan: { path: "/api/scan", body: {}, label: (r) => "Scan " + r.status + ": " + r.analysed + " assets analysed. Labels: " + JSON.stringify(r.labels || {}) },
    update: { path: "/api/data/update", body: {}, label: (r) => "Data update " + r.status + ": " + r.updated + "/" + r.instruments + " assets, " + r.candles_inserted + " new bars." },
    train: { path: "/api/models/train", body: {}, label: (r) => "Training done: " + r.runs.filter((x) => x.promotion && x.promotion.promote).length + " model(s) promoted out of " + r.runs.length + "." },
    replay: { path: "/api/replay/run", body: {}, label: (r) => "Replay " + r.status + ": " + (r.summary ? r.summary.rows + " forecasts scored, hit rate " + r.summary.hit_rate_pct + "%" : "") },
    picksRefresh: { path: "/api/picks/refresh", body: { run_scan: true }, label: (r) => r.status === "DONE" ? ("Picks refreshed: BUY " + r.counts.buys + ", WATCH " + r.counts.watches + ", AVOID " + r.counts.avoids + ". New " + r.counts.new_picks + ", kept " + r.counts.kept_picks + ", superseded " + r.counts.superseded + ", closed " + r.counts.closed + ".") : ("Picks refresh " + r.status + (r.error ? ": " + r.error : "")) },
    fundsRefresh: { path: "/api/mutual-funds/refresh", body: {}, label: (r) => "Loaded " + r.schemes + " open-ended schemes from AMFI. NAV date " + r.nav_date + "." },
    ipoRefresh: { path: "/api/ipos/refresh", body: {}, label: (r) => "Loaded " + r.issues + " current or upcoming IPOs from NSE." },
  };

  document.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-action]");
    if (!btn) return;
    const action = btn.dataset.action;
    try {
      if (ACTIONS[action]) {
        const statusEl = $(btn.dataset.msg || "actionMsg");
        if (statusEl) statusEl.textContent = "Working... this can take a while. Keep this page open.";
        btn.disabled = true;
        const result = await api(ACTIONS[action].path, { method: "POST", body: ACTIONS[action].body });
        if (statusEl) statusEl.textContent = ACTIONS[action].label(result);
        btn.disabled = false;
        if (btn.dataset.reload !== "no") route();
      } else if (action === "refresh-fundamentals") {
        const el = $(btn.dataset.msg || "fundMsg");
        if (el) el.textContent = "Loading reported financial statements...";
        btn.disabled = true;
        try {
          const r = await api("/api/assets/" + encodeURIComponent(btn.dataset.id) + "/fundamentals/refresh", { method: "POST" });
          if (el) el.textContent = r.available ? "Loaded fundamentals: " + r.annual.length + " annual periods, " + r.quarterly.length + " quarters." : (r.note || "No fundamentals returned for this stock.");
          route();
        } catch (e2) { if (el) el.textContent = e2.message; btn.disabled = false; }
      } else if (action === "wl-toggle") {
        const iid = btn.dataset.id;
        const isWatching = btn.dataset.watched === "1" || btn.textContent.indexOf("Watching") === 0;
        if (isWatching) {
          await api("/api/watchlists/wl_default/items/" + encodeURIComponent(iid), { method: "DELETE" });
          btn.dataset.watched = "0";
          btn.textContent = btn.dataset.id && location.hash.indexOf("#/asset/") === 0 ? "+ Watchlist" : "+ Watch";
          toast("Removed from watchlist");
        } else {
          await api("/api/watchlists/items", { method: "POST", body: { watchlist_id: "wl_default", instrument_id: iid } });
          btn.dataset.watched = "1";
          btn.textContent = "Watching";
          toast("Added to watchlist");
        }
      } else if (action === "delete-holding") {
        await api("/api/holdings/" + encodeURIComponent(btn.dataset.id), { method: "DELETE" });
        route();
      } else if (action === "delete-wl") {
        await api("/api/watchlists/" + encodeURIComponent(btn.dataset.id), { method: "DELETE" });
        route();
      } else if (action === "wl-remove") {
        await api("/api/watchlists/" + encodeURIComponent(btn.dataset.wl) + "/items/" + encodeURIComponent(btn.dataset.id), { method: "DELETE" });
        route();
      } else if (action === "wl-add") {
        await api("/api/watchlists/items", { method: "POST", body: { watchlist_id: btn.dataset.wl, instrument_id: btn.dataset.id } });
        toast("Added to watchlist");
        route();
      } else if (action === "news-refresh") {
        const el = $("newsMsg");
        if (el) el.textContent = "Fetching headlines...";
        const r = await api("/api/news/refresh", { method: "POST", body: { instrument_id: btn.dataset.id, limit: 10 } });
        if (el) el.textContent = r.error ? ("News fetch problem: " + r.error) : ("Fetched " + r.fetched + " headlines. New: " + r.inserted + ".");
        route();
      } else if (action === "evaluate") {
        const r = await api("/api/ledger/evaluate", { method: "POST", body: {} });
        toast("Evaluated " + r.evaluated + ", skipped " + r.skipped);
        route();
      } else if (action === "paper-reset") {
        if (!window.confirm("Reset this paper account? Old history is kept in an archived account.")) return;
        await api("/api/paper/accounts/" + encodeURIComponent(btn.dataset.id) + "/reset", { method: "POST", body: {} });
        route();
      } else if (action === "backup") {
        const r = await api("/api/backup/export", { method: "POST", body: {} });
        msg("backupMsg", "Backup saved: " + r.path);
      } else if (action === "erase") {
        if (!window.confirm("Erase all local data? This cannot be undone.")) return;
        const r = await api("/api/privacy/erase", { method: "POST", body: { confirm: $("eraseText").value } });
        msg("eraseMsg", r.erased ? "All local data was erased." : "Erase failed.", !r.erased);
      } else if (action === "paper-view") {
        renderPaperDetail(btn.dataset.id);
      } else if (action === "reload") {
        window.location.reload();
      }
    } catch (e) {
      const target = btn.dataset.msg ? $(btn.dataset.msg) : null;
      if (target) target.textContent = e.message; else toast(e.message, true);
      btn.disabled = false;
    }
  });

  function toast(text, isError) {
    let el = $("toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.className = "toast show" + (isError ? " error" : "");
    el.textContent = text;
    clearTimeout(el._timer);
    el._timer = setTimeout(() => { el.className = "toast"; }, 2800);
  }

  // ------------------------------------------------------------------ forms
  document.addEventListener("submit", async (ev) => {
    const form = ev.target;
    if (!form || !form.dataset || !form.dataset.form) return;
    ev.preventDefault();
    const kind = form.dataset.form;
    const data = {};
    Array.from(form.elements).forEach((el) => {
      if (!el.name) return;
      if (el.type === "checkbox") data[el.name] = el.checked;
      else if (el.value !== "") data[el.name] = el.value;
    });
    try {
      if (kind === "profile") {
        await api("/api/profile", { method: "PUT", body: data });
        toast("Profile saved");
        route();
      } else if (kind === "holding") {
        const r = await api("/api/holdings", { method: "POST", body: data });
        toast(r.warning || "Holding added");
        route();
      } else if (kind === "watchlist") {
        await api("/api/watchlists", { method: "POST", body: data });
        toast("Watchlist created");
        route();
      } else if (kind === "order") {
        const body = { account_id: data.account_id, instrument_id: data.instrument_id, side: data.side, quantity: data.quantity };
        if (data.price) body.price = data.price;
        if (data.stop) body.stop = data.stop;
        if (data.target_1) body.target_1 = data.target_1;
        if (data.target_2) body.target_2 = data.target_2;
        const r = await api("/api/paper/orders", { method: "POST", body });
        msg("orderMsg", "Simulated " + r.order.side + " filled at " + r.fill.price + ". Cash after: " + r.cash_after + "." + (r.position_plan_warning ? " Plan note: " + r.position_plan_warning : "") + " " + r.note);
        route();
      } else if (kind === "plan") {
        const r = await api("/api/paper/positions/plan", { method: "POST", body: data });
        toast("Plan saved. Stop " + (r.working_stop || "-") + ", target " + (r.target_2 || r.target_1 || "-"));
        route();
      } else if (kind === "search") {
        location.hash = "#/search?q=" + encodeURIComponent(data.q || "");
      } else if (kind === "discover") {
        const qs = new URLSearchParams();
        Object.keys(data).forEach((k) => { if (data[k] !== "" && data[k] !== undefined) qs.set(k, data[k]); });
        const viewKey = form.dataset.view || "stocks";
        const routePath = { stocks: "stocks", etfs: "etfs", indices: "indices", crypto: "crypto" }[viewKey] || (viewKey + (viewKey === "movers" ? "" : ""));
        const base = viewKey === "most_active" ? "movers" : routePath;
        if (viewKey === "most_active") qs.set("tab", "most_active");
        location.hash = "#/" + base + (qs.toString() ? "?" + qs.toString() : "");
      } else if (kind === "funds") {
        const qs = new URLSearchParams();
        Object.keys(data).forEach((k) => { if (data[k] !== "" && data[k] !== undefined) qs.set(k, data[k]); });
        location.hash = "#/funds" + (qs.toString() ? "?" + qs.toString() : "");
      } else if (kind === "screener") {
        const qs = new URLSearchParams();
        Object.keys(data).forEach((k) => { if (data[k] !== "" && data[k] !== undefined) qs.set(k, data[k]); });
        location.hash = "#/screener?" + qs.toString();
      } else if (kind === "picks") {
        const qs = new URLSearchParams();
        Object.keys(data).forEach((k) => { if (data[k] !== "" && data[k] !== undefined) qs.set(k, data[k]); });
        location.hash = "#/picks" + (qs.toString() ? "?" + qs.toString() : "");
      } else if (kind === "news-refresh") {
        msg("newsRefreshMsg", "Fetching headlines...");
        const r = await api("/api/news/refresh", { method: "POST", body: { instrument_id: data.instrument_id, limit: 10 } });
        msg("newsRefreshMsg", r.error ? ("Problem: " + r.error) : ("Fetched " + r.fetched + ", new " + r.inserted + "."));
        route();
      }
    } catch (e) {
      const map = { profile: "profileMsg", holding: "holdingMsg", watchlist: "watchlistMsg", order: "orderMsg", plan: "planMsg" };
      if (map[kind] && $(map[kind])) msg(map[kind], e.message, true); else toast(e.message, true);
    }
  });

  // ------------------------------------------------------------------ global search
  let searchTimer = null;
  let searchSeq = 0;
  let searchTop = null;
  let suggestCache = null;
  const RECENT_KEY = "financer.recentSearches";
  function recentSearches() { try { return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]"); } catch (e) { return []; } }
  function rememberSearch(item) {
    if (!item || !item.href) return;
    const list = recentSearches().filter((x) => x.href !== item.href);
    list.unshift({ label: item.label || "", sub: item.sub || "", href: item.href });
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, 6))); } catch (e) { /* storage may be blocked */ }
  }
  function searchLink(r, extra) {
    const kind = r.type || r.kind || "";
    return '<a href="' + esc(r.href) + '" data-recent="1" data-label="' + esc(r.label || "") + '" data-sub="' + esc(r.sub || "") + '"><span><strong>' + esc(r.label || "") + '</strong>' + (r.sub ? ' <span class="muted small">' + esc(r.sub) + "</span>" : "") +
      '</span><span class="muted small">' + esc(kind) + (r.price !== undefined && r.price !== null ? " | " + esc(price(r.price)) : "") + (r.change_pct !== undefined && r.change_pct !== null ? " " + esc(pct(r.change_pct)) : "") + (extra || "") + "</span></a>";
  }
  function showSearchBox(html) {
    const box = $("searchResults");
    box.innerHTML = '<div class="search-results">' + html + "</div>";
    box.classList.remove("hidden");
  }
  async function showSearchDefault() {
    const recent = recentSearches();
    let html = "";
    if (recent.length) {
      html += '<div class="search-group"><div class="search-group-title">Recent searches</div>' + recent.map((r) => searchLink({ label: r.label, sub: r.sub, href: r.href })).join("") + "</div>";
    }
    try {
      suggestCache = suggestCache || await api("/api/search/suggestions");
      if (suggestCache.trending.length) {
        html += '<div class="search-group"><div class="search-group-title">Trending now <span class="muted">- ' + esc(suggestCache.trending_note) + '</span></div>' + suggestCache.trending.map((r) => searchLink(r)).join("") + "</div>";
      }
      html += '<div class="search-group"><div class="search-group-title">Quick links</div><div class="search-links">' + suggestCache.quick_links.map((q) => '<a class="chip" href="' + esc(q.href) + '" data-recent="1" data-label="' + esc(q.label) + '">' + esc(q.label) + "</a>").join("") + "</div></div>";
    } catch (e) { /* suggestions are optional */ }
    showSearchBox(html || '<div class="empty pad10">Type a stock name, symbol, sector, fund or page. Try "TCS", "bank" or "dividend".</div>');
  }
  $("globalSearch").addEventListener("input", () => {
    clearTimeout(searchTimer);
    const q = $("globalSearch").value.trim();
    searchTop = null;
    if (!q) { showSearchDefault(); return; }
    searchTimer = setTimeout(async () => {
      const seq = ++searchSeq;
      try {
        const data = await api("/api/search?q=" + encodeURIComponent(q));
        if (seq !== searchSeq) return;
        if (!data.groups.length) {
          showSearchBox('<div class="empty pad10">No match in stored data. You can still open <a href="#/stocks">all stocks</a> or <a href="#/funds">mutual funds</a>.</div>');
          return;
        }
        let html = "";
        data.groups.forEach((g) => {
          html += '<div class="search-group"><div class="search-group-title">' + esc(g.title) + "</div>" + g.items.map((r) => searchLink(r)).join("") + "</div>";
        });
        searchTop = data.groups[0].items[0] || null;
        html += '<div class="search-group"><a href="#/search?q=' + encodeURIComponent(q) + '"><strong>See all results for "' + esc(q) + '"</strong><span class="muted small">Open search page</span></a></div>';
        showSearchBox(html);
      } catch (e) { /* keep quiet while typing */ }
    }, 220);
  });
  $("globalSearch").addEventListener("focus", () => {
    if (!$("globalSearch").value.trim()) showSearchDefault();
  });
  $("globalSearch").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      const q = $("globalSearch").value.trim();
      if (!q) return;
      ev.preventDefault();
      if (searchTop) { rememberSearch(searchTop); location.hash = searchTop.href.slice(1); $("globalSearch").value = ""; $("searchResults").classList.add("hidden"); }
      else location.hash = "#/search?q=" + encodeURIComponent(q);
    } else if (ev.key === "Escape") { $("searchResults").classList.add("hidden"); }
  });
  document.addEventListener("click", (ev) => {
    const link = ev.target.closest("#searchResults a[data-recent]");
    if (link) { rememberSearch({ label: link.dataset.label || link.textContent.trim(), sub: link.dataset.sub || "", href: link.getAttribute("href") }); $("searchResults").classList.add("hidden"); }
    if (!ev.target.closest(".search-wrap")) $("searchResults").classList.add("hidden");
  });
  $("menuBtn").addEventListener("click", () => $("sidebar").classList.toggle("open"));

  // ------------------------------------------------------------------ views
  async function refreshHeader() {
    try {
      const s = await api("/api/status");
      $("dataTime").textContent = s.data_as_of ? ("Data up to " + String(s.data_as_of).slice(0, 10) + (s.demo_data_present ? " | demo data present" : "")) : "No data loaded";
    } catch (e) { /* ignore */ }
  }

  async function viewDashboard() {
    const d = await api("/api/dashboard");
    const m = d.markets || {};
    const idx = (m.index && m.index.index) || {};
    const inr = (d.portfolio && d.portfolio.INR) || null;
    const usdt = (d.portfolio && d.portfolio.USDT) || null;
    let html = '<div class="card hero"><h2>Your investment workspace</h2><p>Discover assets, read clear AI views, track holdings and test ideas with paper money. Real market data, honest limits.</p>' +
      '<div class="row mt10">' +
      '<button data-action="update" data-msg="actionMsg" data-reload="no">Update market data</button>' +
      '<button data-action="scan" data-msg="actionMsg" data-reload="no">Run AI scan</button>' +
      '<button data-action="train" data-msg="actionMsg" data-reload="no">Train models</button>' +
      '<button data-action="replay" data-msg="actionMsg" data-reload="no">Run replay</button>' +
      "</div><div class=\"msg on-hero\" id=\"actionMsg\"></div></div>";

    // AI Stock Picks: prominent discovery block on the home screen.
    const pk = d.picks || {};
    const pkr = pk.run || {};
    html += '<div class="card pick-hero"><div class="card-head"><h2>AI Stock Picks</h2><div class="row"><button data-action="picksRefresh" data-msg="picksMsg" data-reload="no">Refresh picks</button><a href="#/picks">Open AI Stock Picks</a><a href="#/pick-performance">Performance tracker</a></div></div><div class="msg" id="picksMsg"></div>';
    if (!pk.available) {
      html += '<div class="empty">' + esc(pk.message || "No stock picks yet. Press Refresh picks to run the daily scan.") + '</div>';
    } else {
      html += '<div class="pick-now"><div><div class="muted small">What is happening in the market</div><div class="row mt4">' + chip(pkr.market_regime) + '<strong>' + esc(pkr.regime_text || "") + '</strong></div>' +
        '<div class="small muted mt4">Data as of ' + esc(pkr.data_as_of || "-") + ' | scan stored ' + esc(String(pkr.created_at || "").slice(0, 16).replace("T", " ")) + ' UTC | ' + esc(pk.data_freshness || "EOD_DAILY") + ' (end-of-day, not live quotes)</div></div>' +
        '<div class="small">' + esc(pk.message || "") + '</div></div>';
      if (pkr.needs_refresh) html += '<div class="warn-note">Stored bars reach ' + esc(pkr.latest_data_date || "-") + ', which is newer than this pick run. Press Refresh picks for a new scan.</div>';
      if (!(pk.best || []).length) {
        html += '<div class="warn-note">There are currently no suitable setups that pass the rules. The app does not force BUY recommendations.</div>';
      } else {
        html += '<h3 class="mt10">Which stocks are interesting today</h3><div class="pick-grid">' + pk.best.map((p) => pickCard(p, true)).join("") + '</div>';
      }
      html += '<div class="grid cols-2 mt12"><div><h3>Buying setups (BUY and WATCH)</h3>';
      html += (pk.setups || []).length ? table(["Stock", "Call", "Conviction", "Strategy", "Entry range", "Stop", "Target 1"], pk.setups.map((p) => [
        '<a href="#/pick/' + encodeURIComponent(p.id) + '"><strong>' + esc(p.symbol) + '</strong></a>', chip(p.action), esc(num(p.conviction, 1)), esc(p.strategy_title || p.strategy), esc(price(p.entry_low) + " - " + price(p.entry_high)), esc(price(p.stop)), esc(price(p.target_1)),
      ]), [2, 4, 5, 6]) : '<div class="empty small">No BUY or WATCH setup passes the rules right now.</div>';
      html += '</div><div><h3>Which stocks to avoid</h3>';
      html += (pk.avoid || []).length ? table(["Stock", "Conviction", "Trend", "Review in"], pk.avoid.map((p) => [
        '<a href="#/pick/' + encodeURIComponent(p.id) + '"><strong>' + esc(p.symbol) + '</strong></a>', esc(num(p.conviction, 1)), chip(p.trend), esc(p.holding_period || "about 1 month"),
      ]), [1]) : '<div class="empty small">No stock is flagged AVOID today.</div>';
      html += '<h3 class="mt12">What to check in your portfolio</h3>';
      html += (pk.holdings_attention || []).length ? '<ul class="clean small">' + pk.holdings_attention.map((p) => '<li><a href="#/pick/' + encodeURIComponent(p.id) + '"><strong>' + esc(p.symbol) + '</strong></a> ' + chip(p.action) + ' ' + esc(p.thesis || "") + '</li>').join("") + '</ul>'
        : '<div class="empty small">No existing holding needs attention right now (or no INR holdings are added in Portfolio yet).</div>';
      html += '</div></div>';
      html += '<div class="note"><strong>Why the AI suggests these:</strong> ' + esc(pk.conviction_note || "") + ' <strong>Data:</strong> ' + esc(pk.data_note || "") + '</div>';
    }
    html += '</div>';

    html += '<div class="grid cols-4 mb16">';
    html += '<div class="stat"><div class="k">NIFTY 50</div><div class="v">' + esc(idx.price ? num(idx.price, 2) : "-") + '</div><div class="s">' + pctSpan(idx.change_pct) + " | " + esc((m.index && m.index.regime) || "-") + "</div></div>";
    html += '<div class="stat"><div class="k">Market regime</div><div class="v">' + esc((m.index && m.index.regime) || "-") + '</div><div class="s">' + esc((m.index && m.index.text) || "Update data to see the market state.") + "</div></div>";
    html += '<div class="stat"><div class="k">Your portfolio (INR)</div><div class="v">' + esc(inr ? num(inr.holdings_value, 0) : "0") + '</div><div class="s">Cash ' + esc(inr ? num(inr.available_cash, 0) : "0") + " | " + esc(inr && inr.health ? inr.health.grade : "No holdings") + "</div></div>";
    html += '<div class="stat"><div class="k">AI models active</div><div class="v">' + esc(String(d.models.active_count)) + '</div><div class="s">' + esc(d.recommendations_count) + " saved recommendations | " + esc(d.data_as_of ? String(d.data_as_of).slice(0, 10) : "no data") + "</div></div>";
    html += "</div>";

    html += '<div class="grid cols-2"><div class="stack">';
    // AI insights
    html += '<div class="card"><div class="card-head"><h2>AI insights today</h2><a href="#/ai">See all</a></div>';
    if (!d.ai_insights.length) html += '<div class="empty">No recommendations saved yet. Run an AI scan after updating data.</div>';
    else {
      html += table(["Asset", "AI view", "Score", "Confidence"], d.ai_insights.slice(0, 7).map((r) => [
        assetLink(r.instrument_id, r.symbol, r.name), chip(r.label), esc(r.score === null || r.score === undefined ? "-" : Number(r.score).toFixed(1)), esc(r.confidence === null || r.confidence === undefined ? "-" : Number(r.confidence).toFixed(0)),
      ]), [2, 3]);
    }
    html += "</div>";
    // Movers
    html += '<div class="card"><div class="card-head"><h2>Top gainers and losers</h2><a href="#/markets">Market overview</a></div><div class="grid cols-2">';
    [["Top gainers", m.movers ? m.movers.top_gainers.slice(0, 5) : []], ["Top losers", m.movers ? m.movers.top_losers.slice(0, 5) : []]].forEach((pair) => {
      html += "<div><h3>" + pair[0] + "</h3>" + table(["Asset", "Price", "Day"], pair[1].map((r) => [assetLink(r.id, r.symbol), esc(price(r.price)), pctSpan(r.change_pct)]), [1, 2]) + "</div>";
    });
    html += "</div></div>";
    // Watchlist
    html += '<div class="card"><div class="card-head"><h2>Watchlist</h2><a href="#/watchlists">Manage</a></div>';
    html += d.watchlist.items.length ? table(["Asset", "Price", "Day", "AI view"], d.watchlist.items.map((r) => [assetLink(r.id, r.symbol, r.name), esc(price(r.price)), pctSpan(r.change_pct), chip(r.label)]), [1, 2]) : '<div class="empty">Your watchlist is empty. Add assets from any list or asset page.</div>';
    html += "</div>";
    html += "</div><div class=\"stack\">";
    // Portfolio brief
    html += '<div class="card"><div class="card-head"><h2>Portfolio health</h2><a href="#/portfolio">Open portfolio</a></div>';
    [["INR", inr], ["USDT", usdt]].forEach((pair) => {
      const b = pair[1];
      if (!b) return;
      html += "<p><strong>" + pair[0] + ":</strong> " + esc(b.health.summary) + "</p>";
      if (b.insights.length) {
        html += "<ul class=\"clean small\">";
        b.insights.slice(0, 4).forEach((i) => { html += "<li>" + esc(i.symbol) + ": " + chip(i.action === "NO_DATA" ? "NO TRADE" : i.action) + " " + esc(i.reason || "") + "</li>"; });
        html += "</ul>";
      }
    });
    if (!inr || !inr.holdings_count) html += '<p class="muted small">Add your real holdings in Portfolio to see allocation, risk and holding actions.</p>';
    html += "</div>";
    // Sectors
    html += '<div class="card"><div class="card-head"><h2>Sector performance</h2><a href="#/sectors">Sector analysis</a></div>';
    html += table(["Sector", "Day", "1M", "Count"], (m.sectors || []).slice(0, 6).map((s) => [esc(s.sector), pctSpan(s.change_1d_pct), pctSpan(s.return_1m_pct), esc(String(s.count))]), [1, 2, 3]);
    html += "</div>";
    // Models
    html += '<div class="card"><div class="card-head"><h2>Forecasting models</h2><a href="#/models">Model performance</a></div>';
    if (!d.models.active.length) html += '<div class="empty">No active model yet. Train models after the data update.</div>';
    else {
      html += "<ul class=\"clean small\">";
      d.models.active.forEach((v) => { html += "<li>" + esc(v.model_key) + ": <strong>" + esc(v.version) + "</strong> (" + esc(v.algorithm) + ")</li>"; });
      html += "</ul>";
    }
    if (d.models.replay) html += '<p class="small muted">Last replay: ' + esc(d.models.replay.rows) + " forecasts, hit rate " + esc(d.models.replay.hit_rate_pct) + "%, avg net " + esc(d.models.replay.avg_net_return_pct) + "%.</p>";
    html += "</div>";
    // News
    html += '<div class="card"><div class="card-head"><h2>Latest news</h2><a href="#/news">News and sentiment</a></div>';
    if (!d.news.length) html += '<div class="empty">No headlines stored yet. Open an asset page and press "Refresh news".</div>';
    else d.news.slice(0, 5).forEach((n) => { html += newsRow(n); });
    html += "</div>";
    html += "</div></div>";
    setView(html);
  }

  function newsRow(n) {
    return '<div class="news-item"><div>' + (n.link ? '<a href="' + esc(n.link) + '" target="_blank" rel="noopener noreferrer">' + esc(n.title) + "</a>" : esc(n.title)) + "</div>" +
      '<div class="small muted">' + esc(n.publisher || "Unknown source") + " | " + esc(daysAgo(n.published_at) || n.published_at || "") +
      (n.sentiment_label ? " | " + chip(n.sentiment_label) : "") +
      (n.symbol ? ' | <a href="#/asset/' + encodeURIComponent(n.instrument_id) + '">' + esc(n.symbol) + "</a>" : "") + "</div></div>";
  }

  async function viewMarkets() {
    const d = await api("/api/dashboard");
    const m = d.markets;
    let html = '<div class="card-head"><h1>Indian Markets</h1><button data-action="update" data-msg="actionMsg">Update market data</button></div><div class="msg" id="actionMsg"></div>';
    html += '<div class="card"><h2>Market regime</h2>';
    if (m.index && m.index.index) {
      html += '<div class="grid cols-4"><div class="stat"><div class="k">NIFTY 50</div><div class="v">' + esc(num(m.index.index.price, 2)) + '</div><div class="s">' + pctSpan(m.index.index.change_pct) + "</div></div>" +
        '<div class="stat"><div class="k">Regime</div><div class="v">' + chip(m.index.regime) + '</div><div class="s">' + esc(m.index.text) + "</div></div>" +
        '<div class="stat"><div class="k">1 year</div><div class="v">' + pctSpan(m.index.index.return_1y_pct) + '</div><div class="s">RSI ' + esc(m.index.index.rsi14 === null || m.index.index.rsi14 === undefined ? "-" : Number(m.index.index.rsi14).toFixed(1)) + "</div></div>" +
        '<div class="stat"><div class="k">Data as of</div><div class="v fs16">' + esc(String(m.index.index.as_of || d.data_as_of || "-").slice(0, 10)) + '</div><div class="s">' + esc(d.universe_total) + " assets loaded</div></div></div>";
    } else {
      html += '<div class="empty">Index data is not loaded yet. Press "Update market data".</div>';
    }
    html += "</div>";
    const lists = [["Top gainers", m.movers.top_gainers], ["Top losers", m.movers.top_losers], ["Volume leaders", m.movers.volume_leaders], ["Unusual volume", m.movers.unusual_volume]];
    html += '<div class="grid cols-2">';
    lists.forEach((pair) => {
      html += '<div class="card"><h2>' + pair[0] + "</h2>";
      html += table(["Asset", "Sector", "Price", "Day", "Vol vs usual"], pair[1].map((r) => [assetLink(r.id, r.symbol, r.name), esc(r.sector), esc(price(r.price)), pctSpan(r.change_pct), esc(r.volume_z === null || r.volume_z === undefined ? "-" : Number(r.volume_z).toFixed(1) + "x")]), [2, 3, 4]);
      html += "</div>";
    });
    html += "</div>";
    html += '<div class="card"><div class="card-head"><h2>Sector performance</h2><a href="#/sectors">Full sector analysis</a></div>';
    html += table(["Sector", "1D", "1W", "1M", "3M", "1Y", "Up / Down"], m.sectors.concat(m.sectors_bottom).filter((v, i, a) => a.findIndex((x) => x.sector === v.sector) === i).map((s) => [
      esc(s.sector), pctSpan(s.change_1d_pct), pctSpan(s.return_1w_pct), pctSpan(s.return_1m_pct), pctSpan(s.return_3m_pct), pctSpan(s.return_1y_pct), esc(s.advancing + " / " + s.declining),
    ]), [1, 2, 3, 4, 5, 6]);
    html += "</div>";
    setView(html);
  }

  async function viewList(assetClass, title, subtitle) {
    const data = await api("/api/market/instruments");
    const rows = data.instruments.filter((r) => r.asset_class === assetClass);
    let html = '<div class="card-head"><div><h1>' + esc(title) + '</h1><div class="small muted">' + esc(subtitle) + "</div></div><input id=\"listFilter\" placeholder=\"Filter by symbol or sector\" class=\"w260\"></div>";
    html += '<div class="card" id="listCard">' + instrumentsTable(rows) + "</div>";
    setView(html);
    $("listFilter").addEventListener("input", () => {
      const q = $("listFilter").value.toLowerCase();
      const filtered = rows.filter((r) => (r.symbol + " " + r.name + " " + (r.sector || "")).toLowerCase().includes(q));
      $("listCard").innerHTML = instrumentsTable(filtered);
    });
  }

  function viewFunds() {
    const html = '<div class="card"><h1>Mutual Funds</h1><div class="warn-note">Mutual funds are not available in this release. No fund NAV source is connected, so the app does not show fund prices, returns or recommendations. Nothing is estimated or filled in.</div>' +
      "<h3>What is available instead</h3><ul class=\"clean\">" +
      '<li><a href="#/etfs">ETFs</a>: NIFTYBEES, GOLDBEES and JUNIORBEES with real daily prices.</li>' +
      '<li><a href="#/stocks">NIFTY 50 stocks</a> with full AI analysis.</li>' +
      '<li><a href="#/portfolio">Portfolio</a>: add any fund you own by symbol with your average cost. Its value uses your cost until price data exists.</li>' +
      "</ul></div>";
    setView(html);
  }

  async function loadWatchState() {
    try {
      const w = await api("/api/watchlists");
      const ids = {};
      w.watchlists.forEach((list) => list.items.forEach((it) => { ids[it.instrument_id] = ids[it.instrument_id] || []; ids[it.instrument_id].push(list); }));
      return ids;
    } catch (e) { return {}; }
  }

  async function viewWatchlists() {
    const [w, m] = await Promise.all([api("/api/watchlists"), api("/api/market/instruments")]);
    const map = {};
    m.instruments.forEach((r) => { map[r.id] = r; });
    let html = '<div class="card-head"><h1>Watchlists</h1></div>';
    html += '<div class="card"><h2>Create a watchlist</h2><form data-form="watchlist" class="row"><input name="name" placeholder="Watchlist name" class="w280" required><button type="submit">Create</button></form><div class="msg" id="watchlistMsg"></div></div>';
    w.watchlists.forEach((list) => {
      html += '<div class="card"><div class="card-head"><h2>' + esc(list.name) + ' <span class="muted small">(' + list.items.length + ")</span></h2>" + (list.id !== "wl_default" ? '<button class="small-btn danger" data-action="delete-wl" data-id="' + esc(list.id) + '">Delete list</button>' : "") + "</div>";
      if (!list.items.length) html += '<div class="empty">No assets in this list yet. Add from Stocks, ETFs, Crypto or an asset page.</div>';
      else {
        const rows = list.items.map((it) => {
          const r = map[it.instrument_id] || {};
          return [assetLink(it.instrument_id, it.symbol, it.name), esc(r.sector || ""), esc(price(r.price)), pctSpan(r.change_pct), pctSpan(r.return_1m_pct), chip(r.label), '<button class="small-btn secondary" data-action="wl-remove" data-wl="' + esc(list.id) + '" data-id="' + esc(it.instrument_id) + '">Remove</button>'];
        });
        html += table(["Asset", "Sector", "Price", "Day", "1M", "AI view", ""], rows, [2, 3, 4]);
      }
      html += "</div>";
    });
    setView(html);
  }

  async function viewPortfolio() {
    const [pf, m] = await Promise.all([api("/api/portfolio"), api("/api/market/instruments")]);
    let html = '<div class="card-head"><h1>Portfolio and Holdings</h1><a href="#/settings">Edit financial profile</a></div>';
    html += '<div class="note">INR and USDT are shown separately. No currency conversion is assumed. Holding actions (hold, reduce, exit) are separate from new-purchase ideas. ' + esc(pf.note) + "</div>";
    html += '<div class="card"><h2>Add an existing holding</h2><form data-form="holding" class="form-grid">' +
      '<label class="field">Symbol <input name="symbol" list="instList" placeholder="e.g. RELIANCE or BTC" required></label>' +
      '<label class="field">Quantity <input name="quantity" placeholder="10" required></label>' +
      '<label class="field">Average cost <input name="avg_cost" placeholder="2450" required></label>' +
      '<label class="field">Market <select name="market"><option value="">Detect from symbol</option><option value="IN_STOCK">Indian stock / ETF</option><option value="CRYPTO">Crypto</option></select></label>' +
      '<label class="field">Bought on (optional) <input name="bought_on" placeholder="2024-01-15"></label>' +
      '<button type="submit">Add holding</button></form><div class="msg" id="holdingMsg"></div>' +
      '<datalist id="instList">' + m.instruments.map((i) => '<option value="' + esc(i.symbol) + '">' + esc(i.name) + "</option>").join("") + "</datalist>" +
      '<p class="small muted mt8">Protected savings: ' + esc(num(pf.protected_savings, 0)) + ". Investable cash is kept separate from savings.</p></div>";
    ["INR", "USDT"].forEach((cur) => {
      const b = pf.currencies[cur];
      if (!b) return;
      const a = b.analytics;
      html += '<div class="grid cols-4 mb16">' +
        '<div class="stat"><div class="k">' + cur + " holdings value</div><div class=\"v\">" + esc(num(a.total_holdings_value, 2)) + '</div><div class="s">' + esc(a.holdings_count) + " holdings</div></div>" +
        '<div class="stat"><div class="k">Available cash</div><div class="v">' + esc(num(a.available_cash, 2)) + '</div><div class="s">' + esc(a.cash_pct) + "% of holdings + cash</div></div>" +
        '<div class="stat"><div class="k">Health</div><div class="v">' + esc(a.health.grade) + (a.health.score !== null ? " " + esc(a.health.score) : "") + '</div><div class="s">' + esc(a.health.summary) + "</div></div>" +
        '<div class="stat"><div class="k">Diversification</div><div class="v">' + esc(a.diversification_score) + '/100</div><div class="s">Top holding ' + esc(a.top_holding_pct) + "%</div></div></div>";
      html += '<div class="grid cols-2"><div class="stack"><div class="card"><h2>' + cur + " holdings</h2>";
      if (!b.holdings.length) html += '<div class="empty">No ' + cur + " holdings yet.</div>";
      else {
        html += table(["Asset", "Qty", "Avg", "Price", "Value", "P&L", "Day", "Weight", ""], b.holdings.map((h) => [
          assetLink(h.instrument_id || "", h.symbol, h.name) + (h.price_available ? "" : '<small class="muted">price = your cost</small>'),
          esc(num(h.quantity, 4)), esc(price(h.avg_cost)), esc(price(h.price)), esc(num(h.value, 2)),
          '<span class="' + pctClass(h.pnl_pct) + '">' + esc(num(h.pnl, 2)) + " (" + esc(pct(h.pnl_pct)) + ")</span>",
          pctSpan(h.day_change_pct), esc(num(h.weight_pct, 1)) + "%",
          '<button class="small-btn secondary" data-action="delete-holding" data-id="' + esc(h.id) + '">Remove</button>',
        ]), [1, 2, 3, 4, 5, 6, 7]);
      }
      html += "</div>";
      html += '<div class="card"><h2>Holding actions from AI</h2>';
      if (!b.holding_insights.length) html += '<div class="empty">No holding views yet.</div>';
      else b.holding_insights.forEach((i) => {
        html += '<div class="rec"><div class="top"><strong>' + esc(i.symbol) + "</strong> " + chip(i.action === "NO_DATA" ? "NO TRADE" : i.action) + "</div>" +
          '<div class="small muted">' + (i.label ? "label " + esc(i.label) + " | score " + esc(i.score === null || i.score === undefined ? "-" : Number(i.score).toFixed(1)) + " | " : "") + esc(i.reason || "") + "</div>" +
          (i.invalidation ? '<div class="small">What changes it: ' + esc(i.invalidation) + "</div>" : "") + "</div>";
      });
      html += "</div></div><div class=\"stack\">";
      // allocation
      html += '<div class="card"><h2>Sector allocation</h2><div class="bars">';
      if (!a.sector_allocation.length) html += '<div class="empty">Add holdings to see allocation.</div>';
      a.sector_allocation.forEach((s) => {
        html += '<div class="bar-row"><span>' + esc(s.sector) + '</span><div class="bar-track"><div class="bar-fill" data-w="' + Math.min(100, s.pct) + '%"></div></div><span>' + esc(s.pct) + "%</span></div>";
      });
      html += "</div></div>";
      html += '<div class="card"><h2>Market mix and flags</h2><div class="bars">';
      a.market_allocation.forEach((s) => {
        html += '<div class="bar-row"><span>' + esc(s.market) + '</span><div class="bar-track"><div class="bar-fill" data-w="' + Math.min(100, s.pct) + '%"></div></div><span>' + esc(s.pct) + "%</span></div>";
      });
      html += "</div>";
      if (a.flags.length) {
        html += "<ul class=\"clean small\">";
        a.flags.forEach((f) => { html += "<li><strong>" + esc(f.level) + ":</strong> " + esc(f.text) + "</li>"; });
        html += "</ul>";
      }
      html += "</div>";
      // underperformers + opportunities + cash
      html += '<div class="card"><h2>Underperforming holdings</h2>';
      html += b.underperformers.length ? table(["Asset", "P&L %", "P&L"], b.underperformers.map((u) => [esc(u.symbol), pctSpan(u.pnl_pct), esc(num(u.pnl, 2))]), [1, 2]) : '<div class="empty">No holding is at a loss.</div>';
      html += "</div>";
      html += '<div class="card"><h2>New-purchase ideas (not held)</h2>';
      html += b.opportunities.length ? table(["Asset", "AI view", "Score", "Entry zone"], b.opportunities.map((o) => [assetLink(o.instrument_id, o.symbol, o.name), chip(o.label), esc(o.score === null || o.score === undefined ? "-" : Number(o.score).toFixed(1)), esc((o.entry_zone_low || "-") + " to " + (o.entry_zone_high || "-"))]), [2]) : '<div class="empty">No fresh ideas from the last scan. Run an AI scan.</div>';
      html += "</div>";
      html += '<div class="card"><h2>Cash suggestion</h2><p class="small">' + esc(b.cash_suggestion.note) + "</p><div class=\"kv\"><span class=\"k\">Available cash</span><span class=\"v\">" + esc(num(b.cash_suggestion.available_cash, 2)) + '</span><span class="k">Suggested cash to hold</span><span class="v">' + esc(num(b.cash_suggestion.suggested_hold_cash, 2)) + '</span><span class="k">Suggested per idea (max)</span><span class="v">' + esc(num(b.cash_suggestion.suggested_per_idea, 2)) + "</span></div></div>";
      html += "</div></div>";
    });
    setView(html);
  }

  async function viewAsset(instrumentId, query) {
    const range = new URLSearchParams(query || "").get("range") || "1y";
    const [a, watch, ex] = await Promise.all([api("/api/assets/" + encodeURIComponent(instrumentId) + "?range=" + encodeURIComponent(range)), loadWatchState(), api("/api/assets/" + encodeURIComponent(instrumentId) + "/explain").catch(() => null)]);
    if (!a.data_available) {
      setView('<div class="card"><h1>' + esc(a.instrument.symbol) + " - " + esc(a.instrument.name) + '</h1><div class="warn-note">' + esc(a.note || "No data available.") + '</div><a href="#/stocks">Back to stocks</a></div>');
      return;
    }
    const q = a.quote, an = a.analysis, ai = an.ai || {};
    const watched = (watch[instrumentId] || []).some((w) => w.id === "wl_default");
    let html = '<div class="card"><div class="asset-head"><div><div class="asset-title"><h2>' + esc(a.instrument.name) + "</h2><span class=\"muted\">" + esc(a.instrument.symbol) + " | " + esc(a.instrument.exchange) + " | " + esc(a.instrument.sector) + "</span></div>" +
      '<div class="row mt8"><span class="price-big">' + esc(price(q.price)) + " " + esc(q.currency) + "</span>" + pctSpan(q.change_pct) + '<span class="muted small">as of ' + esc(q.as_of) + "</span></div>" +
      '<div class="row mt10">' +
      '<button class="' + (watched ? "secondary" : "") + '" data-action="wl-toggle" data-id="' + esc(instrumentId) + '" data-symbol="' + esc(a.instrument.symbol) + '">' + (watched ? "Watching" : "+ Watchlist") + "</button>" +
      '<a class="btn secondary" href="#/paper">Paper trade</a>' +
      (a.similar_assets.length ? '<a class="btn secondary" href="#/compare?ids=' + encodeURIComponent(instrumentId + "," + a.similar_assets[0].id) + '">Compare</a>' : "") +
      '<button class="secondary" data-action="news-refresh" data-id="' + esc(instrumentId) + '">Refresh news</button></div><div class="msg" id="newsMsg"></div></div>' +
      '<div><div class="kv">' +
      '<span class="k">Open</span><span class="v">' + esc(price(q.open)) + "</span>" +
      '<span class="k">High</span><span class="v">' + esc(price(q.high)) + "</span>" +
      '<span class="k">Low</span><span class="v">' + esc(price(q.low)) + "</span>" +
      '<span class="k">Prev close</span><span class="v">' + esc(price(q.prev_close_bar)) + "</span>" +
      '<span class="k">Volume</span><span class="v">' + esc(num(q.volume, 0)) + "</span>" +
      '<span class="k">52 week range</span><span class="v">' + esc(price(a.technical.low_52w)) + " - " + esc(price(a.technical.high_52w)) + "</span>" +
      '<span class="k">Volatility (1y)</span><span class="v">' + esc(a.performance.volatility_1y_pct === null ? "-" : a.performance.volatility_1y_pct + "%") + "</span>" +
      '<span class="k">Max drawdown (1y)</span><span class="v">' + esc(a.performance.max_drawdown_1y_pct === null ? "-" : a.performance.max_drawdown_1y_pct + "%") + "</span>" +
      "</div></div></div></div>";

    // AI assessment
    html += '<div class="grid cols-2 mb16"><div class="card"><div class="card-head"><h2>AI assessment</h2>' + chip(an.label) + "</div>";
    html += '<div class="row"><span class="muted small">Score</span><strong>' + esc(an.score === null || an.score === undefined ? "-" : Number(an.score).toFixed(1)) + "</strong>" +
      '<span class="muted small">Confidence</span><strong>' + esc(an.confidence === null || an.confidence === undefined ? "-" : Number(an.confidence).toFixed(0)) + "</strong>" +
      '<span class="muted small">Coverage</span><strong>' + esc(an.coverage === null || an.coverage === undefined ? "-" : Math.round(Number(an.coverage) * 100) + "%") + "</strong>" +
      '<span class="muted small">Rule</span><strong>' + esc(an.rule_id || "-") + "</strong></div>";
    html += '<div class="small muted mtmb">Coverage counts the check groups that have data. Missing groups (' + esc((an.missing_groups || []).join(", ") || "none") + ") lower confidence. " +
      (a.held ? "You hold this asset, so the view is about your holding." : "This view is about a new purchase.") + "</div>";
    if (an.entry || an.stop) {
      html += '<div class="row mb8">' + (an.entry_zone_low ? '<span class="pill">Entry zone ' + esc(an.entry_zone_low) + " - " + esc(an.entry_zone_high) + "</span>" : "") +
        (an.stop ? '<span class="pill">Stop ' + esc(an.stop) + "</span>" : "") + (an.target_1 ? '<span class="pill">Target 1 ' + esc(an.target_1) + "</span>" : "") +
        (an.target_2 ? '<span class="pill">Target 2 ' + esc(an.target_2) + "</span>" : "") + (an.rr_primary ? '<span class="pill">R:R ' + esc(an.rr_primary) + "</span>" : "") +
        (an.units ? '<span class="pill">Suggested units ' + esc(an.units) + "</span>" : "") + (an.max_loss ? '<span class="pill">Max loss ' + esc(an.max_loss) + " " + esc(q.currency) + "</span>" : "") + "</div>";
    }
    html += '<div class="explain">' + esc(an.explanation_text || "") + "</div>";
    if (an.invalidation) html += '<p class="small mt8"><strong>What could invalidate this view:</strong> ' + esc(an.invalidation) + "</p>";
    html += "</div>";

    // Forecasts and scenarios
    html += '<div class="card"><h2>Forecasts and scenarios</h2>';
    if (!a.forecasts.length) html += '<div class="empty">No active model covers this asset yet. Train models to enable forecasts.</div>';
    else {
      html += table(["Horizon", "Up probability", "Expected move", "Model view", "Model"], a.forecasts.map((f) => [
        esc(f.horizon_label), (f.calibrated ? esc((f.up_probability * 100).toFixed(1) + "%") : '<span class="muted">hidden (weak calibration)</span>'),
        esc(pct(f.expected_return_pct)), chip(f.direction_bias), '<span class="small">' + esc(f.model_version) + (f.promoted ? ' <span class="chip ACTIVE">promoted</span>' : ' <span class="chip CANDIDATE">research, not promoted</span>') + (f.calibration_error !== null && f.calibration_error !== undefined ? "<br>calib error " + (f.calibration_error * 100).toFixed(1) + "%" : "") + "</span>",
      ]), [1, 2]);
      html += '<p class="small muted">Probabilities appear only when the model\'s test calibration error is 8% or less. A research model did not beat the simple baselines on test data, so it does not change the AI score. A forecast is an estimate, never a guaranteed future price.</p>';
    }
    if (a.scenarios) {
      html += '<div class="grid cols-3 mt10">' +
        '<div class="stat"><div class="k">Bullish scenario</div><div class="s">' + esc(a.scenarios.bullish.text) + '</div><div class="v fs16">' + esc(a.scenarios.bullish.level) + "</div></div>" +
        '<div class="stat"><div class="k">Neutral scenario</div><div class="s">' + esc(a.scenarios.neutral.text) + '</div><div class="v fs16">' + esc(a.scenarios.neutral.level) + "</div></div>" +
        '<div class="stat"><div class="k">Bearish scenario</div><div class="s">' + esc(a.scenarios.bearish.text) + '</div><div class="v fs16">' + esc(a.scenarios.bearish.level) + "</div></div></div>" +
        '<p class="small muted">' + esc(a.scenarios.note) + "</p>";
    }
    html += "</div></div>";

    // Chart
    html += '<div class="card"><div class="card-head"><h2>Price chart</h2><div class="range-row">' +
      [["1m", "1M"], ["3m", "3M"], ["6m", "6M"], ["1y", "1Y"], ["3y", "3Y"], ["5y", "5Y"], ["max", "Max"]].map((r) =>
        '<button class="' + (range === r[0] ? "active" : "") + '" data-action="asset-range" data-id="' + esc(instrumentId) + '" data-range="' + r[0] + '">' + r[1] + "</button>").join("") +
      '</div></div><div class="chart-wrap"><canvas id="priceChart"></canvas></div><p class="small muted">' + esc(a.chart.note) + " Green line price, orange SMA 20, blue SMA 50. Bars are volume.</p></div>";

    // Performance + indicators + volume + valuation
    html += '<div class="grid cols-3">';
    html += '<div class="card"><h2>Historical performance</h2><div class="kv">' +
      [["1 week", a.performance["1w_pct"]], ["1 month", a.performance["1m_pct"]], ["3 months", a.performance["3m_pct"]], ["6 months", a.performance["6m_pct"]], ["1 year", a.performance["1y_pct"]], ["3 years", a.performance["3y_pct"]], ["5 years", a.performance["5y_pct"]]]
        .map((p) => '<span class="k">' + p[0] + '</span><span class="v">' + pctSpan(p[1]) + "</span>").join("") + "</div></div>";
    html += '<div class="card"><h2>Technical indicators</h2><div class="kv">' +
      [["RSI (14)", a.technical.rsi14], ["MACD hist", a.technical.macd_hist], ["SMA 20", a.technical.sma20], ["SMA 50", a.technical.sma50], ["SMA 200", a.technical.sma200], ["ADX (14)", a.technical.adx14], ["ATR (14)", a.technical.atr14], ["Stochastic %K", a.technical.stoch_k], ["Volume z-score", a.technical.volume_z]]
        .map((p) => '<span class="k">' + esc(p[0]) + '</span><span class="v">' + esc(p[1] === null || p[1] === undefined ? "-" : Number(p[1]).toFixed(2)) + "</span>").join("") + "</div></div>";
    html += '<div class="card"><h2>Volume and fundamentals</h2><div class="kv">' +
      '<span class="k">Latest volume</span><span class="v">' + esc(num(a.volume_analysis.latest_volume, 0)) + "</span>" +
      '<span class="k">20-day average</span><span class="v">' + esc(num(a.volume_analysis.avg_volume_20, 0)) + "</span>" +
      '<span class="k">Volume state</span><span class="v">' + esc(a.volume_analysis.volume_trend) + "</span></div>" +
      (a.fundamentals && a.fundamentals.available ? '<div class="note mt10">Fundamentals are loaded. See the Fundamentals section below for ratios and statements.</div>' : '<div class="warn-note mt10">Fundamentals: ' + esc((a.fundamentals && a.fundamentals.note) || "Not available for this asset.") + "</div>") + "</div>";
    html += "</div>";

    // AI components detail
    html += '<div class="grid cols-2"><div class="card"><h2>AI layer detail</h2>';
    if (ai.market_context) {
      html += '<p class="small"><strong>Market context:</strong> ' + esc(ai.market_context.note) + " Score " + esc(ai.market_context.score) + ".</p>";
    } else html += '<p class="small muted">Market context is not available (benchmark data missing).</p>';
    if (ai.ml) {
      html += '<p class="small"><strong>Model:</strong> ' + esc(ai.ml.model_version) + " (" + esc(ai.ml.algorithm) + ") sees up probability " + esc((Number(ai.ml.up_probability) * 100).toFixed(1)) + "% for " + esc(ai.ml.horizon_bars) + " sessions" +
        (ai.ml.calibrated ? " (calibrated; test error " + (Number(ai.ml.calibration_error) * 100).toFixed(1) + "%)." : ", but calibration is weak, so it is not shown as a probability.") + " This model passed the promotion checks on unseen data.</p>";
    } else if (a.forecasts.length) html += '<p class="small muted">No model has passed the promotion checks. The forecasts below come from research models and do not change the AI score.</p>';
    else html += '<p class="small muted">No model forecast is available for this asset. Train models to enable forecasts.</p>';
    if (ai.news && ai.news.count) html += '<p class="small"><strong>News tone:</strong> ' + chip(ai.news.label) + " from " + esc(ai.news.count) + " headlines. " + esc(ai.news.note) + "</p>";
    else html += '<p class="small muted">No recent news was found for this asset. Sentiment is not used.</p>';
    if (an.module_scores) {
      html += '<h3 class="mt8">Check group scores</h3><div class="bars">';
      Object.keys(an.module_scores).forEach((k) => {
        const v = Number(an.module_scores[k]);
        html += '<div class="bar-row"><span>' + esc(k.replace(/_/g, " ")) + '</span><div class="bar-track"><div class="bar-fill ' + (v < 0 ? "neg" : "") + '" data-w="' + Math.min(100, Math.abs(v)) + '"></div></div><span>' + esc(v.toFixed(0)) + "</span></div>";
      });
      html += "</div>";
    }
    html += "</div>";

    // Suitability
    html += '<div class="card"><h2>Is it suitable for you?</h2>' + (a.suitability.fits_profile ? '<div class="note">This asset fits your stated risk profile on the basic checks. This is not advice.</div>' : '<div class="warn-note">This asset may not fit your stated risk profile.</div>') +
      '<ul class="clean small">' + a.suitability.notes.map((n) => "<li>" + esc(n) + "</li>").join("") + "</ul>";
    html += '<p class="small muted">A good asset in general is not always a good fit for your portfolio. Check concentration and cash in <a href="#/portfolio">Portfolio</a>.</p></div></div>';

    // AI answers for the 10 key questions
    html += renderExplain(ex, instrumentId);

    // Fundamentals, valuation and financial statements
    html += renderFundamentals(a, instrumentId);

    // Peers, corporate actions and shareholding
    html += renderPeersAndActions(a);

    // News
    html += '<div class="card"><div class="card-head"><h2>News and sentiment</h2><span class="small muted">' + esc(a.news.sentiment.label) + (a.news.sentiment.count ? " | keyword score " + esc(a.news.sentiment.score) : "") + "</span></div>";
    if (!a.news.items.length) html += '<div class="empty">No headlines stored for this asset. Press "Refresh news" to fetch recent headlines.</div>';
    else a.news.items.forEach((n) => { html += newsRow(n); });
    html += '<p class="small muted">' + esc(a.news.note) + "</p></div>";

    // Similar / sector
    html += '<div class="grid cols-2"><div class="card"><h2>Related assets in ' + esc(a.instrument.sector) + "</h2>";
    html += a.similar_assets.length ? table(["Asset", "Price", "Day", "1M", "AI view"], a.similar_assets.map((r) => [assetLink(r.id, r.symbol, r.name), esc(price(r.price)), pctSpan(r.change_pct), pctSpan(r.return_1m_pct), chip(r.label)]), [1, 2, 3]) : '<div class="empty">No related assets loaded.</div>';
    html += "</div>";
    html += '<div class="card"><h2>Sector snapshot</h2>';
    if (a.sector) html += '<div class="kv"><span class="k">Sector</span><span class="v">' + esc(a.sector.sector) + '</span><span class="k">Stocks in sector</span><span class="v">' + esc(a.sector.count) + '</span><span class="k">Average 1 day</span><span class="v">' + pctSpan(a.sector.change_1d_pct) + '</span><span class="k">Average 1 month</span><span class="v">' + pctSpan(a.sector.return_1m_pct) + '</span><span class="k">Average 1 year</span><span class="v">' + pctSpan(a.sector.return_1y_pct) + '</span></div>';
    else html += '<div class="empty">Sector data is not available for this asset class.</div>';
    html += "</div></div>";

    // Evidence
    if (an.evidence && an.evidence.length) {
      html += '<div class="card"><h2>Evidence used</h2><ul class="clean small">' + an.evidence.map((e) => "<li><strong>" + esc(e.group) + ":</strong> " + esc(e.text) + "</li>").join("") + "</ul></div>";
    }
    setView(html);
    requestAnimationFrame(() => drawChart("priceChart", a.chart.candles));
    window.addEventListener("resize", debounce(() => drawChart("priceChart", a.chart.candles), 200), { once: true });
    // range buttons
    document.querySelectorAll('[data-action="asset-range"]').forEach((b) => b.addEventListener("click", () => {
      location.hash = "#/asset/" + encodeURIComponent(b.dataset.id) + "?range=" + encodeURIComponent(b.dataset.range);
    }));
    if (!watched) { /* default unwatched style */ }
  }

  function debounce(fn, ms) { let t = null; return function () { clearTimeout(t); t = setTimeout(fn, ms); }; }

  async function viewAI() {
    const [recs, perf] = await Promise.all([api("/api/recommendations"), api("/api/models/performance")]);
    let html = '<div class="card-head"><h1>AI Market Intelligence</h1><button data-action="scan" data-msg="actionMsg">Run AI scan</button></div><div class="msg" id="actionMsg"></div>';
    html += '<div class="note">Every saved view blends technical checks, active models, market context and news tone when those groups have real data. Coverage and confidence lower when a group is missing. The app never shows a probability unless the model passed a calibration check.</div>';
    html += '<div class="grid cols-4 mb16">';
    const labels = {};
    recs.recommendations.forEach((r) => { labels[r.label] = (labels[r.label] || 0) + 1; });
    ["BUY", "BUY MORE", "WATCHLIST", "HOLD", "NO TRADE", "IGNORE", "PARTIAL SELL", "SELL"].forEach((l) => {
      if (labels[l]) html += '<div class="stat"><div class="k">' + esc(l) + '</div><div class="v">' + esc(String(labels[l])) + "</div></div>";
    });
    html += "</div>";
    html += '<div class="card"><h2>Latest saved views</h2>';
    if (!recs.recommendations.length) html += '<div class="empty">No saved views. Load data and press "Run AI scan".</div>';
    else recs.recommendations.forEach((r) => { html += recCard(r); });
    html += "</div>";
    html += '<div class="card"><h2>Active forecasting models</h2>';
    html += perf.active_models.length ? table(["Model", "Version", "Algorithm", "Horizon", "Test accuracy", "Baseline", "Brier", "Net return after costs"], perf.active_models.map((v) => {
      const t = (v.metrics || {}).test || {}, b = v.baselines || {}, tr = (v.metrics || {}).trading || {};
      return [esc(v.model_key), esc(v.version), esc(v.algorithm), esc(String(v.horizon_bars)), esc(t.accuracy === undefined ? "-" : t.accuracy), esc(((b.majority || {}).classification || {}).accuracy === undefined ? "-" : ((b.majority || {}).classification || {}).accuracy), esc(t.brier === undefined ? "-" : t.brier), esc(tr.avg_net_return_pct === undefined ? "-" : tr.avg_net_return_pct + "%")];
    }), [3, 4, 5, 6, 7]) : '<div class="empty">No active model yet. Open Model Performance to train.</div>';
    html += "</div>";
    setView(html);
  }

  async function viewScreener(query) {
    const qs = new URLSearchParams(query || "");
    const params = {};
    qs.forEach((v, k) => { params[k] = v; });
    if (!Object.keys(params).length) { params.sort_by = "change_pct"; }
    const [data, meta] = await Promise.all([api("/api/screener?" + new URLSearchParams(params).toString()), api("/api/market/instruments")]);
    let html = '<div class="card-head"><h1>Market Screener</h1><a href="#/markets">Market overview</a></div>';
    html += '<div class="card"><h2>Quick screens</h2><div class="row">';
    data.presets.forEach((p) => {
      const q = new URLSearchParams(p.filters).toString();
      html += '<a class="btn secondary" href="#/screener?' + esc(q) + '">' + esc(p.name) + "</a>";
    });
    html += "</div></div>";
    html += '<div class="card"><h2>Filters</h2><form data-form="screener" class="form-grid">' +
      '<label class="field">Search <input name="q" value="' + esc(params.q || "") + '" placeholder="symbol, name, sector"></label>' +
      '<label class="field">Market <select name="market"><option value="">All</option><option value="IN_STOCK"' + (params.market === "IN_STOCK" ? " selected" : "") + '>Indian stocks and ETFs</option><option value="CRYPTO"' + (params.market === "CRYPTO" ? " selected" : "") + '>Crypto</option><option value="IN_INDEX"' + (params.market === "IN_INDEX" ? " selected" : "") + ">Index</option></select></label>" +
      '<label class="field">Type <select name="asset_class"><option value="">All</option>' + ["STOCK", "ETF", "CRYPTO", "INDEX"].map((c) => '<option value="' + c + '"' + (params.asset_class === c ? " selected" : "") + ">" + c + "</option>").join("") + "</select></label>" +
      '<label class="field">Sector <select name="sector"><option value="">All</option>' + (data.filters.sectors || []).map((s) => '<option value="' + esc(s) + '"' + (params.sector === s ? " selected" : "") + ">" + esc(s) + "</option>").join("") + "</select></label>" +
      '<label class="field">AI view <select name="label"><option value="">Any</option>' + (data.filters.labels || []).map((l) => '<option value="' + esc(l) + '"' + (params.label === l ? " selected" : "") + ">" + esc(l) + "</option>").join("") + "</select></label>" +
      '<label class="field">Trend <select name="trend"><option value="">Any</option><option value="UP"' + (params.trend === "UP" ? " selected" : "") + '>UP</option><option value="DOWN"' + (params.trend === "DOWN" ? " selected" : "") + '>DOWN</option><option value="SIDEWAYS"' + (params.trend === "SIDEWAYS" ? " selected" : "") + ">SIDEWAYS</option></select></label>" +
      '<label class="field">Min day change % <input name="min_change" value="' + esc(params.min_change || "") + '" placeholder="-2"></label>' +
      '<label class="field">Max day change % <input name="max_change" value="' + esc(params.max_change || "") + '" placeholder="5"></label>' +
      '<label class="field">RSI min <input name="rsi_min" value="' + esc(params.rsi_min || "") + '" placeholder="30"></label>' +
      '<label class="field">RSI max <input name="rsi_max" value="' + esc(params.rsi_max || "") + '" placeholder="70"></label>' +
      '<label class="field">Min volume z-score <input name="min_volume_z" value="' + esc(params.min_volume_z || "") + '" placeholder="1.5"></label>' +
      '<label class="field">Sort by <select name="sort_by">' + ["change_pct", "return_1w_pct", "return_1m_pct", "return_3m_pct", "return_1y_pct", "rsi14", "volume_z", "price", "score", "volume_value", "symbol"].map((s) => '<option value="' + s + '"' + ((params.sort_by || "change_pct") === s ? " selected" : "") + ">" + s + "</option>").join("") + "</select></label>" +
      '<label class="field">Sort direction <select name="sort_dir"><option value="desc"' + ((params.sort_dir || "desc") === "desc" ? " selected" : "") + '>High to low</option><option value="asc"' + (params.sort_dir === "asc" ? " selected" : "") + ">Low to high</option></select></label>" +
      '<button type="submit">Apply filters</button><a class="btn secondary" href="#/screener">Clear</a></form></div>';
    html += '<div class="card"><div class="card-head"><h2>' + esc(String(data.total)) + " of " + esc(String(data.universe)) + ' assets match</h2></div>' + instrumentsTable(data.rows) + "</div>";
    setView(html);
  }

  async function viewSectors() {
    const data = await api("/api/market/sectors");
    const rows = data.sectors || [];
    const best = rows[0], worst = rows[rows.length - 1];
    let html = '<div class="card-head"><h1>Sector Analysis</h1><a href="#/markets">Market overview</a></div>';
    html += '<div class="grid cols-3 mb16">' +
      '<div class="stat"><div class="k">Strongest sector today</div><div class="v">' + esc(best ? best.sector : "-") + '</div><div class="s">' + (best ? pctSpan(best.change_1d_pct) + " | " + esc(best.advancing) + " up" : "") + "</div></div>" +
      '<div class="stat"><div class="k">Weakest sector today</div><div class="v">' + esc(worst ? worst.sector : "-") + '</div><div class="s">' + (worst ? pctSpan(worst.change_1d_pct) + " | " + esc(worst.declining) + " down" : "") + "</div></div>" +
      '<div class="stat"><div class="k">Sectors covered</div><div class="v">' + esc(String(rows.length)) + '</div><div class="s">Built from NIFTY 50 members with stored data</div></div></div>';
    html += '<div class="card"><h2>Sector performance</h2>' + table(["Sector", "Stocks", "1D", "1W", "1M", "3M", "1Y", "Advancing / declining", "Leaders"], rows.map((s) => [
      "<strong>" + esc(s.sector) + "</strong>", esc(String(s.count)), pctSpan(s.change_1d_pct), pctSpan(s.return_1w_pct), pctSpan(s.return_1m_pct), pctSpan(s.return_3m_pct), pctSpan(s.return_1y_pct), esc(s.advancing + " / " + s.declining), esc((s.symbols || []).join(", ")),
    ]), [1, 2, 3, 4, 5, 6, 7]) + '<p class="small muted">Sector averages use equal weights over available stocks. Values come from stored daily closes.</p></div>';
    setView(html);
  }

  async function viewLab() {
    const [mov, regime, sectors, m] = await Promise.all([api("/api/market/movers"), api("/api/market/regime"), api("/api/market/sectors"), api("/api/market/instruments")]);
    const rows = m.instruments;
    const latest = {};
    rows.forEach((r) => { if (r.as_of) latest[r.as_of] = (latest[r.as_of] || 0) + 1; });
    const dates = Object.keys(latest).sort().reverse().slice(0, 5);
    let html = '<div class="card-head"><h1>Market Lab</h1><div class="small muted">Research tools on stored real daily data</div></div>';
    html += '<div class="grid cols-2"><div class="card"><h2>Market regime detection</h2>';
    if (regime.index) {
      html += '<div class="row">' + chip(regime.regime) + '<span class="muted small">' + esc(regime.index.name || "") + "</span></div><p>" + esc(regime.text) + "</p>" +
        '<div class="kv"><span class="k">Index level</span><span class="v">' + esc(num(regime.index.price, 2)) + '</span><span class="k">Day change</span><span class="v">' + pctSpan(regime.index.change_pct) + '</span><span class="k">SMA 20 / 50 / 200</span><span class="v">' + esc(price(regime.index.sma20)) + " / " + esc(price(regime.index.sma50)) + " / " + esc(price(regime.index.sma200)) + '</span><span class="k">20-day volatility</span><span class="v">' + esc(num((regime.volatility_20d || 0) * 100, 2)) + "%</span></div>";
    } else html += '<div class="empty">Load index data with "Update market data".</div>';
    html += "</div>";
    html += '<div class="card"><h2>Multi-timeframe movement snapshot</h2>';
    const moveRows = [["1 week", "return_1w_pct"], ["1 month", "return_1m_pct"], ["3 months", "return_3m_pct"]].map((pair) => {
      const list = rows.filter((r) => r[pair[1]] !== null && r[pair[1]] !== undefined).sort((a, b) => b[pair[1]] - a[pair[1]]);
      if (!list.length) return [pair[0], "-", "-", "-", "-"];
      const top = list[0], bottom = list[list.length - 1];
      return [pair[0], esc(top.symbol), pctSpan(top[pair[1]]), esc(bottom.symbol), pctSpan(bottom[pair[1]])];
    });
    html += table(["Timeframe", "Leader", "Move", "Laggard", "Move"], moveRows, [2, 4]);
    html += '<p class="small muted">Data dates in view: ' + esc(dates.join(", ") || "none") + "</p></div></div>";

    html += '<div class="grid cols-2">';
    [["Unusual price and volume moves", mov.unusual_volume], ["Volume leaders", mov.volume_leaders]].forEach((pair) => {
      html += '<div class="card"><h2>' + pair[0] + "</h2>";
      html += pair[1].length ? table(["Asset", "Price", "Day", "Vol z"], pair[1].map((r) => [assetLink(r.id, r.symbol, r.name), esc(price(r.price)), pctSpan(r.change_pct), esc(r.volume_z === null || r.volume_z === undefined ? "-" : Number(r.volume_z).toFixed(1))]), [1, 2, 3]) : '<div class="empty">No unusual volume today (z-score of 2 or more).</div>';
      html += "</div>";
    });
    html += "</div>";
    html += '<div class="card"><h2>Sector performance summary</h2>' + table(["Sector", "1D", "1W", "1M", "Count"], (sectors.sectors || []).map((s) => [esc(s.sector), pctSpan(s.change_1d_pct), pctSpan(s.return_1w_pct), pctSpan(s.return_1m_pct), esc(String(s.count))]), [1, 2, 3, 4]) + "</div>";
    html += '<div class="card"><h2>How to use the lab</h2><ul class="clean small"><li>Use the <a href="#/screener">Screener</a> for trend filters and RSI ranges.</li><li>Open an asset page to compare with related assets through <a href="#/compare?ids=">Compare</a>.</li><li>All rows come from stored daily bars. Values marked missing are not estimated.</li></ul></div>';
    setView(html);
  }

  async function viewCompare(query) {
    const ids = (new URLSearchParams(query || "").get("ids") || "").split(",").filter(Boolean);
    const m = await api("/api/market/instruments");
    const options = m.instruments.slice(0, 200);
    let html = '<div class="card-head"><h1>Compare assets</h1></div><div class="card"><form method="get" id="compareForm" class="row">' +
      '<label class="field grow">Asset A <select id="cmpA">' + options.map((o) => '<option value="' + esc(o.id) + '"' + (ids[0] === o.id ? " selected" : "") + ">" + esc(o.symbol + " - " + o.name) + "</option>").join("") + "</select></label>" +
      '<label class="field grow">Asset B <select id="cmpB">' + options.map((o) => '<option value="' + esc(o.id) + '"' + (ids[1] === o.id ? " selected" : "") + ">" + esc(o.symbol + " - " + o.name) + "</option>").join("") + "</select></label>" +
      '<button type="button" id="cmpGo">Compare</button></form></div>';
    if (ids.length >= 2) {
      const data = await api("/api/compare?ids=" + encodeURIComponent(ids.slice(0, 4).join(",")));
      html += '<div class="card"><h2>Side by side</h2>' + table(["Measure"].concat(data.assets.map((a) => esc(a.symbol))), [
        ["Name"].concat(data.assets.map((a) => esc(a.name))),
        ["Price"].concat(data.assets.map((a) => esc(price(a.price)))),
        ["Day change"].concat(data.assets.map((a) => pctSpan(a.change_pct))),
        ["1 week"].concat(data.assets.map((a) => pctSpan(a.return_1w_pct))),
        ["1 month"].concat(data.assets.map((a) => pctSpan(a.return_1m_pct))),
        ["3 months"].concat(data.assets.map((a) => pctSpan(a.return_3m_pct))),
        ["1 year"].concat(data.assets.map((a) => pctSpan(a.return_1y_pct))),
        ["RSI (14)"].concat(data.assets.map((a) => esc(a.rsi14 === null || a.rsi14 === undefined ? "-" : Number(a.rsi14).toFixed(1)))),
        ["Trend"].concat(data.assets.map((a) => chip(a.trend))),
        ["Volatility (1y)"].concat(data.assets.map((a) => esc(a.volatility_1y_pct === null ? "-" : a.volatility_1y_pct + "%"))),
        ["Max drawdown (1y)"].concat(data.assets.map((a) => esc(a.max_drawdown_1y_pct === null ? "-" : a.max_drawdown_1y_pct + "%"))),
      ], data.assets.map((_, i) => i + 1)) + "</div>";
      html += '<div class="card"><h2>Return correlation (last year)</h2>' + table(["Pair", "Correlation", "Common days"], data.correlations.map((c) => [esc(c.a + " vs " + c.b), esc(c.correlation_1y === null ? "-" : c.correlation_1y), esc(String(c.common_days))]), [1, 2]) + '<p class="small muted">' + esc(data.note) + "</p></div>";
    } else {
      html += '<div class="card"><div class="empty">Pick two assets and press Compare.</div></div>';
    }
    setView(html);
    const go = $("cmpGo");
    if (go) go.addEventListener("click", () => { location.hash = "#/compare?ids=" + encodeURIComponent($("cmpA").value + "," + $("cmpB").value); });
  }

  async function viewNews() {
    const [news, m] = await Promise.all([api("/api/news?limit=60"), api("/api/market/instruments")]);
    let html = '<div class="card-head"><h1>News and Sentiment</h1></div>';
    html += '<div class="note">Headlines come from Google News RSS. Tone is a simple keyword score on the headline and snippet. It is rough and not a forecast. Sentiment counts in AI views only when headlines exist for that asset.</div>';
    html += '<div class="card"><h2>Fetch headlines for an asset</h2><form data-form="news-refresh" class="row"><select name="instrument_id" class="w360" required>' + m.instruments.map((i) => '<option value="' + esc(i.id) + '">' + esc(i.symbol + " - " + i.name) + "</option>").join("") + '</select><button type="submit">Refresh news</button></form><div class="msg" id="newsRefreshMsg"></div></div>';
    html += '<div class="card"><h2>Stored headlines</h2>';
    if (!news.items.length) html += '<div class="empty">No headlines stored yet. Refresh news for an asset.</div>';
    else news.items.forEach((n) => { html += newsRow(n); });
    html += "</div>";
    setView(html);
  }

  let paperCache = null;
  async function renderPaperDetail(accountId) {
    const box = $("paperDetail");
    if (!box) return;
    box.textContent = "Loading account...";
    try {
      const d = await api("/api/paper/accounts/" + encodeURIComponent(accountId));
      let html = '<div class="card-head"><h3>' + esc(d.account.name) + '</h3><button class="small-btn secondary" data-action="paper-reset" data-id="' + esc(accountId) + '">Reset account</button></div>';
      html += '<div class="grid cols-4"><div class="stat"><div class="k">Cash</div><div class="v">' + esc(num(d.account.cash, 2)) + '</div><div class="s">' + esc(d.account.currency) + '</div></div>' +
        '<div class="stat"><div class="k">Equity</div><div class="v">' + esc(num(d.equity, 2)) + '</div><div class="s">cash + positions</div></div>' +
        '<div class="stat"><div class="k">Positions</div><div class="v">' + esc(String(d.positions.length)) + '</div></div>' +
        '<div class="stat"><div class="k">Fills</div><div class="v">' + esc(String(d.trades.length)) + '</div></div></div>';
      if (d.positions.length) {
        html += '<h3 class="mt12">Open positions</h3>' + table(["Asset", "Qty", "Avg cost", "Mark", "Value", "Unrealised P&L", "Stop", "Target", "Open R"], d.positions.map((p) => [
          assetLink(p.instrument_id || "", p.symbol), esc(num(p.quantity, 4)), esc(price(p.avg_cost)), esc(price(p.mark_price)), esc(num(p.market_value, 2)),
          '<span class="' + pctClass(p.unrealized_pl) + '">' + esc(num(p.unrealized_pl, 2)) + (p.unrealized_pct ? " (" + esc(pct(p.unrealized_pct)) + ")" : "") + "</span>",
          esc(p.working_stop || "-"), esc(p.target_2 || p.target_1 || "-"), esc(p.open_r || "-"),
        ]), [1, 2, 3, 4, 5, 6, 7, 8]);
      } else html += '<div class="empty">No open paper positions in this account.</div>';
      if (d.trades.length) {
        html += '<h3 class="mt12">Fill history</h3>' + table(["Time", "Asset", "Side", "Qty", "Price", "Costs", "Realised P&L"], d.trades.slice(-20).reverse().map((f) => {
          const inst = (paperCache || []).find((i) => i.id === f.instrument_id);
          return [esc(String(f.fill_bar_time).slice(0, 19).replace("T", " ")), esc(inst ? inst.symbol : f.instrument_id), esc(f.side), esc(num(f.quantity, 4)), esc(price(f.price)), esc(num(f.total_costs, 2)), esc(f.realized_pl || "-")];
        }), [3, 4, 5, 6]);
      }
      box.innerHTML = html;
    } catch (e) { box.textContent = e.message; }
  }

  async function viewPaper() {
    const [acc, m] = await Promise.all([api("/api/paper/accounts"), api("/api/market/instruments")]);
    paperCache = m.instruments;
    let html = '<div class="card-head"><h1>Paper Trading</h1><span class="badge warn">SIMULATED ONLY</span></div>';
    html += '<div class="note">Paper trading uses virtual money and realistic costs. Orders never reach a broker. Backtests and replay are separate from these accounts.</div>';
    html += '<div class="card"><h2>Accounts</h2><div class="row">';
    acc.accounts.filter((a) => a.status === "ACTIVE").forEach((a) => {
      html += '<button class="secondary" data-action="paper-view" data-id="' + esc(a.id) + '">' + esc(a.name) + " | cash " + esc(num(a.cash, 2)) + " " + esc(a.currency) + "</button>";
    });
    html += "</div><div id=\"paperDetail\" class=\"mt14\"></div></div>";
    const active = acc.accounts.filter((a) => a.status === "ACTIVE");
    html += '<div class="card"><h2>Place a simulated order</h2><form data-form="order" class="form-grid">' +
      '<label class="field">Account <select name="account_id">' + active.map((a) => '<option value="' + esc(a.id) + '">' + esc(a.name) + " (" + esc(a.currency) + ")</option>").join("") + "</select></label>" +
      '<label class="field">Instrument <select name="instrument_id">' + m.instruments.map((i) => '<option value="' + esc(i.id) + '">' + esc(i.symbol + " - " + i.name) + "</option>").join("") + "</select></label>" +
      '<label class="field">Side <select name="side"><option>BUY</option><option>SELL</option></select></label>' +
      '<label class="field">Quantity <input name="quantity" value="1" required></label>' +
      '<label class="field">Price (blank = latest close) <input name="price" placeholder=""></label>' +
      '<label class="field">Stop-loss (optional, BUY) <input name="stop" placeholder=""></label>' +
      '<label class="field">Target 1 (optional) <input name="target_1" placeholder=""></label>' +
      '<label class="field">Target 2 (optional) <input name="target_2" placeholder=""></label>' +
      '<button type="submit">Place simulated order</button></form><div class="msg" id="orderMsg"></div>' +
      '<p class="small muted">Use the matching currency account: INR for Indian stocks and ETFs, USDT for crypto. Quantity must fit the lot step (whole shares for stocks, 0.0001 for crypto).</p></div>';
    html += '<div class="card"><h2>Update stop or target on a position</h2><form data-form="plan" class="form-grid">' +
      '<label class="field">Account <select name="account_id">' + active.map((a) => '<option value="' + esc(a.id) + '">' + esc(a.name) + "</option>").join("") + "</select></label>" +
      '<label class="field">Instrument <select name="instrument_id">' + m.instruments.map((i) => '<option value="' + esc(i.id) + '">' + esc(i.symbol) + "</option>").join("") + "</select></label>" +
      '<label class="field">Stop <input name="stop" placeholder=""></label><label class="field">Target 1 <input name="target_1" placeholder=""></label><label class="field">Target 2 <input name="target_2" placeholder=""></label>' +
      '<button type="submit">Save plan</button></form><div class="msg" id="planMsg"></div></div>';
    html += '<div class="card"><h2>Archived accounts</h2>';
    const archived = acc.accounts.filter((a) => a.status !== "ACTIVE");
    html += archived.length ? table(["Name", "Currency", "Cash", "Status"], archived.map((a) => [esc(a.name), esc(a.currency), esc(num(a.cash, 2)), esc(a.status)]), [2]) : '<div class="empty">No archived accounts.</div>';
    html += "</div>";
    setView(html);
    if (active.length) renderPaperDetail(active[0].id);
  }

  async function viewPredictions() {
    const [ledger, forecasts, replayRuns] = await Promise.all([api("/api/ledger/predictions"), api("/api/models/predictions?limit=100"), api("/api/replay/runs")]);
    const runId = replayRuns.runs.length ? replayRuns.runs[0].id : null;
    const replayPreds = runId ? await api("/api/replay/predictions?run_id=" + encodeURIComponent(runId) + "&limit=100") : { predictions: [] };
    let html = '<div class="card-head"><h1>Prediction History</h1><button data-action="evaluate" data-msg="evalMsg">Evaluate due recommendations</button></div><div class="msg" id="evalMsg"></div>';
    html += '<div class="note">Saved predictions are never overwritten. Live recommendations, model forecasts and replay forecasts are kept in separate append-only tables.</div>';
    html += '<div class="card"><div class="card-head"><h2>Live recommendation ledger</h2><a href="#/ai">Open AI views</a></div>';
    html += ledger.predictions.length ? table(["Saved", "Asset", "Label", "Horizon", "Status", "Outcome", "Return %", "Return R"], ledger.predictions.slice(0, 60).map((p) => [
      esc(String(p.created_at || "").slice(0, 10)), assetLink(p.instrument_id, p.symbol), chip(p.label), esc(p.horizon_label + " (" + p.horizon_bars + "d)"), esc(p.lifecycle_status || "-"), p.outcome ? chip(p.outcome) : '<span class="muted small">' + esc(p.status_code || "not due") + "</span>", p.return_pct !== null && p.return_pct !== undefined ? pctSpan(p.return_pct) : "-", esc(p.return_r || "-"),
    ]), [6, 7]) : '<div class="empty">No live predictions saved yet. Run an AI scan.</div></div>';
    html += '<div class="card"><div class="card-head"><h2>Model forecast history</h2><a href="#/models">Model performance</a></div>';
    html += forecasts.predictions.length ? table(["As of", "Asset", "Horizon", "Up probability", "Expected move", "Model view", "Model"], forecasts.predictions.slice(0, 80).map((p) => [
      esc(String(p.as_of).slice(0, 10)), assetLink(p.instrument_id, p.symbol), esc(p.horizon_bars + " sessions"), esc((Number(p.up_probability) * 100).toFixed(1) + "%"), esc(pct(p.expected_return_pct)), chip(p.direction_bias), esc(p.version),
    ]), [2, 3, 4]) : '<div class="empty">No model forecasts saved yet. Run an AI scan with an active model.</div></div>';
    html += '<div class="card"><div class="card-head"><h2>Historical replay predictions</h2><a href="#/models">Run replay</a></div>';
    if (!runId) html += '<div class="empty">No replay has been run yet.</div>';
    else {
      const sum = replayRuns.runs[0].summary || {};
      html += '<p class="small">Latest run ' + esc(runId) + ": " + esc(String(sum.rows)) + " forecasts, hit rate " + esc(String(sum.hit_rate_pct)) + "%, direction accuracy " + esc(String(sum.direction_accuracy_pct)) + "%, average net return " + esc(String(sum.avg_net_return_pct)) + "%.</p>";
      html += replayPreds.predictions.length ? table(["Date", "Asset", "Horizon", "View", "Entry", "Stop", "Target", "Outcome", "Actual %", "Net %", "MFE %", "MAE %"], replayPreds.predictions.slice(0, 80).map((p) => [
        esc(String(p.as_of).slice(0, 10)), assetLink(p.instrument_id, p.symbol), esc(p.horizon_bars + " sessions"), chip(p.direction_bias), esc(price(p.entry)), esc(price(p.stop)), esc(price(p.target)), chip(p.actual_outcome) + '<div class="small muted">' + esc(p.exit_reason) + "</div>", pctSpan(p.actual_return_pct), pctSpan(p.net_return_pct), esc(p.mfe_pct === null ? "-" : pct(p.mfe_pct)), esc(p.mae_pct === null ? "-" : pct(p.mae_pct)),
      ]), [4, 5, 6, 8, 9, 10, 11]) : '<div class="empty">No rows in this run.</div>';
    }
    html += "</div>";
    setView(html);
  }

  async function viewModels() {
    const perf = await api("/api/models/performance");
    let html = '<div class="card-head"><h1>Model Performance</h1><div class="row"><button data-action="train" data-msg="modelMsg">Train models</button><button class="secondary" data-action="replay" data-msg="modelMsg">Run replay</button></div></div><div class="msg" id="modelMsg"></div>';
    html += '<div class="note">Models train on history up to 2022, tune on 2023-2024 and are judged on 2025 onward. A model becomes active only when it beats simple baselines and shows a positive net return after cost estimates. Old versions are kept. Replay uses only data that existed at each past date.</div>';
    html += '<div class="grid cols-3 mb16">';
    perf.active_models.forEach((v) => {
      const t = (v.metrics || {}).test || {}, tr = (v.metrics || {}).trading || {}, b = v.baselines || {};
      html += '<div class="stat"><div class="k">' + esc(v.model_key) + ' | active</div><div class="v fs16">' + esc(v.version) + '</div>' +
        '<div class="kv small mt8"><span class="k">Test accuracy</span><span class="v">' + esc(t.accuracy) + '</span><span class="k">Majority baseline</span><span class="v">' + esc((((b.majority || {}).classification) || {}).accuracy) + '</span><span class="k">Momentum baseline</span><span class="v">' + esc((((b.momentum_20d || {}).classification) || {}).accuracy) + '</span><span class="k">Brier score</span><span class="v">' + esc(t.brier) + '</span><span class="k">Calibration error</span><span class="v">' + esc(t.calibration_error === null || t.calibration_error === undefined ? "-" : (t.calibration_error * 100).toFixed(1) + "%") + '</span><span class="k">Avg net return</span><span class="v">' + esc(tr.avg_net_return_pct === undefined ? "-" : tr.avg_net_return_pct + "%") + '</span><span class="k">Simulated trades</span><span class="v">' + esc(tr.trades) + '</span><span class="k">Test rows</span><span class="v">' + esc(t.rows) + "</span></div></div>";
    });
    if (!perf.active_models.length) html += '<div class="card"><div class="empty">No active model. Train models after the data update.</div></div>';
    html += "</div>";
    html += '<div class="card"><h2>Forecast accuracy from saved forecasts</h2>';
    const fa = perf.forecast_accuracy;
    html += '<div class="grid cols-3"><div class="stat"><div class="k">Forecasts checked</div><div class="v">' + esc(String(fa.checked)) + '</div><div class="s">Horizons fully passed</div></div><div class="stat"><div class="k">Direction hit rate</div><div class="v">' + esc(fa.direction_hit_rate_pct === null ? "-" : fa.direction_hit_rate_pct + "%") + '</div><div class="s">Up/down call matched</div></div><div class="stat"><div class="k">Mean abs return error</div><div class="v">' + esc(fa.mean_abs_return_error_pct === null ? "-" : fa.mean_abs_return_error_pct + "%") + '</div><div class="s">Expected vs actual move</div></div></div>';
    html += '<p class="small muted">' + esc(fa.note) + "</p></div>";
    html += '<div class="card"><h2>Model comparison (all versions)</h2>';
    html += perf.comparison.length ? table(["Model", "Version", "Algorithm", "Status", "Test accuracy", "Majority", "Momentum", "Brier", "Calib error", "Net return", "Trades", "Test rows"], perf.comparison.map((c) => [
      esc(c.model_key), esc(c.version), esc(c.algorithm), chip(c.status), esc(c.test_accuracy === null ? "-" : c.test_accuracy), esc(c.majority_accuracy === null ? "-" : c.majority_accuracy), esc(c.momentum_accuracy === null ? "-" : c.momentum_accuracy), esc(c.brier === null ? "-" : c.brier), esc(c.calibration_error === null ? "-" : (c.calibration_error * 100).toFixed(1) + "%"), esc(c.net_return_pct === null ? "-" : c.net_return_pct + "%"), esc(c.trades === null ? "-" : c.trades), esc(c.rows_test === null ? "-" : c.rows_test),
    ]), [4, 5, 6, 7, 8, 9, 10, 11]) : '<div class="empty">No model versions yet.</div>';
    html += "</div>";
    html += '<div class="card"><h2>Promotion log</h2>';
    html += perf.promotions.length ? table(["When", "Model", "Version", "Decision", "Reasons"], perf.promotions.map((p) => [esc(String(p.created_at).slice(0, 19).replace("T", " ")), esc(p.model_key), esc(p.version), chip(p.decision), esc((p.reason.reasons || []).join("; "))])) : '<div class="empty">No promotions yet.</div>';
    html += "</div>";
    setView(html);
  }

  async function viewSettings() {
    const [pf, status, holdings] = await Promise.all([api("/api/profile"), api("/api/data/status"), api("/api/holdings")]);
    const u = status.universe || {};
    let html = '<div class="card-head"><h1>Settings and Financial Profile</h1></div>';
    html += '<div class="card"><h2>Financial profile</h2><p class="small muted">Investable cash is separate from protected savings. The app never suggests using protected savings.</p>' +
      '<form data-form="profile" class="form-grid">' +
      '<label class="field">Available cash for investing (INR) <input name="available_cash_inr" value="' + esc(pf.available_cash_inr) + '"></label>' +
      '<label class="field">Available cash for investing (USDT) <input name="available_cash_usdt" value="' + esc(pf.available_cash_usdt) + '"></label>' +
      '<label class="field">Protected savings (not for investing) <input name="protected_savings" value="' + esc(pf.protected_savings) + '"></label>' +
      '<label class="field">Monthly investment (optional) <input name="monthly_investment" value="' + esc(pf.monthly_investment || "") + '"></label>' +
      '<label class="field">Risk tolerance <select name="risk_tolerance"><option value="LOW"' + (pf.risk_tolerance === "LOW" ? " selected" : "") + '>LOW - steady, small swings</option><option value="MEDIUM"' + (pf.risk_tolerance === "MEDIUM" ? " selected" : "") + '>MEDIUM - some swings</option><option value="HIGH"' + (pf.risk_tolerance === "HIGH" ? " selected" : "") + '>HIGH - large swings are fine</option></select></label>' +
      '<label class="field">Notes <input name="notes" value="' + esc(pf.notes || "") + '" placeholder="e.g. long term goals"></label>' +
      '<button type="submit">Save profile</button></form><div class="msg" id="profileMsg"></div></div>';
    html += '<div class="card"><h2>Market data</h2>' +
      '<div class="grid cols-4"><div class="stat"><div class="k">Stocks</div><div class="v">' + esc(String(u.stocks || 0)) + '</div></div><div class="stat"><div class="k">ETFs</div><div class="v">' + esc(String(u.etfs || 0)) + '</div></div><div class="stat"><div class="k">Crypto</div><div class="v">' + esc(String(u.crypto || 0)) + '</div></div><div class="stat"><div class="k">Indices</div><div class="v">' + esc(String(u.indices || 0)) + '</div></div></div>' +
      '<p class="small muted mt8">Latest real bar: ' + esc(String(status.latest_bar || "none").slice(0, 10)) + " | Corporate actions stored: " + esc(JSON.stringify(status.corporate_actions || {})) + "</p>" +
      '<div class="row"><button data-action="update" data-msg="dataMsg">Update market data (10 years)</button><span class="msg" id="dataMsg"></span></div>' +
      '<ul class="clean small mt10">' + (status.notes || []).map((n) => "<li>" + esc(n) + "</li>").join("") + "</ul>";
    if ((status.sources || []).length) {
      html += '<h3>Sources</h3>' + table(["Source", "Status", "Last success", "Last error"], status.sources.map((s) => [esc(s.source), chip(s.status === "OK" ? "ACTIVE" : s.status === "DOWN" ? "REJECTED" : "CANDIDATE"), esc(String(s.last_success_at || "-").slice(0, 19).replace("T", " ")), esc(s.last_error || "-")]));
    }
    if ((status.quality_reports || []).length) {
      html += '<h3>Latest quality checks</h3>' + table(["Asset", "Rows", "From", "To", "Status", "Notes"], status.quality_reports.slice(0, 8).map((q) => [esc(q.symbol || q.instrument_id || "-"), esc(String(q.rows)), esc(q.first_date), esc(q.last_date), chip(q.status), esc((q.issues || []).join(" "))]));
    }
    html += "</div>";
    html += '<div class="card"><h2>Holdings (' + esc(String(holdings.holdings.length)) + ')</h2>' + (holdings.holdings.length ? table(["Symbol", "Name", "Market", "Qty", "Avg cost", "Since"], holdings.holdings.map((h) => [esc(h.symbol), esc(h.name), esc(h.market), esc(h.quantity), esc(h.avg_cost), esc(h.bought_on || "-")])) : '<div class="empty">No holdings yet. Add them in Portfolio.</div>') + "</div>";
    html += '<div class="card"><h2>Backup and privacy</h2><div class="row"><button data-action="backup">Export local backup</button><span class="msg" id="backupMsg"></span></div>' +
      '<p class="small muted">Backups hold the local database only. They never contain API keys or logs.</p>' +
      '<h3 class="mt12">Erase all local data</h3><p class="small">This cannot be undone. Type ERASE to confirm.</p><div class="row"><input id="eraseText" placeholder="ERASE" class="w180"><button class="danger" data-action="erase">Erase all data</button></div><div class="msg" id="eraseMsg"></div></div>';
    setView(html);
  }

  // ------------------------------------------------------------------ AI Stock Picks views
  function pickCard(p, compact) {
    const hasEntry = p.entry_low !== null && p.entry_low !== undefined;
    let html = '<article class="pick-card pick-' + esc(p.action) + '"><div class="pick-top"><div><a class="sym" href="#/pick/' + encodeURIComponent(p.id) + '">' + esc(p.symbol) + '</a> <small class="muted">' + esc(p.name || "") + '</small></div>' +
      '<div class="row">' + chip(p.action) + '<span class="conv" title="AI conviction is an agreement score, not a probability of profit">Conviction ' + esc(num(p.conviction, 1)) + '</span></div></div>';
    html += '<div class="small muted mt4">' + esc(p.strategy_title || p.strategy) + ' | ' + esc(p.sector || "-") + ' | ' + esc(p.risk_level || "-") + ' risk | trend ' + esc(p.trend || "-") + ' | data ' + esc(p.data_as_of || "-") + '</div>';
    html += '<div class="pick-price mt6"><strong>' + esc(price(p.price_at_pick)) + '</strong>' + (hasEntry ? ' <span class="small muted">Entry range ' + esc(price(p.entry_low)) + ' - ' + esc(price(p.entry_high)) + '</span>' : '') + '</div>';
    if (p.thesis) html += '<p class="small mt4">' + esc(p.thesis) + '</p>';
    if (p.action !== "AVOID") {
      html += '<div class="pick-levels small">' +
        '<span><span class="muted">Stop</span> <strong>' + esc(price(p.stop)) + '</strong></span>' +
        '<span><span class="muted">Target 1</span> <strong>' + esc(price(p.target_1)) + '</strong></span>' +
        '<span><span class="muted">Target 2</span> <strong>' + esc(price(p.target_2)) + '</strong></span>' +
        '<span><span class="muted">R:R</span> ' + esc(p.rr_gross === null || p.rr_gross === undefined ? "-" : num(p.rr_gross, 2)) + ' gross / ' + esc(p.rr_net === null || p.rr_net === undefined ? "-" : num(p.rr_net, 2)) + ' net of costs</span>' +
        '<span><span class="muted">Downside</span> ' + (p.downside_pct === null || p.downside_pct === undefined ? "-" : esc(num(p.downside_pct, 2)) + "% incl. costs (a gap can be worse)") + '</span>' +
        '<span><span class="muted">Holding period</span> ' + esc(p.holding_period || "-") + '</span>' +
        '</div>';
    } else {
      html += '<div class="small mt4 muted">No entry suggested. Review again in about 20 sessions.</div>';
    }
    if (!compact) {
      html += '<div class="small mt6 muted">Model confidence ' + esc(p.confidence === null || p.confidence === undefined ? "-" : num(p.confidence, 1)) + ' out of 100. Confidence is not a chance of profit. Conviction is not a probability of profit.</div>';
    }
    html += '<div class="row mt8 small"><a href="#/pick/' + encodeURIComponent(p.id) + '">Why this pick, risk plan and tracking</a>' + (p.instrument_id ? '<span class="muted">|</span><a href="#/asset/' + encodeURIComponent(p.instrument_id) + '">Chart and AI analysis</a>' : '') + '</div></article>';
    return html;
  }

  function kvList(pairs) {
    let h = '<div class="kv">';
    pairs.forEach((pair) => {
      if (pair[1] === undefined || pair[1] === null || pair[1] === "") return;
      h += '<span class="k">' + esc(pair[0]) + '</span><span class="v">' + pair[1] + '</span>';
    });
    return h + "</div>";
  }

  async function viewPicks(query) {
    const qs0 = new URLSearchParams(query || "");
    const params = {};
    qs0.forEach((v, k) => { params[k] = v; });
    const data = await api("/api/picks?" + new URLSearchParams(params).toString());
    const selKey = String(params.strategy || "").toUpperCase();
    const selCat = (data.categories || []).find((c) => c.key === selKey);
    const run = data.run || {};
    const f = data.filters || {};
    function tabHref(key) {
      const q = new URLSearchParams();
      Object.keys(params).forEach((k) => { if (k !== "strategy" && params[k] !== "" && params[k] !== undefined) q.set(k, params[k]); });
      if (key) q.set("strategy", key);
      const s = q.toString();
      return "#/picks" + (s ? "?" + s : "");
    }
    let html = '<div class="card-head"><h1>AI Stock Picks</h1><div class="row"><button data-action="picksRefresh" data-msg="actionMsg">Refresh picks (scan now)</button><a href="#/pick-performance">Performance tracker</a></div></div><div class="msg" id="actionMsg"></div>';
    if (!run.available) {
      html += '<div class="card"><div class="empty">No pick run is stored yet. Press Refresh picks to scan the Indian stock universe. The app does not invent picks.</div></div>';
      setView(html);
      return;
    }
    html += '<div class="card pick-hero"><div class="card-head"><h2>' + chip(run.market_regime) + ' ' + esc(run.regime_text || "") + '</h2><span class="small muted">Data as of ' + esc(run.data_as_of || "-") + ' | run stored ' + esc(String(run.created_at || "").slice(0, 16).replace("T", " ")) + ' UTC</span></div>' +
      '<div class="small">Universe ' + esc(String(run.analysed)) + ' of ' + esc(String(run.universe)) + ' supported Indian stocks analysed. ' + esc((data.run && data.run.counts && data.run.counts.proposed !== undefined) ? String(data.run.counts.proposed) + " recommendation(s) proposed in this run." : "") + '</div>' +
      '<div class="small mt4">' + esc(data.conviction_note || "") + '</div>' +
      '<div class="small muted mt4">' + esc(data.data_freshness || "EOD_DAILY") + ': ' + esc(data.data_note || "") + ' Tracking is inside this app only and is separate from paper trading and from real trades.</div>';
    if (run.needs_refresh) html += '<div class="warn-note">Stored bars reach ' + esc(run.latest_data_date || "-") + ', which is newer than this pick run. Press Refresh picks to run a new scan.</div>';
    html += "</div>";

    html += '<div class="pill-tabs"><a class="btn ' + (!selKey ? "" : "secondary") + '" href="' + esc(tabHref("")) + '">All current picks (' + esc(String(data.total_current)) + ')</a>';
    (data.categories || []).forEach((c) => {
      html += '<a class="btn ' + (selKey === c.key ? "" : "secondary") + '" href="' + esc(tabHref(c.key)) + '">' + esc(c.title) + (c.available ? " (" + esc(String(c.count)) + ")" : " (not available)") + "</a>";
    });
    html += "</div>";

    if (selCat) {
      html += '<div class="note"><strong>' + esc(selCat.title) + '</strong><br>' + esc(selCat.note || "") + '<br><span class="small">Typical horizon: ' + esc(selCat.horizon_text || "-") + ' | Risk profile: ' + esc(String(selCat.risk_level || "-").replace("_", "-")) + (selCat.available === false ? ' | Status: not available in this release' : '') + '</span></div>';
    }

    html += '<div class="card"><h2>Filters</h2><form data-form="picks" class="form-grid">' +
      '<label class="field">Search <input name="q" value="' + esc(params.q || "") + '" placeholder="symbol, name, sector"></label>' +
      '<label class="field">Recommendation type <select name="strategy"><option value="">All types</option>' + (f.strategies || []).map((s) => '<option value="' + esc(s.key) + '"' + (selKey === s.key ? " selected" : "") + '>' + esc(s.title) + (s.available === false ? " (not available)" : "") + "</option>").join("") + "</select></label>" +
      '<label class="field">Action <select name="action"><option value="">All</option>' + (f.actions || []).map((a) => '<option value="' + esc(a) + '"' + (String(params.action || "").toUpperCase() === a ? " selected" : "") + ">" + esc(a) + "</option>").join("") + "</select></label>" +
      '<label class="field">Investment horizon <select name="horizon"><option value="">Any</option>' + (f.horizons || []).map((h) => '<option value="' + esc(h.key) + '"' + (String(params.horizon || "").toUpperCase() === h.key ? " selected" : "") + ">" + esc(h.title) + "</option>").join("") + "</select></label>" +
      '<label class="field">Risk level <select name="risk"><option value="">Any</option>' + (f.risk_levels || []).map((r) => '<option value="' + esc(r) + '"' + (String(params.risk || "").toUpperCase() === r ? " selected" : "") + ">" + esc(String(r).replace("_", "-")) + "</option>").join("") + "</select></label>" +
      '<label class="field">Sector <select name="sector"><option value="">All</option>' + (f.sectors || []).map((s) => '<option value="' + esc(s) + '"' + (params.sector === s ? " selected" : "") + ">" + esc(s) + "</option>").join("") + "</select></label>" +
      '<label class="field">Market capitalisation <select name="market_cap" disabled><option value="">Not available in this release</option></select></label>' +
      '<label class="field">Minimum confidence <input name="min_confidence" value="' + esc(params.min_confidence || "") + '" placeholder="e.g. 55"></label>' +
      '<label class="field">Minimum conviction <input name="min_conviction" value="' + esc(params.min_conviction || "") + '" placeholder="e.g. 50"></label>' +
      '<label class="field">Minimum price (INR) <input name="min_price" value="' + esc(params.min_price || "") + '" placeholder="e.g. 100"></label>' +
      '<label class="field">Maximum price (INR) <input name="max_price" value="' + esc(params.max_price || "") + '" placeholder="e.g. 5000"></label>' +
      '<button type="submit">Apply filters</button><a class="btn secondary" href="' + esc(selKey ? "#/picks?strategy=" + encodeURIComponent(selKey) : "#/picks") + '">Clear filters</a></form>' +
      '<p class="small muted mt8">' + esc((f.market_cap && f.market_cap.note) || "") + '</p></div>';

    html += '<div class="card"><div class="card-head"><h2>' + esc(String(data.total)) + ' of ' + esc(String(data.total_current)) + ' current picks match</h2><span class="small muted">Most promising first: BUY, then WATCH by conviction</span></div>';
    if (!data.picks.length) {
      html += selCat && selCat.available === false ? '<div class="warn-note">' + esc(selCat.note) + '</div>' : '<div class="warn-note">There are currently no suitable setups that meet the rules and filters here. The app does not force recommendations to fill the screen.</div>';
    } else {
      html += '<div class="pick-grid">' + data.picks.map((p) => pickCard(p, false)).join("") + '</div>';
    }
    html += '<p class="small muted mt10">Every pick shown is the original record stored when it was generated. Later changes are added as new records with links to the old one; old picks are never edited or deleted. See <a href="#/pick-performance">Performance tracker</a>.</p></div>';
    setView(html);
  }

  async function viewPick(id) {
    const p = await api("/api/picks/" + encodeURIComponent(id));
    const o = p.outcome || {};
    const ev = p.evidence || {};
    const ind = p.indicators || {};
    const md = p.model || {};
    const nw = p.news || {};
    let html = '<div class="card-head"><div><a href="#/picks" class="small">&larr; AI Stock Picks</a><div class="asset-title mt4"><h2>' + esc(p.symbol) + '</h2><small class="muted">' + esc(p.name) + '</small>' + chip(p.action) + '</div></div><div class="row"><a class="btn secondary" href="#/asset/' + encodeURIComponent(p.instrument_id || "") + '">Chart and full analysis</a></div></div>';
    html += '<div class="card pick-hero"><div class="row">' + chip(p.action) + '<strong class="fs16">' + esc(p.strategy_title || p.strategy) + '</strong><span class="small muted">' + esc(p.sector || "-") + ' | ' + esc(p.risk_level) + ' risk | trend ' + esc(p.trend || "-") + '</span></div>' +
      '<p class="mt6">' + esc(p.action_text || "") + '</p>' +
      '<div class="grid cols-4 mt10">' +
      '<div class="stat"><div class="k">Price at recommendation</div><div class="v">' + esc(price(p.price_at_pick)) + '</div><div class="s">as of ' + esc(p.data_as_of) + '</div></div>' +
      '<div class="stat"><div class="k">AI conviction (0-100)</div><div class="v">' + esc(num(p.conviction, 1)) + '</div><div class="s">Agreement score, not a probability</div></div>' +
      '<div class="stat"><div class="k">Model confidence (0-100)</div><div class="v">' + esc(num(p.confidence, 1)) + '</div><div class="s">Separate from conviction and from profit chance</div></div>' +
      '<div class="stat"><div class="k">Risk / reward (net of costs)</div><div class="v">' + esc(p.rr_net === null || p.rr_net === undefined ? "-" : num(p.rr_net, 2)) + '</div><div class="s">Gross ' + esc(p.rr_gross === null || p.rr_gross === undefined ? "-" : num(p.rr_gross, 2)) + ' | downside ' + esc(p.downside_pct === null || p.downside_pct === undefined ? "-" : num(p.downside_pct, 2) + "%") + '</div></div>' +
      '</div>' +
      '<div class="small muted mt8">Generated ' + esc(String(p.created_at || "").slice(0, 19).replace("T", " ")) + ' UTC | market regime at pick ' + esc(p.market_regime || "-") + ' | data ' + esc(p.data_freshness || "EOD_DAILY") + ' (end-of-day, delayed, not live quotes)' + (p.change_note ? ' | change note: ' + esc(p.change_note) : '') + '</div></div>';

    html += '<div class="grid cols-2"><div class="stack">';
    html += '<div class="card"><h2>What the AI expects</h2><p>' + esc(p.expectation || "-") + '</p>' + (p.previous_pick_id ? '<p class="small">Replaces an older pick: <a href="#/pick/' + encodeURIComponent(p.previous_pick_id) + '">open previous record</a>. The old record stays unchanged.</p>' : '') + (p.superseded_by ? '<div class="warn-note">This pick was replaced by a newer record: <a href="#/pick/' + encodeURIComponent(p.superseded_by) + '">open the newer pick</a>. This page still shows the original recommendation.</div>' : '') + '</div>';
    html += '<div class="card"><h2>Why this stock was selected</h2><p>' + esc(p.why_selected || "-") + '</p><h3 class="mt8">Short thesis</h3><p class="small">' + esc(p.thesis || "") + '</p><h3 class="mt8">Rule checks</h3><ul class="clean small">' + ((ev.reasons || []).length ? ev.reasons.map((r) => '<li>' + esc(String(r).toLowerCase().replace(/_/g, " ")) + '</li>').join("") : '<li>-</li>') + '</ul>' + (p.strategy_note ? '<p class="small muted">' + esc(p.strategy_note) + '</p>' : '') + '</div>';
    html += '<div class="card"><h2>Entry conditions and invalidation</h2><p>' + esc(p.entry_conditions || "-") + '</p><h3 class="mt8">When this recommendation becomes invalid</h3><p>' + esc(p.invalidation || "-") + '</p></div>';
    html += '<div class="card"><h2>What could go wrong</h2><p>' + esc(p.what_could_go_wrong || "-") + '</p><div class="warn-note">A stop-loss is a planned exit level, not a guarantee. Prices can gap below the stop, so the real loss can be larger than the planned downside.</div></div>';
    html += '<div class="card"><h2>Technical trend and indicators</h2><p class="small">' + esc(p.technical_trend || "-") + '</p>' + kvList([
      ["RSI (14)", esc(ind.rsi14 === undefined || ind.rsi14 === null ? "-" : num(ind.rsi14, 1))],
      ["ADX (14)", esc(ind.adx14 === undefined || ind.adx14 === null ? "-" : num(ind.adx14, 1))],
      ["MACD histogram", esc(ind.macd_hist === undefined || ind.macd_hist === null ? "-" : num(ind.macd_hist, 3))],
      ["SMA 20 / 50 / 200", esc(price(ind.sma20)) + " / " + esc(price(ind.sma50)) + " / " + esc(price(ind.sma200))],
      ["ATR", esc(ind.atr === undefined || ind.atr === null ? "-" : num(ind.atr, 2))],
      ["52-week range position", ind.range_pos_52w === undefined || ind.range_pos_52w === null ? "-" : esc(num(Number(ind.range_pos_52w) * 100, 0)) + "%"],
      ["20-day high / low", esc(price(ind.high_20)) + " / " + esc(price(ind.low_20))],
      ["60-day low", esc(price(ind.low_60))],
      ["Volume z-score", esc(ind.volume_z === undefined || ind.volume_z === null ? "-" : num(ind.volume_z, 2))],
      ["Return 1W / 1M / 3M / 1Y", pctSpan(ind.return_1w_pct) + " / " + pctSpan(ind.return_1m_pct) + " / " + pctSpan(ind.return_3m_pct) + " / " + pctSpan(ind.return_1y_pct)],
      ["Relative strength vs NIFTY 50 (20 sessions)", pctSpan(ind.relative_strength_20d_pct)],
      ["Sector move (1 month)", pctSpan(ind.sector_change_1m_pct)],
      ["Dividend yield (trailing 12 months)", p.dividend_yield_pct === null || p.dividend_yield_pct === undefined ? "-" : esc(num(p.dividend_yield_pct, 2)) + "%"],
      ["Fundamental quality", esc(p.fundamental_quality || "Not loaded")],
    ]) + '</div>';
    html += '</div><div class="stack">';

    html += '<div class="card"><h2>Risk plan and expected returns</h2>' + kvList([
      ["Suggested entry range", p.entry_low !== null && p.entry_low !== undefined ? esc(price(p.entry_low)) + " - " + esc(price(p.entry_high)) : (p.action === "AVOID" ? "No entry" : "-")],
      ["Stop-loss", esc(price(p.stop))],
      ["First target (T1)", esc(price(p.target_1))],
      ["Second target (T2)", esc(price(p.target_2))],
      ["Risk to stop", p.risk_pct === null || p.risk_pct === undefined ? "-" : esc(num(p.risk_pct, 2)) + "%"],
      ["Potential downside incl. costs", p.downside_pct === null || p.downside_pct === undefined ? "-" : esc(num(p.downside_pct, 2)) + "%"],
      ["Reward:risk gross", p.rr_gross === null || p.rr_gross === undefined ? "-" : esc(num(p.rr_gross, 2))],
      ["Reward:risk net of costs", p.rr_net === null || p.rr_net === undefined ? "-" : esc(num(p.rr_net, 2))],
      ["Round-trip cost estimate", (p.costs && p.costs.round_trip_estimate_pct !== undefined) ? esc(num(p.costs.round_trip_estimate_pct, 2)) + "%" : "-"],
      ["T1 return net of costs", (p.costs && p.costs.target_1_net_pct !== undefined) ? pctSpan(p.costs.target_1_net_pct) : "-"],
      ["T2 return net of costs", (p.costs && p.costs.target_2_net_pct !== undefined) ? pctSpan(p.costs.target_2_net_pct) : "-"],
      ["Expected holding period", esc(p.holding_period || "-")],
      ["Horizon bucket", esc(p.horizon_text || p.horizon_bucket || "-")],
    ]) + '<p class="small muted mt8">' + esc((p.costs && p.costs.note) || "") + '</p></div>';

    html += '<div class="card"><h2>Suggested position size</h2>' + (p.sizing && p.sizing.can_size ? kvList([
      ["Available cash (INR)", esc(num(p.sizing.available_cash, 0))],
      ["Risk per trade", esc(num(p.sizing.risk_per_trade_pct, 2)) + "% of cash"],
      ["Single stock cap", esc(num(p.sizing.single_stock_cap_pct, 2)) + "% of cash"],
      ["Suggested quantity (shares)", esc(String(p.sizing.units !== undefined ? p.sizing.units : "-"))],
      ["Position value", p.sizing.position_value !== undefined ? esc(num(p.sizing.position_value, 0)) : "-"],
      ["Position weight of cash", p.sizing.position_weight_pct !== undefined ? esc(num(p.sizing.position_weight_pct, 1)) + "%" : "-"],
      ["Risk limit for this trade", p.sizing.risk_amount !== undefined ? esc(num(p.sizing.risk_amount, 0)) : "-"],
      ["Planned loss at stop incl. costs", p.sizing.planned_loss_with_costs !== undefined ? esc(num(p.sizing.planned_loss_with_costs, 0)) : "-"],
    ]) + (p.sizing.note ? '<p class="small muted mt6">' + esc(p.sizing.note) + '</p>' : '') : '<p>' + esc((p.sizing && p.sizing.note) || "No position size available.") + '</p>') + '</div>';

    html += '<div class="card"><h2>Portfolio suitability</h2>' + (p.suitability ? '<p>' + (p.suitability.fits_profile ? "This idea fits your stated profile with the notes below." : "This idea does not fit your stated profile well.") + (p.suitability.risk_tolerance ? ' Your risk tolerance: ' + esc(p.suitability.risk_tolerance) + '.' : '') + '</p><ul class="clean small">' + (p.suitability.notes || []).map((n) => '<li>' + esc(n) + '</li>').join("") + '</ul>' : '<p class="muted">Not available.</p>') + (p.portfolio_action ? '<p class="small">Holding action in your portfolio: ' + chip(p.portfolio_action) + '</p>' : '') + '</div>';

    html += '<div class="card"><h2>Evidence from each AI group</h2>' + kvList([
      ["Technical", esc(ev.module_scores && ev.module_scores.technical !== undefined ? num(ev.module_scores.technical, 1) : "-")],
      ["Market context", esc(ev.module_scores && ev.module_scores.market_context !== undefined ? num(ev.module_scores.market_context, 1) : "-")],
      ["News sentiment", esc(ev.module_scores && ev.module_scores.sentiment !== undefined ? num(ev.module_scores.sentiment, 1) : "-")],
      ["Fundamental", "Not loaded"],
      ["Machine learning", esc(ev.module_scores && ev.module_scores.ml !== undefined ? num(ev.module_scores.ml, 1) : "No promoted model")],
      ["Data coverage", ev.coverage === undefined ? "-" : esc(num(Number(ev.coverage) * 100, 0)) + "%"],
      ["Groups missing", esc((ev.missing_groups || []).join(", ") || "none")],
      ["Combined analysis label", chip(ev.analysis_label || p.analysis_label)],
      ["Rule id", esc(p.rule_id || "-")],
    ]) + (ev.analysis_explanation ? '<div class="explain mt8">' + esc(ev.analysis_explanation) + '</div>' : '') + (p.action === "BUY" && (ev.blockers || []).length === 0 ? '<p class="small muted mt6">Every independent BUY check passed. No single indicator or model decides a recommendation.</p>' : '') + '</div>';

    html += '<div class="card"><h2>AI models and forecasts</h2>';
    if ((md.forecasts || []).length) {
      html += table(["Horizon", "Direction", "Expected return", "Up probability (model)", "Calibrated", "Version", "Promoted"], md.forecasts.map((x) => [
        esc(x.horizon_label || String(x.horizon_bars || "-")), chip(x.direction_bias || "-"),
        esc(x.expected_return_pct === null || x.expected_return_pct === undefined ? "-" : pct(x.expected_return_pct)),
        esc(x.up_probability === null || x.up_probability === undefined ? "-" : num(Number(x.up_probability) * 100, 1) + "%"),
        esc(x.calibrated ? "yes" : "no"), esc(x.model_version || "-") + " (" + esc(x.algorithm || "-") + ")", esc(x.promoted ? "yes - in score" : "no - shown only"),
      ]), [2, 3]);
    } else html += '<div class="empty small">No stored model forecasts for this stock.</div>';
    html += '<p class="small muted mt6">' + esc(md.note || "") + ' Kronos deep-learning forecasts are not integrated in this release. Machine learning does not decide a pick alone.</p></div>';

    html += '<div class="card"><h2>Supporting news and sentiment</h2>' + (nw.label ? kvList([
      ["News tone", chip(nw.label)], ["Headline count", esc(String(nw.count === undefined ? "-" : nw.count))],
      ["Keyword score", nw.score === undefined || nw.score === null ? "-" : esc(num(nw.score, 2))],
    ]) + '<p class="small muted">' + esc(nw.note || "") + '</p>' : '<div class="empty small">No stored headlines for this stock. News tone is neutral by default.</div>') + '</div>';

    html += '<div class="card"><h2>Tracking and history</h2>' + kvList([
      ["Current status", chip(o.status || "ACTIVE")], ["Result", esc(o.outcome || "OPEN")],
      ["Data as of", esc(o.data_as_of || "-")], ["Evaluated at", esc(String(o.evaluated_at || "").slice(0, 19).replace("T", " "))],
      ["Entry touched", o.entry_touched === true ? "yes" : (o.entry_touched === false ? "no" : "-")],
      ["Exit date / price", o.exit_date ? esc(o.exit_date) + " at " + esc(price(o.exit_price)) : "-"],
      ["Sessions held", o.bars_held === null || o.bars_held === undefined ? "-" : esc(String(o.bars_held))],
      ["Gross return", o.return_pct === null || o.return_pct === undefined ? "-" : pctSpan(o.return_pct)],
      ["Net return after costs", o.net_return_pct === null || o.net_return_pct === undefined ? "-" : pctSpan(o.net_return_pct)],
      ["R multiple", o.r_multiple === null || o.r_multiple === undefined ? "-" : esc(num(o.r_multiple, 2))],
      ["MFE / MAE", (o.mfe_pct === null || o.mfe_pct === undefined ? "-" : pct(o.mfe_pct)) + " / " + (o.mae_pct === null || o.mae_pct === undefined ? "-" : pct(o.mae_pct))],
      ["Latest price", o.current_price ? esc(price(o.current_price)) + " (" + pct(o.current_return_pct) + ")" : "-"],
    ]) + (o.note ? '<p class="small muted">' + esc(o.note) + '</p>' : '');
    if ((p.outcome_history || []).length > 1) {
      html += '<h3 class="mt10">Outcome history (all evaluations, newest first)</h3>' + table(["Evaluated", "Data as of", "Status", "Result", "Exit", "Bars", "Gross", "Net", "MFE", "MAE"], p.outcome_history.slice().reverse().map((x) => [
        esc(String(x.evaluated_at || "").slice(0, 16).replace("T", " ")), esc(x.data_as_of || "-"), chip(x.status || "-"), esc(x.outcome || "-"),
        x.exit_price ? esc(x.exit_price) + " on " + esc(x.exit_date || "-") : "-", esc(x.bars_held === null || x.bars_held === undefined ? "-" : String(x.bars_held)),
        esc(x.return_pct === null || x.return_pct === undefined ? "-" : pct(x.return_pct)), esc(x.net_return_pct === null || x.net_return_pct === undefined ? "-" : pct(x.net_return_pct)),
        esc(x.mfe_pct === null || x.mfe_pct === undefined ? "-" : pct(x.mfe_pct)), esc(x.mae_pct === null || x.mae_pct === undefined ? "-" : pct(x.mae_pct)),
      ]), [5, 6, 7, 8, 9]);
    }
    if ((p.history || []).length) {
      html += '<h3 class="mt10">Change history</h3><ul class="clean small">' + p.history.map((x) => '<li>' + esc(String(x.created_at || "").slice(0, 16).replace("T", " ")) + " UTC: " + chip(x.update_type || "NOTE") + " " + esc(x.reason || "") + (x.price ? " (price " + esc(price(x.price)) + ")" : "") + '</li>').join("") + '</ul>';
    }
    html += '<p class="small muted mt8">Records are append-only. A change creates a new pick row linked to the old one; old rows and outcomes are never changed or removed.</p></div>';

    html += '</div></div>';
    setView(html);
  }

  function perfTable(rows, label) {
    return table([label, "Total", "Active", "Successful", "Unsuccessful", "Neutral", "Win rate", "Avg return", "Avg win", "Avg loss", "R:R achieved", "Avg R"],
      (rows || []).map((r) => [
        esc(r.title || r.strategy || r.horizon_bucket || r.market_regime || "-"), esc(String(r.total)), esc(String(r.active)), esc(String(r.successful)), esc(String(r.unsuccessful)), esc(String(r.neutral)),
        esc(r.win_rate_pct === null || r.win_rate_pct === undefined ? "-" : num(r.win_rate_pct, 1) + "%"),
        esc(r.avg_return_pct === null || r.avg_return_pct === undefined ? "-" : pct(r.avg_return_pct)),
        esc(r.avg_win_pct === null || r.avg_win_pct === undefined ? "-" : pct(r.avg_win_pct)),
        esc(r.avg_loss_pct === null || r.avg_loss_pct === undefined ? "-" : pct(r.avg_loss_pct)),
        esc(r.rr_achieved === null || r.rr_achieved === undefined ? "-" : num(r.rr_achieved, 2)),
        esc(r.avg_r_multiple === null || r.avg_r_multiple === undefined ? "-" : num(r.avg_r_multiple, 2)),
      ]), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
  }

  async function viewPickPerformance() {
    const p = await api("/api/picks/performance");
    const t = p.totals || {}, s = p.setups || {}, av = p.avoid_calls || {};
    let html = '<div class="card-head"><h1>Recommendation Performance</h1><a href="#/picks">AI Stock Picks</a></div>';
    html += '<div class="card"><h2>Tracked record</h2><p class="small">Records since ' + esc(String(p.since || "").slice(0, 10) || "-") + ' | latest pick ' + esc(String(p.latest_pick_at || "").slice(0, 16).replace("T", " ")) + ' UTC. The record starts when picks are generated; results appear as stored daily bars arrive. Nothing is deleted or edited.</p>' +
      '<div class="grid cols-4">' +
      '<div class="stat"><div class="k">Total recommendations</div><div class="v">' + esc(String(t.total_recommendations || 0)) + '</div><div class="s">' + esc(String(t.setup_picks || 0)) + ' setups, ' + esc(String(t.avoid_picks || 0)) + ' avoid calls, ' + esc(String(t.holdings_attention_picks || 0)) + ' holding alerts</div></div>' +
      '<div class="stat"><div class="k">Active recommendations</div><div class="v">' + esc(String(t.active_recommendations || 0)) + '</div><div class="s">Tracking in progress</div></div>' +
      '<div class="stat"><div class="k">Successful / unsuccessful setups</div><div class="v">' + esc(String(s.successful || 0)) + ' / ' + esc(String(s.unsuccessful || 0)) + '</div><div class="s">' + esc(String(s.decided || 0)) + ' settled of ' + esc(String(s.total || 0)) + '</div></div>' +
      '<div class="stat"><div class="k">Win rate (settled setups)</div><div class="v">' + esc(s.win_rate_pct === null || s.win_rate_pct === undefined ? "-" : num(s.win_rate_pct, 1) + "%") + '</div><div class="s">Open picks are not counted</div></div>' +
      '<div class="stat"><div class="k">Average return (settled)</div><div class="v">' + esc(s.avg_return_pct === null || s.avg_return_pct === undefined ? "-" : pct(s.avg_return_pct)) + '</div><div class="s">Net of cost estimates</div></div>' +
      '<div class="stat"><div class="k">Average win</div><div class="v">' + esc(s.avg_win_pct === null || s.avg_win_pct === undefined ? "-" : pct(s.avg_win_pct)) + '</div><div class="s">Successful setups</div></div>' +
      '<div class="stat"><div class="k">Average loss</div><div class="v">' + esc(s.avg_loss_pct === null || s.avg_loss_pct === undefined ? "-" : pct(s.avg_loss_pct)) + '</div><div class="s">Unsuccessful setups</div></div>' +
      '<div class="stat"><div class="k">R:R achieved / Avg R</div><div class="v">' + esc(s.rr_achieved === null || s.rr_achieved === undefined ? "-" : num(s.rr_achieved, 2)) + ' / ' + esc(s.avg_r_multiple === null || s.avg_r_multiple === undefined ? "-" : num(s.avg_r_multiple, 2)) + '</div><div class="s">Avg MFE ' + esc(s.avg_mfe_pct === null || s.avg_mfe_pct === undefined ? "-" : pct(s.avg_mfe_pct)) + ' | MAE ' + esc(s.avg_mae_pct === null || s.avg_mae_pct === undefined ? "-" : pct(s.avg_mae_pct)) + '</div></div>' +
      '</div></div>';
    html += '<div class="grid cols-2"><div class="card"><h2>AVOID calls (tracked separately)</h2>' + kvList([
      ["Total avoid calls", esc(String(av.total || 0))], ["Active", esc(String(av.active || 0))], ["Decided", esc(String(av.decided || 0))],
      ["Correct (price fell)", esc(String(av.correct || 0))], ["Correct rate", av.correct_rate_pct === null || av.correct_rate_pct === undefined ? "-" : esc(num(av.correct_rate_pct, 1)) + "%"],
      ["Average net move", av.avg_net_return_pct === null || av.avg_net_return_pct === undefined ? "-" : esc(pct(av.avg_net_return_pct))],
    ]) + '<p class="small muted">' + esc(av.note || "") + '</p></div>' +
      '<div class="card"><h2>Holding alerts</h2><p class="small">' + esc((p.holdings_attention && p.holdings_attention.note) || "") + '</p>' + kvList([["Total", esc(String((p.holdings_attention && p.holdings_attention.total) || 0))], ["Active", esc(String((p.holdings_attention && p.holdings_attention.active) || 0))]]) + '</div></div>';
    html += '<div class="card"><h2>Performance by strategy</h2>' + perfTable(p.by_strategy, "Strategy") + '</div>';
    html += '<div class="card"><h2>Performance by holding period</h2>' + perfTable(p.by_holding_period, "Holding period") + '</div>';
    html += '<div class="card"><h2>Performance by market condition</h2>' + perfTable(p.by_market_condition, "Market regime") + '</div>';
    function callsTable(rows, title) {
      if (!(rows || []).length) return "";
      return '<div class="card"><h2>' + esc(title) + '</h2>' + table(["Pick", "Action", "Strategy", "Status", "Net return", "R multiple", "Settled on"], rows.map((x) => [
        '<a href="#/pick/' + encodeURIComponent(x.id || x.pick_id || "") + '"><strong>' + esc(x.symbol || "-") + '</strong></a>', chip(x.action || "-"), esc(x.strategy_title || x.strategy || "-"), chip(x.status || "-"),
        esc(x.net_return_pct === null || x.net_return_pct === undefined ? "-" : pct(x.net_return_pct)), esc(x.r_multiple === null || x.r_multiple === undefined ? "-" : num(x.r_multiple, 2)), esc(x.exit_date || "-"),
      ]), [4, 5]) + '</div>';
    }
    html += callsTable(p.best_wins, "Best settled picks");
    html += callsTable(p.worst_losses, "Worst settled picks");
    if ((p.warnings || []).length) {
      html += '<div class="card"><h2>How to read these numbers</h2><ul class="clean small">' + p.warnings.map((w) => '<li>' + esc(w) + '</li>').join("") + '</ul>' + (p.paper_only ? '<p class="small muted">All picks are simulated ideas for research. No real order is placed. Paper trading is separate and does not count here.</p>' : '') + '</div>';
    }
    setView(html);
  }

  // ------------------------------------------------------------------ research and discovery views
  function fmtCr(v) { return v === null || v === undefined ? "-" : "Rs " + num(v / 1e7, 0) + " Cr"; }
  function cell(v, digits) { return v === null || v === undefined || v === "" ? "-" : esc(num(v, digits === undefined ? 2 : digits)); }
  function hashWith(base, query, overrides) {
    const qs = new URLSearchParams(query || "");
    Object.keys(overrides || {}).forEach((k) => { if (overrides[k] === "" || overrides[k] === undefined || overrides[k] === null) qs.delete(k); else qs.set(k, overrides[k]); });
    const s = qs.toString();
    return "#/" + base + (s ? "?" + s : "");
  }

  function renderExplain(ex, instrumentId) {
    if (!ex || !ex.data_available) {
      return '<div class="card" id="askAi"><h2>Ask AI about this asset</h2><div class="warn-note">' + esc((ex && ex.note) || "No stored price history, so the AI cannot answer the 10 questions yet.") + "</div></div>";
    }
    let html = '<div class="card" id="askAi"><div class="card-head"><h2>Ask AI: 10 questions answered from this asset\'s data</h2>' + chip(ex.effective_action || "-") + '</div>';
    html += '<p class="small muted">Answer labels: ' + esc(ex.labels_note || "") + "</p>";
    const questions = ex.questions || [];
    const answers = ex.answers || {};
    html += '<div class="row mb10">' + questions.map((q) => '<a class="chip" href="#q-' + esc(q.key) + '">' + esc(q.title) + "</a>").join("") + "</div>";
    questions.forEach((q) => {
      const a = answers[q.key];
      if (!a) return;
      html += '<div class="explain-block" id="q-' + esc(q.key) + '"><h3>' + esc(q.title) + "</h3>";
      [["facts", "Verified facts"], ["interpretation", "Analytical interpretation"], ["forecasts", "Model forecasts"], ["unavailable", "Not available from stored data"]].forEach((sec) => {
        const list = a[sec[0]] || [];
        if (!list.length) return;
        const cls = sec[0] === "unavailable" ? "warn-note" : sec[0] === "interpretation" ? "note" : sec[0] === "forecasts" ? "note" : "";
        html += '<div class="small mt6 ' + cls + '"><strong>' + sec[1] + '</strong><ul class="clean small">' + list.map((t) => "<li>" + esc(t) + "</li>").join("") + "</ul></div>";
      });
      html += "</div>";
    });
    html += '<p class="small muted">Answers are rule-based explanations of stored data. They are not personalised investment advice.</p></div>';
    return html;
  }

  function renderFundamentals(a, instrumentId) {
    const f = a.fundamentals || {};
    let html = '<div class="card" id="fundamentals"><div class="card-head"><h2>Fundamentals, valuation and financial statements</h2>' +
      (a.instrument.asset_class === "STOCK" ? '<button class="small-btn secondary" data-action="refresh-fundamentals" data-id="' + esc(instrumentId) + '" data-msg="fundMsg" data-reload="no">' + (f.available ? "Reload fundamentals" : "Load fundamentals") + "</button>" : "") + '</div><div class="msg" id="fundMsg"></div>';
    if (!f.available) {
      html += '<div class="warn-note">' + esc(f.note || "Fundamentals are not available for this asset.") + "</div>";
      if ((f.missing || []).length) html += '<ul class="clean small muted">' + f.missing.map((m) => "<li>" + esc(m) + "</li>").join("") + "</ul>";
      html += "</div>";
      return html;
    }
    const r = f.ratios || {};
    const flags = f.flags || {};
    html += '<div class="row mb10">' +
      (flags.value ? '<span class="badge">Passes value screen</span>' : "") +
      (flags.high_growth ? '<span class="badge">Passes high-growth screen</span>' : "") +
      (flags.dividend ? '<span class="badge">Pays a dividend</span>' : "") +
      '<span class="badge warn">' + esc(f.source || "Yahoo Finance") + "</span>" +
      '<span class="small muted">Latest reported period: ' + esc(f.latest_period || "-") + " | loaded " + esc(String(f.fetched_at || "").slice(0, 10)) + "</span></div>";
    html += '<h3>Key ratios (calculated from reported statements and last close)</h3><div class="kv">' +
      [["Market capitalisation", fmtCr(r.market_cap)], ["Price (last close)", r.price === null || r.price === undefined ? "-" : price(r.price) + " " + esc(f.currency || "INR")], ["EPS (reported profit / shares)", cell(r.eps)], ["P/E", cell(r.pe)], ["Book value per share", cell(r.book_value)], ["P/B", cell(r.pb)], ["ROE", r.roe_pct === null || r.roe_pct === undefined ? "-" : cell(r.roe_pct) + "%"], ["Debt / equity", cell(r.debt_to_equity)], ["Current ratio", cell(r.current_ratio)], ["EV / EBITDA", cell(r.ev_ebitda)], ["Dividend yield (last 12 months)", r.dividend_yield_pct === null || r.dividend_yield_pct === undefined ? "-" : cell(r.dividend_yield_pct) + "%"], ["Dividend payout of profit", r.dividend_payout_pct === null || r.dividend_payout_pct === undefined ? "-" : cell(r.dividend_payout_pct) + "%"], ["Net income growth YoY", r.net_income_growth_yoy_pct === null || r.net_income_growth_yoy_pct === undefined ? "-" : cell(r.net_income_growth_yoy_pct) + "%"], ["Operating income growth YoY", r.operating_income_growth_yoy_pct === null || r.operating_income_growth_yoy_pct === undefined ? "-" : cell(r.operating_income_growth_yoy_pct) + "%"], ["Net income CAGR 3 years", r.net_income_cagr_3y_pct === null || r.net_income_cagr_3y_pct === undefined ? "-" : cell(r.net_income_cagr_3y_pct) + "%"], ["Shares outstanding", cell(r.shares_outstanding, 0)], ["Net income (latest annual)", fmtCr(r.net_income)], ["Operating income (latest annual)", fmtCr(r.operating_income)], ["EBITDA (latest annual)", fmtCr(r.ebitda)], ["Shareholders equity", fmtCr(r.equity)], ["Total debt", fmtCr(r.total_debt)]]
        .map((p) => '<span class="k">' + esc(p[0]) + '</span><span class="v">' + p[1] + "</span>").join("") + "</div>";
    if (r.pe === null || r.pe === undefined) html += '<p class="small muted">P/E is empty when EPS is negative or zero, or shares are not reported. It is not estimated.</p>';
    const annual = (f.annual || []).slice().reverse();
    html += '<h3 class="mt12">Annual financial statements (reported, currency ' + esc(f.currency || "INR") + ', values in crore)</h3>';
    html += annual.length ? table(["Period end", "Net income", "Operating income", "EBIT", "EBITDA", "Pretax income", "Tax", "Gross profit", "Equity", "Total assets", "Total debt", "Cash", "Operating cash flow", "Free cash flow", "Dividends paid"], annual.map((x) => [
      esc(x.date), fmtCr(x.net_income), fmtCr(x.operating_income), fmtCr(x.ebit), fmtCr(x.ebitda), fmtCr(x.pretax_income), fmtCr(x.tax_provision), fmtCr(x.gross_profit), fmtCr(x.equity), fmtCr(x.total_assets), fmtCr(x.total_debt), fmtCr(x.cash), fmtCr(x.operating_cash_flow), fmtCr(x.free_cash_flow), fmtCr(x.dividends_paid),
    ]), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]) : '<div class="empty">No annual statement rows were returned.</div>';
    const quarterly = (f.quarterly || []).slice().reverse();
    html += '<h3 class="mt12">Quarterly financial statements (reported, values in crore)</h3>';
    html += quarterly.length ? table(["Quarter end", "Net income", "Equity", "Total debt"], quarterly.map((x) => [
      esc(x.date), fmtCr(x.net_income), fmtCr(x.equity), fmtCr(x.total_debt),
    ]), [1, 2, 3]) : '<div class="empty">No quarterly statement rows were returned.</div>';
    if ((f.missing || []).length) html += '<div class="warn-note mt10"><strong>Not available from this source:</strong><ul class="clean small">' + f.missing.map((m) => "<li>" + esc(m) + "</li>").join("") + "</ul></div>";
    html += '<p class="small muted">' + esc(f.method_note || "") + " Ratios are calculated by this app from reported statements and the last close, not taken from a vendor ratio field.</p></div>";
    return html;
  }

  function renderPeersAndActions(a) {
    let html = '<div class="grid cols-2">';
    const peers = a.peers || [];
    const ids = [a.instrument.id].concat(peers.slice(0, 2).map((p) => p.id)).join(",");
    html += '<div class="card" id="peers"><div class="card-head"><h2>Peer comparison in ' + esc(a.instrument.sector || "the same sector") + '</h2>' + (peers.length ? '<a class="small-btn secondary" href="#/compare?ids=' + encodeURIComponent(ids) + '">Compare with peers</a>' : "") + "</div>";
    if (peers.length) {
      html += table(["Peer", "Price", "Day", "1Y", "P/E", "ROE %", "Mkt cap", "AI view"], peers.map((p) => [
        assetLink(p.id, p.symbol, p.name), esc(price(p.price)), pctSpan(p.change_pct), pctSpan(p.return_1y_pct), cell(p.pe), cell(p.roe_pct), fmtCr(p.market_cap), chip(p.label),
      ]), [2, 3, 4, 5, 6]);
    } else html += '<div class="empty">No other stocks in this sector with stored prices.</div>';
    html += '<p class="small muted">Peers are supported stocks in the same NSE industry group, sorted by day move. Ratios are empty where fundamentals are not loaded.</p></div>';

    const actions = a.corporate_actions || [];
    const sh = a.shareholding || {};
    html += '<div class="card"><h2>Corporate actions and shareholding</h2>';
    if (actions.length) {
      html += table(["Type", "Ex-date", "Value per share", "Source"], actions.map((x) => [esc(x.action_type), esc(x.ex_date || "-"), esc(x.value === null || x.value === undefined ? "-" : x.value), esc(x.source || "-")]), [2]);
    } else html += '<div class="empty">No dividend or split records stored for this asset.</div>';
    html += '<h3 class="mt12">Shareholding pattern</h3><div class="warn-note">' + esc(sh.note || "Shareholding pattern data is not available from the connected free sources. No values are estimated.") + "</div></div></div>";
    return html;
  }

  function discoverColumns(viewKey) {
    const cls = (viewKey === "etfs") ? "ETF" : (viewKey === "indices") ? "INDEX" : (viewKey === "crypto") ? "CRYPTO" : "STOCK";
    if (cls !== "STOCK") return ["Asset", "Name", "Price", "Day", "1W", "1M", "3M", "1Y", "RSI", "Trend", "AI view", "Actions"];
    return ["Asset", "Sector", "Price", "Day", "1M", "1Y", "RSI", "Trend", "AI view", "Mkt cap", "P/E", "ROE %", "Div yield", "Actions"];
  }
  function discoverRow(r, viewKey) {
    const cls = (viewKey === "etfs") ? "ETF" : (viewKey === "indices") ? "INDEX" : (viewKey === "crypto") ? "CRYPTO" : "STOCK";
    const cmp = "#/compare?ids=" + encodeURIComponent("ins_nse_" + r.symbol + ",") + "";
    const cmpLink = '<a class="small-btn secondary" href="#/compare?ids=' + encodeURIComponent(r.id) + '">Compare</a>';
    const watch = '<button class="small-btn secondary" data-action="wl-toggle" data-id="' + esc(r.id) + '">+ Watch</button>';
    const actions = '<span class="nowrap">' + cmpLink + " " + watch + "</span>";
    if (cls !== "STOCK") {
      return [assetLink(r.id, r.symbol, r.name), esc(r.name), esc(price(r.price)), pctSpan(r.change_pct), pctSpan(r.return_1w_pct), pctSpan(r.return_1m_pct), pctSpan(r.return_3m_pct), pctSpan(r.return_1y_pct), cell(r.rsi14, 1), esc(r.trend || "-"), chip(r.label), actions];
    }
    return [
      assetLink(r.id, r.symbol, r.name) + (r.first_bar_date ? '<div class="small muted">first bar ' + esc(r.first_bar_date) + "</div>" : ""),
      esc(r.sector || "-"), esc(price(r.price)), pctSpan(r.change_pct), pctSpan(r.return_1m_pct), pctSpan(r.return_1y_pct),
      cell(r.rsi14, 1), esc(r.trend || "-"), chip(r.label), fmtCr(r.market_cap), cell(r.pe, 1),
      r.roe_pct === null || r.roe_pct === undefined ? "-" : cell(r.roe_pct, 1) + "%",
      r.dividend_yield_pct === null || r.dividend_yield_pct === undefined ? "-" : cell(r.dividend_yield_pct, 2) + "%",
      actions,
    ];
  }
  const SORT_LABELS = { symbol: "Symbol", name: "Name", price: "Price", change_pct: "Day change", return_1w_pct: "1W return", return_1m_pct: "1M return", return_3m_pct: "3M return", return_1y_pct: "1Y return", rsi14: "RSI", volume_value: "Traded value", volume_z: "Volume z-score", market_cap: "Market cap", pe: "P/E", pb: "P/B", roe_pct: "ROE", dividend_yield_pct: "Dividend yield", net_income_growth_yoy_pct: "Profit growth", score: "AI score" };

  function discoverTable(res, viewKey) {
    if (!res.rows.length) {
      return '<div class="empty">No rows match these filters. ' + (res.view === "value" || res.view === "high_growth" ? "These screens only list stocks with loaded fundamentals. Run scripts/refresh_research_data.py --fundamentals to load more." : "Change the filters or run a data update.") + "</div>";
    }
    return table(discoverColumns(viewKey), res.rows.map((r) => discoverRow(r, viewKey)), viewKey === "etfs" || viewKey === "indices" || viewKey === "crypto" ? [2, 3, 4, 5, 6, 7, 8] : [2, 3, 4, 5, 6, 9, 10, 11, 12]);
  }

  function discoverFiltersForm(res, viewKey, query) {
    const qs = new URLSearchParams(query || "");
    const sectors = (res.filters && res.filters.sectors) || [];
    let html = '<div class="card"><h2>Filter and sort</h2><form data-form="discover" data-view="' + esc(viewKey) + '" class="form-grid">';
    html += '<label class="field grow">Search in results<input name="q" value="' + esc(qs.get("q") || "") + '" placeholder="Symbol, name or sector"></label>';
    if (sectors.length) html += '<label class="field">Sector<select name="sector"><option value="">All sectors</option>' + sectors.map((s) => '<option value="' + esc(s) + '"' + ((qs.get("sector") || "") === s ? " selected" : "") + ">" + esc(s) + "</option>").join("") + "</select></label>";
    html += '<label class="field">Sort by<select name="sort">' + ((res.filters && res.filters.sorts) || []).map((k) => '<option value="' + esc(k) + '"' + ((res.sort || "") === k ? " selected" : "") + ">" + esc(SORT_LABELS[k] || k) + "</option>").join("") + "</select></label>";
    html += '<label class="field">Order<select name="order"><option value="desc"' + (res.order === "desc" ? " selected" : "") + '>High to low</option><option value="asc"' + (res.order === "asc" ? " selected" : "") + '>Low to high</option></select></label>';
    html += '<label class="field">Min price<input name="min_price" value="' + esc(qs.get("min_price") || "") + '" placeholder="Any"></label>';
    html += '<label class="field">Max price<input name="max_price" value="' + esc(qs.get("max_price") || "") + '" placeholder="Any"></label>';
    html += '<label class="field">Rows<select name="limit">' + [50, 100, 200, 500].map((n) => '<option value="' + n + '"' + (Number(res.limit) === n ? " selected" : "") + ">" + n + "</option>").join("") + "</select></label>";
    html += '<button type="submit">Apply</button></form></div>';
    return html;
  }

  function pager(base, query, res) {
    const from = res.total ? res.offset + 1 : 0, to = Math.min(res.offset + res.limit, res.total);
    let html = '<div class="row mt10"><span class="small muted">Showing ' + esc(String(from)) + "-" + esc(String(to)) + " of " + esc(String(res.total)) + " rows. Supported universe: " + esc(String(res.universe_total)) + ".</span>";
    if (res.offset > 0) html += '<a class="small-btn secondary" href="' + esc(hashWith(base, query, { offset: Math.max(0, res.offset - res.limit) })) + '">Previous</a>';
    if (res.offset + res.limit < res.total) html += '<a class="small-btn secondary" href="' + esc(hashWith(base, query, { offset: res.offset + res.limit })) + '">Next</a>';
    return html + "</div>";
  }

  function moversTabs(active) {
    return '<div class="pill-tabs mb10">' + [["gainers", "Top gainers"], ["losers", "Top losers"], ["most_active", "Most active"], ["trending", "Trending"]].map((t) =>
      '<a class="' + (active === t[0] ? "active" : "") + '" href="#/movers?tab=' + t[0] + '">' + t[1] + "</a>").join("") + "</div>";
  }

  async function viewDiscover(viewKey, query) {
    const base = { stocks: "stocks", etfs: "etfs", indices: "indices", crypto: "crypto" }[viewKey] || viewKey;
    const qs = new URLSearchParams(query || "");
    const res = await api("/api/discover?view=" + encodeURIComponent(viewKey) + (query ? "&" + query : ""));
    let html = '<div class="card-head"><h1>' + esc(res.title) + '</h1><span class="small muted">' + esc(res.subtitle) + "</span></div>";
    html += '<div class="note">' + esc((res.notes || []).join(" ")) + " Coverage: " + esc(String(res.universe_total)) + " assets in this group. Prices are stored daily end-of-day bars.</div>";
    if (viewKey === "stocks") {
      const c = res.info || {};
      html += '<p class="small muted">Stock fundamentals loaded: ' + esc(String(c.fundamentals_loaded || 0)) + ". Every stock in this list opens a full asset page with charts, statements, peers and AI answers even if the AI has never picked it.</p>";
    }
    html += discoverFiltersForm(res, viewKey, query);
    html += '<div class="card"><h2>' + esc(res.title) + " (" + esc(String(res.total)) + ")</h2>" + discoverTable(res, viewKey) + pager(base, query, res) + "</div>";
    setView(html);
  }

  async function viewMovers(query) {
    const qs = new URLSearchParams(query || "");
    const params = new URLSearchParams(query || "");
    const tab = ["gainers", "losers", "most_active", "trending"].includes(params.get("tab")) ? params.get("tab") : "gainers";
    params.delete("tab");
    const res = await api("/api/discover?view=" + encodeURIComponent(tab) + (params.toString() ? "&" + params.toString() : ""));
    let html = '<div class="card-head"><h1>Gainers, Losers, Most Active and Trending</h1><span class="small muted">Ranked from stored end-of-day bars, not live intraday data</span></div>';
    html += '<div class="note">' + esc((res.notes || []).join(" ")) + "</div>";
    html += '<div class="card">' + moversTabs(tab) + discoverTable(res, tab) + pager("movers?tab=" + tab, "", res).replace('#/movers?tab=' + tab + "?", "#/movers?tab=" + tab + "&") + "</div>";
    setView(html);
  }

  async function viewMutualFunds(query) {
    const qs = new URLSearchParams(query || "");
    const code = qs.get("code");
    const qsParams = new URLSearchParams(query || "");
    qsParams.delete("code");
    qsParams.delete("offset");
    const q = qs.get("q") || "";
    let html = '<div class="card-head"><h1>Mutual Funds</h1><button class="small-btn secondary" data-action="fundsRefresh" data-msg="fundsMsg">Refresh from AMFI</button></div><div class="msg" id="fundsMsg"></div>';
    if (code) {
      const d = await api("/api/mutual-funds/" + encodeURIComponent(code));
      const f = d.fund;
      html += '<div class="card"><div class="card-head"><h2>' + esc(f.name) + '</h2><a class="small-btn secondary" href="#/funds">Back to fund list</a></div>';
      html += '<div class="kv"><span class="k">Scheme code</span><span class="v">' + esc(f.code) + '</span><span class="k">Fund house (AMC)</span><span class="v">' + esc(f.amc || "-") + '</span><span class="k">Category</span><span class="v">' + esc(f.category || "-") + '</span><span class="k">Plan / option</span><span class="v">' + esc((f.plan || "-") + " / " + (f.option || "-")) + '</span><span class="k">Latest NAV</span><span class="v">' + esc(f.nav === null || f.nav === undefined ? "-" : "Rs " + num(f.nav, 4)) + '</span><span class="k">NAV date</span><span class="v">' + esc(f.nav_date || "-") + '</span><span class="k">ISIN</span><span class="v">' + esc(f.isin || "Not listed") + "</span></div>";
      html += '<div class="warn-note mt10"><strong>What is not available for mutual funds from AMFI NAVAll:</strong><ul class="clean small">' + (d.limitations || []).map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul></div>";
      html += '<p class="small muted">' + esc((d.meta || {}).note || "") + "</p></div>";
      setView(html);
      return;
    }
    const res = await api("/api/mutual-funds?" + qsParams.toString() + (qs.get("offset") ? "&offset=" + encodeURIComponent(qs.get("offset")) : ""));
    const meta = res.meta || {};
    if (!meta.available) {
      html += '<div class="card"><div class="warn-note">' + esc(meta.note || "No mutual fund snapshot stored yet.") + '</div><p class="small">Press "Refresh from AMFI" to download the public AMFI NAVAll file (about 13,000 open-ended schemes).</p></div>';
      setView(html);
      return;
    }
    html += '<div class="note">' + esc(meta.note || "") + " Snapshot: " + esc(String(meta.schemes || res.total)) + " schemes, NAV date " + esc(meta.nav_date || "-") + ", fetched " + esc(String(meta.fetched_at || "").slice(0, 10)) + ".</div>";
    html += '<div class="card"><h2>Search and filter schemes</h2><form data-form="funds" class="form-grid">' +
      '<label class="field grow">Search<input name="q" value="' + esc(q) + '" placeholder="Fund name, AMC, category or scheme code"></label>' +
      '<label class="field">Category<select name="category"><option value="">All categories</option>' + (res.filters.categories || []).map((c) => '<option value="' + esc(c) + '"' + ((qs.get("category") || "") === c ? " selected" : "") + ">" + esc(c) + "</option>").join("") + "</select></label>" +
      '<label class="field">Fund house<select name="amc"><option value="">All fund houses</option>' + (res.filters.amcs || []).map((c) => '<option value="' + esc(c) + '"' + ((qs.get("amc") || "") === c ? " selected" : "") + ">" + esc(c) + "</option>").join("") + "</select></label>" +
      '<label class="field">Plan<select name="plan"><option value="">All plans</option>' + (res.filters.plans || []).map((c) => '<option value="' + esc(c) + '"' + ((qs.get("plan") || "") === c ? " selected" : "") + ">" + esc(c) + "</option>").join("") + "</select></label>" +
      '<button type="submit">Apply</button></form></div>';
    html += '<div class="card"><h2>Schemes (' + esc(String(res.total)) + ")</h2>";
    if (!res.funds.length) html += '<div class="empty">No scheme matches these filters.</div>';
    else html += table(["Scheme", "Fund house", "Category", "Plan / option", "NAV", "NAV date"], res.funds.map((f) => [
      '<a href="#/funds?code=' + encodeURIComponent(f.code) + '"><strong>' + esc(f.name) + "</strong></a>", esc(f.amc || "-"), esc(f.category || "-"), esc((f.plan || "-") + " / " + (f.option || "-")), esc(f.nav === null || f.nav === undefined ? "-" : num(f.nav, 4)), esc(f.nav_date || "-"),
    ]), [4]);
    const from = res.total ? res.offset + 1 : 0, to = Math.min(res.offset + res.limit, res.total);
    html += '<div class="row mt10"><span class="small muted">Showing ' + esc(String(from)) + "-" + esc(String(to)) + " of " + esc(String(res.total)) + " schemes.</span>";
    if (res.offset > 0) html += '<a class="small-btn secondary" href="' + esc(hashWith("funds", query, { offset: Math.max(0, res.offset - res.limit) })) + '">Previous</a>';
    if (res.offset + res.limit < res.total) html += '<a class="small-btn secondary" href="' + esc(hashWith("funds", query, { offset: res.offset + res.limit })) + '">Next</a>';
    html += "</div></div>";
    setView(html);
  }

  async function viewIpos() {
    const [ip, nl] = await Promise.all([api("/api/ipos"), api("/api/discover?view=new_listings&limit=50")]);
    let html = '<div class="card-head"><h1>IPO and New Listings</h1><button class="small-btn secondary" data-action="ipoRefresh" data-msg="ipoMsg">Refresh from NSE</button></div><div class="msg" id="ipoMsg"></div>';
    html += '<div class="note">' + esc(ip.note || "") + "</div>";
    html += '<div class="card"><h2>Current and upcoming IPOs (' + esc(String(ip.issues.length)) + ")</h2>";
    if (!ip.available) html += '<div class="warn-note">' + esc(ip.note || "IPO list not loaded.") + "</div>";
    else if (!ip.issues.length) html += '<div class="empty">NSE lists no current or upcoming IPO at the last refresh.</div>';
    else html += table(["Company", "Symbol", "Status", "Issue price", "Issue size", "Type", "Bidding opens", "Bidding closes"], ip.issues.map((x) => [
      "<strong>" + esc(x.company_name || "-") + "</strong>", esc(x.symbol || "-"), chip(x.status || "-"), esc(x.issue_price || "-"), esc(x.issue_size || "-"), esc(x.issue_type || "-"), esc(x.start_date || x.bid_open || "-"), esc(x.end_date || x.bid_close || "-"),
    ]), []);
    html += '<p class="small muted">Grey-market premium, subscription figures and allotment details are not loaded. Status comes from NSE at refresh time.</p></div>';
    html += '<div class="card"><h2>New listings on this app</h2><p class="small muted">Stocks whose first stored daily price bar is in the last 180 days. This is a proxy for recent listings, not an official IPO calendar.</p>' + discoverTable(nl, "new_listings") + "</div>";
    setView(html);
  }

  async function viewCoverage() {
    const d = await api("/api/providers");
    const c = d.coverage || {};
    const counts = c.instruments_with_prices || {};
    let html = '<div class="card-head"><h1>Data Sources and Coverage</h1><span class="small muted">What this app really stores, and its limits</span></div>';
    html += '<div class="grid cols-4 mb16">' +
      [["Stocks with prices", counts.STOCK || 0], ["ETFs", counts.ETF || 0], ["Indices", counts.INDEX || 0], ["Crypto", counts.CRYPTO || 0], ["Stocks with fundamentals", c.stocks_with_fundamentals || 0], ["Mutual fund schemes", c.mutual_funds || 0], ["Current/upcoming IPOs", c.ipos || 0], ["Stored daily candles", c.candles || 0]].map((x) =>
        '<div class="stat"><div class="k">' + esc(x[0]) + '</div><div class="v">' + esc(String(x[1])) + "</div></div>").join("") + "</div>";
    html += '<div class="note">' + esc(c.note || "") + "</div>";
    html += '<div class="card"><h2>Coverage limits</h2><ul class="clean small">' + (d.coverage_limits || []).map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul></div>";
    html += '<div class="card"><h2>Providers</h2>' + table(["Provider", "Status", "Assets", "Data used", "Access", "Limits", "Verified"], (d.providers || []).map((p) => [
      "<strong>" + esc(p.name) + "</strong>", chip(p.status), esc((p.assets || []).join(", ")), esc((p.data || []).join("; ")), esc(p.access), esc(p.limits), esc(p.verified),
    ]), []) + '<p class="small muted">' + esc(d.note || "") + "</p></div>";
    setView(html);
  }

  async function viewSearchPage(query) {
    const qs = new URLSearchParams(query || "");
    const q = qs.get("q") || "";
    let html = '<div class="card-head"><h1>Search</h1></div>';
    html += '<div class="card"><form data-form="funds" class="row" action="#/search"><input name="q" value="' + esc(q) + '" placeholder="Stock, sector, fund, ETF, crypto or page" class="w360 grow"><button type="submit">Search</button></form>';
    if (!q) { html += '<p class="small muted">Type a name or symbol in the search box above.</p></div>'; setView(html); return; }
    const data = await api("/api/search?q=" + encodeURIComponent(q));
    if (!data.groups.length) html += '<div class="empty">No match for "' + esc(q) + '" in stored data.</div>';
    data.groups.forEach((g) => {
      html += '<h3 class="mt12">' + esc(g.title) + "</h3>" + table(["Result", "Details"], g.items.map((r) => ['<a href="' + esc(r.href) + '"><strong>' + esc(r.label) + "</strong></a>", esc(r.sub || "") + (r.price ? " | " + esc(price(r.price)) : "")]), []);
    });
    html += '<p class="small muted">' + esc(data.note || "") + "</p></div>";
    setView(html);
  }

  async function viewCompareNew(query) {
    const qs = new URLSearchParams(query || "");
    const ids = (qs.get("ids") || "").split(",").map((x) => x.trim()).filter(Boolean).slice(0, 4);
    const m = await api("/api/market/instruments");
    const options = (sel) => '<option value="">None</option>' + m.instruments.map((o) => '<option value="' + esc(o.id) + '"' + (sel === o.id ? " selected" : "") + ">" + esc(o.symbol + " - " + o.name + " (" + o.asset_class + ")") + "</option>").join("");
    let html = '<div class="card-head"><h1>Compare Stocks and Assets</h1><span class="small muted">Select 2 to 4 assets. Compare price, fundamentals, valuation, growth, risk, technicals and AI views.</span></div>';
    html += '<div class="card"><form id="cmpForm" class="form-grid">' +
      [0, 1, 2, 3].map((i) => '<label class="field grow">Asset ' + "ABCD"[i] + ' <select id="cmp' + i + '">' + options(ids[i] || "") + "</select></label>").join("") +
      '<button type="button" id="cmpGo">Compare</button></form><div class="msg" id="cmpMsg"></div></div>';
    const err = qs.get("error");
    if (err) html += '<div class="warn-note">' + esc(err) + "</div>";
    if (ids.length < 2) {
      html += '<div class="card"><div class="empty">Pick at least two assets and press Compare. You can also open any stock page and press "Compare with peers", or use the Compare button in stock lists.</div></div>';
      setView(html);
      attachCompareGo();
      return;
    }
    const d = await api("/api/compare?ids=" + encodeURIComponent(ids.join(",")));
    const assets = d.assets || [];
    if (assets.length < 2) { html += '<div class="card"><div class="warn-note">One or more selected assets were not found.</div></div>'; setView(html); attachCompareGo(); return; }
    const head = ["Metric"].concat(assets.map((a) => assetLink(a.id, a.symbol, a.name)));
    const numCols = assets.map((_, i) => i + 1);
    const row = (label, fn) => [esc(label)].concat(assets.map(fn));
    html += '<div class="card"><div class="note">' + esc(d.note || "") + "</div></div>";
    html += '<div class="card"><h2>Price performance, risk and technical strength</h2>' + table(head, [
      row("Price", (a) => esc(price(a.price)) + (a.as_of ? ' <span class="small muted">' + esc(a.as_of) + "</span>" : "")),
      row("Day change", (a) => pctSpan(a.change_pct)),
      row("1 week", (a) => pctSpan(a.return_1w_pct)), row("1 month", (a) => pctSpan(a.return_1m_pct)), row("3 months", (a) => pctSpan(a.return_3m_pct)),
      row("6 months", (a) => pctSpan(a.return_6m_pct)), row("1 year", (a) => pctSpan(a.return_1y_pct)), row("3 years", (a) => pctSpan(a.return_3y_pct)),
      row("Volatility 1Y (annualised)", (a) => a.volatility_1y_pct === null || a.volatility_1y_pct === undefined ? "-" : esc(num(a.volatility_1y_pct, 1)) + "%"),
      row("Max drawdown 1Y", (a) => a.max_drawdown_1y_pct === null || a.max_drawdown_1y_pct === undefined ? "-" : esc(num(a.max_drawdown_1y_pct, 1)) + "%"),
      row("RSI (14)", (a) => cell((a.technical_detail || {}).rsi14, 1)),
      row("ADX (14)", (a) => cell((a.technical_detail || {}).adx14, 1)),
      row("MACD histogram", (a) => cell((a.technical_detail || {}).macd_hist, 3)),
      row("Trend", (a) => esc(a.trend || "-")),
      row("SMA 20 / 50 / 200", (a) => { const t = a.technical_detail || {}; return esc([cell(t.sma20), cell(t.sma50), cell(t.sma200)].join(" / ")); }),
      row("52-week range position", (a) => { const v = (a.technical_detail || {}).range_pos_52w; return v === null || v === undefined ? "-" : esc(num(v * 100, 0)) + "%"; }),
      row("Technical summary", (a) => { const t = a.technical || {}; return esc(t.summary || t.trend || "-"); }),
    ], numCols) + "</div>";
    html += '<div class="card"><h2>Fundamentals, valuation and profitability</h2>' + table(head, [
      row("Market capitalisation", (a) => fmtCr(a.market_cap)), row("P/E", (a) => cell(a.pe, 1)), row("P/B", (a) => cell(a.pb, 2)), row("EPS", (a) => cell(a.eps, 2)),
      row("ROE", (a) => a.roe_pct === null || a.roe_pct === undefined ? "-" : cell(a.roe_pct, 1) + "%"), row("Debt / equity", (a) => cell(a.debt_to_equity, 2)),
      row("Current ratio", (a) => cell(a.current_ratio, 2)), row("Dividend yield", (a) => a.dividend_yield_pct === null || a.dividend_yield_pct === undefined ? "-" : cell(a.dividend_yield_pct, 2) + "%"),
      row("Net income growth YoY", (a) => a.net_income_growth_yoy_pct === null || a.net_income_growth_yoy_pct === undefined ? "-" : cell(a.net_income_growth_yoy_pct, 1) + "%"),
      row("Operating income growth YoY", (a) => a.operating_income_growth_yoy_pct === null || a.operating_income_growth_yoy_pct === undefined ? "-" : cell(a.operating_income_growth_yoy_pct, 1) + "%"),
      row("Net income CAGR 3Y", (a) => a.net_income_cagr_3y_pct === null || a.net_income_cagr_3y_pct === undefined ? "-" : cell(a.net_income_cagr_3y_pct, 1) + "%"),
      row("Screens passed", (a) => { const f = (a.fundamentals || {}).flags || {}; const t = [f.value ? "value" : "", f.high_growth ? "high growth" : "", f.dividend ? "dividend" : ""].filter(Boolean); return esc(t.join(", ") || "-"); }),
      row("Fundamentals status", (a) => (a.fundamentals || {}).available ? chip("LOADED") : '<span class="small muted">' + esc(((a.fundamentals || {}).missing || ["Not available"])[0]) + "</span>"),
    ], numCols) + "</div>";
    html += '<div class="card"><h2>AI analysis and forecasts</h2>' + table(head, [
      row("AI view", (a) => chip((a.ai_view || {}).label || (a.label || "-"))),
      row("Score (0-100)", (a) => cell((a.ai_view || {}).score, 1)), row("Confidence", (a) => cell((a.ai_view || {}).confidence, 1)),
      row("Rule", (a) => esc((a.ai_view || {}).rule_id || "-")),
      row("Stop / target 1 / target 2", (a) => { const v = a.ai_view || {}; return esc([v.stop, v.target_1, v.target_2].map((x) => x === null || x === undefined ? "-" : price(x)).join(" / ")); }),
      row("Reward : risk", (a) => cell((a.ai_view || {}).rr_primary, 2)),
      row("Why (short)", (a) => esc(((a.ai_view || {}).explanation_text || ((a.ai_view || {}).reasons || []).join("; ") || "-")).slice(0, 260)),
    ], numCols) + "</div>";
    if (assets.some((a) => (a.ai_forecasts || []).length)) {
      html += '<div class="card"><h2>Stored model forecasts</h2>' + table(head, [0, 1, 2].map((i) => row("Forecast " + (i + 1), (a) => {
        const f = (a.ai_forecasts || [])[i];
        if (!f) return "-";
        return esc((f.horizon_label || "") + ": " + (f.direction_bias || "-") + ", expected " + (f.expected_return_pct === null || f.expected_return_pct === undefined ? "-" : pct(f.expected_return_pct)) + (f.promoted && f.calibrated && f.up_probability !== null && f.up_probability !== undefined ? ", up probability " + num(Number(f.up_probability) * 100, 0) + "%" : ", up probability not shown (not calibrated)"));
      })), numCols) + '<p class="small muted">Forecasts are statistical research outputs, not guarantees. Uncalibrated probabilities are not shown.</p></div>';
    }
    if ((d.correlations || []).length) {
      html += '<div class="card"><h2>Return correlation (daily, 1 year)</h2>' + table(["Pair", "Correlation", "Reading"], d.correlations.map((c) => [esc(c.a + " / " + c.b), cell(c.correlation, 2), esc(Math.abs(c.correlation || 0) >= 0.7 ? "Moves closely together" : Math.abs(c.correlation || 0) >= 0.3 ? "Some shared movement" : "Mostly independent")]), [1]) + "</div>";
    }
    setView(html);
    attachCompareGo();
  }
  function attachCompareGo() {
    const go = $("cmpGo");
    if (!go) return;
    go.addEventListener("click", () => {
      const picked = [0, 1, 2, 3].map((i) => { const el = $("cmp" + i); return el ? el.value : ""; }).filter(Boolean).filter((v, i, arr) => arr.indexOf(v) === i);
      if (picked.length < 2) { toast("Select at least two different assets", true); return; }
      location.hash = "#/compare?ids=" + encodeURIComponent(picked.join(","));
    });
  }

  // ------------------------------------------------------------------ router
  async function route() {
    const raw = (location.hash || "#/dashboard").slice(2);
    const qIdx = raw.indexOf("?");
    const pathPart = qIdx >= 0 ? raw.slice(0, qIdx) : raw;
    const query = qIdx >= 0 ? raw.slice(qIdx + 1) : "";
    const parts = pathPart.split("/").filter(Boolean);
    const name = parts[0] || "dashboard";
    const param = parts[1] ? decodeURIComponent(parts[1]) : "";
    renderNav(name === "asset" || name === "compare" ? "" : name);
    const map = {
      dashboard: () => viewDashboard(),
      markets: () => viewMarkets(),
      stocks: () => viewDiscover("stocks", query),
      etfs: () => viewDiscover("etfs", query),
      funds: () => viewMutualFunds(query),
      indices: () => viewDiscover("indices", query),
      crypto: () => viewDiscover("crypto", query),
      movers: () => viewMovers(query),
      dividends: () => viewDiscover("dividends", query),
      "high-growth": () => viewDiscover("high_growth", query),
      value: () => viewDiscover("value", query),
      ipo: () => viewIpos(),
      coverage: () => viewCoverage(),
      search: () => viewSearchPage(query),
      watchlists: () => viewWatchlists(),
      portfolio: () => viewPortfolio(),
      ai: () => viewAI(),
      screener: () => viewScreener(query),
      sectors: () => viewSectors(),
      lab: () => viewLab(),
      news: () => viewNews(),
      paper: () => viewPaper(),
      predictions: () => viewPredictions(),
      models: () => viewModels(),
      settings: () => viewSettings(),
      picks: () => viewPicks(query),
      pick: () => viewPick(param),
      "pick-performance": () => viewPickPerformance(),
      asset: () => viewAsset(param, query),
      compare: () => viewCompareNew(query),
    };
    try {
      if (!map[name]) { setView('<div class="card"><h2>Page not found</h2><a href="#/dashboard">Go to dashboard</a></div>'); return; }
      await map[name]();
      window.scrollTo(0, 0);
    } catch (e) {
      setView('<div class="card"><h2>Could not load this page</h2><p class="error">' + esc(e.message || String(e)) + '</p><p class="small muted">Fix the cause and reload the page, or press below.</p><button class="secondary" data-action="reload">Reload page</button></div>');
    }
  }

  window.addEventListener("hashchange", route);
  if (!storedToken) {
    setView('<div class="card"><h2>Launch token needed</h2><p>Open the address printed by the app. It includes <code>?token=...</code>.</p></div>');
  } else {
    refreshHeader();
    setInterval(refreshHeader, 60000);
    route();
  }
})();
