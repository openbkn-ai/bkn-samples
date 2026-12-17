import {DAY,stamp,endOf,dateLabel,html as h} from './shared.js'
import {checkSlot} from './engine.js'
import {capacity} from './advice.js'

// Only the configured functions can establish eligibility. Free capacity is a separate fact.
export function compare(groups,task,d,c,info,currentResults,incomplete=false,history=new Map()){
 const a=stamp(d.start),b=endOf(d.end)
 if(a==null||b==null||a>=b||b-a>3660*DAY)return []
 const recommendations=new Map((info?.candidates||[]).map(x=>[x.resource,x]))
 return Array.from(groups.values(),g=>{
   const rule=recommendations.get(g.id), issues=checkSlot(g,task.id,a,b)
   const results=g.id===d.resource?currentResults:history.get(g.id)
   const overlaps=g.tasks.filter(t=>t.id!==task.id&&t.start<b&&t.end>a)
   const points=overlaps.flatMap(t=>[[t.start,1],[t.end,-1]]).sort((x,y)=>x[0]-y[0]||x[1]-y[1])
   let occupied=0,peak=0
   for(const [,delta] of points){occupied+=delta;peak=Math.max(occupied,peak)}
   let before=null,min=null,day='',unknown=incomplete||!!(c.ruleCalendar&&!info?.calendar)
   if(!issues.length&&c.lineDailyCapacity){
     for(let x=a;x<b;x+=DAY){
       const cell=capacity(g,c,info,x,task,{...d,resource:g.id})
       if(cell.text==='休')continue
       if(cell.left==null){unknown=true;break}
       const prior=capacity(g,c,info,x,task,{...d,resource:null})
       before=before==null?prior.left:Math.min(before,prior.left)
       if(min==null||cell.left<min){min=cell.left;day=dateLabel(x)}
     }
     if(min==null)unknown=true
     if(min<0)issues.push(day+' 超出 '+(-min))
   }
   const checked=results?.length>0&&results.length>=(c.resourceRuleTools?.length||0)
   const blocked=checked&&results.some(x=>x.severity==='block')
   const passed=checked&&results.every(x=>['pass','warn'].includes(x.severity))
   const bad=issues.length||rule?.eligible===false||blocked
   const status=bad?'受限':unknown?'待核实':passed&&results.some(x=>x.severity==='warn')?'有提醒':passed?'已校验':rule?.eligible===true?'候选':'待校验'
   const detail=[...issues,rule?.reason,checked&&!rule&&results.map(x=>x.name+' · '+x.text).join(' / ')].filter(Boolean)
   const spare=g.capacity==null?null:g.capacity-peak
   if(!c.lineDailyCapacity&&spare!=null){before=spare;min=spare-1}
   return {g,status,before,overlaps,rank:rule?.rank??Infinity,min,day,reason:[...new Set(detail)].join(' · ')|| (unknown?'日历或容量数据不足':passed?'查看上方规则结论':'选择后核对业务条件')}
 }).sort((x,y)=>['已校验','候选','有提醒','待校验','待核实','受限'].indexOf(x.status)-['已校验','候选','有提醒','待校验','待核实','受限'].indexOf(y.status)||x.rank-y.rank||(y.min??0)-(x.min??0))
}
export function comparison(rows,c){
 if(!rows.length)return ''
 const free=rows.filter(x=>x.status!=='受限'),bad=rows.filter(x=>x.status==='受限')
 const table=list=>'<div class="reasons"><table class="impact"><thead><tr><th>资源</th><th>条件</th><th>'+(c.lineDailyCapacity?'最低日余量'+(c.capacityUnit?' · '+h(c.capacityUnit):''):'最少空闲并行位')+'</th><th>依据</th></tr></thead><tbody>'+list.map(({g,status,before,min,day,reason,overlaps})=>
 '<tr><td><button data-pick="'+h(g.id)+'">'+h(g.name)+' · '+h(g.id)+'</button></td><td>'+status+'</td><td>'+h(min==null?'待核实':before+' → '+min+(day?' · '+day.slice(5):''))+'</td><td>'+h(reason)+(overlaps.length?'<details><summary>同期其他分配 '+overlaps.length+'</summary>'+overlaps.map(t=>h([t.bill,t.key,t.name].filter(Boolean).join(' · '))).join('<br>')+'</details>':'')+'</td></tr>').join('')+'</tbody></table></div>'
 return '<div class="compare"><strong>同一时段比较</strong>　余量按移出本任务 → 重新安排计算，日期为最低余量日。点资源重新校验。'+(free.length?table(free):'<p>当前时段没有可选资源</p>')+(bad.length?'<details'+(bad.length<=4?' open':'')+'><summary>受限资源与原因 · '+bad.length+'</summary>'+table(bad)+'</details>':'')+'</div>'
}
