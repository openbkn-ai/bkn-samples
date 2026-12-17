// 风险传导流：Workshop 自定义组件。原生自定义元素 + Shadow DOM，不依赖任何库。
// 以一个“锚点”（如产品）为中心画四列流向图：上游来源（如供应商）→ 构成件（如物料）→ 锚点 → 下游去向（如客户）。
// - 下游来自组件的数据源（随页面筛选与基准日期），风险取数据源里的风险列（如 App Spec 的计算列）。
// - 构成件与上游用只读 Cypher 按锚点现查；上游风险用通用的“到期未完成”检查（到期日早于基准日期且完成量小于计划量）。
// 组件只做通用的汇总、布局、动画与追溯；哪些行算风险由数据源与配置项决定，不写死任何对象类和属性名。

const TEXT = {
  "zh-CN": {
    missing: "数据源缺少字段：",
    empty: "数据源里没有记录",
    loading: "正在读取上游链路…",
    upFailed: "未能读取上游链路：",
    noStructure: "未配置构成关系，只显示下游",
    truncated: "部分结果只读到前 5000 行",
    other: (n) => `其他 ${n} 项`,
    lines: "记录",
    risk: "风险",
    overdueUp: "上游逾期",
    overdueDown: "下游风险",
    affected: "受影响",
    ask: "问 AI 根因",
    askAll: "问 AI：风险从哪来",
    clear: "取消选中",
    askOff: "预览与设计时不能提问",
    hint: "点节点追溯上下游链路",
    calm: "按当前基准日期，这条链路上没有风险",
    asOf: "基准日期",
    share: "占比",
    due: "到期",
    gap: "未完成",
    upRisk: (n, parts, sources, pt, st) => `${n} 条记录到期未完成（${pt || "构成件"}：${parts}；${st || "来源"}：${sources}）`,
    downRisk: (n, targets, tt) => `${n} 条记录有风险（${tt || "去向"}：${targets}）`,
    more: (list, n) => `${list} 等 ${n} 个`,
    question: (anchor, up, down, scope) =>
      `请对「${anchor}」做风险根因分析${scope ? `（聚焦：${scope}）` : ""}。` +
      (up ? `上游：${up}。` : "") + (down ? `下游：${down}。` : "") +
      "请说明风险从哪里传导而来、影响哪些订单与客户，并给出按优先级排序的处置建议。",
    summary: (anchor, up, down, parts, sources, targets) =>
      `风险传导流：锚点「${anchor}」，上游 ${sources} 个来源、${parts} 个构成件、下游 ${targets} 个去向；上游逾期 ${up} 条，下游风险 ${down} 条。`,
  },
  "en-US": {
    missing: "The source is missing fields: ",
    empty: "No records in the source",
    loading: "Reading the upstream chain…",
    upFailed: "Could not read the upstream chain: ",
    noStructure: "No structure configured; showing downstream only",
    truncated: "Some results were cut to the first 5000 rows",
    other: (n) => `${n} more`,
    lines: "Records",
    risk: "At risk",
    overdueUp: "Upstream overdue",
    overdueDown: "Downstream at risk",
    affected: "affected",
    ask: "Ask AI for root cause",
    askAll: "Ask AI: where does the risk come from",
    clear: "Clear",
    askOff: "Asking is off in design and preview",
    hint: "Click a node to trace its chain",
    calm: "No risk on this chain as of the base date",
    asOf: "As of",
    share: "Share",
    due: "Due",
    gap: "Open",
    upRisk: (n, parts, sources, pt, st) => `${n} records past due and unfinished (${pt || "parts"}: ${parts}; ${st || "sources"}: ${sources})`,
    downRisk: (n, targets, tt) => `${n} records at risk (${tt || "targets"}: ${targets})`,
    more: (list, n) => `${list} and ${n - 5} more`,
    question: (anchor, up, down, scope) =>
      `Analyze the root cause of risk for "${anchor}"${scope ? ` (focus: ${scope})` : ""}. ` +
      (up ? `Upstream: ${up}. ` : "") + (down ? `Downstream: ${down}. ` : "") +
      "Explain where the risk comes from, which orders and customers it reaches, and suggest prioritized actions.",
    summary: (anchor, up, down, parts, sources, targets) =>
      `Risk flow for "${anchor}": ${sources} sources, ${parts} parts, ${targets} targets; ${up} upstream overdue, ${down} downstream at risk.`,
  },
};

const STYLE = `
:host { display: block; height: 100%; color: var(--workshop-color-text, #1f2329);
  font-family: var(--workshop-font-family, system-ui, sans-serif); font-size: var(--workshop-font-size, 13px);
  --rf-risk: var(--workshop-color-danger, #ff5470); }
.root { height: 100%; box-sizing: border-box; padding: 6px 8px; display: flex; flex-direction: column; gap: 6px; }
.bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.chip { all: unset; cursor: pointer; padding: 3px 10px; border-radius: 999px; font-size: 12px; line-height: 18px;
  border: 1px solid var(--workshop-color-border, #dfe5ec); color: var(--workshop-color-text-muted, #646a73);
  max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: inline-flex; gap: 4px; align-items: center; }
.chip:hover, .chip:focus-visible { border-color: var(--workshop-color-primary, #1f6feb); }
.chip[aria-pressed="true"] { color: var(--workshop-color-primary, #1f6feb); border-color: var(--workshop-color-primary, #1f6feb);
  background: color-mix(in srgb, var(--workshop-color-primary, #1f6feb) 14%, transparent);
  box-shadow: 0 0 12px color-mix(in srgb, var(--workshop-color-primary, #1f6feb) 35%, transparent); }
.chip b { font-weight: 600; }
.chip i { font-style: normal; width: 6px; height: 6px; border-radius: 50%; background: var(--rf-risk); box-shadow: 0 0 6px var(--rf-risk); }
.kpis { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: baseline; }
.kpi { display: flex; gap: 6px; align-items: baseline; color: var(--workshop-color-text-muted, #646a73); font-size: 12px; }
.kpi strong { font-size: 18px; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--workshop-color-text, #1f2329); }
.kpi.hot strong { color: var(--rf-risk); text-shadow: 0 0 10px color-mix(in srgb, var(--rf-risk) 55%, transparent); }
.kpi.calm strong { color: var(--workshop-color-success, #2ea043); }
.spacer { flex: 1; }
.btn { all: unset; cursor: pointer; font-size: 12px; padding: 3px 10px; border-radius: var(--workshop-radius, 4px);
  border: 1px solid color-mix(in srgb, var(--rf-risk) 60%, transparent); color: var(--rf-risk);
  background: color-mix(in srgb, var(--rf-risk) 10%, transparent); }
.btn:hover, .btn:focus-visible { background: color-mix(in srgb, var(--rf-risk) 22%, transparent); }
.btn.ghost { border-color: var(--workshop-color-border, #dfe5ec); color: var(--workshop-color-text-muted, #646a73); background: none; }
.btn[disabled] { opacity: .45; cursor: not-allowed; }
.hint { color: var(--workshop-color-text-muted, #646a73); font-size: 12px; }
.chart { flex: 1; min-height: 0; position: relative; }
svg { display: block; width: 100%; height: 100%; overflow: visible; }
.colTitle { font-size: 11px; letter-spacing: .08em; fill: var(--workshop-color-text-muted, #646a73); }
.colLine { stroke: var(--workshop-color-border, #dfe5ec); stroke-dasharray: 2 4; opacity: .6; }
.link { fill-opacity: .22; transition: fill-opacity .15s; }
.link:hover { fill-opacity: .42; }
.link.risk { fill: var(--rf-risk); fill-opacity: .5; animation: pulse 1.6s ease-in-out infinite; }
.node rect { cursor: pointer; }
.node.risky rect.body { stroke: var(--rf-risk); stroke-width: 1.5; filter: url(#rf-glow); }
.node text { font-size: 11px; fill: var(--workshop-color-text, #1f2329); pointer-events: none;
  paint-order: stroke; stroke: var(--workshop-color-surface, #fff); stroke-width: 3px; stroke-linejoin: round; }
.node text.sub { fill: var(--workshop-color-text-muted, #646a73); font-size: 10px; }
.node text.bad { fill: var(--rf-risk); }
.core text.big { font-size: 13px; font-weight: 600; stroke: none; }
.core .badge { cursor: pointer; }
.core .badge rect { fill: color-mix(in srgb, var(--workshop-color-surface, #fff) 88%, transparent); stroke: var(--workshop-color-primary, #1f6feb); stroke-width: 1;
  filter: drop-shadow(0 0 8px color-mix(in srgb, var(--workshop-color-primary, #1f6feb) 55%, transparent)); }
.core.risky .badge rect { stroke: var(--rf-risk); filter: drop-shadow(0 0 10px color-mix(in srgb, var(--rf-risk) 60%, transparent)); }
.core .badge text { stroke: none; }
.core.risky .badge rect { animation: beat 1.6s ease-in-out infinite; }
.p { pointer-events: none; }
.dim .link:not(.on) { fill-opacity: .04; }
.dim .link.risk:not(.on) { fill-opacity: .08; animation: none; }
.dim .node:not(.on) { opacity: .25; }
.dim .p:not(.on) { display: none; }
.dim .link.on { fill-opacity: .5; }
.dim .link.risk.on { fill-opacity: .8; }
.panel.left { right: auto; left: 6px; }
.panel { position: absolute; right: 6px; bottom: 6px; width: min(340px, 46%); max-height: 70%; overflow: auto; box-sizing: border-box;
  padding: 10px 12px; border-radius: var(--workshop-radius, 6px); border: 1px solid var(--workshop-color-border, #dfe5ec);
  background: color-mix(in srgb, var(--workshop-color-surface, #fff) 92%, transparent); backdrop-filter: blur(6px);
  box-shadow: 0 6px 24px rgba(0,0,0,.25); display: flex; flex-direction: column; gap: 6px; }
.panel h4 { margin: 0; font-size: 13px; display: flex; gap: 8px; align-items: baseline; }
.panel h4 small { color: var(--workshop-color-text-muted, #646a73); font-weight: 400; font-size: 11px; }
.panel ul { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 3px; }
.panel li { font-size: 12px; display: flex; gap: 6px; justify-content: space-between; }
.panel li span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.panel li .bad { color: var(--rf-risk); white-space: nowrap; }
.panel .row { display: flex; gap: 6px; flex-wrap: wrap; }
@keyframes pulse { 0%, 100% { fill-opacity: .35; } 50% { fill-opacity: .75; } }
@keyframes beat { 0%, 100% { stroke-width: 1; } 50% { stroke-width: 2.5; } }
.still .link.risk, .still .core .badge rect { animation: none; }
`;

const FALLBACK = { primary: "#3fd5ff", accent: "#a493ff", info: "#5b8cff", success: "#2ee6b6", danger: "#ff5470" };
const ID = /^[A-Za-z_][A-Za-z0-9_]*$/;
const CAP = 5000;

class RiskFlowElement extends HTMLElement {
  #config = {};
  #data = null;
  #locale = "zh-CN";
  #mode = "run";
  #workshop = null;
  #colors = FALLBACK;
  #anchor = null;
  #focus = null;
  #upstream = new Map(); // 锚点+配置 → { status, parts, partLabels, supply, truncated, error }
  #graph = null;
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

  set config(value) { this.#config = value ?? {}; this.#render(); }
  set data(value) { this.#data = value; this.#render(); }
  set locale(value) { this.#locale = TEXT[value] ? value : "zh-CN"; this.#render(); }
  set mode(value) { this.#mode = value ?? "run"; this.#render(); }
  set workshop(value) { this.#workshop = value; this.#render(); }
  set variables(_value) {}
  set theme(value) {
    const t = value ?? {};
    this.#colors = {
      primary: t.colorPrimary || FALLBACK.primary,
      accent: t.colorAccent || FALLBACK.accent,
      info: t.colorInfo || FALLBACK.info,
      success: t.colorSuccess || FALLBACK.success,
      danger: t.colorDanger || FALLBACK.danger,
    };
    this.#render();
  }

  connectedCallback() {
    this.#resize = new ResizeObserver(() => {
      const box = this.#root.querySelector(".chart")?.getBoundingClientRect();
      if (!box) return;
      if (Math.abs(box.width - this.#width) > 2 || Math.abs(box.height - this.#height) > 2) this.#render();
    });
    this.#resize.observe(this);
    this.#render();
  }

  disconnectedCallback() { this.#resize?.disconnect(); }

  get #text() { return TEXT[this.#locale]; }

  get #titles() {
    const c = this.#config;
    return { source: c.titleSource ?? "", part: c.titlePart ?? "", anchor: c.titleAnchor ?? "", target: c.titleTarget ?? "" };
  }

  get #still() {
    if (this.#config.animate === false) return true;
    try { return globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false; } catch { return false; }
  }

  // ---------- 下游（数据源） ----------
  #downstream() {
    const roles = this.#config.fieldRoles ?? {};
    const keys = new Set((this.#data?.fields ?? []).map((f) => f.key));
    const missing = ["anchor", "target"].filter((r) => !roles[r] || !keys.has(roles[r]));
    if (missing.length) return { missing };
    const riskValues = new Set(list(this.#config.riskValues));
    const rows = (this.#data?.rows ?? []).map((row) => {
      const v = roles.value ? Number(row[roles.value]) : 1;
      return {
        anchor: str(row[roles.anchor]),
        anchorLabel: roles.anchorLabel ? str(row[roles.anchorLabel]) : "",
        target: str(row[roles.target]),
        value: Number.isFinite(v) ? v : 0,
        risk: roles.risk ? riskValues.has(str(row[roles.risk])) : false,
        riskLabel: roles.risk ? str(row[roles.risk]) : "",
        object: row._object ?? null,
      };
    }).filter((r) => r.anchor && r.target);
    return { rows };
  }

  #anchors(rows) {
    const map = new Map();
    for (const r of rows) {
      const a = map.get(r.anchor) ?? { key: r.anchor, label: "", value: 0, risk: 0 };
      if (!a.label && r.anchorLabel) a.label = r.anchorLabel;
      a.value += r.value;
      if (r.risk) a.risk += 1;
      map.set(r.anchor, a);
    }
    const topN = this.#config.topN ?? 6;
    return [...map.values()].sort((a, b) => b.value - a.value).slice(0, topN).map((a, i) => ({ ...a, rank: i + 1 }));
  }

  // ---------- 上游（只读 Cypher） ----------
  #upKey(anchor) {
    const c = this.#config;
    return JSON.stringify([anchor, c.structureObjectType, c.structureRootField, c.structurePartField, c.structurePartLabelField,
      c.supplyObjectType, c.supplyPartField, c.supplySourceField, c.supplyKeyField, c.supplyDueField, c.supplyDoneField,
      c.supplyPlanField, c.supplyOpenField]);
  }

  async #loadUpstream(anchor) {
    const c = this.#config;
    const key = this.#upKey(anchor);
    if (this.#upstream.has(key) || !this.#workshop) return;
    const okStructure = [c.structureObjectType, c.structureRootField, c.structurePartField].every((v) => v && ID.test(v))
      && (!c.structurePartLabelField || ID.test(c.structurePartLabelField));
    if (!okStructure) { this.#upstream.set(key, { status: "none" }); return; }
    const entry = { status: "loading" };
    this.#upstream.set(key, entry);
    try {
      const label = c.structurePartLabelField ? `, o.${c.structurePartLabelField} AS label` : "";
      const s = await this.#workshop.query({
        kind: "cypher",
        statement: `MATCH (o:${c.structureObjectType}) WHERE o.${c.structureRootField} = $anchor RETURN DISTINCT o.${c.structurePartField} AS part${label} LIMIT ${CAP}`,
        params: { anchor },
      });
      const partLabels = new Map();
      for (const row of s?.rows ?? []) {
        const p = str(row.part);
        if (p && p !== anchor && !partLabels.has(p)) partLabels.set(p, str(row.label) || p);
      }
      entry.partLabels = partLabels;
      entry.truncated = !!s?.truncated;
      entry.supply = null;
      const fields = { src: c.supplySourceField, part: c.supplyPartField, key: c.supplyKeyField, due: c.supplyDueField,
        done: c.supplyDoneField, plan: c.supplyPlanField, open: c.supplyOpenField };
      const okSupply = c.supplyObjectType && ID.test(c.supplyObjectType) && fields.src && fields.part
        && Object.values(fields).every((v) => !v || ID.test(v));
      if (okSupply && partLabels.size) {
        const ret = Object.entries(fields).filter(([, v]) => v).map(([k, v]) => `o.${v} AS ${k}`).join(", ");
        const r = await this.#workshop.query({
          kind: "cypher",
          statement: `MATCH (o:${c.supplyObjectType}) WHERE o.${fields.part} IN $parts RETURN ${ret} LIMIT ${CAP}`,
          params: { parts: [...partLabels.keys()] },
        });
        entry.supply = (r?.rows ?? []).map((row) => ({
          src: str(row.src), part: str(row.part), key: row.key === undefined || row.key === null ? "" : String(row.key),
          due: str(row.due), done: Number(row.done), plan: Number(row.plan), open: str(row.open),
        })).filter((row) => row.src && row.part);
        entry.truncated ||= !!r?.truncated;
      }
      entry.status = "ok";
    } catch (error) {
      entry.status = "failed";
      entry.error = error?.message || String(error);
    }
    this.#render();
  }

  // 通用的“到期未完成”：到期日早于基准日期、完成量小于计划量；配了“未关闭”条件时只看未关闭的记录。
  #supplyOverdue(row, asOfDay) {
    const c = this.#config;
    if (!c.supplyDueField || !row.due || !asOfDay) return false;
    if (c.supplyOpenField) {
      const open = new Set(list(c.supplyOpenValues));
      if (open.size && !open.has(row.open)) return false;
    }
    if (c.supplyDoneField && c.supplyPlanField && Number.isFinite(row.done) && Number.isFinite(row.plan) && row.done >= row.plan) return false;
    return day(row.due) < asOfDay;
  }

  // ---------- 组图 ----------
  #build(anchor, downRows, up) {
    const text = this.#text;
    const asOfDay = day(this.#data?.asOf) || day(new Date().toISOString());
    const maxPer = this.#config.maxPerColumn ?? 12;
    const columns = []; // 每列 Map id → node
    const hops = []; // 每段 Map "a>b" → link
    const node = (col, id, name) => {
      let n = columns[col].get(id);
      if (!n) { n = { id: `${col}|${id}`, key: id, name: name || id, col, value: 0, risk: 0, records: [] }; columns[col].set(id, n); }
      return n;
    };
    const link = (h, a, b, v, r) => {
      const k = `${a.id}>${b.id}`;
      const l = hops[h].get(k) ?? { source: a, target: b, value: 0, risk: 0 };
      l.value += v; l.risk += r;
      hops[h].set(k, l);
    };

    const anchorLabel = downRows.find((r) => r.anchor === anchor && r.anchorLabel)?.anchorLabel || anchor;
    const hasParts = up?.status === "ok" && up.partLabels?.size;
    const hasSupply = hasParts && up.supply?.length;
    const layout = hasSupply ? ["source", "part", "anchor", "target"] : hasParts ? ["part", "anchor", "target"] : ["anchor", "target"];
    for (let i = 0; i < layout.length; i++) columns.push(new Map());
    for (let i = 0; i < layout.length - 1; i++) hops.push(new Map());
    const colOf = (role) => layout.indexOf(role);
    const center = node(colOf("anchor"), anchor, anchorLabel);

    if (hasSupply) {
      for (const row of up.supply) {
        if (!up.partLabels.has(row.part)) continue;
        const bad = this.#supplyOverdue(row, asOfDay) ? 1 : 0;
        const s = node(colOf("source"), row.src, row.src);
        const p = node(colOf("part"), row.part, up.partLabels.get(row.part));
        s.value += 1; s.risk += bad; p.value += 1; p.risk += bad;
        link(0, s, p, 1, bad);
        link(1, p, center, 1, bad);
        const rec = { kind: "supply", key: row.key, src: row.src, part: p.name, due: day(row.due), gap: Number.isFinite(row.plan) && Number.isFinite(row.done) ? row.plan - row.done : null, bad: !!bad };
        s.records.push(rec); p.records.push(rec);
        if (bad) center.records.push(rec);
      }
    } else if (hasParts) {
      for (const [code, label] of up.partLabels) {
        const p = node(0, code, label);
        p.value += 1;
        link(0, p, center, 1, 0);
      }
    }
    const dh = colOf("anchor");
    for (const r of downRows) {
      if (r.anchor !== anchor) continue;
      const t = node(colOf("target"), r.target, r.target);
      const bad = r.risk ? r.value || 1 : 0;
      t.value += r.value; t.risk += r.risk ? 1 : 0;
      link(dh, center, t, r.value, bad);
      const rec = { kind: "down", object: r.object, target: r.target, value: r.value, label: r.riskLabel, bad: r.risk };
      t.records.push(rec);
      if (r.risk) center.records.push(rec);
    }

    // 每列超出上限时，风险优先、再按流量保留，其余合并为“其他”。
    const remap = new Map();
    const cols = columns.map((col, ci) => {
      let list = [...col.values()];
      if (list[0] === center) return list;
      list.sort((a, b) => b.risk - a.risk || b.value - a.value);
      if (list.length > maxPer) {
        const keep = list.slice(0, maxPer - 1), rest = list.slice(maxPer - 1);
        const other = { id: `${ci}|__other__`, key: "", name: text.other(rest.length), col: ci, value: 0, risk: 0, records: [], other: true };
        for (const n of rest) { other.value += n.value; other.risk += n.risk; remap.set(n.id, other); other.records.push(...n.records); }
        list = keep.concat(other);
      }
      return list;
    });
    const links = hops.map((hop) => {
      const merged = new Map();
      for (const l of hop.values()) {
        const a = remap.get(l.source.id) ?? l.source, b = remap.get(l.target.id) ?? l.target;
        const k = `${a.id}>${b.id}`;
        const m = merged.get(k) ?? { source: a, target: b, value: 0, risk: 0, hop: a.col };
        m.value += l.value; m.risk += l.risk;
        merged.set(k, m);
      }
      return [...merged.values()].filter((l) => l.value > 0);
    });

    const upBad = hasSupply ? up.supply.filter((r) => up.partLabels.has(r.part) && this.#supplyOverdue(r, asOfDay)) : [];
    const downAll = downRows.filter((r) => r.anchor === anchor);
    const downBad = downAll.filter((r) => r.risk);
    center.risk = upBad.length + downBad.length;
    return {
      anchor: center, layout, columns: cols, links, asOfDay,
      stats: {
        upBad: upBad.length,
        badParts: new Set(upBad.map((r) => r.part)).size,
        badSources: new Set(upBad.map((r) => r.src)).size,
        downBad: downBad.length,
        badTargets: new Set(downBad.map((r) => r.target)).size,
        parts: hasParts ? up.partLabels.size : 0,
        sources: hasSupply ? new Set(up.supply.map((r) => r.src)).size : 0,
        targets: new Set(downAll.map((r) => r.target)).size,
      },
    };
  }

  // ---------- 布局 ----------
  #layout(graph, width, height) {
    const { columns, links } = graph;
    const top = 22, gap = 5, nodeW = 8, coreW = 14;
    const labelRoom = Math.min(160, Math.max(90, width * 0.15));
    const left = labelRoom, right = labelRoom;
    const step = columns.length > 1 ? (width - left - right - nodeW) / (columns.length - 1) : 0;
    const usableH = Math.max(40, height - top - 4);
    // 每段按自己的总量归一，不同单位的段落可以并排。
    const totals = links.map((hop) => hop.reduce((s, l) => s + l.value, 0) || 1);
    for (const col of columns) for (const n of col) { n.inS = 0; n.outS = 0; }
    links.forEach((hop, h) => hop.forEach((l) => {
      l.share = l.value / totals[h];
      l.riskShare = l.risk / totals[h];
      l.source.outS += l.share; l.target.inS += l.share;
    }));
    for (const col of columns) for (const n of col) n.size = Math.max(n.inS, n.outS, 0.0001);
    const k = Math.min(...columns.map((col) => (usableH - gap * (col.length - 1)) / col.reduce((s, n) => s + n.size, 0)));
    const scale = Math.max(0.5, k);
    // 列内排序：锚点所在列不动；锚点左侧按右邻位置（重心）排，右侧按风险与流量。
    const ci = graph.layout.indexOf("anchor");
    const place = (col, x) => {
      const total = col.reduce((s, n) => s + n.size * scale, 0) + gap * (col.length - 1);
      let y = top + Math.max(0, (usableH - total) / 2);
      for (const n of col) { n.x = x; n.y = y; n.h = Math.max(2, n.size * scale); y += n.h + gap; n.inY = n.y; n.outY = n.y; }
    };
    const order = (col) => col.sort((a, b) => (a.other ? 1 : 0) - (b.other ? 1 : 0) || b.risk - a.risk || b.size - a.size);
    columns.forEach((col, i) => { if (i !== ci) order(col); });
    for (let i = ci; i < columns.length; i++) place(columns[i], left + i * step);
    for (let i = ci - 1; i >= 0; i--) {
      const col = columns[i];
      const y = new Map();
      for (const l of links[i]) {
        const c = l.target.y + l.target.h / 2;
        const cur = y.get(l.source.id) ?? { s: 0, w: 0 };
        cur.s += c * l.value; cur.w += l.value;
        y.set(l.source.id, cur);
      }
      if (i === ci - 1) order(col);
      else col.sort((a, b) => (a.other ? 1 : 0) - (b.other ? 1 : 0) || (y.get(a.id)?.s / y.get(a.id)?.w || 0) - (y.get(b.id)?.s / y.get(b.id)?.w || 0));
      place(col, left + i * step);
    }
    const anchorNode = graph.anchor;
    anchorNode.w = coreW;
    anchorNode.x -= (coreW - nodeW) / 2;
    for (const hop of links) {
      for (const l of [...hop].sort((a, b) => a.target.y - b.target.y)) { l.w = Math.max(0.6, l.share * scale); l.sy = l.source.outY; l.source.outY += l.w; }
      for (const l of [...hop].sort((a, b) => a.source.y - b.source.y)) { l.ty = l.target.inY; l.target.inY += l.w; }
      for (const l of hop) l.rw = l.risk > 0 ? Math.max(1.2, Math.min(l.w, l.riskShare * scale)) : 0;
    }
    return { nodeW, top, step, left, labelRoom };
  }

  #colColor(role) {
    const c = this.#colors;
    return { source: c.accent, part: c.info, anchor: c.primary, target: c.success }[role] ?? c.primary;
  }

  // ---------- 绘制 ----------
  #render() {
    if (!this.isConnected) return;
    const text = this.#text;
    const { rows, missing } = this.#downstream();
    if (missing) { this.#root.innerHTML = `<div class="hint">${text.missing}${missing.join("、")}</div>`; return; }
    if (!rows.length) {
      this.#root.innerHTML = `<div class="hint">${text.empty}</div>`;
      this.#workshop?.describe({ summary: text.empty });
      return;
    }
    const anchors = this.#anchors(rows);
    if (!anchors.some((a) => a.key === this.#anchor)) { this.#anchor = anchors[0]?.key ?? null; this.#focus = null; }
    const upKey = this.#upKey(this.#anchor);
    if (!this.#upstream.has(upKey)) this.#loadUpstream(this.#anchor); // 同步部分先登记“读取中”或“未配置”
    const up = this.#upstream.get(upKey);
    const graph = this.#build(this.#anchor, rows, up);
    this.#graph = graph;
    const st = graph.stats;
    const hot = st.upBad + st.downBad > 0;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const canAsk = !!this.#workshop?.ask && this.#mode === "run";

    const names = new Map();
    for (const a of anchors) names.set(a.label || a.key, (names.get(a.label || a.key) ?? 0) + 1);
    const chips = anchors.map((a) => {
      const base = a.label || a.key;
      const label = names.get(base) > 1 ? `${clip(base, 8)} ${a.key}` : base;
      return `<button type="button" class="chip" data-anchor="${esc(a.key)}" aria-pressed="${a.key === this.#anchor}" title="${esc(`${label}（${a.key}）· ${fmt.format(a.value)}`)}"><b>#${a.rank}</b>${esc(clip(label, 20))}${a.risk ? "<i></i>" : ""}</button>`;
    }).join("");
    const kpi = (label, value, cls, sub = "") => `<span class="kpi ${cls}"><span>${esc(label)}</span><strong>${fmt.format(value)}</strong>${sub ? `<span>${esc(sub)}</span>` : ""}</span>`;
    const kpis = [
      graph.layout.includes("source") ? kpi(text.overdueUp, st.upBad, st.upBad ? "hot" : "calm", st.upBad ? `${st.badSources} → ${st.badParts}` : "") : "",
      kpi(text.overdueDown, st.downBad, st.downBad ? "hot" : "calm", st.downBad ? `${st.badTargets} ${text.affected}` : ""),
      `<span class="kpi"><span>${esc(text.asOf)}</span><span>${esc(graph.asOfDay)}</span></span>`,
    ].join("");
    const notes = [];
    if (up?.status === "loading" || (!up && this.#workshop)) notes.push(text.loading);
    if (up?.status === "failed") notes.push(text.upFailed + up.error);
    if (up?.status === "none") notes.push(text.noStructure);
    if (up?.truncated || this.#data?.truncated) notes.push(text.truncated);
    if (!hot && up?.status === "ok") notes.push(text.calm);
    notes.push(text.hint);
    const askAll = hot ? `<button type="button" class="btn" data-ask="all" ${canAsk ? "" : `disabled title="${esc(text.askOff)}"`}>✦ ${esc(text.askAll)}</button>` : "";

    this.#root.innerHTML = `<div class="bar">${chips}</div><div class="kpis">${kpis}<span class="spacer"></span>${askAll}</div><div class="chart"></div><div class="hint">${notes.map(esc).join(" · ")}</div>`;
    const chart = this.#root.querySelector(".chart");
    const box = chart.getBoundingClientRect();
    this.#width = box.width; this.#height = box.height;
    const width = Math.max(320, box.width || 900);
    const height = Math.max(160, box.height || 360);
    const { nodeW, top, labelRoom } = this.#layout(graph, width, height);
    chart.innerHTML = this.#svg(graph, width, height, nodeW, top, Math.max(6, Math.floor((labelRoom - 26) / 12))) + this.#panel(graph, canAsk);
    this.#describe(graph);
  }

  #svg(graph, width, height, nodeW, top, maxChars = 16) {
    const text = this.#text;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const still = this.#still;
    const focus = this.#focus ? this.#chain(graph, this.#focus) : null;
    const titles = this.#titles;
    const roleColor = graph.layout.map((r) => this.#colColor(r));
    const risk = this.#colors.danger;

    const defs = [`<filter id="rf-glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>`];
    graph.links.forEach((_, h) => {
      const x0 = graph.columns[h][0]?.x ?? 0, x1 = graph.columns[h + 1][0]?.x ?? width;
      defs.push(`<linearGradient id="rf-g${h}" gradientUnits="userSpaceOnUse" x1="${x0}" x2="${x1}" y1="0" y2="0"><stop offset="0" stop-color="${roleColor[h]}"/><stop offset="1" stop-color="${roleColor[h + 1]}"/></linearGradient>`);
    });

    const heads = graph.columns.map((col, i) => {
      const x = (col[0]?.x ?? 0) + (col[0]?.w ?? nodeW) / 2;
      const role = graph.layout[i];
      const label = titles[role] || "";
      return `<line class="colLine" x1="${x}" x2="${x}" y1="${top - 4}" y2="${height}"/>` +
        (label ? `<text class="colTitle" x="${x}" y="11" text-anchor="middle">${esc(label)} · ${col.filter((n) => !n.other).length}${col.some((n) => n.other) ? "+" : ""}</text>` : "");
    }).join("");

    const band = (l, y0, y1, w) => {
      const x0 = l.source.x + (l.source.w ?? nodeW), x1 = l.target.x, xm = (x0 + x1) / 2;
      return `M${x0},${y0}C${xm},${y0} ${xm},${y1} ${x1},${y1}L${x1},${y1 + w}C${xm},${y1 + w} ${xm},${y0 + w} ${x0},${y0 + w}Z`;
    };
    const center = (l, y0, y1) => {
      const x0 = l.source.x + (l.source.w ?? nodeW), x1 = l.target.x, xm = (x0 + x1) / 2;
      return `M${x0},${y0}C${xm},${y0} ${xm},${y1} ${x1},${y1}`;
    };
    let linkSvg = "", particles = "";
    let budget = 240;
    const all = graph.links.flat().sort((a, b) => b.risk - a.risk || b.share - a.share);
    for (const l of all) {
      const on = focus && focus.has(l.source.id) && focus.has(l.target.id) ? " on" : "";
      const tip = `${l.source.name} → ${l.target.name}\n${text.lines} ${fmt.format(l.value)}${l.risk ? ` · ${text.risk} ${fmt.format(l.risk)}` : ""}`;
      linkSvg += `<path class="link${on}" d="${band(l, l.sy + l.rw, l.ty + l.rw, l.w - l.rw)}" fill="url(#rf-g${l.hop})"><title>${esc(tip)}</title></path>`;
      if (l.rw) linkSvg += `<path class="link risk${on}" d="${band(l, l.sy, l.ty, l.rw)}"><title>${esc(tip)}</title></path>`;
      if (still || budget <= 0) continue;
      // 光点：风险段更快、更亮；数量按流量，有总上限。
      const emit = (n, y0, w, color, dur, r) => {
        for (let i = 0; i < n && budget > 0; i++, budget--) {
          const f = (i + 0.5) / n;
          const jitter = w > 3 ? (hash(`${l.source.id}${l.target.id}${i}`) - 0.5) * w * 0.7 : 0;
          const path = center(l, y0 + w / 2 + jitter, (y0 - l.sy + l.ty) + w / 2 + jitter);
          particles += `<circle class="p${on}" r="${r}" fill="${color}" opacity="0"><animateMotion dur="${dur}s" begin="${(-f * dur).toFixed(2)}s" repeatCount="indefinite" path="${path}"/><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.15;.85;1" dur="${dur}s" begin="${(-f * dur).toFixed(2)}s" repeatCount="indefinite"/></circle>`;
        }
      };
      if (l.rw) emit(Math.min(5, Math.max(2, Math.round(l.riskShare * 40))), l.sy, l.rw, risk, 1.5 + hash(l.source.id) * 0.4, 2.2);
      const nw = l.w - l.rw;
      if (nw > 0.8) emit(Math.min(3, Math.max(1, Math.round(l.share * 24))), l.sy + l.rw, nw, roleColor[l.hop + 1], 3.2 + hash(l.target.id) * 1.2, 1.5);
    }

    const last = graph.columns.length - 1;
    const lastLabel = new Map(); // 列 → 上一个标签的 y，间距不足 12px 的标签不画（悬停仍可看）
    const nodeSvg = graph.columns.flat().map((n) => {
      const isCore = n === graph.anchor;
      const w = n.w ?? nodeW;
      const on = focus?.has(n.id) ? " on" : "";
      const risky = n.risk > 0 ? " risky" : "";
      const color = n.other ? "var(--workshop-color-text-muted, #8a97a8)" : roleColor[n.col];
      const tip = [n.name, n.key && n.key !== n.name ? n.key : "", `${text.lines} ${fmt.format(n.value)}`, n.risk ? `${text.risk} ${fmt.format(n.risk)}` : ""].filter(Boolean).join("\n");
      if (isCore) {
        const cx = n.x + w / 2, cy = n.y + n.h / 2;
        const name = clip(n.name, 20);
        const bw = Math.max(96, [...name].reduce((s2, ch) => s2 + (ch.charCodeAt(0) > 255 ? 13 : 7.5), 0) + 24);
        const bh = n.risk ? 40 : 26;
        return `<g class="node core${risky}${on}" data-node="${esc(n.id)}">` +
          `<rect class="body" x="${n.x}" y="${n.y}" width="${w}" height="${n.h}" rx="3" fill="${color}" filter="url(#rf-glow)"><title>${esc(tip)}</title></rect>` +
          `<g class="badge"><rect x="${cx - bw / 2}" y="${cy - bh / 2}" width="${bw}" height="${bh}" rx="${bh / 2}"/>` +
          `<text class="big" x="${cx}" y="${cy - (n.risk ? 7 : 0)}" dy="0.35em" text-anchor="middle">${esc(name)}</text>` +
          (n.risk ? `<text class="bad" x="${cx}" y="${cy + 9}" dy="0.35em" text-anchor="middle">⚠ ${esc(text.risk)} ${fmt.format(n.risk)}</text>` : "") + `</g></g>`;
      }
      const toLeft = n.col === 0 || (n.col < graph.layout.indexOf("anchor"));
      const tx = n.col === last ? n.x + w + 5 : toLeft ? n.x - 5 : n.x + w + 5;
      const anchorAttr = n.col === last || !toLeft ? "start" : "end";
      const ly = n.y + n.h / 2;
      const show = ly - (lastLabel.get(n.col) ?? -99) >= 12;
      if (show) lastLabel.set(n.col, ly);
      const mark = n.risk ? `⚠${fmt.format(n.risk)} ` : "";
      const label = show ? `<text class="${n.risk ? "bad" : ""}" x="${tx}" y="${ly}" dy="0.35em" text-anchor="${anchorAttr}">${esc(anchorAttr === "end" ? `${clip(n.name, maxChars)} ${mark}`.trim() : `${mark}${clip(n.name, maxChars)}`)}</text>` : "";
      return `<g class="node${risky}${on}" data-node="${esc(n.id)}"><rect class="body" x="${n.x}" y="${n.y}" width="${w}" height="${n.h}" rx="2" fill="${color}"><title>${esc(tip)}</title></rect>${label}</g>`;
    }).join("");

    const cls = [focus ? "dim" : "", still ? "still" : ""].filter(Boolean).join(" ");
    return `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" class="${cls}" role="img" aria-label="${esc(graph.anchor.name)}"><defs>${defs.join("")}</defs>${heads}${linkSvg}${particles}${nodeSvg}</svg>`;
  }

  #panel(graph, canAsk) {
    if (!this.#focus) return "";
    const text = this.#text;
    const n = graph.columns.flat().find((x) => x.id === this.#focus);
    if (!n) return "";
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const titles = this.#titles;
    const role = graph.layout[n.col];
    const recs = n.records.slice().sort((a, b) => (b.bad ? 1 : 0) - (a.bad ? 1 : 0));
    const items = recs.slice(0, 8).map((r) => r.kind === "supply"
      ? `<li><span title="${esc(`${r.src} · ${r.part}`)}">${esc(role === "source" ? r.part : r.src)}${role === "anchor" ? ` · ${esc(r.part)}` : ""}</span><span class="${r.bad ? "bad" : ""}">${r.bad ? "⚠ " : ""}${esc(text.due)} ${esc(r.due || "—")}${r.gap ? ` · ${esc(text.gap)} ${fmt.format(r.gap)}` : ""}</span></li>`
      : `<li><span>${esc(r.target)}</span><span class="${r.bad ? "bad" : ""}">${r.bad ? "⚠ " : ""}${esc(r.label || "")} · ${fmt.format(r.value)}</span></li>`).join("");
    const bad = recs.filter((r) => r.bad).length;
    const ask = bad || n === graph.anchor
      ? `<button type="button" class="btn" data-ask="focus" ${canAsk ? "" : `disabled title="${esc(text.askOff)}"`}>✦ ${esc(text.ask)}</button>` : "";
    const side = n.col >= graph.layout.indexOf("anchor") ? " left" : "";
    return `<div class="panel${side}"><h4>${esc(clip(n.name, 24))}<small>${esc(titles[role] || "")} · ${esc(text.lines)} ${fmt.format(n.value)}${n.risk ? ` · ${esc(text.risk)} ${fmt.format(n.risk)}` : ""}</small></h4>` +
      (items ? `<ul>${items}</ul>` : "") + `<div class="row">${ask}<button type="button" class="btn ghost" data-clear>${esc(text.clear)}</button></div></div>`;
  }

  // ---------- 追溯与提问 ----------
  #chain(graph, id) {
    const up = new Map(), down = new Map();
    for (const l of graph.links.flat()) {
      (down.get(l.source.id) ?? down.set(l.source.id, []).get(l.source.id)).push(l.target.id);
      (up.get(l.target.id) ?? up.set(l.target.id, []).get(l.target.id)).push(l.source.id);
    }
    const set = new Set([id]);
    const walk = (start, map) => {
      const stack = [start];
      while (stack.length) for (const n of map.get(stack.pop()) ?? []) if (!set.has(n)) { set.add(n); stack.push(n); }
    };
    walk(id, up);
    walk(id, down);
    return set;
  }

  // 问题带上整条链：选上游节点时用它自己的逾期记录、下游用锚点的；选下游节点时反过来，根因始终来自上游。
  #askQuestion(graph, scopeNode) {
    const text = this.#text;
    const c = this.#config;
    const titles = this.#titles;
    const role = scopeNode && scopeNode !== graph.anchor ? graph.layout[scopeNode.col] : null;
    const supplyPool = role === "source" || role === "part" ? scopeNode.records : graph.anchor.records;
    const downPool = role === "target" ? scopeNode.records : graph.anchor.records;
    const badSupply = supplyPool.filter((r) => r.kind === "supply" && r.bad);
    const badDown = downPool.filter((r) => r.kind === "down" && r.bad);
    const list = (arr) => { const u = [...new Set(arr)]; const head = u.slice(0, 5).join("、"); return u.length > 5 ? text.more(head, u.length) : head; };
    const upText = badSupply.length ? text.upRisk(badSupply.length, list(badSupply.map((r) => r.part)), list(badSupply.map((r) => r.src)), titles.part, titles.source) : "";
    const downText = badDown.length ? text.downRisk(badDown.length, list(badDown.map((r) => r.target)), titles.target) : "";
    const objects = [
      ...badDown.map((r) => r.object).filter(Boolean),
      ...badSupply.filter((r) => r.key && c.supplyObjectType).map((r) => ({ type: c.supplyObjectType, id: r.key })),
    ].slice(0, 30);
    return { question: text.question(graph.anchor.name, upText, downText, role ? scopeNode.name : ""), objects };
  }

  #describe(graph) {
    const text = this.#text;
    const st = graph.stats;
    const top = (role) => (graph.columns[graph.layout.indexOf(role)] ?? []).filter((n) => n.risk > 0 && !n.other).slice(0, 8)
      .map((n) => ({ key: n.key, name: n.name, records: n.value, atRisk: n.risk }));
    this.#workshop?.describe({
      summary: text.summary(graph.anchor.name, st.upBad, st.downBad, st.parts, st.sources, st.targets).slice(0, 500),
      details: {
        asOf: graph.asOfDay,
        anchor: { key: graph.anchor.key, name: graph.anchor.name },
        stats: st,
        riskySources: top("source"),
        riskyParts: top("part"),
        riskyTargets: top("target"),
        focus: this.#focus ? graph.columns.flat().find((n) => n.id === this.#focus)?.name ?? null : null,
      },
    });
  }

  #onClick(event) {
    const chip = event.target.closest("[data-anchor]");
    if (chip) { this.#anchor = chip.dataset.anchor; this.#focus = null; this.#render(); return; }
    const ask = event.target.closest("[data-ask]");
    if (ask) {
      if (ask.disabled || this.#mode !== "run" || !this.#graph) return;
      const scope = ask.dataset.ask === "focus" ? this.#graph.columns.flat().find((n) => n.id === this.#focus) : null;
      const { question, objects } = this.#askQuestion(this.#graph, scope);
      this.#workshop?.ask(question, objects.length ? { objects } : undefined)?.catch?.(() => {});
      return;
    }
    if (event.target.closest("[data-clear]")) { this.#focus = null; this.#render(); return; }
    if (event.target.closest(".panel")) return;
    const node = event.target.closest("[data-node]");
    if (node) { this.#focus = this.#focus === node.dataset.node ? null : node.dataset.node; this.#render(); return; }
    if (this.#focus) { this.#focus = null; this.#render(); }
  }
}

// 逗号（中英文）或换行分隔的取值；也接受数组。
function list(v) { return (Array.isArray(v) ? v : String(v ?? "").split(/[,，\n]/)).map((x) => String(x).trim()).filter(Boolean); }
function str(v) { return v === undefined || v === null ? "" : String(v).trim(); }
function day(v) { const s = str(v); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : ""; }
function hash(s) { let h = 2166136261; for (const ch of String(s)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return ((h >>> 0) % 1000) / 1000; }
function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
function clip(value, n) { const s = String(value); return s.length > n ? `${s.slice(0, n - 1)}…` : s; }

customElements.define("scm-risk-flow", RiskFlowElement);
