// 仓库到货模拟：把在途的箱数一比一堆进各自的库位，对比已订与应订。
// 原生自定义元素，三维部分直接用 WebGL2，不依赖任何库。组件不做业务判断：应订多少、多订多少金额都取自知识网络。
// 库位编号、商品在哪个库位、箱数、金额、到货日期是数据；货架怎么摆、箱子多大是示意，数据里没有这些。

const TEXT = {
  ordered: "按原单到货", needed: "按应订数量", replay: "重放", arrive: "到货", stored: "已入库", need: "应订", over: "多订", amount: "可核减金额", yuan: "元",
  hint: "拖动旋转，滚轮缩放；点一堆箱子<span class='wide'>或右侧一行</span>，看它的明细", loading: "正在读取库位", empty: "没有在途的采购明细", nogl: "这台设备不支持三维显示，请看右侧清单",
  note: "库位、箱数、金额和日期取自本体，一个方块代表一箱；货架布局与箱子大小为示意", bin: "库位", unknown: "未登记库位", missing: "数据源缺少字段：",
};
const STYLE = `
:host{display:block;height:100%;color:var(--workshop-color-text,#1f2329);font-family:"Microsoft YaHei",var(--workshop-font-family,system-ui,sans-serif);font-size:14px}
.root{height:100%;display:grid;grid-template-columns:minmax(0,1fr) 316px;grid-template-rows:auto minmax(0,1fr) auto;gap:0 14px;box-sizing:border-box}
.bar{grid-column:1/-1;display:flex;align-items:center;gap:26px;padding:4px 2px 10px;flex-wrap:wrap}
.fig b{font-size:25px;font-weight:700;font-variant-numeric:tabular-nums;margin:0 3px 0 7px}.fig{color:var(--workshop-color-text-muted,#5b6472);white-space:nowrap}
.fig.need b{color:#0b7d77}.fig.over b{color:#c2681a}.fig.off{opacity:.32}
.seg{margin-left:auto;display:flex;border:1px solid #cfd8e4;border-radius:8px;overflow:hidden}.seg button,.again{all:unset;cursor:pointer;padding:7px 15px;font-size:14px}
.seg button[aria-pressed=true]{background:#075db8;color:#fff}.again{border:1px solid #cfd8e4;border-radius:8px}button:focus-visible{outline:2px solid #075db8;outline-offset:-2px}
.stage{position:relative;border-radius:10px;overflow:hidden;background:linear-gradient(#eaf1fa,#f8fafd 62%);min-height:0}
canvas{position:absolute;inset:0;width:100%;height:100%;display:block;cursor:grab;touch-action:none}canvas.drag{cursor:grabbing}canvas.hit{cursor:pointer}
.tags{position:absolute;inset:0;pointer-events:none;overflow:hidden}.tags span{position:absolute;left:0;top:0;white-space:nowrap;will-change:transform}
.bay{font-size:11.5px;color:#66748a;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 5px #fff}.bay.on{font-size:14px;font-weight:700;color:#24324a}
.qty{font-size:13px;font-weight:700;color:#fff;background:rgba(36,50,74,.86);border-radius:5px;padding:2px 7px;font-variant-numeric:tabular-nums}.qty.hot{background:#075db8;z-index:2}
.date{position:absolute;left:14px;top:12px;font-size:15px;font-weight:700;background:rgba(255,255,255,.86);border-radius:8px;padding:7px 12px;font-variant-numeric:tabular-nums}
.date small{font-weight:400;color:#5b6472;margin-left:12px;font-size:13px}.date small b{color:#24324a;font-size:15px}
.key{position:absolute;left:14px;bottom:10px;font-size:12px;color:#5b6472}.key i{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 5px 0 12px;vertical-align:-1px}.key i:first-child{margin-left:0}
.list{overflow:auto;min-height:0}.list button{all:unset;box-sizing:border-box;width:100%;cursor:pointer;display:block;padding:7px 10px 8px;border-radius:8px}
.list button:hover{background:#f2f6fb}.list button[aria-pressed=true]{background:#e6f0fc;box-shadow:inset 0 0 0 1.5px #075db8}
.name{display:flex;gap:8px;align-items:baseline}.name em{font-style:normal;font-weight:700;color:#24324a;font-size:12.5px;flex:none}.name span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px}
.track{height:8px;border-radius:4px;margin:5px 0 4px;background:#edf1f6;position:relative;overflow:hidden}.track i{position:absolute;left:0;top:0;bottom:0;background:#e79a43}.track i+i{background:#12948c}
.num{display:flex;justify-content:space-between;font-size:12.5px;color:#5b6472;font-variant-numeric:tabular-nums}.num b{color:#c2681a}.num u{text-decoration:none;color:#0b7d77;font-weight:700}
.note{grid-column:1/-1;font-size:12px;color:#7d8a9c;padding-top:7px}.msg{display:grid;place-items:center;height:100%;color:#5b6472}
.narrow{grid-template-columns:minmax(0,1fr)}.narrow .list,.narrow .wide{display:none}`;

// ---------- 场景 ----------
const SIDE = 12, BOX = 0.165, BAY = 4.8, ROW = 8.2; // 每堆 12×12 箱一层；箱子边长；库位宽；行距
const C = { need: [0.07, 0.58, 0.55], over: [0.93, 0.62, 0.27], steel: [0.62, 0.69, 0.79], shelf: [0.78, 0.83, 0.89], stock: [0.75, 0.79, 0.85], floor: [0.93, 0.95, 0.975], zone: [0.87, 0.905, 0.95], live: [0.80, 0.88, 0.975] };
const natural = (a, b) => a.localeCompare(b, "en", { numeric: true });

// 按库位编号的前缀分区；有到货的区排在前面，其余的区两两拼成一行。
function plan(bins, piles) {
  const zones = new Map(); for (const b of bins.keys()) { const z = b.replace(/-?\d+$/, "") || b; zones.set(z, [...(zones.get(z) ?? []), b]); }
  for (const p of piles) if (!bins.has(p.bin)) { bins.set(p.bin, 0); zones.set(p.bin, [p.bin]); }
  const load = (z) => piles.filter((p) => zones.get(z).includes(p.bin)).reduce((n, p) => n + p.ordered, 0);
  const all = [...zones.keys()].sort((a, b) => load(b) - load(a) || zones.get(b).length - zones.get(a).length || natural(a, b));
  const rows = []; for (const z of all) { const list = zones.get(z).sort(natural), last = rows.at(-1); if (last && !load(z) && !last.busy && last.used + list.length + 1 <= 9) { last.zones.push({ z, at: last.used + 1, list }); last.used += list.length + 1; } else rows.push({ busy: load(z) > 0, used: list.length, zones: [{ z, at: 0, list }] }); }
  const wide = Math.max(...rows.map((r) => r.used)), bays = new Map(), plates = [];
  rows.forEach((r, i) => { for (const { z, at, list } of r.zones) { const x0 = (at - wide / 2) * BAY, zc = -i * ROW; plates.push({ z, x: x0 + (list.length * BAY) / 2, zc, w: list.length * BAY - 0.3 }); list.forEach((b, k) => bays.set(b, { x: x0 + (k + 0.5) * BAY, z: zc, kinds: bins.get(b) })); } });
  return { bays, plates, wide: wide * BAY, deep: rows.length * ROW };
}
function build(bins, piles) {
  const { bays, plates, wide, deep } = plan(new Map(bins), piles), out = [];
  // 每个方块 12 个数：位置、尺寸、颜色、出现的先后（0 到 1，负数表示一直都在）、是否多订、属于哪一堆
  const put = (x, y, z, w, h, d, c, t = -1, extra = 0, pile = -1) => out.push(x, y, z, w, h, d, c[0], c[1], c[2], t, extra, pile);
  put(0, -0.14, -deep / 2 + ROW / 2, wide + 5, 0.2, deep + 3, C.floor); const busy = new Set(piles.map((p) => p.bin));
  for (const p of plates) put(p.x, -0.02, p.zc, p.w, 0.05, ROW - 2.2, C.zone);
  for (const [name, b] of bays) {
    const back = b.z - 2.35, w = BAY - 0.5; b.busy = busy.has(name); if (b.busy) put(b.x, 0.012, b.z + 0.45, w, 0.03, 4.5, C.live);
    for (const s of [-1, 1]) for (const f of [-0.42, 0.42]) put(b.x + (s * w) / 2, 1.2, back + f, 0.07, 2.4, 0.07, C.steel);
    for (let l = 0; l < 3; l++) { put(b.x, 0.22 + l * 0.8, back, w, 0.05, 0.9, C.shelf); for (let k = l; k < b.kinds; k += 3) { const at = (k - l) / 3; if (at < 14) put(b.x - w / 2 + 0.2 + at * ((w - 0.4) / 13), 0.22 + l * 0.8 + 0.2, back, 0.23, 0.32, 0.6, C.stock); } }
  }
  const seen = new Map(), most = Math.max(1, ...piles.map((p) => p.ordered));
  piles.forEach((p, i) => {
    const b = bays.get(p.bin), mates = piles.filter((q) => q.bin === p.bin).length, k = seen.get(p.bin) ?? 0; seen.set(p.bin, k + 1);
    const x = b.x + (mates === 1 ? 0 : (k % 2 ? 1 : -1) * 1.1), z = b.z + (mates > 2 ? (k > 1 ? 1.45 : -0.75) : 0.45), n = Math.max(p.ordered, p.needed), s = BOX * 0.93, half = (SIDE - 1) / 2;
    for (let j = 0; j < p.ordered; j++) { const l = Math.floor(j / (SIDE * SIDE)), c = j % (SIDE * SIDE), over = j >= p.needed, v = 0.94 + ((j * 7919) % 13) / 110; put(x + ((c % SIDE) - half) * BOX, 0.03 + (l + 0.5) * BOX, z + (Math.floor(c / SIDE) - half) * BOX, s, s, s, (over ? C.over : C.need).map((q) => q * v), j / most, over ? 1 : 0, i); }
    p.box = { x, z, r: (SIDE * BOX) / 2 + 0.04, top: (q) => 0.03 + Math.ceil(q / (SIDE * SIDE)) * BOX, n };
  });
  return { data: new Float32Array(out), count: out.length / 12, bays, plates };
}
const VS = `#version 300 es
layout(location=0) in vec3 a; layout(location=1) in vec3 n; layout(location=2) in vec3 at; layout(location=3) in vec3 size; layout(location=4) in vec3 color; layout(location=5) in vec3 meta;
uniform mat4 m; uniform float t, cut, hot; out vec3 c; out vec3 q; out vec3 k; flat out float box;
void main(){ float s=1., y=0.; if(meta.x>=0.){ float p=clamp((t-meta.x)/.045,0.,1.); y=(1.-p)*(1.-p)*1.1; s=step(.0001,p); if(meta.y>.5){ float u=clamp(cut*1.55-(1.-meta.x)*.55,0.,1.); y+=u*u*1.6; s*=1.-u; } }
 vec3 w=at+a*size*s+vec3(0.,y,0.); gl_Position=m*vec4(w,1.); if(s<.001) gl_Position=vec4(2.,2.,2.,1.);
 float l=n.y>.5?1.:n.y<-.5?.45:abs(n.x)>.5?.72:.86; c=color*l; if(hot>=0.&&meta.x>=0.) c=abs(meta.z-hot)<.5?c*1.12+.03:mix(c,vec3(.86,.89,.93)*l,.55); q=a*2.; k=n; box=meta.x>=0.?1.:0.; }`;
const FS = `#version 300 es
precision mediump float; in vec3 c; in vec3 q; in vec3 k; flat in float box; out vec4 o;
void main(){ float e=0.; if(box>.5){ vec3 g=abs(q)*(1.-abs(k)); float d=max(max(g.x,g.y),g.z), w=fwidth(d); e=smoothstep(.98-w*1.2,.98,d)*.26*clamp(1.4-w*2.2,0.,1.); } o=vec4(c*(1.-e),1.); }`;
const CUBE = (() => { const v = []; for (const ax of [0, 1, 2]) for (const s of [-1, 1]) { const u = (ax + 1) % 3, w = (ax + 2) % 3; for (const [i, j] of s > 0 ? [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]] : [[-1, -1], [1, 1], [1, -1], [-1, -1], [-1, 1], [1, 1]]) { const p = [0, 0, 0], n = [0, 0, 0]; p[ax] = s / 2; p[u] = i / 2; p[w] = j / 2; n[ax] = s; v.push(...p, ...n); } } return new Float32Array(v); })();
const sub = (a, b) => a.map((x, i) => x - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], unit = (a) => { const l = Math.hypot(...a) || 1; return a.map((x) => x / l); };
const FOV = Math.tan((15 * Math.PI) / 180);

class Warehouse extends HTMLElement {
  #config = {}; #data = null; #mode = "run"; #workshop = null; #selected = null; #piles = []; #bins = null; #eta = null; #moved = false; #asked = ""; #sig = "";
  #cut = false; #t = 1.05; #cutAt = 0; #from = 0; #start = 0; #cutStart = 0; #raf = 0; #cam = null; #goal = null; #hover = -1; #root; #gl = null; #el = {}; #scene = null; #resize;
  constructor() {
    super(); const s = this.attachShadow({ mode: "open" });
    s.innerHTML = `<style>${STYLE}</style><div class="root"><div class="bar"><span class="fig in"></span><span class="fig need"></span><span class="fig over"></span><span class="fig over sum"></span>
      <span class="seg" role="group"><button type="button" data-cut="0">${TEXT.ordered}</button><button type="button" data-cut="1">${TEXT.needed}</button></span><button type="button" class="again">${TEXT.replay}</button></div>
      <div class="stage"><canvas></canvas><div class="tags"></div><div class="date"></div><div class="key"><i style="background:#12948c"></i>${TEXT.need}<i style="background:#e79a43"></i>${TEXT.over}<i style="background:#bfc9d8"></i>在库商品，每块一种</div></div><div class="list"></div><div class="note">${TEXT.note}。${TEXT.hint}</div></div>`;
    this.#root = s.querySelector(".root"); for (const k of ["bar", "stage", "tags", "date", "list"]) this.#el[k] = s.querySelector("." + k); this.#el.canvas = s.querySelector("canvas");
    this.#root.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; if (b.dataset.cut) this.#setCut(b.dataset.cut === "1"); else if (b.className === "again") this.#play(); else if (b.dataset.i) this.#pick(+b.dataset.i); });
    this.#el.list.addEventListener("pointerover", (e) => this.#point(+(e.target.closest("button")?.dataset.i ?? -1))); this.#el.list.addEventListener("pointerleave", () => this.#point(-1)); this.#mouse();
  }
  set config(v) { this.#config = v ?? {}; this.#load(); }
  set data(v) { this.#data = v; this.#load(); }
  set mode(v) { this.#mode = v ?? "run"; }
  set locale(_v) {}
  set theme(_v) {}
  set workshop(v) { this.#workshop = v; this.#load(); }
  set variables(v) { const id = v?.selection?.ids; this.#selected = id?.length === 1 ? id[0] : null; this.#mark(); }
  connectedCallback() { this.#resize = new ResizeObserver(([e]) => { this.#root.classList.toggle("narrow", e.contentRect.width < 760); if (this.#cam && !this.#moved) { this.#cam = this.#home(); this.#goal = null; } /* 面板变大变小时重新取景；使用者自己转过镜头就不动 */ this.#draw(); }); this.#resize.observe(this); this.#load(); }
  disconnectedCallback() { this.#resize?.disconnect(); cancelAnimationFrame(this.#raf); this.#raf = 0; }

  async #load() {
    if (!this.isConnected || !this.#data || !this.#workshop) return;
    const roles = this.#config.fieldRoles ?? {}, keys = new Set((this.#data.fields ?? []).map((f) => f.key)), missing = ["label", "item", "ordered", "needed", "amount"].filter((r) => !roles[r] || !keys.has(roles[r]));
    if (missing.length) return this.#say(TEXT.missing + missing.join("、"));
    if (this.#data.loading && !this.#data.rows?.length) return;
    const { bins, arrival } = this.#config;
    if (bins?.objectType && !this.#asked) {
      this.#asked = "1"; const ok = (x) => /^[A-Za-z0-9_]+$/.test(x ?? "");
      if (![bins.objectType, bins.itemField, bins.binField].every(ok)) return this.#say("库位的配置不完整");
      const ask = (statement) => this.#workshop.query({ kind: "cypher", statement });
      if (arrival && [arrival.objectType, arrival.link, arrival.target, arrival.key, arrival.field].every(ok)) ask(`MATCH (l:\`${arrival.objectType}\`)-[:\`${arrival.link}\`]->(p:\`${arrival.target}\`) WHERE ${arrival.where ?? "true"} RETURN max(p.\`${arrival.field}\`) AS d`).then((r) => { this.#eta = String(r.rows[0]?.d ?? "").slice(0, 10) || null; this.#clock(); }, () => {});
      try { this.#bins = (await ask(`MATCH (h:\`${bins.objectType}\`) RETURN h.\`${bins.itemField}\` AS item, h.\`${bins.binField}\` AS bin LIMIT 2000`)).rows; } catch (e) { this.#asked = ""; return this.#say("库位没有读到：" + (e?.message ?? e)); }
    }
    if (!this.#bins) return;
    const where = new Map(this.#bins.map((r) => [String(r.item), r.bin]));
    const piles = (this.#data.rows ?? []).map((r) => ({ name: String(r[roles.label] ?? ""), bin: where.get(String(r[roles.item])) ?? TEXT.unknown, ordered: Math.max(0, Math.round(+r[roles.ordered] || 0)), needed: Math.max(0, Math.round(+r[roles.needed] || 0)), amount: +r[roles.amount] || 0, object: r._object })).sort((a, b) => b.amount - a.amount || natural(a.bin, b.bin));
    if (!piles.length) return this.#say(TEXT.empty);
    const sig = JSON.stringify(piles); if (sig === this.#sig) return; const first = !this.#sig; this.#sig = sig; this.#piles = piles;
    const kinds = new Map(); for (const r of this.#bins) if (r.bin) kinds.set(r.bin, (kinds.get(r.bin) ?? 0) + 1);
    this.#scene = build(kinds, piles); this.#upload(); this.#numbers(); this.#tags();
    if (first) { const v = this.#home(); this.#cam = { ...v, yaw: v.yaw + 0.5, dist: v.dist * 1.25 }; this.#goal = v; this.#play(); } else this.#draw();
  }
  #say(text) { this.#el.date.textContent = text; }
  #home() { let w = 0, x = 0, z = 0; for (const p of this.#piles) { const b = this.#scene.bays.get(p.bin); w += p.ordered; x += b.x * p.ordered; z += b.z * p.ordered; } w ||= 1; const c = this.#el.canvas, wide = c.clientWidth && c.clientHeight ? c.clientWidth / c.clientHeight : 1.5; /* 面板越窄镜头越远，到货的库位都留在画面里 */ return { x: x / w + 3.2, y: 1.9, z: z / w - 0.9, yaw: 0.4, pitch: 0.45, dist: 31.5 * Math.max(1, 1.5 / wide) }; }

  // ---------- 画面 ----------
  #upload() {
    const c = this.#el.canvas; let g = this.#gl;
    if (!g) {
      g = c.getContext("webgl2", { antialias: true, alpha: true, powerPreference: "high-performance" }); if (!g) return this.#say(TEXT.nogl);
      c.addEventListener("webglcontextlost", (e) => { e.preventDefault(); this.#gl = null; }); c.addEventListener("webglcontextrestored", () => { this.#upload(); this.#draw(); });
      const sh = (k, s) => { const x = g.createShader(k); g.shaderSource(x, s); g.compileShader(x); if (!g.getShaderParameter(x, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(x)); return x; }, p = g.createProgram();
      g.attachShader(p, sh(g.VERTEX_SHADER, VS)); g.attachShader(p, sh(g.FRAGMENT_SHADER, FS)); g.linkProgram(p); g.useProgram(p); g.u = Object.fromEntries(["m", "t", "cut", "hot"].map((n) => [n, g.getUniformLocation(p, n)]));
      g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, CUBE, g.STATIC_DRAW); for (const i of [0, 1]) { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, 3, g.FLOAT, false, 24, i * 12); }
      g.b = g.createBuffer(); g.bindBuffer(g.ARRAY_BUFFER, g.b); for (let i = 0; i < 4; i++) { g.enableVertexAttribArray(i + 2); g.vertexAttribPointer(i + 2, 3, g.FLOAT, false, 48, i * 12); g.vertexAttribDivisor(i + 2, 1); }
      g.enable(g.DEPTH_TEST); g.enable(g.CULL_FACE); this.#gl = g;
    }
    g.bindBuffer(g.ARRAY_BUFFER, g.b); g.bufferData(g.ARRAY_BUFFER, this.#scene.data, g.STATIC_DRAW);
  }
  #view() {
    const { x, y, z, yaw, pitch, dist } = this.#cam, eye = [x + Math.sin(yaw) * Math.cos(pitch) * dist, y + Math.sin(pitch) * dist, z + Math.cos(yaw) * Math.cos(pitch) * dist], f = unit(sub([x, y, z], eye)), r = unit(cross(f, [0, 1, 0])), u = cross(r, f), a = this.#el.canvas.clientWidth / Math.max(1, this.#el.canvas.clientHeight), n = 1, F = 220, X = 1 / (FOV * a), Y = 1 / FOV, k = (F + n) / (n - F), l = (2 * F * n) / (n - F);
    const d = -dot(f, eye); return { eye, f, r, u, a, m: [r[0] * X, u[0] * Y, -f[0] * k, f[0], r[1] * X, u[1] * Y, -f[1] * k, f[1], r[2] * X, u[2] * Y, -f[2] * k, f[2], -dot(r, eye) * X, -dot(u, eye) * Y, -d * k + l, d] };
  }
  #draw() { if (!this.#raf && this.#scene && this.#cam) this.#raf = requestAnimationFrame((now) => this.#frame(now)); }
  #frame(now) {
    this.#raf = 0; const g = this.#gl, c = this.#el.canvas; if (!this.isConnected || !c.clientWidth) return; let more = false;
    if (this.#start) { if (this.#start < 0) this.#start = now; this.#t = ((now - this.#start) / 1000 / (this.#config.seconds ?? 5)) * 1.05; if (this.#t >= 1.05) { this.#t = 1.05; this.#start = 0; } else more = true; this.#clock(); }
    const want = this.#cut ? 1 : 0; if (this.#cutAt !== want) { if (!this.#cutStart) { this.#cutStart = now; this.#from = this.#cutAt; } const p = Math.min(1, (now - this.#cutStart) / 900); this.#cutAt = this.#from + (want - this.#from) * p; if (p < 1) more = true; else this.#cutStart = 0; }
    if (this.#goal) { let far = 0; for (const k in this.#goal) { const d = this.#goal[k] - this.#cam[k]; this.#cam[k] += d * 0.09; far = Math.max(far, Math.abs(d)); } if (far < 0.004) this.#goal = null; else more = true; }
    const v = this.#view(), s = Math.min(2, devicePixelRatio || 1), W = Math.round(c.clientWidth * s), H = Math.round(c.clientHeight * s); if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    if (g) { g.viewport(0, 0, W, H); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT); g.uniformMatrix4fv(g.u.m, false, v.m); g.uniform1f(g.u.t, this.#t); g.uniform1f(g.u.cut, this.#cutAt); g.uniform1f(g.u.hot, this.#hot()); g.drawArraysInstanced(g.TRIANGLES, 0, 36, this.#scene.count); }
    this.#place(v); if (more) this.#draw();
  }
  #hot() { return this.#hover >= 0 ? this.#hover : this.#piles.findIndex((p) => p.object && p.object.id === this.#selected); }
  #screen(v, p) { const m = v.m, w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15]; return { x: ((m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12]) / w + 1) / 2 * this.#el.canvas.clientWidth, y: (1 - (m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) / w) / 2 * this.#el.canvas.clientHeight, w }; }
  #tags() {
    const busy = new Set(this.#piles.map((p) => p.bin)); this.#el.tags.innerHTML = [...this.#scene.bays.keys()].map((b) => `<span class="bay${busy.has(b) ? " on" : ""}">${esc(b)}</span>`).join("") + this.#piles.map(() => `<span class="qty"></span>`).join(""); this.#el.spans = [...this.#el.tags.children];
  }
  #place(v) {
    const bays = [...this.#scene.bays.values()], hot = this.#hot(); bays.forEach((b, i) => { const e = this.#el.spans[i], at = b.busy ? [b.x, 0.05, b.z + 3.05] : [b.x, 2.75, b.z - 2.35], p = this.#screen(v, at); e.style.transform = `translate(${p.x.toFixed(1)}px,${p.y.toFixed(1)}px) translate(-50%,-50%)`; e.style.opacity = p.w < 2 || (!b.busy && this.#ray(v.eye, sub(at, v.eye), 1e9) >= 0) ? 0 : 1; });
    this.#piles.forEach((q, i) => { const e = this.#el.spans[bays.length + i], most = Math.max(...this.#piles.map((p) => p.ordered)), now = Math.min(q.ordered, Math.max(0, Math.round((this.#t - 0.02) * most))), n = this.#cut ? Math.min(now, q.needed) : now, p = this.#screen(v, [q.box.x, q.box.top(n) + 0.42, q.box.z]); if (e.dataset.n !== String(n)) { e.dataset.n = n; e.textContent = fmt(n); } e.className = i === hot ? "qty hot" : "qty"; e.style.opacity = n ? 1 : 0; e.style.transform = `translate(${p.x.toFixed(1)}px,${p.y.toFixed(1)}px) translate(-50%,-50%)`; });
  }

  // ---------- 数字与清单 ----------
  #numbers() {
    const u = esc(this.#config.unit ?? "箱"), P = this.#piles, sum = (f) => P.reduce((n, p) => n + f(p), 0), over = (p) => Math.max(0, p.ordered - p.needed), most = Math.max(...P.map((p) => p.ordered), 1), put = (s, a, b, c) => { this.#el.bar.querySelector(s).innerHTML = `${a}<b>${b}</b>${c}`; };
    put(".in", TEXT.arrive, fmt(sum((p) => p.ordered)), u); put(".need", TEXT.need, fmt(sum((p) => p.needed)), u); put(".over:not(.sum)", TEXT.over, fmt(sum(over)), u); put(".sum", TEXT.amount, fmt(sum((p) => Math.max(0, p.amount))), TEXT.yuan);
    this.#el.list.innerHTML = P.map((p, i) => `<button type="button" data-i="${i}" aria-pressed="false"><span class="name"><em>${esc(p.bin)}</em><span title="${esc(p.name)}">${esc(short(p.name))}</span></span><span class="track" style="display:block"><i style="width:${(p.ordered / most) * 100}%"></i><i style="width:${(Math.min(p.needed, p.ordered) / most) * 100}%"></i></span><span class="num"><span>已订 ${fmt(p.ordered)}　应订 <u>${fmt(p.needed)}</u></span><b>${over(p) ? "多订 " + fmt(over(p)) : "没有多订"}</b></span></button>`).join("");
    this.#seg(); this.#mark(); this.#clock();
    this.#workshop?.describe({ summary: `仓库到货模拟：${P.length} 行在途采购明细，到货 ${fmt(sum((p) => p.ordered))} ${u}，应订 ${fmt(sum((p) => p.needed))} ${u}，多订 ${fmt(sum(over))} ${u}。`, details: { piles: P.map((p) => ({ item: p.name, bin: p.bin, ordered: p.ordered, needed: p.needed })) } });
  }
  #clock() {
    if (!this.#piles.length) return; const most = Math.max(...this.#piles.map((p) => p.ordered)), now = Math.max(0, Math.round((this.#t - 0.02) * most)), n = this.#piles.reduce((k, p) => k + Math.min(now, this.#cut ? Math.min(p.needed, p.ordered) : p.ordered), 0);
    this.#el.date.innerHTML = `${this.#eta ? `预计 ${this.#eta} 到货` : TEXT.arrive}<small>${TEXT.stored} <b>${fmt(n)}</b> ${esc(this.#config.unit ?? "箱")}</small>`;
  }
  #seg() { for (const b of this.#el.bar.querySelectorAll("[data-cut]")) b.setAttribute("aria-pressed", String((b.dataset.cut === "1") === this.#cut)); for (const e of this.#el.bar.querySelectorAll(".over,.in")) e.classList.toggle("off", this.#cut); }
  #mark() { this.#el.list.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-pressed", String(!!this.#selected && this.#piles[i]?.object?.id === this.#selected))); this.#draw(); }
  #setCut(v) { if (v === this.#cut) return; this.#cut = v; this.#cutStart = 0; this.#seg(); this.#clock(); this.#draw(); }
  #play() { if (matchMedia("(prefers-reduced-motion: reduce)").matches || this.#mode === "design") { this.#t = 1.05; this.#clock(); } else { this.#t = 0; this.#start = -1; } this.#draw(); }
  #point(i) { if (i === this.#hover) return; this.#hover = i; this.#draw(); }
  #pick(i) {
    const p = this.#piles[i], again = p.object && this.#selected === p.object.id; this.#moved = !again; if (again) this.#goal = this.#home(); else { const b = p.box; this.#goal = { x: b.x + 0.6, y: 1.6, z: b.z, yaw: 0.42, pitch: 0.4, dist: 19 }; }
    this.#selected = again ? null : (p.object?.id ?? null); this.#mark();
    if (p.object && this.#mode === "run") this.dispatchEvent(new CustomEvent("workshop:select", { bubbles: true, composed: true, detail: { objectType: p.object.type, ids: again ? [] : [p.object.id] } }));
  }
  #hit(e) {
    const c = this.#el.canvas, r = c.getBoundingClientRect(), v = this.#view(), X = ((e.clientX - r.left) / r.width * 2 - 1) * FOV * v.a, Y = (1 - (e.clientY - r.top) / r.height * 2) * FOV, d = v.f.map((q, i) => q + v.r[i] * X + v.u[i] * Y); return this.#ray(v.eye, d, 1e9);
  }
  // 射线先碰到哪一堆箱子；far 是射线长度的上限
  #ray(eye, d, far) {
    let best = -1, near = far; const h = (p) => p.box.top(this.#cut ? Math.min(p.needed, p.ordered) : p.ordered);
    this.#piles.forEach((p, i) => { const lo = [p.box.x - p.box.r, 0, p.box.z - p.box.r], hi = [p.box.x + p.box.r, h(p), p.box.z + p.box.r]; let a = 0, b = 1e9; for (let k = 0; k < 3; k++) { const s = (lo[k] - eye[k]) / d[k], t = (hi[k] - eye[k]) / d[k]; a = Math.max(a, Math.min(s, t)); b = Math.min(b, Math.max(s, t)); } if (a <= b && a < near) { near = a; best = i; } }); return best;
  }
  #mouse() {
    const c = this.#el.canvas; let at = null, moved = 0;
    c.addEventListener("pointerdown", (e) => { at = [e.clientX, e.clientY]; moved = 0; c.setPointerCapture(e.pointerId); c.classList.add("drag"); });
    c.addEventListener("pointermove", (e) => { if (!this.#cam) return; if (!at) { const i = this.#hit(e); c.classList.toggle("hit", i >= 0); return this.#point(i); }
      const dx = e.clientX - at[0], dy = e.clientY - at[1]; moved += Math.abs(dx) + Math.abs(dy); if (moved < 5) return; at = [e.clientX, e.clientY]; this.#goal = null; this.#moved = true; this.#cam.yaw -= dx * 0.006; this.#cam.pitch = Math.min(1.45, Math.max(0.12, this.#cam.pitch + dy * 0.005)); this.#draw(); });
    const up = (e) => { if (at && moved < 5 && e.type === "pointerup") { const i = this.#hit(e); if (i >= 0) this.#pick(i); } at = null; c.classList.remove("drag"); }; c.addEventListener("pointerup", up); c.addEventListener("pointercancel", up); c.addEventListener("pointerleave", () => this.#point(-1));
    c.addEventListener("wheel", (e) => { e.preventDefault(); if (!this.#cam) return; this.#goal = null; this.#moved = true; this.#cam.dist = Math.min(90, Math.max(9, this.#cam.dist * Math.exp(e.deltaY * 0.001))); this.#draw(); }, { passive: false });
  }
}
const fmt = (n) => new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 }).format(n);
const short = (s) => (s.length > 38 ? `${s.slice(0, 15).trim()}…${s.slice(-21).trim()}` : s); // 尺码、颜色都写在末尾，省略中间
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
customElements.define("wwi-warehouse", Warehouse);
