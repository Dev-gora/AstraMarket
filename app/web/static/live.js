"use strict";

/*
 * AstraMarket Live screen.
 * The live tape, smart-money read (structure, order blocks, VWAP) and replay engine are
 * ported from Market Lab (MIT License, Copyright (c) 2026 Market Lab contributors).
 * See app/live/LICENSE_market-lab.txt. Theme follows the Market Lab light look
 * (soft grey page, white cards, green up, red down); layout and text are AstraMarket's own.
 */
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  function esc(v) { return String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, function (c) { return ESC_MAP[c]; }); }
  function isNum(v) { return v !== null && v !== undefined && v !== "" && !isNaN(Number(v)); }
  function n2(v) { return isNum(v) ? Number(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "–"; }
  function rup(v) { return isNum(v) ? "₹" + Math.round(Number(v)).toLocaleString("en-IN") : "–"; }
  function rup2(v) { return isNum(v) ? "₹" + n2(v) : "–"; }
  function pctTxt(v, d) { if (!isNum(v)) return "–"; var n = Number(v); return (n > 0 ? "+" : "") + n.toFixed(d === undefined ? 2 : d) + "%"; }
  function cls(v) { return !isNum(v) || Number(v) === 0 ? "lv-flat" : (Number(v) > 0 ? "up" : "down"); }
  function pctSpan(v) { return '<span class="' + cls(v) + '">' + esc(pctTxt(v)) + "</span>"; }
  function hhmm(min) { var t = 555 + Math.max(0, Math.min(375, Number(min) || 0)); var h = Math.floor(t / 60), m = t % 60; return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m; }
  function istTime(epoch) {
    try { return new Date(epoch * 1000).toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" }); }
    catch (e) { return ""; }
  }
  function istMinute(epoch) {
    try {
      var p = new Date(epoch * 1000).toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false }).split(":");
      return Number(p[0]) * 60 + Number(p[1]) - 555;
    } catch (e) { return 0; }
  }
  function token() { try { return sessionStorage.getItem("financer_token") || ""; } catch (e) { return ""; } }
  async function api(path, options) {
    var opts = Object.assign({ method: "GET" }, options || {});
    opts.headers = Object.assign({ "X-App-Token": token() }, opts.headers || {});
    if (opts.body) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(opts.body); }
    var resp = await fetch(path, opts);
    var data = null;
    try { data = await resp.json(); } catch (e) { data = null; }
    if (!resp.ok) {
      var err = (data && data.error) || { code: "HTTP_" + resp.status, message: "The request failed." };
      throw new Error(err.message || err.code);
    }
    return data;
  }

  var S = {
    setView: null, mode: "left", timer: null, seq: 0, rpSeq: 0, data: null, replay: null, dates: null,
    chart: { sym: null, data: null, seq: 0, m: null }, filter: "", sourceMsg: "", sourceBusy: false, bound: false
  };
  var CUT_OFF = 330, CLOSE_ALERT = 345;

  // ---------------------------------------------------------------- skeleton
  function skeleton() {
    return '' +
      '<div class="lv" id="lvRoot">' +
        '<div class="lv-top">' +
          '<div class="lv-top-main">' +
            '<div><div class="lv-title">Live market</div><div class="lv-subtitle">F&amp;O stocks, indices and intraday ideas. Paper only: no real orders.</div></div>' +
            '<div class="lv-chips" id="lvChips"><span class="lv-chip">Loading the live feed…</span></div>' +
          '</div>' +
          '<div class="lv-replaybar hidden" id="lvReplayBar">' +
            '<span class="lv-rl">Replay</span>' +
            '<select id="lvRpDate" class="lv-input" aria-label="Session to replay"></select>' +
            '<button class="lv-btn lv-play" id="lvRpPlay" type="button">Play</button>' +
            '<span class="lv-time" id="lvRpTime">09:15</span>' +
            '<input type="range" id="lvRpSlider" class="lv-range" min="5" max="375" step="5" value="5" aria-label="Time of day">' +
            '<select id="lvRpSpeed" class="lv-input" aria-label="Playback speed"><option value="1">1x</option><option value="2" selected>2x</option><option value="4">4x</option><option value="8">8x</option></select>' +
            '<button class="lv-btn" id="lvRpLive" type="button">Back to live</button>' +
          '</div>' +
        '</div>' +
        '<div id="lvAlert"></div>' +
        '<div id="lvNotice"></div>' +
        '<section class="lv-sec">' +
          '<div class="lv-sec-head"><h2>Ideas now</h2><span class="lv-note" id="lvIdeaMeta"></span></div>' +
          '<div id="lvIdeas"></div>' +
        '</section>' +
        '<section class="lv-sec">' +
          '<div class="lv-sec-head"><h2>Most traded now</h2><span class="lv-note">Buying / selling pressure is an estimate from 5-minute volume, not a count of buyers or sellers.</span></div>' +
          '<div class="lv-two" id="lvTraded"></div>' +
        '</section>' +
        '<section class="lv-sec">' +
          '<div class="lv-sec-head"><h2>Sector strength</h2><span class="lv-note" id="lvSectorMeta"></span></div>' +
          '<div class="lv-sectors" id="lvSectors"></div>' +
        '</section>' +
        '<section class="lv-sec">' +
          '<div class="lv-sec-head"><h2>F&amp;O stock board</h2><input id="lvBoardFilter" class="lv-input lv-filter" type="search" autocomplete="off" placeholder="Filter by stock or sector" aria-label="Filter the F&amp;O board"><span class="lv-note" id="lvBoardMeta"></span></div>' +
          '<div class="lv-table-wrap lv-board-wrap" id="lvBoard"></div>' +
        '</section>' +
        '<section class="lv-sec">' +
          '<div class="lv-sec-head"><h2>Idea log</h2><span class="lv-note" id="lvLogMeta"></span></div>' +
          '<div id="lvLog"></div>' +
        '</section>' +
        '<section class="lv-sec" id="lvSourceSec">' +
          '<div class="lv-sec-head"><h2>Live data source</h2><span class="lv-note">Free public feed by default. Add your own Angel One market-data login for live ticks. Keys stay on this computer and are never shown again. No orders can be placed.</span></div>' +
          '<div id="lvSource"><div class="lv-empty">Loading…</div></div>' +
        '</section>' +
        '<div class="lv-modal hidden" id="lvModal" role="dialog" aria-modal="true" aria-labelledby="lvMName">' +
          '<div class="lv-modal-box">' +
            '<div class="lv-mh"><div><h3 id="lvMName"></h3><div class="lv-msub" id="lvMSub"></div><div class="lv-mprice" id="lvMPrice"></div></div><button class="lv-btn" id="lvMClose" type="button">Close</button></div>' +
            '<div class="lv-chart-wrap"><canvas id="lvChart" aria-label="5-minute candles with order blocks, VWAP and entry, target and stop lines"></canvas></div>' +
            '<div class="lv-legend" id="lvLegend"></div>' +
            '<div class="lv-mstats" id="lvMStats"></div>' +
          '</div>' +
        '</div>' +
      '</div>';
  }

  function bindStatic() {
    var root = $("lvRoot");
    if (!root) return;
    $("lvRpPlay").addEventListener("click", togglePlay);
    $("lvRpLive").addEventListener("click", backToLive);
    $("lvRpSlider").addEventListener("input", function (e) { if (S.replay) $("lvRpTime").textContent = hhmm(e.target.value); });
    $("lvRpSlider").addEventListener("change", function (e) {
      if (!S.replay) return;
      S.replay.playing = false; setPlayLabel();
      rpFrame(Number(e.target.value));
    });
    $("lvRpDate").addEventListener("change", function (e) {
      if (!S.replay) return;
      S.replay.date = e.target.value; S.replay.playing = false; setPlayLabel();
      rpFrame(5);
    });
    $("lvBoardFilter").addEventListener("input", function (e) { S.filter = e.target.value || ""; if (S.data) renderBoard(S.data); });
    root.addEventListener("click", onClick);
    $("lvModal").addEventListener("click", function (e) { if (e.target && e.target.id === "lvModal") closeChart(); });
    $("lvMClose").addEventListener("click", closeChart);
  }

  async function onClick(e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var chartBtn = t.closest("[data-chart]");
    if (chartBtn) { openChart(chartBtn.getAttribute("data-chart")); return; }
    var act = t.closest("[data-lv-act]");
    if (!act) return;
    var a = act.getAttribute("data-lv-act");
    if (a === "replay") return startReplay();
    if (a === "scroll-source") { var sec = $("lvSourceSec"); if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    if (a === "save-keys") return saveKeys();
    if (a === "use-free") return sourcePost("/api/live/mode", { mode: "free" }, "Free public feed is active.");
    if (a === "forget") return sourcePost("/api/live/forget", {}, "Saved keys were deleted from this computer.");
  }

  // ---------------------------------------------------------------- lifecycle
  function clearTimers() {
    if (S.timer) { clearInterval(S.timer); S.timer = null; }
    S.seq++; S.rpSeq++;
    if (S.replay) S.replay.playing = false;
  }
  function mount(setView) {
    clearTimers();
    S.setView = setView; S.mode = "live"; S.replay = null; S.dates = null; S.filter = ""; S.sourceMsg = "";
    S.chart = { sym: null, data: null, seq: 0, m: null };
    S.seq = 0; S.rpSeq = 0;
    setView(skeleton());
    bindStatic();
    loadSource();
    pollLive();
    S.timer = setInterval(function () { if (S.mode === "live") pollLive(); }, 4000);
  }
  function stop() {
    clearTimers();
    S.mode = "left";
    S.data = null;
    closeChart();
  }
  window.addEventListener("hashchange", function () {
    if ((location.hash || "#/live").indexOf("#/live") !== 0) stop();
  });
  var resizeTimer = null;
  window.addEventListener("resize", function () {
    if (!S.chart.sym || !S.chart.data) return;
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () { if (S.chart.data) drawChart(S.chart.data, S.chart.sym); }, 150);
  });
  window.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && $("lvModal") && !$("lvModal").classList.contains("hidden")) closeChart();
  });

  // ---------------------------------------------------------------- live and replay data
  async function pollLive() {
    if (S.mode !== "live" || !$("lvRoot")) return;
    var seq = ++S.seq;
    try {
      var data = await api("/api/live/snapshot");
      if (seq !== S.seq || S.mode !== "live" || !$("lvRoot")) return;
      S.data = data;
      render(data);
    } catch (e) {
      if (seq === S.seq && $("lvChips")) {
        $("lvChips").innerHTML = '<span class="lv-chip lv-bad">Live data not reachable</span><span class="lv-chip">' + esc(e.message || "Check the app log.") + "</span>";
      }
    }
  }

  async function startReplay() {
    if (S.mode === "replay") return;
    if (!S.dates) {
      try { S.dates = (await api("/api/live/replay/dates")).dates || []; }
      catch (e) { S.dates = []; }
    }
    if (!S.dates.length) {
      $("lvNotice").innerHTML = '<div class="lv-banner lv-banner-warn"><b>No saved sessions to replay yet.</b><span>Replay needs saved 5-minute bars. Run scripts/fetch_replay_bars.py on a trading day evening to save more sessions.</span></div>';
      return;
    }
    clearTimers();
    S.mode = "replay";
    S.replay = { date: S.dates[0], m: 5, playing: false };
    var sel = $("lvRpDate");
    sel.innerHTML = S.dates.map(function (d) { return '<option value="' + esc(d) + '">' + esc(d) + "</option>"; }).join("");
    sel.value = S.replay.date;
    $("lvReplayBar").classList.remove("hidden");
    $("lvNotice").innerHTML = "";
    setPlayLabel();
    await rpFrame(5);
  }

  function backToLive() {
    if (S.mode !== "replay") return;
    clearTimers();
    S.mode = "live"; S.replay = null;
    if ($("lvReplayBar")) $("lvReplayBar").classList.add("hidden");
    S.seq = 0;
    pollLive();
    if (!S.timer) S.timer = setInterval(function () { if (S.mode === "live") pollLive(); }, 4000);
  }

  function setPlayLabel() {
    var b = $("lvRpPlay");
    if (b) b.textContent = S.replay && S.replay.playing ? "Pause" : "Play";
  }

  async function rpFrame(m) {
    if (!S.replay) return;
    var seq = ++S.rpSeq;
    S.replay.m = m;
    if ($("lvRpSlider")) $("lvRpSlider").value = String(m);
    if ($("lvRpTime")) $("lvRpTime").textContent = hhmm(m);
    try {
      var data = await api("/api/live/replay?date=" + encodeURIComponent(S.replay.date) + "&m=" + encodeURIComponent(m));
      if (seq !== S.rpSeq || !S.replay || S.mode !== "replay" || !$("lvRoot")) return;
      S.data = data;
      render(data);
      if (S.chart.sym && !$("lvModal").classList.contains("hidden") && S.chart.m !== m) openChart(S.chart.sym);
    } catch (e) {
      if (seq === S.rpSeq && $("lvChips")) $("lvChips").innerHTML = '<span class="lv-chip lv-bad">Replay failed</span><span class="lv-chip">' + esc(e.message || "") + "</span>";
    }
  }

  async function togglePlay() {
    if (!S.replay) { startReplay(); return; }
    S.replay.playing = !S.replay.playing;
    setPlayLabel();
    if (!S.replay.playing) return;
    if (S.replay.m >= 375) { S.replay.m = 0; }
    var rep = S.replay;
    while (S.replay === rep && rep.playing && S.mode === "replay" && rep.m < 375) {
      var t0 = Date.now();
      var next = Math.min(375, rep.m + 5);
      await rpFrame(next);
      var speed = Number(($("lvRpSpeed") && $("lvRpSpeed").value) || 2);
      var wait = 1500 / speed - (Date.now() - t0);
      if (wait > 0) await new Promise(function (r) { setTimeout(r, wait); });
    }
    if (S.replay === rep) { rep.playing = false; setPlayLabel(); }
  }

  // ---------------------------------------------------------------- render
  function render(data) {
    if (!data || !$("lvRoot")) return;
    renderTop(data);
    renderAlert(data);
    renderNotice(data);
    renderIdeas(data);
    renderTraded(data.most_traded || {});
    renderSectors(data.sectors || []);
    renderBoard(data);
    renderLog(data);
    renderSourceStatus(data.status || {});
    applyWidths($("lvRoot"));
  }

  function renderTop(data) {
    var st = data.status || {}, cl = data.clock || {};
    var mkt = st.market === "open" ? '<span class="lv-dot"></span>Market open' : st.market === "pre-open" ? "Market pre-open" : st.market === "replay" ? "Replay mode" : "Market closed";
    var mktCls = st.market === "open" ? "lv-chip lv-ok" : "lv-chip";
    var lbl = st.label || (data.mode === "replay" ? "REPLAY" : "DELAYED");
    var lblCls = lbl === "LIVE" ? "lv-chip lv-badge lv-live" : lbl === "REPLAY" ? "lv-chip lv-badge lv-replay" : "lv-chip lv-badge lv-delayed";
    var up = st.last_update ? (data.mode === "replay" ? "At " + st.last_update + " IST" : "Updated " + st.last_update + " IST" + (isNum(st.age_s) ? " (" + st.age_s + " s ago)" : "")) : "Waiting for the first update";
    var html = '<span class="' + mktCls + '">' + mkt + "</span>" +
      '<span class="' + lblCls + '">' + esc(lbl) + "</span>" +
      '<button class="lv-chip lv-src" type="button" data-lv-act="scroll-source" title="' + esc(st.detail || "") + '">' + esc(st.source || "Data source") + "</button>" +
      '<span class="lv-chip">' + esc(up) + "</span>" +
      '<span class="lv-chip lv-clock">IST ' + esc(cl.ist || "") + "</span>";
    if (data.mode === "live" && !S.replay) html += '<button class="lv-btn lv-btn-sm" type="button" data-lv-act="replay">Replay a past session</button>';
    $("lvChips").innerHTML = html;
    var srcBtn = $("lvSourceSec");
    if (srcBtn) srcBtn.setAttribute("data-detail", st.detail || "");
  }

  function renderAlert(data) {
    var el = $("lvAlert");
    el.innerHTML = data.alert ? '<div class="lv-banner lv-banner-alert"><b>Square-off time is near.</b><span>' + esc(data.alert) + "</span></div>" : "";
  }

  function renderNotice(data) {
    var ideas = data.ideas || {}, el = $("lvNotice");
    var html = "";
    if (ideas.hidden) {
      html += '<div class="lv-banner lv-banner-warn"><b>New ideas are hidden.</b><span>' + esc(ideas.reason || "The feed is not ready.") + "</span></div>";
    }
    if (ideas.open && ideas.open.length) {
      html += '<div class="lv-banner lv-banner-open"><b>Open ideas: close them before the square-off.</b><div class="lv-openlist">' + ideas.open.map(function (o) {
        return '<div class="lv-openrow"><b>' + esc(o.sym) + '</b> <span class="' + (o.side === "BUY" ? "up" : "down") + '">' + esc(o.side === "BUY" ? "Buy idea" : "Sell idea") + '</span> · entry ' + rup2(o.entry) + " · target " + rup2(o.target) + " · stop " + rup2(o.stop) + ' <button class="lv-btn lv-btn-sm" type="button" data-chart="' + esc(o.sym) + '">Chart</button></div>';
      }).join("") + '</div><span class="lv-small">' + esc(data.clock && data.clock.keep_open_hint ? data.clock.keep_open_hint : "") + "</span></div>";
    }
    el.innerHTML = html;
  }

  function statusInfo(idea) {
    var st = idea.status || "NEW";
    var rr = isNum(idea.result_r) ? " · " + (Number(idea.result_r) > 0 ? "+" : "") + Number(idea.result_r).toFixed(2) + "R (" + rup(idea.result_rs) + ")" : "";
    if (st === "NEW") return { cls: "lv-st-wait", label: "Waiting for trigger" };
    if (st === "OPEN") return { cls: "lv-st-open", label: "Open" };
    if (st === "TARGET_HIT") return { cls: "lv-st-win", label: "Target hit (practice)" + rr };
    if (st === "STOP_HIT") return { cls: "lv-st-loss", label: "Stop hit" + rr };
    if (st === "BELOW_STOP") return { cls: "lv-st-loss", label: "Price is below the stop loss" };
    if (st === "ABOVE_STOP") return { cls: "lv-st-loss", label: "Price is above the stop loss" };
    if (st === "EXPIRED") return { cls: "lv-st-wait", label: "Expired: never triggered" };
    if (st === "CLOSED_AT_CLOSE") return { cls: "lv-st-wait", label: "Closed at session end" + rr };
    return { cls: "lv-st-wait", label: String(st) };
  }

  function fig(k, v, c) { return '<div class="lv-fig"><span>' + esc(k) + '</span><b class="' + (c || "") + '">' + v + "</b></div>"; }

  function ideaCard(idea, rank) {
    var sideBuy = idea.side === "BUY";
    var st = statusInfo(idea);
    var head = sideBuy ? "Buy idea" : "Sell / avoid";
    return '<article class="lv-idea ' + (sideBuy ? "lv-buy" : "lv-sell") + '">' +
      '<div class="lv-idea-top"><span class="lv-rank">#' + rank + '</span><b class="lv-sym">' + esc(idea.sym) + '</b><span class="lv-practice" title="' + esc(idea.side === "BUY" ? "New rule, not yet tested with real trades" : "New rule, not yet tested with real trades") + '">PRACTICE ONLY</span><span class="lv-status ' + st.cls + '">' + esc(st.label) + "</span></div>" +
      '<div class="lv-idea-sub">' + esc(idea.name) + " · " + esc(idea.sector) + " · " + esc(head) + " · LTP " + rup2(idea.ltp) + " " + pctSpan(idea.pct) + "</div>" +
      '<p class="lv-inst">' + esc(idea.instruction) + "</p>" +
      '<div class="lv-figs">' +
        fig("Entry", rup2(idea.entry), "") +
        fig("Target", rup2(idea.target), "up") +
        fig("Stop loss", rup2(idea.stop), "down") +
        fig("Quantity", esc(idea.qty) + " shares", "") +
        fig("Rupees at risk", rup(idea.risk_rs), "risk") +
        fig("Reward:risk after costs", esc(idea.net_rr) + " : 1", "") +
      "</div>" +
      '<ul class="lv-reasons">' + (idea.reasons || []).map(function (r) { return "<li>" + esc(r) + "</li>"; }).join("") + "</ul>" +
      '<div class="lv-idea-foot"><span class="lv-small">Signal quality ' + esc(idea.quality) + "/100 · score " + esc(idea.score) + " · costs about " + rup(idea.cost_rs) + " included in risk</span>" +
      '<button class="lv-btn lv-btn-sm" type="button" data-chart="' + esc(idea.sym) + '">5-min chart</button></div>' +
      "</article>";
  }

  function renderIdeas(data) {
    var ideas = data.ideas || {}, cap = data.capital || {}, el = $("lvIdeas"), meta = $("lvIdeaMeta");
    if (ideas.hidden) {
      el.innerHTML = "";
      meta.textContent = "Hidden: " + (ideas.reason || "");
      return;
    }
    var buys = ideas.buy || [], sells = ideas.sell || [];
    meta.textContent = "Signal quality " + ideas.min_quality + "+ and reward:risk " + ideas.min_net_rr + "+ after costs · " + (ideas.considered || 0) + " stocks checked · risk " + rup(cap.risk_budget) + " per idea (" + cap.risk_pct + "% of " + rup(cap.capital) + ")";
    var empty = function (t) { return '<div class="lv-empty">' + esc(t) + "</div>"; };
    el.innerHTML = '' +
      '<div class="lv-ideas-grid">' +
        '<div class="lv-col"><div class="lv-col-head lv-col-buy"><span>Buy ideas</span><b>' + buys.length + "</b></div>" +
          (buys.length ? buys.map(function (i, k) { return ideaCard(i, k + 1); }).join("") : empty("No buy idea qualifies right now. Nothing passed the quality and reward-to-risk rules.")) + "</div>" +
        '<div class="lv-col"><div class="lv-col-head lv-col-sell"><span>Sell / avoid ideas</span><b>' + sells.length + "</b></div>" +
          (sells.length ? sells.map(function (i, k) { return ideaCard(i, k + 1); }).join("") : empty("No sell or avoid idea qualifies right now. Nothing passed the quality and reward-to-risk rules.")) + "</div>" +
      "</div>" +
      '<div class="lv-footnote">' + esc(ideas.practice_note || "PRACTICE ONLY: this rule is new and has not been tested with real trades.") + " A high quality score is not a chance of profit. No new intraday entries after 2:45 PM. Close open ideas before your broker&#39;s square-off at about 3:15 PM.</div>";
  }

  function pressCell(p) {
    if (!p || !isNum(p.buy)) return '<span class="lv-muted">no volume detail</span>';
    return '<div class="lv-press" title="Estimate: share of today&#39;s volume on rising vs falling 5-minute bars"><div class="lv-press-bar"><i class="b" data-w="' + esc(p.buy) + '"></i><i class="s" data-w="' + esc(p.sell) + '"></i></div><span class="lv-press-t"><b class="up">' + esc(p.buy) + '% buy</b> / <b class="down">' + esc(p.sell) + '% sell</b></span></div>';
  }

  function tradedTable(title, rows, mode) {
    var body = rows && rows.length ? rows.map(function (r, k) {
      var third = mode === "value" ? (isNum(r.value_cr) ? "₹" + Number(r.value_cr).toLocaleString("en-IN") + " cr" : "–") : (isNum(r.vol_ratio) ? Number(r.vol_ratio).toFixed(2) + "× normal" : "–");
      return '<tr class="lv-row" data-chart="' + esc(r.sym) + '"><td>' + (k + 1) + '</td><td><b>' + esc(r.sym) + '</b><span class="lv-cellsub">' + esc(r.sector || "") + '</span></td><td class="lv-num">' + rup2(r.ltp) + '</td><td class="lv-num ' + cls(r.pct) + '">' + esc(pctTxt(r.pct)) + '</td><td class="lv-num">' + esc(third) + "</td><td>" + pressCell(r.press) + "</td></tr>";
    }).join("") : '<tr><td colspan="6" class="lv-muted">No rows yet.</td></tr>';
    return '<div class="lv-card"><div class="lv-cardhead">' + esc(title) + '</div><div class="lv-table-wrap"><table class="lv-table"><thead><tr><th>#</th><th>Stock</th><th class="lv-num">Price</th><th class="lv-num">Change</th><th class="lv-num">' + (mode === "value" ? "Value traded" : "Volume vs normal") + '</th><th>Buying / selling pressure (estimate)</th></tr></thead><tbody>' + body + "</tbody></table></div></div>";
  }

  function renderTraded(mt) {
    $("lvTraded").innerHTML = tradedTable("By value traded", mt.by_value, "value") + tradedTable("By unusual volume", mt.by_volume, "vol");
  }

  function renderSectors(sectors) {
    var el = $("lvSectors");
    if (!sectors.length) { el.innerHTML = '<div class="lv-empty">No sector data yet.</div>'; $("lvSectorMeta").textContent = ""; return; }
    var max = 0.5;
    sectors.forEach(function (s) { max = Math.max(max, Math.abs(Number(s.pct) || 0)); });
    el.innerHTML = sectors.map(function (s) {
      var w = Math.max(4, Math.min(100, Math.abs(Number(s.pct) || 0) / max * 100));
      return '<div class="lv-sector"><span class="lv-sector-name">' + esc(s.name) + '</span><div class="lv-sector-bar"><i class="' + (Number(s.pct) >= 0 ? "b" : "s") + '" data-w="' + w.toFixed(0) + '"></i></div><span class="lv-sector-pct ' + cls(s.pct) + '">' + esc(pctTxt(s.pct)) + '</span><span class="lv-sector-n">' + esc(s.up) + " up · " + esc(s.down) + " down</span></div>";
    }).join("");
    var lead = sectors[0], lag = sectors[sectors.length - 1];
    $("lvSectorMeta").textContent = "Leading: " + lead.name + " " + pctTxt(lead.pct) + " · Lagging: " + lag.name + " " + pctTxt(lag.pct) + " · average move of the stocks in each sector";
  }

  function renderBoard(data) {
    var rows = data.board || [], q = S.filter.trim().toLowerCase();
    var shown = q ? rows.filter(function (r) { return String(r.sym).toLowerCase().indexOf(q) >= 0 || String(r.name || "").toLowerCase().indexOf(q) >= 0 || String(r.sector || "").toLowerCase().indexOf(q) >= 0; }) : rows;
    $("lvBoardMeta").textContent = shown.length + " of " + rows.length + " stocks · sorted by move since the open vs a normal day" + (data.volume_note ? " · " + data.volume_note : "");
    var body = shown.length ? shown.map(function (r) {
      var st = r.struct ? '<span class="' + (r.struct.dir === "bull" ? "up" : "down") + '">' + esc(r.struct.type) + (r.struct.dir === "bull" ? " ▲" : " ▼") + (r.struct.today ? " today" : "") + "</span>" : '<span class="lv-muted">–</span>';
      return '<tr class="lv-row" data-chart="' + esc(r.sym) + '"><td><b>' + esc(r.sym) + '</b><span class="lv-cellsub">' + esc(r.sector || "") + "</span></td><td>" + esc(r.name || "") + '</td><td class="lv-num">' + rup2(r.ltp) + '</td><td class="lv-num ' + cls(r.pct) + '">' + esc(pctTxt(r.pct)) + '</td><td class="lv-num ' + cls(r.from_open) + '">' + esc(pctTxt(r.from_open)) + '</td><td class="lv-num">' + (isNum(r.disp) ? (Number(r.disp) > 0 ? "+" : "") + Number(r.disp).toFixed(2) + "×" : "–") + '</td><td class="lv-num">' + (isNum(r.value_cr) ? "₹" + Number(r.value_cr).toLocaleString("en-IN") + " cr" : "–") + '</td><td class="lv-num">' + (isNum(r.vol_ratio) ? Number(r.vol_ratio).toFixed(2) + "×" : "–") + "</td><td>" + pressCell(r.press) + "</td><td>" + st + "</td></tr>";
    }).join("") : '<tr><td colspan="10" class="lv-muted">No stock matches that filter. Clear the box to see all.</td></tr>';
    $("lvBoard").innerHTML = '<table class="lv-table lv-board-table"><thead><tr><th>Stock</th><th>Name</th><th class="lv-num">LTP</th><th class="lv-num">Change</th><th class="lv-num">From open</th><th class="lv-num">Move vs normal</th><th class="lv-num">Value traded</th><th class="lv-num">Volume vs normal</th><th>Buying / selling pressure (estimate)</th><th>5-min trend</th></tr></thead><tbody>' + body + "</tbody></table>";
  }

  var ST_LABEL = { NEW: "Waiting", OPEN: "Open", TARGET_HIT: "Target hit", STOP_HIT: "Stop hit", EXPIRED: "Expired", CLOSED_AT_CLOSE: "Closed at end" };

  function renderLog(data) {
    var lg = data.log || {}, cap = data.capital || {}, el = $("lvLog"), meta = $("lvLogMeta");
    var capTxt = "Capital " + rup(cap.capital) + " (" + (cap.source === "profile" ? "from your profile" : "from risk settings") + ") · risk per idea " + rup(cap.risk_budget) + " (" + cap.risk_pct + "%) · daily loss limit " + rup(cap.daily_loss_limit) + " (" + cap.daily_loss_limit_pct + "% of capital).";
    if (data.mode === "replay") {
      meta.textContent = capTxt;
      el.innerHTML = '<div class="lv-empty">Replay ideas are not saved to the idea log. Live ideas are logged here with their result.</div>';
      return;
    }
    var s = lg.summary || { shown: 0, open: 0, wins: 0, losses: 0, day_rs: 0 };
    meta.textContent = "Today: " + s.shown + " ideas shown · " + s.open + " open · " + s.wins + " wins · " + s.losses + " losses · paper result " + rup(s.day_rs) + ". " + capTxt;
    var rows = lg.today || [];
    var body = rows.length ? rows.map(function (r) {
      var res = isNum(r.result_r) ? (Number(r.result_r) > 0 ? "+" : "") + Number(r.result_r).toFixed(2) + "R (" + rup(r.result_rs) + ")" : "–";
      return '<tr><td>' + esc(r.time || "") + "</td><td><b>" + esc(r.sym) + '</b></td><td class="' + (r.side === "BUY" ? "up" : "down") + '">' + esc(r.side === "BUY" ? "Buy" : "Sell") + '</td><td class="lv-num">' + rup2(r.entry) + '</td><td class="lv-num">' + rup2(r.stop) + '</td><td class="lv-num">' + rup2(r.target) + '</td><td class="lv-num">' + esc(r.qty) + '</td><td class="lv-num">' + rup(r.risk_rs) + "</td><td>" + esc(ST_LABEL[r.status] || r.status || "") + '</td><td class="lv-num">' + esc(res) + "</td></tr>";
    }).join("") : '<tr><td colspan="10" class="lv-muted">No idea has been logged today yet.</td></tr>';
    el.innerHTML = '<div class="lv-table-wrap"><table class="lv-table"><thead><tr><th>Time</th><th>Stock</th><th>Side</th><th class="lv-num">Entry</th><th class="lv-num">Stop</th><th class="lv-num">Target</th><th class="lv-num">Qty</th><th class="lv-num">Risk</th><th>Status</th><th class="lv-num">Result (paper)</th></tr></thead><tbody>' + body + '</tbody></table></div><div class="lv-footnote">Every idea is logged when it is shown, with its result as paper R (1R = the rupees at risk). Past paper results do not predict future results.</div>';
  }

  // ---------------------------------------------------------------- data source panel
  async function loadSource() {
    try {
      var d = await api("/api/live/source");
      S.source = d;
      renderSourcePanel(d);
    } catch (e) {
      if ($("lvSource")) $("lvSource").innerHTML = '<div class="lv-empty">Could not load the data source settings.</div>';
    }
  }

  function renderSourcePanel(d) {
    var el = $("lvSource"); if (!el) return;
    var src = d.source || {}, b = src.broker || {}, card = (d.brokers || [])[0] || null;
    var stateTxt = S.sourceMsg ? '<div class="lv-msg">' + esc(S.sourceMsg) + "</div>" : "";
    var head = '<div class="lv-card lv-source-now"><div class="lv-cardhead">Now in use</div><div class="lv-src-row"><span class="' + (src.label === "LIVE" ? "lv-badge lv-live" : "lv-badge lv-delayed") + '">' + esc(src.label || "DELAYED") + "</span><b>" + esc(src.name || "") + '</b></div><p class="lv-small">' + esc(src.detail || "") + "</p>";
    if (b.mode && b.mode !== "free") {
      head += '<p class="lv-small">Angel One state: <b>' + esc(b.state || "") + "</b>" + (b.error ? ' · <span class="down">' + esc(b.error) + "</span>" : "") + " · keys saved on this computer: " + (b.has_keys ? "yes" : "no") + "</p>";
    }
    if (d.feed) {
      head += '<p class="lv-small">Feed age: ' + (isNum(d.feed.age_s) ? d.feed.age_s + " s" : "not started") + " · stocks loaded: " + esc(d.feed.stocks || 0) + " · " + (d.feed.running ? "feed thread running" : "feed thread not running") + "</p>";
    }
    head += "</div>";
    var form = "";
    if (card) {
      form = '<div class="lv-card"><div class="lv-cardhead">' + esc(card.name) + " market-data login (optional, for live ticks)</div>" +
        '<p class="lv-small">' + esc(card.cost) + " · " + esc(card.speed) + '. Free public data needs no login. Your keys are checked with one real login, then saved in the app data folder on this computer only. They are never shown again and never leave this computer except to ' + esc(card.name) + ".</p>" +
        '<div class="lv-form">' + card.fields.map(function (f) {
          return '<label class="lv-field"><span>' + esc(f.label) + '</span><input class="lv-input" type="' + (f.secret ? "password" : "text") + '" autocomplete="off" spellcheck="false" data-key="' + esc(f.key) + '" placeholder="' + esc(f.hint || "") + '"></label>';
        }).join("") + "</div>" +
        '<div class="lv-form-actions"><button class="lv-btn lv-btn-primary" type="button" data-lv-act="save-keys"' + (S.sourceBusy ? " disabled" : "") + '>Test and save keys</button>' +
        (b.mode && b.mode !== "free" ? '<button class="lv-btn" type="button" data-lv-act="use-free">Use free feed only</button>' : "") +
        (b.has_keys || (b.saved && b.saved.length) ? '<button class="lv-btn lv-btn-danger" type="button" data-lv-act="forget">Forget saved keys</button>' : "") +
        "</div>" +
        '<ol class="lv-steps">' + (card.steps || []).map(function (s) { return "<li>" + esc(s) + "</li>"; }).join("") + "</ol></div>";
    }
    el.innerHTML = stateTxt + head + form;
  }

  function renderSourceStatus(status) { /* keeps the panel calm between refreshes; the panel is loaded separately */ }

  async function saveKeys() {
    var root = $("lvSource"); if (!root || S.sourceBusy) return;
    var body = { broker: "angel" };
    var missing = [];
    Array.prototype.forEach.call(root.querySelectorAll("[data-key]"), function (inp) {
      var v = (inp.value || "").trim();
      body[inp.getAttribute("data-key")] = v;
      if (!v) missing.push(inp);
    });
    if (missing.length) { S.sourceMsg = "Fill in all four boxes. Nothing was saved."; renderSourcePanel(S.source || {}); return; }
    S.sourceBusy = true;
    var inputs = Array.prototype.slice.call(root.querySelectorAll("[data-key]"));
    inputs.forEach(function (i) { i.value = ""; });
    S.sourceMsg = "Checking your keys with one Angel One login…";
    renderSourcePanel(S.source || {});
    try {
      await api("/api/live/keys", { method: "POST", body: body });
      S.sourceMsg = "Keys saved. Angel One live ticks will start in a few seconds.";
    } catch (e) {
      S.sourceMsg = "Not saved: " + (e.message || "Angel One refused the login.") + " Only prices are read: no orders can be placed.";
    }
    S.sourceBusy = false;
    body = null;
    loadSource();
  }

  async function sourcePost(path, payload, okMsg) {
    S.sourceMsg = "Working…";
    renderSourcePanel(S.source || {});
    try {
      await api(path, { method: "POST", body: payload });
      S.sourceMsg = okMsg;
    } catch (e) { S.sourceMsg = e.message || "That did not work."; }
    loadSource();
  }

  // ---------------------------------------------------------------- chart modal
  function findIdea(sym) {
    if (!S.data || !S.data.ideas) return null;
    var all = (S.data.ideas.buy || []).concat(S.data.ideas.sell || []);
    for (var i = 0; i < all.length; i++) if (all[i].sym === sym) return all[i];
    return null;
  }

  function closeChart() {
    var m = $("lvModal");
    if (m) m.classList.add("hidden");
    S.chart = { sym: null, data: null, seq: S.chart.seq + 1, m: null };
  }

  async function openChart(sym) {
    var m = $("lvModal");
    if (!m || !sym) return;
    m.classList.remove("hidden");
    S.chart = { sym: sym, data: null, seq: (S.chart.seq || 0) + 1, m: S.replay ? S.replay.m : null };
    var seq = S.chart.seq;
    $("lvMName").textContent = sym;
    $("lvMSub").textContent = "Loading 5-minute candles…";
    $("lvMPrice").textContent = "";
    $("lvLegend").innerHTML = "";
    $("lvMStats").innerHTML = "";
    var q = "/api/live/chart?sym=" + encodeURIComponent(sym) + "&tf=5m";
    if (S.mode === "replay" && S.replay) q += "&date=" + encodeURIComponent(S.replay.date) + "&m=" + encodeURIComponent(S.replay.m);
    try {
      var d = await api(q);
      if (seq !== S.chart.seq) return;
      if (d.error) { $("lvMSub").textContent = d.error; return; }
      S.chart.data = d;
      drawChart(d, sym);
    } catch (e) {
      if (seq === S.chart.seq) $("lvMSub").textContent = e.message || "Could not load the chart.";
    }
  }

  function drawChart(d, sym) {
    var cv = $("lvChart"); if (!cv) return;
    var wrap = cv.parentElement;
    var W = wrap.clientWidth || 640, H = wrap.clientHeight || 360;
    var dpr = window.devicePixelRatio || 1;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    var x = cv.getContext("2d");
    x.setTransform(dpr, 0, 0, dpr, 0, 0);
    x.clearRect(0, 0, W, H);
    var all = d.candles || [];
    var board = null;
    (S.data && S.data.board || []).forEach(function (r) { if (r.sym === sym) board = r; });
    var idea = findIdea(sym);
    $("lvMName").textContent = sym + (board && board.name ? " · " + board.name : "");
    var rd = d.read || {};
    $("lvMSub").textContent = (board ? (board.sector || "") + " · " : "") + "5-minute candles" + (d.tf ? " (" + d.tf + ")" : "") + (S.mode === "replay" && S.replay ? " · replay " + S.replay.date + " " + hhmm(S.replay.m) : " · live");
    var chg = isNum(d.ltp) && isNum(d.prev) && Number(d.prev) !== 0 ? (Number(d.ltp) / Number(d.prev) - 1) * 100 : null;
    $("lvMPrice").innerHTML = rup2(d.ltp) + " " + (chg === null ? "" : '<span class="' + cls(chg) + '">' + esc(pctTxt(chg)) + "</span>") + (board && isNum(board.pct) ? ' <span class="lv-small">today ' + esc(pctTxt(board.pct)) + "</span>" : "");
    if (!all.length) { $("lvMSub").textContent = "No candles to show."; return; }
    var cs = all.slice(Math.max(0, all.length - 80));
    var n = cs.length;
    var padL = 6, padR = 74, padT = 10, padB = 22, volH = Math.round(H * 0.15);
    var plotW = W - padL - padR, plotH = H - padT - padB - volH;
    var ch = rd.chart || {};
    var obs = (ch.obs || []).filter(function (z) { return z && isNum(z.lo) && isNum(z.hi) && z.hi > z.lo; });
    var vw = (ch.vwap || []).filter(function (p) { return p && isNum(p.value); });
    var lo = Infinity, hi = -Infinity;
    cs.forEach(function (c) { lo = Math.min(lo, c.low); hi = Math.max(hi, c.high); });
    vw.forEach(function (p) { lo = Math.min(lo, p.value); hi = Math.max(hi, p.value); });
    obs.forEach(function (z) { lo = Math.min(lo, z.lo); hi = Math.max(hi, z.hi); });
    if (idea) [idea.entry, idea.target, idea.stop].forEach(function (v) { if (isNum(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
    if (!isFinite(lo) || !isFinite(hi) || hi <= lo) { hi = (lo || 1) + 1; lo = (lo || 1) - 1; }
    var pad = (hi - lo) * 0.06;
    lo -= pad; hi += pad;
    var Y = function (p) { return padT + (hi - p) / (hi - lo) * plotH; };
    var step = plotW / n;
    var X = function (i) { return padL + (i + 0.5) * step; };
    var timeToIdx = function (t) { var idx = 0; for (var k = 0; k < n; k++) { if (cs[k].time <= t) idx = k; else break; } return idx; };
    // background and grid
    x.fillStyle = "#ffffff"; x.fillRect(0, 0, W, H);
    x.font = "11px ui-monospace, Menlo, Consolas, monospace";
    x.lineWidth = 1;
    for (var g = 0; g <= 4; g++) {
      var px = hi - (hi - lo) * g / 4;
      var gy = Math.round(Y(px)) + 0.5;
      x.strokeStyle = "#eef1f5";
      x.beginPath(); x.moveTo(padL, gy); x.lineTo(padL + plotW, gy); x.stroke();
      x.fillStyle = "#6b7385";
      x.fillText(px.toFixed(2), padL + plotW + 6, gy + 4);
    }
    // order blocks
    obs.forEach(function (z) {
      var i0 = Math.max(0, timeToIdx(z.time));
      var x0 = Math.max(padL, X(i0) - step / 2), x1 = padL + plotW;
      var y1 = Y(z.hi), y2 = Y(z.lo);
      var bull = z.dir > 0;
      x.fillStyle = bull ? "rgba(47,158,95,0.13)" : "rgba(214,69,93,0.13)";
      x.strokeStyle = bull ? "#2f9e5f" : "#d6455d";
      x.fillRect(x0, y1, x1 - x0, y2 - y1);
      x.strokeRect(x0 + 0.5, y1 + 0.5, x1 - x0 - 1, y2 - y1 - 1);
      x.fillStyle = bull ? "#1f7a46" : "#b03a4e";
      x.font = "600 10px ui-monospace, Menlo, Consolas, monospace";
      x.fillText("Order block " + z.lo + "–" + z.hi, x0 + 4, Math.max(padT + 9, y1 - 3));
      x.font = "11px ui-monospace, Menlo, Consolas, monospace";
    });
    // volume strip
    var vmax = 0;
    cs.forEach(function (c) { vmax = Math.max(vmax, Number(c.volume) || 0); });
    var volTop = padT + plotH + 4;
    x.strokeStyle = "#e3e7ee";
    x.beginPath(); x.moveTo(padL, Math.round(volTop) + 0.5); x.lineTo(padL + plotW, Math.round(volTop) + 0.5); x.stroke();
    if (vmax > 0) {
      cs.forEach(function (c, i) {
        var v = Number(c.volume) || 0; if (!v) return;
        var h = Math.max(1, v / vmax * volH);
        x.fillStyle = c.close >= c.open ? "rgba(47,158,95,0.55)" : "rgba(214,69,93,0.55)";
        var bw = Math.max(1, step * 0.62);
        x.fillRect(X(i) - bw / 2, volTop + volH - h, bw, h);
      });
    }
    // candles
    var bw2 = Math.max(1.5, Math.min(11, step * 0.62));
    cs.forEach(function (c, i) {
      var up = c.close >= c.open;
      var col = up ? "#2f9e5f" : "#d6455d";
      x.strokeStyle = col; x.fillStyle = col; x.lineWidth = 1;
      var cx = Math.round(X(i)) + 0.5;
      x.beginPath(); x.moveTo(cx, Y(c.high)); x.lineTo(cx, Y(c.low)); x.stroke();
      var y1 = Y(Math.max(c.open, c.close)), y2 = Y(Math.min(c.open, c.close));
      x.fillRect(X(i) - bw2 / 2, y1, bw2, Math.max(1, y2 - y1));
    });
    // VWAP
    if (vw.length > 1) {
      x.strokeStyle = "#b7791f"; x.lineWidth = 1.6;
      x.beginPath();
      var first = true;
      vw.forEach(function (p) {
        if (p.time < cs[0].time) return;
        var px2 = X(timeToIdx(p.time)), py = Y(p.value);
        if (first) { x.moveTo(px2, py); first = false; } else x.lineTo(px2, py);
      });
      x.stroke();
    }
    // time labels
    x.fillStyle = "#6b7385"; x.font = "10px ui-monospace, Menlo, Consolas, monospace";
    var lastLabelX = -100;
    cs.forEach(function (c, i) {
      var m = istMinute(c.time);
      if (m % 60 === 0 || i === 0 || i === n - 1) {
        var lx = X(i) - 14;
        if (lx - lastLabelX > 44 && lx < padL + plotW - 30) { x.fillText(istTime(c.time), lx, H - 6); lastLabelX = lx; }
      }
    });
    // idea lines
    function priceLine(price, color, label, dash) {
      if (!isNum(price)) return;
      var y = Math.round(Y(Number(price))) + 0.5;
      if (y < padT || y > padT + plotH) return;
      x.strokeStyle = color; x.lineWidth = 1.4; x.setLineDash(dash || [6, 4]);
      x.beginPath(); x.moveTo(padL, y); x.lineTo(padL + plotW, y); x.stroke();
      x.setLineDash([]);
      x.font = "700 10px ui-monospace, Menlo, Consolas, monospace";
      var tw = x.measureText(label).width + 8;
      x.fillStyle = color;
      x.fillRect(padL + plotW - tw, Math.max(padT, y - 15), tw, 14);
      x.fillStyle = "#ffffff";
      x.fillText(label, padL + plotW - tw + 4, Math.max(padT + 10, y - 4));
    }
    priceLine(d.ltp, "#141a26", "LTP " + Number(d.ltp).toFixed(2), [2, 3]);
    if (idea) {
      priceLine(idea.entry, "#3b5bdb", (idea.side === "BUY" ? "BUY ABOVE " : "SELL BELOW ") + Number(idea.entry).toFixed(2));
      priceLine(idea.target, "#2f9e5f", "TARGET " + Number(idea.target).toFixed(2));
      priceLine(idea.stop, "#d6455d", "STOP " + Number(idea.stop).toFixed(2));
    }
    // legend and stats
    $("lvLegend").innerHTML = '<span><i class="lv-k lv-k-up"></i>Up candle</span><span><i class="lv-k lv-k-down"></i>Down candle</span><span><i class="lv-k lv-k-ob"></i>Order block</span><span><i class="lv-k lv-k-vwap"></i>VWAP' + (isNum(rd.vwap) ? " " + rup2(rd.vwap) : "") + "</span>" + (idea ? "<span><i class=\"lv-k lv-k-entry\"></i>Entry</span><span><i class=\"lv-k lv-k-target\"></i>Target</span><span><i class=\"lv-k lv-k-stop\"></i>Stop</span>" : "") + "<span>Volume bars at the bottom</span>";
    var st = rd.structure || {}, sLast = st.last, liq = rd.liquidity || {};
    var stat = [];
    stat.push('<div class="lv-stat"><span>5-minute trend</span><b class="' + (sLast ? (sLast.dir === "bull" ? "up" : "down") : "") + '">' + (sLast ? esc(sLast.type + " " + (sLast.dir === "bull" ? "up" : "down") + " at " + sLast.time) : "no break yet") + "</b><span>" + esc(st.breaks_today === undefined ? "" : st.breaks_today + " break(s) today") + "</span></div>");
    stat.push('<div class="lv-stat"><span>VWAP (average price paid today)</span><b>' + (isNum(rd.vwap) ? rup2(rd.vwap) + " · price " + (isNum(d.ltp) && d.ltp >= rd.vwap ? "above" : "below") : "no volume data") + "</b><span>ATR " + (isNum(rd.atr) ? Number(rd.atr).toFixed(2) : "–") + "</span></div>");
    var obTxt = (rd.order_blocks || []).length ? (rd.order_blocks || []).map(function (z) { return (z.dir > 0 ? "Bull " : "Bear ") + z.lo + "–" + z.hi + " (" + Math.abs(z.dist_pct) + "% " + (z.dist_pct < 0 ? "below" : "above") + ", " + (z.tested ? "tested" : (z.status || "not tested yet")) + ")"; }).join(" · ") : "none open";
    stat.push('<div class="lv-stat"><span>Nearest order blocks</span><b>' + esc(obTxt) + "</b></div>");
    stat.push('<div class="lv-stat"><span>Liquidity (previous day high / low)</span><b>' + (isNum(liq.pdh) ? "PDH " + n2(liq.pdh) + " · PDL " + n2(liq.pdl) + " · " + (liq.swept && liq.swept.length ? "swept: " + esc(liq.swept.join(", ")) : "not swept today") : "no daily levels") + "</b></div>");
    if (idea) stat.push('<div class="lv-stat lv-stat-idea"><span>Idea levels for this stock</span><b>' + esc(idea.side === "BUY" ? "Buy above" : "Sell below") + " " + rup2(idea.entry) + " · target " + rup2(idea.target) + " · stop " + rup2(idea.stop) + " · " + esc(idea.qty) + " shares · " + rup(idea.risk_rs) + ' at risk</b><span class="lv-practice">PRACTICE ONLY</span></div>');
    $("lvMStats").innerHTML = stat.join("");
  }

  function applyWidths(root) {
    if (!root) return;
    Array.prototype.forEach.call(root.querySelectorAll("[data-w]"), function (el) {
      var w = parseFloat(el.getAttribute("data-w"));
      el.style.width = (isNaN(w) ? 0 : Math.max(0, Math.min(100, w))) + "%";
    });
  }

  window.AstraLive = { mount: mount, stop: stop };
})();
