// 订单倒计时：Workshop 自定义组件。原生自定义元素 + Shadow DOM，不依赖任何库。
// 从一张未交订单往上看：它要的产品 → 逐层 BOM → 底层物料 → 在途采购，算出预计可交日，
// 以承诺交期为终点画出每种物料的到货泳道，关键路径发光，顶部是“还剩 N 天 / 已逾期 N 天”的倒计时。
// 口径（通用、可配置，只用于展示，不写回数据）：
//   所有未交订单按承诺日期先后、再按单号排队，共用一个库存池与在途池；
//   每张订单先用成品库存，不够的部分按 BOM 逐层展开，每层先扣该件的库存，只对净缺继续展开；
//   最底层的净缺按到期日先后消耗在途供给，到期日早于基准日期的在途不计入（只标出，提示催货）；
//   预计可交日 = 用到的在途中最晚的到期日（不早于基准日期）+ 生产周期；仍有缺口则为“缺料”，没有可交日。

const TEXT = {
  "zh-CN": {
    missing: "数据源缺少字段：",
    noOrders: "没有未交的订单",
    search: "搜索单号、客户、产品",
    chips: { risk: "有风险", soon: "临期", all: "全部" },
    loading: (s) => `正在载入上游数据：${s}`,
    steps: { orders: "订单", versions: "BOM 版本", bom: (i, n) => `BOM ${i}/${n}`, stock: "库存", supply: "在途" },
    failed: "未能读取上游数据：",
    pick: "从左侧选一张订单",
    daysLeft: "还剩", overdue: "已逾期", day: "天",
    promised: "承诺", ready: "预计可交", today: "基准日",
    verdict: {
      late: (d, n) => `预计 ${d} 可交 · 晚 ${n} 天`,
      ok: (d, n) => `预计 ${d} 可交 · 余量 ${n} 天`,
      short: (n) => `缺料：${n} 种物料没有可用在途`,
      stock: "成品库存可直接发货",
      stockOver: (n) => `有现货 · 已逾期 ${n} 天，尽快发货`,
      calc: "计算中…",
    },
    badge: { late: (n) => `晚 ${n} 天`, short: "缺料", overdue: (n) => `逾期 ${n} 天`, overShort: (n) => `逾期 ${n} 天 · 缺料`, ok: (n) => `余 ${n} 天`, stock: "有现货", calc: "…" },
    meta: { customer: "客户", product: "产品", open: "未交数量", key: "关键物料" },
    assembly: (n) => `生产 ${n} 天`,
    stockLane: "成品库存",
    covered: (n) => `另有 ${n} 种物料由库存覆盖`,
    earlier: (n) => `${n} 种在途更早到，未画出`,
    gap: (n) => `缺口 ${n}`,
    lateZone: (n) => `晚 ${n} 天`,
    tip: {
      need: "本单需要", stock: "用库存", supply: "用在途", short: "缺口", overdue: "逾期在途（不计入）", arrive: "到齐",
      line: (l) => `${l.label || l.key} · ${l.source || "—"} · ${l.due}${l.was ? `（已改期，原 ${l.was}）` : ""} · ${l.qty}`,
    },
    dueChanged: (was) => `已变更，原 ${was}`,
    ask: "问 AI 保交期方案",
    askOff: "预览与设计时不能提问",
    views: { bom: (n) => `完整 BOM（${n} 行）`, key: "关键物料" },
    legend: { stock: "库存", supply: "在途", short: "缺料", od: "逾期在途" },
    bomStock: (q) => `✓ 库存 ${q}`,
    bomBelow: "下层缺料",
    expedite: (n) => `催关键采购（${n}）`,
    notify: "通知订单风险",
    actOff: "预览与设计时不能执行行动",
    noTargets: "没有可催的采购",
    acted: (n) => `已提交 ${n} 条`,
    actPending: "已提交，等待审批",
    actCancel: "已取消",
    actFail: "执行失败：",
    clickToAct: "点击：催货或申请改期",
    reschedule: (n) => `申请改期（${n}）`,
    noResched: "没有需要改期的采购",
    promise: "变更承诺交期",
    promiseOff: "按期可交，无需变更",
    menuExpedite: (n) => `⚑ 催货（${n} 条采购）`,
    menuResched: (d, n) => `⇄ 申请改到 ${d}（${n} 条）`,
    menuNone: "这个物料没有可执行的行动",
    reschedReason: (o, d, items) => `为保销售订单 ${o.key}（${o.label}，${o.productLabel}，承诺 ${o.due}）交期，需 ${d} 前到货：${items}`,
    promiseReason: (o, v) => `订单 ${o.key}（${o.label}，${o.productLabel}）原承诺 ${o.due}：${v}`,
    expediteNote: (o, items) => `为保销售订单 ${o.key}（${o.label}，${o.productLabel}，承诺 ${o.due}）交期，请尽快落实：${items}`,
    notifyNote: (o, v) => `订单 ${o.key}（${o.label}，${o.productLabel}，未交 ${o.openQty}，承诺 ${o.due}）：${v}`,
    note: "按承诺交期先后共用库存与在途；不含替代料与产能；只在页面上计算",
    count: (n, m) => `${n} / ${m} 张`,
    question: (o, v, crit, short, od) =>
      `请帮我保住这张订单的交期：${o.key}（客户 ${o.label}，产品 ${o.productLabel}，未交 ${o.openQty}，承诺 ${o.due}）。` +
      `按共用库存与在途、承诺交期先后的口径，现在的判断是：${v}。` +
      (crit ? `关键物料：${crit}。` : "") + (short ? `缺料：${short}。` : "") + (od ? `有逾期在途：${od}。` : "") +
      "请给出按优先级排序的措施：催哪些采购、能否从其他订单调拨或用替代料、是否需要与客户沟通新交期。",
    summary: (o, v) => `订单倒计时：${o.key}（${o.label}，${o.productLabel}）承诺 ${o.due}，${v}。`,
  },
  "en-US": {
    missing: "The source is missing fields: ",
    noOrders: "No open orders",
    search: "Search key, customer, product",
    chips: { risk: "At risk", soon: "Due soon", all: "All" },
    loading: (s) => `Loading upstream data: ${s}`,
    steps: { orders: "orders", versions: "BOM versions", bom: (i, n) => `BOM ${i}/${n}`, stock: "stock", supply: "in transit" },
    failed: "Could not read upstream data: ",
    pick: "Pick an order on the left",
    daysLeft: "Left", overdue: "Overdue", day: "d",
    promised: "Promised", ready: "Ready", today: "As of",
    verdict: {
      late: (d, n) => `Ready ${d} · ${n} d late`,
      ok: (d, n) => `Ready ${d} · ${n} d slack`,
      short: (n) => `Short: ${n} parts have no usable supply`,
      stock: "Ships from finished stock",
      stockOver: (n) => `In stock · ${n} d overdue, ship now`,
      calc: "Computing…",
    },
    badge: { late: (n) => `${n} d late`, short: "Short", overdue: (n) => `${n} d over`, overShort: (n) => `${n} d over · short`, ok: (n) => `${n} d slack`, stock: "In stock", calc: "…" },
    meta: { customer: "Customer", product: "Product", open: "Open qty", key: "Critical part" },
    assembly: (n) => `Build ${n} d`,
    stockLane: "Finished stock",
    covered: (n) => `${n} more parts covered by stock`,
    earlier: (n) => `${n} parts arrive earlier, not drawn`,
    gap: (n) => `Short ${n}`,
    lateZone: (n) => `${n} d late`,
    tip: {
      need: "Needed", stock: "From stock", supply: "From supply", short: "Short", overdue: "Overdue supply (not counted)", arrive: "Complete",
      line: (l) => `${l.label || l.key} · ${l.source || "—"} · ${l.due}${l.was ? ` (moved from ${l.was})` : ""} · ${l.qty}`,
    },
    dueChanged: (was) => `changed, was ${was}`,
    ask: "Ask AI how to keep the date",
    askOff: "Asking is off in design and preview",
    views: { bom: (n) => `Full BOM (${n})`, key: "Critical parts" },
    legend: { stock: "Stock", supply: "Supply", short: "Short", od: "Overdue supply" },
    bomStock: (q) => `✓ stock ${q}`,
    bomBelow: "Short below",
    expedite: (n) => `Expedite (${n})`,
    notify: "Notify order risk",
    actOff: "Actions are off in design and preview",
    noTargets: "Nothing to expedite",
    acted: (n) => `Submitted ${n}`,
    actPending: "Submitted for approval",
    actCancel: "Cancelled",
    actFail: "Failed: ",
    clickToAct: "Click to expedite or reschedule",
    reschedule: (n) => `Reschedule (${n})`,
    noResched: "Nothing to reschedule",
    promise: "Change promised date",
    promiseOff: "On time, no change needed",
    menuExpedite: (n) => `⚑ Expedite (${n} lines)`,
    menuResched: (d, n) => `⇄ Move to ${d} (${n})`,
    menuNone: "No action for this part",
    reschedReason: (o, d, items) => `To keep order ${o.key} (${o.label}, ${o.productLabel}, promised ${o.due}), needed by ${d}: ${items}`,
    promiseReason: (o, v) => `Order ${o.key} (${o.label}, ${o.productLabel}) promised ${o.due}: ${v}`,
    expediteNote: (o, items) => `To keep order ${o.key} (${o.label}, ${o.productLabel}, promised ${o.due}): ${items}`,
    notifyNote: (o, v) => `Order ${o.key} (${o.label}, ${o.productLabel}, open ${o.openQty}, promised ${o.due}): ${v}`,
    note: "Stock and supply shared in promise order; no substitutes or capacity; computed on the page only",
    count: (n, m) => `${n} / ${m}`,
    question: (o, v, crit, short, od) =>
      `Help me keep order ${o.key} (customer ${o.label}, product ${o.productLabel}, open ${o.openQty}, promised ${o.due}). ` +
      `Sharing stock and supply in promise order, the verdict is: ${v}. ` +
      (crit ? `Critical parts: ${crit}. ` : "") + (short ? `Short: ${short}. ` : "") + (od ? `Overdue supply: ${od}. ` : "") +
      "Give prioritised actions: which purchases to expedite, whether to reallocate or substitute, whether to renegotiate the date.",
    summary: (o, v) => `Order countdown: ${o.key} (${o.label}, ${o.productLabel}) promised ${o.due}, ${v}.`,
  },
};

const STYLE = `
:host { display: block; height: 100%; color: var(--workshop-color-text, #1f2329);
  font-family: var(--workshop-font-family, system-ui, sans-serif); font-size: var(--workshop-font-size, 13px);
  --oc-primary: var(--workshop-color-primary, #1f6feb); --oc-risk: var(--workshop-color-danger, #d92d20);
  --oc-warn: var(--workshop-color-warning, #f79009); --oc-ok: var(--workshop-color-success, #12b76a);
  --oc-muted: var(--workshop-color-text-muted, #646a73); --oc-surface: var(--workshop-color-surface, #fff);
  --oc-border: var(--workshop-color-border, #dfe5ec); --oc-text: var(--workshop-color-text, #1f2329);
  --oc-track: color-mix(in srgb, var(--oc-muted) 18%, transparent); }
.root { height: 100%; box-sizing: border-box; padding: 8px; display: flex; gap: 10px; container-type: inline-size; }
.list { width: 270px; flex: none; display: flex; flex-direction: column; gap: 6px; min-height: 0; }
.list input { font: inherit; font-size: 12px; padding: 5px 8px; border-radius: var(--workshop-radius, 4px); border: 1px solid var(--oc-border);
  background: var(--oc-surface); color: inherit; outline: none; }
.list input:focus { border-color: var(--oc-primary); }
.chips { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
.chip { all: unset; cursor: pointer; font-size: 11.5px; padding: 2px 8px; border-radius: 10px; border: 1px solid var(--oc-border); color: var(--oc-muted); }
.chip b { font-weight: 600; margin-left: 3px; font-variant-numeric: tabular-nums; }
.chip.on { border-color: var(--oc-primary); color: var(--oc-primary); background: color-mix(in srgb, var(--oc-primary) 10%, transparent); }
.chip.risk.on { border-color: var(--oc-risk); color: var(--oc-risk); background: color-mix(in srgb, var(--oc-risk) 10%, transparent); }
.chips .cnt { margin-left: auto; font-size: 11px; color: var(--oc-muted); }
.items { flex: 1; min-height: 0; overflow: auto; display: flex; flex-direction: column; gap: 3px; padding-right: 2px; }
.item { all: unset; cursor: pointer; display: grid; grid-template-columns: 1fr auto; gap: 1px 6px; padding: 5px 8px; border-radius: var(--workshop-radius, 4px);
  border: 1px solid transparent; font-size: 12px; }
.item:hover, .item:focus-visible { background: color-mix(in srgb, var(--oc-primary) 7%, transparent); }
.item.on { border-color: var(--oc-primary); background: color-mix(in srgb, var(--oc-primary) 10%, transparent); }
.item .k { font-weight: 600; font-variant-numeric: tabular-nums; }
.item .c, .item .p { color: var(--oc-muted); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.item .d { color: var(--oc-muted); font-size: 11px; text-align: right; font-variant-numeric: tabular-nums; }
.bdg { font-size: 10.5px; padding: 0 6px; border-radius: 8px; text-align: center; white-space: nowrap; align-self: center; }
.bdg.late, .bdg.short, .bdg.overdue { color: #fff; background: var(--oc-risk); }
.bdg.ok { color: var(--oc-ok); border: 1px solid color-mix(in srgb, var(--oc-ok) 50%, transparent); }
.bdg.soon { color: var(--oc-warn); border: 1px solid color-mix(in srgb, var(--oc-warn) 60%, transparent); }
.bdg.stock { color: var(--oc-primary); border: 1px solid color-mix(in srgb, var(--oc-primary) 50%, transparent); }
.bdg.calc { color: var(--oc-muted); }
.main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; min-height: 0; }
.head { display: flex; gap: 14px; align-items: stretch; flex-wrap: wrap; }
.clock { display: flex; flex-direction: column; justify-content: center; padding: 6px 14px; border-radius: var(--workshop-radius, 6px);
  border: 1px solid var(--oc-border); min-width: 120px; }
.clock .l { font-size: 12px; color: var(--oc-muted); }
.clock .n { font-size: 40px; font-weight: 800; line-height: 1; font-variant-numeric: tabular-nums; letter-spacing: -.02em; }
.clock .n small { font-size: 14px; font-weight: 500; margin-left: 3px; }
.clock.over .n { color: var(--oc-risk); }
.clock .s { font-size: 11px; color: var(--oc-muted); margin-top: 3px; font-variant-numeric: tabular-nums; }
.info { flex: 1; min-width: 220px; display: flex; flex-direction: column; justify-content: center; gap: 5px; }
.verdict { font-size: 17px; font-weight: 700; }
.verdict.late, .verdict.short { color: var(--oc-risk); }
.verdict.ok, .verdict.stock { color: var(--oc-ok); }
.meta { display: flex; flex-wrap: wrap; gap: 3px 14px; font-size: 12px; color: var(--oc-muted); }
.meta b { color: var(--oc-text); font-weight: 600; }
.acts { display: flex; align-items: flex-start; }
.btn { all: unset; cursor: pointer; font-size: 12px; padding: 4px 10px; border-radius: var(--workshop-radius, 4px);
  border: 1px solid color-mix(in srgb, var(--oc-risk) 60%, transparent); color: var(--oc-risk); white-space: nowrap; }
.btn[disabled] { opacity: .45; cursor: not-allowed; }
.stage { flex: 1; min-height: 0; position: relative; }
.stage.scroll { overflow-y: auto; overflow-x: hidden; }
.stage.scroll svg { position: static; display: block; width: 100%; }
.bar2 { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 11.5px; color: var(--oc-muted); }
.seg { display: inline-flex; border: 1px solid var(--oc-border); border-radius: var(--workshop-radius, 4px); overflow: hidden; }
.seg button { all: unset; cursor: pointer; padding: 2px 10px; font-size: 11.5px; color: var(--oc-muted); }
.seg button.on { background: color-mix(in srgb, var(--oc-primary) 18%, transparent); color: var(--oc-primary); font-weight: 600; }
.lg { display: inline-flex; align-items: center; gap: 4px; }
.lg i { width: 14px; height: 6px; border-radius: 3px; display: inline-block; }
.lg i.s { background: var(--oc-ok); } .lg i.p { background: var(--oc-primary); }
.lg i.x { background: repeating-linear-gradient(45deg, var(--oc-risk) 0 2px, transparent 2px 4px); border: 1px dashed var(--oc-risk); height: 4px; }
.lg i.o { width: 8px; height: 8px; border: 1.5px solid var(--oc-risk); border-radius: 50%; }
.acts { display: flex; align-items: flex-start; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.btn.alt { border-color: color-mix(in srgb, var(--oc-primary) 60%, transparent); color: var(--oc-primary); }
.chg { font-style: normal; font-size: 11px; color: var(--oc-warn); }
.toast { font-size: 11.5px; color: var(--oc-muted); align-self: center; }
.toast.bad { color: var(--oc-risk); }
.node .nm { font-size: 11.5px; fill: var(--oc-text); }
.node .cd { font-size: 10px; fill: var(--oc-muted); }
.node .tg { font-size: 10px; fill: var(--oc-muted); }
.node.asm .nm { font-weight: 600; }
.node.crit .nm { fill: var(--oc-risk); font-weight: 700; }
.node.bad .nm { fill: var(--oc-risk); }
.node .ok { font-size: 10.5px; fill: var(--oc-ok); }
.node .sum { stroke: var(--oc-primary); stroke-width: 2; fill: none; opacity: .7; }
.node.bad .sum, .node.crit .sum { stroke: var(--oc-risk); }
.node .hl { fill: transparent; }
.node:hover .hl { fill: color-mix(in srgb, var(--oc-primary) 8%, transparent); }
.node[data-node], .node[data-act] { cursor: pointer; }
svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.axis text { font-size: 10px; fill: var(--oc-muted); }
.axis line { stroke: var(--oc-track); }
.lane .lbl { font-size: 11.5px; fill: var(--oc-text); }
.lane .sub { font-size: 10px; fill: var(--oc-muted); }
.lane .track { stroke: var(--oc-track); stroke-width: 1; stroke-dasharray: 2 4; }
.lane .bar { fill: color-mix(in srgb, var(--oc-primary) 55%, transparent); transform-box: fill-box; transform-origin: left center;
  animation: grow .7s cubic-bezier(.2,.8,.3,1) both; animation-delay: var(--d, 0s); }
.lane.crit .bar { fill: url(#oc-crit); }
.lane.crit .lbl { font-weight: 700; fill: var(--oc-risk); }
.lane .flow { fill: none; stroke: #fff; stroke-width: 2; stroke-dasharray: 2 14; stroke-linecap: round; opacity: .85; animation: flow 1.2s linear infinite; }
.lane .tick { fill: var(--oc-surface); stroke: var(--oc-primary); stroke-width: 1.5; }
.lane.crit .tick { stroke: var(--oc-risk); }
.lane .end { font-size: 10.5px; fill: var(--oc-muted); font-variant-numeric: tabular-nums; }
.lane.crit .end { fill: var(--oc-risk); font-weight: 600; }
.lane .gap { fill: url(#oc-hatch); stroke: var(--oc-risk); stroke-dasharray: 3 3; transform-box: fill-box; transform-origin: left center; animation: grow .7s ease-out both; animation-delay: var(--d, 0s); }
.lane .gapt { font-size: 10.5px; fill: var(--oc-risk); font-weight: 600; }
.lane .od { fill: none; stroke: var(--oc-risk); stroke-width: 1.5; }
.lane .stk { fill: color-mix(in srgb, var(--oc-ok) 45%, transparent); }
.lane.asm .bar { fill: url(#oc-asm); }
.lane[data-tip] { cursor: pointer; }
.lane[data-tip]:hover .track { stroke: var(--oc-primary); stroke-dasharray: none; opacity: .5; }
.mark line { stroke-width: 1.5; }
.mark text { font-size: 10.5px; font-weight: 600; }
.mark.now line { stroke: var(--oc-primary); }
.mark.now text { fill: var(--oc-primary); }
.mark.now .halo { fill: var(--oc-primary); opacity: .15; animation: halo 2s ease-in-out infinite; }
.mark.due line { stroke: var(--oc-warn); stroke-dasharray: 4 3; }
.mark.due text { fill: var(--oc-warn); }
.mark.ready line { stroke: var(--oc-ok); }
.mark.ready text { fill: var(--oc-ok); }
.mark.ready.late line { stroke: var(--oc-risk); }
.mark.ready.late text { fill: var(--oc-risk); }
.zone { fill: url(#oc-hatch); opacity: .55; }
.zonet { font-size: 11px; font-weight: 700; fill: var(--oc-risk); }
.foot { font-size: 11px; color: var(--oc-muted); display: flex; gap: 12px; flex-wrap: wrap; }
.empty { margin: auto; color: var(--oc-muted); font-size: 13px; text-align: center; }
.spin { display: inline-block; width: 10px; height: 10px; border: 2px solid var(--oc-primary); border-right-color: transparent; border-radius: 50%; animation: spin .8s linear infinite; vertical-align: -1px; margin-right: 6px; }
.tip { position: absolute; z-index: 5; pointer-events: none; min-width: 210px; max-width: 320px; padding: 8px 10px; font-size: 12px; line-height: 1.5;
  border-radius: var(--workshop-radius, 6px); background: var(--oc-surface); border: 1px solid var(--oc-border); box-shadow: 0 6px 20px rgba(0,0,0,.18); }
.tip[hidden] { display: none; }
.menu { position: absolute; z-index: 6; min-width: 200px; padding: 4px; display: flex; flex-direction: column; gap: 2px;
  border-radius: var(--workshop-radius, 6px); background: var(--oc-surface); border: 1px solid var(--oc-border); box-shadow: 0 8px 24px rgba(0,0,0,.25); }
.menu[hidden] { display: none; }
.menu h5 { margin: 2px 8px 4px; font-size: 11.5px; font-weight: 600; color: var(--oc-muted); }
.menu button { all: unset; cursor: pointer; font-size: 12.5px; padding: 6px 10px; border-radius: 4px; }
.menu button:hover { background: color-mix(in srgb, var(--oc-primary) 14%, transparent); }
.menu .none { font-size: 12px; color: var(--oc-muted); padding: 6px 10px; }
.tip h4 { margin: 0 0 4px; font-size: 13px; }
.tip dl { margin: 0; display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; }
.tip dt { color: var(--oc-muted); } .tip dd { margin: 0; font-variant-numeric: tabular-nums; }
.tip dd.hot { color: var(--oc-risk); font-weight: 600; }
.tip ul { margin: 6px 0 0; padding: 0; list-style: none; font-size: 11.5px; color: var(--oc-muted); }
@keyframes grow { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@keyframes flow { to { stroke-dashoffset: -32; } }
@keyframes halo { 50% { opacity: .35; } }
@keyframes spin { to { transform: rotate(360deg); } }
.still .bar, .still .gap { animation: none; }
.still .flow, .still .halo { animation: none; }
@container (max-width: 700px) { .list { width: 200px; } .clock .n { font-size: 30px; } }

/* 霓虹配色 */
:host([data-style="neon"]) { color: #d6e6ff; --oc-primary: #22d3ee; --oc-risk: #ff2d78; --oc-warn: #ffb547; --oc-ok: #3dffb0;
  --oc-muted: #7c94bb; --oc-surface: #071125; --oc-border: rgba(90,170,255,.22); --oc-text: #d6e6ff; --oc-track: rgba(90,170,255,.18); }
:host([data-style="neon"]) .root { border-radius: var(--workshop-radius, 8px); padding: 10px 12px;
  background:
    radial-gradient(ellipse 60% 70% at 65% 40%, rgba(255,45,120,.12), transparent 70%),
    radial-gradient(ellipse 80% 90% at 30% 60%, rgba(34,140,255,.16), transparent 75%),
    linear-gradient(rgba(80,160,255,.05) 1px, transparent 1px) 0 0 / 28px 28px,
    linear-gradient(90deg, rgba(80,160,255,.05) 1px, transparent 1px) 0 0 / 28px 28px,
    linear-gradient(160deg, #040914 0%, #071630 55%, #0b0a24 100%); }
:host([data-style="neon"]) .list { border-right: 1px solid rgba(58,224,255,.15); padding-right: 10px; }
:host([data-style="neon"]) .list input { background: rgba(8,22,48,.9); border-color: rgba(58,224,255,.35); }
:host([data-style="neon"]) .item.on { background: linear-gradient(90deg, rgba(34,211,238,.2), rgba(34,211,238,.04)); box-shadow: inset 2px 0 0 #22d3ee; border-color: transparent; }
:host([data-style="neon"]) .bdg.late, :host([data-style="neon"]) .bdg.short, :host([data-style="neon"]) .bdg.overdue { box-shadow: 0 0 8px rgba(255,45,120,.7); }
:host([data-style="neon"]) .clock { background: linear-gradient(135deg, rgba(34,211,238,.14), rgba(34,211,238,.03)); border-color: rgba(58,224,255,.45);
  box-shadow: 0 0 18px rgba(58,224,255,.2), inset 0 0 14px rgba(58,224,255,.1); }
:host([data-style="neon"]) .clock .n { color: #fff; text-shadow: 0 0 10px #22d3ee, 0 0 26px #22d3ee; font-family: "SF Mono", ui-monospace, monospace; }
:host([data-style="neon"]) .clock.over { background: linear-gradient(135deg, rgba(255,45,120,.22), rgba(120,40,255,.12)); border-color: rgba(255,45,120,.6);
  box-shadow: 0 0 22px rgba(255,45,120,.3), inset 0 0 18px rgba(255,45,120,.12); }
:host([data-style="neon"]) .clock.over .n { color: #fff; text-shadow: 0 0 10px #ff2d78, 0 0 26px #ff2d78; }
:host([data-style="neon"]) .verdict.late, :host([data-style="neon"]) .verdict.short { text-shadow: 0 0 10px rgba(255,45,120,.6); }
:host([data-style="neon"]) .verdict.ok, :host([data-style="neon"]) .verdict.stock { text-shadow: 0 0 10px rgba(61,255,176,.5); }
:host([data-style="neon"]) .btn { color: #ff7aa8; border-color: rgba(255,45,120,.7); background: linear-gradient(90deg, rgba(255,45,120,.18), rgba(140,60,255,.18)); }
:host([data-style="neon"]) .btn:hover { box-shadow: 0 0 14px rgba(255,45,120,.7); color: #fff; }
:host([data-style="neon"]) .lane .bar { fill: rgba(34,211,238,.5); filter: drop-shadow(0 0 4px rgba(34,211,238,.6)); }
:host([data-style="neon"]) .lane.crit .bar { filter: drop-shadow(0 0 6px #ff2d78); }
:host([data-style="neon"]) .lane .tick { fill: #071125; }
:host([data-style="neon"]) .lane.crit .lbl { text-shadow: 0 0 8px rgba(255,45,120,.6); }
:host([data-style="neon"]) .mark.now line { filter: drop-shadow(0 0 4px #22d3ee); }
:host([data-style="neon"]) .mark.ready line { filter: drop-shadow(0 0 4px currentColor); }
:host([data-style="neon"]) .menu { background: rgba(5,12,30,.96); border-color: rgba(58,224,255,.5); box-shadow: 0 0 18px rgba(58,224,255,.3), 0 8px 24px rgba(0,0,0,.5); }
:host([data-style="neon"]) .menu button { color: #cfefff; }
:host([data-style="neon"]) .menu button:hover { background: rgba(58,224,255,.14); color: #fff; }
:host([data-style="neon"]) .tip { background: rgba(5,12,30,.94); border-color: rgba(58,224,255,.45); box-shadow: 0 0 18px rgba(58,224,255,.25), 0 8px 24px rgba(0,0,0,.5); }
:host([data-style="neon"]) .items::-webkit-scrollbar, :host([data-style="neon"]) .stage.scroll::-webkit-scrollbar { width: 4px; }
:host([data-style="neon"]) .stage.scroll::-webkit-scrollbar-thumb { background: rgba(58,224,255,.3); border-radius: 2px; }
:host([data-style="neon"]) .btn.alt { color: #8be9ff; border-color: rgba(58,224,255,.5); background: rgba(34,211,238,.08); }
:host([data-style="neon"]) .btn.alt:hover { box-shadow: 0 0 12px rgba(58,224,255,.5); color: #fff; }
:host([data-style="neon"]) .seg { border-color: rgba(58,224,255,.35); }
:host([data-style="neon"]) .seg button.on { background: rgba(34,211,238,.2); color: #8be9ff; text-shadow: 0 0 8px rgba(58,224,255,.6); }
:host([data-style="neon"]) .node.crit .nm { text-shadow: 0 0 8px rgba(255,45,120,.6); }
:host([data-style="neon"]) .node .sum { filter: drop-shadow(0 0 3px currentColor); }
:host([data-style="neon"]) .items::-webkit-scrollbar-thumb { background: rgba(58,224,255,.3); border-radius: 2px; }
`;

const ID = /^[A-Za-z_][A-Za-z0-9_]*$/;
const CAP = 5000;
const IN_MAX = 500;
const DAY = 86400000;

class OrderCountdownElement extends HTMLElement {
  #config = {};
  #data = null;
  #variables = {};
  #locale = "zh-CN";
  #mode = "run";
  #workshop = null;
  #root;
  #model = null; // 上游数据：{ status, step, error, orders, boms, stock, supply, overdue }
  #plan = null; // 按基准日期分配后的结果：{ asOf, byKey: Map }
  #selected = null;
  #picked = null;
  #search = "";
  #chip = "risk";
  #tips = [];
  #width = 0;
  #height = 0;
  #resize;
  #lastAnim = null;

  constructor() {
    super();
    const shadow = this.attachShadow({ mode: "open" });
    shadow.innerHTML = `<style>${STYLE}</style><div class="root"></div>`;
    this.#root = shadow.querySelector(".root");
    this.#root.addEventListener("click", (event) => this.#onClick(event));
    this.#root.addEventListener("input", (event) => {
      if (!event.target.matches("input[data-search]")) return;
      this.#search = event.target.value;
      this.#renderList();
    });
    this.#root.addEventListener("pointermove", (event) => this.#hover(event));
    this.#root.addEventListener("pointerleave", () => this.#hover(null));
  }

  // 平台每次页面更新（如拖基准日期）都会把同一份配置再传一遍；内容没变就不清缓存、不重查。
  #configKey = null;
  set config(value) { const key = JSON.stringify(value ?? {}); if (key === this.#configKey) return; this.#configKey = key; this.#config = value ?? {}; this.dataset.style = this.#config.visualStyle === "theme" ? "theme" : "neon"; this.#model = null; this.#plan = null; this.#render(); }
  set data(value) { this.#data = value; this.#plan = this.#plan && this.#plan.asOf === this.#asOf() ? this.#plan : null; this.#render(); }
  set locale(value) { this.#locale = TEXT[value] ? value : "zh-CN"; this.#render(); }
  set mode(value) { this.#mode = value ?? "run"; this.#render(); }
  set workshop(value) { this.#workshop = value; this.#render(); }
  set theme(_value) {}
  set variables(value) {
    this.#variables = value ?? {};
    const v = this.#config.orderVariable ? pickValue(this.#variables[this.#config.orderVariable]) : "";
    if (v && v !== this.#picked) { this.#picked = v; this.#selected = v; this.#userPicked = true; this.#lastAnim = null; }
    this.#render();
  }

  connectedCallback() {
    if (!this.dataset.style) this.dataset.style = "neon";
    this.#resize = new ResizeObserver(() => {
      const box = this.#root.querySelector(".stage")?.getBoundingClientRect();
      if (box && (Math.abs(box.width - this.#width) > 2 || Math.abs(box.height - this.#height) > 2)) this.#renderMain(true);
    });
    this.#resize.observe(this);
    this.#render();
  }
  disconnectedCallback() { this.#resize?.disconnect(); clearTimeout(this.#watch); }

  get #text() { return TEXT[this.#locale] ?? TEXT["zh-CN"]; }
  get #still() {
    if (this.#config.animate === false) return true;
    try { return globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false; } catch { return false; }
  }
  #asOf() { return day(this.#data?.asOf) || day(new Date().toISOString()); }

  // ---------- 数据源里的订单（展示用，跟随页面筛选） ----------
  #rows() {
    const roles = this.#config.fieldRoles ?? {};
    const keys = new Set((this.#data?.fields ?? []).map((f) => f.key));
    const missing = ["key", "anchor", "due", "plan", "done"].filter((r) => !roles[r] || !keys.has(roles[r]));
    if (missing.length) return { missing };
    const rows = (this.#data?.rows ?? []).map((row) => ({
      key: str(row[roles.key]), label: roles.label ? str(row[roles.label]) : "", anchor: str(row[roles.anchor]),
      anchorLabel: roles.anchorLabel ? str(row[roles.anchorLabel]) : "", due: day(row[roles.due]),
      plan: Number(row[roles.plan]), done: Number(row[roles.done]) || 0, object: row._object ?? null,
    })).filter((r) => r.key && r.anchor && r.due && Number.isFinite(r.plan) && r.plan > r.done);
    const oc = this.#model?.orderChange;
    if (oc?.size) for (const r of rows) { const ch = oc.get(r.key); if (ch && ch.date !== r.due) { r.dueWas = r.due; r.due = ch.date; } }
    return { rows, type: (this.#data?.rows ?? []).find((r) => r._object?.type)?._object.type };
  }

  // ---------- 上游数据（只读 Cypher，载入一次） ----------
  async #load(type) {
    const c = this.#config, roles = c.fieldRoles ?? {};
    const model = { status: "loading", step: this.#text.steps.orders, orders: [], boms: new Map(), stock: new Map(), supply: new Map(), overdue: new Map(),
      orderChange: new Map(), supplyChange: new Map() };
    this.#model = model;
    const need = [type, roles.key, roles.anchor, roles.due, roles.plan, roles.done, c.structureObjectType, c.structureRootField, c.structureParentField,
      c.structurePartField, c.supplyObjectType, c.supplyPartField, c.supplyDueField, c.supplyQtyField];
    const opt = [roles.label, roles.anchorLabel, c.structurePartLabelField, c.structureQtyField, c.structureQtyDenField, c.structureWhereField,
      c.structureVersionField, c.stockObjectType, c.stockPartField, c.stockQtyField, c.stockWhereField, c.supplyDoneField, c.supplyKeyField,
      c.supplyLabelField, c.supplySourceField, ...list(c.supplyStatusFields), c.changeObjectType, c.changeOrderField, c.changeSupplyLabelField,
      c.changeSupplyPartField, c.changeDateField, c.changeTimeField, c.changeWhereField];
    if (!this.#workshop || need.some((v) => !v || !ID.test(v)) || opt.some((v) => v && !ID.test(v))) {
      model.status = "failed"; model.error = "config"; this.#render(); return;
    }
    const q = (statement, params) => this.#workshop.query({ kind: "cypher", statement, params: params ?? {} });
    const qIn = async (statement, values, extra = {}) => {
      const chunks = [], out = [];
      for (let i = 0; i < values.length; i += IN_MAX) chunks.push(values.slice(i, i + IN_MAX));
      await pool(chunks, 3, async (chunk) => { out.push(...((await q(statement, { ...extra, list: chunk }))?.rows ?? [])); });
      return out;
    };
    const step = (s) => { model.step = s; this.#renderMain(); };
    // 在途供给的查询不依赖前面几步，先发出去，第 4 步再取结果。
    const sf = list(c.supplyStatusFields);
    const cond = [...sf.map((f, i) => `o.${f} = $s${i}`), ...(c.supplyDoneField ? [`o.${c.supplyQtyField} > o.${c.supplyDoneField}`] : [])];
    const sret = [`o.${c.supplyPartField} AS m`, `o.${c.supplyDueField} AS d`, `o.${c.supplyQtyField} AS q`, c.supplyDoneField && `o.${c.supplyDoneField} AS dn`,
      c.supplyKeyField && `o.${c.supplyKeyField} AS k`, c.supplyLabelField && `o.${c.supplyLabelField} AS l`, c.supplySourceField && `o.${c.supplySourceField} AS s`].filter(Boolean).join(", ");
    const supplyQuery = q(`MATCH (o:${c.supplyObjectType})${cond.length ? ` WHERE ${cond.join(" AND ")}` : ""} RETURN ${sret} LIMIT ${CAP}`,
      Object.fromEntries(sf.map((_, i) => [`s${i}`, c.supplyOpenValue ?? ""])));
    supplyQuery.catch(() => {}); // 前面几步失败时不留未处理的拒绝；第 4 步 await 时照常抛出
    try {
      // 0 已批准的交期变更：订单的新承诺日、采购行的新交货日，替代原日期参与计算。
      if (c.changeObjectType && c.changeDateField && (c.changeOrderField || (c.changeSupplyLabelField && c.changeSupplyPartField))) {
        const cret = [`o.${c.changeDateField} AS d`, c.changeTimeField && `o.${c.changeTimeField} AS t`, c.changeOrderField && `o.${c.changeOrderField} AS k`,
          c.changeSupplyLabelField && `o.${c.changeSupplyLabelField} AS b`, c.changeSupplyPartField && `o.${c.changeSupplyPartField} AS m`].filter(Boolean).join(", ");
        const cw = c.changeWhereField ? ` WHERE o.${c.changeWhereField} = $cw` : "";
        const ch = await q(`MATCH (o:${c.changeObjectType})${cw} RETURN ${cret} LIMIT ${CAP}`, c.changeWhereField ? { cw: c.changeWhereValue ?? "" } : {});
        const put = (map, key, d, t) => { const cur = map.get(key); if (!cur || str(t) >= cur.time) map.set(key, { date: d, time: str(t) }); };
        for (const r of ch?.rows ?? []) {
          const d = day(r.d);
          if (!d) continue;
          if (str(r.m) && str(r.b)) put(model.supplyChange, `${str(r.b)}|${str(r.m)}`, d, r.t);
          else if (str(r.k)) put(model.orderChange, str(r.k), d, r.t);
        }
      }
      // 1 全部未交订单：分配要按全公司的排队，不受页面筛选影响。
      const ret = [["k", roles.key], ["a", roles.anchor], ["d", roles.due], ["p", roles.plan], ["q", roles.done], ["l", roles.label], ["al", roles.anchorLabel]]
        .filter(([, f]) => f).map(([a, f]) => `o.${f} AS ${a}`).join(", ");
      const so = await q(`MATCH (o:${type}) WHERE o.${roles.plan} > o.${roles.done} RETURN ${ret} LIMIT ${CAP}`);
      model.orders = (so?.rows ?? []).map((r) => ({ key: str(r.k), anchor: str(r.a), due: day(r.d), openQty: Number(r.p) - (Number(r.q) || 0),
        label: str(r.l), anchorLabel: str(r.al) })).filter((o) => o.key && o.anchor && o.due && o.openQty > 0);
      for (const o of model.orders) { const chg = model.orderChange.get(o.key); if (chg && chg.date !== o.due) { o.dueWas = o.due; o.due = chg.date; } }
      model.truncated = !!so?.truncated;
      const products = [...new Set(model.orders.map((o) => o.anchor))];
      // 2 BOM：每个产品取最新版本、主料。
      const bomWhere = c.structureWhereField ? ` AND o.${c.structureWhereField} = $w` : "";
      const w = c.structureWhereField ? num(c.structureWhereValue) : undefined;
      const bret = [`o.${c.structureParentField} AS pa`, `o.${c.structurePartField} AS m`, c.structurePartLabelField && `o.${c.structurePartLabelField} AS n`,
        c.structureQtyField && `o.${c.structureQtyField} AS un`, c.structureQtyDenField && `o.${c.structureQtyDenField} AS ud`,
        c.structureVersionField && `o.${c.structureVersionField} AS v`].filter(Boolean).join(", ");
      // 先数每个产品的 BOM 行数，再把产品拼成不超过 CAP 行的批次，一批一个 IN 查询（逐个产品查太多太慢）。
      const wp = w !== undefined ? { w } : {};
      const from = `MATCH (o:${c.structureObjectType}) WHERE o.${c.structureRootField} IN $list${bomWhere}`;
      const counts = new Map();
      for (const r of await qIn(`${from} RETURN o.${c.structureRootField} AS rt, count(o) AS cnt`, products, wp)) counts.set(str(r.rt), Number(r.cnt) || 0);
      const batches = [];
      for (const p of products.filter((x) => counts.get(x) > 0).sort((a, b) => counts.get(b) - counts.get(a))) {
        const n = counts.get(p);
        const b = batches.find((x) => x.size + n <= CAP && x.items.length < IN_MAX);
        if (b) { b.items.push(p); b.size += n; } else batches.push({ items: [p], size: n });
      }
      const byRoot = new Map(products.map((p) => [p, []])), cut = new Set();
      let done = products.length - batches.reduce((s, b) => s + b.items.length, 0);
      await pool(batches, 3, async (b) => {
        const res = await q(`${from} RETURN o.${c.structureRootField} AS rt, ${bret} LIMIT ${CAP}`, { list: b.items, ...wp });
        for (const r of res?.rows ?? []) byRoot.get(str(r.rt))?.push(r);
        if (res?.truncated) for (const p of b.items) cut.add(p);
        step(this.#text.steps.bom((done += b.items.length), products.length));
      });
      for (const p of products) {
        let rows = byRoot.get(p);
        if (c.structureVersionField) { const v = rows.reduce((m, r) => (str(r.v) > m ? str(r.v) : m), ""); rows = rows.filter((r) => str(r.v) === v); }
        const children = new Map(), names = new Map();
        for (const r of rows) {
          const m = str(r.m), pa = str(r.pa);
          if (!m) continue;
          if (r.n) names.set(m, str(r.n));
          if (!pa || m === p && !pa) continue;
          const un = Number(r.un), ud = Number(r.ud);
          const per = Number.isFinite(un) && un > 0 ? (Number.isFinite(ud) && ud > 0 ? un / ud : un) : 1;
          (children.get(pa) ?? children.set(pa, []).get(pa)).push({ m, per });
        }
        model.boms.set(p, { children, names, truncated: cut.has(p) });
      }
      // 3 库存：用到的产品与物料。
      const mats = new Set(products);
      for (const b of model.boms.values()) for (const kids of b.children.values()) for (const k of kids) mats.add(k.m);
      if (c.stockObjectType && c.stockPartField && c.stockQtyField) {
        step(this.#text.steps.stock);
        const sw = c.stockWhereField ? ` AND o.${c.stockWhereField} = $sw` : "";
        const rows = await qIn(`MATCH (o:${c.stockObjectType}) WHERE o.${c.stockPartField} IN $list${sw} RETURN o.${c.stockPartField} AS m, sum(o.${c.stockQtyField}) AS q`,
          [...mats], c.stockWhereField ? { sw: num(c.stockWhereValue) } : {});
        for (const r of rows) { const qn = Number(r.q); if (str(r.m) && qn > 0) model.stock.set(str(r.m), qn); }
      }
      // 4 在途供给：状态都为“未完成取值”、完成量小于计划量。
      step(this.#text.steps.supply);
      const sp = await supplyQuery;
      model.supplyTruncated = !!sp?.truncated;
      for (const r of sp?.rows ?? []) {
        const m = str(r.m), d0 = day(r.d), left = Number(r.q) - (Number(r.dn) || 0);
        if (!m || !d0 || !(left > 0)) continue;
        const chg = model.supplyChange.get(`${str(r.l)}|${m}`);
        const d = chg?.date ?? d0, was = chg && chg.date !== d0 ? d0 : "";
        (model.supply.get(m) ?? model.supply.set(m, []).get(m)).push({ due: d, was, qty: left, key: str(r.k), label: str(r.l), source: str(r.s) });
      }
      for (const lines of model.supply.values()) lines.sort((a, b) => (a.due < b.due ? -1 : a.due > b.due ? 1 : 0));
      model.status = "ok";
    } catch (error) {
      model.status = "failed"; model.error = error?.message || String(error);
    }
    if (this.#model === model) { this.#plan = null; this.#render(); }
  }

  // ---------- 分配：按承诺日期排队，共用库存与在途 ----------
  #allocate(asOf) {
    const model = this.#model;
    const lead = Number(this.#config.leadDays ?? 7);
    const stock = new Map(model.stock);
    const supply = new Map();
    const overdue = new Map();
    for (const [m, lines] of model.supply) {
      supply.set(m, lines.filter((l) => l.due >= asOf).map((l) => ({ ...l, left: l.qty })));
      const od = lines.filter((l) => l.due < asOf);
      if (od.length) overdue.set(m, od);
    }
    const orders = model.orders.slice().sort((a, b) => (a.due < b.due ? -1 : a.due > b.due ? 1 : a.key < b.key ? -1 : 1));
    const byKey = new Map();
    for (const o of orders) {
      const bom = model.boms.get(o.anchor);
      const lanes = new Map();
      const lane = (m) => lanes.get(m) ?? lanes.set(m, { m, name: bom?.names.get(m) || m, need: 0, stock: 0, lines: [], short: 0, arrive: "", overdue: overdue.get(m) ?? [] }).get(m);
      const take = (m, qty) => { const have = stock.get(m) ?? 0; const use = Math.min(have, qty); if (use > 0) stock.set(m, have - use); return use; };
      let fg = 0;
      const nodes = []; // 展开过的 BOM 节点，深度优先顺序
      const explode = (m, qty, depth, parent = -1) => {
        if (qty <= 1e-9) return;
        const use = take(m, qty);
        const net = qty - use;
        if (depth === 0) fg = use;
        const node = depth > 0 ? { m, name: bom?.names.get(m) || m, depth, parent, need: qty, stock: use, net, kids: false, lines: [], short: 0, arrive: "" } : null;
        const idx = node ? nodes.push(node) - 1 : -1;
        const kids = depth < 12 ? bom?.children.get(m) : null;
        if (depth > 0 && (!kids || !kids.length || use > 0)) { const L = lane(m); L.need += qty; L.stock += use; }
        if (net <= 1e-9) return;
        if (kids && kids.length) { if (node) node.kids = true; for (const k of kids) explode(k.m, net * k.per, depth + 1, idx); return; }
        if (depth === 0) { const L = lane(m); L.need += qty; L.short += net; return; } // 产品没有 BOM：只能看成品库存
        const L = lane(m);
        let rest = net;
        for (const s of supply.get(m) ?? []) {
          if (rest <= 1e-9) break;
          if (s.left <= 0) continue;
          const u = Math.min(s.left, rest);
          s.left -= u; rest -= u;
          const line = { due: s.due, was: s.was, qty: round(u), key: s.key, label: s.label, source: s.source };
          L.lines.push(line); node.lines.push(line);
          if (s.due > L.arrive) L.arrive = s.due;
          if (s.due > node.arrive) node.arrive = s.due;
        }
        if (rest > 1e-9) { L.short += rest; node.short = rest; }
      };
      explode(o.anchor, o.openQty, 0);
      // 组件的到齐日与缺料从子件汇总上来。
      for (let k = nodes.length - 1; k >= 0; k--) {
        const n = nodes[k];
        if (n.parent < 0) continue;
        const p = nodes[n.parent];
        if (n.arrive > p.arrive) p.arrive = n.arrive;
        if (n.short > 1e-9 || n.shortBelow) p.shortBelow = true;
        if (n.lines.length || n.supplyBelow) p.supplyBelow = true;
      }
      const ls = [...lanes.values()];
      const shortLanes = ls.filter((l) => l.short > 1e-9);
      const arrive = ls.reduce((m, l) => (l.arrive > m ? l.arrive : m), "");
      const usedSupply = ls.some((l) => l.lines.length);
      const fromStockOnly = !shortLanes.length && !usedSupply;
      const ready = shortLanes.length ? "" : fromStockOnly ? (fg >= o.openQty - 1e-9 ? asOf : addDays(asOf, lead)) : addDays(arrive > asOf ? arrive : asOf, lead);
      const daysLeft = diffDays(o.due, asOf);
      let status;
      if (shortLanes.length) status = "short";
      else if (fg >= o.openQty - 1e-9) status = "stock";
      else if (ready > o.due) status = "late";
      else status = "ok";
      byKey.set(o.key, { ...o, productLabel: o.anchorLabel || o.anchor, lanes: ls, nodes, fg, ready, arrive, status, daysLeft,
        lateDays: ready && ready > o.due ? diffDays(ready, o.due) : 0, slack: ready && ready <= o.due ? diffDays(o.due, ready) : 0,
        shortCount: shortLanes.length, overdueOrder: daysLeft < 0 });
    }
    return { asOf, byKey };
  }

  // ---------- 渲染 ----------
  #render() {
    if (!this.isConnected) return;
    const text = this.#text;
    const { rows, missing, type } = this.#rows();
    if (missing) { this.#root.innerHTML = `<div class="empty">${esc(text.missing)}${esc(missing.join("、"))}</div>`; return; }
    this.#rowsCache = rows;
    if (!this.#model && this.#workshop && type) this.#load(type);
    const asOf = this.#asOf();
    if (this.#model?.status === "ok" && (!this.#plan || this.#plan.asOf !== asOf)) this.#plan = this.#allocate(asOf);
    if (!this.#root.querySelector(".list")) {
      this.#root.innerHTML = `<div class="list"><input type="search" data-search placeholder="${esc(text.search)}" value="${esc(this.#search)}"><div class="chips"></div><div class="items" role="listbox"></div></div>` +
        `<div class="main"></div>`;
    }
    this.#renderList();
    this.#renderMain();
  }
  #rowsCache = [];
  #userPicked = false;
  #view = "bom";
  #collapsed = new Map(); // 订单 → 收起的 BOM 节点
  #toast = null;
  #autoFor = null;

  #entries() {
    const asOf = this.#asOf();
    const soon = Number(this.#config.soonDays ?? 7);
    return this.#rowsCache.map((r) => {
      const res = this.#plan?.byKey.get(r.key);
      const daysLeft = diffDays(r.due, asOf);
      const kind = !res ? "calc" : daysLeft < 0 ? "overdue" : res.status === "short" ? "short" : res.status === "late" ? "late"
        : daysLeft <= soon ? "soon" : res.status === "stock" ? "stock" : "ok";
      const risk = kind === "overdue" || kind === "short" || kind === "late";
      // 排序：越危险越靠前；同等按承诺日期。
      const rank = kind === "overdue" ? (res?.status === "short" ? 0 : res?.status === "late" ? 3 : 4) : kind === "short" ? 1 : kind === "late" ? 2 : kind === "soon" ? 5 : kind === "calc" ? 6 : 7;
      return { r, res, kind, risk, soon: kind === "soon", daysLeft, rank };
    }).sort((a, b) => a.rank - b.rank || (a.kind === "late" && b.kind === "late" ? b.res.lateDays - a.res.lateDays : 0) || (a.r.due < b.r.due ? -1 : 1));
  }

  #renderList() {
    const text = this.#text;
    const all = this.#entries();
    const s = this.#search.trim().toLowerCase();
    const searched = s ? all.filter((e) => [e.r.key, e.r.label, e.r.anchorLabel, e.r.anchor].some((v) => v && v.toLowerCase().includes(s))) : all;
    const counts = { risk: searched.filter((e) => e.risk).length, soon: searched.filter((e) => e.soon).length, all: searched.length };
    if (this.#chip === "risk" && !counts.risk && this.#plan && !s) this.#chip = "all";
    const shown = searched.filter((e) => this.#chip === "all" || (this.#chip === "risk" ? e.risk : e.soon));
    // 用户还没点过时，等算完再默认选最危险的一张。
    if (!this.#selected || !all.some((e) => e.r.key === this.#selected) || (!this.#userPicked && this.#plan && this.#autoFor !== this.#plan)) {
      this.#selected = shown[0]?.r.key ?? all[0]?.r.key ?? null;
      if (this.#plan) this.#autoFor = this.#plan;
    }
    const chips = this.#root.querySelector(".chips");
    if (chips) chips.innerHTML = ["risk", "soon", "all"].map((k) =>
      `<button type="button" class="chip ${k}${this.#chip === k ? " on" : ""}" data-chip="${k}">${esc(text.chips[k])}<b>${this.#plan || k === "all" ? counts[k] : "…"}</b></button>`).join("") +
      `<span class="cnt">${esc(text.count(shown.length, all.length))}</span>`;
    const items = this.#root.querySelector(".items");
    if (!items) return;
    const b = text.badge;
    const badge = (e) => e.kind === "calc" ? b.calc : e.kind === "overdue" ? (e.res?.status === "short" ? b.overShort(-e.daysLeft) : b.overdue(-e.daysLeft)) : e.kind === "short" ? b.short : e.kind === "late" ? b.late(e.res.lateDays)
      : e.kind === "stock" ? b.stock : b.ok(e.res.slack);
    items.innerHTML = shown.length ? shown.slice(0, 300).map((e) =>
      `<button type="button" class="item${e.r.key === this.#selected ? " on" : ""}" data-key="${esc(e.r.key)}" role="option" aria-selected="${e.r.key === this.#selected}">` +
      `<span class="k">${esc(e.r.key)}</span><span class="bdg ${e.kind}">${esc(badge(e))}</span>` +
      `<span class="c">${esc(e.r.label)}</span><span class="d">${esc(text.promised)} ${esc(e.r.due.slice(5))}</span>` +
      `<span class="p" style="grid-column:1/-1">${esc(e.r.anchorLabel || e.r.anchor)}</span></button>`).join("")
      : `<div class="empty">${esc(text.noOrders)}</div>`;
  }

  #renderMain(quiet) {
    const main = this.#root.querySelector(".main");
    if (!main) return;
    const text = this.#text;
    const model = this.#model;
    if (!model || model.status === "loading") {
      main.innerHTML = `<div class="empty"><span class="spin"></span>${esc(text.loading(model?.step ?? text.steps.orders))}</div>`;
      return;
    }
    if (model.status === "failed") { main.innerHTML = `<div class="empty">${esc(text.failed + model.error)}</div>`; return; }
    const o = this.#plan?.byKey.get(this.#selected);
    const row = this.#rowsCache.find((r) => r.key === this.#selected);
    if (!o || !row) { main.innerHTML = `<div class="empty">${esc(this.#rowsCache.length ? text.pick : text.noOrders)}</div>`; this.#describe(null); return; }
    const animate = !quiet && this.#lastAnim !== `${o.key}|${this.#plan.asOf}` && !this.#still;
    this.#lastAnim = `${o.key}|${this.#plan.asOf}`;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const over = o.daysLeft < 0;
    const v = this.#verdict(o);
    const crit = this.#critical(o);
    const canAsk = !!this.#workshop?.ask && this.#mode === "run";
    main.innerHTML =
      `<div class="head"><div class="clock${over ? " over" : ""}"><span class="l">${esc(over ? text.overdue : text.daysLeft)}</span>` +
      `<span class="n"><span data-count="${Math.abs(o.daysLeft)}">${fmt.format(Math.abs(o.daysLeft))}</span><small>${esc(text.day)}</small></span>` +
      `<span class="s">${esc(text.promised)} ${esc(o.due)}${o.dueWas ? `<br><em class="chg">${esc(text.dueChanged(o.dueWas))}</em>` : ""}</span></div>` +
      `<div class="info"><div class="verdict ${o.status}">${esc(v)}</div><div class="meta">` +
      `<span>${esc(o.key)}</span><span>${esc(text.meta.customer)} <b>${esc(o.label || "—")}</b></span>` +
      `<span>${esc(text.meta.product)} <b>${esc(o.productLabel)}</b></span><span>${esc(text.meta.open)} <b>${fmt.format(o.openQty)}</b></span>` +
      (crit.length ? `<span>${esc(text.meta.key)} <b>${esc(crit.map((l) => l.name).slice(0, 2).join("、"))}</b></span>` : "") + `</div></div>` +
      `<div class="acts">${this.#actButtons(o)}<button type="button" class="btn" data-ask ${canAsk ? "" : `disabled title="${esc(text.askOff)}"`}>✦ ${esc(text.ask)}</button></div></div>` +
      `<div class="bar2"><span class="seg"><button type="button" data-view="bom" class="${this.#view === "bom" ? "on" : ""}">${esc(text.views.bom(o.nodes.length))}</button>` +
      `<button type="button" data-view="key" class="${this.#view === "key" ? "on" : ""}">${esc(text.views.key)}</button></span>` +
      `<span class="lg"><i class="s"></i>${esc(text.legend.stock)}</span><span class="lg"><i class="p"></i>${esc(text.legend.supply)}</span>` +
      `<span class="lg"><i class="x"></i>${esc(text.legend.short)}</span><span class="lg"><i class="o"></i>${esc(text.legend.od)}</span>` +
      (this.#toast?.key === o.key ? `<span class="toast${this.#toast.bad ? " bad" : ""}">${esc(this.#toast.text)}</span>` : "") + `</div>` +
      `<div class="stage${this.#still ? " still" : ""}${this.#view === "bom" ? " scroll" : ""}"></div><div class="foot"></div>`;
    const stage = main.querySelector(".stage");
    const box = stage.getBoundingClientRect();
    this.#width = box.width; this.#height = box.height;
    const { svg, foot } = (this.#view === "bom" ? this.#svgBom : this.#svg).call(this, o, Math.max(360, box.width || 800), Math.max(200, box.height || 360), animate);
    stage.innerHTML = svg + `<div class="tip" hidden></div><div class="menu" hidden></div>`;
    main.querySelector(".foot").innerHTML = foot.map((x) => `<span>${esc(x)}</span>`).join("");
    if (animate) this.#countDown(main.querySelector("[data-count]"));
    this.#describe(o);
  }

  #verdict(o) {
    const t = this.#text.verdict;
    if (o.status === "short") return t.short(o.shortCount);
    if (o.status === "stock") return o.daysLeft < 0 ? t.stockOver(-o.daysLeft) : t.stock;
    if (o.status === "late") return t.late(o.ready, o.lateDays);
    return t.ok(o.ready, o.slack);
  }
  #critical(o) {
    if (o.status === "short") return o.lanes.filter((l) => l.short > 1e-9).sort((a, b) => b.short - a.short);
    return o.arrive ? o.lanes.filter((l) => l.arrive === o.arrive) : [];
  }

  #svg(o, W, H, animate) {
    const text = this.#text;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const asOf = this.#plan.asOf;
    const lead = Number(this.#config.leadDays ?? 7);
    // 泳道：缺料的在前，其次按到齐日期从晚到早；库存覆盖的只计数。
    const drawn = o.lanes.filter((l) => l.short > 1e-9 || l.lines.length)
      .sort((a, b) => (b.short > 0) - (a.short > 0) || b.short - a.short || (a.arrive < b.arrive ? 1 : a.arrive > b.arrive ? -1 : 0));
    const covered = o.lanes.filter((l) => !(l.short > 1e-9) && !l.lines.length).length;
    const top = 48, rowH0 = 26;
    const fgLane = o.fg > 0 ? 1 : 0;
    const maxRows = Math.max(3, Math.floor((H - top - 16) / 22) - 1 - fgLane);
    const lanes = drawn.slice(0, Math.min(maxRows, Number(this.#config.maxLanes ?? 14)));
    const hidden = drawn.length - lanes.length;
    const rows = lanes.length + 1 + fgLane;
    const rowH = Math.max(20, Math.min(rowH0 + 6, (H - top - 10) / rows));
    const L = Math.min(190, Math.max(120, W * 0.2)); // 标签列宽
    const R = W - 70;
    const dates = [asOf, o.due, o.ready, o.arrive, ...o.lanes.flatMap((l) => l.overdue.map((x) => x.due))].filter(Boolean);
    let t0 = toTime(dates.reduce((m, d) => (d < m ? d : m), asOf)) - 3 * DAY;
    t0 = Math.max(t0, toTime(asOf) - 45 * DAY);
    let t1 = Math.max(...[o.due, o.ready, o.arrive, addDays(asOf, 21)].filter(Boolean).map(toTime)) + 6 * DAY;
    const X = (d) => L + ((Math.max(t0, Math.min(t1, toTime(d))) - t0) / (t1 - t0)) * (R - L);
    const xNow = X(asOf), xDue = X(o.due), xReady = o.ready ? X(o.ready) : null;
    const tips = [];
    const reg = (t) => { tips.push(t); return tips.length - 1; };
    let body = "";
    const { axis, marks, defs, zone } = this.#frame(o, X, t0, t1, L, R, top, H, text);
    let y = top + rowH / 2 + 2;
    let i = 0;
    const delay = (k) => (animate ? `--d:${(0.08 * k).toFixed(2)}s` : "--d:0s");
    if (fgLane) {
      const ti = reg({ title: text.stockLane, rows: [[text.tip.need, fmt.format(o.openQty)], [text.tip.stock, fmt.format(o.fg)]] });
      body += `<g class="lane" data-tip="${ti}"><text class="lbl" x="${L - 10}" y="${y}" dy=".35em" text-anchor="end">${esc(text.stockLane)}</text>` +
        `<line class="track" x1="${L}" y1="${y}" x2="${R}" y2="${y}"/><rect class="stk" x="${xNow - 3}" y="${y - 6}" width="6" height="12" rx="2"/>` +
        `<text class="end" x="${xNow + 8}" y="${y}" dy=".35em">${fmt.format(o.fg)} / ${fmt.format(o.openQty)}</text></g>`;
      y += rowH; i++;
    }
    const critSet = new Set(this.#critical(o).map((l) => l.m));
    for (const l of lanes) {
      const crit = critSet.has(l.m) && o.status !== "short" ? " crit" : "";
      const tip = reg({ title: `${l.name}`, sub: l.m, rows: [
        [text.tip.need, fmt.format(l.need)], [text.tip.stock, fmt.format(l.stock)],
        [text.tip.supply, fmt.format(l.lines.reduce((s, x) => s + x.qty, 0))],
        ...(l.short > 1e-9 ? [[text.tip.short, fmt.format(l.short), "hot"]] : []),
        ...(l.arrive ? [[text.tip.arrive, l.arrive]] : []),
        ...(l.overdue.length ? [[text.tip.overdue, fmt.format(l.overdue.reduce((s, x) => s + x.qty, 0)), "hot"]] : [])],
        list: [...l.lines.slice(0, 5).map(text.tip.line), ...l.overdue.slice(0, 3).map((x) => `⚠ ${text.tip.line(x)}`)] });
      let g = `<text class="lbl" x="${L - 10}" y="${y - 4}" text-anchor="end">${crit ? "★ " : ""}${esc(clip(l.name, 12))}</text>` +
        `<text class="sub" x="${L - 10}" y="${y + 9}" text-anchor="end">${esc(l.m)}</text>` +
        `<line class="track" x1="${L}" y1="${y}" x2="${R}" y2="${y}"/>`;
      if (l.stock > 0) g += `<rect class="stk" x="${xNow - 3}" y="${y - 5}" width="6" height="10" rx="2"/>`;
      if (l.arrive) {
        const xe = X(l.arrive > asOf ? l.arrive : asOf);
        g += `<rect class="bar" style="${delay(i)}" x="${xNow}" y="${y - 4}" width="${Math.max(2, xe - xNow)}" height="8" rx="4"/>`;
        if (crit && !this.#still) g += `<path class="flow" d="M${xNow},${y} L${xe},${y}"/>`;
        for (const s of l.lines) g += `<circle class="tick" cx="${X(s.due)}" cy="${y}" r="${Math.min(6, 3 + Math.log10(1 + s.qty))}"/>`;
        g += `<text class="end" x="${xe + 8}" y="${y}" dy=".35em">${esc(l.arrive.slice(5))}</text>`;
      }
      if (l.short > 1e-9) {
        const xs = l.arrive ? X(l.arrive) : xNow;
        g += `<rect class="gap" style="${delay(i)}" x="${xs}" y="${y - 5}" width="${Math.max(4, R - xs)}" height="10" rx="2"/>` +
          `<text class="gapt" x="${R + 6}" y="${y}" dy=".35em">${esc(text.gap(fmt.format(l.short)))}</text>`;
      }
      for (const x of l.overdue) {
        const xo = X(x.due);
        g += `<circle class="od" cx="${xo}" cy="${y}" r="4"/>`;
      }
      body += `<g class="lane${crit}" data-tip="${tip}">${g}</g>`;
      y += rowH; i++;
    }
    // 生产泳道
    if (o.status !== "short" && o.status !== "stock") {
      const xs = X(o.arrive && o.arrive > asOf ? o.arrive : asOf);
      body += `<g class="lane asm${o.status === "late" ? " crit" : ""}"><text class="lbl" x="${L - 10}" y="${y}" dy=".35em" text-anchor="end">${esc(text.assembly(lead))}</text>` +
        `<line class="track" x1="${L}" y1="${y}" x2="${R}" y2="${y}"/>` +
        `<rect class="bar" style="${delay(i + 1)}" x="${xs}" y="${y - 5}" width="${Math.max(2, (xReady ?? xs) - xs)}" height="10" rx="3"/>` +
        (o.status === "late" && !this.#still ? `<path class="flow" d="M${xs},${y} L${xReady},${y}"/>` : "") + `</g>`;
    }
    this.#tips = tips;
    const foot = [];
    if (covered) foot.push(text.covered(covered));
    if (hidden > 0) foot.push(text.earlier(hidden));
    foot.push(text.note);
    return { svg: `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(o.key)}">${defs}<g class="axis">${axis}</g>${zone}${body}${marks}</svg>`, foot };
  }

  // 完整 BOM：按层级缩进的树，每行标出它怎样被满足。
  #svgBom(o, W, H0, animate) {
    const text = this.#text;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const asOf = this.#plan.asOf;
    const lead = Number(this.#config.leadDays ?? 7);
    if (!this.#collapsed.has(o.key)) {
      // 默认收起整枝由库存或早到在途满足、且没有问题的组件。
      this.#collapsed.set(o.key, new Set(o.nodes.map((n, i) => (n.kids && !n.shortBelow && n.arrive !== o.arrive ? i : -1)).filter((i) => i >= 0)));
    }
    const closed = this.#collapsed.get(o.key);
    const visible = [];
    const hiddenUnder = new Set();
    o.nodes.forEach((n, i) => {
      if (n.parent >= 0 && (hiddenUnder.has(n.parent) || closed.has(n.parent))) { hiddenUnder.add(i); return; }
      visible.push(i);
    });
    const top = 48, rowH = 22;
    const fgLane = o.fg > 0 ? 1 : 0;
    const asm = o.status !== "short" && o.status !== "stock" ? 1 : 0;
    const H = Math.max(H0, top + (visible.length + fgLane + asm) * rowH + 24);
    const L = Math.min(320, Math.max(200, W * 0.3));
    const R = W - 70;
    const dates = [asOf, o.due, o.ready, o.arrive, ...o.nodes.flatMap((n) => n.lines.map((l) => l.due))].filter(Boolean);
    let t0 = Math.max(toTime(dates.reduce((m, d) => (d < m ? d : m), asOf)) - 3 * DAY, toTime(asOf) - 45 * DAY);
    const t1 = Math.max(...[o.due, o.ready, o.arrive, addDays(asOf, 21)].filter(Boolean).map(toTime)) + 6 * DAY;
    const X = (d) => L + ((Math.max(t0, Math.min(t1, toTime(d))) - t0) / (t1 - t0)) * (R - L);
    const xNow = X(asOf);
    const tips = [];
    const reg = (t) => { tips.push(t); return tips.length - 1; };
    const crit = (n) => !n.kids && n.arrive && n.arrive === o.arrive && o.status !== "short";
    const canAct = !!(this.#config.supplyAction || this.#config.rescheduleAction) && this.#mode === "run" && !!this.#workshop?.act;
    let y = top + rowH / 2, body = "", k = 0;
    const dl = (i) => (animate ? `--d:${Math.min(1.2, 0.03 * i).toFixed(2)}s` : "--d:0s");
    if (fgLane) {
      body += `<g class="node"><text class="nm" x="8" y="${y}" dy=".35em">${esc(text.stockLane)}</text>` +
        `<line class="axisl" x1="${L}" y1="${y}" x2="${R}" y2="${y}" stroke="var(--oc-track)" stroke-dasharray="2 4"/>` +
        `<text class="ok" x="${xNow + 6}" y="${y}" dy=".35em">${esc(text.bomStock(`${fmt.format(o.fg)} / ${fmt.format(o.openQty)}`))}</text></g>`;
      y += rowH;
    }
    for (const i of visible) {
      const n = o.nodes[i];
      const ind = 8 + (n.depth - 1) * 14;
      const isCrit = crit(n) || (n.kids && n.arrive && n.arrive === o.arrive && o.status !== "short");
      const bad = n.short > 1e-9 || n.shortBelow;
      const cls = `node${n.kids ? " asm" : ""}${isCrit ? " crit" : ""}${bad ? " bad" : ""}`;
      const room = Math.max(4, Math.floor((L - ind - 80) / 11.5));
      const od = this.#overdueOf(n.m);
      const acts = !n.kids && canAct && (n.lines.length || (bad && od.length));
      const tip = reg({ title: n.name, sub: n.m, rows: [
        [text.tip.need, fmt.format(n.need)], [text.tip.stock, fmt.format(n.stock)],
        ...(n.kids && n.net > 1e-9 ? [["↳", fmt.format(n.net)]] : []),
        ...(!n.kids ? [[text.tip.supply, fmt.format(n.lines.reduce((s2, x) => s2 + x.qty, 0))]] : []),
        ...(n.short > 1e-9 ? [[text.tip.short, fmt.format(n.short), "hot"]] : []),
        ...(n.arrive ? [[text.tip.arrive, n.arrive]] : []),
        ...(!n.kids && od.length ? [[text.tip.overdue, fmt.format(od.reduce((s2, x) => s2 + x.qty, 0)), "hot"]] : [])],
        list: [...n.lines.slice(0, 5).map(text.tip.line), ...(!n.kids ? od.slice(0, 3).map((x) => `⚠ ${text.tip.line(x)}`) : []), ...(acts ? [`→ ${text.clickToAct}`] : [])] });
      let g = `<rect class="hl" x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}"/>` +
        (n.kids ? `<text class="tg" x="${ind}" y="${y}" dy=".35em">${closed.has(i) ? "▸" : "▾"}</text>` : "") +
        `<text class="nm" x="${ind + 12}" y="${y}" dy=".35em">${isCrit ? "★ " : ""}${esc(clip(n.name, room))}</text>` +
        `<text class="cd" x="${L - 10}" y="${y}" dy=".35em" text-anchor="end">${esc(n.m)}</text>` +
        `<line x1="${L}" y1="${y}" x2="${R}" y2="${y}" stroke="var(--oc-track)" stroke-dasharray="2 4"/>`;
      if (n.net <= 1e-9) {
        g += `<text class="ok" x="${xNow + 6}" y="${y}" dy=".35em">${esc(text.bomStock(fmt.format(n.stock)))}</text>`;
      } else if (n.kids) {
        if (n.arrive) { const xe = X(n.arrive > asOf ? n.arrive : asOf); g += `<path class="sum" d="M${xNow},${y - 4} V${y} H${xe} V${y - 4}"/><text class="end" x="${xe + 6}" y="${y}" dy=".35em">${esc(n.arrive.slice(5))}</text>`; }
        if (n.shortBelow) g += `<text class="gapt" x="${R + 6}" y="${y}" dy=".35em">${esc(text.bomBelow)}</text>`;
        if (n.stock > 0) g += `<rect class="stk" x="${xNow - 3}" y="${y - 5}" width="6" height="10" rx="2"/>`;
      } else {
        if (n.stock > 0) g += `<rect class="stk" x="${xNow - 3}" y="${y - 5}" width="6" height="10" rx="2"/>`;
        if (n.arrive) {
          const xe = X(n.arrive > asOf ? n.arrive : asOf);
          g += `<rect class="bar" style="${dl(k)}" x="${xNow}" y="${y - 4}" width="${Math.max(2, xe - xNow)}" height="8" rx="4"/>`;
          if (isCrit && !this.#still) g += `<path class="flow" d="M${xNow},${y} L${xe},${y}"/>`;
          for (const s2 of n.lines) g += `<circle class="tick" cx="${X(s2.due)}" cy="${y}" r="${Math.min(6, 3 + Math.log10(1 + s2.qty))}"/>`;
          g += `<text class="end" x="${xe + 8}" y="${y}" dy=".35em">${esc(n.arrive.slice(5))}</text>`;
        }
        if (n.short > 1e-9) {
          const xs = n.arrive ? X(n.arrive) : xNow;
          g += `<rect class="gap" style="${dl(k)}" x="${xs}" y="${y - 5}" width="${Math.max(4, R - xs)}" height="10" rx="2"/>` +
            `<text class="gapt" x="${R + 6}" y="${y}" dy=".35em">${esc(text.gap(fmt.format(n.short)))}</text>`;
          for (const x of od) g += `<circle class="od" cx="${X(x.due)}" cy="${y}" r="4"/>`;
        }
      }
      body += `<g class="lane ${cls}" data-tip="${tip}"${n.kids ? ` data-node="${i}"` : acts ? ` data-act="${i}"` : ""}>${g}</g>`;
      y += rowH; k++;
    }
    if (asm) {
      const xs = X(o.arrive && o.arrive > asOf ? o.arrive : asOf), xr = o.ready ? X(o.ready) : xs;
      body += `<g class="lane asm${o.status === "late" ? " crit" : ""}"><text class="lbl" x="8" y="${y}" dy=".35em">${esc(text.assembly(lead))}</text>` +
        `<rect class="bar" style="${dl(k)}" x="${xs}" y="${y - 5}" width="${Math.max(2, xr - xs)}" height="10" rx="3"/></g>`;
    }
    const { axis, marks, defs, zone } = this.#frame(o, X, t0, t1, L, R, top, H, text);
    this.#tips = tips;
    const foot = [text.note];
    return { svg: `<svg viewBox="0 0 ${W} ${H}" style="height:${H}px" preserveAspectRatio="none" role="img" aria-label="${esc(o.key)}">${defs}<g class="axis">${axis}</g>${zone}${body}${marks}</svg>`, foot };
  }

  #overdueOf(m) {
    const asOf = this.#plan?.asOf ?? "";
    return (this.#model?.supply.get(m) ?? []).filter((l) => l.due < asOf);
  }

  // 坐标、竖线与晚交区，两种视图共用。
  #frame(o, X, t0, t1, L, R, top, H, text) {
    const asOf = this.#plan.asOf;
    const xNow = X(asOf), xDue = X(o.due), xReady = o.ready ? X(o.ready) : null;
    let axis = "";
    const span = (t1 - t0) / DAY;
    const step = span > 120 ? 28 : span > 60 ? 14 : 7;
    for (let t = toTime(asOf) - Math.floor((toTime(asOf) - t0) / (step * DAY)) * step * DAY; t <= t1; t += step * DAY) {
      const x = L + ((t - t0) / (t1 - t0)) * (R - L);
      if (x < L - 1) continue;
      axis += `<line x1="${x}" y1="${top - 4}" x2="${x}" y2="${H - 6}"/><text x="${x}" y="${top - 8}" text-anchor="middle">${fromTime(t).slice(5)}</text>`;
    }
    const zone = o.status === "late" && xReady ? `<rect class="zone" x="${xDue}" y="${top - 4}" width="${Math.max(0, xReady - xDue)}" height="${H - top - 2}"/>` +
      `<text class="zonet" x="${(xDue + xReady) / 2}" y="${top + 8}" text-anchor="middle">${esc(text.lateZone(o.lateDays))}</text>` : "";
    const ms = [{ cls: "now", x: xNow, label: `${text.today} ${asOf.slice(5)}` }, { cls: "due", x: xDue, label: `${text.promised} ${o.due.slice(5)}` },
      ...(xReady !== null && o.status !== "stock" && o.ready !== asOf ? [{ cls: `ready${o.status === "late" ? " late" : ""}`, x: xReady, label: `${text.ready} ${o.ready.slice(5)}` }] : [])]
      .sort((a, b) => a.x - b.x);
    const lastX = [-1e9, -1e9, -1e9];
    for (const m of ms) { let lv = lastX.findIndex((v) => m.x - v > 96); if (lv < 0) lv = 2; m.lv = lv; lastX[lv] = m.x; }
    const marks = ms.map((m) => `<g class="mark ${m.cls}">${m.cls === "now" ? `<rect class="halo" x="${m.x - 6}" y="${top - 4}" width="12" height="${H - top - 2}" rx="6"/>` : ""}` +
      `<line x1="${m.x}" y1="${top - 4}" x2="${m.x}" y2="${H - 4}"/><text x="${m.x}" y="${top - 22 - m.lv * 13}" text-anchor="middle">${esc(m.label)}</text></g>`).join("");
    const defs = `<defs><linearGradient id="oc-crit" x1="0" x2="1"><stop offset="0" stop-color="var(--oc-primary)"/><stop offset="1" stop-color="var(--oc-risk)"/></linearGradient>` +
      `<linearGradient id="oc-asm" x1="0" x2="1"><stop offset="0" stop-color="var(--oc-warn)" stop-opacity=".5"/><stop offset="1" stop-color="var(--oc-warn)"/></linearGradient>` +
      `<pattern id="oc-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="var(--oc-risk)" opacity=".08"/><line x1="0" y1="0" x2="0" y2="6" stroke="var(--oc-risk)" stroke-width="2" opacity=".35"/></pattern></defs>`;
    return { axis, marks, defs, zone };
  }

  // ---------- 行动 ----------
  #expediteTargets(o, only) {
    // 缺料：催逾期在途；否则：催决定可交日的关键物料用到的采购。
    const pick = [];
    const nodes = only !== undefined ? [o.nodes[only]] : null;
    if (nodes) {
      const n = nodes[0];
      pick.push(...n.lines.map((l) => ({ ...l, m: n.m, name: n.name, need: n.arrive })));
      if (n.short > 1e-9) pick.push(...this.#overdueOf(n.m).map((l) => ({ ...l, m: n.m, name: n.name, overdue: true })));
    } else if (o.status === "short") {
      for (const l of o.lanes.filter((x) => x.short > 1e-9)) pick.push(...this.#overdueOf(l.m).map((x) => ({ ...x, m: l.m, name: l.name, overdue: true })));
    } else if (o.status !== "stock") {
      for (const l of this.#critical(o)) pick.push(...l.lines.map((x) => ({ ...x, m: l.m, name: l.name })));
    }
    const seen = new Set();
    return pick.filter((x) => x.key && !seen.has(x.key) && seen.add(x.key));
  }

  #actButtons(o) {
    const c = this.#config, text = this.#text;
    const on = this.#mode === "run" && !!this.#workshop?.act;
    let html = "";
    if (c.supplyAction) {
      const n = this.#expediteTargets(o).length;
      html += `<button type="button" class="btn alt" data-expedite ${on && n ? "" : `disabled title="${esc(on ? text.noTargets : text.actOff)}"`}>⚑ ${esc(text.expedite(n))}</button>`;
    }
    if (c.rescheduleAction) {
      const n = this.#reschedTargets(o).length;
      html += `<button type="button" class="btn alt" data-resched ${on && n ? "" : `disabled title="${esc(on ? text.noResched : text.actOff)}"`}>⇄ ${esc(text.reschedule(n))}</button>`;
    }
    if (c.orderAction) html += `<button type="button" class="btn alt" data-notify ${on ? "" : `disabled title="${esc(text.actOff)}"`}>✉ ${esc(text.notify)}</button>`;
    if (c.promiseAction) {
      const need = this.#needsPromise(o);
      html += `<button type="button" class="btn alt" data-promise ${on && need ? "" : `disabled title="${esc(on ? text.promiseOff : text.actOff)}"`}>⌛ ${esc(text.promise)}</button>`;
    }
    return html;
  }

  // 物料最晚要到的日期：承诺日减生产周期，不早于明天。
  #needBy(o) {
    const asOf = this.#plan.asOf;
    const d = addDays(o.due, -Number(this.#config.leadDays ?? 7));
    const min = addDays(asOf, 1);
    return d > min ? d : min;
  }
  #reschedTargets(o, only) {
    const d = this.#needBy(o);
    return this.#expediteTargets(o, only).filter((x) => x.overdue || x.due > d);
  }
  #needsPromise(o) { return o.status === "short" || o.status === "late" || o.daysLeft < 0; }
  #promiseDate(o) {
    const asOf = this.#plan.asOf;
    if (!o.ready) return "";
    return o.ready > asOf ? o.ready : addDays(asOf, 1);
  }

  #menu(event, i) {
    const o = this.#plan?.byKey.get(this.#selected);
    const stage = this.#root.querySelector(".stage");
    const el = stage?.querySelector(".menu");
    if (!o || !el) return;
    const c = this.#config, text = this.#text, n = o.nodes[i];
    const ex = c.supplyAction ? this.#expediteTargets(o, i).length : 0;
    const rs = c.rescheduleAction ? this.#reschedTargets(o, i).length : 0;
    el.innerHTML = `<h5>${esc(n.name)} · ${esc(n.m)}</h5>` +
      (ex ? `<button type="button" data-menu="expedite" data-i="${i}">${esc(text.menuExpedite(ex))}</button>` : "") +
      (rs ? `<button type="button" data-menu="resched" data-i="${i}">${esc(text.menuResched(this.#needBy(o), rs))}</button>` : "") +
      (!ex && !rs ? `<div class="none">${esc(text.menuNone)}</div>` : "");
    el.hidden = false;
    const tip = stage.querySelector(".tip"); if (tip) tip.hidden = true;
    const box = stage.getBoundingClientRect();
    let x = event.clientX - box.left + 8, y = event.clientY - box.top + 8;
    if (x + el.offsetWidth > box.width) x = Math.max(0, box.width - el.offsetWidth - 4);
    if (y + el.offsetHeight > box.height) y = Math.max(0, event.clientY - box.top - el.offsetHeight - 8);
    el.style.left = `${x}px`; el.style.top = `${y + stage.scrollTop}px`;
  }
  #closeMenu() { const el = this.#root.querySelector(".stage .menu"); if (el && !el.hidden) { el.hidden = true; return true; } return false; }

  #params(spec, extra) {
    const out = {};
    for (const line of String(spec ?? "").split(/\n|;|；/)) {
      const m = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
      if (m) out[m[1]] = m[2];
    }
    for (const [k, v] of Object.entries(extra ?? {})) if (k && v) out[k] = String(v).slice(0, 1000);
    return out;
  }

  // 改期、改承诺交期由对方异步审批，结果稍后写进交期变更单；提交后每 5 秒数一次，最多 2 分钟，条数变了就重新载入。
  #watch = null;
  #watchChanges() {
    const c = this.#config;
    if (!c.changeObjectType || !this.#workshop) return;
    clearTimeout(this.#watch);
    const cw = c.changeWhereField ? ` WHERE o.${c.changeWhereField} = $cw` : "";
    const params = c.changeWhereField ? { cw: c.changeWhereValue ?? "" } : {};
    const count = async () => Number((await this.#workshop.query({ kind: "cypher", statement: `MATCH (o:${c.changeObjectType})${cw} RETURN count(o) AS n`, params }))?.rows?.[0]?.n) || 0;
    const until = Date.now() + 120000;
    count().then((base) => {
      const tick = async () => {
        if (!this.isConnected || Date.now() > until) return;
        const n = await count().catch(() => base);
        if (n !== base) { this.#model = null; this.#plan = null; this.#render(); return; }
        this.#watch = setTimeout(tick, 5000);
      };
      this.#watch = setTimeout(tick, 5000);
    }).catch(() => {});
  }

  async #act(kind, only) {
    const o = this.#plan?.byKey.get(this.#selected);
    const c = this.#config, text = this.#text;
    if (!o || this.#mode !== "run" || !this.#workshop?.act) return;
    let request;
    if (kind === "notify") {
      const row = this.#rowsCache.find((r) => r.key === o.key);
      if (!c.orderAction || !row?.object) return;
      request = { actionType: c.orderAction, objects: [row.object], params: this.#params(c.orderActionParams, { [c.actionNoteParam || ""]: text.notifyNote(o, this.#verdict(o)) }) };
    } else if (kind === "promise") {
      const row = this.#rowsCache.find((r) => r.key === o.key);
      if (!c.promiseAction || !row?.object) return;
      request = { actionType: c.promiseAction, objects: [row.object], params: this.#params(c.promiseActionParams, {
        [c.changeDateParam ?? "new_value"]: this.#promiseDate(o), [c.changeReasonParam ?? "reason"]: text.promiseReason(o, this.#verdict(o)) }) };
    } else if (kind === "resched") {
      const targets = this.#reschedTargets(o, only);
      if (!c.rescheduleAction || !c.supplyObjectType || !targets.length) return;
      const d = this.#needBy(o);
      const items = [...new Map(targets.map((t) => [t.m, t])).values()].slice(0, 6)
        .map((t) => `${t.name}（${t.m}）${t.overdue ? "已逾期" : `原定 ${t.due}`}`).join("；");
      request = { actionType: c.rescheduleAction, objects: targets.slice(0, 50).map((t) => ({ type: c.supplyObjectType, id: t.key })),
        params: this.#params(c.rescheduleActionParams, { [c.changeDateParam ?? "new_value"]: d, [c.changeReasonParam ?? "reason"]: text.reschedReason(o, d, items) }) };
    } else {
      const targets = this.#expediteTargets(o, only);
      if (!c.supplyAction || !c.supplyObjectType || !targets.length) return;
      const items = [...new Map(targets.map((t) => [t.m, t])).values()].slice(0, 6)
        .map((t) => `${t.name}（${t.m}）${t.overdue ? "逾期在途，需确认到货日" : `需 ${t.due} 前到货`}`).join("；");
      request = { actionType: c.supplyAction, objects: targets.slice(0, 50).map((t) => ({ type: c.supplyObjectType, id: t.key })),
        params: this.#params(c.supplyActionParams, { [c.actionNoteParam || ""]: text.expediteNote(o, items) }) };
    }
    try {
      const res = await this.#workshop.act(request);
      this.#toast = { key: o.key, text: res?.status === "pending_approval" ? text.actPending : text.acted(request.objects.length - (res?.failed ?? 0)) };
      if (kind === "resched" || kind === "promise") this.#watchChanges();
    } catch (error) {
      const code = error?.code;
      this.#toast = { key: o.key, text: code === "cancelled" ? text.actCancel : text.actFail + (error?.message || String(error)), bad: code !== "cancelled" };
    }
    this.#renderMain(true);
  }

  #countDown(el) {
    const n = Number(el?.dataset.count);
    if (!el || !Number.isFinite(n)) return;
    const fmt = new Intl.NumberFormat(this.#locale);
    const from = n + 30, start = performance.now(), dur = 1100;
    const stepFn = (now) => {
      if (!el.isConnected) return;
      const k = Math.min(1, (now - start) / dur);
      el.textContent = fmt.format(Math.round(from - (from - n) * (1 - Math.pow(1 - k, 3))));
      if (k < 1) requestAnimationFrame(stepFn);
    };
    requestAnimationFrame(stepFn);
  }

  #hover(event) {
    const stage = this.#root.querySelector(".stage");
    const tipEl = stage?.querySelector(".tip");
    if (!stage || !tipEl) return;
    const node = event?.target?.closest?.("[data-tip]");
    const t = node ? this.#tips[Number(node.dataset.tip)] : null;
    if (!t) { tipEl.hidden = true; return; }
    tipEl.innerHTML = `<h4>${esc(t.title)}${t.sub ? ` <small style="font-weight:400;opacity:.7">${esc(t.sub)}</small>` : ""}</h4>` +
      `<dl>${t.rows.map(([k, v, c]) => `<dt>${esc(k)}</dt><dd class="${c || ""}">${esc(v)}</dd>`).join("")}</dl>` +
      (t.list?.length ? `<ul>${t.list.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "");
    tipEl.hidden = false;
    const box = stage.getBoundingClientRect();
    const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
    const sc = stage.scrollTop;
    let x = event.clientX - box.left + 16, y = event.clientY - box.top + 14;
    if (x + w > box.width) x = event.clientX - box.left - w - 16;
    if (y + h > box.height) y = Math.max(0, box.height - h);
    tipEl.style.left = `${Math.max(0, x)}px`; tipEl.style.top = `${Math.max(0, y) + sc}px`;
  }

  #ask() {
    const o = this.#plan?.byKey.get(this.#selected);
    if (!o || this.#mode !== "run" || !this.#workshop?.ask) return;
    const c = this.#config;
    const fmt = new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 1 });
    const crit = o.status !== "short" ? this.#critical(o).slice(0, 3).map((l) => `${l.name}（${l.m}，${l.arrive} 到齐）`).join("、") : "";
    const short = o.lanes.filter((l) => l.short > 1e-9).slice(0, 5).map((l) => `${l.name}（${l.m}）缺 ${fmt.format(l.short)}`).join("、");
    const od = o.lanes.filter((l) => l.overdue.length && l.short > 1e-9).slice(0, 5)
      .map((l) => `${l.name} ${l.overdue.slice(0, 2).map((x) => `${x.label || x.key} ${x.source} ${x.due} 余 ${fmt.format(x.qty)}`).join("；")}`).join("、");
    const row = this.#rowsCache.find((r) => r.key === o.key);
    const supplyType = c.supplyObjectType;
    const objects = [
      ...(row?.object ? [row.object] : []),
      ...(supplyType && c.supplyKeyField ? this.#critical(o).flatMap((l) => [...l.lines, ...l.overdue]).filter((x) => x.key).slice(0, 15).map((x) => ({ type: supplyType, id: x.key })) : []),
    ];
    this.#workshop.ask(this.#text.question(o, this.#verdict(o), crit, short, od), { objects })?.catch?.(() => {});
  }

  #describe(o) {
    if (!this.#workshop?.describe) return;
    const entries = this.#plan ? this.#entries() : [];
    const counts = { risk: entries.filter((e) => e.risk).length, soon: entries.filter((e) => e.soon).length, all: entries.length };
    this.#workshop.describe({
      summary: (o ? this.#text.summary(o, this.#verdict(o)) : this.#text.pick).slice(0, 500),
      details: {
        asOf: this.#plan?.asOf, leadDays: Number(this.#config.leadDays ?? 7), orders: counts,
        selected: o ? { key: o.key, customer: o.label, product: o.productLabel, openQty: o.openQty, promised: o.due, ready: o.ready || null,
          status: o.status, lateDays: o.lateDays, slack: o.slack, fromFinishedStock: o.fg,
          critical: this.#critical(o).slice(0, 5).map((l) => ({ part: l.m, name: l.name, arrive: l.arrive || null, short: round(l.short) })),
          overdueSupply: o.lanes.filter((l) => l.overdue.length && l.short > 1e-9).slice(0, 8).map((l) => ({ part: l.m, lines: l.overdue.slice(0, 3) })) } : null,
        topRisk: entries.filter((e) => e.risk).slice(0, 15).map((e) => ({ key: e.r.key, customer: e.r.label, promised: e.r.due, kind: e.kind, lateDays: e.res?.lateDays })),
      },
    });
  }

  #onClick(event) {
    const chip = event.target.closest("[data-chip]");
    if (chip) { this.#chip = chip.dataset.chip; this.#renderList(); return; }
    const item = event.target.closest("[data-key]");
    if (item) { this.#selected = item.dataset.key; this.#userPicked = true; this.#renderList(); this.#renderMain(); return; }
    const view = event.target.closest("[data-view]");
    if (view) { this.#view = view.dataset.view; this.#renderMain(true); return; }
    const node = event.target.closest("[data-node]");
    if (node) {
      const set = this.#collapsed.get(this.#selected), i = Number(node.dataset.node);
      if (set) { if (set.has(i)) set.delete(i); else set.add(i); }
      const sc = this.#root.querySelector(".stage")?.scrollTop ?? 0;
      this.#renderMain(true);
      const st = this.#root.querySelector(".stage"); if (st) st.scrollTop = sc;
      return;
    }
    const pick = event.target.closest("[data-menu]");
    if (pick) { this.#closeMenu(); this.#act(pick.dataset.menu, Number(pick.dataset.i)); return; }
    if (event.target.closest(".menu")) return;
    const actNode = event.target.closest("[data-act]");
    if (actNode) { this.#menu(event, Number(actNode.dataset.act)); return; }
    if (this.#closeMenu()) return;
    if (event.target.closest("[data-expedite]:not([disabled])")) { this.#act("expedite"); return; }
    if (event.target.closest("[data-resched]:not([disabled])")) { this.#act("resched"); return; }
    if (event.target.closest("[data-notify]:not([disabled])")) { this.#act("notify"); return; }
    if (event.target.closest("[data-promise]:not([disabled])")) { this.#act("promise"); return; }
    const ask = event.target.closest("[data-ask]");
    if (ask && !ask.disabled) this.#ask();
  }
}

async function pool(items, n, fn) {
  let i = 0;
  await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => { while (i < items.length) await fn(items[i++]); }));
}
function pickValue(v) {
  if (v == null) return "";
  if (Array.isArray(v)) return v.length === 1 ? pickValue(v[0]) : "";
  if (typeof v === "object") return pickValue(v.value ?? v.values ?? v.key ?? v.id ?? null);
  return str(v);
}
function list(v) { return (Array.isArray(v) ? v : String(v ?? "").split(/[,，\n]/)).map((x) => String(x).trim()).filter(Boolean); }
function num(v) { const s = str(v); return s !== "" && Number.isFinite(Number(s)) ? Number(s) : s; }
function str(v) { return v === undefined || v === null ? "" : String(v).trim(); }
function day(v) { const s = str(v); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : ""; }
function toTime(d) { return Date.parse(`${d}T00:00:00Z`); }
function fromTime(t) { return new Date(t).toISOString().slice(0, 10); }
function addDays(d, n) { return fromTime(toTime(d) + n * DAY); }
function diffDays(a, b) { return Math.round((toTime(a) - toTime(b)) / DAY); }
function round(n) { return Math.round(n * 1000) / 1000; }
function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
function clip(value, n) { const s = String(value); return s.length > n ? `${s.slice(0, n - 1)}…` : s; }

customElements.define("scm-order-countdown", OrderCountdownElement);
