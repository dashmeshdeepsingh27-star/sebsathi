// SebSathi web app: collects the grower's inputs, asks the API, shows the verdict.
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const urlLang = new URLSearchParams(location.search).get("lang");
  const state = { lang: (urlLang in I18N && urlLang) || localStorage.getItem("lang") || "en", csv: null, csvName: "", meta: null, last: null };
  let timer = null, seq = 0;

  // ---------- text ----------
  const t = (key, vars = {}) => {
    const s = (I18N[state.lang] && I18N[state.lang][key]) ?? I18N.en[key] ?? key;
    return s.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? vars[k] : `{${k}}`));
  };
  const rs = (n) => "₹" + Math.round(n).toLocaleString("en-IN");
  const signed = (n) => (n >= 0 ? "+" : "−") + "₹" + Math.abs(Math.round(n)).toLocaleString("en-IN");
  const kgFmt = (n) => n.toLocaleString("en-IN", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) k === "class" ? (e.className = v) : e.setAttribute(k, v);
    for (const kid of kids) e.append(kid);
    return e;
  };

  function applyLang() {
    const d = I18N[state.lang];
    document.documentElement.lang = state.lang;
    document.documentElement.dir = d.dir;
    document.querySelectorAll("[data-t]").forEach((n) => (n.textContent = t(n.dataset.t)));
    document.querySelectorAll(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang)));
    fillStores();
    storeNote();
    if (state.last_price) $("source").textContent = t("source_banner", { last: state.last_price });
    if (state.csv) $("upload-status").textContent = t("using_upload", { name: state.csvName });
    if (state.last) render(state.last);
  }

  // ---------- inputs ----------
  function fillSelect(sel, values, keep) {
    sel.replaceChildren(...values.map((v) => el("option", { value: v }, v)));
    if (values.includes(keep)) sel.value = keep;
  }

  function costs() {
    const out = {};
    document.querySelectorAll("[data-cost]").forEach((i) => {
      const v = parseFloat(i.value);
      if (!Number.isNaN(v)) out[i.dataset.cost] = "pct" in i.dataset ? v / 100 : v;
    });
    return out;
  }

  const radio = (name) => document.querySelector(`input[name="${name}"]:checked`).value;
  const setRadio = (name, value) => { document.querySelector(`input[name="${name}"][value="${value}"]`).checked = true; };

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
  const LOAN = { none: 0.5, bank: 0.75, agent: 1.5 };   // % a month; "none" still counts money tied up

  function setCost(key, v) { document.querySelector(`[data-cost="${key}"]`).value = v; }

  function applySimple() {
    const keep = radio("keep");
    $("store-row").hidden = keep === "home";
    $("home-row").hidden = keep === "store";
    const st = STORES.find((x) => x.id === $("store").value) || STORES[0];
    setCost("store_rent_per_month", st.rent);
    setCost("store_handling", st.handling);
    const h = HOME[radio("home")];
    setCost("max_hold_days", h.days);
    setCost("hold_loss_per_month", h.loss);
    setCost("interest_per_month", LOAN[radio("loan")]);
    $("risk_pct").value = radio("risk");
    storeNote();
  }

  function storeNote() {
    const kgBox = parseFloat($("box_kg").value) || 16;
    const rent = parseFloat(document.querySelector('[data-cost="store_rent_per_month"]').value) || 0;
    const hand = parseFloat(document.querySelector('[data-cost="store_handling"]').value) || 0;
    $("store-note").textContent = t("store_note", { rent: Math.round(rent * kgBox), hand: Math.round(hand * kgBox) });
  }

  function fillStores() {
    const keep = $("store").value || STORES[0].id;
    $("store").replaceChildren(...STORES.map((x) => el("option", { value: x.id }, x.name || t("store_other"))));
    $("store").value = keep;
  }

  function body() {
    return {
      market: $("market").value,
      variety: $("variety").value,
      date: $("date").value || null,
      grade: document.querySelector('input[name="grade"]:checked').value,
      boxes: Math.max(1, parseInt($("boxes").value, 10) || 1),
      box_kg: Math.max(1, parseFloat($("box_kg").value) || 16),
      max_downside: (parseFloat($("risk_pct").value) || 0) / 100,
      keep: radio("keep"),
      shock: $("shock").checked,
      shock_drop: $("shock_drop").value / 100,
      costs: costs(),
      csv: state.csv,
      source: "agmarknet",
    };
  }

  async function api(path, payload) {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) {
      const d = j.detail;
      throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : `HTTP ${r.status}`);
    }
    return j;
  }

  async function loadMeta() {
    const meta = await api("/api/meta", { csv: state.csv });
    state.meta = meta;
    $("demo").hidden = !meta.synthetic;
    $("source").hidden = meta.kind !== "agmarknet";
    const markets = Object.keys(meta.markets);
    fillSelect($("market"), markets, $("market").value || "Sopore (Nowpora)");
    pickVariety($("variety").value || "Delicious");
    $("scenarios-bar").hidden = meta.kind !== "agmarknet";
    document.querySelectorAll("[data-cost]").forEach((i) => {
      const v = meta.default_costs[i.dataset.cost];
      if (i.value === "") i.value = "pct" in i.dataset ? +(v * 100).toFixed(2) : v;
    });
  }

  // variety list and decision date follow the chosen market
  function pickVariety(prefer) {
    const vs = state.meta.markets[$("market").value];
    fillSelect($("variety"), Object.keys(vs), prefer);
    seriesDates();
  }
  function seriesDates() {
    const info = state.meta.markets[$("market").value][$("variety").value];
    $("date").min = info.first;
    $("date").max = info.last;
    $("date").value = info.default_date;
    state.size = info.size;
    if (state.last) $("source").textContent = t("source_banner", { last: info.last });
    state.last_price = info.last;
    $("source").textContent = t("source_banner", { last: info.last });
  }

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
      ["verdict", "choices-card", "history-card", "bt-card"].forEach((id) => ($(id).hidden = true));
    } finally {
      if (my === seq) $("loading").hidden = true;
    }
  }

  // ---------- render ----------
  function render(r) {
    const v = r.verdict, kg = r.kg, now = r.price_today, boxes = Math.round(kg / r.box_kg);
    const grade = document.querySelector('input[name="grade"]:checked').value;

    const card = $("verdict");
    card.className = "card verdict " + v.action;
    card.hidden = false;
    $("today").textContent = t("today_price", { p: kgFmt(now), g: grade, date: r.date })
      + (r.kind === "agmarknet" && state.size ? " · " + t("size_" + state.size) : "");
    $("v-title").textContent = t("v_" + v.action, { days: v.days });
    if (v.action === "SPLIT") {
      const keep = Math.round(boxes * v.store_share);
      $("v-split").textContent = t("split_detail", { sell: boxes - keep, keep, days: v.days, how: t("how_" + v.wait_action) });
      $("v-split").hidden = false;
    } else $("v-split").hidden = true;
    $("v-reason").textContent = t("r_" + v.reason);

    // scenario tiles
    const tiles = v.action === "SELL"
      ? [[t("sell_today"), now]]
      : [[t("bad"), v.low], [t("typical"), v.typical], [t("good"), v.high]];
    $("scenarios").replaceChildren(...tiles.map(([k, perKg]) => {
      const diff = (perKg - now) * kg;
      const kids = [el("div", { class: "k" }, k + " · " + t("whole_lot")), el("div", { class: "v" }, rs(perKg * kg))];
      if (v.action !== "SELL") kids.push(el("div", { class: "d " + (diff >= 0 ? "up" : "down") }, signed(diff) + " " + t("vs_today")));
      kids.push(el("div", { class: "pb" }, rs(perKg * r.box_kg) + " " + t("per_box")));
      return el("div", { class: "scen" }, ...kids);
    }));
    drawRange(v, now);

    if (v.breakeven && v.breakeven_days) {
      $("v-breakeven").textContent = t("breakeven", { p: kgFmt(v.breakeven), days: v.breakeven_days, now: kgFmt(now) });
      $("v-breakeven").hidden = false;
    } else $("v-breakeven").hidden = true;

    // all choices
    const head = el("tr", {}, ...[t("choice"), t("days"), t("bad"), t("typical"), t("good")].map((h) => el("th", {}, h)));
    const rows = r.options.map((o) => {
      const picked = o.action === (v.action === "SPLIT" ? v.wait_action : v.action) && o.days === v.days && v.reason !== "shock_hold";
      return el("tr", picked ? { class: "picked" } : {},
        el("td", {}, t("act_" + o.action)), el("td", {}, String(o.days)),
        ...[o.low, o.typical, o.high].map((p) => el("td", {}, rs(p * kg))));
    });
    $("choices").replaceChildren(el("thead", {}, head), el("tbody", {}, ...rows));
    $("choices-card").hidden = false;

    drawChart(r.history);
    $("history-card").hidden = r.history.length < 2;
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

  function drawChart(hist) {
    const W = 640, H = 220, P = { l: 40, r: 10, t: 10, b: 24 };
    if (hist.length < 2) return $("chart").replaceChildren();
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
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": t("history") });
    for (let i = 0; i <= 3; i++) {
      const y = y0 + ((y1 - y0) * i) / 3;
      svg.append(s("line", { class: "ax", x1: P.l, x2: W - P.r, y1: Y(y), y2: Y(y) }));
      svg.append(s("text", { x: 4, y: Y(y) + 4 }, Math.round(y)));
    }
    const first = new Date(x0).getFullYear(), last = new Date(x1).getFullYear();
    for (let yr = first + 1; yr <= last; yr++) {
      const x = X(new Date(yr, 0, 1).getTime());
      svg.append(s("line", { class: "ax", x1: x, x2: x, y1: P.t, y2: H - P.b }));
      svg.append(s("text", { x: x + 3, y: H - 6 }, yr));
    }
    svg.append(s("polyline", { fill: "none", stroke: "#b3261e", "stroke-width": 2, "stroke-linejoin": "round",
      points: hist.map((h, i) => `${X(xs[i]).toFixed(1)},${Y(h.price).toFixed(1)}`).join(" ") }));
    svg.append(s("circle", { cx: X(x1), cy: Y(ys[ys.length - 1]), r: 4, fill: "#1b6e3a" }));
    $("chart").replaceChildren(svg);
  }

  function drawBacktest(r) {
    const bt = r.backtest, avg = bt.average;
    $("bt-card").hidden = false;
    if (!avg) {
      $("bt-bars").replaceChildren();
      $("bt-verdict").textContent = t(r.kind === "agmarknet" ? "bt_none_mandi" : "bt_none");
      $("bt-demo").hidden = true;
      $("bt-table").replaceChildren();
      return;
    }
    const items = [["always_sell", avg.always_sell], ["always_store", avg.always_store], ["follow", avg.sebsathi]];
    const max = Math.max(...items.map((i) => i[1]));
    $("bt-bars").replaceChildren(...items.map(([k, val]) => {
      const fill = el("div", { class: "fill" });
      fill.style.width = (val / max) * 100 + "%";
      return el("div", { class: "bar" + (k === "follow" ? " ours" : "") },
        el("span", {}, t(k)), el("div", {}, fill), el("span", { class: "num" }, "₹" + kgFmt(val)));
    }));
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

  // ---------- events ----------
  document.querySelectorAll(".lang button").forEach((b) => b.addEventListener("click", () => {
    state.lang = b.dataset.lang;
    localStorage.setItem("lang", state.lang);
    applyLang();
  }));
  $("market").addEventListener("change", () => { pickVariety($("variety").value); schedule(); });
  $("variety").addEventListener("change", seriesDates);
  const pctOut = (inp, out) => { out.textContent = inp.value + "%"; };
  document.querySelectorAll('input[name="keep"], input[name="home"], input[name="loan"], input[name="risk"], #store')
    .forEach((n) => n.addEventListener("change", applySimple));
  $("box_kg").addEventListener("input", storeNote);
  document.querySelectorAll("[data-cost]").forEach((n) => n.addEventListener("input", storeNote));
  $("shock_drop").addEventListener("input", () => pctOut($("shock_drop"), $("shock_drop_out")));
  $("shock").addEventListener("change", () => { $("shock-drop-row").hidden = !$("shock").checked; });
  document.querySelector(".inputs").addEventListener("input", schedule);
  document.querySelector(".inputs").addEventListener("change", schedule);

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
    schedule();
  });

  // real past cases from the Agmarknet data, one per verdict; each sets a few inputs and re-runs
  const SCENARIOS = {
    store: { market: "Jammu (Narwal)", variety: "Delicious", date: "2025-10-15", grade: "A", risk: 10, shock: false },
    split: { market: "Jammu (Narwal)", variety: "Delicious", date: "2016-10-15", grade: "A", risk: 10, shock: false },
    hold: { market: "Shopian", variety: "Delicious", date: "2025-10-15", grade: "A", risk: 10, shock: false },
    shock: { market: "Sopore (Nowpora)", variety: "Delicious", date: "2025-10-15", grade: "A", risk: 10, shock: true },
    sell: { market: "Sopore (Nowpora)", variety: "Delicious", date: "2025-10-15", grade: "A", risk: 10, shock: false },
  };
  const SCN_BASE = { keep: "either", store: "lassipora", home: "good", loan: "bank" };
  document.querySelectorAll("[data-scn]").forEach((b) => b.addEventListener("click", () => {
    const sc = SCENARIOS[b.dataset.scn];
    $("market").value = sc.market;
    pickVariety(sc.variety);
    setRadio("grade", sc.grade);
    $("date").value = sc.date;
    setRadio("keep", SCN_BASE.keep); setRadio("home", SCN_BASE.home); setRadio("loan", SCN_BASE.loan);
    setRadio("risk", sc.risk); $("store").value = SCN_BASE.store;
    applySimple();
    $("shock").checked = sc.shock; $("shock-drop-row").hidden = !sc.shock;
    run();
    $("verdict").scrollIntoView({ behavior: "smooth", block: "start" });
  }));

  // ---------- start ----------
  pctOut($("shock_drop"), $("shock_drop_out"));
  applyLang();
  loadMeta().then(() => { applySimple(); run(); }).catch((e) => {
    $("error").textContent = t("error") + e.message;
    $("error").hidden = false;
  });
})();
