import {ProgramView} from "./program.js";
import {taskGraph,span} from "./graph.js";
import {contractIssue} from "./contract.js";
import {DAY,WorkshopElement,html,str,field,list,stamp,endOf,dateLabel,geometry,axis,bar,mark,facts} from "./shared.js";

const standardBindings={
  taskKey:"id",parentTask:"parent",start:"start",end:"end",target:"target",
  status:"status",analysisDetail:"detail",followUpField:"followUp",
  readyValues:"齐套,已领料,试算齐套,按期就绪,试算就绪",
  riskValues:"缺料,下级缺料,开工缺料,试算缺料,待评估,未完成齐套校验,预计延期,待核实"
};

function resolveSettings(settings,source) {
  if(!settings.standardTree) return settings;
  const config={...settings};
  for(const [role,value] of Object.entries(standardBindings)) {
    if(!config[role]) config[role]=value;
  }
  const fields=new Set((source.fields??[]).map(field=>field.key));
  for(const row of source.rows) for(const key of Object.keys(row)) fields.add(key);
  for(const key of ["start","end"])if(!fields.has(config[key])&&!settings[key])config[key]="";
  if(!fields.has(config.followUpField) && !settings.followUpField) config.followUpField="";
  if(!config.taskName && fields.has("displayName"))config.taskName="displayName";
  if(!config.checkResults && fields.has("checks"))config.checkResults="checks";
  if(!config.decisionField && fields.has("decision"))config.decisionField="decision";
  return config;
}

function pendingTasks(tasks) {
  const byKey=new Map();
  for(const task of tasks.values()) {
    const item=task.follow;
    if(!item.key || !item.action || task.excluded) continue;
    const previous=byKey.get(item.key);
    if(!previous || task.analysis.need_by<previous.analysis.need_by) byKey.set(item.key,task);
  }
  return [...byKey.values()].sort((a,b)=>
    Number(b.follow.delay>0)-Number(a.follow.delay>0) ||
    (b.follow.count||0)-(a.follow.count||0) ||
    str(a.follow.date).localeCompare(str(b.follow.date)) ||
    (b.follow.delay??-Infinity)-(a.follow.delay??-Infinity) ||
    a.name.localeCompare(b.name));
}

function pendingTable(tasks,selected,t) {
  const headings=[t("事项","Item"),t("整单缺口","Total gap"),t("最早用料","First need"),t("供给余量","Supply slack"),t("建议推进","Next step")];
  return '<div class="pending"><table><thead><tr>'+headings.map(label=>'<th>'+label+'</th>').join("")+
    '</tr></thead><tbody>'+tasks.map(task=>{
      const item=task.follow;
      const slack=item.delay==null?t("待确认","Unknown"):(item.estimated?t("估 ","Est. "):"")+
        (-item.delay)+t(" 天"," d");
      return '<tr class="'+(item.key===selected?"picked":"")+'"><td><button data-data="select" value="'+html(task.id)+
        '" aria-current="'+(item.key===selected)+'">'+html(task.title)+'<small>'+html(item.key)+'</small></button></td>'+
        '<td><strong>'+html(item.quantity)+'</strong><small>'+html(item.count)+t(" 个产品"," products")+'</small></td>'+
        '<td>'+html(str(item.date).slice(5))+'</td><td class="'+(item.delay>0?"alert":"")+'">'+html(slack)+'</td>'+
        '<td>'+html(item.action)+'</td></tr>';
    }).join("")+'</tbody></table></div>';
}

function affectedTasks(task, tasks) {
  const affected=new Map();
  const stack=[...task.successors].reverse();
  while(stack.length && affected.size<40) {
    const id=stack.pop();
    if(id===task.id || affected.has(id) || !tasks.has(id)) continue;
    const affectedTask=tasks.get(id);
    affected.set(id,affectedTask);
    for(const after of affectedTask.successors) stack.push(after);
  }
  return [...affected.values()];
}

function evidenceText(analysis,t) {
  const e=analysis.evidence;
  if(!e) return null;
  return [
    e.purchase_order && t("采购单 ","PO ")+e.purchase_order,
    e.purchase_entry && t("采购行 ","PO line ")+e.purchase_entry,
    e.sales_order && t("占用订单 ","Reserved by ")+e.sales_order,
    e.simulated_arrival && t("模拟到货 ","Simulated arrival ")+e.original_arrival+" → "+e.simulated_arrival,
    e.ready_is_estimate && e.conditional_ready &&
      t("条件估算，供给日期待确认 ","Conditional estimate, supply date unconfirmed ")+e.conditional_ready,
    (!e.purchase_order && !e.sales_order) && t("未匹配到有效供给单据","No matching supply document"),
  ].filter(Boolean).join(" · ");
}

class ProgramSchedulingGantt extends ProgramView {
  get useSupply(){return this.settings.standardTree || (this.settings.analysisDetail&&!this.settings.scopeKey)}

  hiddenTasks=new Set();
  collapsed=new Set();
  expanded=new Set();
  filter=null;
  text="";
  page=0;
  selectedId="";
  constructor() {
    super();
    this.main.insertAdjacentHTML("beforebegin", `<style>
      .split.queue{grid-template-columns:minmax(0,1.85fr) minmax(210px,1fr)}
      @media(max-width:730px){.split.queue{grid-template-columns:1fr}}
      .pending{overflow:auto;border:1px solid var(--workshop-color-border,#9996);border-radius:6px}
      .pending table{border-collapse:collapse;width:100%;font-size:12px;text-align:left}
      .pending th,.pending td{padding:9px 6px;border-bottom:1px solid var(--workshop-color-border,#9996)}
      .pending th,.pending td:nth-child(3),.pending td:nth-child(4){white-space:nowrap}
      .pending th{font-weight:500;color:var(--workshop-color-text-muted,#737883)}
      .pending button{border:0;background:none;text-align:left;font-weight:600;padding:0}
      .pending small{display:block;font-weight:400;margin-top:3px}
      .pending td:first-child{min-width:110px}.pending td:last-child{min-width:105px}
      .evidence{padding-inline-start:17px;margin:8px 0}.evidence li{margin-bottom:6px}
      .name .label{display:flex;align-items:center;gap:5px;justify-content:space-between}
      .identity{min-width:0;flex:1}
      .identity strong,.identity small{white-space:normal;overflow-wrap:anywhere;line-height:1.4}
      .name .label{padding:6px}
      .name button[data-data="branch"]{padding-inline:4px}
      .state{display:inline-flex;align-items:center;flex:none;gap:3px;padding:2px 5px;border-radius:4px;
        color:var(--workshop-color-text-muted,#59677b);font-size:11px;font-weight:600;white-space:nowrap;
        background:color-mix(in srgb,currentColor 9%,transparent)}
      .state.ready{color:var(--workshop-color-success,#197552)}
      .state.blocked{color:var(--workshop-color-danger,#b22b31)}
      .panel{container-type:inline-size}
      @container (max-width:680px){
        .name .label{align-items:flex-start;flex-direction:column;gap:2px}
        .grid{grid-template-columns:minmax(140px,44%) minmax(0,1fr)}
        .name{padding-left:min(3px + var(--depth,0)*5px,22px)}
      }
      .axis time{white-space:nowrap}
      .legend{column-gap:12px;row-gap:3px}
      .legend span{display:inline-flex;align-items:center;gap:4px}
      .legend i{display:inline-block;width:14px;height:8px}
      .legend .milestone{width:6px;height:6px;transform:rotate(45deg);background:var(--workshop-color-warning,#b56a27)}
      .legend .target,.legend .need-by{height:10px;width:0}
      .legend .target{border-left:2px dashed var(--workshop-color-info,#3875c5)}
      .legend .need-by,.mark.need-by{border-left:2px solid var(--workshop-color-warning,#b56a27)}
      .bar.plan,.legend .plan{background:var(--workshop-color-primary,#3875c5);border-radius:3px}
      .bar.trial,.legend .trial{color:inherit;background:var(--workshop-color-surface-alt,#9992);border:1px dashed var(--workshop-color-text-muted,#737883);border-radius:3px}
      .bar.trial{line-height:15px}
      .track:has(.baseline){min-height:51px}
      .track .bar.baseline{top:28px;height:17px;font-size:10px}
      .track:has(.baseline) .bar.plan{top:5px}
      .bar.plan,.bar.trial,.bar.actual.solo{display:flex;gap:4px;align-items:center;font-size:11px}
      .bar-caption,.bar-status{position:relative;overflow:hidden;text-overflow:ellipsis}
      .bar-status{border-radius:2px;background:var(--workshop-color-surface,#fff);color:var(--workshop-color-text,#203247);padding:0 3px;line-height:13px;flex-shrink:0;max-width:100%}
      .progress-fill{position:absolute;bottom:0;left:0;height:3px;background:var(--workshop-color-success,#34845b)}
      .bar.actual,.legend .actual{background:var(--workshop-color-success,#34845b);border-radius:3px}
      .bar.actual{top:27px;height:5px;font-size:0}
      .bar.actual.solo{top:9px;height:17px}
      .mark.actual-point{top:27px;width:5px;height:5px;border:0;border-radius:50%;background:var(--workshop-color-success,#34845b)}
      .date-note{position:absolute;top:10px;right:6px;background:var(--workshop-color-surface,#fff);padding:0 3px}
      .shared-shortages{margin:8px 0;padding:6px;border:1px solid var(--workshop-color-border,#9996);border-radius:5px}
      .split.wide{grid-template-columns:minmax(0,1fr)}
      .overview{display:flex;align-items:center;gap:18px;flex-wrap:wrap;background:var(--workshop-color-surface-alt,#9991);padding:10px 12px;border-radius:6px}
      .overview b{font-size:15px}.overview .alert{font-weight:600}
      .close{float:right;padding:0 7px;font-size:18px}
      .detail{padding:12px;max-height:78vh;overflow:auto;position:sticky;top:0}
      .detail dl div{grid-template-columns:90px minmax(0,1fr);padding:7px 0}
      .detail h3{padding-right:22px}
      .detail button[data-data="ask"]{margin-bottom:10px;color:var(--workshop-color-primary,#3875c5)}
      .shared-shortages li{margin:5px 0}
      :host{--line:var(--workshop-color-border,#dce2eb);--ink:var(--workshop-color-primary,#5046da);--bg:var(--workshop-color-surface,#fff);--soft:var(--workshop-color-surface-alt,#f6f8fc);--tint:color-mix(in srgb,var(--ink) 7%,var(--bg))}
      main:has(.overview){height:calc(100vh - 3px);display:flex;flex-direction:column;gap:10px;min-width:0}
      .overview{background:var(--soft);border:1px solid var(--line);padding:12px 16px;gap:10px 22px;border-radius:10px}
      .overview>div{display:grid;gap:5px}.overview>div:first-child{flex:1;min-width:180px}
      .overview b{font-size:16px;overflow-wrap:anywhere}.overview small{font-size:12px}
      .overview .good{color:var(--workshop-color-success,#18825a)}
      .overview button{text-align:left;border:0;border-left:1px solid var(--line);border-radius:0;background:transparent;padding:0 0 0 18px;display:grid;gap:5px}
      .overview button:hover small{color:var(--ink)}
      .overview+.tools{gap:5px;border-bottom:1px solid var(--line);padding-bottom:8px}
      .overview+.tools button{border:0;font-weight:600;padding:8px 12px;background:var(--soft);border-radius:6px}
      .overview+.tools button[aria-pressed=true],.detail button[data-data="ask"]{background:var(--ink);color:white}
      .overview+.tools input{margin-left:auto;min-width:140px;width:23%;padding:7px}
      .overview+.tools label{font-size:12px}
      .overview~.split{min-height:0;flex:1;align-items:stretch}
      .overview~.split:not(.wide){grid-template-columns:minmax(0,1fr) clamp(305px,33%,390px)}
      .overview~.split .panel,.overview~.split .detail{min-height:0;overflow:auto;scrollbar-width:thin;max-height:none;position:static}
      .overview~.split .grid{overflow:visible;grid-template-columns:minmax(270px,36%) minmax(0,1fr)}
      .overview~.split .axis,.overview~.split .col{background:var(--soft);position:sticky;top:0;z-index:3}
      .overview~.split .col{font-weight:600;padding-left:14px}
      .overview~.split .name .label{flex-direction:row;align-items:center;padding:8px 6px}
      .overview~.split .identity small,.overview~.split .identity strong{white-space:nowrap}
      .overview~.split .name:not(:has([data-data="branch"])){padding-left:calc(22px + var(--depth)*9px)}
      .name:has([aria-current=true]),.name:hover,.name:hover+.track,.pending tr.picked{background:var(--tint)}
      .name:has([aria-current=true]){box-shadow:inset 3px 0 var(--ink)}
      .detail .verdict{padding:10px 12px;background:var(--soft);border-radius:6px;margin:8px 0;line-height:1.6}
      .verdict b{display:block;margin-bottom:4px}
      .detail details{margin:10px 0}.detail summary{cursor:pointer;font-weight:600;padding:6px 0}
      .detail h3{font-size:15px}.detail .shared-shortages ul{list-style:none;padding:0;margin:6px 0}
      .detail .shared-shortages li{display:flex;gap:8px;justify-content:space-between;align-items:center;font-size:12px}
      .detail .shared-shortages button{padding:2px 3px;border:0;color:var(--ink)}
      .detail .route button{font-size:12px;max-width:100%;overflow-wrap:anywhere}
      .overview~.split .pending table{font-size:13px}
      .overview~.split .pending td{padding:11px 7px}
      .overview~.split .pending th{background:var(--soft)}
      .overview~.split .panel{display:flex;flex-direction:column;overflow:hidden;border:1px solid var(--line);border-radius:9px;background:var(--bg)}
      .overview~.split .task-window{flex:1;min-height:0;overflow:auto;scrollbar-width:thin;overscroll-behavior:contain}
      .overview~.split .task-window>:is(.grid,.pending){border:0;border-radius:0}
      .overview~.split .task-window>p{padding-inline:14px}
      .overview~.split .panel>.tools{flex:none;min-height:34px;padding:4px 14px;border-top:1px solid var(--line);background:var(--soft);font-variant-numeric:tabular-nums}
      .overview~.split .panel>.tools small:first-child{margin-right:auto}
      .overview~.split .panel>.tools button{padding:3px 7px;font-size:12px}
      @media(max-width:850px){.overview~.split:not(.wide){display:flex;flex-direction:column-reverse;overflow:auto;justify-content:flex-end}.overview~.split:not(.wide) .detail{max-height:45%;flex:none}.overview~.split .grid{min-width:535px}.overview{gap:6px 10px}.overview button{padding-left:8px}}
      .checks{margin:8px 0;background:var(--soft);padding:10px 12px;border-radius:7px}
      .checks div{padding:6px 0;border-top:1px solid var(--line);margin-top:5px;font-size:12px}
      .checks small{display:block;line-height:1.5;margin-top:3px;font-size:12px}
      .identity .decision{color:var(--ink);font-size:12px;font-weight:500}
      .basis{font-size:12px;line-height:1.5}
    </style>`);

    this.main.addEventListener("change", event=>{
      if(event.target.matches("[data-rule]")){
        this.rule=event.target.value;this.page=0;this.detailsOpen=false;
        this.collapsed.clear();this.queue();return;
      }
      if(!event.target.matches("[data-label-mode]")) return;
      this.labelMode=event.target.value;
      this.queue();
    });
  }
  project() {
    if(this.graphSource!==this.source || this.graphConfig!==this.settings) {
      this.resolved=resolveSettings(this.settings,this.source);
      this.graph=taskGraph(this.source.rows,this.resolved);
      this.graphConfig=this.settings;
      this.graphSource=this.source;
    }
    return this.graph;
  }
  click(event) {
    if(!this.useSupply)return super.click(event);
    const button=event.target.closest("button");
    if(!button) return;
    const {data}=button.dataset;
    if(data==="filter" && button.value!=="path") {this.detailsOpen=false;this.rule="";this.filter=button.value;this.text="";this.page=0;this.reveal="";this.collapsed.clear();}
    if(data==="close")this.detailsOpen=false;
    if(data==="collapse"){this.rule="";this.collapsed.clear();this.expanded.clear();this.filter="all";this.reveal="";this.text="";this.page=0;this.detailsOpen=false;}
    if(data==="select") {
      this.detailsOpen=true;
      this.selectedId=button.value;
      if(button.dataset.reveal==="true") {
        this.reveal=button.value;
        this.rule="";this.filter="path";
        this.text="";
        this.collapsed.clear();
        this.page=0;
      }
      const task=this.project().tasks.get(button.value);
      this.selected(task?.row);
      const product=task && field(task.row,this.settings,"productCode");
      if(this.settings.productOutput && product!=null) this.dispatchEvent(new CustomEvent("workshop:set-variable",{
        detail:{variable:this.settings.productOutput,value:str(product)},bubbles:true,composed:true
      }));
    }
    if(data==="branch") {
      const active=button.getAttribute("aria-expanded")==="true";
      (active?this.collapsed:this.expanded).add(button.value);
      (active?this.expanded:this.collapsed).delete(button.value);
    }
    if(data==="hide") {
      if(this.hiddenTasks.has(this.selectedId)) this.hiddenTasks.delete(this.selectedId);
      else this.hiddenTasks.add(this.selectedId);
      this.reveal="";
      if(this.filter==="path") this.filter="risk";
    }
    if(data==="page") this.page+=Number(button.value);
    if(data==="resource" && this.settings.resourcePage){
      const task=this.project().tasks.get(this.selectedId);
      if(!task || task.parent)return;
      for(const [variable,value] of [[this.settings.scopeBill,task.analysis.bill],[this.settings.scopeProduct,task.analysis.product]]){
        if(variable&&value)this.dispatchEvent(new CustomEvent("workshop:set-variable",{detail:{variable,value},bubbles:true,composed:true}));
      }
      this.runtime.openPage(this.settings.resourcePage).catch(()=>{this.message="未能打开资源页，请检查页面 ID";this.queue()});
      return;
    }
    if(data==="ask") {
      const task=this.project().tasks.get(this.selectedId);
      if(task) {
        const a=task.analysis;
        const t=(zh,en)=>this.word(zh,en);
        const scope=[a.bill,a.product,a.material].filter(Boolean).join(" / ");
        const numbers=a.gap==null?"":t("所选任务净需求、已分配、缺口 ","Net demand, allocation and shortfall ")+
          [a.need,a.allocated,a.gap].join(" / ");
        const after=affectedTasks(task,this.project().tasks).slice(0,6).map(item=>item.name).join(" → ");
        const shortages=Array.isArray(a.shared_shortages)?a.shared_shortages:[];
        const totals=new Map();
        for(const item of shortages){
          const day=item.need_by||t("待确认","Unknown");
          totals.set(day,(totals.get(day)||0)+Number(item.gap));
        }
        const qty=value=>new Intl.NumberFormat(this.language,{maximumFractionDigits:3}).format(value);
        const question=[
          t("解释选中物料为什么缺、卡住的任务及最终交期。仅依据以下任务快照直接作答，无需另查单据。分清所选任务、分批和整单缺口。",
            "Explain the selected material shortage, affected tasks and delivery impact from this snapshot only. Distinguish the selected task, date groups and total."),
          t("当前任务 ","Task ")+task.name+" ("+(scope || task.id)+")",
          numbers,a.cause,a.impact,after,evidenceText(a,t),
          task.follow.action && t("核对推进建议，给出责任角色、所需数量和最迟可用日。","Check next steps and quantities. ")+task.follow.action,
          Array.isArray(task.follow.records)?task.follow.records.slice(0,8).join(" / "):"",
          a.need_by && t("评估用料日 ","Material check date ")+a.need_by,
          shortages.length ? t("整单此料缺口合计（含所选任务） ","Total shortage including selected task ")+
            qty([...totals.values()].reduce((sum,n)=>sum+n,0))+t("，按用料日分批 "," by need date ")+
            [...totals].sort(([a],[b])=>a.localeCompare(b)).slice(0,12).map(([day,n])=>day+" = "+qty(n)).join(" / "):"",
          shortages.length ?
            t("联合分配后此料缺口 ","Shared allocation shortage ")+(shortages.length>12?t("（仅列前12项）","(first 12 only)"):"")+
            shortages.slice(0,12).map(item=>item.product+" = "+item.gap+" ("+item.need_by+")").join(" · "):"",
          Array.isArray(a.bom_products) && a.bom_products.length ?
            t("同一预测单中使用此物料的产品（BOM 主料口径） ","Products using this material on this forecast (primary BOM) ")+
            a.bom_products.slice(0,12).join(", "):""
        ].filter(Boolean).join("\n");
        this.ask(question);
      }
    }
    this.queue();
  }
  render() {
    if(!this.useSupply)return super.render();
    const t=(zh,en)=>this.word(zh,en);
    const issue=contractIssue(this.settings,this.source?.fields);
    if(issue)return this.empty(false,issue);
    if(!this.settings.standardTree && !this.settings.taskName) return this.empty(false,t("请在右侧「数据」中先选择任务数据源，再选择「任务名称」。使用标准齐套模型时，选择「产品或物料名称」并开启「标准任务树」。","Bind the task name and the program task source."));
    if(!this.source?.rows?.length) return this.empty(true,this.settings.scopeBill?t("暂无可显示的任务。请查看下方计算状态，若已完成仍无结果，请核对预测单及模型输入。","No tasks yet. Check calculation status below.") : t("当前范围没有任务。","No tasks in the current scope."));
    if(this.settings.standardTree){
      const c=resolveSettings(this.settings,this.source);
      const keys=new Set((this.source.fields||[]).map(f=>f.key));
      for(const key of Object.keys(this.source.rows[0]))keys.add(key);
      const absent=[[c.taskName,"任务名称"],[c.taskKey,"任务编号"],[c.parentTask,"上级编号"],[c.status,"状态"],[c.target,"目标交付"]].filter(([key])=>!key||!keys.has(key));
      if(absent.length)return this.empty(false,t("标准任务树 · 请检查模型输出或字段映射："+absent.map(x=>x[1]).join("、"),"Check standard task model outputs or override mappings."));
    }
    const graph=this.project();
    const product=this.binding[this.settings.scopeProduct];
    const bill=this.binding[this.settings.scopeBill];
    const scope=JSON.stringify([bill,product]);
    if(this.scope!==scope){
      this.rule="";this.scope=scope;this.autoExpanded=false;
      this.text="";this.page=0;this.filter=this.settings.scopeBill?"all":null;
      this.selectedId="";this.reveal="";this.collapsed.clear();this.expanded.clear();
      this.detailsOpen=false;
    }
    const {duplicates,cycle}=graph;
    const order=graph.order.filter(({task})=>(!product||task.analysis.product===product)&&(!bill||task.analysis.bill===bill));
    if(!order.length && graph.order.length && (product||bill) && !graph.order.some(({task})=>task.analysis.bill&&task.analysis.product))return this.empty(false,"模型已有任务，但明细中未读到预测单或产品。请检查交期影响的类型和函数返回值。");
    if(!order.length)return this.empty(true,bill&&!graph.order.some(({task})=>task.analysis.bill===bill)?
      t("当前预测单的齐套结果尚未更新。若下方显示「待重算」，请点「计算」。","Results pending. If stale, click Compute below."):
      t("该预测单没有此产品的任务，请重新选择产品批次。","No tasks for this batch."));
    const tasks=new Map(order.map(({task})=>[task.id,task]));
    if(this.settings.scopeBill && this.binding[this.settings.selection] && !tasks.has(this.binding[this.settings.selection])){
      this.dispatchEvent(new CustomEvent("workshop:set-variable",{detail:{variable:this.settings.selection,value:null},bubbles:true,composed:true}));
    }
    if(product && !this.autoExpanded){
      for(const item of order)if(!item.depth)this.expanded.add(item.task.id);
      this.autoExpanded=true;
    }
    const c=this.resolved;
    const riskSet=new Set(list(c.riskValues));
    const readySet=new Set(list(c.readyValues));
    const hasAlert=task=>task.checks.some(rule=>rule.severity!=="pass");
    const atRisk=task=>!task.excluded && (riskSet.has(task.status)||hasAlert(task));
    const risks=[...tasks.values()].filter(atRisk);
    const rootTasks=order.filter(item=>item.depth===0).map(item=>item.task);
    const countRisks=(c.keepRootTasks||c.scopeBill) ? rootTasks.filter(atRisk).length : risks.length;
    const pending=c.followUpField?pendingTasks(tasks):[];
    const defaultMode=c.openFollowUp && pending.length?"pending":"risk";
    let mode=this.filter??defaultMode;
    if(mode==="pending" && !c.followUpField) mode="risk";
    if(mode==="risk" && !(c.status && riskSet.size)) mode="all";
    const inQueue=mode==="pending";
    const search=this.text.trim().toLowerCase();
    const matches=pending.filter(task=>!search || [task.name,task.follow.key,task.follow.action,
      ...(Array.isArray(task.analysis.shared_shortages)?task.analysis.shared_shortages:[]).map(item=>item.product)].join(" ").toLowerCase().includes(search));
    const ruleCounts=new Map();
    for(const task of tasks.values())if(!task.excluded){
      for(const name of new Set(task.checks.filter(r=>r.severity!=="pass").map(r=>r.name||t("结果缺失","Missing results")))){
        ruleCounts.set(name,(ruleCounts.get(name)||0)+1);
      }
    }
    if(!ruleCounts.has(this.rule))this.rule="";
    const ruleControl=ruleCounts.size && ["risk","all"].includes(mode)?
      '<select aria-label="'+t("按异常规则筛选","Filter by finding")+'" data-rule data-focus="rule"><option value="">'+t("全部检查项","All checks")+'</option>'+
      [...ruleCounts].map(([name,count])=>'<option value="'+html(name)+'" '+(name===this.rule?"selected":"")+'>'+html(name)+' · '+count+'</option>').join("")+'</select>':"";
    const included=new Set();
    const hidden=task=>this.hiddenTasks.has(task.id);
    const direct=task=>mode==="path"?task.id===this.reveal:(mode==="hidden" ? hidden(task):!hidden(task) &&
      (mode==="all" || (mode==="excluded" ? task.excluded : atRisk(task))) &&
      (!this.rule || (!task.excluded && task.checks.some(r=>r.severity!=="pass" && (r.name||t("结果缺失","Missing results"))===this.rule))) &&
      (!search || (task.name+" "+task.id).toLowerCase().includes(search)));
    for(const task of tasks.values()) {
      if(!direct(task)) continue;
      for(let cursor=task;cursor && !included.has(cursor.id);cursor=tasks.get(cursor.parent)) included.add(cursor.id);
    }
    if(!search && c.keepRootTasks && (mode==="risk" || mode==="all"))
      for(const root of rootTasks) if(!hidden(root)) included.add(root.id);
    const parentsOfVisible=new Set([...included].map(id=>tasks.get(id)?.parent).filter(Boolean));
    const openByDefault=mode!=="all" || Boolean(this.rule || search || this.reveal);
    const shown=[];
    const hiddenAncestors=new Set();
    const expand=task=>!this.collapsed.has(task.id) && (openByDefault || this.expanded.has(task.id));
    for(const {task,depth} of order) {
      if(hiddenAncestors.has(task.parent)) {hiddenAncestors.add(task.id);continue;}
      if(!included.has(task.id)) continue;
      shown.push({task,depth});
      if(!expand(task)) hiddenAncestors.add(task.id);
    }
    const external=this.binding[c.selection];
    if(external!==this.lastExternal) {
      this.lastExternal=external;
      const externalTask=external==null ? null : [...tasks.values()].find(task=>task.row._object?.id===external);
      if(externalTask) this.selectedId=externalTask.id;
    }
    if(mode==="path" && !tasks.has(this.reveal)) {
      this.filter=null;
      this.reveal="";
      return this.queue();
    }

    const known=riskSet.size && Boolean(c.status);
    const perPage=Math.min(150,Math.max(10,Math.round(Number(c.rowsPerPage)||60)));
    const total=inQueue?matches.length:shown.length;
    this.page=Math.min(Math.max(this.page,0),Math.max(0,Math.ceil(total/perPage)-1));
    const currentItems=matches.slice(this.page*perPage,(this.page+1)*perPage);
    const visibleSelection=shown.find(item=>item.task.id===this.selectedId)?.task;
    const picked=inQueue?(currentItems.find(task=>task.id===this.selectedId)??currentItems[0]):
      visibleSelection ?? (c.scopeBill?null:shown.find(item=>item.task.analysis.gap!=null)?.task ?? shown[0]?.task);
    this.selectedId=picked?.id ?? "";
    const showReady=task=>task.analysis.stock_qty>0 && !task.analysis.inbound_qty && !task.analysis.make_qty && !task.analysis.gap?null:task.ready;
    const dates=order.flatMap(({task})=>[task.plan,task.trial,task.actual]
      .flatMap(period=>[period.start,period.end]).concat(task.target,showReady(task),stamp(task.analysis.need_by),stamp(task.analysis.estimated_delivery)));
    const hasTimeline=dates.some(date=>date!==null);
    const bounds=geometry(dates);
    const dayWidth=100*DAY/(bounds.until-bounds.first);
    const hasTrial=order.some(({task})=>task.trial.start!==null && task.trial.end!==null);
    const hasActualDates=order.some(({task})=>task.actual.start!==null || task.actual.end!==null);
    const hasProgress=order.some(({task})=>task.progress!==null);
    const planLabel=t("计划工期","Planned window");
    const trialLabel=t("目标倒排工期","Backward-planned window");
    const progressLabel=t("实际完成率","Actual completion");
    const actualLabel=t("实际执行时段","Actual execution window");
    const noProgress=t("暂无执行数据","No execution data");
    const percentFormat=new Intl.NumberFormat(this.language,{maximumFractionDigits:2});
    const percentLabel=task=>percentFormat.format(task.progress)+"%";
    const completionStatus=task=>{
      if(task.progress===100 || (task.progress===null && task.actual.end!==null &&
          (task.actual.start===null || task.actual.start<=task.actual.end))) return t("已完成","Completed");
      return task.progress===null?"":t("完成 ","Complete ")+percentLabel(task);
    };
    const linkButton=(id,edge="")=>{
      const task=tasks.get(id);
      return task?'<button type="button" data-data="select" data-reveal="true" data-focus="'+html(edge+id)+'" value="'+html(id)+'">'+html(edge==='shared'?task.analysis.product||task.name:task.name)+'</button>':
        '<small>'+html(id)+' · '+t("当前数据未包含","Outside current data")+'</small>';
    };
    const a=picked?.analysis ?? {};
    const affected=picked ? affectedTasks(picked,tasks) : [];
    const shared=Array.isArray(a.shared_shortages)?a.shared_shortages:[];
    const gaps=Array.isArray(a.data_gaps)?a.data_gaps:[];
    const shortTotal=shared.reduce((total,item)=>total+Number(item.gap),0);
    const sharedStatus=shared.length?'<section class="shared-shortages"><strong>'+
      t("此料联合分配后仍缺","Short after joint allocation")+' '+html(new Intl.NumberFormat(this.language,{maximumFractionDigits:3}).format(shortTotal))+
      ' · '+html(shared.length)+' '+t("个产品","products")+'</strong><ul>'+
      shared.map(item=>'<li>'+(tasks.has(item.task)?linkButton(item.task,"shared"):html(item.product))+"<span>"+html(str(item.need_by).slice(5)+" · "+t("缺 ","Short ")+item.gap)+"</span>"+'</li>').join("")+
      '</ul></section>':"";
    const follow=picked?.follow??{};
    const nextStep=follow.action?'<div class="banner"><strong>'+html(follow.action)+'</strong></div>'+
      '<ul class="evidence">'+(Array.isArray(follow.records)?follow.records:[]).map(record=>'<li>'+html(record)+'</li>').join("")+'</ul>'+
      (inQueue?'<button data-data="select" data-reveal="true" value="'+html(picked.id)+'">'+(product?t("定位本产品受阻任务","Locate task"):t("定位首批受阻任务","Locate first affected task"))+'</button>':""):"";
    const depStatuses=picked?facts([
      [t("当前产品","Current product"),a.product],
      [t("预测单","Forecast"),a.bill],
      [t("物料编码","Material code"),a.material],
      [t("齐套 / 交期状态","Readiness / delivery status"),picked.status],
      [t("排产资源","Assigned resource"),a.booking?.resource],
      [t("计划依据","Booking basis"),a.booking?.origin],
      [t("完工偏差","Finish variance"),a.finish_delta!=null?(a.finish_delta>0?"+":"")+a.finish_delta+t(" 天"," days"):null],
      [t("预计交付","Estimated delivery"),a.estimated_delivery],
      [t("交付下界","Earliest possible delivery"),!a.estimated_delivery?a.delivery_floor:null],
      [t("计划开始","Planned start"),picked.plan.start===null?null:dateLabel(picked.plan.start)],
      [t("计划完成","Planned finish"),picked.plan.end===null?null:dateLabel(picked.plan.end)],
      [t("所属产品计划开工","Parent product planned start"),picked.parent?a.planned_start:null],
      [t("倒推开始","Backward-planned start"),picked.trial.start===null?null:dateLabel(picked.trial.start)],
      [t("倒推完成","Backward-planned finish"),picked.trial.end===null?null:dateLabel(picked.trial.end)],
      [t("实际开始","Actual start"),picked.actual.start===null?null:dateLabel(picked.actual.start)],
      [t("实际完成","Actual finish"),picked.actual.end===null?null:dateLabel(picked.actual.end)],
      [progressLabel,picked.progress===null?(picked.parent?null:noProgress):percentLabel(picked)],
      [t("下级齐套截止","Inputs required"),a.child_need],
      [t("预计子件齐套","Inputs ready"),a.child_need?(a.kit_date||t("待确认","Unknown")):null],
      [t("工期依据","Duration source"),a.lead_basis],
      [t("评估用料日","Material check date"),a.need_by],
      [t("评估口径","Basis of check"),a.assessment],
      [t("就绪依据","Readiness basis"),a.readiness_basis],
      [t("倒推假设","Backward planning assumptions"),a.assumptions?
        t("生产 ","Production ")+a.assumptions.production_days+t(" 个自然日 · 交付缓冲 "," calendar days · Delivery buffer ")+a.assumptions.buffer_days+t(" 天"," days"):null],
      [t("交付目标","Delivery target"),a.target || dateLabel(picked.target)],
      [t("预计可用","Expected availability"),picked.ready!=null?dateLabel(picked.ready):null],
      [t("当前产品净需求","Product requirement"),a.need],
      [t("已分配供给","Allocated supply"),a.allocated],
      [t("当前产品缺口","Product shortfall"),a.gap],
      [t("缺料原因","Shortage cause"),a.cause || field(picked.row,c,"reason")],
      [t("供给依据","Supply evidence"),evidenceText(a,t) || field(picked.row,c,"evidence")],
      [t("同单使用此料的产品","Products using this material"),Array.isArray(a.bom_products) && a.bom_products.length ?
        a.bom_products.join(" · "):null],
      [t("交期影响","Delivery impact"),a.impact || field(picked.row,c,"impact")],
      [t("供给或计划缺口","Missing inputs"),gaps.length?gaps.join("。"):null],
      [t("评估业务日","Evaluation date"),a.as_of],
      [t("数量口径","Quantity scope"),a.same_material_positions>1?t("同料多路径，共用本产品汇总缺口","Shared shortage for this material across paths"):null],
      [t("排除依据","Exclusion evidence"),picked.excluded ? field(picked.row,c,"exclusionReason") ?? t("未提供","Unavailable") : null]
    ]):"";
    const verdict=c.scopeBill&&picked?'<div class="verdict"><b class="'+(atRisk(picked)?'alert':'')+'">'+html([a.product,a.need_by,a.gap!=null?t("缺 ","Short ")+a.gap:picked.status].filter(Boolean).join(" · "))+'</b>'+
      html(a.impact||a.readiness_basis||a.cause||"")+'</div>':"";
    const severity={block:t("阻塞","Blocked"),warn:t("提醒","Warning"),unknown:t("待核实","Unverified"),pass:t("通过","Pass")};
    const supply=picked && a.attribute?'<div class="verdict"><b>'+html([a.attribute,a.need_by && (a.need_by.slice(5)+(picked.parent?" 父件需用":" 总装开工"))].filter(Boolean).join(" · "))+'</b>'+
      '<div>'+html(a.need?"需求 "+a.need+" · 库存 "+(a.stock_qty??"—")+" · 按期在途 "+(a.inbound_qty??"—")+(a.make_qty?" · 需生产 "+a.make_qty:""):"无需新增需求")+'</div>'+
      (a.child_need?'<div>'+html(a.lead_basis+" "+a.assumptions?.production_days+" 天 · "+a.child_need+" 需齐套")+'</div>':"")+
      (a.po_lines?.length?'<div>'+html("PO "+a.po_lines.join(" / "))+'</div>':"")+'</div>':"";
    const report=picked?.checks.length?'<section class="checks"><strong>'+t("规则检查","Checks")+'</strong>'+
      picked.checks.map(r=>'<div><b class="'+(r.severity==="pass"?"good":r.severity==="block"?"alert":"muted")+'">'+
      severity[r.severity]+'</b> '+html(r.name||t("结果缺失","Missing results"))+'<small>'+html(r.text||t("检查结果缺失或格式错误","Missing or invalid result"))+'</small></div>').join("")+'</section>':"";
    const impact=picked && (this.detailsOpen||inQueue||!c.scopeBill)?'<aside class="detail" part="detail">'+
      (!inQueue && c.scopeBill?'<button class="close" data-data="close" aria-label="'+t("收起详情","Close details")+'">×</button>':"")+
      '<h3>'+html(picked.name)+'</h3>'+(c.resourcePage&&!picked.parent&&a.product?'<button data-data="resource">'+t("去资源试排 →","Try resource schedule →")+'</button>':"")+supply+(report?(a.material&&atRisk(picked)?verdict:"")+report:verdict)+'<button data-data="ask" data-focus="ask">'+t("让助手解释","Ask assistant")+'</button>'+nextStep+sharedStatus+
      (c.scopeBill?'<details><summary>'+t("用料、供给与试算依据","Calculation details")+'</summary>'+depStatuses+'</details>':depStatuses)+
      (picked.predecessors.length?'<div class="route">'+t("前置任务","Predecessors")+picked.predecessors.map(id=>linkButton(id,"before")).join("")+'</div>':"")+
      (affected.length?'<div class="route">'+t("受阻任务","Affected tasks")+affected.map(item=>linkButton(item.id,"after")).join("")+'</div>':"")+
      '<div class="tools">'+(inQueue?"":'<button type="button" data-data="hide" data-focus="hide">'+
      (hidden(picked)?t("恢复显示","Show again"):t("隐藏此任务","Hide task"))+'</button>')+
      '</div></aside>':"";
    const labelMode=this.labelMode??(c.codeFirst?"codeFirst":"nameFirst");
    const choices=[
      ["nameFirst",t("名称 + 编码","Name + code")],["codeFirst",t("编码 + 名称","Code + name")],
      ["name",t("仅名称","Name only")],["code",t("仅编码","Code only")]
    ];
    const displayControl=!inQueue && order.some(({task})=>task.code)?'<label>'+t("任务显示 ","Task labels ")+
      '<select data-label-mode data-focus="labelMode">'+choices.map(([value,label])=>
        '<option value="'+value+'" '+(value===labelMode?"selected":"")+'>'+label+'</option>').join("")+'</select></label>':"";
    const grid=shown.slice(this.page*perPage,(this.page+1)*perPage).map(({task,depth})=>{
      const isPicked=(!c.scopeBill||this.detailsOpen)&&picked?.id===task.id;
      const related=picked?.predecessors.includes(task.id) || picked?.successors.includes(task.id);
      const taskDate=stamp(task.analysis.need_by);
      const projected=stamp(task.analysis.estimated_delivery);
      const showNeed=taskDate!==null && (task.analysis.assumptions || task.analysis.gap!=null || task.analysis.inbound_qty>0);
      const issueCaption=task.analysis.gap!=null?t("缺 ","Short ")+task.analysis.gap:
        depth && task.analysis.make_qty?t("需生产 ","Make ")+task.analysis.make_qty+" · "+task.analysis.assumptions?.production_days+t(" 天"," d"):
        task.analysis.inbound_qty?t("在途 ","Incoming ")+task.analysis.inbound_qty:task.analysis.stock_qty?t("库存 ","Stock ")+task.analysis.stock_qty:"";
      const execution=completionStatus(task);
      const readiness=!task.excluded && readySet.has(task.status)?task.status:"";
      const barStatus=[execution,readiness].filter(Boolean).join(" · ");
      const scheduled=span(bounds,task.plan,"plan",planLabel,barStatus,task.progress) ||
        span(bounds,task.trial,"trial",trialLabel,barStatus,task.progress);
      const expandControl=task.children.length && parentsOfVisible.has(task.id)
        ? '<button type="button" aria-label="'+t("展开或收起子任务","Expand or collapse subtasks")+'" data-data="branch" data-focus="branch'+html(task.id)+'" value="'+html(task.id)+'" aria-expanded="'+expand(task)+'">'+(expand(task)?"▾":"▸")+'</button>'
        : "";
      const codeFirst=task.code && (labelMode==="codeFirst" || labelMode==="code");
      const primary=codeFirst?task.code:task.title;
      const secondary=labelMode==="codeFirst"?task.title:labelMode==="nameFirst"?task.code:"";
      const subtitle=[issueCaption,secondary!==primary?secondary:"",
        depth===0 && !task.decision && task.analysis.assumptions && taskDate!==null?t("倒推用料 ","Backward need ")+dateLabel(taskDate).slice(5):"",
        task.progress!==null?progressLabel+" "+percentLabel(task):"",hidden(task)?t("已隐藏","Hidden"):""
      ].filter(Boolean).join(" · ");
      const state=task.excluded?t("已排除","Excluded"):task.status||t("待核实","Unverified");
      const tone=atRisk(task)?"blocked":readiness?"ready":"";
      const badge='<span class="state '+tone+'">'+(tone==="blocked"?"! ":tone==="ready"?"✓ ":"")+html(state)+'</span>';
      return '<div class="name '+(isPicked||related?"picked":"")+'" style="--depth:'+Math.min(depth,6)+'">'+expandControl+
        '<button class="label" type="button" data-data="select" data-focus="task'+html(task.id)+'" value="'+html(task.id)+
        '" aria-current="'+isPicked+'" title="'+html(task.name+" · "+state)+'"><span class="identity"><strong part="task-label">'+
        html(primary)+'</strong>'+(task.decision?'<small class="decision">'+html(task.decision)+(task.analysis.booking?" · "+html(task.analysis.booking.resource):"")+' · '+html(str(task.analysis.need_by).slice(5))+' '+(task.analysis.need_by?t("用料","need"):"")+'</small>':"")+'<small>' +html(subtitle)+'</small></span>'+badge+'</button></div>'+
        (hasTimeline?'<div class="track '+(isPicked||related?"picked":"")+'">'+
        scheduled+(task.analysis.booking?span(bounds,task.trial,"trial baseline",trialLabel):"")+
        (span(bounds,task.actual,scheduled?"actual":"actual solo",actualLabel,scheduled?"":barStatus) ||
          mark(bounds,task.actual.start,"actual-point",t("实际开始 ","Actual start ")+dateLabel(task.actual.start))+
          mark(bounds,task.actual.end,"actual-point",t("实际完成 ","Actual finish ")+dateLabel(task.actual.end)))+
        mark(bounds,task.target,"target",t("目标日期 ","Target ")+dateLabel(task.target))+
        (showNeed?mark(bounds,taskDate,"need-by",t("评估用料 ","Material check ")+dateLabel(taskDate)):"")+
        mark(bounds,showReady(task),"available",t("预计可用 ","Expected availability ")+dateLabel(task.ready))+
        (depth===0?mark(bounds,projected,"available",t("试算最早交付 ","Earliest simulated delivery ")+dateLabel(projected)):"")+
        (task.analysis.gap!=null && task.ready===null?'<small class="date-note">'+t("可领用日待确认","Availability pending")+'</small>':"")+'</div>':"");
    }).join("");
    const missing=c.standardTree?[c.taskName,c.taskKey,c.parentTask,c.status,c.start,c.end,c.target,c.analysisDetail,c.followUpField]
      .filter(key=>key && !this.source.fields?.some(field=>field.key===key) && !this.source.rows.some(row=>Object.hasOwn(row,key))):[];
    const conflict=[...riskSet].filter(value=>readySet.has(value));
    const checkState=this.source.rows[0]?._ruleState;
    const toolNotice=!c.programRuleTools?.length || checkState==="done"?"":checkState==="pending"?
      t("独立规则检查中，当前仅显示模型结果","Checking additional rules"):
      t("独立规则未校验，请核实 Workshop 运行版本及函数配置","Additional rules unavailable");
    const warning=[toolNotice,missing.length?t("标准任务树缺少字段，请检查绑定 ","Check missing task fields ")+missing.join(", "):"",
      conflict.length?t("就绪和风险配置重复，请核对 ","Conflicting readiness and risk values ")+conflict.join(", "):"",
      this.source.truncated?t("数据源已截断。请先缩小预测单或产品范围。","Source rows are truncated. Narrow the forecast or product scope."):
      "",duplicates.size?t("存在重复任务标识，已保留首条记录。","Duplicate task identifiers. The first record is shown."):"",
      cycle?t("任务层级存在环，请核对上级任务。","Task hierarchy contains a cycle. Check parent task identifiers."):"",
      !known && c.status?t("请填写需要处理的风险状态。","Configure the risk values to highlight."):"",this.message].filter(Boolean);
    const visibleHidden=[...tasks.values()].filter(hidden).length;
    this.describe(t("项目排程甘特，展示任务、时间目标和依赖。","Program Scheduling Gantt with tasks, targets and dependencies."),{
      rows:tasks.size,risks:known?risks.length:null,hidden:visibleHidden,truncated:this.source.truncated,
      selected:picked?{checks:picked.checks.slice(0,8),decision:picked.decision,object:picked.row._object,label:picked.name,status:picked.status,readinessBasis:a.readiness_basis,
        nextStep:follow.action,records:Array.isArray(follow.records)?follow.records.slice(0,8):[],forecast:a.bill,product:a.product,material:a.material,target:a.target||dateLabel(picked.target),
        makeQty:a.make_qty,stockQty:a.stock_qty,inboundQty:a.inbound_qty,childNeed:a.child_need,kitDate:a.kit_date,poLines:a.po_lines,demand:a.need,allocated:a.allocated,gap:a.gap,evaluationDate:a.as_of,needBy:a.need_by,
        booking:a.booking,finishDelta:a.finish_delta,deliveryFloor:a.delivery_floor,estimatedDelivery:a.estimated_delivery,plannedStart:dateLabel(picked.plan.start),plannedFinish:dateLabel(picked.plan.end),
        trialWindow:a.trial_window,actualStart:dateLabel(picked.actual.start),actualFinish:dateLabel(picked.actual.end),actualCompletionPercent:picked.progress,
        assessment:a.assessment,assumptions:a.assumptions,dataGaps:gaps.slice(0,6),
        jointlyShort:shared.slice(0,15).map(({product,need_by,assessment,gap})=>({product,need_by,assessment,gap})),
        impact:str(a.impact || field(picked.row,c,"impact")).slice(0,400),cause:str(a.cause || field(picked.row,c,"reason")).slice(0,400),
        evidence:str(evidenceText(a,t) || field(picked.row,c,"evidence")).slice(0,400),
        bomProducts:Array.isArray(a.bom_products)?a.bom_products.slice(0,15):[],
        path:Array.isArray(a.path)?a.path.slice(0,12).map(item=>str(item.material).slice(0,100)):[],
        predecessors:picked.predecessors.slice(0,12),affected:affected.slice(0,12).map(item=>({task:item.name.slice(0,100),id:item.id.slice(0,160)}))}:null
    });
    const modes=c.scopeBill?[["all",t("全部任务","All tasks")],["risk",t("交期风险","Delivery risk")+" "+countRisks],["pending",t("待推进物料","Follow up")+" "+pending.length],...(mode==="path"?[["path",t("受阻路径","Affected path")]]:[]),...(visibleHidden||mode==="hidden"?[["hidden",t("已隐藏","Hidden")+" "+visibleHidden]]:[]),...(c.excluded?[["excluded",t("已排除","Excluded")]]:[])]:[...(mode==="path"?[["path",t("受阻路径","Affected path")]]:[]),...(c.followUpField?[["pending",t("待推进","Follow up")+" "+pending.length]]:[]),...(known?[["risk",t("交期风险","Delivery risk")+" "+countRisks+(c.keepRootTasks?t(" 个产品"," products"):"")]]:[]),
      ["all",t("全部任务","All tasks")],["hidden",t("已隐藏","Hidden")+" "+visibleHidden],
      ...(c.excluded?[["excluded",t("业务已排除","Excluded by rule")]]:[])];
    const legend=hasTimeline?'<small class="tools legend">'+[
      ...(order.some(({task})=>task.plan.start!==null)?[["plan",planLabel]]:[]),...(hasTrial?[["trial",trialLabel]]:[]),...(hasActualDates?[["actual",actualLabel]]:[]),
      ...(hasProgress?[["actual",t("条内填充 · 实际完成率","Fill · actual completion")]]:[]),
      ["need-by",t("评估用料日","Material check date")],["target",t("交付目标","Delivery target")],
      ["milestone",t("预计日期","Estimated date")],
    ].map(([type,label])=>'<span><i class="'+type+'" aria-hidden="true"></i>'+html(label)+'</span>').join("")+
      (!hasActualDates && !hasProgress?'<span>'+t("实际进度暂无数据","Actual progress unavailable")+'</span>':"")+'</small>':"";
    const table=inQueue?pendingTable(currentItems,follow.key,t):"";
    const targets=[...new Set(rootTasks.map(task=>task.analysis.target).filter(Boolean))].sort();
    const due=targets.length?[...new Set([targets[0],targets.at(-1)])].join(" ~ "):t("未提供","Unknown");
    const overview=c.scopeBill?'<div class="overview"><div><b>'+html(product||bill)+'</b><small>'+html(product?bill+" · ":"")+rootTasks.length+t(" 条需求 · "," demands · ")+tasks.size+t(" 项任务"," tasks")+'</small></div>'+
      '<div><small>'+t("目标交付","Due")+'</small><b>'+html(due)+'</b></div>'+
      '<div><small>'+t("已齐套","Ready")+'</small><b class="good">'+rootTasks.filter(task=>readySet.has(task.status)&&!atRisk(task)).length+' / '+rootTasks.length+'</b></div>'+
      '<button data-data="filter" value="risk"><small>'+t("交期风险","At risk")+'</small><b class="'+(countRisks?"alert":"")+'">'+countRisks+t(" 项","")+'</b></button>'+
      '<button data-data="filter" value="pending"><small>'+t("待推进物料","Follow up")+'</small><b>'+pending.length+t(" 种","")+'</b></button></div>':"";
    const pageRange=total>perPage?(this.page*perPage+1)+"–"+Math.min(total,(this.page+1)*perPage)+" / ":"";
    const summary=inQueue?t("当前列表 ","Listed ")+pageRange+total+t(" 种"," items"):t("当前列表 ","Listed ")+pageRange+total+t(" 项"," tasks");
    const scopeTotal=inQueue?t("待推进 ","Follow up ")+pending.length+t(" 种物料"," materials"):t("共 ","Total ")+tasks.size+t(" 项任务"," tasks");
    const scrollKey=JSON.stringify([scope,mode,search,this.rule,this.page]);
    const offset=scrollKey===this.scrollKey?this.main.querySelector(".task-window")?.scrollTop:0;
    this.scrollKey=scrollKey;
    const detailTop=this.prevPicked===picked?.id?this.main.querySelector(".detail")?.scrollTop:0;
    this.prevPicked=picked?.id;
    this.show(overview+'<div class="tools">'+modes.map(([id,label])=>'<button type="button" data-data="filter" data-focus="filter'+id+'" value="'+id+'" aria-pressed="'+(mode===id)+'">'+html(label)+'</button>').join("")+
      (c.scopeBill&&mode==="all"&&shown.length>rootTasks.length?'<button data-data="collapse">'+t("收起全部","Collapse all")+'</button>':"")+
      ruleControl+'<input data-search data-focus="search" aria-label="'+t("搜索任务","Search tasks")+'" placeholder="'+(inQueue?t("搜索物料、产品或建议","Find item, product or action"):t("搜索任务名称或编码","Find task by name or ID"))+'" value="'+html(this.text)+'">'+displayControl+'</div>'+
      (c.planningNote?'<small class="basis">'+html(c.planningNote)+'</small>':"")+
      warning.map(note=>'<div class="banner" role="status">'+html(note)+'</div>').join("")+
      (inQueue?'<small>'+t("整单归集 · 余量按用料日减可用日计算，负数表示供给偏晚，未确认日期不计余量。","Whole order · Negative slack means late supply. Est. is conditional.")+'</small>':legend)+
      '<div class="split '+(!impact?"wide":inQueue?"queue":"")+'"><section class="panel"><div class="task-window">'+(inQueue?table:'<div class="grid" style="'+(hasTimeline?"--day-width:"+dayWidth+"%":"grid-template-columns:minmax(0,1fr)")+'"><div class="col">'+t("任务 / 子任务","Task / subtask")+'</div>'+(hasTimeline?axis(bounds):"")+grid+'</div>')+
      (!total?'<p class="muted">'+(!search&&mode==="risk"?t("未发现交期风险。","No risks found."):!search&&inQueue?t("没有待推进物料。","No open items."):t("当前筛选无匹配任务。","No matching tasks."))+'</p>':"")+
      '</div><div class="tools"><small>'+summary+'</small><small>'+scopeTotal+'</small>'+
      (total>perPage?[-1,1].map(step=>'<button type="button" data-data="page" data-focus="page'+step+'" value="'+step+'" '+
      ((step<0?this.page===0:(this.page+1)*perPage>=total)?"disabled":"")+'>'+ (step<0?t("上一页","Previous"):t("下一页","Next"))+'</button>').join(""):"")+'</div></section>'+impact+'</div>');
    if(offset)this.main.querySelector(".task-window").scrollTop=offset;
    if(detailTop&&impact)this.main.querySelector(".detail").scrollTop=detailTop;
  }
}
export {ProgramSchedulingGantt};
