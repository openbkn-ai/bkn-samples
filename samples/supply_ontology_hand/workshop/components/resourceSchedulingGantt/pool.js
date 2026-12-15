import {html as h, str, dateLabel, DAY} from './shared.js';
const numeric=x=>(typeof x==="number"||typeof x==="string"&&x.trim()!=="")&&Number.isFinite(Number(x))&&Number(x)>=0?Number(x):null;
function estimate(t,c,week){
  const load=numeric(t.row[c.dailyLoad]);
  if(load==null||!/^([01]{7})$/.test(week||"")||t.start%DAY||t.end%DAY)return null;
  const days=(t.end-t.start)/DAY;
  if(!Number.isInteger(days)||days<=0)return null;
  let count=Math.floor(days/7)*(week.split("1").length-1);
  const first=(new Date(t.start).getUTCDay()+6)%7;
  for(let i=0;i<days%7;i++)if(week[(first+i)%7]==="1")count++;
  t.workdays=count;
  return load*count;
}
export function poolFor(tasks, catalog, c, week) {
  const pool=new Map();
  if(c.estimateWork&&(!c.catalogEffort||!c.dailyLoad||!c.ruleCalendar||!c.taskSource||c.assignmentAmount||c.catalogCovered))
    throw Error("估算需要任务工作量、每日投入和函数日历，请取消其他已分配量映射");
  if(c.assignmentAmount && (c.catalogCovered || !c.catalogEffort || [c.dailyLoad,c.loadPercent].includes(c.assignmentAmount)))
    throw Error("请选择任务工作量和一种分配总量来源。不能累加每日投入或比例。");
  if(c.catalogCovered && c.catalogCovered===c.catalogEffort)throw Error("任务工作量和已分配量不能使用同一属性");
  function entry(id,row,title){
    if(!id||pool.has(id))throw Error("任务主键为空或重复，请检查任务对象");
    const progress=numeric(row[c.catalogProgress]);
    const item={id,title:title||id,parts:[],done:progress===100 || Boolean(!c.taskSource && c.statusField && c.finishedValue && str(row[c.statusField])===c.finishedValue),progress,
      effort:numeric(row[c.catalogEffort]),covered:numeric(row[c.catalogCovered])};
    pool.set(id,item);
    return item;
  }
  if(c.taskSource){
    for(const row of catalog.rows)entry(str(row[c.catalogKey]),row,row[c.catalogTitle]);
  }
  for(const t of tasks){
    const separate=c.taskSource&&(!t.create||c.backlogTaskRef);
    const id=separate?str(t.row[t.create?c.backlogTaskRef:c.taskRef]):t.id;
    const item=separate?pool.get(id):entry(id,t.row,t.product||t.name);
    if(!item)throw Error("分配 "+t.key+" 无法对应任务，请核对关联字段或数据范围");
    if(t.create&&separate&&item.parts.some(x=>x.create))throw Error("同一任务存在多条待排记录，请按任务汇总后再试");
    item.parts.push(t);
    t.done=item.done;t.poolId=id;
  }
  for(const item of pool.values()){
    const booked=item.parts.filter(t=>!t.create&&t.resource&&t.knownTiming);
    if(c.assignmentAmount||c.estimateWork){
      item.estimated=!!c.estimateWork;
      const amounts=booked.map(t=>c.estimateWork?estimate(t,c,week):numeric(t.row[c.assignmentAmount]));
      item.covered=amounts.includes(null)?null:amounts.reduce((a,b)=>a+b,0);
    }
    item.unknown=!!(booked.length&&c.catalogEffort&&(item.effort==null||item.covered==null));
    if(item.effort!=null&&item.covered!=null){
      const diff=item.effort-item.covered;
      item.diff=Math.abs(diff)<=Number.EPSILON*8*Math.max(item.effort,item.covered)?0:Number(diff.toPrecision(12));
    }
  }
  return pool;
}
export function poolSets(pool,conflicts,linked,scope) {
  const all=[...pool.values()],pending=[],partial=[],excess=[],unknown=[],conflict=[],link=[],todo=[];
  const selected=new Set(linked);
  for(const item of all){
    const short=item.diff>0, over=item.diff<0;
    const unassigned=!item.parts.length||item.parts.some(t=>t.create||!t.resource||!t.knownTiming);
    const blocked=item.parts.some(t=>t.conflicts.size||conflicts.has(t.id));
    item.status=item.done?"已完成":unassigned?"待排":blocked?"冲突":short?"分配不足":over?"超额分配":item.unknown?"工作量待核":item.diff===0?"已足额":"已安排";
    if(item.estimated&&["已足额","分配不足","超额分配"].includes(item.status))item.status="预计"+item.status;
    if(!item.done&&unassigned)pending.push(item);
    if(!item.done&&!unassigned&&short)partial.push(item);
    if(!item.done&&over)excess.push(item);
    if(!item.done&&item.unknown)unknown.push(item);
    if(!item.done&&blocked)conflict.push(item);
    if(!item.done&&(unassigned||short||over||blocked))todo.push(item);
    if(scope&&item.parts.some(t=>selected.has(t)))link.push(item);
  }
  return {all,pending,partial,excess,unknown,conflict,link,todo};
}
function gap(item){
  if(item.done)return "";
  return item.diff>0?"还需 "+item.diff:item.diff<0?"超出 "+(-item.diff):"";
}
function visibleKey(t){
 return String(t.key||'').startsWith('+')&&String(t.key).includes('/') ? [t.bill,'方案新增'].filter(Boolean).join(' · ') : t.key
}
export function poolList(items,groups,query,active,hasCatalog,member,c){
  const search=query.trim().toLowerCase();
  return items.map(item=>{
    const own=member?item.parts.find(t=>t.resource===member.id):null;
    const names=item.parts.map(t=>groups.get(t.resource)?.name||t.resource).filter(Boolean);
    if(search&&![item.id,item.title,...names,...item.parts.flatMap(t=>[t.bill,t.key,t.name,t.product,t.resource])].join(' ').toLowerCase().includes(search))return '';
    const caption=own?[own.knownTiming?dateLabel(own.start).slice(5)+" — "+dateLabel(own.end-1).slice(5):"待安排",c.loadPercent&&own.row[c.loadPercent]!=null?own.row[c.loadPercent]+"%":"",item.parts.length>1?"协作 "+item.parts.length+" 项分配":""].filter(Boolean).join(" · "):names.join("、");
    return '<button data-pool="'+h(item.id)+'" class="'+(item.id===active?'selected':'')+'"><strong>'+h(item.title)+'</strong><small>'+h(hasCatalog?item.id:visibleKey(item.parts[0]))+' · '+h([item.status,gap(item)].filter(Boolean).join(' · '))+'</small><small title="'+h(caption)+'">'+h(caption||"未指定资源")+'</small></button>';
  }).join('');
}
export function inspector(item,c,groups,id,conflicts){
  const summary=[c.taskSource?item.id:'',item.status,item.progress==null?'':'进度 '+item.progress+'%',item.effort==null?'':'工作量 '+item.effort,item.covered==null?'':(item.estimated?'计划分配（估算） ':'已分配 ')+Number(item.covered.toPrecision(12)),gap(item),item.unknown&&!item.done?'缺少工作量或有效核算依据，无法核实是否足额':''].filter(Boolean);
  return '<section class="box inspect"><div class="tools"><strong>'+h(item.title)+'</strong> '+h(summary.join(" · "))+'<button class="right" name="dismiss">关闭详情</button></div>'+
    (item.parts.map(t=>{
      const info=[visibleKey(t),t.knownTiming?dateLabel(t.start)+' — '+dateLabel(t.end-1):'待安排',
        item.estimated&&t.workdays!=null?t.workdays+' 个工作日':'',
        c.assignmentAmount&&t.row[c.assignmentAmount]!=null?'分配量 '+t.row[c.assignmentAmount]:'',
        c.dailyLoad&&t.row[c.dailyLoad]!=null?'每日 '+t.row[c.dailyLoad]:'',
        c.loadPercent&&t.row[c.loadPercent]!=null?t.row[c.loadPercent]+'%':''].filter(Boolean);
      return '<div class="tools part '+(id===t.id?'active':'')+'"><strong>'+h(groups.get(t.resource)?.name||t.resource||'待指定')+'</strong> '+h(info.join("　"))+
        (conflicts.has(t.id)?'<span class="alert">'+h(conflicts.get(t.id).event.label)+'</span>':'')+
        (item.done?'<small class="right">已完成 · 只读</small>':'<button class="right" data-adjust="'+h(t.id)+'">'+(t.create?'安排资源':'调整安排')+'</button>')+'</div>';
    }).join('')||'<small>尚无分配记录，请先在业务系统创建分配，或配置待排对象和新建行动。</small>')+'</section>';
}
export const poolCss=`
.rs .work.closed{grid-template-columns:minmax(0,1fr)}
.rs .closed>.pool{display:none}.rs .pool .list button{cursor:pointer}
.rs .inspect{display:grid;gap:5px;padding:10px 14px}.rs .part{padding:5px 8px;border-top:var(--edge)}
.rs .part.active,.rs .labelcell.focus{background:color-mix(in srgb,var(--ink) 8%,var(--paper))}
.rs .labelcell button{border:none;text-align:left;background:transparent;font-weight:650;min-height:20px;padding:0}
.rs .labelcell button:hover{color:var(--ink);text-decoration:underline}
.rs .lane button.finished{background:#39776a;cursor:pointer}
.rs .pool small{display:block;max-width:100%}.rs .resources{max-width:205px}
.rs .work .scroll{max-height:450px}.rs .work .list{height:397px}
`;
