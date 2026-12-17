from sandbox_sdk import tool
import bkn_osdk
from datetime import date,timedelta
IS_STAFF = True
day=timedelta(days=1)
def dt(x):return date.fromisoformat(str(x)[:10])
def rows(name):
    r=bkn_osdk.call('/api/ontology-query/v1/knowledge-networks/team_planning/object-types/tp_'+name,method='POST',body={'limit':500,'need_total':True},headers={'X-HTTP-Method-Override':'GET'})
    for k in ('datas','entries','instances','data'):
        if isinstance(r.get(k),list):
            if len(r[k])>=500 or int(r.get('total') or 0)>len(r[k]):raise ValueError('读取不完整')
            return r[k]
    raise ValueError('缺少数据 '+name)
def work(a,b):
    return [a+i*day for i in range((b-a).days+1) if (a+i*day).weekday()<5]
def latest(events):
    docs={}
    for e in sorted(events,key=lambda x:(int(x['revision']),x['occurred_at'])):
        k=(e['source_system'],e['doc'])
        if e['action_name'] in ('已批准','已改期'):docs[k]=e
        if e['action_name'] in ('已撤销','已销假'):docs.pop(k,None)
    return list(docs.values())
def event_plan(records,scenario):
    # Keep the effective ledger immutable. Revisions are keyed by source and document.
    effective={(e['source_system'],e['doc']):e for e in latest(records)}
    by_id={e['event_id']:e for e in records}
    newest={}
    for r in records:
        k=(r['source_system'],r['doc'])
        if k not in newest or int(r['revision'])>int(newest[k]['revision']):newest[k]=r
    changes=[]
    for item in (scenario or {}).get('edits',[]):
        op=item.get('operation')
        if item.get('source')!='calendarEvents' or op not in ('activateEvent','removeEvent','rescheduleEvent'):continue
        origin=by_id[item['key']]
        k=(origin['source_system'],origin['doc'])
        if newest[k]['event_id']!=item['key']:raise ValueError('事件已更新，请选择最新版本')
        p=item.get('params') or {}
        old=effective.pop(k,None)
        if old:changes.append(old)
        if op=='removeEvent':
            if p.get('state')!='模拟撤销':raise ValueError('撤销状态不正确')
            continue
        if p.get('state')!='模拟生效':raise ValueError('生效状态不正确')
        e=dict(origin,action_name='模拟生效')
        if op=='rescheduleEvent':
            a,b=dt(p['start']),dt(p['end'])
            if a>b or (b-a).days>366 or not 0<float(p['amount']) or float(p['amount'])!=int(p['amount']):raise ValueError('请核对事件日期与每日占用')
            e.update(starts=str(a),finishes=str(b),hours=int(p['amount']))
        effective[k]=e
        changes.append(e)
    return list(effective.values()),changes

def check(tasks,scenario):
    cache={}
    def read(name):
        if name not in cache:cache[name]=rows(name)
        return cache[name]
    events,changes=event_plan(read('event'),scenario)
    def calculate(batch):return evaluate(batch,scenario,read,events,changes)
    result=calculate(tasks)
    if IS_STAFF and len(tasks)==1:
        task=tasks[0]
        choices=[]
        pending={}
        for e in sorted(read('event'),key=lambda r:(int(r['revision']),r['occurred_at'])):
            pending[(e['source_system'],e['doc'])]=e
        for e in changes:pending.pop((e['source_system'],e['doc']),None)
        def unresolved(m):
            return sorted(e['doc'] for e in pending.values() if e['member_id']==m and e['action_name']=='待审批'
                          and dt(e['starts'])<=dt(task['end']) and dt(e['finishes'])>=dt(task['start']))
        warnings=[]
        for m in read('member'):
            alt=calculate([dict(task,resource=m['member_id'])])
            r=alt['results'][0]
            docs=unresolved(m['member_id'])
            if r['pass'] and docs:
                warnings.append(m['member_name']+'（'+'、'.join(docs)+'）')
                r['text']+=' · 待批申请未扣减 '+'、'.join(docs)
            choices.append(dict(resource=m['member_id'],eligible=r['pass'],reason=r['text'],
                                rank=sum(x['delay'] for x in alt['impact'])*2+int(bool(docs))))
        if warnings:
            result['results'][0]['text']+=' · 候选有同期待批申请，未扣减工时，请先核实 '+'、'.join(warnings)
        calendar=[dict(resource=e['member_id'],start=e['starts'][:10],end=e['finishes'][:10],
                       amount=int(e['hours']),label=e['reason']+' · '+e['action_name'],ref=e['source_system']+' '+e['doc'])
                  for e in events]
        result['results'][0]['advice']=dict(candidates=choices,calendar=calendar,week='1111100',impact=result['impact'])
    return {'results':result['results']}

def evaluate(tasks,scenario,rows,events,changes):
    def index(table,key):return {r[key]:r for r in rows(table)}
    people=index('member','member_id')
    projects=index('project','project_id')
    plans=index('task','task_id')
    jobs={x['assignment_id']:x for x in read_ot(TARGET)}
    roles={(x['role_id'],x['kind_id']) for x in rows('ability')}
    skills={(x['member_id'],x['skill_id']) for x in rows('expert')}
    names=index('skill','skill_id')

    pred={k:[] for k in plans};group={k:[] for k in plans}
    for e in rows('edge'):pred[e['after_id']].append(e['before_id'])
    for k,a in jobs.items():group[a['task_id']].append(k)
    def key(t):
        v=t.get('values') or {}
        if not IS_STAFF:return v.get('task_id') or t['key']
        return v.get('assignment_id') or v.get('task_id') or t['key']
    def first(k):
        if k not in plans or group[k] or int(plans[k]['progress'])!=0:return
        row=plans[k]
        daily,remainder=divmod(int(row['effort']),int(row['duration']))
        if daily<=0 or remainder:raise ValueError('首次分配的每日投入需为正整数')
        jobs[k]=dict(task_id=k,member_id='',starts=row['starts'],finishes=row['finishes'],hours=daily)
        group[k].append(k)
    moves={}
    for e in (scenario or {}).get('edits',[]):
        p=e.get('params') or {}
        if e.get('operation')=='firstAllocation':
            first(e['key'])
            if e['key'] in jobs:moves[e['key']]=(p['resource'],dt(p['start']),dt(p['end']))
        if e.get('operation')=='moveTask' and e['key'] in jobs:
            moves[e['key']]=(p['resource'],dt(p['start']),dt(p['end']))
    if IS_STAFF:
        for t in tasks:
            j=key(t)
            first(j)
            if j not in jobs:raise ValueError('分配已变化，请刷新任务')
            original=jobs[j]
            new=(t['resource'],dt(t['start']),dt(t['end']))
            if new!=(original['member_id'],dt(original['starts']),dt(original['finishes'])) or j in moves:
                moves[j]=new
    changed={jobs[x]['task_id'] for x in moves}
    affected=set(changed)
    # Quantify displaced work as a counterfactual. Existing bookings remain protected.
    displaced=set()
    peers=set()
    for j,(m,a,b) in moves.items():
        if (b-a).days>366 or a>b:raise ValueError('请核对工作时段')
        for d in work(a,b):
            others=[r for z,r in jobs.items() if z not in moves and r['member_id']==m
                    and dt(r['starts'])<=d<=dt(r['finishes'])]
            peers.update(r['task_id'] for r in others)
            if m in people and int(jobs[j]['hours'])+sum(int(r['hours']) for r in others)>int(people[m]['work_hours']):
                displaced.update(r['task_id'] for r in others if int(plans[r['task_id']]['progress'])==0)
    affected.update(displaced)
    for e in changes:
        for a in jobs.values():
            t=plans[a['task_id']]
            if a['member_id']!=e['member_id'] or int(t['progress'])>0:continue
            # Re-open the dependency window for a released reservation as well.
            if max([dt(projects[t['project_id']]['kickoff'])]+[dt(plans[x]['finishes'])+day for x in pred[a['task_id']]])<=dt(e['finishes']) and dt(e['starts'])<=dt(a['finishes']):
                affected.add(a['task_id'])
    for _ in plans:
        more={k for k in pred if set(pred[k]) & affected}-affected
        if not more:break
        affected.update(more)
    order=[];todo=set(plans)
    while todo:
        avail=sorted((k for k in todo if not set(pred[k]) & todo),key=lambda k:(k not in changed,int(projects[plans[k]['project_id']]['priority']),k))
        if not avail:raise ValueError('任务依赖成环')
        order.extend(avail);todo.difference_update(avail)
    ideal={};book={};dates={};errors={};owners={}
    def spend(mid,d,h,why):
        book.setdefault((mid,d),[]).append((h,why))
    for e in events:
        for d in work(dt(e['starts']),dt(e['finishes'])):spend(e['member_id'],d,int(e['hours']),e['reason']+' '+e['doc'])
    for k in order:
        b=plans[k];pid=b['project_id'];n=int(b['duration'])
        start=max([dt(projects[pid]['kickoff'])]+[ideal[x]+day for x in pred[k]])
        ideal[k]=work(start,start+day*(n*2+6))[n-1]
    def assign(k):
        b=plans[k];pid=b['project_id'];n=int(b['duration'])
        if any(p in errors for p in pred[k]):return '前置任务无法执行'
        if not group[k]:return '尚未分配'
        first=max([dt(projects[pid]['kickoff'])]+[dates[x][1]+day for x in pred[k] if x in dates])
        batch=[]
        for j in group[k]:
            a=jobs[j];base=(a['member_id'],dt(a['starts']),dt(a['finishes']))
            m,start,end=moves.get(j,base)
            if int(b['progress'])==100 and (m,start,end)!=base:return '已完成任务不能改派'
            if m not in people or (people[m]['role_id'],b['kind_id']) not in roles:return '岗位不具备该任务类型资格'
            if (m,b['skill_id']) not in skills:return '技能不匹配，需要'+names[b['skill_id']]['skill_name']
            if any(x[0]==m for x in batch):return '同一任务不能重复分配同一个人'
            batch.append((m,start,end,int(a['hours'])))
        if sum(x[3] for x in batch)*n!=int(b['effort']):return '分配总工时与任务工作量不一致'
        if len({(x[1],x[2]) for x in batch})!=1:return '协作任务要求分配日期同步'
        start,end=batch[0][1:3]
        flex=k in affected and k not in changed
        if k in displaced:first=max(first,start)

        if not flex and start<first:return '前置任务未完成，最早 '+str(first)
        if not flex and (end-start).days>366:return '日期跨度超出支持范围'
        for i in range(366 if flex else 1):
            days=work(first+i*day,first+(i+n*2+6)*day)[:n] if flex else work(start,end)
            if len(days)!=n or not flex and (days[0]!=start or days[-1]!=end):return '需要 '+str(n)+' 个工作日，首尾必须为工作日'
            issue='';peak=0
            for m,_,_,h in batch:
                cap=int(people[m]['work_hours'])
                for d in days:
                    used=book.get((m,d),[])
                    total=sum(x[0] for x in used)+h;peak=max(peak,total)
                    if total>cap:
                        issue=people[m]['member_name']+' '+str(d)+' '+str(total)+'/'+str(cap)+'h，已有 '+'、'.join(x[1] for x in used)
                        break
                if issue:break
            if not issue:break
        else:return issue or '一年内无法安排'
        dates[k]=(days[0],days[-1])
        owners[k]='/'.join(people[x[0]]['member_name'] for x in batch)+' · 峰值 '+str(peak)+'h'
        for m,_,_,h in batch:
            for d in days:spend(m,d,h,k)
    for phase in (False,True):
        for k in order:
            if (k in affected)!=phase:continue
            issue=assign(k)
            if issue:
                errors[k]=issue
                # An existing booking stays reserved even if an event makes it infeasible.
                if k not in affected:
                    for j in group[k]:
                        a=jobs[j]
                        for d in work(dt(a['starts']),dt(a['finishes'])):
                            spend(a['member_id'],d,int(a['hours']),k)
    results=[]
    for t in tasks:
        k=jobs[key(t)]['task_id'] if IS_STAFF else key(t)
        r={'key':t['key'],'pass':False};results.append(r)
        if k not in plans:r['text']='未匹配任务';continue
        pid=plans[k]['project_id'];items=[j for j in order if plans[j]['project_id']==pid]
        failed=next((j for j in items if j in errors),None)
        if failed and IS_STAFF and k in changed and k in dates:
            blocked=next((j for j in order if j in affected and j in errors),None)
            if not blocked and all(errors[j]=='尚未分配' for j in items if j in errors):
                r.update({'pass':True,'text':owners[k]+' · 当前分配可行。同项目另有未分配任务 '+failed+'，项目交期待核实','projection':{'start':str(dates[k][0]),'end':str(dates[k][1])}})
                continue
            if blocked:failed=blocked
        if failed:r['text']=failed+' · '+errors[failed];continue
        if IS_STAFF:
            j=key(t)
            if k in affected and j not in moves and dates[k]!=(dt(t['start']),dt(t['end'])):
                r['text']='当前时段不可保留，原资源可调整到 '+str(dates[k][0])+' 至 '+str(dates[k][1])
                continue
        finish=max(dates[j][1] for j in items);target=dt(projects[pid]['deadline'])
        late=len(work(target+day,finish));free=max(ideal[j] for j in items)
        critical={j for j in items if dates[j][1]==finish}
        for j in reversed(items):
            if j in critical:
                critical.update(x for x in pred[j] if len(work(dates[x][1]+day,dates[j][0]))==1)
        r['pass']=IS_STAFF or not late or k not in critical
        r['text']=owners[k]+' · 仅按依赖 '+str(free)+' · 含人员约束 '+str(finish)+('，延期 '+str(late)+' 个工作日' if late else '，按期')
        if k in affected:r['projection']={'start':str(dates[k][0]),'end':str(dates[k][1])}
    if displaced:
        for r in results:
            r['pass']=False
            r['text']='保护原分配 '+ '、'.join(sorted(displaced))+'，不可直接占用。以下为优先插入、顺延冲突任务的估算。'+r['text']
    impact=[]
    if IS_STAFF and not any(k in errors for k in affected):
        for pid in sorted({plans[k]['project_id'] for k in (affected|peers) if int(plans[k]['progress'])<100}):
            keys=[k for k in plans if plans[k]['project_id']==pid]
            if any(k not in dates for k in keys):continue
            finish=max(dates[k][1] for k in keys)
            target=dt(projects[pid]['deadline'])
            impact.append(dict(key=pid,name=projects[pid]['project_name']+('（假设顺延）' if displaced else ''),target=str(target),
                               before=str(max(dt(plans[k]['finishes']) for k in keys)),
                               after=str(finish),delay=len(work(target+day,finish))))
    return {'results':results,'impact':impact}


KN='team_planning'
QUERY='/api/ontology-query/v1/knowledge-networks/team_planning'
TARGET='tp_trial_booking'
SUBJECT='tp_task'
BASE='tp_assignment'
ID='assignment_id'
RID='__LEDGER_ID__'
EVENT='tp_first_request'
DECISION='同意分配并写入团队分配台账'
def prepare(key,d,start,end,current,h):
    require(not any(x['task_id']==key for x in current+read_ot(BASE)),'该任务已有安排')
    job=next(x for x in rows('task') if x['task_id']==key)
    m=d['resource']
    answer=check([dict(key=key,resource=m,start=start,end=end,values=job)],{})['results'][0]
    require(answer['pass'],answer['text'])
    person=next(x for x in rows('member') if x['member_id']==m)
    hours=int(job['effort'])//int(job['duration'])
    row=dict(assignment_id='A-'+key,assignment_name=job['task_name'],task_id=key,member_id=m,starts=start,finishes=end,hours=hours,percent=round(100*hours/int(person['work_hours'])))
    return row,answer['text']

import re
from datetime import date
import bkn_osdk
from sandbox_sdk import tool
def require(ok,msg):
    if not ok:raise ValueError(msg)
def read_ot(ot):
    d=bkn_osdk.call(QUERY+'/object-types/'+ot,method='POST',headers={'X-HTTP-Method-Override':'GET'},body=dict(limit=500,need_total=True))
    data=next(d[k] for k in ('datas','entries','instances','data') if isinstance(d.get(k),list))
    require(len(data)<500 and len(data)>=int(d.get('total') or 0),'对象读取不完整，禁止写入')
    return data
def authorize(APP,event_id,record_key,task_id):
    require(re.fullmatch('[a-f0-9-]{36}',event_id),'事件编号格式不正确')
    e=bkn_osdk.call(APP+'/events/'+event_id)
    require(e['event_type']==EVENT and e.get('object_key')==record_key and e['status']=='verified','事件未核实或对象不符')
    votes=[]
    for link in e.get('tasks') or []:
        t=bkn_osdk.call('/api/workshop/v1/tasks/'+link['task_id'])
        if t['app_id']!=APP.split('/')[-1] or link['task_id']!=task_id:continue
        for h in t.get('handlings') or []:
            if h.get('status')=='done' and h.get('scope')==[event_id] and h['id']==link.get('handling_id'):votes.append(h)
    require(len(votes)==1 and votes[0]['strategy']==DECISION and votes[0].get('reason','').strip() and votes[0].get('decided_by'),'没有有效同意决定和审批意见')
    return e['detail'],votes[0]
@tool
def apply_booking(record_key:str,event_id:str)->dict:
    require(re.fullmatch(r'[0-9a-f-]{36}:[0-9a-f-]{36}',event_id),'请从申请所在审批任务执行')
    task_id,event_id=event_id.split(':')
    task=bkn_osdk.call('/api/workshop/v1/tasks/'+task_id)
    require(task['id']==task_id and re.fullmatch('[0-9a-f-]{36}',task['app_id']),'审批任务不匹配')
    APP='/api/workshop/v1/apps/'+task['app_id']
    application=bkn_osdk.call(APP)
    require(application['draft']['dependencies']['knowledgeNetwork']['id']==KN,'申请来源知识网络不匹配')
    request,h=authorize(APP,event_id,record_key,task_id)
    start,end=request['starts'][:10],request['ends'][:10]
    require(date.fromisoformat(start)<=date.fromisoformat(end),'日期不合法')
    current=read_ot(TARGET)
    existing=[x for x in current if x.get('request_ref')==event_id]
    if existing:
        require(len(existing)==1,'申请重复，请人工核对')
        return dict(summary='已执行，未重复创建 '+existing[0][ID])
    row,summary=prepare(record_key,request,start,end,current,h)
    require(not any(x[ID]==row[ID] for x in current),'编号冲突')
    require(authorize(APP,event_id,record_key,task_id)[1]['id']==h['id'],'决定已变更')
    row.update(request_ref=event_id,decision_note=h['reason'])
    from urllib.parse import quote
    bkn_osdk.call('/api/vega-backend/v1/resources/'+RID+'/data/'+quote(row[ID],safe=''),method='PUT',body=row)
    return dict(summary='团队分配台账已写入 '+row[ID]+' · '+summary)
