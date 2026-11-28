// BOM桑基图：Workshop 自定义组件。原生自定义元素 + Shadow DOM，不依赖任何库。
// 把一个产品的物料清单画成桑基图：第 0 列是产品，往右依次是各层子件；带宽为该节点下游的物料数（叶子数）。
// 组件只做通用的展开、排序与布局；哪些行算主料、哪些是替代料，由数据源（知识网络或 App Spec 的计算列）决定。

const TEXT = {
  "zh-CN": {
    empty: "没有 BOM 数据",
    missing: "数据源缺少字段：",
    truncated: (n) => `数据源只读到前 ${n} 行，BOM 可能不完整`,
    rankFailed: "未能读取产品热度，按 BOM 规模排序",
    noRank: "按 BOM 规模排序",
    hot: "热度",
    other: (n) => `其他 ${n} 项`,
    perUnit: "单件用量",
    leaves: "下游物料",
    levels: (n) => `${n} 层`,
    clickHint: "点节点高亮上下游，再点取消",
    summary: (product, rank, nodes, depth) =>
      `显示${rank ? `热度第 ${rank} 的` : ""}产品「${product}」的 BOM 桑基图，共 ${nodes} 个节点、${depth} 层。`,
  },
  "en-US": {
    empty: "No BOM data",
    missing: "The source is missing fields: ",
    truncated: (n) => `Only the first ${n} rows were read; the BOM may be incomplete`,
    rankFailed: "Could not read product popularity; sorted by BOM size",
    noRank: "Sorted by BOM size",
    hot: "Popularity",
    other: (n) => `${n} more`,
    perUnit: "Qty per unit",
    leaves: "Downstream parts",
    levels: (n) => `${n} levels`,
    clickHint: "Click a node to highlight its chain; click again to clear",
    summary: (product, rank, nodes, depth) =>
      `BOM Sankey of ${rank ? `#${rank} ` : ""}product "${product}": ${nodes} nodes over ${depth} levels.`,
  },
};

const STYLE = `
:host { display: block; height: 100%; color: var(--workshop-color-text, #1f2329);
  font-family: var(--workshop-font-family, system-ui, sans-serif); font-size: var(--workshop-font-size, 13px); }
.root { height: 100%; box-sizing: border-box; padding: 6px 8px; display: flex; flex-direction: column; gap: 6px; }
.bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.chip { all: unset; cursor: pointer; padding: 3px 10px; border-radius: 999px; font-size: 12px; line-height: 18px;
  border: 1px solid var(--workshop-color-border, #dfe5ec); color: var(--workshop-color-text-muted, #646a73);
  max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip:hover, .chip:focus-visible { border-color: var(--workshop-color-primary, #1f6feb); }
.chip[aria-pressed="true"] { color: var(--workshop-color-primary, #1f6feb); border-color: var(--workshop-color-primary, #1f6feb);
  background: color-mix(in srgb, var(--workshop-color-primary, #1f6feb) 14%, transparent); }
.chip b { font-weight: 600; margin-right: 4px; }
.hint { color: var(--workshop-color-text-muted, #646a73); font-size: 12px; }
.chart { flex: 1; min-height: 0; position: relative; }
svg { display: block; width: 100%; height: 100%; overflow: visible; }
.link { fill-opacity: 0.32; transition: fill-opacity .15s; }
.link:hover { fill-opacity: 0.6; }
.node rect { rx: 2; cursor: pointer; }
.node text { font-size: 11px; fill: var(--workshop-color-text, #1f2329); pointer-events: none; }
.node text.sub { fill: var(--workshop-color-text-muted, #646a73); font-size: 10px; }
.dim .link:not(.on) { fill-opacity: 0.06; }
.dim .node:not(.on) { opacity: 0.3; }
.dim .link.on { fill-opacity: 0.65; }
`;

const FALLBACK_PALETTE = ["#3fd5ff", "#ffb648", "#2ee6b6", "#ff5470", "#a493ff", "#5b8cff", "#8a97a8"];

class BomSankeyElement extends HTMLElement {
  #config = {};
  #data = null;
  #locale = "zh-CN";
  #mode = "run";
  #workshop = null;
  #palette = FALLBACK_PALETTE;
  #rank = null; // [{ key, label, value }] 或 null（未取到）
  #rankState = "idle"; // idle | loading | ok | failed | none
  #rankKey = "";
  #current = null; // 当前产品编码
  #focus = null; // 高亮的节点 id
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
  set config(value) { const key = JSON.stringify(value ?? {}); if (key === this.#configKey) return; this.#configKey = key; this.#config = value ?? {}; this.#loadRank(); this.#render(); }
  set data(value) { this.#data = value; this.#render(); }
  set locale(value) { this.#locale = TEXT[value] ? value : "zh-CN"; this.#render(); }
  set mode(value) { this.#mode = value ?? "run"; this.#render(); }
  set workshop(value) { this.#workshop = value; this.#loadRank(); }
  set variables(_value) {}
  set theme(value) {
    const t = value ?? {};
    const list = [t.colorPrimary, t.colorWarning, t.colorSuccess, t.colorDanger, t.colorAccent, t.colorInfo].filter(Boolean);
    this.#palette = list.length >= 3 ? list : FALLBACK_PALETTE;
    this.#render();
  }

  connectedCallback() {
    this.#resize = new ResizeObserver(() => {
      const chart = this.#root.querySelector(".chart");
      const box = chart?.getBoundingClientRect();
      if (!box) return;
      if (Math.abs(box.width - this.#width) > 2 || Math.abs(box.height - this.#height) > 2) this.#render();
    });
    this.#resize.observe(this);
    this.#render();
  }

  disconnectedCallback() { this.#resize?.disconnect(); }

  get #text() { return TEXT[this.#locale]; }

  // ---------- 热度 ----------
  async #loadRank() {
    const c = this.#config;
    const key = [c.rankObjectType, c.rankKeyField, c.rankLabelField, c.rankValueField].join("|");
    if (!this.#workshop || key === this.#rankKey) return;
    this.#rankKey = key;
    if (!c.rankObjectType || !c.rankKeyField) { this.#rank = null; this.#rankState = "none"; this.#render(); return; }
    this.#rankState = "loading";
    try {
      const properties = [c.rankKeyField, c.rankLabelField, c.rankValueField].filter(Boolean);
      const result = await this.#workshop.query({ kind: "objects", objectType: c.rankObjectType, properties, limit: 5000 });
      if (key !== this.#rankKey) return;
      const sums = new Map();
      for (const row of result?.rows ?? []) {
        const k = row[c.rankKeyField];
        if (k === undefined || k === null || k === "") continue;
        const id = String(k);
        const item = sums.get(id) ?? { key: id, label: "", value: 0 };
        if (!item.label && c.rankLabelField && row[c.rankLabelField]) item.label = String(row[c.rankLabelField]);
        const v = c.rankValueField ? Number(row[c.rankValueField]) : 1;
        item.value += Number.isFinite(v) ? v : 0;
        sums.set(id, item);
      }
      this.#rank = [...sums.values()].sort((a, b) => b.value - a.value);
      this.#rankState = "ok";
    } catch {
      if (key !== this.#rankKey) return;
      this.#rank = null;
      this.#rankState = "failed";
    }
    this.#render();
  }

  // ---------- 数据 ----------
  #rows() {
    const roles = this.#config.fieldRoles ?? {};
    const keys = new Set((this.#data?.fields ?? []).map((f) => f.key));
    const need = ["root", "child"];
    const missing = need.filter((r) => !roles[r] || !keys.has(roles[r]));
    if (missing.length) return { missing };
    const str = (v) => (v === undefined || v === null ? "" : String(v).trim());
    const rows = (this.#data?.rows ?? [])
      .map((row) => ({
        root: str(row[roles.root]),
        parent: roles.parent ? str(row[roles.parent]) : "",
        child: str(row[roles.child]),
        name: roles.name ? str(row[roles.name]) : "",
        usage: roles.usage ? Number(row[roles.usage]) : NaN,
      }))
      .filter((r) => r.root && r.child && r.child !== r.root);
    return { rows };
  }

  // 可选产品：热度排名中有 BOM 的前 N 个；取不到热度时按 BOM 行数排序。
  #candidates(rows) {
    const size = new Map();
    for (const r of rows) size.set(r.root, (size.get(r.root) ?? 0) + 1);
    const topN = this.#config.topN ?? 5;
    if (this.#rank?.length) {
      const list = this.#rank.filter((p) => size.has(p.key)).slice(0, topN).map((p, i) => ({ ...p, rank: i + 1 }));
      if (list.length) return list;
    }
    return [...size.entries()].sort((a, b) => b[1] - a[1]).slice(0, topN)
      .map(([key], i) => ({ key, label: "", value: null, rank: this.#rank?.length ? null : i + 1 }));
  }

  #build(rows, product) {
    const maxDepth = this.#config.maxDepth ?? 3;
    const maxPer = this.#config.maxPerColumn ?? 14;
    const own = rows.filter((r) => r.root === product);
    const byParent = new Map();
    const names = new Map();
    for (const r of own) {
      const p = r.parent || product;
      if (!byParent.has(p)) byParent.set(p, []);
      byParent.get(p).push(r);
      if (r.name && !names.has(r.child)) names.set(r.child, r.name);
    }
    // 叶子数：到达最大层数或没有子件即为叶子。按（编码, 层）缓存，防环。
    const memo = new Map();
    const leaves = (code, depth, stack = new Set()) => {
      const k = `${depth}|${code}`;
      if (memo.has(k)) return memo.get(k);
      const kids = byParent.get(code) ?? [];
      let v = 1;
      if (depth < maxDepth && kids.length && !stack.has(code)) {
        stack.add(code);
        v = kids.reduce((s, kid) => s + leaves(kid.child, depth + 1, stack), 0) || 1;
        stack.delete(code);
      }
      memo.set(k, v);
      return v;
    };

    const rootNode = { id: `0|${product}`, code: product, name: product, depth: 0, value: leaves(product, 0), mult: 1, cum: 1, branch: -1, terminal: false };
    const columns = [[rootNode]];
    const links = [];
    for (let d = 0; d < maxDepth; d++) {
      const next = new Map();
      const linkMap = new Map();
      for (const node of columns[d]) {
        if (node.terminal) continue;
        for (const kid of byParent.get(node.code) ?? []) {
          const id = `${d + 1}|${kid.child}`;
          let child = next.get(id);
          if (!child) {
            child = { id, code: kid.child, name: names.get(kid.child) || kid.child, depth: d + 1, mult: 0, cum: 0, value: 0,
              branch: d === 0 ? next.size : node.branch, terminal: false };
            next.set(id, child);
          }
          const v = node.mult * leaves(kid.child, d + 1);
          child.mult += node.mult;
          child.value += v;
          if (Number.isFinite(kid.usage)) child.cum += node.cum * kid.usage;
          const lk = `${node.id}>${id}`;
          const link = linkMap.get(lk) ?? { source: node, target: child, value: 0 };
          link.value += v;
          linkMap.set(lk, link);
        }
      }
      if (!next.size) break;
      let col = [...next.values()].sort((a, b) => b.value - a.value);
      let colLinks = [...linkMap.values()];
      if (col.length > maxPer) {
        const keep = col.slice(0, maxPer - 1);
        const rest = col.slice(maxPer - 1);
        const restIds = new Set(rest.map((n) => n.id));
        const other = { id: `${d + 1}|__other__`, code: "", name: this.#text.other(rest.length), depth: d + 1, mult: 0, cum: NaN,
          value: rest.reduce((s, n) => s + n.value, 0), branch: -2, terminal: true, other: true };
        const merged = new Map();
        colLinks = colLinks.filter((l) => {
          if (!restIds.has(l.target.id)) return true;
          const m = merged.get(l.source.id) ?? { source: l.source, target: other, value: 0 };
          m.value += l.value;
          merged.set(l.source.id, m);
          return false;
        }).concat([...merged.values()]);
        col = keep.concat(other);
      }
      columns.push(col);
      links.push(...colLinks);
    }
    // 叶子节点（没有继续展开）标为终点。
    const hasOut = new Set(links.map((l) => l.source.id));
    for (const col of columns) for (const n of col) if (!hasOut.has(n.id)) n.terminal = true;
    return { columns, links, nodeCount: columns.reduce((s, c) => s + c.length, 0) };
  }

  // ---------- 布局与绘制 ----------
  #layout(graph, width, height) {
    const { columns, links } = graph;
    const nodeW = 10;
    const padY = 4;
    const gap = 6;
    const labelRoom = Math.min(150, Math.max(80, width * 0.16));
    const usable = Math.max(60, width - labelRoom - nodeW);
    const step = columns.length > 1 ? usable / (columns.length - 1) : 0;
    // 每列按上游位置排序，减少交叉。
    const order = new Map();
    columns.forEach((col, ci) => {
      if (ci > 0) {
        const pos = new Map();
        for (const l of links) if (l.target.depth === ci) {
          const p = order.get(l.source.id) ?? 0;
          const cur = pos.get(l.target.id);
          if (cur === undefined || p < cur) pos.set(l.target.id, p);
        }
        col.sort((a, b) => (a.other ? 1 : 0) - (b.other ? 1 : 0) || (pos.get(a.id) ?? 0) - (pos.get(b.id) ?? 0) || b.value - a.value);
      }
      col.forEach((n, i) => order.set(n.id, i + (ci > 0 ? 0 : 0)));
    });
    const k = Math.min(...columns.map((col) => {
      const sum = col.reduce((s, n) => s + n.value, 0) || 1;
      return (height - padY * 2 - gap * (col.length - 1)) / sum;
    }));
    const scale = Math.max(0.0001, k);
    columns.forEach((col, ci) => {
      const total = col.reduce((s, n) => s + n.value * scale, 0) + gap * (col.length - 1);
      let y = padY + Math.max(0, (height - padY * 2 - total) / 2);
      for (const n of col) {
        n.x = ci * step;
        n.y = y;
        n.h = Math.max(1, n.value * scale);
        y += n.h + gap;
        n.outY = n.y;
        n.inY = n.y;
      }
    });
    const sorted = [...links].sort((a, b) => a.source.y - b.source.y || a.target.y - b.target.y);
    for (const l of [...links].sort((a, b) => a.target.y - b.target.y)) {
      l.w = Math.max(0.5, l.value * scale);
      l.sy = l.source.outY; l.source.outY += l.w;
    }
    for (const l of sorted) { l.ty = l.target.inY; l.target.inY += l.w; }
    return { nodeW, step };
  }

  #color(branch) {
    if (branch === -1) return "var(--workshop-color-primary, #1f6feb)";
    if (branch === -2) return "var(--workshop-color-text-muted, #8a97a8)";
    return this.#palette[branch % this.#palette.length];
  }

  #render() {
    if (!this.isConnected) return;
    const text = this.#text;
    const { rows, missing } = this.#rows();
    if (missing) {
      this.#root.innerHTML = `<div class="hint">${text.missing}${missing.join("、")}</div>`;
      return;
    }
    if (!rows.length) {
      this.#root.innerHTML = `<div class="hint">${text.empty}</div>`;
      this.#workshop?.describe({ summary: text.empty });
      return;
    }
    const candidates = this.#candidates(rows);
    if (!candidates.some((c) => c.key === this.#current)) { this.#current = candidates[0]?.key ?? null; this.#focus = null; }
    const current = candidates.find((c) => c.key === this.#current);
    const graph = this.#build(rows, this.#current);
    const rootLabel = current?.label || this.#current;
    graph.columns[0][0].name = rootLabel;

    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 2 });
    const chips = candidates.map((c) => {
      const label = c.label || c.key;
      const title = `${label}（${c.key}）${c.value !== null ? ` · ${text.hot} ${fmt.format(c.value)}` : ""}`;
      return `<button type="button" class="chip" data-product="${esc(c.key)}" aria-pressed="${c.key === this.#current}" title="${esc(title)}">${c.rank ? `<b>#${c.rank}</b>` : ""}${esc(label)}</button>`;
    }).join("");
    const notes = [];
    if (this.#rankState === "failed") notes.push(text.rankFailed);
    else if (this.#rankState === "none") notes.push(text.noRank);
    if (this.#data?.truncated) notes.push(text.truncated(this.#data.rows.length));
    notes.push(`${text.levels(graph.columns.length - 1)} · ${text.clickHint}`);

    this.#root.innerHTML = `<div class="bar">${chips}</div><div class="chart"></div><div class="hint">${notes.map(esc).join(" · ")}</div>`;
    const chart = this.#root.querySelector(".chart");
    const box = chart.getBoundingClientRect();
    this.#width = box.width;
    this.#height = box.height;
    const width = Math.max(200, box.width || 600);
    const height = Math.max(120, box.height || 300);
    const { nodeW } = this.#layout(graph, width, height);

    const focusSet = this.#focus ? this.#chain(graph, this.#focus) : null;
    const linkSvg = graph.links.map((l) => {
      const x0 = l.source.x + nodeW, x1 = l.target.x, xm = (x0 + x1) / 2;
      const d = `M${x0},${l.sy}C${xm},${l.sy} ${xm},${l.ty} ${x1},${l.ty}L${x1},${l.ty + l.w}C${xm},${l.ty + l.w} ${xm},${l.sy + l.w} ${x0},${l.sy + l.w}Z`;
      const on = focusSet && focusSet.has(l.source.id) && focusSet.has(l.target.id);
      const color = this.#color(l.source.depth === 0 ? l.target.branch : l.source.branch);
      return `<path class="link${on ? " on" : ""}" d="${d}" fill="${color}"><title>${esc(`${l.source.name} → ${l.target.name}\n${text.leaves}: ${fmt.format(l.value)}`)}</title></path>`;
    }).join("");
    const last = graph.columns.length - 1;
    const nodeSvg = graph.columns.flat().map((n) => {
      const right = n.depth < last || n.depth === 0;
      const tx = right ? n.x + nodeW + 4 : n.x - 4;
      const anchor = right ? "start" : "end";
      const showLabel = n.h >= 9 || n.depth === 0;
      const qty = Number.isFinite(n.cum) && n.depth > 0 && n.cum > 0 ? `${text.perUnit} ${fmt.format(n.cum)}` : "";
      const tip = [n.name, n.code && n.code !== n.name ? n.code : "", qty, `${text.leaves}: ${fmt.format(n.value)}`].filter(Boolean).join("\n");
      const on = focusSet?.has(n.id);
      const label = showLabel
        ? `<text x="${tx}" y="${n.y + n.h / 2}" dy="0.35em" text-anchor="${anchor}">${esc(clip(n.name, 18))}${qty && n.h >= 22 ? "" : ""}</text>` +
          (qty && n.h >= 22 ? `<text class="sub" x="${tx}" y="${n.y + n.h / 2 + 12}" dy="0.35em" text-anchor="${anchor}">${esc(qty)}</text>` : "")
        : "";
      return `<g class="node${on ? " on" : ""}" data-node="${esc(n.id)}"><rect x="${n.x}" y="${n.y}" width="${nodeW}" height="${n.h}" fill="${this.#color(n.depth === 0 ? -1 : n.branch)}"><title>${esc(tip)}</title></rect>${label}</g>`;
    }).join("");
    chart.innerHTML = `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" class="${focusSet ? "dim" : ""}" role="img" aria-label="${esc(rootLabel)}">${linkSvg}${nodeSvg}</svg>`;

    this.#workshop?.describe({
      summary: text.summary(rootLabel, current?.rank, graph.nodeCount, graph.columns.length - 1).slice(0, 500),
      details: {
        product: { code: this.#current, name: rootLabel, rank: current?.rank ?? null, popularity: current?.value ?? null },
        candidates: candidates.map((c) => ({ code: c.key, name: c.label || c.key, popularity: c.value })),
        firstLevel: (graph.columns[1] ?? []).slice(0, 15).map((n) => ({ code: n.code, name: n.name, downstreamParts: n.value, qtyPerUnit: Number.isFinite(n.cum) ? n.cum : null })),
      },
    });
  }

  // 节点的上下游链路（含自身）。
  #chain(graph, id) {
    const up = new Map(), down = new Map();
    for (const l of graph.links) {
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

  #onClick(event) {
    const chip = event.target.closest("[data-product]");
    if (chip) {
      this.#current = chip.dataset.product;
      this.#focus = null;
      this.#render();
      return;
    }
    const node = event.target.closest("[data-node]");
    if (node) {
      this.#focus = this.#focus === node.dataset.node ? null : node.dataset.node;
      this.#render();
      return;
    }
    if (this.#focus) { this.#focus = null; this.#render(); }
  }
}

function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function clip(value, n) {
  const s = String(value);
  return s.length > n ? `${s.slice(0, n - 1)}…` : s;
}

customElements.define("scm-bom-sankey", BomSankeyElement);
