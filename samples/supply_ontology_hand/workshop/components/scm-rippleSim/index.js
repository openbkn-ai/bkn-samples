// 涟漪推演：Workshop 自定义组件。原生自定义元素 + Shadow DOM，不依赖任何库。
// 选一个上游来源（如供应商），设定延期天数：从它出发，一圈圈涟漪沿“未完成记录 → 构成件 → 锚点 → 下游需求”扩散，
// 被波及的对象依次亮起，并区分“原本就有风险”和“因延期新增”。推演只在页面上算，不写回任何数据。
// 推演口径（通用、可配置）：
//   构成件新到货日 = 该来源对这个构成件未完成记录中最晚的到期日 + 延期天数；
//   锚点可交日     = 它用到的受影响构成件中最晚的新到货日 + 生产周期（天）；
//   未完成需求的承诺日期早于可交日，即判为逾期。延期 0 天的结果即“原本就有风险”。

const TEXT = {
  "zh-CN": {
    missing: "数据源缺少字段：",
    noSource: "数据源里没有未完成的上游记录",
    pick: "推演对象",
    lines: (n) => `${n} 行`,
    delay: "延期",
    days: (n) => `${n} 天`,
    replay: "重放涟漪",
    ask: "问 AI 应对方案",
    askOff: "预览与设计时不能提问",
    loading: "正在沿关系展开…",
    failed: "未能读取下游链路：",
    noStructure: "未配置构成关系或下游需求，只能推演到构成件",
    funnel: ["未完成记录", "构成件", "锚点", "需求"],
    added: "因延期新增逾期",
    base: "原本就有风险",
    qty: "数量",
    targets: (n) => `${n} 家`,
    late: (n) => `晚 ${n} 天`,
    canShip: "可交",
    promised: "承诺",
    none: "这次延期不会新增逾期",
    more: (n) => `+${n}`,
    truncated: "部分结果只读到前 5000 行",
    note: "推演只在页面上计算，不写回数据",
    coreDelay: (n, sc) => sc?.n ? `方案 +${sc.lo === sc.hi ? sc.lo : `${sc.lo}~${sc.hi}`} 天${n ? ` · 再 +${n} 天` : ""}` : `延期 ${n} 天`,
    tip: {
      source: "来源", openLines: "未完成行", parts: "涉及构成件", delay: "延期", edited: "方案改动", newly: "新增逾期", already: "原本就有风险",
      code: "编码", baseArrive: "现状最晚到货", simArrive: "推演到货", usedBy: "用于锚点", line: (due, real, left) => `交期 ${due}${real && real !== due ? `（现状 ${real}）` : ""}${left ? ` · 未到 ${left}` : ""}`,
      ready: "可交付", shift: (n) => n > 0 ? `推迟 ${n} 天` : "不受影响", bottleneck: "卡脖子构成件", openDemand: "未完成需求",
      order: "单号", target: "对象", anchor: "锚点", promised: "承诺交期", canShip: "推演可交", lateBy: "逾期", left: "未交数量",
      state: "判定", stAdded: "因延期新增逾期", stBase: "原本就有风险", stOk: "不受影响", moreLines: (n) => `另有 ${n} 行`,
    },
    cmp: {
      title: "方案对比（本次打开页面后看过的方案）", now: "现状", lines: "改动行", suppliers: "供应商", added: "新增逾期",
      targets: "影响客户", qty: "影响数量", calc: "计算中…", hint: "在右上角切换方案即可加入对比；刷新页面后清空",
      label: (name, shift, more) => `${clip(name, 6)} +${shift}${more ? ` 等${more + 1}家` : ""}`,
      head: (name, shift, more) => [shortName(name), `+${shift}天${more ? ` 等${more + 1}家` : ""}`],
    },
    scenarioNote: "方案中：基准是现状交期，涟漪 = 方案改动 + 滑块上再加的天数",
    scenarioTag: (n, lo, hi) => n ? `◆ 方案改动 ${n} 行（${lo === hi ? `+${lo}` : `+${lo}~${hi}`} 天）` : "◆ 方案中 · 这家未改动",
    extra: "再延期",
    addedScenario: "方案比现状新增逾期",
    realLoading: "正在读取现状交期…",
    realFailed: "未能读取现状交期，按方案数据推演：",
    changedMark: "★ ",
    scenarioQ: (n, lo, hi) => `（方案中已改 ${n} 行交期，${lo === hi ? `+${lo}` : `+${lo}~${hi}`} 天）`,
    question: (src, n, days, parts, anchors, added, base, targets, sc) =>
      `请做一次延期影响评估：假设「${src}」的 ${n} 行未完成记录${sc ? `按当前方案调整${sc}，并在此基础上再` : "全部"}延期 ${days} 天。` +
      `波及构成件 ${parts} 种、锚点 ${anchors} 个；因延期新增逾期需求 ${added} 条${targets ? `（涉及：${targets}）` : ""}，另有 ${base} 条原本就有风险。` +
      "请评估影响的严重程度，并给出应对方案：哪些构成件可以找替代来源或调拨库存、哪些需求要优先保障、需要提前与哪些对象沟通交期。",
    summary: (src, days, parts, anchors, added, base) =>
      `涟漪推演：「${src}」延期 ${days} 天，波及构成件 ${parts} 种、锚点 ${anchors} 个，新增逾期 ${added} 条，原本就有风险 ${base} 条。`,
  },
  "en-US": {
    missing: "The source is missing fields: ",
    noSource: "No open upstream records in the source",
    pick: "Simulate",
    lines: (n) => `${n} open`,
    delay: "Delay",
    days: (n) => `${n} d`,
    replay: "Replay",
    ask: "Ask AI for a plan",
    askOff: "Asking is off in design and preview",
    loading: "Following the relations…",
    failed: "Could not read the downstream chain: ",
    noStructure: "No structure or demand configured; simulating to parts only",
    funnel: ["Open records", "Parts", "Anchors", "Demand"],
    added: "Newly late",
    base: "Already at risk",
    qty: "Qty",
    targets: (n) => `${n}`,
    late: (n) => `${n} d late`,
    canShip: "Ready",
    promised: "Promised",
    none: "This delay adds no late demand",
    more: (n) => `+${n}`,
    truncated: "Some results were cut to the first 5000 rows",
    note: "Simulated on the page only; nothing is written back",
    coreDelay: (n, sc) => sc?.n ? `Scenario +${sc.lo === sc.hi ? sc.lo : `${sc.lo}~${sc.hi}`} d${n ? ` · +${n} d more` : ""}` : `Delay ${n} d`,
    tip: {
      source: "Source", openLines: "Open lines", parts: "Parts", delay: "Delay", edited: "Scenario edits", newly: "Newly late", already: "Already at risk",
      code: "Code", baseArrive: "Latest arrival today", simArrive: "Simulated arrival", usedBy: "Used by anchors", line: (due, real, left) => `Due ${due}${real && real !== due ? ` (today ${real})` : ""}${left ? ` · ${left} open` : ""}`,
      ready: "Ready", shift: (n) => n > 0 ? `${n} d later` : "Unaffected", bottleneck: "Bottleneck part", openDemand: "Open demand",
      order: "Key", target: "Target", anchor: "Anchor", promised: "Promised", canShip: "Simulated ready", lateBy: "Late by", left: "Open qty",
      state: "Verdict", stAdded: "Newly late", stBase: "Already at risk", stOk: "Unaffected", moreLines: (n) => `${n} more lines`,
    },
    cmp: {
      title: "Scenario comparison (seen since the page opened)", now: "Today", lines: "Edited lines", suppliers: "Sources", added: "Newly late",
      targets: "Targets", qty: "Qty", calc: "Computing…", hint: "Switch scenarios at the top right to add them; cleared on reload",
      label: (name, shift, more) => `${clip(name, 8)} +${shift}${more ? ` +${more}` : ""}`,
      head: (name, shift, more) => [clip(name, 6), `+${shift}d${more ? ` +${more}` : ""}`],
    },
    scenarioNote: "In a scenario: the baseline is today's dates; ripple = scenario edits + the extra days",
    scenarioTag: (n, lo, hi) => n ? `◆ Scenario edits: ${n} lines (+${lo === hi ? lo : `${lo}~${hi}`} d)` : "◆ Scenario · no edits here",
    extra: "Extra",
    addedScenario: "Newly late vs today",
    realLoading: "Reading today's dates…",
    realFailed: "Could not read today's dates; using the scenario data: ",
    changedMark: "★ ",
    scenarioQ: (n, lo, hi) => ` (the scenario already moves ${n} lines by +${lo === hi ? lo : `${lo}~${hi}`} d)`,
    question: (src, n, days, parts, anchors, added, base, targets, sc) =>
      `Assess a delay: suppose the ${n} open records of "${src}"${sc || ""} slip ${days} more days. ${parts} parts and ${anchors} anchors are affected; ` +
      `${added} demands become late${targets ? ` (${targets})` : ""}, ${base} were already at risk. Assess severity and propose actions.`,
    summary: (src, days, parts, anchors, added, base) =>
      `Ripple simulation: "${src}" slips ${days} days; ${parts} parts, ${anchors} anchors, ${added} newly late, ${base} already at risk.`,
  },
};

const STYLE = `
:host { display: block; height: 100%; color: var(--workshop-color-text, #1f2329);
  font-family: var(--workshop-font-family, system-ui, sans-serif); font-size: var(--workshop-font-size, 13px);
  --rs-primary: var(--workshop-color-primary, #1f6feb); --rs-risk: var(--workshop-color-danger, #d92d20);
  --rs-warn: var(--workshop-color-warning, #f79009); --rs-muted: var(--workshop-color-text-muted, #646a73);
  --rs-surface: var(--workshop-color-surface, #fff); --rs-border: var(--workshop-color-border, #dfe5ec);
  --rs-wave: var(--rs-risk); --rs-spark: var(--rs-risk); }
.root { height: 100%; box-sizing: border-box; padding: 6px 8px; display: flex; flex-direction: column; gap: 6px; container-type: inline-size; }
.bar { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
.bar label { display: inline-flex; gap: 6px; align-items: center; color: var(--rs-muted); font-size: 12px; white-space: nowrap; min-width: 0; }
select { font: inherit; font-size: 12px; color: inherit; background: var(--rs-surface); border: 1px solid var(--rs-border);
  border-radius: var(--workshop-radius, 4px); padding: 3px 6px; max-width: 260px; min-width: 0; }
input[type=range] { width: 180px; min-width: 60px; accent-color: var(--rs-risk); }
.dval { font-size: 18px; font-weight: 700; color: var(--rs-risk); font-variant-numeric: tabular-nums; min-width: 56px; }
.btn { all: unset; cursor: pointer; font-size: 12px; padding: 3px 10px; border-radius: var(--workshop-radius, 4px);
  border: 1px solid var(--rs-border); color: var(--rs-muted); }
.btn:hover, .btn:focus-visible { border-color: var(--rs-primary); color: var(--rs-primary); }
.btn.hot { border-color: color-mix(in srgb, var(--rs-risk) 60%, transparent); color: var(--rs-risk); background: color-mix(in srgb, var(--rs-risk) 8%, transparent); }
.btn[disabled] { opacity: .45; cursor: not-allowed; }
.spacer { flex: 1; }
.tip { position: absolute; z-index: 5; pointer-events: none; min-width: 200px; max-width: 300px; padding: 8px 10px; font-size: 12px; line-height: 1.5;
  border-radius: var(--workshop-radius, 6px); background: var(--rs-surface); border: 1px solid var(--rs-border); box-shadow: 0 6px 20px rgba(0,0,0,.18); }
.tip[hidden] { display: none; }
.tip .k { display: inline-block; font-size: 10.5px; padding: 0 6px; border-radius: 8px; margin-right: 6px; color: #fff; background: var(--rs-primary); vertical-align: 1px; }
.tip .k.add { background: var(--rs-risk); } .tip .k.base { background: var(--rs-warn); } .tip .k.ok { background: var(--rs-muted); }
.tip h4 { margin: 0 0 4px; font-size: 13px; font-weight: 600; display: inline; }
.tip dl { margin: 6px 0 0; display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; }
.tip dt { color: var(--rs-muted); white-space: nowrap; } .tip dd { margin: 0; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.tip dd.hot { color: var(--rs-risk); font-weight: 600; } .tip dd.warm { color: var(--rs-warn); }
.tip ul { margin: 6px 0 0; gap: 2px; } .tip li { background: none; padding: 0; font-size: 11.5px; color: var(--rs-muted); border: 0; }
.n[data-tip], .core[data-tip] { cursor: pointer; }
.focus .e, .focus .flow { opacity: .05 !important; }
.focus .e.lit { opacity: .95 !important; }
.focus .flow.lit { opacity: 1 !important; }
.focus .n { opacity: .22 !important; }
.focus .n.lit { opacity: 1 !important; }
.n.on circle { stroke-width: 2.5; }
.cmp { border: 1px solid var(--rs-border); border-radius: var(--workshop-radius, 6px); padding: 6px 8px; }
.cmp .h { font-size: 11.5px; color: var(--rs-muted); margin-bottom: 4px; }
.cmp table { width: 100%; border-collapse: collapse; font-size: 11.5px; font-variant-numeric: tabular-nums; table-layout: fixed; }
.cmp th, .cmp td { padding: 3px 4px; text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cmp th:first-child, .cmp td:first-child { text-align: left; color: var(--rs-muted); width: 58px; }
.cmp th { font-weight: 600; font-size: 11px; white-space: normal; line-height: 1.25; vertical-align: bottom; }
.cmp th small { display: block; font-weight: 400; font-size: 10px; opacity: .8; }
.cmp th.cur, .cmp td.cur { background: color-mix(in srgb, var(--rs-risk) 12%, transparent); }
.cmp td.hot { color: var(--rs-risk); font-weight: 700; }
.cmp .f { font-size: 10.5px; color: var(--rs-muted); margin-top: 4px; }
.tag { font-size: 12px; padding: 2px 8px; border-radius: 10px; color: var(--rs-risk); border: 1px solid color-mix(in srgb, var(--rs-risk) 50%, transparent);
  background: color-mix(in srgb, var(--rs-risk) 8%, transparent); white-space: nowrap; }
.tag.calm { color: var(--rs-muted); border-color: var(--rs-border); background: none; }
.main { flex: 1; min-height: 0; display: flex; gap: 10px; }
.stage { flex: 1; min-width: 0; position: relative; }
svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.ring { fill: none; stroke: var(--rs-border); stroke-dasharray: 2 5; }
.ringlabel { font-size: 10px; fill: var(--rs-muted); letter-spacing: .1em; }
.wave { fill: none; stroke: var(--rs-risk); stroke-width: 2; opacity: 0; transform-box: fill-box; transform-origin: center;
  animation: wave 2.2s cubic-bezier(.2,.6,.3,1) forwards; animation-delay: var(--t); }
.ambient { fill: none; stroke: var(--rs-risk); opacity: 0; transform-box: fill-box; transform-origin: center; animation: ambient 3.6s ease-out infinite; animation-delay: var(--t); }
.e { fill: none; stroke-width: 1; opacity: 0; animation: light .45s ease-out forwards; animation-delay: var(--t); }
.e.base { stroke: var(--rs-warn); --to: .28; }
.e.add { stroke: var(--rs-risk); stroke-width: 1.4; --to: .75; }
.e.hit { stroke: var(--rs-primary); --to: .3; }
.e.mp { stroke: var(--rs-primary); stroke-width: .8; --to: .12; }
.e.mp.hot { stroke: var(--rs-risk); --to: .18; }
.n { opacity: 0; animation: pop .5s cubic-bezier(.2,1.6,.4,1) forwards; animation-delay: var(--t); cursor: default; }
.n circle { stroke: var(--rs-surface); stroke-width: 1.5; }
.n.add circle { fill: var(--rs-risk); filter: drop-shadow(0 0 5px var(--rs-risk)); }
.n.base circle { fill: var(--rs-warn); opacity: .75; }
.n.hit circle { fill: var(--rs-primary); }
.n.ok circle { fill: var(--rs-muted); opacity: .5; }
.n text { font-size: 10.5px; fill: var(--workshop-color-text, #1f2329); paint-order: stroke; stroke: var(--rs-surface); stroke-width: 3px; stroke-linejoin: round; }
.n.add text { fill: var(--rs-risk); font-weight: 600; }
.n.more text { fill: var(--rs-muted); }
.core circle.c1 { fill: var(--rs-risk); filter: drop-shadow(0 0 14px var(--rs-risk)); }
.core text { font-size: 12px; font-weight: 600; fill: var(--workshop-color-text, #1f2329); paint-order: stroke; stroke: var(--rs-surface); stroke-width: 4px; }
.side { width: 270px; flex: none; display: flex; flex-direction: column; gap: 8px; overflow: auto; }
.funnel { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; }
.funnel div { padding: 6px 4px; border-radius: var(--workshop-radius, 4px); background: color-mix(in srgb, var(--rs-primary) 7%, transparent); text-align: center; }
.funnel b { display: block; font-size: 18px; font-variant-numeric: tabular-nums; }
.funnel span { font-size: 10.5px; color: var(--rs-muted); }
.big { padding: 10px 12px; border-radius: var(--workshop-radius, 6px); border: 1px solid color-mix(in srgb, var(--rs-risk) 45%, transparent);
  background: color-mix(in srgb, var(--rs-risk) 7%, transparent); }
.big .k { font-size: 12px; color: var(--rs-risk); }
.big .v { font-size: 30px; font-weight: 700; color: var(--rs-risk); line-height: 1.15; font-variant-numeric: tabular-nums; }
.big .s { font-size: 11px; color: var(--rs-muted); }
.big.calm { border-color: var(--rs-border); background: none; }
.big.calm .k, .big.calm .v { color: var(--workshop-color-success, #12b76a); }
.basebox { font-size: 12px; color: var(--rs-muted); display: flex; gap: 6px; align-items: center; }
.basebox i { width: 8px; height: 8px; border-radius: 50%; background: var(--rs-warn); }
ul { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 4px; }
li { font-size: 12px; padding: 4px 6px; border-radius: var(--workshop-radius, 4px); background: color-mix(in srgb, var(--rs-risk) 5%, transparent); }
li .t { display: flex; justify-content: space-between; gap: 6px; }
li .t b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
li .t em { font-style: normal; color: var(--rs-risk); white-space: nowrap; }
li .d { color: var(--rs-muted); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hint { color: var(--rs-muted); font-size: 12px; }
@keyframes wave { 0% { transform: scale(.05); opacity: .9; } 100% { transform: scale(1.08); opacity: 0; } }
@keyframes ambient { 0% { transform: scale(.1); opacity: .35; } 70% { opacity: .05; } 100% { transform: scale(1.1); opacity: 0; } }
@keyframes light { to { opacity: var(--to, .4); } }
@keyframes pop { 0% { opacity: 0; transform: scale(.2); } 100% { opacity: 1; transform: scale(1); } }
.n { transform-box: fill-box; transform-origin: center; }
.still .wave, .still .ambient { display: none; }
.still .e, .still .n { animation: none; opacity: 1; }
.still .e { opacity: var(--to, .4); }

/* 雷达扫描、轨道环、流光粒子、脉冲（两种配色都有） */
.sweep { transform-box: view-box; transform-origin: 0 0; animation: spin 7s linear infinite; }
.sweep path { fill: var(--rs-wave); }
.sweep line { stroke: var(--rs-wave); stroke-width: 1.2; opacity: .7; }
.orbit { fill: none; stroke: var(--rs-risk); stroke-width: 1.2; transform-box: fill-box; transform-origin: center; }
.orbit.o1 { stroke-dasharray: 3 6; opacity: .7; animation: spin 9s linear infinite; }
.orbit.o2 { stroke-dasharray: 18 10 2 10; opacity: .45; animation: spin 14s linear infinite reverse; }
.flow { fill: none; stroke: var(--rs-spark); stroke-width: 1.8; stroke-linecap: round; stroke-dasharray: 1.5 22; opacity: 0;
  animation: light .3s ease-out var(--t) forwards, flow 1.6s linear var(--t) infinite; --to: .95; }
.pulse { fill: none; stroke: var(--rs-risk); stroke-width: 1.5; transform-box: fill-box; transform-origin: center;
  animation: pulse 2.2s ease-out infinite; animation-delay: calc(var(--t) + .5s); opacity: 0; }
.core .c0 { fill: url(#rs-core); opacity: .55; transform-box: fill-box; transform-origin: center; animation: breathe 2.4s ease-in-out infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes flow { to { stroke-dashoffset: -47; } }
@keyframes pulse { 0% { transform: scale(1); opacity: .9; } 100% { transform: scale(3); opacity: 0; } }
@keyframes breathe { 50% { transform: scale(1.25); opacity: .9; } }
.still .sweep, .still .orbit, .still .pulse, .still .c0 { animation: none; }
.still .flow, .still .pulse { display: none; }

/* 霓虹配色：深空底、青色扫描、品红风险、琥珀存量风险 */
:host([data-style="neon"]) { color: #d6e6ff; --rs-primary: #22d3ee; --rs-risk: #ff2d78; --rs-warn: #ffb547; --rs-muted: #7088b0;
  --rs-surface: #071125; --rs-border: rgba(90,170,255,.22); --rs-wave: #3ae0ff; --rs-spark: #fff3f8; }
:host([data-style="neon"]) .root { border-radius: var(--workshop-radius, 8px); padding: 10px 12px;
  background:
    radial-gradient(ellipse 55% 60% at 40% 52%, rgba(255,45,120,.16), transparent 70%),
    radial-gradient(ellipse 80% 90% at 40% 50%, rgba(34,140,255,.18), transparent 75%),
    linear-gradient(rgba(80,160,255,.06) 1px, transparent 1px) 0 0 / 28px 28px,
    linear-gradient(90deg, rgba(80,160,255,.06) 1px, transparent 1px) 0 0 / 28px 28px,
    linear-gradient(160deg, #040914 0%, #071630 55%, #0b0a24 100%); }
:host([data-style="neon"]) .bar label { color: #8fb3e6; }
:host([data-style="neon"]) select { background: rgba(8,22,48,.9); border-color: rgba(58,224,255,.35); color: #d6e6ff; }
:host([data-style="neon"]) .dval { color: #ff4d8d; text-shadow: 0 0 10px rgba(255,45,120,.8); font-size: 20px; }
:host([data-style="neon"]) .btn { border-color: rgba(58,224,255,.4); color: #8be9ff; background: rgba(34,211,238,.06); }
:host([data-style="neon"]) .btn:hover, :host([data-style="neon"]) .btn:focus-visible { box-shadow: 0 0 12px rgba(58,224,255,.5); color: #fff; }
:host([data-style="neon"]) .btn.hot { border-color: rgba(255,45,120,.7); color: #ff7aa8; background: linear-gradient(90deg, rgba(255,45,120,.18), rgba(140,60,255,.18)); }
:host([data-style="neon"]) .btn.hot:hover { box-shadow: 0 0 14px rgba(255,45,120,.7); color: #fff; }
:host([data-style="neon"]) .ring { stroke: rgba(58,224,255,.28); stroke-dasharray: 1 6; }
:host([data-style="neon"]) .ringlabel { fill: #5fd4ff; letter-spacing: .3em; font-size: 10px; }
:host([data-style="neon"]) .wave { stroke: var(--rs-wave); stroke-width: 2.4; filter: drop-shadow(0 0 6px var(--rs-wave)); }
:host([data-style="neon"]) .wave.w0 { stroke: var(--rs-risk); filter: drop-shadow(0 0 8px var(--rs-risk)); }
:host([data-style="neon"]) .ambient { stroke: var(--rs-wave); }
:host([data-style="neon"]) .e.add { filter: drop-shadow(0 0 3px var(--rs-risk)); --to: .85; }
:host([data-style="neon"]) .e.hit { --to: .45; }
:host([data-style="neon"]) .e.mp { --to: .16; }
:host([data-style="neon"]) .e.mp.hot { --to: .26; }
:host([data-style="neon"]) .n circle { stroke: rgba(255,255,255,.65); stroke-width: .8; }
:host([data-style="neon"]) .n.add circle { filter: drop-shadow(0 0 6px var(--rs-risk)) drop-shadow(0 0 2px #fff); }
:host([data-style="neon"]) .n.hit circle { filter: drop-shadow(0 0 5px var(--rs-primary)); }
:host([data-style="neon"]) .n.base circle { filter: drop-shadow(0 0 4px var(--rs-warn)); opacity: .9; }
:host([data-style="neon"]) .n.ok circle { fill: #3a4d70; opacity: .8; }
:host([data-style="neon"]) .n text { fill: #b9cff0; stroke: #050c1c; }
:host([data-style="neon"]) .n.add text { fill: #ff6b9d; }
:host([data-style="neon"]) .core circle.c1 { fill: #ff2d78; stroke: #fff; stroke-width: 1.5; filter: drop-shadow(0 0 10px #ff2d78) drop-shadow(0 0 22px #ff2d78); }
:host([data-style="neon"]) .core text { fill: #fff; stroke: #050c1c; }
:host([data-style="neon"]) .core text.dd { fill: #ff6b9d; }
:host([data-style="neon"]) .funnel div { background: linear-gradient(180deg, rgba(34,211,238,.12), rgba(34,211,238,.03)); border: 1px solid rgba(58,224,255,.22); }
:host([data-style="neon"]) .funnel b { color: #7ff0ff; text-shadow: 0 0 8px rgba(58,224,255,.7); }
:host([data-style="neon"]) .funnel span { color: #7c9cc8; }
:host([data-style="neon"]) .big { background: linear-gradient(135deg, rgba(255,45,120,.2), rgba(120,40,255,.12)); border-color: rgba(255,45,120,.55);
  box-shadow: 0 0 22px rgba(255,45,120,.25), inset 0 0 18px rgba(255,45,120,.12); }
:host([data-style="neon"]) .big .k { color: #ff8fb5; letter-spacing: .08em; }
:host([data-style="neon"]) .big .v { color: #fff; font-size: 44px; text-shadow: 0 0 10px #ff2d78, 0 0 26px #ff2d78; }
:host([data-style="neon"]) .big .s { color: #c3a6c9; }
:host([data-style="neon"]) .big.calm { background: rgba(18,183,106,.08); border-color: rgba(18,220,130,.4); box-shadow: 0 0 18px rgba(18,220,130,.2); }
:host([data-style="neon"]) .big.calm .v { color: #4dffb0; text-shadow: 0 0 14px #12dc82; }
:host([data-style="neon"]) .basebox { color: #e8c48a; }
:host([data-style="neon"]) .basebox i { box-shadow: 0 0 8px var(--rs-warn); }
:host([data-style="neon"]) li { background: rgba(255,45,120,.07); border-left: 2px solid #ff2d78; border-radius: 2px; }
:host([data-style="neon"]) li .t em { color: #ff6b9d; }
:host([data-style="neon"]) li .d { color: #7c94bb; }
:host([data-style="neon"]) .hint { color: #5f7aa3; }
:host([data-style="neon"]) .tip { background: rgba(5,12,30,.94); border-color: rgba(58,224,255,.45); color: #d6e6ff;
  box-shadow: 0 0 18px rgba(58,224,255,.25), 0 8px 24px rgba(0,0,0,.5); backdrop-filter: blur(4px); }
:host([data-style="neon"]) .tip .k { color: #041022; box-shadow: 0 0 8px currentColor; }
:host([data-style="neon"]) .tip .k.add { color: #fff; box-shadow: 0 0 10px #ff2d78; }
:host([data-style="neon"]) .tip dt { color: #7c9cc8; }
:host([data-style="neon"]) .tip dd.hot { color: #ff6b9d; text-shadow: 0 0 8px rgba(255,45,120,.6); }
:host([data-style="neon"]) .tip li { color: #8fa8cf; }
:host([data-style="neon"]) .n.on circle { stroke: #fff; }
:host([data-style="neon"]) .cmp { border-color: rgba(58,224,255,.25); background: linear-gradient(180deg, rgba(34,211,238,.08), rgba(34,211,238,.02)); }
:host([data-style="neon"]) .cmp .h, :host([data-style="neon"]) .cmp .f, :host([data-style="neon"]) .cmp td:first-child { color: #7c9cc8; }
:host([data-style="neon"]) .cmp th { color: #8be9ff; }
:host([data-style="neon"]) .cmp th.cur, :host([data-style="neon"]) .cmp td.cur { background: rgba(255,45,120,.16); }
:host([data-style="neon"]) .cmp td.hot { color: #ff6b9d; text-shadow: 0 0 8px rgba(255,45,120,.6); }
:host([data-style="neon"]) .tag { color: #ffd0e2; border-color: rgba(255,45,120,.7); background: rgba(255,45,120,.16); box-shadow: 0 0 10px rgba(255,45,120,.45); }
:host([data-style="neon"]) .tag.calm { color: #8fb3e6; border-color: rgba(58,224,255,.35); background: rgba(34,211,238,.06); box-shadow: none; }
:host([data-style="neon"]) input[type=range] { -webkit-appearance: none; appearance: none; height: 4px; border-radius: 2px; cursor: pointer;
  background: linear-gradient(90deg, #22d3ee, #ff2d78); box-shadow: 0 0 8px rgba(255,45,120,.5); }
:host([data-style="neon"]) input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; width: 14px; height: 14px; border-radius: 50%;
  background: #fff; border: 2px solid #ff2d78; box-shadow: 0 0 10px #ff2d78; }
:host([data-style="neon"]) input[type=range]::-moz-range-thumb { width: 12px; height: 12px; border-radius: 50%; background: #fff; border: 2px solid #ff2d78; box-shadow: 0 0 10px #ff2d78; }
:host([data-style="neon"]) .side::-webkit-scrollbar { width: 4px; }
:host([data-style="neon"]) .side::-webkit-scrollbar-thumb { background: rgba(58,224,255,.3); border-radius: 2px; }
/* 窄屏：工具栏换行不拆字，摘要（漏斗 + 新增逾期）挪到图上方一行，明细列表不显示；放最后以压过霓虹配色的字号 */
@container (max-width: 640px) {
  .bar label:first-child { flex: 1 1 100%; } .bar label:first-child select { flex: 1; max-width: none; }
  .bar label:nth-child(2) { flex: 1 1 auto; } .bar label:nth-child(2) input { flex: 1; width: auto; }
  .main { flex-direction: column; } .stage { flex: 1; min-height: 240px; }
  .side { order: -1; width: auto; overflow: visible; display: grid; grid-template-columns: 1fr auto; align-items: stretch; }
  .side .cmp, .side .basebox, .side ul { display: none; }
  .big { padding: 4px 10px; display: flex; flex-direction: column; justify-content: center; } .big .s { display: none; }
  .big .v, :host([data-style="neon"]) .big .v { font-size: 22px; }
  .funnel b { font-size: 15px; } .funnel div { padding: 4px 2px; }
}
@container (max-width: 380px) { .side { grid-template-columns: 1fr; } }
`;

const ID = /^[A-Za-z_][A-Za-z0-9_]*$/;
const CAP = 5000;
const IN_MAX = 500;
const DAY = 86400000;

class RippleSimElement extends HTMLElement {
  #config = {};
  #data = null;
  #locale = "zh-CN";
  #mode = "run";
  #workshop = null;
  #source = null; // 当前推演的来源
  #delay = null;
  #chains = new Map(); // 来源 → { status, roots: Map(part → Set(anchor)), demand: [...], error }
  #result = null;
  #variables = {};
  #scenario = null; // 页面当前方案的 id；没有方案为 null
  #reals = null; // 方案中：{ status, map: 主键 → 现状到期日, error }
  #picked = null; // 从页面筛选同步来的推演对象
  #debounce = null;
  #sliding = false; // 手正按在延期滑块上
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
    this.#root.addEventListener("pointermove", (event) => this.#hover(event));
    this.#root.addEventListener("pointerleave", () => this.#hover(null));
    this.#root.addEventListener("change", (event) => {
      if (event.target.matches("select[data-source]")) { this.#source = event.target.value; this.#render(); }
      // 松手：按最后的天数重画一次（工具栏也一起）。
      if (event.target.matches("input[data-delay]")) { this.#sliding = false; clearTimeout(this.#debounce); this.#render(); }
    });
    this.#root.addEventListener("pointerdown", (event) => { if (event.target.matches?.("input[data-delay]")) this.#sliding = true; });
    for (const type of ["pointerup", "pointercancel"]) this.#root.addEventListener(type, () => { this.#sliding = false; });
    this.#root.addEventListener("input", (event) => {
      if (!event.target.matches("input[data-delay]")) return;
      this.#delay = Number(event.target.value);
      const label = this.#root.querySelector(".dval");
      if (label) label.textContent = this.#text.days(this.#delay);
      clearTimeout(this.#debounce);
      this.#debounce = setTimeout(() => this.#render(), 180);
    });
  }

  // 平台每次页面更新（如拖基准日期）都会把同一份配置再传一遍；内容没变就不清缓存、不重查。
  #configKey = null;
  set config(value) { const key = JSON.stringify(value ?? {}); if (key === this.#configKey) return; this.#configKey = key; this.#config = value ?? {}; this.dataset.style = this.#config.visualStyle === "theme" ? "theme" : "neon"; this.#chains.clear(); this.#render(); }
  set data(value) { this.#data = value; this.#chains.clear(); this.#reals = null; this.#render(); }
  set locale(value) { this.#locale = TEXT[value] ? value : "zh-CN"; this.#render(); }
  set mode(value) { this.#mode = value ?? "run"; this.#render(); }
  set workshop(value) { this.#workshop = value; this.#render(); }
  set variables(value) {
    this.#variables = value ?? {};
    const sc = this.#variables.$scenario ? String(this.#variables.$scenario) : null;
    if (sc !== this.#scenario) {
      this.#scenario = sc; this.#reals = null;
      // 进入方案时滑块归零：先看方案本身的影响；离开方案时回到默认延期。
      this.#delay = sc ? 0 : null; this.#autoPick = !!sc;
    }
    const v = this.#config.sourceVariable ? pickValue(this.#variables[this.#config.sourceVariable]) : "";
    if (v && v !== this.#picked) { this.#picked = v; this.#source = v; this.#autoPick = false; }
    this.#render();
  }
  #autoPick = false;
  set theme(_value) {}

  connectedCallback() {
    if (!this.dataset.style) this.dataset.style = "neon";
    this.#resize = new ResizeObserver(() => {
      const box = this.#root.querySelector(".stage")?.getBoundingClientRect();
      if (box && (Math.abs(box.width - this.#width) > 2 || Math.abs(box.height - this.#height) > 2)) this.#render();
    });
    this.#resize.observe(this);
    this.#render();
  }

  disconnectedCallback() { this.#resize?.disconnect(); clearTimeout(this.#debounce); }

  get #text() { return TEXT[this.#locale]; }
  get #still() {
    if (this.#config.animate === false) return true;
    try { return globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false; } catch { return false; }
  }

  // ---------- 上游记录（数据源） ----------
  #records() {
    const roles = this.#config.fieldRoles ?? {};
    const keys = new Set((this.#data?.fields ?? []).map((f) => f.key));
    const missing = ["source", "part", "due"].filter((r) => !roles[r] || !keys.has(roles[r]));
    if (missing.length) return { missing };
    const open = new Set(list(this.#config.openValues));
    const rows = (this.#data?.rows ?? []).map((row) => ({
      source: str(row[roles.source]), part: str(row[roles.part]), partLabel: roles.partLabel ? str(row[roles.partLabel]) : "",
      due: day(row[roles.due]), done: roles.done ? Number(row[roles.done]) : NaN, plan: roles.plan ? Number(row[roles.plan]) : NaN,
      status: roles.status ? str(row[roles.status]) : "", object: row._object ?? null, real: "",
    })).filter((r) => r.source && r.part && r.due
      && (!open.size || !roles.status || open.has(r.status))
      && !(Number.isFinite(r.done) && Number.isFinite(r.plan) && r.done >= r.plan));
    return { rows };
  }

  // ---------- 方案中：读现状到期日（只读 Cypher，按主键） ----------
  async #loadReals(rows) {
    const c = this.#config, roles = c.fieldRoles ?? {};
    const keyField = c.recordKeyField, due = roles.due;
    const type = rows.find((r) => r.object?.type)?.object.type;
    const entry = { status: "loading", map: new Map(), scenario: this.#scenario };
    this.#reals = entry;
    if (!this.#workshop || !keyField || !ID.test(keyField) || !ID.test(due ?? "") || !type || !ID.test(type)) {
      entry.status = "failed"; entry.error = "recordKeyField"; return;
    }
    const ids = [...new Set(rows.map((r) => r.object?.id).filter((x) => x != null).map(String))];
    try {
      for (let i = 0; i < ids.length; i += IN_MAX) {
        const chunk = ids.slice(i, i + IN_MAX);
        const run = (list) => this.#workshop.query({ kind: "cypher",
          statement: `MATCH (o:${type}) WHERE o.${keyField} IN $ids RETURN o.${keyField} AS k, o.${due} AS d LIMIT ${CAP}`, params: { ids: list } });
        let res = await run(chunk);
        // 主键是数值属性时，字符串匹配不到，换成数字再查一次。
        if (!(res?.rows ?? []).length && chunk.every((x) => /^-?\d+$/.test(x))) res = await run(chunk.map(Number));
        for (const row of res?.rows ?? []) entry.map.set(String(row.k), day(row.d));
      }
      entry.status = "ok";
    } catch (error) {
      entry.status = "failed"; entry.error = error?.message || String(error);
    }
    if (this.#reals === entry) this.#render();
  }

  // 平台一个列表参数最多 500 个值：分批查，结果合并。
  async #queryIn(statement, values) {
    const out = { rows: [], truncated: false };
    for (let i = 0; i < values.length; i += IN_MAX) {
      const r = await this.#workshop.query({ kind: "cypher", statement, params: { list: values.slice(i, i + IN_MAX) } });
      out.rows.push(...(r?.rows ?? [])); out.truncated ||= !!r?.truncated;
    }
    return out;
  }

  // ---------- 下游链路（只读 Cypher，按来源缓存） ----------
  async #loadChain(source, parts) {
    const c = this.#config;
    if (this.#chains.has(source) || !this.#workshop) return;
    const okS = [c.structureObjectType, c.structureRootField, c.structurePartField].every((v) => v && ID.test(v));
    const dFields = { anchor: c.demandAnchorField, key: c.demandKeyField, label: c.demandLabelField, anchorLabel: c.demandAnchorLabelField,
      due: c.demandDueField, plan: c.demandPlanField, done: c.demandDoneField, shipped: c.demandShipDateField };
    const okD = c.demandObjectType && ID.test(c.demandObjectType) && dFields.anchor && dFields.due && Object.values(dFields).every((v) => !v || ID.test(v));
    const entry = { status: okS && okD ? "loading" : "none", roots: new Map(), demand: [], truncated: false };
    this.#chains.set(source, entry);
    if (entry.status === "none") return;
    try {
      const s = await this.#queryIn(`MATCH (o:${c.structureObjectType}) WHERE o.${c.structurePartField} IN $list RETURN DISTINCT o.${c.structurePartField} AS part, o.${c.structureRootField} AS root LIMIT ${CAP}`, parts);
      const anchors = new Set();
      for (const row of s?.rows ?? []) {
        const p = str(row.part), a = str(row.root);
        if (!p || !a) continue;
        if (!entry.roots.has(p)) entry.roots.set(p, new Set());
        entry.roots.get(p).add(a); anchors.add(a);
      }
      entry.truncated = !!s?.truncated;
      if (anchors.size) {
        const ret = Object.entries(dFields).filter(([, v]) => v).map(([k, v]) => `o.${v} AS ${k}`).join(", ");
        const d = await this.#queryIn(`MATCH (o:${c.demandObjectType}) WHERE o.${dFields.anchor} IN $list RETURN ${ret} LIMIT ${CAP}`, [...anchors]);
        entry.demand = (d?.rows ?? []).map((row) => ({
          anchor: str(row.anchor), key: row.key == null ? "" : String(row.key), label: str(row.label), anchorLabel: str(row.anchorLabel),
          due: day(row.due), plan: Number(row.plan), done: Number(row.done), shipped: day(row.shipped),
        })).filter((r) => r.anchor && r.due);
        entry.truncated ||= !!d?.truncated;
      }
      entry.status = "ok";
    } catch (error) {
      entry.status = "failed";
      entry.error = error?.message || String(error);
    }
    if (this.#source === source || source.startsWith("§")) this.#render();
  }

  // ---------- 推演 ----------
  #simulate(lines, chain, delay, asOf) {
    const lead = Number(this.#config.leadDays ?? 7);
    const parts = new Map();
    for (const l of lines) {
      const p = parts.get(l.part) ?? { key: l.part, label: l.partLabel || l.part, lines: [], base: 0, sim: 0 };
      p.lines.push(l);
      const t = toTime(l.due), r = l.real ? toTime(l.real) : t;
      p.base = Math.max(p.base, r); p.sim = Math.max(p.sim, t + delay * DAY);
      parts.set(l.part, p);
    }
    const anchors = new Map();
    if (chain?.status === "ok") {
      for (const p of parts.values()) for (const a of chain.roots.get(p.key) ?? []) {
        const x = anchors.get(a) ?? { key: a, label: a, parts: [], base: 0, sim: 0, demands: [] };
        x.parts.push(p);
        x.base = Math.max(x.base, p.base + lead * DAY); x.sim = Math.max(x.sim, p.sim + lead * DAY);
        anchors.set(a, x);
      }
      for (const d of chain.demand) {
        const x = anchors.get(d.anchor);
        if (!x) continue;
        if (d.anchorLabel) x.label = d.anchorLabel;
        // 基准日期时仍未交付完：发货量不足，或发货日期在基准日期之后。
        const open = (Number.isFinite(d.done) && Number.isFinite(d.plan) && d.done < d.plan) || (d.shipped && d.shipped > asOf) || (!d.shipped && !Number.isFinite(d.done));
        if (!open) continue;
        const due = toTime(d.due);
        const base = due < x.base, sim = due < x.sim;
        x.demands.push({ ...d, anchorLabel: x.label, base, sim, added: sim && !base, lateDays: Math.round((x.sim - due) / DAY), ready: fromTime(x.sim), readyBase: fromTime(x.base) });
      }
    }
    const demands = [...anchors.values()].flatMap((x) => x.demands);
    const added = demands.filter((d) => d.added).sort((a, b) => b.lateDays - a.lateDays);
    const base = demands.filter((d) => d.base);
    return {
      parts: [...parts.values()], anchors: [...anchors.values()], demands, added, base,
      addedQty: added.reduce((s, d) => s + (Number.isFinite(d.plan) ? d.plan - (Number.isFinite(d.done) ? d.done : 0) : 0), 0),
      addedTargets: [...new Set(added.map((d) => d.label).filter(Boolean))],
    };
  }

  // ---------- 渲染 ----------
  #render() {
    if (!this.isConnected) return;
    const text = this.#text;
    const c = this.#config;
    const { rows, missing } = this.#records();
    if (missing) { this.#root.innerHTML = `<div class="hint">${text.missing}${missing.join("、")}</div>`; return; }
    if (!rows.length) { this.#root.innerHTML = `<div class="hint">${text.noSource}</div>`; this.#workshop?.describe({ summary: text.noSource }); return; }
    // 方案中：把现状到期日挂到每一行上，改过的行记下改了几天。
    const inScenario = !!this.#scenario;
    if (inScenario && !this.#reals) this.#loadReals(rows);
    const reals = inScenario ? this.#reals : null;
    const changed = new Map(); // 来源 → [改动天数]
    if (reals?.status === "ok") {
      for (const r of rows) {
        const real = reals.map.get(String(r.object?.id));
        if (!real) continue;
        r.real = real;
        const shift = Math.round((toTime(r.due) - toTime(real)) / DAY);
        if (shift) (changed.get(r.source) ?? changed.set(r.source, []).get(r.source)).push(shift);
      }
    }
    const bySource = new Map();
    for (const r of rows) (bySource.get(r.source) ?? bySource.set(r.source, []).get(r.source)).push(r);
    const sources = [...bySource.entries()].sort((a, b) => (changed.get(b[0])?.length ?? 0) - (changed.get(a[0])?.length ?? 0) || b[1].length - a[1].length);
    if (this.#autoPick && reals?.status === "ok") { this.#autoPick = false; if (changed.size) this.#source = sources[0][0]; }
    if (!bySource.has(this.#source)) this.#source = sources[0][0];
    const maxDelay = Math.max(5, Number(c.maxDelay ?? 60));
    if (this.#delay === null) this.#delay = Math.min(maxDelay, Number(c.defaultDelay ?? 15));
    const lines = bySource.get(this.#source);
    if (!this.#chains.has(this.#source)) this.#loadChain(this.#source, [...new Set(lines.map((l) => l.part))]);
    const chain = this.#chains.get(this.#source);
    const asOf = day(this.#data?.asOf) || day(new Date().toISOString());
    const res = this.#simulate(lines, chain, this.#delay, asOf);
    // 整个方案的影响：所有改了交期的行合在一起，以现状为基准、不加滑块天数。
    if (inScenario && reals?.status === "ok" && changed.size) {
      const key = `§${this.#scenario}`;
      const edited = rows.filter((r) => r.real && r.real !== r.due);
      if (!this.#chains.has(key)) this.#loadChain(key, [...new Set(edited.map((l) => l.part))]);
      const ch = this.#chains.get(key);
      const top = [...changed.entries()].sort((a, b) => b[1].length - a[1].length)[0];
      const label = text.cmp.label(top[0], Math.max(...top[1]), changed.size - 1);
      const entry = { label, head: text.cmp.head(top[0], Math.max(...top[1]), changed.size - 1), lines: edited.length, suppliers: changed.size, ready: ch?.status === "ok" };
      if (entry.ready) {
        const r0 = this.#simulate(edited, ch, 0, asOf);
        Object.assign(entry, { added: r0.added.length, targets: r0.addedTargets.length, qty: r0.addedQty,
          top: r0.added.slice(0, 5).map((d) => ({ key: d.key, target: d.label, lateDays: d.lateDays })) });
      }
      this.#history.set(this.#scenario, entry);
    }
    this.#result = res;
    const canAsk = !!this.#workshop?.ask && this.#mode === "run";

    const options = sources.map(([s, l]) => `<option value="${esc(s)}" ${s === this.#source ? "selected" : ""}>${changed.has(s) ? text.changedMark : ""}${esc(clip(s, 22))}（${text.lines(l.length)}）</option>`).join("");
    const shifts = changed.get(this.#source) ?? [];
    this.#scenarioInfo = inScenario && reals?.status === "ok" ? { n: shifts.length, lo: Math.min(...shifts), hi: Math.max(...shifts) } : null;
    const tag = this.#scenarioInfo ? `<span class="tag${shifts.length ? "" : " calm"}">${esc(text.scenarioTag(shifts.length, this.#scenarioInfo.lo, this.#scenarioInfo.hi))}</span>` : "";
    const notes = [];
    if (chain?.status === "loading" || (!chain && this.#workshop)) notes.push(text.loading);
    if (chain?.status === "failed") notes.push(text.failed + chain.error);
    if (chain?.status === "none") notes.push(text.noStructure);
    if (chain?.truncated) notes.push(text.truncated);
    if (reals?.status === "loading") notes.push(text.realLoading);
    if (reals?.status === "failed") notes.push(text.realFailed + reals.error);
    notes.push(inScenario ? text.scenarioNote : text.note);

    const bar =
      `<div class="bar"><label>${esc(text.pick)}<select data-source>${options}</select></label>` +
      `<label>${esc(inScenario ? text.extra : text.delay)}<input type="range" data-delay min="0" max="${maxDelay}" step="1" value="${this.#delay}"><span class="dval">${esc(text.days(this.#delay))}</span></label>${tag}` +
      `<span class="spacer"></span><button type="button" class="btn" data-replay>◎ ${esc(text.replay)}</button>` +
      `<button type="button" class="btn hot" data-ask ${canAsk ? "" : `disabled title="${esc(text.askOff)}"`}>✦ ${esc(text.ask)}</button></div>`;
    const rest =
      `<div class="main"><div class="stage${this.#still ? " still" : ""}"></div><div class="side"></div></div>` +
      `<div class="hint">${notes.map(esc).join(" · ")}</div>`;
    // 正在拖延期滑块时只换图和右侧，不重建工具栏：重建会换掉手下的滑块，拖动就断了。
    if (this.#sliding && this.#root.querySelector(".bar input[data-delay]")) {
      for (const el of this.#root.querySelectorAll(":scope > .main, :scope > .hint")) el.remove();
      this.#root.insertAdjacentHTML("beforeend", rest);
    } else this.#root.innerHTML = bar + rest;
    this.#hoverId = null;
    const stage = this.#root.querySelector(".stage");
    const box = stage.getBoundingClientRect();
    this.#width = box.width; this.#height = box.height;
    stage.innerHTML = this.#svg(res, Math.max(320, box.width || 760), Math.max(240, box.height || 440)) + `<div class="tip" hidden></div>`;
    this.#root.querySelector(".side").innerHTML = this.#side(res);
    this.#countUp();
    this.#describe(res);
  }

  #svg(res, W, H) {
    const text = this.#text;
    const c = this.#config;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const cx = W / 2, cy = H / 2;
    // 雷达保持正圆：半径取宽、高里能放下的较小一边。左右给标签留的边距随宽度缩小（摆不下的标签不画）。
    const ax = Math.max(60, Math.min(W / 2 - Math.min(70, Math.max(16, W * 0.1)), H / 2 - 22)), ay = ax;
    const R = [0.3, 0.62, 0.95];
    const T = (f) => `${(f * 1.5).toFixed(2)}s`; // 涟漪经过半径 f 的时刻
    const pos = (f, a) => [cx + ax * f * Math.cos(a), cy + ay * f * Math.sin(a)];
    const maxDemand = Number(c.maxDemandNodes ?? 48);

    // 锚点按受影响需求多少分扇区；需求放在锚点扇区里；构成件按第一个锚点的顺序排开。
    const anchors = res.anchors.slice().sort((a, b) => b.demands.filter((d) => d.sim).length - a.demands.filter((d) => d.sim).length);
    const shownDemand = new Set(res.demands.filter((d) => d.sim).sort((a, b) => Number(b.added) - Number(a.added) || b.lateDays - a.lateDays).slice(0, maxDemand));
    const weight = anchors.map((x) => 1 + x.demands.filter((d) => shownDemand.has(d)).length);
    const total = weight.reduce((s, w) => s + w, 0) || 1;
    let ang = -Math.PI / 2;
    const anchorAngle = new Map();
    let edges = "", nodes = "", flows = "";
    const tt = text.tip;
    const tips = [], links = [];
    const reg = (tip) => { tips.push(tip); return tips.length - 1; };
    // 标签先登记，最后按优先级摆：越界或与已摆的标签重叠的不画（悬停仍可看）。prio 越小越先摆。
    const labels = [];
    const lab = (prio, raw, x, y, anchor, markup, size = 10.5, middle = true) => {
      labels.push({ prio, raw: String(raw), x, y, anchor, markup, size, middle });
      return `\u0001${labels.length - 1}\u0001`;
    };
    const L = (a, b) => { links.push([a, b]); return `data-l="${a} ${b}"`; };
    const openQty = (plan, done) => Number.isFinite(plan) ? fmt.format(Math.max(0, plan - (Number.isFinite(done) ? done : 0))) : "";
    const aIdx = new Map(anchors.map((x, i) => [x.key, i]));
    let dSeq = 0;
    anchors.forEach((x, i) => {
      const span = (Math.PI * 2 * weight[i]) / total;
      const mid = ang + span / 2;
      anchorAngle.set(x.key, mid);
      const ds = x.demands.filter((d) => shownDemand.has(d));
      ds.forEach((d, k) => {
        const a = ds.length === 1 ? mid : ang + span * 0.12 + (span * 0.76 * k) / (ds.length - 1);
        const f = R[2] - (k % 2) * 0.07;
        const [x1, y1] = pos(R[1], mid), [x2, y2] = pos(f, a);
        const cls = d.added ? "add" : "base";
        const did = `d${dSeq++}`, aid = `a${i}`;
        edges += `<path class="e ${cls}" ${L(aid, did)} style="--t:${T(f)}" d="M${x1},${y1} L${x2},${y2}"/>`;
        if (d.added) flows += `<path class="flow" data-l="${aid} ${did}" style="--t:${T(f)}" d="M${x1},${y1} L${x2},${y2}"/>`;
        const ti = reg({ kind: c.titleDemand || text.funnel[3], tone: cls, title: d.label || d.key, rows: [
          [tt.order, d.key], [tt.anchor, d.anchorLabel], [tt.promised, d.due],
          [tt.ready, `${d.readyBase} → ${d.ready}`], [tt.lateBy, text.late(d.lateDays), "hot"],
          ...(openQty(d.plan, d.done) ? [[tt.left, openQty(d.plan, d.done)]] : []),
          [tt.state, d.added ? tt.stAdded : tt.stBase, d.added ? "hot" : "warm"]] });
        const showLabel = d.added && ds.length <= 8;
        const left = Math.cos(a) < -0.1;
        nodes += `<g class="n ${cls}" data-id="${did}" data-tip="${ti}" style="--t:${T(f)}"><circle cx="${x2}" cy="${y2}" r="${d.added ? 5 : 3.5}"/>` +
          (showLabel ? lab(3, clip(d.label || d.key, 8), x2 + (left ? -8 : 8), y2, left ? "end" : "start",
            `<text x="${x2 + (left ? -8 : 8)}" y="${y2}" dy="0.35em" text-anchor="${left ? "end" : "start"}">${esc(clip(d.label || d.key, 8))}</text>`) : "") + `</g>`;
      });
      ang += span;
    });
    const hidden = res.demands.filter((d) => d.sim).length - shownDemand.size;
    if (hidden > 0) { const [x, y] = pos(R[2], Math.PI / 2); nodes += `<g class="n more" style="--t:${T(1)}">${lab(1, text.more(hidden), x, y + 16, "middle", `<text x="${x}" y="${y + 16}" text-anchor="middle">${esc(text.more(hidden))}</text>`, 10.5, false)}</g>`; }

    const chain = this.#chains.get(this.#source);
    const firstAngle = (p) => Math.min(9, ...[...(chain?.roots.get(p.key) ?? [])].map((k) => anchorAngle.get(k) ?? 9));
    const partOrder = res.parts.slice().sort((a, b) => firstAngle(a) - firstAngle(b));
    const pAngle = new Map();
    partOrder.forEach((p, i) => pAngle.set(p.key, -Math.PI / 2 + (Math.PI * 2 * (i + 0.5)) / partOrder.length));
    const partIdx = new Map(partOrder.map((p, i) => [p.key, i]));
    // 构成件 → 锚点的边
    for (const x of anchors) {
      const [x2, y2] = pos(R[1], anchorAngle.get(x.key));
      const hot = x.demands.some((d) => d.added);
      for (const p of x.parts) {
        const [x1, y1] = pos(R[0], pAngle.get(p.key));
        edges += `<path class="e mp${hot ? " hot" : ""}" ${L(`p${partIdx.get(p.key)}`, `a${aIdx.get(x.key)}`)} style="--t:${T(R[1])}" d="M${x1},${y1} Q${cx + (x1 + x2 - 2 * cx) * 0.6},${cy + (y1 + y2 - 2 * cy) * 0.6} ${x2},${y2}"/>`;
      }
    }
    // 来源 → 构成件
    for (const p of partOrder) {
      const [x1, y1] = pos(R[0], pAngle.get(p.key));
      const anyAdd = (chain?.roots.get(p.key) ? [...chain.roots.get(p.key)] : []).some((k) => res.anchors.find((x) => x.key === k)?.demands.some((d) => d.added));
      const pid = `p${partIdx.get(p.key)}`;
      edges += `<path class="e ${anyAdd ? "add" : "hit"}" ${L("c", pid)} style="--t:${T(R[0])}" d="M${cx},${cy} L${x1},${y1}"/>`;
      if (anyAdd) flows += `<path class="flow" data-l="c ${pid}" style="--t:${T(R[0])}" d="M${cx},${cy} L${x1},${y1}"/>`;
      const uses = [...(chain?.roots.get(p.key) ?? [])].filter((k) => aIdx.has(k)).length;
      const ls = p.lines.slice().sort((a, b) => (a.due < b.due ? -1 : 1));
      const ti = reg({ kind: c.titlePart || text.funnel[1], tone: anyAdd ? "add" : "hit", title: p.label, rows: [
        [tt.code, p.key], [tt.openLines, fmt.format(p.lines.length)], [tt.baseArrive, fmtDate(p.base)],
        [tt.simArrive, fmtDate(p.sim), p.sim > p.base ? "hot" : ""], [tt.usedBy, fmt.format(uses)]],
        list: [...ls.slice(0, 4).map((l) => tt.line(l.due, l.real, openQty(l.plan, l.done))), ...(ls.length > 4 ? [tt.moreLines(ls.length - 4)] : [])] });
      const showLabel = partOrder.length <= 16;
      const a = pAngle.get(p.key), left = Math.cos(a) < -0.1;
      nodes += `<g class="n ${anyAdd ? "add" : "hit"}" data-id="${pid}" data-tip="${ti}" style="--t:${T(R[0])}"><circle cx="${x1}" cy="${y1}" r="4"/>` +
        (showLabel ? lab(5, clip(p.label, 8), x1 + (left ? -7 : 7), y1, left ? "end" : "start",
          `<text x="${x1 + (left ? -7 : 7)}" y="${y1}" dy="0.35em" text-anchor="${left ? "end" : "start"}">${esc(clip(p.label, 8))}</text>`) : "") + `</g>`;
    }
    for (const x of anchors) {
      const a = anchorAngle.get(x.key);
      const [px, py] = pos(R[1], a);
      const add = x.demands.filter((d) => d.added).length, base = x.demands.filter((d) => d.base).length;
      const cls = add ? "add" : base ? "base" : "ok";
      const neck = x.parts.reduce((m, p) => (!m || p.sim > m.sim ? p : m), null);
      const ti = reg({ kind: c.titleAnchor || text.funnel[2], tone: cls, title: x.label, rows: [
        [tt.code, x.key], [tt.ready, `${fmtDate(x.base)} → ${fmtDate(x.sim)}`], ["", tt.shift(Math.round((x.sim - x.base) / DAY)), x.sim > x.base ? "hot" : ""],
        [tt.bottleneck, neck ? neck.label : "—"], [tt.openDemand, fmt.format(x.demands.length)],
        [tt.newly, fmt.format(add), add ? "hot" : ""], [tt.already, fmt.format(base), base ? "warm" : ""]] });
      const left = Math.cos(a) < -0.1;
      const r = 6 + Math.min(6, add);
      nodes += `<g class="n ${cls}" data-id="a${aIdx.get(x.key)}" data-tip="${ti}" style="--t:${T(R[1])}">${add ? `<circle class="pulse" cx="${px}" cy="${py}" r="${r}"/>` : ""}<circle cx="${px}" cy="${py}" r="${r}"/>` +
        lab(add ? 2 : 4, `${clip(x.label, 10)}${add ? ` +${add}` : ""}`, px + (left ? -12 : 12), py, left ? "end" : "start",
          `<text x="${px + (left ? -12 : 12)}" y="${py}" dy="0.35em" text-anchor="${left ? "end" : "start"}">${esc(clip(x.label, 10))}${add ? ` +${add}` : ""}</text>`) + `</g>`;
    }

    const titles = text.funnel;
    const rings = R.map((f, i) => `<ellipse class="ring" cx="${cx}" cy="${cy}" rx="${ax * f}" ry="${ay * f}"/>${lab(1, `${c[["titlePart", "titleAnchor", "titleDemand"][i]] || titles[i + 1]}  `, cx, cy - ay * f - 4, "middle", `<text class="ringlabel" x="${cx}" y="${cy - ay * f - 4}" text-anchor="middle">${esc(c[["titlePart", "titleAnchor", "titleDemand"][i]] || titles[i + 1])}</text>`, 10, false)}`).join("");
    const waves = [0, 0.35, 0.7].map((t) => `<ellipse class="wave${t ? "" : " w0"}" style="--t:${t}s" cx="${cx}" cy="${cy}" rx="${ax}" ry="${ay}"/>`).join("") +
      [0, 1.2, 2.4].map((t) => `<ellipse class="ambient" style="--t:${t + 2.4}s" cx="${cx}" cy="${cy}" rx="${ax}" ry="${ay}"/>`).join("");
    const rr = ax * R[2];
    const wedge = (a0, a1) => `M0,0 L${rr * Math.cos(a0)},${rr * Math.sin(a0)} A${rr},${rr} 0 0 1 ${rr * Math.cos(a1)},${rr * Math.sin(a1)} Z`;
    const sweep = this.#still ? "" : `<g transform="translate(${cx},${cy}) scale(1,${(ay / ax).toFixed(4)})"><g class="sweep">` +
      Array.from({ length: 9 }, (_, i) => `<path d="${wedge(-(i + 1) * 0.07, -i * 0.07)}" opacity="${(0.2 * (1 - i / 9)).toFixed(3)}"/>`).join("") +
      `<line x1="0" y1="0" x2="${rr}" y2="0"/></g></g>`;
    const defs = `<defs><radialGradient id="rs-core"><stop offset="0" stop-color="var(--rs-risk)" stop-opacity=".9"/><stop offset="1" stop-color="var(--rs-risk)" stop-opacity="0"/></radialGradient></defs>`;
    const sc = this.#scenarioInfo;
    const lineCount = res.parts.reduce((n, p) => n + p.lines.length, 0);
    const ci = reg({ kind: c.titleSource || tt.source, tone: "add", title: this.#source, rows: [
      [tt.openLines, fmt.format(lineCount)], [tt.parts, fmt.format(res.parts.length)],
      ...(sc?.n ? [[tt.edited, text.scenarioTag(sc.n, sc.lo, sc.hi).replace(/^◆\s*/, "")]] : []),
      [tt.delay, text.days(this.#delay)], [tt.newly, fmt.format(res.added.length), res.added.length ? "hot" : ""], [tt.already, fmt.format(res.base.length), "warm"]] });
    this.#tips = tips; this.#links = links;
    lab(0, clip(this.#source, 14), cx, cy + 38, "middle", "", 12, false);
    lab(0, text.coreDelay(this.#delay, sc), cx, cy + 52, "middle", "", 11, false);
    lab(0, "", cx - 34, cy - 34, "start", "", 68, false); // 中心圆
    const core = `<g class="core n-core" data-id="c" data-tip="${ci}"><circle class="c0" cx="${cx}" cy="${cy}" r="34"/><circle class="orbit o1" cx="${cx}" cy="${cy}" r="19"/><circle class="orbit o2" cx="${cx}" cy="${cy}" r="27"/><circle class="c1" cx="${cx}" cy="${cy}" r="10"/><text x="${cx}" y="${cy + 38}" text-anchor="middle">${esc(clip(this.#source, 14))}</text>` +
      `<text class="dd" x="${cx}" y="${cy + 52}" text-anchor="middle" style="font-size:11px;fill:var(--rs-risk)">${esc(text.coreDelay(this.#delay, sc))}</text></g>`;
    const placed = placeLabels(labels, W, H);
    const out = (html) => html.replace(/\u0001(\d+)\u0001/g, (_, i) => (placed.has(Number(i)) ? labels[i].markup : ""));
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(this.#source)}">${defs}${out(rings)}${sweep}${waves}${edges}${flows}${out(nodes)}${core}</svg>`;
  }

  #scenarioInfo = null;
  #tips = [];
  #history = new Map(); // 方案 id → 整个方案的影响（本次打开页面后看过的）
  #links = []; // [起点 id, 终点 id]，悬停时点亮整条链

  #countUp() {
    const el = this.#root.querySelector("[data-count]");
    const n = Number(el?.dataset.count);
    if (!el || !n || this.#still) return;
    const fmt = new Intl.NumberFormat(this.#locale);
    const start = performance.now(), dur = 1400;
    const step = (now) => {
      if (!el.isConnected) return;
      const k = Math.min(1, (now - start) / dur);
      el.textContent = fmt.format(Math.round(n * (1 - Math.pow(1 - k, 3))));
      if (k < 1) requestAnimationFrame(step);
    };
    el.textContent = "0";
    requestAnimationFrame(step);
  }

  #side(res) {
    const text = this.#text;
    const c = this.#config;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const lines = res.parts.reduce((s, p) => s + p.lines.length, 0);
    const t = text.funnel;
    const funnel = [[lines, c.titleRecord || t[0]], [res.parts.length, c.titlePart || t[1]], [res.anchors.length, c.titleAnchor || t[2]],
      [res.demands.filter((d) => d.sim).length, c.titleDemand || t[3]]].map(([v, l]) => `<div><b>${fmt.format(v)}</b><span>${esc(l)}</span></div>`).join("");
    const big = res.added.length
      ? `<div class="big"><div class="k">${esc(this.#scenarioInfo ? text.addedScenario : text.added)}</div><div class="v" data-count="${res.added.length}">${fmt.format(res.added.length)}</div><div class="s">${esc(text.qty)} ${fmt.format(res.addedQty)} · ${esc(text.targets(res.addedTargets.length))}</div></div>`
      : `<div class="big calm"><div class="k">${esc(this.#scenarioInfo ? text.addedScenario : text.added)}</div><div class="v">0</div><div class="s">${esc(text.none)}</div></div>`;
    const base = `<div class="basebox"><i></i>${esc(text.base)} ${fmt.format(res.base.length)}</div>`;
    const items = res.added.slice(0, 12).map((d) =>
      `<li><div class="t"><b>${esc(d.label || d.key)}</b><em>${esc(text.late(d.lateDays))}</em></div><div class="d">${esc(d.key)} · ${esc(d.anchorLabel)} · ${esc(text.promised)} ${esc(d.due)} → ${esc(d.ready)}</div></li>`).join("");
    return `<div class="funnel">${funnel}</div>${big}${this.#compare()}${base}${items ? `<ul>${items}</ul>` : ""}`;
  }

  #compare() {
    if (!this.#history.size) return "";
    const t = this.#text.cmp;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 0 });
    // 当前方案总在列里；其余按最近看过的补满 3 列。
    const ids = [...this.#history.keys()].reverse();
    const cols = (this.#scenario && this.#history.has(this.#scenario) ? [this.#scenario, ...ids.filter((x) => x !== this.#scenario)] : ids).slice(0, 3)
      .map((id) => [id, this.#history.get(id)]).reverse();
    const cur = (id) => (id === this.#scenario ? "cur" : "");
    const cell = (e, k, hot) => e.ready || k === "lines" || k === "suppliers" ? `${fmt.format(e[k] ?? 0)}` : t.calc;
    const row = (label, k, hot) => `<tr><td>${esc(label)}</td><td>0</td>${cols.map(([id, e]) =>
      `<td class="${cur(id)} ${hot && e.ready && e[k] ? "hot" : ""}">${cell(e, k)}</td>`).join("")}</tr>`;
    return `<div class="cmp"><div class="h">${esc(t.title)}</div><table>` +
      `<tr><th></th><th>${esc(t.now)}</th>${cols.map(([id, e]) => `<th class="${cur(id)}" title="${esc(e.label)}">${id === this.#scenario ? "◆ " : ""}${esc(e.head[0])}<small>${esc(e.head[1])}</small></th>`).join("")}</tr>` +
      row(t.lines, "lines") + row(t.suppliers, "suppliers") + row(t.added, "added", true) + row(t.targets, "targets") + row(t.qty, "qty") +
      `</table><div class="f">${esc(t.hint)}</div></div>`;
  }

  #ask() {
    if (this.#mode !== "run" || !this.#workshop?.ask || !this.#result) return;
    const text = this.#text;
    const c = this.#config;
    const res = this.#result;
    const lines = res.parts.flatMap((p) => p.lines);
    const targets = res.addedTargets.slice(0, 6).join("、") + (res.addedTargets.length > 6 ? ` 等 ${res.addedTargets.length} 家` : "");
    const objects = [
      ...lines.map((l) => l.object).filter(Boolean).slice(0, 10),
      ...res.added.filter((d) => d.key && c.demandObjectType).slice(0, 20).map((d) => ({ type: c.demandObjectType, id: d.key })),
    ];
    this.#workshop.ask(text.question(this.#source, lines.length, this.#delay, res.parts.length, res.anchors.length, res.added.length, res.base.length, targets,
      this.#scenarioInfo?.n ? text.scenarioQ(this.#scenarioInfo.n, this.#scenarioInfo.lo, this.#scenarioInfo.hi) : ""), { objects })?.catch?.(() => {});
  }

  #describe(res) {
    const text = this.#text;
    this.#workshop?.describe({
      summary: text.summary(this.#source, this.#delay, res.parts.length, res.anchors.length, res.added.length, res.base.length).slice(0, 500),
      details: {
        source: this.#source, delayDays: this.#delay, leadDays: Number(this.#config.leadDays ?? 7),
        scenario: this.#scenarioInfo ? { id: this.#scenario, editedLines: this.#scenarioInfo.n, shiftDays: this.#scenarioInfo.n ? [this.#scenarioInfo.lo, this.#scenarioInfo.hi] : [] } : null,
        newlyLate: res.added.slice(0, 20).map((d) => ({ key: d.key, target: d.label, anchor: d.anchorLabel, promised: d.due, ready: d.ready, lateDays: d.lateDays })),
        alreadyAtRisk: res.base.length,
        scenariosCompared: [...this.#history.values()].filter((e) => e.ready).map((e) => ({ scenario: e.label, editedLines: e.lines, suppliers: e.suppliers, newlyLate: e.added, targets: e.targets, qty: e.qty, worst: e.top })),
        anchors: res.anchors.map((x) => ({ key: x.key, name: x.label, newlyLate: x.demands.filter((d) => d.added).length })).filter((x) => x.newlyLate).slice(0, 15),
      },
    });
  }

  // ---------- 悬停：详情卡 + 点亮整条链 ----------
  #hover(event) {
    const stage = this.#root.querySelector(".stage");
    const tipEl = stage?.querySelector(".tip");
    const svg = stage?.querySelector("svg");
    if (!stage || !tipEl || !svg) return;
    const node = event?.target?.closest?.("[data-tip]");
    const id = node?.dataset.id ?? null;
    if (id !== this.#hoverId) {
      this.#hoverId = id;
      svg.querySelectorAll(".lit, .on").forEach((el) => el.classList.remove("lit", "on"));
      svg.classList.toggle("focus", !!id);
      if (id) {
        // 向上找到来源、向下找到所有受波及的对象。
        const lit = new Set([id]);
        const walk = (from, to) => { const stack = [id]; while (stack.length) { const cur = stack.pop();
          for (const l of this.#links) if (l[from] === cur && !lit.has(l[to])) { lit.add(l[to]); stack.push(l[to]); } } };
        walk(0, 1); walk(1, 0);
        svg.querySelectorAll("[data-id]").forEach((el) => { if (lit.has(el.dataset.id)) el.classList.add("lit"); });
        svg.querySelectorAll("[data-l]").forEach((el) => { const [a, b] = el.dataset.l.split(" "); if (lit.has(a) && lit.has(b)) el.classList.add("lit"); });
        node.classList.add("on");
        const t = this.#tips[Number(node.dataset.tip)];
        if (t) {
          tipEl.innerHTML = `<span class="k ${esc(t.tone)}">${esc(t.kind)}</span><h4>${esc(t.title)}</h4>` +
            `<dl>${t.rows.map(([k, v, cls]) => `<dt>${esc(k)}</dt><dd class="${cls || ""}">${esc(v ?? "—")}</dd>`).join("")}</dl>` +
            (t.list?.length ? `<ul>${t.list.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "");
        }
      }
      tipEl.hidden = !id;
    }
    if (!id) return;
    const box = stage.getBoundingClientRect();
    const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
    let x = event.clientX - box.left + 16, y = event.clientY - box.top + 14;
    if (x + w > box.width) x = event.clientX - box.left - w - 16;
    if (y + h > box.height) y = Math.max(0, box.height - h);
    tipEl.style.left = `${Math.max(0, x)}px`; tipEl.style.top = `${Math.max(0, y)}px`;
  }
  #hoverId = null;

  #onClick(event) {
    if (event.target.closest("[data-replay]")) { this.#render(); return; }
    const ask = event.target.closest("[data-ask]");
    if (ask && !ask.disabled) this.#ask();
  }
}

function pickValue(v) {
  if (v == null) return "";
  if (Array.isArray(v)) return v.length === 1 ? pickValue(v[0]) : "";
  if (typeof v === "object") return pickValue(v.value ?? v.values ?? v.key ?? null);
  return str(v);
}
// 公司名去掉常见的地名前缀与后缀，留下最好认的字号，如“嘉兴金峰精密模具有限公司”→“金峰精密”。
function shortName(name) {
  let s = String(name).replace(/[（(].*?[)）]/g, "").replace(/(股份)?有限(责任)?公司$|公司$|厂$/, "");
  s = s.replace(/^(.{2,3}?(省|市|县|区))+/, "").replace(/^(上海|北京|深圳|广州|杭州|苏州|昆山|东莞|宁波|南京|无锡|常州|嘉兴|厦门|合肥|成都|武汉|惠州|南通)(市)?/, "");
  return clip(s || name, 4);
}
function list(v) { return (Array.isArray(v) ? v : String(v ?? "").split(/[,，\n]/)).map((x) => String(x).trim()).filter(Boolean); }
function str(v) { return v === undefined || v === null ? "" : String(v).trim(); }
function day(v) { const s = str(v); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : ""; }
function toTime(d) { return Date.parse(`${d}T00:00:00Z`); }
function fromTime(t) { return new Date(t).toISOString().slice(0, 10); }
function fmtDate(t) { return t ? fromTime(t) : "—"; }
function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
/** 按优先级摆标签：整块落在区域内、且不压住已摆的标签才画；返回画出的下标。宽度按中文一字一个字号、其他字符六成估。 */
function placeLabels(labels, W, H) {
  const boxes = [], placed = new Set();
  const order = labels.map((_, i) => i).sort((a, b) => labels[a].prio - labels[b].prio || a - b);
  for (const i of order) {
    const l = labels[i];
    const w = l.anchor === "start" && l.raw === "" ? l.size : [...l.raw].reduce((n, ch) => n + (ch.charCodeAt(0) > 255 ? 1 : 0.6) * l.size, 0);
    const x0 = l.anchor === "end" ? l.x - w : l.anchor === "middle" ? l.x - w / 2 : l.x;
    const [y0, y1] = l.raw === "" ? [l.y, l.y + l.size] : l.middle ? [l.y - l.size * 0.65, l.y + l.size * 0.65] : [l.y - l.size, l.y + 3];
    const box = [x0 - 2, y0 - 1, x0 + w + 2, y1 + 1];
    const inside = box[0] >= 0 && box[2] <= W && box[1] >= 0 && box[3] <= H;
    if (l.prio > 0 && (!inside || boxes.some((b) => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3]))) continue;
    boxes.push(box); placed.add(i);
  }
  return placed;
}

function clip(value, n) { const s = String(value); return s.length > n ? `${s.slice(0, n - 1)}…` : s; }

customElements.define("scm-ripple-sim", RippleSimElement);
