// SebSathi web app: four pages (dashboard, advice, market prices, how it works) over one API.
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const urlLang = new URLSearchParams(location.search).get("lang");
  const state = {
    lang: (urlLang in I18N && urlLang) || localStorage.getItem("lang") || "en",
    csv: null, csvName: "", meta: null, last: null, prices: null, track: null, size: null, lastPrice: null,
  };
  let timer = null, seq = 0, pseq = 0;
  const LOCALES = { en: "en-IN", hi: "hi-IN", ur: "ur-IN" };

  // ---------- helpers ----------
  const t = (key, vars = {}) => {
    const s = (I18N[state.lang] && I18N[state.lang][key]) ?? I18N.en[key] ?? key;
    return s.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? vars[k] : `{${k}}`));
  };
  const rs = (n) => "₹" + Math.round(n).toLocaleString("en-IN");
  const signed = (n) => (n >= 0 ? "+" : "−") + "₹" + Math.abs(Math.round(n)).toLocaleString("en-IN");
  const kgFmt = (n) => n.toLocaleString("en-IN", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
  const pct = (f) => (f >= 0 ? "+" : "−") + Math.abs(Math.round(f * 100)) + "%";
  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) k === "class" ? (e.className = v) : e.setAttribute(k, v);
    for (const kid of kids) e.append(kid);
    return e;
  };
  const radio = (name) => document.querySelector(`input[name="${name}"]:checked`).value;
  const setRadio = (name, value) => {
    const r = document.querySelector(`input[name="${name}"][value="${value}"]`);
    if (r) r.checked = true;
  };
  const num = (id, fallback = 0) => { const v = parseFloat($(id).value); return Number.isNaN(v) ? fallback : v; };

  // The last answers from the server are kept on the phone, so the app still shows them with no signal.
  const SAVED_API = "sebsathi.api.v1", SAVED_MAX = 40, API_TIMEOUT_MS = 15000;
  function savedAnswers() {
    try { return JSON.parse(localStorage.getItem(SAVED_API) || "{}"); } catch (_) { return {}; }
  }
  function keepAnswer(key, data) {
    const all = savedAnswers();
    all[key] = { at: Date.now(), data };
    const keys = Object.keys(all).sort((a, b) => all[b].at - all[a].at);
    keys.slice(SAVED_MAX).forEach((k) => delete all[k]);
    try { localStorage.setItem(SAVED_API, JSON.stringify(all)); } catch (_) { /* storage full or private mode */ }
  }
  function showOffline(at) {
    const date = new Date(at).toLocaleString(LOCALES[state.lang], { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
    $("offline").textContent = t("offline_saved", { date });
    $("offline").hidden = false;
  }

  async function api(path, payload) {
    const body = JSON.stringify(payload);
    const key = path + " " + body;
    const keep = !payload.csv; // an uploaded CSV stays private and is never saved
    let r;
    try {
      r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body,
                              signal: AbortSignal.timeout ? AbortSignal.timeout(API_TIMEOUT_MS) : undefined });
    } catch (e) {
      const saved = keep && savedAnswers()[key];
      if (saved) { showOffline(saved.at); return saved.data; }
      throw new Error(t("offline_none"));
    }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) {
      const d = j.detail;
      throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : `HTTP ${r.status}`);
    }
    if (keep) keepAnswer(key, j);
    $("offline").hidden = true;
    return j;
  }

  // ---------- pages ----------
  const VIEWS = ["home", "advice", "prices", "about"];
  function route() {
    const name = (location.hash.replace(/^#\/?/, "") || "home").split("?")[0];
    const view = VIEWS.includes(name) ? name : "home";
    document.querySelectorAll("[data-view]").forEach((s) => (s.hidden = s.dataset.view !== view));
    document.querySelectorAll("[data-nav]").forEach((a) => a.setAttribute("aria-current", a.dataset.nav === view ? "page" : "false"));
    document.title = "SebSathi · " + t("nav_" + view);
    if (view === "prices") loadPrices();
    if (view === "about") loadTrack();
    window.scrollTo(0, 0);
    if (routed) { // not on first load: tell screen readers the page changed
      const h = document.querySelector(`[data-view="${view}"] h2, [data-view="${view}"] h3`);
      if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
    }
    routed = true;
  }
  let routed = false;

  // ---------- language ----------
  function applyLang() {
    document.documentElement.lang = state.lang;
    document.documentElement.dir = I18N[state.lang].dir;
    document.querySelectorAll("[data-t]").forEach((n) => (n.textContent = t(n.dataset.t)));
    stopSpeaking();
    document.querySelectorAll(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang)));
    fillStores();
    storeNote();
    transportLabel();
    if (state.lastPrice) $("source").textContent = t("source_banner", { last: state.lastPrice });
    if (state.csv) $("upload-status").textContent = t("using_upload", { name: state.csvName });
    if (state.last) render(state.last);
    if (state.prices) renderPrices(state.prices);
    if (state.track) renderTrack(state.track);
  }

  // ---------- plain-language answers -> cost numbers ----------
  // PLACEHOLDERS: example figures, not real quotes. Replace with rates collected from stores and growers.
  const STORES = [
    { id: "lassipora", name: "Lassipora, Pulwama", rent: 1.5, handling: 2.0 },
    { id: "sopore", name: "Sopore / Baramulla", rent: 1.4, handling: 2.5 },
    { id: "shopian", name: "Shopian", rent: 1.5, handling: 2.0 },
    { id: "budgam", name: "Srinagar / Budgam", rent: 1.6, handling: 2.0 },
    { id: "other", name: null, rent: 1.5, handling: 2.0 },
  ];
  const HOME = { good: { days: 60, loss: 4 }, ok: { days: 30, loss: 6 }, poor: { days: 14, loss: 10 } };
  const NO_LOAN_RATE = 6;        // % a year: money tied up in fruit still has a cost
  const AGENT_DEFAULT_RATE = 18; // % a year when the grower is not sure
  const TRANSPORT_PER_BOX = { "Delhi (Azadpur)": 120, "Jammu (Narwal)": 70 };  // Rs per box from the orchard
  const TRANSPORT_DEFAULT = 20;

  const setCost = (key, v) => { document.querySelector(`[data-cost="${key}"]`).value = +(+v).toFixed(3); };
  const usualTransport = () => TRANSPORT_PER_BOX[$("market").value] ?? TRANSPORT_DEFAULT;

  function showCustoms() {
    document.querySelectorAll(".custom[data-for]").forEach((c) => {
      c.hidden = radio(c.dataset.for) !== "custom";
    });
    // a sensible starting date when the grower says they need cash by a date: two months after deciding
    if (radio("cash") === "custom" && !$("cash_custom").value && $("date").value) {
      const d = new Date($("date").value); d.setDate(d.getDate() + 60);
      $("cash_custom").value = d.toISOString().slice(0, 10);
    }
  }

  function yearlyRate() {
    const loan = radio("loan");
    if (loan === "none") return NO_LOAN_RATE;
    if (loan === "bank") return radio("bank_rate") === "custom" ? num("bank_rate_custom", 7) : +radio("bank_rate");
    const a = radio("agent_int");
    return a === "no" ? NO_LOAN_RATE : a === "custom" ? num("agent_int_custom", AGENT_DEFAULT_RATE) : AGENT_DEFAULT_RATE;
  }

  function applySimple() {
    const keep = radio("keep"), loan = radio("loan");
    $("store-row").hidden = keep === "home";
    $("home-row").hidden = keep === "store";
    $("bank-box").hidden = loan !== "bank";
    $("agent-box").hidden = loan !== "agent";
    $("owed-row").hidden = loan === "none";
    showCustoms();
    const st = STORES.find((x) => x.id === $("store").value) || STORES[0];
    setCost("store_rent_per_month", st.rent);
    setCost("store_handling", st.handling);
    const h = HOME[radio("home")];
    setCost("max_hold_days", h.days);
    setCost("hold_loss_per_month", h.loss);
    setCost("interest_per_month", yearlyRate() / 12);
    const c = radio("commission");
    setCost("commission", c === "custom" ? num("commission_custom", 7) : +c);
    const box = radio("transport") === "custom" ? num("transport_custom", usualTransport()) : usualTransport();
    setCost("transport_per_kg", box / (num("box_kg", 16) || 16));
    $("risk_pct").value = radio("risk");
    storeNote();
    transportLabel();
    save();
  }

  function storeNote() {
    const kgBox = num("box_kg", 16) || 16;
    const rent = parseFloat(document.querySelector('[data-cost="store_rent_per_month"]').value) || 0;
    const hand = parseFloat(document.querySelector('[data-cost="store_handling"]').value) || 0;
    $("store-note").textContent = t("store_note", { rent: Math.round(rent * kgBox), hand: Math.round(hand * kgBox) });
  }
  function transportLabel() {
    if (!$("market").value) return;
    $("transport-usual").textContent = t("transport_usual", { rs: usualTransport() });
  }
  function fillStores() {
    const keep = $("store").value || STORES[0].id;
    $("store").replaceChildren(...STORES.map((x) => el("option", { value: x.id }, x.name || t("store_other"))));
    $("store").value = keep;
  }

  function costs() {
    const out = {};
    document.querySelectorAll("[data-cost]").forEach((i) => {
      const v = parseFloat(i.value);
      if (!Number.isNaN(v)) out[i.dataset.cost] = "pct" in i.dataset ? v / 100 : v;
    });
    return out;
  }

  function body() {
    const owed = parseFloat($("owed").value);
    return {
      market: $("market").value,
      variety: $("variety").value,
      date: $("date").value || null,
      grade: radio("grade"),
      boxes: Math.max(1, parseInt($("boxes").value, 10) || 1),
      box_kg: Math.max(1, num("box_kg", 16)),
      max_downside: num("risk_pct", 10) / 100,
      keep: radio("keep"),
      shock: $("shock").checked,
      shock_drop: $("shock_drop").value / 100,
      costs: costs(),
      loan_owed: radio("loan") !== "none" && !Number.isNaN(owed) ? owed : null,
      cash_by: radio("cash") === "custom" && $("cash_custom").value ? $("cash_custom").value : null,
      csv: state.csv,
      source: "agmarknet",
    };
  }

  // ---------- remember the grower's answers between visits ----------
  const SAVE_KEY = "sebsathi.setup.v2";
  const SAVED_RADIOS = ["grade", "keep", "home", "loan", "bank_rate", "agent_int", "agent_tied", "commission", "transport", "cash", "risk"];
  const SAVED_INPUTS = ["boxes", "box_kg", "owed", "bank_rate_custom", "agent_int_custom", "commission_custom", "transport_custom", "cash_custom", "store"];
  function save() {
    if (state.restoring) return;
    const s = { market: $("market").value, variety: $("variety").value };
    SAVED_RADIOS.forEach((n) => (s[n] = radio(n)));
    SAVED_INPUTS.forEach((id) => (s[id] = $(id).value));
    try { localStorage.setItem(SAVE_KEY, JSON.stringify(s)); } catch (_) { /* private mode */ }
  }
  function restore() {
    let s;
    try { s = JSON.parse(localStorage.getItem(SAVE_KEY) || "null"); } catch (_) { s = null; }
    if (!s) return null;
    state.restoring = true;
    SAVED_RADIOS.forEach((n) => s[n] != null && setRadio(n, s[n]));
    SAVED_INPUTS.forEach((id) => { if (s[id] != null && s[id] !== "") $(id).value = s[id]; });
    state.restoring = false;
    return s;
  }

  // ---------- market and variety lists ----------
  function fillSelect(sel, values, keep) {
    sel.replaceChildren(...values.map((v) => el("option", { value: v }, v)));
    if (values.includes(keep)) sel.value = keep;
  }
  function pickVariety(prefer) {
    fillSelect($("variety"), Object.keys(state.meta.markets[$("market").value]), prefer);
    seriesDates();
  }
  function seriesDates() {
    const info = state.meta.markets[$("market").value][$("variety").value];
    $("date").min = info.first;
    $("date").max = info.last;
    $("date").value = info.default_date;
    state.size = info.size;
    state.gradeAFrom = info.grade_a_from;
    state.lastPrice = info.last;
    $("source").textContent = t("source_banner", { last: info.last });
    transportLabel();
  }

  async function loadMeta(prefer = {}) {
    const meta = await api("/api/meta", { csv: state.csv });
    state.meta = meta;
    $("demo").hidden = !meta.synthetic;
    $("source").hidden = meta.kind !== "agmarknet";
    const markets = Object.keys(meta.markets);
    fillSelect($("market"), markets, prefer.market || $("market").value || "Sopore (Nowpora)");
    pickVariety(prefer.variety || $("variety").value || "Delicious");
    fillSelect($("p-market"), markets, $("market").value);
    fillSelect($("p-variety"), Object.keys(meta.markets[$("p-market").value]), $("variety").value);
    $("scenarios-bar").hidden = meta.kind !== "agmarknet";
    document.querySelectorAll("[data-cost]").forEach((i) => {
      const v = meta.default_costs[i.dataset.cost];
      if (i.value === "" && v != null) i.value = "pct" in i.dataset ? +(v * 100).toFixed(2) : v;
    });
  }

  // ---------- advice ----------
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(run, 250);
  }

  async function run() {
    const my = ++seq;
    $("loading").hidden = false;
    try {
      const res = await api("/api/advise", body());
      if (my !== seq) return;
      state.last = res;
      $("error").hidden = true;
      render(res);
    } catch (e) {
      if (my !== seq) return;
      $("error").textContent = t("error") + e.message;
      $("error").hidden = false;
      ["verdict", "choices-card", "history-card", "bt-card", "home-verdict"].forEach((id) => ($(id).hidden = true));
    } finally {
      if (my === seq) $("loading").hidden = true;
    }
  }

  function sizeLabel() {
    const size = t("size_" + state.size);
    return state.gradeAFrom ? t("size_then_a", { size, date: state.gradeAFrom }) : size;
  }

  function render(r) {
    stopSpeaking();
    const v = r.verdict, kg = r.kg, sell = r.sell_net, price = r.price_today, boxes = Math.round(kg / r.box_kg);
    const grade = radio("grade");
    const today = t("today_price", { p: kgFmt(price), g: grade, date: r.date })
      + (r.kind === "agmarknet" && state.size ? " · " + sizeLabel() : "");
    const title = t("v_" + v.action, { days: v.days });
    const keepBoxes = Math.round(boxes * v.store_share);
    const split = v.action === "SPLIT"
      ? t("split_detail", { sell: boxes - keepBoxes, keep: keepBoxes, days: v.days, how: t("how_" + v.wait_action) }) : "";
    const breakeven = v.breakeven && v.breakeven_days
      ? t("breakeven", { p: kgFmt(v.breakeven), days: v.breakeven_days, now: kgFmt(price) }) : "";

    // advice page
    const card = $("verdict");
    card.className = "card verdict " + v.action;
    card.hidden = false;
    $("today").textContent = today;
    $("v-title").textContent = title;
    $("v-split").textContent = split;
    $("v-split").hidden = !split;
    $("v-reason").textContent = t("r_" + v.reason);
    const tied = radio("loan") === "agent" && radio("agent_tied") === "yes";
    $("v-warn").hidden = !(tied && (v.wait_action === "STORE"));
    $("v-warn").textContent = t("warn_tied");
    $("v-cap").hidden = r.max_wait_days == null;
    if (r.max_wait_days != null) $("v-cap").textContent = t("cash_cap", { n: r.max_wait_days });

    const tiles = v.action === "SELL"
      ? [[t("sell_today"), sell]]
      : [[t("bad"), v.low], [t("typical"), v.typical], [t("good"), v.high]];
    $("scenarios").replaceChildren(...tiles.map(([k, perKg]) => {
      const diff = (perKg - sell) * kg;
      const kids = [el("div", { class: "k" }, k + " · " + t("whole_lot")), el("div", { class: "v" }, rs(perKg * kg))];
      if (v.action !== "SELL") kids.push(el("div", { class: "d " + (diff >= 0 ? "up" : "down") }, signed(diff) + " " + t("vs_today")));
      kids.push(el("div", { class: "pb" }, rs(perKg * r.box_kg) + " " + t("per_box")));
      return el("div", { class: "scen" }, ...kids);
    }));
    drawRange(v, sell);
    $("v-breakeven").textContent = breakeven;
    $("v-breakeven").hidden = !breakeven;
    const c = costs();
    $("v-costs").textContent = t("costs_used", {
      rate: +(r.interest_used * 1200).toFixed(1), comm: Math.round((c.commission || 0) * 100),
      tr: Math.round((c.transport_per_kg || 0) * r.box_kg),
    });

    const head = el("tr", {}, ...[t("choice"), t("days"), t("bad"), t("typical"), t("good")].map((h) => el("th", {}, h)));
    const rows = r.options.map((o) => {
      const picked = o.action === (v.action === "SPLIT" ? v.wait_action : v.action) && o.days === v.days && v.reason !== "shock_hold";
      return el("tr", picked ? { class: "picked" } : {},
        el("td", {}, t("act_" + o.action)), el("td", {}, String(o.days)),
        ...[o.low, o.typical, o.high].map((p) => el("td", {}, rs(p * kg))));
    });
    $("choices").replaceChildren(el("thead", {}, head), el("tbody", {}, ...rows));
    $("choices-card").hidden = false;
    drawChart($("chart"), r.history, t("history"));
    $("history-card").hidden = r.history.length < 2;

    // dashboard
    $("home-crop").textContent = t("home_crop", { boxes, variety: $("variety").value, market: $("market").value, grade });
    const hv = $("home-verdict");
    hv.className = "card verdict mini " + v.action;
    hv.hidden = false;
    $("home-today").textContent = today;
    $("home-v-title").textContent = title;
    $("home-v-split").textContent = split;
    $("home-v-split").hidden = !split;
    $("home-v-reason").textContent = t("r_" + v.reason);
    $("home-v-money").textContent = v.action === "SELL"
      ? t("home_money_sell", { total: rs(sell * kg) })
      : t("home_money_wait", { total: rs(v.typical * kg), diff: signed((v.typical - sell) * kg), low: rs(v.low * kg), high: rs(v.high * kg) });
    $("home-v-breakeven").textContent = breakeven;
    $("home-v-breakeven").hidden = !breakeven;
    const stop = { en: ".", hi: "।", ur: "۔" }[state.lang]; // a full stop after the title, so the voice pauses
    const news = title + stop + " " + $("home-v-money").textContent;
    if ($("announce").textContent !== news) $("announce").textContent = news;
    state.spoken = [title + stop, split, t("r_" + v.reason), $("v-warn").hidden ? "" : t("warn_tied"),
                    $("home-v-money").textContent].filter(Boolean).join(" ");
    drawChart($("home-chart"), r.history, t("history"));

    // how it works page: this crop's backtest
    drawBacktest(r);
  }

  function drawRange(v, now) {
    const box = $("range");
    if (v.action === "SELL") { box.replaceChildren(); box.hidden = true; return; }
    box.hidden = false;
    const lo = Math.min(v.low, now) * 0.97, hi = Math.max(v.high, now) * 1.03;
    const pos = (x) => ((x - lo) / (hi - lo)) * 100 + "%";
    const side = document.documentElement.dir === "rtl" ? "right" : "left";
    const at = (node, x) => { node.style[side] = pos(x); return node; };
    // labels are centred on their mark, except near an end where they would spill out of the card
    const edge = (node, x) => {
      const f = (x - lo) / (hi - lo), rtl = side === "right";
      node.style.transform = f < 0.15 ? "translateX(0)" : f > 0.85 ? (rtl ? "translateX(100%)" : "translateX(-100%)")
        : (rtl ? "translateX(50%)" : "translateX(-50%)");
      return node;
    };
    const band = el("div", { class: "band" });
    band.style[side] = pos(v.low);
    band.style.width = ((v.high - v.low) / (hi - lo)) * 100 + "%";
    box.replaceChildren(
      el("div", { class: "track" }), band,
      at(el("div", { class: "mark mid", title: t("typical") }), v.typical),
      at(el("div", { class: "mark now", title: t("sell_today") }), now),
      edge(at(el("div", { class: "lbl" }, "₹" + kgFmt(v.low)), v.low), v.low),
      edge(at(el("div", { class: "lbl" }, "₹" + kgFmt(v.high)), v.high), v.high),
      edge(at(el("div", { class: "lbl now-l" }, t("sell_today") + " ₹" + kgFmt(now)), now), now),
    );
  }

  function drawChart(target, hist, label, opts = {}) {
    const W = 640, H = opts.tall ? 280 : 220, P = { l: 40, r: 10, t: 10, b: 24 };
    if (hist.length < 2) return target.replaceChildren();
    const xs = hist.map((h) => new Date(h.date).getTime()), ys = hist.map((h) => h.price);
    const x0 = xs[0], x1 = xs[xs.length - 1], y0 = Math.min(...ys) * 0.95, y1 = Math.max(...ys) * 1.05;
    const X = (x) => P.l + ((x - x0) / (x1 - x0)) * (W - P.l - P.r);
    const Y = (y) => H - P.b - ((y - y0) / (y1 - y0)) * (H - P.t - P.b);
    const NS = "http://www.w3.org/2000/svg";
    const s = (tag, attrs, text) => {
      const n = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
      if (text != null) n.textContent = text;
      return n;
    };
    const h0 = hist[0], h1 = hist[hist.length - 1];
    const described = label + ": " + t("chart_sum", { d0: h0.date, a: kgFmt(h0.price), d1: h1.date, b: kgFmt(h1.price),
                                                       lo: kgFmt(Math.min(...ys)), hi: kgFmt(Math.max(...ys)) });
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": described });
    for (let i = 0; i <= 3; i++) {
      const y = y0 + ((y1 - y0) * i) / 3;
      svg.append(s("line", { class: "ax", x1: P.l, x2: W - P.r, y1: Y(y), y2: Y(y) }));
      svg.append(s("text", { x: 4, y: Y(y) + 4 }, Math.round(y)));
    }
    const first = new Date(x0).getFullYear(), last = new Date(x1).getFullYear();
    const step = Math.max(1, Math.ceil((last - first) / 8));
    for (let yr = first + 1; yr <= last; yr += step) {
      const x = X(new Date(yr, 0, 1).getTime());
      svg.append(s("line", { class: "ax", x1: x, x2: x, y1: P.t, y2: H - P.b }));
      svg.append(s("text", { x: x + 3, y: H - 6 }, yr));
    }
    // break the line where there is a gap of more than ~6 weeks (no trading off-season)
    let seg = [];
    const flush = () => {
      if (seg.length > 1) svg.append(s("polyline", { fill: "none", stroke: "#b3261e", "stroke-width": 2, "stroke-linejoin": "round", points: seg.join(" ") }));
      else if (seg.length === 1) { const [cx, cy] = seg[0].split(","); svg.append(s("circle", { cx, cy, r: 1.5, fill: "#b3261e" })); }
      seg = [];
    };
    hist.forEach((h, i) => {
      if (i && xs[i] - xs[i - 1] > 45 * 864e5) flush();
      seg.push(`${X(xs[i]).toFixed(1)},${Y(h.price).toFixed(1)}`);
    });
    flush();
    svg.append(s("circle", { cx: X(x1), cy: Y(ys[ys.length - 1]), r: 4, fill: "#1b6e3a" }));
    target.replaceChildren(svg);
  }

  function bars(target, items) {
    const max = Math.max(...items.map((i) => i[1]));
    target.replaceChildren(...items.map(([k, val]) => {
      const fill = el("div", { class: "fill" });
      fill.style.width = (val / max) * 100 + "%";
      return el("div", { class: "bar" + (k === "follow" ? " ours" : "") },
        el("span", {}, t(k)), el("div", {}, fill), el("span", { class: "num" }, "₹" + kgFmt(val)));
    }));
  }

  function drawBacktest(r) {
    const bt = r.backtest, avg = bt.average;
    $("bt-card").hidden = false;
    $("bt-title").textContent = t("bt_this", { variety: $("variety").value, market: $("market").value });
    if (!avg) {
      $("bt-bars").replaceChildren();
      $("bt-verdict").textContent = t(r.kind === "agmarknet" ? "bt_none_mandi" : "bt_none");
      $("bt-demo").hidden = true;
      $("bt-table").replaceChildren();
      return;
    }
    bars($("bt-bars"), [["always_sell", avg.always_sell], ["always_store", avg.always_store], ["follow", avg.sebsathi]]);
    $("bt-verdict").textContent = t(avg.beats_both ? "beats" : "not_beats", { n: avg.seasons });
    $("bt-demo").hidden = !r.synthetic;
    const head = el("tr", {}, ...[t("season"), t("advice"), t("always_sell"), t("always_store"), t("follow")].map((h) => el("th", {}, h)));
    const rows = bt.rows.map((x) => {
      const adv = x.advice === "SELL" ? t("act_SELL")
        : x.advice === "SPLIT" ? `${Math.round(x.store_share * 100)}% · ${x.days}d`
        : `${t("act_" + x.advice)} · ${x.days}d`;
      return el("tr", {}, el("td", {}, String(x.season)), el("td", {}, adv),
        ...[x.always_sell, x.always_store, x.sebsathi].map((n) => el("td", {}, kgFmt(n))));
    });
    $("bt-table").replaceChildren(el("thead", {}, head), el("tbody", {}, ...rows));
  }

  // ---------- market prices page ----------
  async function loadPrices() {
    if (!state.meta) return;
    const my = ++pseq;
    try {
      const res = await api("/api/prices", { market: $("p-market").value, variety: $("p-variety").value, csv: state.csv });
      if (my !== pseq) return;
      state.prices = res;
      renderPrices(res);
    } catch (e) {
      $("p-meta").textContent = t("error") + e.message;
    }
  }

  function renderPrices(p) {
    const info = state.meta && state.meta.markets[$("p-market").value]?.[$("p-variety").value];
    $("p-meta").textContent = t("p_meta", { n: p.records.toLocaleString("en-IN"), first: p.first, last: p.last })
      + (info && info.size ? " · " + t("size_" + info.size) : "");
    drawChart($("p-chart"), p.weekly, t("prices_title"), { tall: true });
    const head = el("tr", {}, ...[t("season"), t("col_harvest"), t("col_spring"), t("col_change")].map((h) => el("th", {}, h)));
    const rows = p.seasons.slice().reverse().map((s) => el("tr", {},
      el("td", {}, String(s.season)), el("td", {}, "₹" + kgFmt(s.harvest)),
      el("td", {}, s.spring == null ? "—" : "₹" + kgFmt(s.spring)),
      el("td", { class: s.change == null ? "" : s.change >= 0 ? "up" : "down" }, s.change == null ? "—" : pct(s.change))));
    $("p-seasons").replaceChildren(el("thead", {}, head), el("tbody", {}, ...rows));
    const both = p.seasons.filter((s) => s.change != null);
    if (both.length) {
      const ups = both.filter((s) => s.change > 0).length;
      const avg = both.reduce((a, s) => a + s.change, 0) / both.length;
      $("p-summary").textContent = t("p_summary", { up: ups, n: both.length, avg: pct(avg) });
    } else $("p-summary").textContent = t("p_no_spring");
  }

  // ---------- track record ----------
  async function loadTrack() {
    if (state.track) return renderTrack(state.track);
    try {
      const r = await fetch("track_record.json");
      state.track = await r.json();
      renderTrack(state.track);
    } catch (e) {
      $("track-summary").textContent = t("error") + e.message;
    }
  }
  function renderTrack(tr) {
    const o = tr.overall;
    bars($("track-bars"), [["always_sell", o.always_sell], ["always_store", o.always_store], ["follow", o.sebsathi]]);
    const gain = o.sebsathi / Math.max(o.always_sell, o.always_store) - 1;
    $("track-summary").textContent = t("track_summary", { n: tr.cases, gain: pct(gain), sell: tr.advice.SELL || 0, store: tr.advice.STORE || 0, split: tr.advice.SPLIT || 0 });
    const head = el("tr", {}, ...[t("market"), t("seasons_n"), t("always_sell"), t("always_store"), t("follow")].map((h) => el("th", {}, h)));
    const rows = tr.series.map((s) => el("tr", {}, el("td", {}, `${s.market}, ${s.variety}`), el("td", {}, String(s.seasons)),
      ...[s.always_sell, s.always_store, s.sebsathi].map((n) => el("td", {}, kgFmt(n)))));
    $("track-table").replaceChildren(el("thead", {}, head), el("tbody", {}, ...rows));
  }

  // ---------- events ----------
  window.addEventListener("hashchange", route);
  $("inputs").addEventListener("submit", (e) => e.preventDefault());
  document.querySelectorAll(".lang button").forEach((b) => b.addEventListener("click", () => {
    state.lang = b.dataset.lang;
    localStorage.setItem("lang", state.lang);
    applyLang();
  }));
  $("market").addEventListener("change", () => { pickVariety($("variety").value); applySimple(); schedule(); });
  $("variety").addEventListener("change", () => { seriesDates(); save(); });
  $("p-market").addEventListener("change", () => {
    fillSelect($("p-variety"), Object.keys(state.meta.markets[$("p-market").value]), $("p-variety").value);
    loadPrices();
  });
  $("p-variety").addEventListener("change", loadPrices);
  document.querySelectorAll('#inputs input[type="radio"], #store').forEach((n) => n.addEventListener("change", applySimple));
  ["bank_rate_custom", "agent_int_custom", "commission_custom", "transport_custom", "box_kg", "boxes", "owed", "cash_custom"]
    .forEach((id) => $(id).addEventListener("input", applySimple));
  document.querySelectorAll("[data-cost]").forEach((n) => n.addEventListener("input", storeNote));
  $("shock_drop").addEventListener("input", () => { $("shock_drop_out").textContent = $("shock_drop").value + "%"; });
  $("shock").addEventListener("change", () => { $("shock-drop-row").hidden = !$("shock").checked; });
  $("inputs").addEventListener("input", schedule);
  $("inputs").addEventListener("change", schedule);

  $("csv").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    state.csv = await f.text();
    state.csvName = f.name;
    try {
      $("market").value = ""; $("variety").value = "";
      await loadMeta();
      $("upload-status").textContent = t("using_upload", { name: f.name });
      $("use-demo").hidden = false;
      applySimple();
      schedule();
    } catch (err) {
      state.csv = null;
      $("upload-status").textContent = t("error") + err.message;
    }
  });
  $("use-demo").addEventListener("click", async () => {
    state.csv = null; state.csvName = "";
    $("csv").value = "";
    $("upload-status").textContent = "";
    $("use-demo").hidden = true;
    await loadMeta();
    applySimple();
    schedule();
  });

  // real past cases from the Agmarknet data, one per verdict; each sets a few inputs and re-runs
  const SCENARIOS = {
    store: { market: "Jammu (Narwal)", variety: "Delicious", date: "2025-10-15", shock: false },
    split: { market: "Jammu (Narwal)", variety: "Delicious", date: "2016-10-15", shock: false },
    hold: { market: "Shopian", variety: "Delicious", date: "2025-10-15", shock: false },
    shock: { market: "Sopore (Nowpora)", variety: "Delicious", date: "2025-10-15", shock: true },
    sell: { market: "Sopore (Nowpora)", variety: "Delicious", date: "2025-10-15", shock: false },
  };
  const SCN_BASE = { grade: "A", keep: "either", home: "good", loan: "bank", bank_rate: "7", commission: "7",
                     transport: "usual", cash: "no", risk: "10" };
  document.querySelectorAll("[data-scn]").forEach((b) => b.addEventListener("click", () => {
    const sc = SCENARIOS[b.dataset.scn];
    $("market").value = sc.market;
    pickVariety(sc.variety);
    Object.entries(SCN_BASE).forEach(([k, v]) => setRadio(k, v));
    $("store").value = "lassipora";
    $("owed").value = "";
    applySimple();
    $("date").value = sc.date;
    $("shock").checked = sc.shock; $("shock-drop-row").hidden = !sc.shock;
    run();
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    $("verdict").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  }));

  // ---------- read the advice aloud, with the phone's own voices (works offline too) ----------
  const SPEECH_LANG = { en: "en-IN", hi: "hi-IN", ur: "ur-IN" };
  const canSpeak = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
  let speaking = false;
  // "₹1,23,968" -> "123968 rupees", "+₹500" -> "plus 500 rupees", "/kg" -> "per kilo": voices read these better
  const sayable = (s) => s
    .replace(/([+−-]?)₹\s?(\d(?:[\d,]*\d)?(?:\.\d+)?)/g, (_, sign, n) =>
      (sign === "+" ? t("sp_plus") + " " : sign ? t("sp_minus") + " " : "") + n.replace(/,/g, "") + " " + t("sp_rupees"))
    .replace(/\/kg/g, " " + t("sp_per_kg"));
  function voiceFor(lang) {
    const voices = speechSynthesis.getVoices();
    if (!voices.length) return undefined; // list not known (some Android phones): just ask for the language
    const base = lang.split("-")[0];
    const norm = (v) => v.lang.replace("_", "-").toLowerCase();
    return voices.find((v) => norm(v) === lang.toLowerCase()) || voices.find((v) => norm(v).startsWith(base)) || null;
  }
  function setListen(on) {
    speaking = on;
    document.querySelectorAll("[data-listen]").forEach((b) => {
      b.textContent = t(on ? "listen_stop" : "listen");
      b.setAttribute("aria-pressed", String(on));
    });
  }
  function stopSpeaking() {
    if (canSpeak && speaking) speechSynthesis.cancel();
    document.querySelectorAll("[data-listen-note]").forEach((n) => (n.hidden = true));
    setListen(false);
  }
  function speak(note) {
    if (speaking) return stopSpeaking();
    if (!state.spoken) return;
    const lang = SPEECH_LANG[state.lang];
    const voice = voiceFor(lang);
    if (voice === null) { note.textContent = t("no_voice"); note.hidden = false; return; }
    const u = new SpeechSynthesisUtterance(sayable(state.spoken));
    u.lang = voice ? voice.lang.replace("_", "-") : lang;
    if (voice) u.voice = voice;
    u.rate = 0.9;
    u.onend = u.onerror = () => setListen(false);
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
    setListen(true);
  }
  if (canSpeak) {
    document.querySelectorAll("[data-listen]").forEach((b) => {
      b.hidden = false;
      b.addEventListener("click", () => speak(b.parentElement.querySelector("[data-listen-note]")));
    });
    speechSynthesis.getVoices(); // starts loading the voice list early
    window.addEventListener("hashchange", stopSpeaking);
  }

  // ---------- install as an app, and work offline ----------
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  let installPrompt = null;
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    installPrompt = e;
    $("install-card").hidden = false;
    $("install-btn").hidden = false;
  });
  $("install-btn").addEventListener("click", async () => {
    if (!installPrompt) return;
    installPrompt.prompt();
    await installPrompt.userChoice;
    installPrompt = null;
    $("install-card").hidden = true;
  });
  window.addEventListener("appinstalled", () => ($("install-card").hidden = true));
  if (ios && !standalone) { // Safari has no install prompt: explain the Share menu instead
    $("install-card").hidden = false;
    $("install-ios").hidden = false;
  }
  window.addEventListener("online", () => { if (!$("offline").hidden) run(); });
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => { /* app still works online */ }));
  }

  document.querySelectorAll(".table-wrap").forEach((w, i) => {
    const h = (w.closest("details") && w.closest("details").querySelector("summary")) || w.closest(".card").querySelector("h2, h3");
    w.tabIndex = 0;
    w.setAttribute("role", "region");
    if (h) { h.id = h.id || "table-h-" + i; w.setAttribute("aria-labelledby", h.id); }
  });

  // ---------- start ----------
  $("shock_drop_out").textContent = $("shock_drop").value + "%";
  const saved = restore();
  applyLang();
  route();
  loadMeta(saved || {}).then(() => {
    if (saved && saved.store) $("store").value = saved.store;
    applySimple();
    run();
    if (location.hash.startsWith("#/prices")) loadPrices();
  }).catch((e) => {
    $("error").textContent = t("error") + e.message;
    $("error").hidden = false;
  });
})();
