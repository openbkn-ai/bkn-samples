import {WorkshopElement} from "./shared.js";
import { taskGraph, span } from "./graph.js";
import {
  html as h,
  str,
  list,
  dateLabel,
  geometry,
  axis,
  mark,
  facts,
} from "./shared.js";

function evaluateGraph(rows, c) {
  const graph = taskGraph(rows, c);
  const { tasks, order, duplicates, cycle } = graph;
  if (duplicates.size || cycle || tasks.size !== rows.length)
    throw Error("任务编号为空、重复或存在层级循环，请核对任务与上级编号。");
  const alerts = new Set(list(c.riskValues)),
    ready = new Set(list(c.readyValues));
  const queue = [];
  for (const t of tasks.values()) {
    t.left = t.predecessors.length;
    if (!t.left) queue.push(t);
    const unresolved = t.predecessors.filter((id) => !tasks.has(id));
    t.notes = [];
    if(t.conflictingForecast)t.notes.push("多个函数返回试排日期，请指定一个排程函数");
    if(c.target==="schedule_target"&&!t.row[c.target]) t.notes.push("目标待核对");
    if (unresolved.length)
      t.notes.push("缺少前置任务 " + unresolved.join("、"));
    if (t.parent && !tasks.has(t.parent)) t.notes.push("上级任务未加载");
    if (t.row._ruleState === "pending") t.notes.push("检查中");
    if (t.row._ruleState === "error") t.notes.push("检查失败");
    if (
      t.plan.start !== null &&
      t.plan.end !== null &&
      t.plan.start > t.plan.end
    )
      t.notes.push("计划起止倒置");
    if (t.target !== null && (t.actual.end ?? t.ready ?? t.plan.end) > t.target)
      t.notes.push("超出目标");
    t.blocked =
      t.checks.some((r) => r.severity !== "pass") || (!t.forecast && alerts.has(t.status));
    t.unclassified =
      !!c.status && !t.forecast && !t.checks.some(r=>r.severity==="pass") &&
      !t.excluded &&
      !t.blocked &&
      !ready.has(t.status) &&
      (!t.status || !alerts.size || ready.size > 0);
    t.state = t.excluded
      ? "已排除"
      : t.blocked
        ? "有风险"
        : t.forecast ? "试排通过" : ready.has(t.status)
          ? "已就绪"
          : t.unclassified
            ? (t.status || "未填状态") + " · 待确认"
            : t.status || "待确认";
  }
  for (let i = 0; i < queue.length; i++) {
    const t = queue[i];
    for (const key of t.successors) {
      const next = tasks.get(key);
      if (!t.excluded) {
        if (t.blocked || t.notes.length)
          next.notes.push("前置风险 · " + t.title);
        const end = t.actual.edge ?? (t.ready !== null ? t.ready : t.plan.edge);
        if (end !== null && next.plan.start !== null && end > next.plan.start)
          next.notes.push("前置时间冲突 · " + t.title);
      }
      if (--next.left === 0) queue.push(next);
    }
  }
  for (const { task: t } of order) {
    if (t.left) t.notes.push("前置依赖不完整或成环");
    t.risk = !t.excluded && (t.blocked || t.notes.length > 0);
  }
  return graph;
}
export class ProgramView extends WorkshopElement {
  collapsed=new Set();
  page=0;
  text="";
  selectedId="";
  constructor(){
    super();
    this.main.addEventListener("click",e=>this.click(e));
    this.main.addEventListener("input",e=>{
      if(!e.target.matches("[data-search]"))return;
      if(this.filter==="path")this.filter="all";
      this.text=e.target.value;this.detailsOpen=false;this.page=0;this.reveal="";this.collapsed.clear();this.queue();
    });
  }
  click(e) {

    const b = e.target.closest("button");
    if (!b) return;
    const id = b.value;
    if (b.name === "fold") {
      if (this.collapsed.has(id)) this.collapsed.delete(id);
      else this.collapsed.add(id);
    }
    if (b.name === "pick") {
      const t = this.active.get(id);
      if (!t) return;
      this.selectedId = id;
      this.detailsOpen = true;
      this.selected(t.row);
      if (
        this.settings.productOutput &&
        this.settings.productOutput !== this.settings.scopeProduct &&
        t.item
      )
        this.dispatchEvent(
          new CustomEvent("workshop:set-variable", {
            detail: { variable: this.settings.productOutput, value: t.item },
            bubbles: true,
            composed: true,
          }),
        );
    }
    if (b.name === "view") {
      this.filter = id;
      this.page = 0;
      this.text = "";
      this.collapsed.clear();
      this.detailsOpen = false;
    }
    if (b.name === "page") this.page = Number(id);
    if (b.name === "close") this.detailsOpen = false;
    if (b.name === "ask")
      this.ask(
        "依据选中任务的状态、时间和依赖，说明风险和建议。区分已知事实与待确认事项。" +
          JSON.stringify(this.context),
      );
    this.queue();
  }
  render() {

    const c = this.settings,
      rows = this.source?.rows || [];
    if (!c.taskName) return this.empty(false, "请选择任务名称、标识和时间属性");
    if (!rows.length) return this.empty(true, "当前范围没有任务");
    const group = str(this.binding[c.scopeBill]),
      item = str(this.binding[c.scopeProduct]);
    if (
      (c.scopeBill && !c.scopeKey) ||
      (c.scopeProduct && !c.productCode) ||
      (c.scopeBill && c.scopeBill === c.scopeProduct)
    )
      return this.empty(false, "请分别绑定主对象和子对象的编号属性与对应变量");
    const signature = JSON.stringify([
      group,
      item,
      c.scopeKey,
      c.productCode,
      c.taskKey,
    ]);
    if (signature !== this.scoped) {
      this.scoped = signature;
      this.collapsed.clear();
      this.page = 0;
      this.text = "";
      this.detailsOpen = false;
      this.filter = "all";
    }
    let graph;
    try {
      graph = evaluateGraph(
        rows.filter((r) => !group || str(r[c.scopeKey]) === group),
        c,
      );
    } catch (e) {
      return this.empty(false, e.message);
    }
    const { order, tasks } = graph;
    const focus = new Set(),
      matches = new Set(),
      q = this.text.toLowerCase().trim();
    let count = 0,
      pending = 0;
    for (const { task: t } of order) {
      t.item = str(t.row[c.productCode]) || tasks.get(t.parent)?.item || "";
      if (item && t.item !== item) continue;
      focus.add(t.id);
      if (t.risk || t.unclassified) count++;
      if (t.unclassified) pending++;
      if (
        (this.filter !== "risk" || t.risk || t.unclassified) &&
        [t.name, t.id, t.status].some((v) => v.toLowerCase().includes(q))
      )
        matches.add(t.id);
    }
    for (let i = order.length - 1; i >= 0; i--) {
      const t = order[i].task;
      if (matches.has(t.id) && tasks.has(t.parent)) matches.add(t.parent);
    }
    if (this.selectedId && !matches.has(this.selectedId))
      this.detailsOpen = false;
    this.active = new Map(
      [...tasks].filter(([id]) => focus.has(id) || matches.has(id)),
    );
    let folded = Infinity;
    const visible = order.filter(({ task: t, depth }) => {
      if (!matches.has(t.id) || depth > folded) return false;
      folded = this.collapsed.has(t.id) ? depth : Infinity;
      return true;
    });
    const size = Math.min(200, Math.max(10, Number(c.rowsPerPage) || 60));
    const last = Math.max(0, Math.ceil(visible.length / size) - 1);
    this.page = Math.min(last, this.page);
    const bounds = geometry(
      [...this.active.values()].flatMap((t) => [
        t.plan.start,
        t.plan.edge,
        t.actual.start,
        t.actual.edge,
        t.ready,
        t.target,
      ]),
    );
    const picked = this.detailsOpen ? this.active.get(this.selectedId) : null;
    const button = (name, value, text, attrs = "") =>
      '<button name="' +
      name +
      '" value="' +
      h(value) +
      '" ' +
      attrs +
      ">" +
      h(text) +
      "</button>";
    const lines = visible
      .slice(this.page * size, (this.page + 1) * size)
      .map(({ task: t, depth }) => {
        const state = t.risk
          ? t.notes[0] ||
            (t.checks.some((r) => r.severity !== "pass")
              ? "规则待核查"
              : t.status) ||
            "有风险"
          : t.state;
        return (
          '<div class="name" style="--depth:' +
          depth +
          '">' +
          (t.children.some((x) => matches.has(x.id))
            ? button(
                "fold",
                t.id,
                this.collapsed.has(t.id) ? "▸" : "▾",
                'aria-expanded="' + !this.collapsed.has(t.id) + '"',
              )
            : "") +
          button(
            "pick",
            t.id,
            t.name,
            'class="label" part="task-label" aria-current="' +
              (t === picked) +
              '"',
          ) +
          '<small class="' +
          (t.risk ? "alert" : "") +
          '">' +
          h((t.forecast && t.risk?"试排 · ":"")+state) +
          '</small></div><div class="track">' +
          span(bounds, t.plan, t.forecast?"projected":"", t.name, t.forecast ? (t.risk?"试排风险":"试排") : t.status, t.progress) +
          mark(bounds, t.target, "", "目标 " + dateLabel(t.target)) +
          mark(bounds, t.ready, "available", "预计 " + dateLabel(t.ready)) +
          "</div>"
        );
      })
      .join("");
    let detail = "";
    if (picked) {
      const t = picked;
      const names = (ids) => ids.map((k) => tasks.get(k)?.name || k).join("、");
      const info = [
        ["基线状态", t.status || "未提供"],
        ...(t.forecast ? [["原计划", dateLabel(t.original.start)+" 至 "+dateLabel(t.original.end)]] : []),
        [t.forecast?"试排":"计划", dateLabel(t.plan.start) + " 至 " + dateLabel(t.plan.end)],
        ["进度", t.progress === null ? "未提供" : t.progress + "%"],
        ["实际开始", dateLabel(t.actual.start)],
        ["实际结束", dateLabel(t.actual.end)],
        ["目标", dateLabel(t.target)],
        ["预计", dateLabel(t.ready)],
        ["前置", names(t.predecessors)],
        ["影响后续", names(t.successors)],
        ["检查提示", t.notes.join("、")],
        [
          "规则",
          t.checks
            .map((r) => r.name + " · " + (r.text || r.severity))
            .join("、"),
        ],
        [t.forecast?"原计划原因":"原因", t.row[c.reason]],
        ["依据", t.row[c.evidence]],
        [t.forecast?"原计划影响":"影响", t.row[c.impact]],
        ["结论", t.decision],
        ["排除依据", t.row[c.exclusionReason]],
      ];
      this.context = { id: t.id, name: t.name, group, item: t.item, info };
      detail =
        '<aside class="detail" part="detail">' +
        button("close", "", "关闭") +
        "<h3>" +
        h(t.name) +
        "</h3>" +
        facts(info) +
        (this.runtime?.ask?button("ask", "", "问助手"):"") +
        "</aside>";
    }
    this.describe(
      "范围内 " + focus.size + " 项任务，需关注 " + count + " 项",
      picked ? this.context : { group, item, count },
    );
    this.show(
      "<style>.general .name{gap:4px;padding:6px 8px 6px min(60px,8px + var(--depth)*12px)}.general .label{overflow-wrap:anywhere;font-weight:550}.general .track{align-self:stretch}.general .name small{max-width:42%;overflow-wrap:anywhere}.general .progress-fill{background:#166551;position:absolute;inset:0 auto 0 0}.general .bar-caption{position:relative}.general .bar-status{display:none}.general .detail{overflow:auto}.general .axis,.general .col{background:#829ab114}</style>" +
        '<div class="tools">' +
        button(
          "view",
          "all",
          "全部任务 " + focus.size,
          'aria-pressed="' + (this.filter !== "risk") + '"',
        ) +
        button(
          "view",
          "risk",
          "需关注 " + count,
          'aria-pressed="' + (this.filter === "risk") + '"',
        ) +
        '<input type="search" data-focus="search" data-search placeholder="搜索名称、编号或状态" value="' +
        h(this.text) +
        '"><small>蓝条 计划　紫条 试排　绿色填充 实际进度　虚线 目标　菱形 预计</small></div>' +
        (pending
          ? '<p class="banner">含 ' +
            pending +
            " 项状态待确认。请核对就绪和风险状态映射，待确认项不代表已阻塞。</p>"
          : "") +
        (this.source.truncated
          ? '<p class="banner">仅加载部分数据，依赖结果可能不完整</p>'
          : "") +
        '<div class="general ' +
        (picked ? "split" : "") +
        '"><div class="panel"><div class="grid"><div class="col">任务 / 子任务</div>' +
        axis(bounds) +
        lines +
        "</div>" +
        (!lines ? "<p>没有匹配的任务</p>" : "") +
        '<div class="tools">' +
        button("page", this.page - 1, "上一页", this.page ? "" : "disabled") +
        (this.page + 1) +
        " / " +
        (last + 1) +
        button(
          "page",
          this.page + 1,
          "下一页",
          this.page === last ? "disabled" : "",
        ) +
        "</div></div>" +
        detail +
        "</div>",
    );
  }
}
