// 关系穿越门：Workshop 自定义组件。原生自定义元素 + Shadow DOM，不依赖任何库。
// 中心是一道旋转的传送门，门里是当前对象；四周按关系分组环绕着它的关联对象。点任一对象，
// 画面朝它冲出、穿过虫洞，它成为新的中心；顶部记下穿越路径，点路径可倒穿回去。
// 对象类、主键、关系都来自配置项（由知识网络生成），风险取页面数据源里的列，组件不写死任何名字与业务规则。

const TEXT = {
  "zh-CN": {
    noConfig: "请在配置里填写对象类与关系清单",
    empty: "数据源里没有可作为起点的对象",
    starts: "起点",
    random: "随机跃迁",
    trail: "穿越路径",
    opening: "正在打开传送门…",
    nothing: "这个对象在已配置的关系里没有关联对象",
    failed: (n) => `${n} 条关系没查到（查询失败）`,
    more: (n) => `+${n}`,
    moreTip: (n, shown) => `还有 ${n} 个，按风险优先显示了前 ${shown} 个`,
    risk: "风险",
    riskCount: (n) => `风险 ${n}`,
    ask: "问 AI 分析",
    askOff: "预览与设计时不能提问",
    hint: "点环绕的对象穿越过去 · 点路径倒穿回去",
    question: (path, center, groups) =>
      `我在知识网络里沿关系一路穿越：${path}。现在停在「${center}」。它的关联情况：${groups}。` +
      "请分析它当前的状态与风险：风险可能从哪条关系传导而来、会影响到哪些对象，并给出按优先级排序的处置建议。",
    groupLine: (title, n, r) => `${title} ${n} 个${r ? `（其中风险 ${r} 个）` : ""}`,
    summary: (center, type, path, groups, total, risky) =>
      `关系穿越门：当前对象「${center}」（${type}），路径 ${path}；关联 ${groups} 组、${total} 个对象，其中风险 ${risky} 个。`,
  },
  "en-US": {
    noConfig: "Fill in the object types and relations in the settings",
    empty: "No objects in the source to start from",
    starts: "Start",
    random: "Random jump",
    trail: "Path",
    opening: "Opening the portal…",
    nothing: "No related objects through the configured relations",
    failed: (n) => `${n} relations could not be read`,
    more: (n) => `+${n}`,
    moreTip: (n, shown) => `${n} more; the first ${shown} are shown, risky first`,
    risk: "Risk",
    riskCount: (n) => `${n} at risk`,
    ask: "Ask AI",
    askOff: "Asking is off in design and preview",
    hint: "Click an orbiting object to jump · click the path to go back",
    question: (path, center, groups) =>
      `I traveled through the knowledge network: ${path}. Now at "${center}". Its relations: ${groups}. ` +
      "Analyze its status and risk: which relation the risk may come from, what it affects, and prioritized actions.",
    groupLine: (title, n, r) => `${title} ${n}${r ? ` (${r} at risk)` : ""}`,
    summary: (center, type, path, groups, total, risky) =>
      `Relation portal at "${center}" (${type}), path ${path}; ${groups} groups, ${total} objects, ${risky} at risk.`,
  },
};

const STYLE = `
:host { display: block; height: 100%; color: var(--workshop-color-text, #1f2329);
  font-family: var(--workshop-font-family, system-ui, sans-serif); font-size: var(--workshop-font-size, 13px);
  --rp-primary: var(--workshop-color-primary, #1f6feb); --rp-risk: var(--workshop-color-danger, #d92d20);
  --rp-surface: var(--workshop-color-surface, #fff); --rp-muted: var(--workshop-color-text-muted, #646a73);
  --rp-border: var(--workshop-color-border, #dfe5ec); }
.root { height: 100%; box-sizing: border-box; padding: 6px 8px; display: flex; flex-direction: column; gap: 6px; }
.bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; min-height: 26px; }
.bar > em { font-style: normal; color: var(--rp-muted); font-size: 12px; margin-right: 2px; }
.chip { all: unset; cursor: pointer; padding: 2px 10px; border-radius: 999px; font-size: 12px; line-height: 20px;
  border: 1px solid var(--rp-border); color: var(--rp-muted); max-width: 200px; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; display: inline-flex; gap: 5px; align-items: center; }
.chip:hover, .chip:focus-visible { border-color: var(--rp-primary); color: var(--workshop-color-text, #1f2329); }
.chip i { font-style: normal; width: 6px; height: 6px; border-radius: 50%; background: var(--rp-risk); box-shadow: 0 0 6px var(--rp-risk); flex: none; }
.chip.dice { border-style: dashed; color: var(--rp-primary); }
.trail { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
.step { all: unset; cursor: pointer; font-size: 12px; padding: 2px 8px; border-radius: var(--workshop-radius, 4px);
  color: var(--rp-muted); max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.step b { font-weight: 500; color: var(--workshop-color-text, #1f2329); }
.step:hover, .step:focus-visible { background: color-mix(in srgb, var(--rp-primary) 10%, transparent); }
.step[aria-current="true"] { background: color-mix(in srgb, var(--rp-primary) 16%, transparent); color: var(--rp-primary); }
.step[aria-current="true"] b { color: var(--rp-primary); }
.arrow { color: var(--rp-primary); opacity: .6; font-size: 11px; }
.hint { color: var(--rp-muted); font-size: 12px; }
.stage { flex: 1; min-height: 0; position: relative; overflow: hidden; border-radius: var(--workshop-radius, 6px);
  background:
    radial-gradient(ellipse at 50% 50%, color-mix(in srgb, var(--rp-primary) 12%, transparent), transparent 62%),
    radial-gradient(1px 1px at 12% 22%, color-mix(in srgb, var(--rp-primary) 70%, transparent), transparent),
    radial-gradient(1px 1px at 78% 14%, color-mix(in srgb, var(--rp-primary) 60%, transparent), transparent),
    radial-gradient(1.5px 1.5px at 88% 72%, color-mix(in srgb, var(--rp-primary) 60%, transparent), transparent),
    radial-gradient(1px 1px at 24% 84%, color-mix(in srgb, var(--rp-primary) 60%, transparent), transparent),
    radial-gradient(1px 1px at 52% 8%, color-mix(in srgb, var(--rp-primary) 50%, transparent), transparent); }
.scene { position: absolute; inset: 0; transform-origin: 50% 50%;
  transition: transform .52s cubic-bezier(.55,0,.85,.35), opacity .52s ease-in; }
.scene.out { transform: scale(3.4); opacity: 0; }
.scene.backout { transform: scale(.25); opacity: 0; }
.scene.in { transform: scale(.3); opacity: 0; transition: none; }
.scene.backin { transform: scale(2.6); opacity: 0; transition: none; }
.scene.enter { transition: transform .62s cubic-bezier(.15,.65,.3,1), opacity .5s ease-out; }
svg.links { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
.link { fill: none; stroke-width: 1.2; stroke-dasharray: 2 6; opacity: .45; animation: flow 1.1s linear infinite; }
.link.risky { stroke: var(--rp-risk); opacity: .85; stroke-width: 1.6; }
.glabel { position: absolute; transform: translate(-50%, -50%); font-size: 11px; padding: 1px 8px; border-radius: 999px;
  border: 1px solid currentColor; background: color-mix(in srgb, var(--rp-surface) 85%, transparent); white-space: nowrap; pointer-events: none; }
.glabel b { font-weight: 600; }
.glabel s { text-decoration: none; color: var(--rp-risk); margin-left: 4px; }
.orb { all: unset; position: absolute; transform: translate(-50%, -50%); cursor: pointer; width: 16px; height: 16px; display: grid; place-items: center; }
.orb i { display: block; width: 11px; height: 11px; border-radius: 50%; background: var(--c);
  box-shadow: 0 0 10px var(--c), 0 0 3px color-mix(in srgb, white 70%, transparent) inset; transition: transform .15s;
  animation: bob 4.5s ease-in-out infinite; animation-delay: var(--d, 0s); }
.orb.risky i { --c: var(--rp-risk); animation: beat 1.3s ease-in-out infinite; }
.orb:hover i, .orb:focus-visible i { transform: scale(1.6); }
.orb span { position: absolute; left: 17px; top: 50%; transform: translateY(-50%); font-size: 11px; white-space: nowrap; max-width: 150px;
  overflow: hidden; text-overflow: ellipsis; text-shadow: 0 0 3px var(--rp-surface), 0 0 3px var(--rp-surface), 0 0 6px var(--rp-surface); }
.orb.left span { left: auto; right: 17px; text-align: right; }
.orb.up span { left: 50%; right: auto; top: auto; bottom: 15px; transform: translateX(-50%); text-align: center; }
.orb.risky span { color: var(--rp-risk); }
.orb.more { cursor: default; }
.orb.more i { width: auto; height: auto; padding: 1px 6px; border-radius: 999px; background: none; box-shadow: none; border: 1px dashed var(--c);
  color: var(--c); font-style: normal; font-size: 10px; animation: none; }
.portal { position: absolute; transform: translate(-50%, -50%); border-radius: 50%; --c1: var(--rp-primary); --c2: var(--workshop-color-accent, #7a5af8); }
.portal.risky { --c1: var(--rp-risk); --c2: var(--workshop-color-warning, #f79009); }
.swirl { position: absolute; inset: 0; border-radius: 50%;
  background: conic-gradient(from 0deg, transparent 0 12%, var(--c1) 28%, transparent 42%, var(--c2) 62%, transparent 76%, var(--c1) 92%, transparent);
  -webkit-mask: radial-gradient(circle, transparent 57%, #000 60%, #000 69%, transparent 73%);
  mask: radial-gradient(circle, transparent 57%, #000 60%, #000 69%, transparent 73%);
  animation: spin 7s linear infinite; filter: drop-shadow(0 0 10px var(--c1)); }
.swirl.s2 { inset: 7%; animation-duration: 11s; animation-direction: reverse; opacity: .65; }
.swirl.s3 { inset: -6%; animation-duration: 16s; opacity: .3; }
.core { position: absolute; inset: 17%; border-radius: 50%; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 2px; text-align: center; padding: 6%; box-sizing: border-box; overflow: hidden;
  background: radial-gradient(circle at 50% 38%, color-mix(in srgb, var(--c1) 22%, var(--rp-surface)), var(--rp-surface) 72%);
  box-shadow: inset 0 0 28px color-mix(in srgb, var(--c1) 45%, transparent), 0 0 36px color-mix(in srgb, var(--c1) 35%, transparent); }
.core > * { flex-shrink: 0; }
.core small { font-size: 10px; letter-spacing: .1em; color: var(--c1); }
.core strong { font-size: 14px; line-height: 1.25; max-width: 100%; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.core .key { font-size: 10px; color: var(--rp-muted); max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.core .prop { font-size: 10px; color: var(--rp-muted); max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.core .bad { font-size: 11px; color: var(--rp-risk); font-weight: 600; }
.core .ask { all: unset; cursor: pointer; margin-top: 4px; font-size: 11px; padding: 2px 9px; border-radius: 999px;
  border: 1px solid color-mix(in srgb, var(--c1) 60%, transparent); color: var(--c1); background: color-mix(in srgb, var(--c1) 10%, transparent); }
.core .ask:hover, .core .ask:focus-visible { background: color-mix(in srgb, var(--c1) 22%, transparent); }
.core .ask[disabled] { opacity: .45; cursor: not-allowed; }
.loading { position: absolute; left: 50%; bottom: 10px; transform: translateX(-50%); font-size: 12px; color: var(--rp-muted); }
.tunnel { position: absolute; inset: 0; pointer-events: none; }
.tunnel b { position: absolute; left: 50%; top: 50%; width: 40px; height: 40px; border-radius: 50%; opacity: 0;
  border: 2px solid var(--rp-primary); box-shadow: 0 0 14px var(--rp-primary); transform: translate(-50%, -50%) scale(.2); }
.tunnel.on b { animation: warp .95s ease-in forwards; animation-delay: calc(var(--i) * .07s); }
.tunnel.on b:nth-child(even) { border-color: var(--workshop-color-accent, #7a5af8); }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes flow { to { stroke-dashoffset: -16; } }
@keyframes bob { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-3px); } }
@keyframes beat { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.35); } }
@keyframes warp { 0% { transform: translate(-50%, -50%) scale(.2); opacity: 0; } 25% { opacity: .9; } 100% { transform: translate(-50%, -50%) scale(28); opacity: 0; } }
.still *, .still *::before { animation: none !important; transition: none !important; }
`;

const ID = /^[A-Za-z_][A-Za-z0-9_]*$/;
const PER_REL = 200;

class RelationPortalElement extends HTMLElement {
  #config = {};
  #data = null;
  #locale = "zh-CN";
  #mode = "run";
  #workshop = null;
  #palette = ["#1f6feb", "#7a5af8", "#0e9384", "#f79009", "#2e90fa", "#dd2590"];
  #path = [];
  #neighbors = new Map(); // 节点 id → { status, groups, failed }
  #risk = new Map(); // 对象类 → { asOf, status, rows: Map }
  #busy = false;
  #width = 0;
  #height = 0;
  #root;
  #resize;

  constructor() {
    super();
    const shadow = this.attachShadow({ mode: "open" });
    shadow.innerHTML = `<style>${STYLE}</style><div class="root"></div>`;
    this.#root = shadow.querySelector(".root");
    this.#root.addEventListener("click", (event) => this.#onClick(event));
  }

  // 平台每次页面更新（如拖基准日期）都会把同一份配置再传一遍；内容没变就不清缓存、不重查。
  #configKey = null;
  set config(value) { const key = JSON.stringify(value ?? {}); if (key === this.#configKey) return; this.#configKey = key; this.#config = value ?? {}; this.#neighbors.clear(); this.#render(); }
  set data(value) {
    const before = day(this.#data?.asOf);
    this.#data = value;
    if (day(value?.asOf) !== before) this.#risk.clear(); // 风险列随基准日期重算
    if (!this.#busy) this.#render();
  }
  set locale(value) { this.#locale = TEXT[value] ? value : "zh-CN"; this.#render(); }
  set mode(value) { this.#mode = value ?? "run"; this.#render(); }
  set workshop(value) { this.#workshop = value; this.#render(); }
  set variables(_value) {}
  set theme(value) {
    const t = value ?? {};
    const list = [t.colorPrimary, t.colorAccent, t.colorSuccess, t.colorWarning, t.colorInfo, ...(t.chartPalette ?? [])].filter(Boolean);
    const safe = [...new Set(list)].filter((c) => !reddish(c));
    if (safe.length >= 3) this.#palette = safe;
    this.#render();
  }

  connectedCallback() {
    this.#resize = new ResizeObserver(() => {
      const box = this.#root.querySelector(".stage")?.getBoundingClientRect();
      if (!box || this.#busy) return;
      if (Math.abs(box.width - this.#width) > 2 || Math.abs(box.height - this.#height) > 2) this.#render();
    });
    this.#resize.observe(this);
    this.#render();
  }

  disconnectedCallback() { this.#resize?.disconnect(); }

  get #text() { return TEXT[this.#locale]; }
  get #still() {
    if (this.#config.animate === false) return true;
    try { return globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false; } catch { return false; }
  }

  // ---------- 配置 ----------
  // 对象类：每行“对象类 id | 显示名 | 主键（多个用 +） | 名称属性 | 展示属性（逗号分隔）”
  get #types() {
    const map = new Map();
    lines(this.#config.objectTypes).forEach(([id, name, keys, label, extra], i) => {
      const keyList = (keys ?? "").split("+").map((k) => k.trim()).filter(Boolean);
      if (!ID.test(id ?? "") || !keyList.length || !keyList.every((k) => ID.test(k))) return;
      map.set(id, {
        id, name: name || id, keys: keyList, label: ID.test(label ?? "") ? label : keyList[0],
        extra: (extra ?? "").split(/[,，]/).map((x) => x.trim()).filter((x) => ID.test(x)).slice(0, 6),
        color: this.#palette[i % this.#palette.length],
      });
    });
    return map;
  }
  // 关系：每行“关系 id | 起点对象类 | 终点对象类 | 显示名（可选）”
  get #relations() {
    return lines(this.#config.relations).map(([id, from, to, name]) => ({ id, from, to, name }))
      .filter((r) => ID.test(r.id ?? "") && ID.test(r.from ?? "") && ID.test(r.to ?? ""));
  }
  // 风险：每行“对象类 id | 风险属性 | 算风险的取值（逗号分隔）”，属性从页面上该对象类的数据源读取（可为计算列）
  get #rules() {
    const map = new Map();
    for (const [id, field, values] of lines(this.#config.riskRules)) {
      if (!ID.test(id ?? "") || !field) continue;
      map.set(id, { field, values: new Set((values ?? "").split(/[,，]/).map((x) => x.trim()).filter(Boolean)) });
    }
    return map;
  }

  #node(type, row, types = this.#types) {
    const t = types.get(type);
    if (!t) return null;
    const keyVals = t.keys.map((k) => row[k]);
    if (keyVals.some((v) => v === undefined || v === null || v === "")) return null;
    const keyStr = keyVals.map(String).join("|");
    return { type, keyVals, keyStr, id: `${type}#${keyStr}`, label: str(row[t.label]) || keyStr, props: row };
  }

  // ---------- 起点 ----------
  #starts(types) {
    const roles = this.#config.fieldRoles ?? {};
    const fallback = this.#config.startObjectType || [...types.keys()][0];
    const out = [];
    for (const row of this.#data?.rows ?? []) {
      const type = row._object?.type && types.has(row._object.type) ? row._object.type : fallback;
      const t = types.get(type);
      if (!t) continue;
      const base = { ...row };
      if (t.keys.length === 1 && roles.key && row[roles.key] !== undefined) base[t.keys[0]] = row[roles.key];
      const n = this.#node(type, base, types);
      if (!n) continue;
      if (roles.label && str(row[roles.label])) n.label = str(row[roles.label]);
      out.push(n);
    }
    out.sort((a, b) => Number(this.#riskOf(b)) - Number(this.#riskOf(a)));
    return out;
  }

  // ---------- 风险 ----------
  #riskOf(node) {
    const rule = this.#rules.get(node.type);
    if (!rule) return false;
    const cache = this.#risk.get(node.type);
    const row = cache?.status === "ok" ? cache.rows.get(node.keyStr) : null;
    const value = row ? row[rule.field] : node.props?.[rule.field];
    if (value === undefined || value === null) { if (!cache) this.#loadRisk(node.type); return false; }
    return rule.values.has(str(value));
  }

  async #loadRisk(type) {
    if (this.#risk.has(type) || !this.#workshop) return;
    const t = this.#types.get(type);
    const entry = { status: "loading", rows: new Map() };
    this.#risk.set(type, entry);
    try {
      const result = await this.#workshop.query({ kind: "objects", objectType: type, limit: 5000 });
      for (const row of result?.rows ?? []) {
        const keyStr = t.keys.map((k) => String(row[k] ?? "")).join("|");
        entry.rows.set(keyStr, row);
      }
      entry.status = "ok";
    } catch {
      entry.status = "failed"; // 页面上没有这类对象的数据源时不标风险
    }
    if (this.#risk.get(type) === entry && !this.#busy) this.#render();
  }

  // ---------- 邻居（只读 Cypher） ----------
  #ensureNeighbors(node) {
    const have = this.#neighbors.get(node.id);
    if (have) return have.promise;
    const entry = { status: "loading", groups: [], failed: 0 };
    entry.promise = this.#fetchNeighbors(node, entry);
    entry.promise.then(() => { if (!this.#busy && this.#path[this.#path.length - 1]?.id === node.id) this.#render(); });
    this.#neighbors.set(node.id, entry);
    return entry.promise;
  }

  async #fetchNeighbors(node, entry) {
    const types = this.#types;
    const center = types.get(node.type);
    const jobs = [];
    for (const rel of this.#relations) {
      if (!types.has(rel.from) || !types.has(rel.to)) continue;
      if (rel.from === node.type) jobs.push({ rel, dir: "out", other: rel.to });
      if (rel.to === node.type) jobs.push({ rel, dir: "in", other: rel.from });
    }
    const where = center.keys.map((k, i) => `a.${k} = $k${i}`).join(" AND ");
    const params = Object.fromEntries(node.keyVals.map((v, i) => [`k${i}`, v]));
    const results = await Promise.all(jobs.map(async (job) => {
      const o = types.get(job.other);
      const fields = [...new Set([...o.keys, o.label, ...o.extra])];
      const ret = fields.map((f, i) => `b.${f} AS f${i}`).join(", ");
      const pattern = job.dir === "out"
        ? `(a:${node.type})-[:${job.rel.id}]->(b:${job.other})`
        : `(a:${node.type})<-[:${job.rel.id}]-(b:${job.other})`;
      try {
        const r = await this.#workshop.query({ kind: "cypher", statement: `MATCH ${pattern} WHERE ${where} RETURN DISTINCT ${ret} LIMIT ${PER_REL + 1}`, params });
        const seen = new Set();
        const items = [];
        for (const row of r?.rows ?? []) {
          const props = Object.fromEntries(fields.map((f, i) => [f, row[`f${i}`]]));
          const n = this.#node(job.other, props, types);
          if (n && !seen.has(n.id) && n.id !== node.id) { seen.add(n.id); items.push(n); }
        }
        const self = job.rel.from === job.rel.to;
        const title = (job.rel.name || o.name) + (self ? (job.dir === "out" ? " →" : " ←") : "");
        return { ...job, title, color: o.color, items, more: items.length > PER_REL };
      } catch {
        entry.failed += 1;
        return null;
      }
    }));
    entry.groups = results.filter((g) => g && g.items.length);
    entry.status = "ok";
    for (const g of entry.groups) if (this.#rules.has(g.other)) this.#loadRisk(g.other);
    return entry;
  }

  // ---------- 渲染 ----------
  #render(enter = "") {
    if (!this.isConnected) return;
    const text = this.#text;
    const types = this.#types;
    if (!types.size || !this.#relations.length) { this.#root.innerHTML = `<div class="hint">${text.noConfig}</div>`; return; }
    const starts = this.#starts(types);
    if (!this.#path.length) {
      if (!starts.length) { this.#root.innerHTML = `<div class="hint">${text.empty}</div>`; return; }
      this.#path = [starts[0]];
    }
    const current = this.#path[this.#path.length - 1];
    const nb = this.#neighbors.get(current.id);
    if (!nb && this.#workshop) this.#ensureNeighbors(current);

    const startChips = starts.slice(0, this.#config.startLimit ?? 8).map((n, i) =>
      `<button type="button" class="chip" data-start="${i}" title="${esc(`${types.get(n.type).name} ${n.keyStr}`)}">${this.#riskOf(n) ? "<i></i>" : ""}${esc(clip(n.label, 14))}</button>`).join("");
    const trail = this.#path.map((n, i) => {
      const t = types.get(n.type);
      return `${i ? `<span class="arrow">⟶</span>` : ""}<button type="button" class="step" data-step="${i}" aria-current="${i === this.#path.length - 1}" title="${esc(`${t.name} · ${n.label} · ${n.keyStr}`)}">${esc(t.name)} · <b>${esc(clip(n.label, 12))}</b></button>`;
    }).join("");
    const notes = [];
    if (nb?.failed) notes.push(text.failed(nb.failed));
    notes.push(text.hint);

    this.#root.innerHTML =
      `<div class="bar"><em>${esc(text.starts)}</em>${startChips}<button type="button" class="chip dice" data-random>🎲 ${esc(text.random)}</button></div>` +
      `<div class="bar trail"><em>${esc(text.trail)}</em>${trail}</div>` +
      `<div class="stage${this.#still ? " still" : ""}"><div class="scene${enter ? ` ${enter}` : ""}"></div><div class="tunnel">${Array.from({ length: 7 }, (_, i) => `<b style="--i:${i}"></b>`).join("")}</div></div>` +
      `<div class="hint">${notes.map(esc).join(" · ")}</div>`;
    const stage = this.#root.querySelector(".stage");
    const box = stage.getBoundingClientRect();
    this.#width = box.width; this.#height = box.height;
    const scene = stage.querySelector(".scene");
    scene.innerHTML = this.#scene(current, nb, Math.max(360, box.width || 900), Math.max(260, box.height || 480));
    this.#describe(current, nb);
    if (enter) {
      void scene.offsetWidth; // 先落在起始状态，再过渡回原位
      scene.classList.add("enter");
      scene.classList.remove(enter);
    }
  }

  #scene(current, nb, W, H) {
    const text = this.#text;
    const types = this.#types;
    const t = types.get(current.type);
    const cx = W / 2, cy = H / 2;
    const R = Math.max(62, Math.min(125, Math.min(W, H) * 0.21));
    const rx = W / 2 - Math.min(150, Math.max(70, W * 0.11)), ry = H / 2 - 26;
    const maxPer = this.#config.maxPerGroup ?? 8;
    const groups = (nb?.groups ?? []).map((g) => {
      const sorted = g.items.slice().sort((a, b) => Number(this.#riskOf(b)) - Number(this.#riskOf(a)));
      const shown = sorted.slice(0, maxPer);
      const total = g.more ? `${PER_REL}+` : g.items.length;
      const extra = g.items.length - shown.length;
      return { ...g, shown, extra, total, risky: g.items.filter((n) => this.#riskOf(n)).length };
    });
    const weights = groups.map((g) => g.shown.length + (g.extra > 0 ? 1 : 0) + 1.4);
    const sum = weights.reduce((s, w) => s + w, 0) || 1;
    let angle = -Math.PI / 2 - (groups.length === 1 ? Math.PI / 2 : 0);
    let links = "", labels = "", orbs = "";
    groups.forEach((g, gi) => {
      const span = (Math.PI * 2 * weights[gi]) / sum;
      const slots = g.shown.length + (g.extra > 0 ? 1 : 0);
      const pad = span * (0.7 / weights[gi]);
      const mid = angle + span / 2;
      const lx = cx + (R + (rx - R) * 0.38) * Math.cos(mid), ly = cy + (R + (ry - R) * 0.38) * Math.sin(mid);
      labels += `<div class="glabel" style="left:${lx}px;top:${ly}px;color:${g.color}"><b>${esc(g.title)}</b> · ${esc(String(g.total))}${g.risky ? `<s>⚠${g.risky}</s>` : ""}</div>`;
      for (let i = 0; i < slots; i++) {
        const a = slots === 1 ? mid : angle + pad + ((span - pad * 2) * i) / (slots - 1);
        const f = slots > 4 ? (i % 2 ? 0.8 : 1) : 0.92;
        const x = cx + rx * f * Math.cos(a), y = cy + ry * f * Math.sin(a);
        const sx = cx + R * 0.8 * Math.cos(a), sy = cy + R * 0.8 * Math.sin(a);
        const inner = slots > 4 && i % 2 === 1;
        const left = inner ? " up" : Math.cos(a) < -0.15 ? " left" : "";
        if (i < g.shown.length) {
          const n = g.shown[i];
          const risky = this.#riskOf(n);
          const ot = types.get(n.type);
          const tip = [`${ot.name} · ${n.label}`, n.keyStr !== n.label ? n.keyStr : "", ...ot.extra.map((f) => (n.props[f] != null && n.props[f] !== "" ? `${f}: ${fmtVal(n.props[f])}` : "")), risky ? `⚠ ${text.risk}` : ""].filter(Boolean).join("\n");
          links += `<path class="link${risky ? " risky" : ""}" d="M${sx},${sy} Q${lx},${ly} ${x},${y}" stroke="${g.color}"/>`;
          orbs += `<button type="button" class="orb${risky ? " risky" : ""}${left}" data-orb="${gi}:${i}" style="left:${x}px;top:${y}px;--c:${g.color};--d:${(-hash(n.id) * 4).toFixed(2)}s" title="${esc(tip)}"><i></i><span>${esc(clip(n.label, 12))}</span></button>`;
        } else {
          links += `<path class="link" d="M${sx},${sy} Q${lx},${ly} ${x},${y}" stroke="${g.color}" opacity=".25"/>`;
          orbs += `<div class="orb more${left}" style="left:${x}px;top:${y}px;--c:${g.color}" title="${esc(text.moreTip(g.extra, g.shown.length))}"><i>${esc(text.more(g.extra))}</i></div>`;
        }
      }
      angle += span;
    });

    const riskyCenter = this.#riskOf(current);
    const riskyAround = groups.reduce((s, g) => s + g.risky, 0);
    const canAsk = !!this.#workshop?.ask && this.#mode === "run";
    const props = t.extra.filter((f) => { const v = fmtVal(current.props?.[f]); return v && v !== current.keyStr && v !== current.label; }).slice(0, R > 105 ? 2 : R > 85 ? 1 : 0)
      .map((f) => `<span class="prop" title="${esc(f)}">${esc(fmtVal(current.props[f]))}</span>`).join("");
    const portal = `<div class="portal${riskyCenter ? " risky" : ""}" style="left:${cx}px;top:${cy}px;width:${R * 2}px;height:${R * 2}px">` +
      `<div class="swirl s3"></div><div class="swirl"></div><div class="swirl s2"></div>` +
      `<div class="core"><small>${esc(t.name)}</small><strong title="${esc(current.label)}">${esc(clip(current.label, 22))}</strong>` +
      (current.keyStr !== current.label ? `<span class="key">${esc(current.keyStr)}</span>` : "") + props +
      (riskyCenter || riskyAround ? `<span class="bad">⚠ ${esc(riskyCenter ? text.risk : "")}${riskyCenter && riskyAround ? " · " : ""}${riskyAround ? esc(text.riskCount(riskyAround)) : ""}</span>` : "") +
      (R > 80 ? `<button type="button" class="ask" data-ask ${canAsk ? "" : `disabled title="${esc(text.askOff)}"`}>✦ ${esc(text.ask)}</button>` : "") +
      `</div></div>`;
    const status = !nb || nb.status === "loading" ? `<div class="loading">${esc(text.opening)}</div>`
      : !groups.length ? `<div class="loading">${esc(text.nothing)}</div>` : "";
    return `<svg class="links" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${links}</svg>${labels}${portal}${orbs}${status}`;
  }

  // ---------- 穿越 ----------
  async #warp(target, { back = false, origin = null } = {}) {
    if (this.#busy) return;
    this.#busy = true;
    const load = this.#workshop ? this.#ensureNeighbors(target.path[target.path.length - 1]).catch(() => null) : Promise.resolve();
    const stage = this.#root.querySelector(".stage");
    const scene = stage?.querySelector(".scene");
    if (scene && !this.#still) {
      if (origin) scene.style.transformOrigin = `${origin.x}px ${origin.y}px`;
      scene.classList.remove("enter");
      scene.classList.add(back ? "backout" : "out");
      stage.querySelector(".tunnel")?.classList.add("on");
      await Promise.all([sleep(560), Promise.race([load, sleep(1500)])]);
    }
    this.#path = target.path;
    this.#busy = false;
    this.#render(this.#still ? "" : back ? "backin" : "in");
    this.#emitSelect();
  }

  #emitSelect() {
    const n = this.#path[this.#path.length - 1];
    if (!n) return;
    this.dispatchEvent(new CustomEvent("workshop:select", { bubbles: true, composed: true, detail: { objectType: n.type, ids: [n.keyStr] } }));
  }

  #ask() {
    if (this.#mode !== "run" || !this.#workshop?.ask) return;
    const text = this.#text;
    const types = this.#types;
    const current = this.#path[this.#path.length - 1];
    const nb = this.#neighbors.get(current.id);
    const path = this.#path.map((n) => `${types.get(n.type).name}「${n.label}」`).join(" → ");
    const groups = (nb?.groups ?? []).map((g) => {
      const risky = g.items.filter((n) => this.#riskOf(n));
      const names = risky.slice(0, 5).map((n) => n.label).join("、");
      return text.groupLine(g.title, g.more ? `${PER_REL}+` : g.items.length, risky.length) + (names ? `：${names}` : "");
    }).join("；") || "—";
    const ref = (n) => ({ type: n.type, id: n.keyStr });
    const riskyObjects = (nb?.groups ?? []).flatMap((g) => g.items.filter((n) => this.#riskOf(n)));
    const objects = [...new Map([...this.#path, ...riskyObjects].map((n) => [n.id, ref(n)])).values()].slice(0, 30);
    this.#workshop.ask(text.question(path, current.label, groups), { objects })?.catch?.(() => {});
  }

  #describe(current, nb) {
    const text = this.#text;
    const types = this.#types;
    const groups = nb?.groups ?? [];
    const total = groups.reduce((s, g) => s + g.items.length, 0);
    const risky = groups.reduce((s, g) => s + g.items.filter((n) => this.#riskOf(n)).length, 0);
    const path = this.#path.map((n) => n.label).join(" → ");
    this.#workshop?.describe({
      summary: text.summary(current.label, types.get(current.type).name, path, groups.length, total, risky).slice(0, 500),
      details: {
        current: { type: current.type, key: current.keyStr, label: current.label, risk: this.#riskOf(current) },
        path: this.#path.map((n) => ({ type: n.type, key: n.keyStr, label: n.label })),
        groups: groups.map((g) => ({ relation: g.rel.id, title: g.title, count: g.items.length, more: g.more,
          risky: g.items.filter((n) => this.#riskOf(n)).slice(0, 10).map((n) => ({ key: n.keyStr, label: n.label })) })),
      },
    });
  }

  #onClick(event) {
    const el = (sel) => event.target.closest(sel);
    if (el("[data-ask]")) { if (!el("[data-ask]").disabled) this.#ask(); return; }
    const start = el("[data-start]");
    if (start) {
      const n = this.#starts(this.#types)[Number(start.dataset.start)];
      if (n) this.#warp({ path: [n] });
      return;
    }
    if (el("[data-random]")) {
      const all = this.#starts(this.#types);
      const pool = all.filter((n) => this.#riskOf(n));
      const list = pool.length ? pool : all;
      if (list.length) this.#warp({ path: [list[Math.floor(Math.random() * list.length)]] });
      return;
    }
    const step = el("[data-step]");
    if (step) {
      const i = Number(step.dataset.step);
      if (i < this.#path.length - 1) this.#warp({ path: this.#path.slice(0, i + 1) }, { back: true });
      return;
    }
    const orb = el("[data-orb]");
    if (orb) {
      const [gi, ii] = orb.dataset.orb.split(":").map(Number);
      const current = this.#path[this.#path.length - 1];
      const nb = this.#neighbors.get(current.id);
      const g = nb?.groups?.[gi];
      const sorted = g?.items.slice().sort((a, b) => Number(this.#riskOf(b)) - Number(this.#riskOf(a)));
      const n = sorted?.[ii];
      if (!n) return;
      const box = orb.getBoundingClientRect(), sbox = this.#root.querySelector(".stage").getBoundingClientRect();
      const existing = this.#path.findIndex((p) => p.id === n.id);
      const path = existing >= 0 ? this.#path.slice(0, existing + 1) : [...this.#path, n];
      this.#warp({ path }, { back: existing >= 0, origin: { x: box.left - sbox.left + box.width / 2, y: box.top - sbox.top + box.height / 2 } });
    }
  }
}

function lines(v) {
  return String(v ?? "").split(/\n|;/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#"))
    .map((l) => l.split("|").map((x) => x.trim()));
}
// 接近红色的颜色留给风险，不用作对象类颜色。
function reddish(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex ?? "").trim());
  if (!m) return false;
  const n = parseInt(m[1], 16), r = (n >> 16) / 255, g = ((n >> 8) & 255) / 255, b = (n & 255) / 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  if (d < 0.25 || max !== r) return false;
  const h = (((g - b) / d) % 6) * 60;
  return h < 22 || h > 330;
}
function str(v) { return v === undefined || v === null ? "" : String(v).trim(); }
function day(v) { const s = str(v); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : ""; }
function fmtVal(v) { const s = str(v); return /^\d{4}-\d{2}-\d{2}T/.test(s) ? s.slice(0, 10) : /^-?\d+\.\d{4,}$/.test(s) ? String(Number(s)) : s; }
function hash(s) { let h = 2166136261; for (const ch of String(s)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return ((h >>> 0) % 1000) / 1000; }
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
function clip(value, n) { const s = String(value); return s.length > n ? `${s.slice(0, n - 1)}…` : s; }

customElements.define("scm-relation-portal", RelationPortalElement);
