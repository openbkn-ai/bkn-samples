import {compare,comparison} from "./compare.js";
import {poolFor,poolList,poolSets,inspector,poolCss} from "./pool.js";
import {eventIssues,notices} from "./events.js";
import {styles,strip,review,capacity} from "./advice.js";
import {trialQuestion} from "./preset.js";
import {
  DAY,
  html as h,
  stamp,
  endOf,
  dateLabel as date,
  geometry,
  bar,
} from "./shared.js";
import { scheduleModel, checkSlot } from "./engine.js";
const css = styles+`
.rs{--edge:1px solid var(--workshop-color-border,#dfe5ec);--paper:var(--workshop-color-surface,#fff);--soft:var(--workshop-color-surface-alt,#f6f8fb);--ink:var(--workshop-color-primary,#255db0);display:grid;gap:10px;min-width:0}
.rs button,.rs select,.rs input{min-height:31px;background:var(--paper);border-radius:6px}
.rs button:hover,.rs button[aria-pressed=true],.rs button.selected{border-color:var(--ink);background:color-mix(in srgb,var(--ink) 8%,var(--paper));color:var(--ink)}
.rs button.primary{background:var(--ink);color:white}.rs .tools{gap:7px}.rs .right{margin-left:auto}
.rs .work{display:grid;grid-template-columns:clamp(205px,20%,290px) minmax(0,1fr);gap:10px;align-items:start}
.rs .box{border:var(--edge);border-radius:9px;background:var(--paper);overflow:hidden}
.rs .head{padding:10px;background:var(--soft);border-bottom:var(--edge);display:flex;align-items:center;justify-content:space-between;gap:4px}
.rs .list{overflow:auto;height:350px;padding:6px;display:grid;gap:5px;align-content:start}
.rs .list button{display:grid;gap:4px;text-align:left;cursor:grab;min-width:0;min-height:78px;padding:8px}
.rs small{font-size:12px}.rs .list small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rs .scroll{overflow:auto;max-height:401px}.rs .sheet{display:grid;grid-template-columns:155px minmax(700px,1fr)}
.rs .lane,.rs .scale{position:relative;border-bottom:var(--edge);background-size:calc(100% / 21) 100%;background-image:linear-gradient(90deg,var(--workshop-color-border,#ddd) 1px,transparent 1px)}
.rs .labelcell{position:sticky;left:0;z-index:3;background:var(--paper);padding:10px;border-bottom:var(--edge);display:grid;align-content:center;gap:4px}
.rs .scale,.rs .corner{position:sticky;top:0;z-index:4;display:flex;background-color:var(--soft);padding:8px 0}
.rs .corner{padding:10px;z-index:5}.rs .scale span{flex:1;text-align:center;font-size:11px}.rs .lane.over{box-shadow:inset 0 0 0 2px var(--ink)}
.rs .lane button{position:absolute;overflow:hidden;white-space:nowrap;min-height:26px;height:26px;padding:0 4px;cursor:grab;background:var(--ink);color:white;border:1px solid var(--paper);font-size:12px}
.rs .lane .bad{background:var(--workshop-color-danger,#b42318)}.rs .lane .ghost{background:var(--soft);color:var(--ink);border:2px dashed var(--ink);pointer-events:none}
.rs .lane button.selected{outline:2px solid var(--ink);outline-offset:1px}
.rs .footer{padding:10px;background:var(--soft);border-top:var(--edge)}
.rs .editor{padding:12px;display:grid;gap:10px}.rs .editor label{display:grid;gap:4px;color:var(--workshop-color-text-muted,#556)}.rs .editor .tools{align-items:end}
.rs .note{padding:8px;background:var(--soft);border-radius:6px;overflow-wrap:anywhere}.rs .warn{color:var(--workshop-color-warning,#97520d)}.rs .pass{color:var(--workshop-color-success,#267257)}
@media(max-width:700px){.rs .work{grid-template-columns:1fr}.rs .list{height:170px}}
`;
const label = (x) => x.product || x.name;
const fmt = (ms) => (ms == null ? "待定" : date(ms).slice(5));
export class Board {
  constructor(host) {
    this.host = host;
    this.tab = "all";
    this.search = "";
    this.version = 0;
    const el = host.main;
    el.addEventListener("click", (e) => this.click(e));
    el.addEventListener("input", (e) => {
      if (e.target.name === "search") {
        this.search = e.target.value;
        host.queue();
      }
    });
    el.addEventListener("change", (e) => {
      const { name, value } = e.target;
      if(name==="scope")this.filterResource(value);
      if (name === "day") this.first = stamp(value);
      if (["resource", "start", "end"].includes(name)) {
        this.draft[name] = value;this.focusLine=true;
        this.check();
      }
      host.queue();
    });
    el.addEventListener("dragstart", (e) => {
      const item = e.target.closest("[data-task]");
      if (item && !this.model.byId.get(item.dataset.task)?.done) {
        this.drag = item.dataset.task;
        e.dataTransfer.setData("text/plain", this.drag);
        e.dataTransfer.effectAllowed = "move";
      }
    });
    el.addEventListener("dragend", () => {
      this.drag = null;
    });
    el.addEventListener("dragleave", (e) =>
      e.target.closest("[data-line]")?.classList.remove("over"),
    );
    el.addEventListener("dragover", (e) => {
      const lane = e.target.closest("[data-line]");
      if (lane && this.drag) {
        e.preventDefault();
        lane.classList.add("over");
      }
    });
    el.addEventListener("drop", (e) => {
      const lane = e.target.closest("[data-line]");
      if (!lane || !this.drag) return;
      e.preventDefault();
      const rect = lane.getBoundingClientRect();
      const offset = Math.max(
        0,
        Math.min(20, Math.floor(((e.clientX - rect.left) * 21) / rect.width)),
      );
      this.pick(this.drag, lane.dataset.line, this.first + offset * DAY);
      this.drag = null;
    });
  }
  clear() {
    this.version++;
    this.compared=new Map();this.period=null;this.baseline=null;this.draft = null;this.inspected=null;
    this.detail="";this.feedback = "";
    this.busy = false;
    this.results = null;
    this.failed = false;
  }
  filterResource(value){
    this.clear();
    this.scope=value;
    this.tab=value?"member":"all";
    this.open=!!value;
    this.search="";
    this.focusLine=!!value;
    const group=this.model.groups.get(value);
    if(group?.tasks.length&&!group.tasks.some(t=>t.start<this.first+21*DAY&&t.end>this.first)){
      this.first=Math.floor(group.tasks[0].start/DAY)*DAY-3*DAY;
    }
  }
  inspect(item,part){
    if(!item)return;
    this.clear();this.inspected=item.id;
    const t=part||item.parts.find(x=>x.resource===this.scope)||item.parts[0];
    this.id=t?.id;
    if(t){
      if(!t.create)this.host.selected(t.row);
      if(t.start!=null)this.first=Math.floor(t.start/DAY)*DAY-4*DAY;
      this.focusLine=true;
    }
    this.host.queue();
  }
  pick(id, line, day) {
    const t = this.model.byId.get(id);
    if (!t||t.done) return;
    if (this.host.settings.fixedResource && !t.create && line && line !== t.resource) return;
    if(this.scope){this.scope="";this.tab="all";this.open=false;}
    this.clear();
    const win = t.project?.trial_window;
    const start = t.start ?? stamp(win?.start),
      end = t.knownTiming ? t.end - 1 : stamp(win?.end);
    const days =
      start != null && end != null
        ? Math.floor(end / DAY) - Math.floor(start / DAY)
        : null;
    const from = day ?? start;
    this.draft = {
      kind: "resourceCandidate",
      key: t.key,
      create: t.create,
      resource: this.host.settings.fixedResource && !t.create ? t.resource : line ?? t.resource ?? "",
      start: from == null ? "" : date(from),
      end: from != null && days != null ? date(from + days * DAY) : "",
    };
    this.id = id;this.focusLine=true;
    if (!line)
      this.first =
        Math.floor((start ?? t.target ?? this.first) / DAY) * DAY - 6 * DAY;
    if (!t.create) this.host.selected(t.row);
    this.check();
  }
  info(){return this.results?.find(x=>x.advice)?.advice}
  issues() {
    const d = this.draft;
    const issues = checkSlot(
      this.model.groups.get(d.resource),
      this.id,
      stamp(d.start),
      endOf(d.end),
    );
    const c=this.host.settings,g=this.model.groups.get(d.resource);
    const task=this.model.byId.get(this.id);
    if(c.fixedResource && !task.create && task.resource!==d.resource) issues.push("只可在原资源调整日期");
    if(c.predecessorKey && task.row[c.predecessorKey]){
      const prev=this.model.tasks.find(x=>!x.create && x.key===String(task.row[c.predecessorKey]));
      if(!prev?.knownTiming || prev.end>stamp(d.start)) issues.push("前序任务未结束或日期未知 · "+task.row[c.predecessorKey]);
    }
    if(c.lineDailyCapacity && (c.dailyLoad||c.loadPercent)&&g&&d.start&&d.end){
      const a=stamp(d.start),b=endOf(d.end);
      if(b-a>3660*DAY)issues.push("试排范围过长，无法核对每日容量");
      else for(let x=a;x<b;x+=DAY){
        const cell=capacity(g,c,this.info()||this.calendar,x,this.model.byId.get(this.id),d);
        if(cell.left<0||cell.text==="?"){issues.push(cell.detail);break;}
      }
    }
    if(c.ruleCalendar&&this.results&&!this.info()?.calendar) issues.push("日历函数未返回有效事件，请核实后重试");
    if(this.info()?.candidates?.some(x=>x.resource===d.resource&&x.eligible===false))issues.push("该资源未通过候选资格检查");
    const expected = this.host.settings.resourceRuleTools?.length ?? 0;
    if (expected && this.results && this.results.length < expected)
      issues.push("试排检查未全部返回，请核实规则后重试");
    if(this.model.byId.get(this.id)?.create&&c.initialRef&&c.dailyLoad&&!this.model.byId.get(this.id).row[c.dailyLoad])issues.push("每日投入未知，请核对投入量及工期");
    if (this.incomplete) issues.push("数据缺失或截断，需核实完整占用");
    return issues;
  }
  async check() {
    const h = this.host,
      n = ++this.version;
    this.detail="";this.feedback = "";
    this.results = null;
    this.failed = false;
    this.busy = false;
    const d = this.draft;
    const period=JSON.stringify([d.key,d.start,d.end]);
    if(period!==this.period){this.compared.clear();this.period=period}
    this.compared.delete(d.resource);
    if (
      !d.resource ||
      !d.start ||
      !d.end ||
      d.start > d.end ||
      h.pageMode !== "run"
    ) {
      h.queue();
      return;
    }
    this.busy = true;
    h.queue();
    try {
      const { results } = await h.runtime.query({ ...d });
      if (this.version === n) {
        if (!Array.isArray(results)) throw new Error("Missing rule results");
        this.results = results;
        this.compared.set(d.resource,results.map(({name,text,severity})=>({name,text,severity})));
        const t=this.model.byId.get(this.id);
        if(!t.create&&t.resource===d.resource&&date(t.start)===d.start&&date(t.end-1)===d.end)
          this.baseline=this.info()?.impact;
        if(this.info()?.calendar)this.calendar={calendar:this.info().calendar,week:this.info().week};
      }
    } catch {
      if (n === this.version) {
        this.failed = true;
        this.feedback = "校验未完成，请检查函数配置或重试";
      }
    } finally {
      if (n === this.version) {
        this.busy = false;
        h.queue();
      }
    }
  }
  allowed() {
    return (
      !this.busy &&
      this.results &&
      !this.issues().length &&
      this.results.every(r => ["pass","warn"].includes(r?.severity))
    );
  }
  async click(e) {
    const b = e.target.closest("button");
    if (!b) return;
    if(b.dataset.detail){this.detail=b.dataset.detail;this.host.queue();return;}
    if(b.dataset.pick&&this.draft){this.draft.resource=b.dataset.pick;this.focusLine=true;return this.check();}
    if(b.dataset.task){
      const t=this.model.byId.get(b.dataset.task);
      if(this.scope&&t?.resource!==this.scope)this.filterResource(t?.resource||"");
      return this.inspect(this.pool.get(t?.poolId),t);
    }
    if(b.dataset.pool)return this.inspect(this.pool.get(b.dataset.pool));
    if(b.dataset.adjust)return this.pick(b.dataset.adjust);
    if(b.dataset.member){
      this.filterResource(b.dataset.member===this.scope?"":b.dataset.member);
    }
    if(b.name==="pool")this.open=!this.poolOpen;
    if(b.name==="dismiss")this.clear();
    const h = this.host;
    if (b.dataset.tab) {
      this.tab = b.dataset.tab;this.open=true;if(this.tab!=="member")this.scope="";
      if (this.tab === "link") this.first = null;
      this.search = "";
      this.clear();
    }
    if (b.dataset.shift) this.first += Number(b.dataset.shift) * DAY;
    if (b.name === "project" && h.settings.projectPage) {
      const task=this.draft&&this.model.byId.get(this.id);
      if(task?.bill)for(const [variable,value] of [[h.settings.linkBill,task.bill],[h.settings.linkProduct,task.product||null]]){
        if(variable)h.dispatchEvent(new CustomEvent("workshop:set-variable",{detail:{variable,value},bubbles:true,composed:true}));
      }
      try{await h.runtime.openPage(h.settings.projectPage)}
      catch{this.feedback="未能打开项目页，请检查页面 ID";h.queue()}
      return;
    }
    if (b.name === "close") this.clear();
    if (b.name === "retry") return this.check();
    if (b.name === "ask" && this.draft) {
      h.ask(trialQuestion(this.model.byId.get(this.id),this.draft,
        this.model.groups.get(this.draft.resource),this.issues(),this.results,this.busy,this.failed));
    }
    if (["save","request"].includes(b.name) && this.allowed()) {
      const n = this.version;
      this.busy = true;
      h.queue();
      try {
        await h.runtime.act({ ...this.draft, ...(b.name==="request"?{request:true}:{}) });
        if (n === this.version)
          this.feedback = b.name==="request"?"核对申请后提交，在申请与审批页查看进展":"请在方案表单核对，确认后才会加入方案";
      } catch {
        if (n === this.version)
          this.feedback = b.name==="request"?"请返回现状，核对事件、业务检查和数据范围":"未打开方案表单，请检查操作配置和权限";
      } finally {
        if (n === this.version) this.busy = false;
      }
    }
    h.queue();
  }
  editor(t) {
    const d = this.draft,
      c = this.host.settings,
      p = t.project;
    const options = [...this.model.groups.values()]
      .map(
        (g) =>
          '<option value="' +
          h(g.id) +
          '" ' +
          (d.resource === g.id ? "selected" : "") +
          ">" +
          h(g.name)+" · "+h(g.id) +
          "</option>",
      )
      .join("");
    const issues = this.issues(),
      win = p?.trial_window;
    const risk =
      win && d.end > win.end
        ? Math.round((stamp(d.end) - stamp(win.end)) / DAY)
        : 0;
    const impact = win
      ? "目标工期 " +
        win.start +
        " 至 " +
        win.end +
        " · " +
        p.decision +
        " · " +
        (risk
          ? "试排结束日晚于目标 " + risk + " 天"
          : d.end === win.end
            ? "试排结束日与目标一致，实际完工待确认"
            : d.end
              ? "试排结束日早于目标 " +
                Math.round((stamp(win.end) - stamp(d.end)) / DAY) +
                " 天"
              : "待选完工日") +
        (p.kit_date && d.start && d.start < p.kit_date
          ? " · 早于预计齐套日 " + p.kit_date
          : "")
      : "";
    const compressed =
      win &&
      d.start &&
      d.end &&
      stamp(d.end) - stamp(d.start) < stamp(win.end) - stamp(win.start);
    const findings = (this.results ?? [])
      .map(
        (r) =>
          '<div class="note ' +
          (r.severity === "pass"
            ? "pass"
            : r.severity === "warn"
              ? "warn"
              : "alert") +
          '">' +
          h(
            { pass: "通过", warn: "提醒", block: "阻塞", unknown: "待核实" }[
              r.severity
            ],
          ) +
          " · " +
          h(r.name) +
          "　" +
          h(r.text) +
          "</div>",
      )
      .join("");
    return `<div class="box editor">
   <div class="tools"><strong>${t.create ? "首次排程" : "调整试排"} · ${h(label(t))}</strong><small>${h(t.bill || t.key)}　${h(t.name)}　${t.create ? "待排" : h(t.resource) + " " + fmt(t.start) + " — " + fmt(t.end == null ? null : t.end - 1)}</small>
    <button class="right" name="close">收起</button></div>
   ${!t.create && t.row[c.constraintStatus] ? "<small>原计划 · " + h(t.row[c.constraintStatus]) + " " + h(t.row[c.evidence]) + "</small>" : ""}
   ${t.target!=null ? '<small class="'+(d.end>date(t.target)?"warn":"")+'">目标日期 '+h(date(t.target))+(d.end>date(t.target)?" · 预计超期":"")+'</small>' : ""}
   ${c.projectPage?'<small>试排仅在本页预览。加入方案后点击上方「计算」，再查看项目交期。</small>':''}
   ${compressed ? '<div class="warn">试排时长短于目标工期，需核实产能和实际生产周期。</div>' : ""}
   ${impact ? '<div class="note ' + (risk ? "warn" : "") + '">' + h(impact) + "</div>" : ""}
   <div class="tools"><label>安排到<select name="resource" ${c.fixedResource && !t.create ? "disabled" : ""}><option value="">选择资源</option>${options}</select></label>
   <label>计划开始<input name="start" type="date" value="${h(d.start)}"></label>
   <label>计划结束<input name="end" type="date" value="${h(d.end)}"></label>
   <button name="retry">重新检查</button>${this.host.runtime?.ask?'<button name="ask">问助手</button>':""}
   ${t.create&&c.requestEvent?'<button class="primary right" name="request" '+(this.allowed()?'':'disabled')+'>提交分配申请…</button>':''}
   ${(t.create ? c.createOperation : c.adjustOperation) ? '<button class="primary right" name="save" ' + (this.allowed() ? "" : "disabled") + ">加入方案…</button>" : t.create&&c.requestEvent?"":"<small>仅试排 · 未配置方案操作</small>"}</div>
   ${issues.length ? '<div class="alert">' + h(issues.join(" · ")) + "</div>" : '<div class="pass">并行上限检查通过</div>'}
   ${(!c.calendarSource||c.ruleCalendar) && !this.info()?.calendar ? '<small class="warn">未绑定独立日历，资源可用性请核对业务检查结果</small>' : !issues.length ? '<small>已核对不可用时段窗口</small>' : ""}
   ${t.create&&!d.resource?'<div class="note">先确认起止日期，再从下方选择资源核对条件。空闲只代表有余量。</div>':""}
   ${this.allowed()&&this.results?.some(x=>x.severity==="warn")?'<div class="warn">有业务提醒，可加入推演。请先核实以下条件，再决定是否执行。</div>':""}
   ${this.busy ? "正在检查…" : findings}${this.results && !this.results.length ? (c.resourceRuleTools?.length ? "<small>业务规则未返回结果</small>" : "<small>未配置业务规则，仅检查已接入的资源约束</small>") : ""}
   ${review(this.info(),this.model.groups,d,"本次调整后",this.baseline?.length?this.baseline:this.original?.impact||[])}
   ${this.busy || (c.fixedResource && !t.create)?"":comparison(compare(this.model.groups,t,d,c,this.info()||this.calendar,this.results,this.incomplete,this.compared),c)}
   ${this.feedback ? '<div role="status">' + h(this.feedback) + "</div>" : ""}</div>`;
  }
  render() {
    const host = this.host,
      c = host.settings,
      data = host.source;
    if (!data?.lines)
      return host.empty(true, "等待资源档案，请检查资源数据源和 Studio 版本");
    const bill = host.binding[c.linkBill],
      product = host.binding[c.linkProduct];
    const signature = JSON.stringify([c, data, bill, product]);
    if(c.taskSource&&!data.catalog)return host.empty(true,"等待独立任务数据，请检查任务源和 Studio 版本");
    if(c.taskSource&&data.catalog.truncated)return host.empty(false,"任务源被截断，请缩小业务范围");
    if (signature !== this.signature) {

      this.calendarState="";this.bootstrap=null;this.calendar=null;this.original=null;this.model = scheduleModel(c.ruleCalendar?{...data,calendar:null}:data, c);
      this.estimatedWeek=undefined;
      try{this.pool=poolFor(this.model.tasks,data.catalog,c)}
      catch(e){return host.empty(false,e.message)}
      this.signature=signature;
      this.clear();
      if (this.link !== JSON.stringify([bill, product]) || (c.useBaseDate && this.baseDate!==data.asOf)) {
        this.baseDate=data.asOf;
        this.link = JSON.stringify([bill, product]);
        this.tab = bill ? "link" : c.useBaseDate ? "all" : "todo";this.scope="";this.open=undefined;
        this.search = "";
        this.first = null;
      }
    }
    this.incomplete = Boolean(
      data.truncated ||
      data.lines.truncated ||
      (c.calendarSource && (!data.calendar || data.calendar.truncated)) ||
      (c.backlogSource && (!data.backlog || data.backlog.truncated)),
    );
    const { groups, tasks, byId } = this.model;
    if(!groups.size)return host.empty(true,"没有可排资源，请检查档案编码和上级类型。");
    if(groups.size !== data.lines.rows.filter(row=>!c.groupValue || row[c.lineKind]!==c.groupValue).length)
      return host.empty(false,"资源编码为空或重复，请检查资源档案。");
    if(tasks.some(t=>!t.key) || byId.size!==tasks.length)
      return host.empty(false,"任务缺少唯一对象标识或标识重复，请检查计划与待排需求。");
    if(tasks.some(t=>!t.create && (!groups.has(t.resource)||!t.knownTiming)))this.incomplete=true;
    if(!c.ruleCalendar && c.calendarSource && data.calendar?.rows?.some(row=>{
      const start=stamp(row[c.downtimeStart]),end=endOf(row[c.downtimeEnd]);
      return !row[c.downtimeResource] || start===null || end===null || end<=start;
    }))this.incomplete=true;
    if(!this.bootstrap && !this.incomplete && c.lineDailyCapacity && c.resourceRuleTools?.length && host.pageMode==="run"){
      const seed=tasks.find(t=>!t.create&&t.knownTiming);
      if(seed){
        this.calendarState="正在核对日历事件";const token=this.bootstrap={};
        host.runtime.query({kind:"resourceCandidate",key:seed.key,resource:seed.resource,create:false,start:date(seed.start),end:date(seed.end-1)})
          .then(({results})=>{
            if(token!==this.bootstrap)return;
            const a=results.find(x=>x.advice?.calendar)?.advice;
            this.calendarState=a?"":"检查函数未返回日历，冲突结果待核实";
            if(a){this.original={impact:a.impact};this.calendar={calendar:a.calendar,week:a.week};}
            host.queue();
          }).catch(()=>{if(token===this.bootstrap){this.calendarState="日历检查失败，冲突结果待核实";host.queue();}});
      }
    }
    const related = (t) =>
      t.bill === bill && (!product || product === t.product);
    const linked = tasks.filter(related);
    const firstRelated =
      linked.find((t) => t.project) ||
      linked[0] ||
      tasks.find((t) => t.knownTiming);
    if (this.first == null)
      this.first =
        Math.floor(
          ((c.useBaseDate ? stamp(data.asOf) : null) ?? stamp(firstRelated?.project?.trial_window?.start) ??
            firstRelated?.start ??
            firstRelated?.target ??
            stamp(data.asOf) ??
            Date.now()) / DAY,
        ) *
          DAY -
        7 * DAY;
    const bounds = geometry([], date(this.first), 21);
    const current = this.draft && byId.get(this.id);
    const collisions=eventIssues(groups,c,this.calendar);
    if(c.estimateWork&&this.estimatedWeek!==this.calendar?.week){
      this.pool=poolFor(tasks,data.catalog,c,this.calendar?.week);
      this.estimatedWeek=this.calendar?.week;
    }
    const sets=poolSets(this.pool,collisions,linked,bill);
    const member=groups.get(this.scope);
    if(!member&&this.tab==="member"){this.tab="todo";this.scope=""}
    sets.member=member?sets.all.filter(item=>item.parts.some(t=>t.resource===member.id)):[];
    const selected=this.pool.get(this.inspected);
    this.poolOpen=this.open??(this.tab==="link"||sets.todo.length>0);
    const tabs = Object.entries({
      todo:"待处理",all: "全部任务",...(member?{member:"该资源任务"}:{}),
      pending: "待排",
      ...(sets.partial.length||this.tab==="partial"?{partial:"分配不足"}:{}),
      ...(sets.excess.length||this.tab==="excess"?{excess:"超额分配"}:{}),
      ...(sets.unknown.length||this.tab==="unknown"?{unknown:"工作量待核"}:{}),
      conflict: "冲突",
      ...(bill ? { link: "当前需求" } : {}),
    })
      .map(
        ([k, title]) =>
          '<button data-tab="' +
          k +
          '" aria-pressed="' +
          (this.tab === k) +
          '">' +
          title +
          " " +
          sets[k].length +
          "</button>",
      )
      .join("");
    const list=poolList(sets[this.tab],groups,this.search,this.inspected,!!c.taskSource,member,c);
    const options=[...groups.values()].map(g=>'<option value="'+h(g.id)+'" '+(this.scope===g.id?'selected':'')+'>'+h(g.name)+' · '+h(g.id)+'</option>').join('');
    const days = Array.from(
      { length: 21 },
      (_, i) => "<span>" + fmt(this.first + i * DAY) + "</span>",
    ).join("");
    function slot(start, end, lane, cls, text, id) {
      if (
        start == null ||
        end == null ||
        start >= end ||
        start >= bounds.until ||
        end <= bounds.first
      )
        return "";
      const x = Math.max(0, bounds.x(start)),
        right = Math.min(100, bounds.x(end));
      return `<button class="${cls}" ${id ? 'data-task="' + h(id) + '" draggable="'+(!byId.get(id)?.done)+'"' : "disabled"} style="top:${lane * 30 + 9}px;left:${x}%;width:${right - x}%" title="${h(text)} · ${fmt(start)} — ${fmt(end - 1)}">${h(text)}</button>`;
    }
    const info=this.info()||this.calendar;
    const participants=new Set(selected?.parts.map(t=>t.resource));
    const resources=member&&!current?[member]:[...groups.values()];
    if(!member&&participants.size>1)resources.sort((a,b)=>Number(participants.has(b.id))-Number(participants.has(a.id)));
    const lanes = resources
      .map((g) => {
        const preview = current && this.draft.resource === g.id &&
        (current.create||current.resource!==g.id||stamp(this.draft.start)!==current.start||endOf(this.draft.end)!==current.end);
        return `<div class="labelcell ${this.scope===g.id?"focus":""}"><button data-member="${h(g.id)}">${h(g.name)}</button><small>${h(g.id)} ${h(g.record[c.lineGroup]||"")} · 并行 ${g.capacity ?? "待定"}</small></div>
    <div class="lane" data-line="${h(g.id)}" style="min-height:${Math.max(62, (g.lanes + Number(!!preview)) * 30 + 16)+(c.lineDailyCapacity?30:0)}px">${strip(g,c,info,this.first,current,this.draft)}
    ${g.windows.map((w) => bar(bounds, w.start, w.end, "window", w.name)).join("")}
    ${g.tasks.map((t) => slot(t.start, t.end, t.lane, (t.conflicts.size||collisions.has(t.id) ? "bad " : "") + (t.done?"finished ":"")+(t === current||selected?.id===t.poolId ? "selected" : ""), label(t), t.id)).join("")}
    ${preview ? slot(stamp(this.draft.start), endOf(this.draft.end), g.lanes, "ghost", "试排 " + label(current)) : ""}</div>`;
      })
      .join("");
    const prev = host.main.querySelector(".list")?.scrollTop,
      grid = host.main.querySelector(".scroll"),
      top = grid?.scrollTop,
      left = grid?.scrollLeft;
    host.describe("资源排产甘特 · 试排不直接修改原计划", {
      resources: groups.size,
      backlog: sets.pending.length,
      underAllocated:sets.partial.length,overAllocated:sets.excess.length,unverified:sets.unknown.length,
      conflicts: sets.conflict.length,
      incomplete: this.incomplete,
      selected: current
        ? {
            bill: current.bill,
            product: current.product,
            object: current.row._object,
            targetWindow: current.project?.trial_window,
            deliveryGoal: current.project?.target,
            projectDecision: current.project?.decision,
            draft: this.draft,
            conflicts: this.issues().slice(0, 5),
            checks: JSON.stringify(this.results).slice(0, 1800),
          }
        : selected?{task:selected.id,title:selected.title,allocations:selected.parts.slice(0,10).map(t=>t.key)}:null,
    });
    host.show(`<style>${css}${poolCss}</style><section class="rs">
   <div class="tools"><select class="resources" name="scope" aria-label="选择资源"><option value="">全部资源 · ${groups.size}</option>${options}</select><button name="pool">${this.poolOpen?"收起":"展开"}任务池</button>${tabs}<small>${this.tab === "link" ? h(bill) + " " + h(product) : ""}</small>
   ${c.projectPage?'<button name="project">查看项目交期 →</button>':''}
   <button class="right" data-shift="-7">‹ 前一周</button><input name="day" aria-label="时间轴起点" type="date" value="${date(this.first)}"><button data-shift="7">后一周 ›</button></div>
   ${c.projectSource && this.tab === "link" && !linked.some((t) => t.project) ? '<div class="note">尚未取得当前需求的目标工期。请在上方「排产方案」点击「计算」，再选择任务。也可以直接填写试排日期。</div>' : ""}
   ${this.incomplete ? '<div class="alert">数据源缺失或截断，请先核实完整占用。</div>' : ""}
   ${c.ruleCalendar&&!this.calendar?'<div class="note warn">'+h(this.calendarState||"日历尚未核实，请检查有效安排、数据范围和函数")+'</div>':""}
   ${c.estimateWork&&this.calendar?'<small>计划分配量按每日投入 × 规则工作日估算，事件占用另看冲突。</small>':""}
   ${notices(collisions)}
   ${c.ruleCalendar&&this.original?.impact?.length?'<div class="note">'+review(this.original,groups,{}, "当前方案 · 按已有分配推算")+'</div>':""}
   ${selected?inspector(selected,c,groups,this.id,collisions):""}
   <div class="work ${this.poolOpen?"":"closed"}"><div class="box pool"><div class="head"><input style="width:100%" name="search" data-focus="search" placeholder="搜索范围、任务或资源" value="${h(this.search)}"></div><div class="list">${list || '<p class="muted">没有匹配任务</p>'}</div></div>
   <div class="box"><div class="scroll"><div class="sheet"><div class="labelcell corner">资源 · ${resources.length} 个资源</div><div class="scale">${days}</div>${lanes}</div></div>
   <div class="footer">${this.detail?'<div class="note">'+h(this.detail)+'</div>':''}<small>蓝色 已排　绿色 已完成　红色 冲突　斜纹 不可用时段　虚线 试排　·　保留全部任务占用${c.lineDailyCapacity?"　占用 / 容量　◆ 事件　点击数字看明细":""}${c.lineDailyCapacity&&c.resourceRuleTools?.length&&!info?.calendar?"　事件尚未核实":""}</small></div></div></div>
   ${current ? this.editor(current) : '<div class="note">点击资源名称查看其任务，点击任务条查看全部分配。选择「调整安排」或拖动未完成的任务条进入试排。</div>'}
   </section>`);
    host.main.querySelector(".list").scrollTop = prev || 0;
    const next = host.main.querySelector(".scroll");
    next.scrollTop = top || 0;
    next.scrollLeft = this.focusLine?0:(left||0);
    if(this.focusLine){
      const el=[...next.querySelectorAll("[data-line]")].find(x=>x.dataset.line===(current?this.draft.resource:selected?byId.get(this.id)?.resource:this.scope));
      if(selected&&participants.size>1&&!member)next.scrollTop=0;
      else if(el)next.scrollTop+=el.getBoundingClientRect().top-next.getBoundingClientRect().top-44;
      this.focusLine=false;
    }
  }
}
