import {DAY,html as h,stamp,endOf,dateLabel} from './shared.js';
export const styles=`
.rs .lane .load{position:absolute;bottom:3px;display:flex;width:100%;gap:1px}
.rs .lane .load button{position:static;flex:1 1 0;min-width:0;cursor:pointer;font:11px system-ui;padding:0;border:0;border-radius:3px;color:#196247;background:#e4f5ee}
.rs .lane .load .idle{background:var(--soft);color:inherit}
.rs .lane .load .full{color:#204d91;background:#dbe9ff}
.rs .lane .load .event{background:#ffe9bb;color:#793f04}
.rs .lane .load .overload{background:#ffd4cf;color:#9d2016}
.rs .choices{display:flex;gap:6px;flex-wrap:wrap}
.rs .impact{width:100%;text-align:left;border-collapse:collapse}
.rs .impact td,.rs .impact th{padding:5px 10px;border-bottom:var(--edge)}
.rs .impact th{background:var(--soft)}
.rs .reasons{max-height:145px;overflow:auto;line-height:1.8}
`;
const number=v=>v==null||v===''||!Number.isFinite(+v)||+v<0?null:+v;
const round=x=>Math.round(x*100)/100;
function amount(t,c,cap){
 const load=number(t.row[c.dailyLoad]),pct=number(t.row[c.loadPercent]);
 return load ?? (pct==null || !cap?null:pct*cap/100);
}
export function capacity(g,c,info,time,current,draft){
 const cap=number(g.record[c.lineDailyCapacity]);
 const day=dateLabel(time);
 if(info?.week?.[(new Date(time).getUTCDay()+6)%7]==='0')return {text:'休',cls:'idle',detail:day+' · 非工作日'};
 const events=(info?.calendar||[]).filter(x=>x.resource===g.id&&x.start<=day&&x.end>=day);
 const tasks=g.tasks.filter(t=>t!==current&&t.start<=time&&t.end>time);
 if(current&&draft.resource===g.id&&draft.start<=day&&draft.end>=day)tasks.push(current);
 const values=tasks.map(t=>amount(t,c,cap)).concat(events.map(e=>number(e.amount)));
 const detail=[g.name,day,...tasks.map((t,i)=>t.key+' '+(values[i]??'待核实')+(number(t.row[c.loadPercent])!=null?' ('+t.row[c.loadPercent]+'%)':'')),...events.map(e=>e.label+' '+e.ref+' '+e.amount)];
 if(g.windows.some(w=>w.start<time+DAY&&w.end>time))return {text:'停',cls:'event',detail:[...detail,'不可用时段'].join(' · ')};
 if(!cap||values.includes(null))return {text:'?',cls:'idle',detail:[...detail,'容量或投入待核实'].join(' · ')};
 const used=round(values.reduce((a,b)=>a+b,0)),left=round(cap-used);
 return {left,text:(events.length?'◆':'')+used+'/'+cap,cls:left<0?'overload':events.length?'event':!left?'full':used?'':'idle',detail:[...detail,'占用 '+used+'/'+cap,left<0?'超出 '+(-left):'剩余 '+left].join(' · ')};
}
export function strip(g,c,info,first,current,draft){
 if(!c.lineDailyCapacity)return '';
 return '<div class="load">'+Array.from({length:21},(_,i)=>{
 const cell=capacity(g,c,info,first+i*DAY,current,draft);
 return '<button class="'+cell.cls+'" data-detail="'+h(cell.detail)+'" title="'+h(cell.detail)+'">'+h(cell.text)+'</button>';
 }).join('')+'</div>';
}
export function review(info,groups,draft,title="方案交期影响",baseline){
 if(!info)return '';
 const rows=(baseline?[]:info.candidates||[]).filter(x=>groups.has(x.resource));
 const good=rows.filter(x=>x.eligible===true).sort((a,b)=>a.rank-b.rank);
 const bad=rows.filter(x=>x.eligible===false);
 const name=x=>h(x.resource+' '+groups.get(x.resource).name);
 const button=x=>'<button data-pick="'+h(x.resource)+'" aria-pressed="'+(x.resource===draft.resource)+'" title="'+h(x.reason)+'">'+name(x)+'</button>';
 const impact=info.impact||[];
 const prior=new Map((baseline||[]).map(x=>[x.key,x]))
 const delta=x=>{
   const prev=prior.get(x.key)
   if(!prev&&x.before&&x.after){
     const a=stamp(x.before),b=stamp(x.after)
     if(a==null||b==null)return '待核实'
     if(a===b)return '与原计划一致'
     let days=Math.abs(b-a)/DAY,unit='自然日'
     if(/^[01]{7}$/.test(info.week||'')&&days<3660){
       days=0;unit='工作日'
       for(let t=Math.min(a,b)+DAY;t<=Math.max(a,b);t+=DAY)days+=Number(info.week[(new Date(t).getUTCDay()+6)%7])
     }
     return '较原计划'+(a<b?'推迟':'提前')+days+' 个'+unit
   }
   if(!prev||!prev.after||!x.after)return '—'
   if(prev.after===x.after)return '不变'
   if(prev.delay>0&&x.delay===0)return '恢复按期'
   return x.after<prev.after?'提前':'推迟'
 }
 const diff=baseline?'<th>调整前预计</th>':''
 const cell=x=>baseline?'<td>'+h(prior.get(x.key)?.after||'—')+'</td>':''
 const changed=baseline?'<th>本次变化</th>':''
 const note=baseline?'<small>仅比较函数返回的对象。缺少调整前预计时按原计划比较。阻塞方案只用于评估，不会移动原分配。</small>':'';
 return (rows.length?'<div><strong>当前日期可选 '+good.length+' 项</strong>　<small>按检查函数排序，选择后重新校验</small></div><div class="choices">'+good.slice(0,4).map(button).join('')+'</div>'+
 (good.length>4?'<details><summary>更多候选</summary>'+good.slice(4).map(button).join('')+'</details>':'')+
 '<details><summary>不适合的资源 · '+bad.length+'</summary><div class="reasons">'+bad.map(x=>'<div>'+name(x)+'　'+h(x.reason)+'</div>').join('')+'</div></details>':'')+
 (impact.length?'<strong>'+h(title)+' · '+impact.length+' 项　延期 '+impact.filter(x=>x.delay>0).length+' 项</strong><table class="impact"><thead><tr><th>对象</th><th>目标</th><th>原计划完成</th>'+diff+'<th>试算完成</th><th>相对目标</th>'+changed+'</tr></thead><tbody>'+impact.map(x=>'<tr><td>'+h(x.key)+' '+h(x.name)+'</td><td>'+h(x.target)+'</td><td>'+h(x.before)+'</td>'+cell(x)+'<td>'+h(x.after)+'</td><td class="'+(x.delay>0?'alert':'pass')+'">'+(x.delay>0?'延期 '+h(x.delay)+' 天':x.delay===0?'按期':'待核实')+'</td>'+(baseline?'<td>'+delta(x)+'</td>':'')+'</tr>').join('')+'</tbody></table>'+note:'');
}
