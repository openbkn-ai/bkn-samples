// 航班式交付看板：Workshop 自定义组件。原生自定义元素 + Shadow DOM，不依赖任何库。
// 把对象排成机场出发大屏：每个字格是一块翻牌，内容变化（翻页、切换筛选、拖动基准日期）时逐格翻动到新字。
// 状态取数据源里的分类列（如 App Spec 计算列），色调与闪烁由配置给出；组件不做业务判断。

const TEXT = {
  "zh-CN": {
    missing: "数据源缺少字段：",
    all: "全部",
    focus: "关注",
    asOf: "基准日期",
    page: (i, n) => `第 ${i}/${n} 页`,
    empty: "没有符合条件的记录",
    truncated: (n) => `只读到前 ${n} 行`,
    pause: "暂停翻页",
    play: "自动翻页",
    summary: (n, counts) => `航班式交付看板：共 ${n} 条，${counts}。`,
  },
  "en-US": {
    missing: "The source is missing fields: ",
    all: "All",
    focus: "Watch",
    asOf: "As of",
    page: (i, n) => `Page ${i}/${n}`,
    empty: "No records match",
    truncated: (n) => `Only the first ${n} rows were read`,
    pause: "Pause",
    play: "Auto page",
    summary: (n, counts) => `Departure board: ${n} records, ${counts}.`,
  },
};

const STYLE = `
:host { display: block; height: 100%; font-family: var(--workshop-font-family, system-ui, sans-serif);
  --fb-bg: #07090c; --fb-panel: #0d1117; --fb-tile: #161b22; --fb-tile2: #11151b; --fb-ink: #ffc83d; --fb-dim: #8b8f98; --fb-line: #000;
  --fb-danger: #ff4d4f; --fb-warning: #ffb020; --fb-success: #3ddc84; --fb-info: #5cc8ff; }
:host([data-style="theme"]) { --fb-bg: var(--workshop-color-surface, #fff); --fb-panel: var(--workshop-color-surface-alt, #f7faf9);
  --fb-tile: color-mix(in srgb, var(--workshop-color-text, #1f2329) 92%, transparent); --fb-tile2: var(--workshop-color-text, #1f2329);
  --fb-ink: var(--workshop-color-surface, #fff); --fb-dim: var(--workshop-color-text-muted, #646a73);
  --fb-danger: var(--workshop-color-danger, #d92d20); --fb-warning: var(--workshop-color-warning, #f79009);
  --fb-success: var(--workshop-color-success, #12b76a); --fb-info: var(--workshop-color-info, #2e90fa); }
.root { height: 100%; box-sizing: border-box; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px;
  background: var(--fb-bg); border-radius: var(--workshop-radius, 6px); color: var(--fb-ink); overflow: hidden; }
.head { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.title { font-size: 18px; font-weight: 700; letter-spacing: .12em; display: flex; align-items: center; gap: 10px; white-space: nowrap; }
.title svg { width: 22px; height: 22px; fill: var(--fb-ink); }
.clock { margin-left: auto; display: flex; gap: 14px; align-items: baseline; color: var(--fb-dim); font-size: 12px; white-space: nowrap; }
.clock b { color: var(--fb-ink); font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums; letter-spacing: .06em; }
.bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.tab { all: unset; cursor: pointer; padding: 2px 10px; border-radius: 3px; font-size: 12px; line-height: 20px; color: var(--fb-dim);
  border: 1px solid color-mix(in srgb, var(--fb-dim) 40%, transparent); display: inline-flex; gap: 6px; align-items: center; }
.tab b { font-variant-numeric: tabular-nums; font-weight: 600; }
.tab:hover, .tab:focus-visible { color: var(--fb-ink); border-color: var(--fb-ink); }
.tab[aria-pressed="true"] { color: var(--fb-bg); background: var(--fb-ink); border-color: var(--fb-ink); }
.tab i { width: 7px; height: 7px; border-radius: 50%; background: var(--tone); }
.tab[aria-pressed="true"] i { box-shadow: 0 0 0 1px var(--fb-bg); }
.ctl { all: unset; cursor: pointer; margin-left: auto; font-size: 12px; color: var(--fb-dim); padding: 2px 6px; }
.ctl:hover, .ctl:focus-visible { color: var(--fb-ink); }
.board { flex: 1; min-height: 0; display: flex; flex-direction: column; gap: var(--gap); }
.row { display: flex; gap: var(--colgap); align-items: center; border-radius: 3px; position: relative; }
.row.data { cursor: pointer; }
.row.data:hover::after, .row.data:focus-visible::after { content: ""; position: absolute; inset: -2px -4px; border: 1px solid color-mix(in srgb, var(--fb-ink) 50%, transparent); border-radius: 4px; pointer-events: none; }
.row.cols { color: var(--fb-dim); font-size: 11px; letter-spacing: .1em; }
.row.cols span { display: block; }
.cell { display: flex; gap: 2px; }
.f { width: var(--tw); height: var(--th); display: grid; place-items: center; font-size: calc(var(--th) * .62); font-weight: 600;
  line-height: 1; border-radius: 2px; position: relative; overflow: hidden; color: var(--ink, var(--fb-ink));
  background: linear-gradient(180deg, var(--fb-tile) 0 49%, var(--fb-tile2) 51% 100%);
  box-shadow: inset 0 1px 0 rgba(255,255,255,.06), 0 1px 1px rgba(0,0,0,.5); font-variant-numeric: tabular-nums; }
.f::after { content: ""; position: absolute; left: 0; right: 0; top: 50%; height: 1px; background: var(--fb-line); opacity: .7; }
.f.tick { animation: flap .07s linear; }
.row.blink .st .f { animation: blink 1.1s steps(2, start) infinite; }
.row.today .code .f { box-shadow: inset 0 0 0 1px var(--fb-ink); }
.empty { color: var(--fb-dim); font-size: 13px; padding: 20px 0; }
.foot { display: flex; gap: 10px; align-items: center; color: var(--fb-dim); font-size: 11px; }
.dots { display: flex; gap: 4px; }
.dots i { width: 6px; height: 6px; border-radius: 50%; background: color-mix(in srgb, var(--fb-dim) 50%, transparent); }
.dots i.on { background: var(--fb-ink); }
@keyframes flap { 0% { transform: scaleY(1); } 50% { transform: scaleY(.15); filter: brightness(.6); } 100% { transform: scaleY(1); } }
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }
.still .f.tick, .still .row.blink .st .f { animation: none; }
`;

const PLANE = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z"/></svg>`;
const GLYPHS = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789-·";
// 每列的格数；中文一格一字，代码类一格一个字符。
const WIDTHS = { code: 9, dest: 8, model: 8, planned: 5, actual: 5, status: 3 };
const TONES = { danger: "--fb-danger", warning: "--fb-warning", success: "--fb-success", info: "--fb-info" };

class FlightBoardElement extends HTMLElement {
  #config = {};
  #data = null;
  #locale = "zh-CN";
  #mode = "run";
  #workshop = null;
  #tab = null;
  #page = 0;
  #paused = false;
  #timer = null;
  #clock = null;
  #flips = new Map(); // 元素 → { target, left }
  #ticker = null;
  #shown = [];
  #layoutKey = "";
  #per = null; // 实测出的每页行数
  #root;
  #resize;

  constructor() {
    super();
    const shadow = this.attachShadow({ mode: "open" });
    shadow.innerHTML = `<style>${STYLE}</style><div class="root"></div>`;
    this.#root = shadow.querySelector(".root");
    this.#root.addEventListener("click", (event) => this.#onClick(event));
    this.#root.addEventListener("keydown", (event) => {
      if ((event.key === "Enter" || event.key === " ") && event.target.closest?.(".row.data")) { event.preventDefault(); this.#onClick(event); }
    });
  }

  set config(value) { this.#config = value ?? {}; this.dataset.style = this.#config.boardStyle === "theme" ? "theme" : "classic"; this.#layoutKey = ""; this.#render(); }
  set data(value) { this.#data = value; this.#render(); }
  set locale(value) { this.#locale = TEXT[value] ? value : "zh-CN"; this.#layoutKey = ""; this.#render(); }
  set mode(value) { this.#mode = value ?? "run"; this.#render(); }
  set workshop(value) { this.#workshop = value; this.#render(); }
  set variables(_value) {}
  set theme(_value) {}

  connectedCallback() {
    this.#resize = new ResizeObserver(() => { const k = this.#sizeKey(); if (k !== this.#layoutKey) { this.#layoutKey = ""; this.#render(); } });
    this.#resize.observe(this);
    this.#clock = setInterval(() => this.#tickClock(), 1000);
    this.#render();
  }

  disconnectedCallback() {
    this.#resize?.disconnect();
    clearInterval(this.#clock); clearInterval(this.#timer); clearInterval(this.#ticker);
    this.#timer = this.#ticker = null;
  }

  get #text() { return TEXT[this.#locale]; }
  get #still() {
    if (this.#config.animate === false) return true;
    try { return globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false; } catch { return false; }
  }
  #sizeKey() { const b = this.getBoundingClientRect(); return `${Math.round(b.width / 8)}x${Math.round(b.height / 8)}`; }

  // ---------- 数据 ----------
  #tones() {
    const map = new Map();
    for (const line of String(this.#config.tones ?? "").split(/\n|;/)) {
      const [value, tone, flag] = line.split("|").map((x) => x?.trim());
      if (value) map.set(value, { tone: TONES[tone] ? tone : "info", blink: flag === "blink" });
    }
    return map;
  }

  #rows() {
    const roles = this.#config.fieldRoles ?? {};
    const keys = new Set((this.#data?.fields ?? []).map((f) => f.key));
    const missing = ["code", "status"].filter((r) => !roles[r] || !keys.has(roles[r]));
    if (missing.length) return { missing };
    const rows = (this.#data?.rows ?? []).map((row) => ({
      code: str(row[roles.code]),
      dest: roles.dest ? str(row[roles.dest]) : "",
      model: roles.model ? str(row[roles.model]) : "",
      planned: roles.planned ? day(row[roles.planned]) : "",
      actual: roles.actual ? day(row[roles.actual]) : "",
      status: str(row[roles.status]),
      object: row._object ?? null,
    })).filter((r) => r.code);
    rows.sort((a, b) => (a.planned || "9999").localeCompare(b.planned || "9999") || a.code.localeCompare(b.code));
    return { rows };
  }

  // ---------- 渲染 ----------
  #render() {
    if (!this.isConnected) return;
    const text = this.#text;
    const { rows, missing } = this.#rows();
    if (missing) { this.#root.innerHTML = `<div class="empty">${text.missing}${missing.join("、")}</div>`; return; }
    const tones = this.#tones();
    const focusSet = new Set(String(this.#config.focusStatuses ?? "").split(/[,，]/).map((x) => x.trim()).filter(Boolean));
    const counts = new Map();
    for (const r of rows) counts.set(r.status, (counts.get(r.status) ?? 0) + 1);
    const tabs = [
      ...(focusSet.size ? [{ id: "@focus", label: text.focus, n: rows.filter((r) => focusSet.has(r.status)).length }] : []),
      { id: "@all", label: text.all, n: rows.length },
      ...[...tones.keys()].filter((v) => counts.has(v)).map((v) => ({ id: v, label: v, n: counts.get(v), tone: tones.get(v).tone })),
      ...[...counts.keys()].filter((v) => !tones.has(v)).map((v) => ({ id: v, label: v || "—", n: counts.get(v) })),
    ];
    if (!tabs.some((t) => t.id === this.#tab)) this.#tab = tabs[0].id;
    const list = this.#tab === "@all" ? rows : this.#tab === "@focus" ? rows.filter((r) => focusSet.has(r.status)) : rows.filter((r) => r.status === this.#tab);

    // 布局：格子大小按宽度定，行数按高度定；尺寸变了才重建骨架，否则只翻动字格。
    const sizeKey = this.#sizeKey();
    const box = this.getBoundingClientRect();
    const width = Math.max(480, box.width - 24);
    const totalTiles = Object.values(WIDTHS).reduce((s, n) => s + n, 0);
    const colgap = 14;
    const tw = Math.max(12, Math.min(30, Math.floor((width - colgap * 5 - totalTiles * 2) / totalTiles)));
    const th = Math.round(tw * 1.32);
    const gap = Math.max(3, Math.round(th * 0.16));
    const per = this.#per ?? 6;
    const pages = Math.max(1, Math.ceil(list.length / per));
    if (this.#page >= pages) this.#page = 0;
    const shown = list.slice(this.#page * per, this.#page * per + per);
    this.#shown = shown;
    const asOf = day(this.#data?.asOf) || day(new Date().toISOString());

    const key = `${sizeKey}|${per}|${this.#locale}`;
    if (key !== this.#layoutKey) {
      const measured = this.#measure(per, tw, th, gap, colgap);
      if (measured !== per) { this.#per = measured; this.#layoutKey = ""; this.#render(); return; }
      this.#layoutKey = key;
      const t = this.#titles();
      const col = (name, label) => `<span style="width:${WIDTHS[name] * (tw + 2) - 2}px">${esc(label)}</span>`;
      this.#root.innerHTML =
        `<div class="head"><div class="title">${PLANE}<span class="headline"></span></div><div class="clock"><span class="asof"></span><b class="time"></b></div></div>` +
        `<div class="bar tabs"></div>` +
        `<div class="board" style="--tw:${tw}px;--th:${th}px;--gap:${gap}px;--colgap:${colgap}px">` +
        `<div class="row cols">${col("code", t.code)}${col("dest", t.dest)}${col("model", t.model)}${col("planned", t.planned)}${col("actual", t.actual)}${col("status", t.status)}</div>` +
        Array.from({ length: per }, (_, i) => `<div class="row data" data-row="${i}" tabindex="0">${Object.entries(WIDTHS).map(([name, n]) =>
          `<div class="cell ${name === "status" ? "st" : name}" data-col="${name}">${'<span class="f"> </span>'.repeat(n)}</div>`).join("")}</div>`).join("") +
        `</div><div class="foot"><span class="dots"></span><span class="pageinfo"></span><span class="note"></span></div>`;
    }
    this.#root.classList.toggle("still", this.#still);
    this.#root.querySelector(".headline").textContent = this.#config.headline || "交付出发 DEPARTURES";
    this.#root.querySelector(".asof").textContent = `${text.asOf} ${asOf}`;
    this.#tickClock();
    this.#root.querySelector(".tabs").innerHTML = tabs.map((t) =>
      `<button type="button" class="tab" data-tab="${esc(t.id)}" aria-pressed="${t.id === this.#tab}" ${t.tone ? `style="--tone:var(${TONES[t.tone]})"` : ""}>${t.tone ? "<i></i>" : ""}${esc(t.label)} <b>${t.n}</b></button>`).join("") +
      (pages > 1 ? `<button type="button" class="ctl" data-play>${this.#paused ? "▶ " + esc(text.play) : "❚❚ " + esc(text.pause)}</button>` : "");

    const rowsEl = [...this.#root.querySelectorAll(".row.data")];
    rowsEl.forEach((rowEl, i) => {
      const r = shown[i];
      const tone = r ? tones.get(r.status) : null;
      rowEl.classList.toggle("blink", !!tone?.blink);
      rowEl.classList.toggle("today", !!r && r.planned === asOf);
      rowEl.style.visibility = r ? "" : "hidden";
      rowEl.title = r ? [r.code, r.dest, r.model, r.planned, r.actual, r.status].filter(Boolean).join(" · ") : "";
      for (const cell of rowEl.querySelectorAll(".cell")) {
        const name = cell.dataset.col;
        const value = !r ? "" : name === "planned" || name === "actual" ? short(r[name]) : r[name];
        const chars = fit(value, WIDTHS[name]);
        const ink = name === "status" && tone ? `var(${TONES[tone.tone]})` : "";
        [...cell.children].forEach((f, k) => { f.style.setProperty("--ink", ink || "var(--fb-ink)"); this.#flip(f, chars[k]); });
      }
    });
    const notes = [];
    if (!list.length) notes.push(text.empty);
    if (this.#data?.truncated) notes.push(text.truncated(this.#data.rows.length));
    this.#root.querySelector(".dots").innerHTML = pages > 1 && pages <= 24 ? Array.from({ length: pages }, (_, i) => `<i class="${i === this.#page ? "on" : ""}"></i>`).join("") : "";
    this.#root.querySelector(".pageinfo").textContent = pages > 1 ? text.page(this.#page + 1, pages) : "";
    this.#root.querySelector(".note").textContent = notes.join(" · ");
    this.#schedule(pages);
    this.#describe(rows, counts);
  }

  // 先按估计的行数搭骨架，量出看板区实际高度后换算每页行数。
  #measure(per, tw, th, gap, colgap) {
    this.#root.innerHTML = `<div class="head"><div class="title">${PLANE}<span>X</span></div><div class="clock"><b>0</b></div></div><div class="bar"><button class="tab">X <b>0</b></button></div>` +
      `<div class="board" style="--tw:${tw}px;--th:${th}px;--gap:${gap}px;--colgap:${colgap}px"><div class="row cols"><span>X</span></div></div><div class="foot"><span>X</span></div>`;
    const board = this.#root.querySelector(".board");
    const cols = board.querySelector(".row.cols").getBoundingClientRect().height;
    const h = board.getBoundingClientRect().height - cols - gap;
    if (!(h > 0)) return per;
    return Math.max(2, Math.floor((h + gap) / (th + gap)));
  }

  #titles() {
    const c = this.#config;
    return { code: c.titleCode || "订单号", dest: c.titleDest || "客户", model: c.titleModel || "产品", planned: c.titlePlanned || "承诺交期", actual: c.titleActual || "交付", status: c.titleStatus || "状态" };
  }

  // 一格翻到目标字：先翻过几块随机字，再停在目标上。
  #flip(el, target) {
    if (el.dataset.t === target && !this.#flips.has(el)) return;
    el.dataset.t = target;
    if (this.#still) { el.textContent = target; this.#flips.delete(el); return; }
    const pool = /[一-鿿]/.test(target) ? "供应链交付订单客户产品物料仓库计划采购" : GLYPHS;
    this.#flips.set(el, { target, left: 2 + Math.floor(Math.random() * 5), pool });
    if (!this.#ticker) this.#ticker = setInterval(() => this.#step(), 65);
  }

  #step() {
    for (const [el, f] of this.#flips) {
      el.classList.remove("tick");
      void el.offsetWidth;
      el.classList.add("tick");
      if (f.left-- <= 0) { el.textContent = f.target; this.#flips.delete(el); }
      else el.textContent = f.pool[Math.floor(Math.random() * f.pool.length)];
    }
    if (!this.#flips.size) { clearInterval(this.#ticker); this.#ticker = null; }
  }

  #schedule(pages) {
    const sec = Number(this.#config.rotateSeconds ?? 8);
    const want = pages > 1 && !this.#paused && sec > 0;
    if (want && this.#timer && this.#timer.sec === sec) return;
    clearInterval(this.#timer?.id); this.#timer = null;
    if (want) this.#timer = { sec, id: setInterval(() => { this.#page += 1; this.#render(); }, Math.max(3, sec) * 1000) };
  }

  #tickClock() {
    const el = this.#root.querySelector(".time");
    if (el) el.textContent = new Date().toLocaleTimeString(this.#locale, { hour12: false });
  }

  #describe(rows, counts) {
    const text = this.#text;
    const list = [...counts.entries()].map(([k, v]) => `${k || "—"} ${v}`).join("、");
    this.#workshop?.describe({
      summary: text.summary(rows.length, list).slice(0, 500),
      details: { tab: this.#tab, page: this.#page + 1, counts: Object.fromEntries(counts),
        showing: this.#shown.map((r) => ({ code: r.code, dest: r.dest, model: r.model, planned: r.planned, actual: r.actual, status: r.status })) },
    });
  }

  #onClick(event) {
    const tab = event.target.closest("[data-tab]");
    if (tab) { this.#tab = tab.dataset.tab; this.#page = 0; clearInterval(this.#timer?.id); this.#timer = null; this.#render(); return; }
    if (event.target.closest("[data-play]")) { this.#paused = !this.#paused; this.#render(); return; }
    const row = event.target.closest(".row.data");
    if (row && this.#mode === "run") {
      const r = this.#shown[Number(row.dataset.row)];
      if (r?.object) this.dispatchEvent(new CustomEvent("workshop:select", { bubbles: true, composed: true, detail: { objectType: r.object.type, ids: [r.object.id] } }));
    }
  }
}

function str(v) { return v === undefined || v === null ? "" : String(v).trim(); }
function day(v) { const s = str(v); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : ""; }
// 日期显示成 MM-DD，完整日期见悬停。
function short(d) { return d ? d.slice(5) : ""; }
// 按格数截断或右侧补空格。
function fit(value, n) { const chars = [...str(value)]; const out = chars.slice(0, n); while (out.length < n) out.push(" "); return out; }
function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

customElements.define("scm-flight-board", FlightBoardElement);
