import {DAY,html as h,stamp,dateLabel} from './shared.js'
import {capacity} from './advice.js'

// An event only needs attention where working capacity actually falls short.
export function eventIssues(groups,c,info){
  const conflicts=new Map()
  if(!info?.calendar||!c.lineDailyCapacity)return conflicts
  for(const event of info.calendar){
    const g=groups.get(event.resource)
    if(!g||!g.tasks.length)continue
    const a=stamp(event.start),b=stamp(event.end)
    if(a==null||b==null||a>b)continue
    for(const t of g.tasks){
      if(!t.knownTiming||t.end<=a||t.start>b+DAY-1||conflicts.has(t.id))continue
      for(let x=Math.max(a,Math.floor(t.start/DAY)*DAY);x<=b&&x<t.end&&x<a+3660*DAY;x+=DAY){
        const cell=capacity(g,c,info,x)
        if(cell.left<0){
          conflicts.set(t.id,{event,t,g,date:dateLabel(x),cell})
          break
        }
      }
    }
  }
  return conflicts
}
export function notices(conflicts){
  if(!conflicts.size)return ''
  return '<div class="note"><strong class="alert">日历冲突 · '+conflicts.size+' 项</strong>　选择任务查看可用资源'+[...conflicts.values()].map(({event,t,g,date,cell})=>'<div class="tools"><button data-task="'+h(t.id)+'">'+h(t.key)+' · '+h(t.name)+'</button> '+h(g.name)+'　'+h(date)+'　'+h(event.label)+'　'+h(event.ref)+'　<span class="alert">超出 '+h(-cell.left)+'</span></div>').join('')+'</div>'
}
