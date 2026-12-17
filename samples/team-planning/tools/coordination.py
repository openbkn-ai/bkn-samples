"""Network-owned event classes and scheduled checks for the team-planning sample."""
import json

ROOT='/api/bkn-backend/v1/knowledge-networks/team_planning'
RULES=[
 ('tp_delivery_risk','任务交期风险','tp_task','risky',1,'核对任务原因、前置依赖和负责人容量，在交付方案中复核预计日期。'),
 ('tp_calendar_review','日历申请待评估','tp_event','action_name','待审批','先确认原单的最新版本。模拟批准并核对受影响的安排，待审批不扣减可用工时。'),
]

def definitions():
    for code,name,subject,key,value,note in RULES:
        event=dict(id=code,name=name,kinds=['event'],event=dict(source='rule',subject=subject,handling_note=note,severity='P2' if subject=='tp_task' else 'P3'))
        action=dict(id=code+'_recognition',name='识别'+name,branch='main',action_type='add',object_type_id=subject,
            comment=note,operation_config=dict(type='event',event_class=code),
            condition=dict(object_type_id=subject,field=key,operation='==',value_from='const',value=value),
            schedule=dict(type='CRON',expression='0 8 * * *',timezone='Asia/Shanghai'))
        yield event,action

def install(api):
    def index(name):
        return {x['id']:x for x in api(ROOT+'/'+name+'?limit=100')['entries']}
    objects=index('object-types')
    actions=index('action-types')
    for event,action in definitions():
        if event['id'] not in objects:
            api(ROOT+'/object-types',{'entries':[event]})
        else:
            old=objects[event['id']]
            if 'event' not in old.get('kinds',[]) or old['name']!=event['name']:
                raise ValueError('event class conflict '+event['id'])
        if action['id'] not in actions:
            api(ROOT+'/action-types',{'entries':[action]})
        elif actions[action['id']]['name']!=action['name']:
            raise ValueError('action conflict '+action['id'])

def register_reviews(api,root,box_id):
    """Register read-only decision actions. The embedding app never supplies executable code."""
    box='/api/agent-operator-integration/v1/tool-box/'+box_id
    tools=api(box+'/tools/list?all=true&page=1&page_size=100')
    tools=tools.get('data',tools)['tools']
    actions={x['id']:x for x in api(ROOT+'/action-types?limit=100')['entries']}
    engine=(root/'tools/rule.py').read_text().split('@tool')[0]
    review=(root/'tools/review.py').read_text()
    for code,name,subject,prop,value,_ in RULES:
        is_calendar=subject=='tp_event'
        field='event_id' if is_calendar else 'task_id'
        aid=code+'_evaluate'
        title='评估批准后的任务与交期' if is_calendar else '复核任务瓶颈与预计交期'
        tool=next((t for t in tools if t['name']==aid),None)
        if not tool:
            fn=dict(name=aid,description=title,script_type='python',
                code=engine.replace('IS_STAFF = False','IS_STAFF = '+str(is_calendar))+review,
                inputs=[dict(name='record_key',type='string',required=True,description='日历记录编号' if is_calendar else '任务编号')],
                outputs=[dict(name='summary',type='string',description='复核结果')])
            tid=api(box+'/tool',dict(metadata_type='function',use_rule=title,function_input=fn))['success_ids'][0]
        else:tid=tool['tool_id']
        if not tool or tool.get('status')!='enabled':
            api(box+'/tools/status',[dict(tool_id=tid,status='enabled')])
        if aid not in actions:
            at=dict(id=aid,name=title,branch='main',action_type='modify',object_type_id=subject,operation_config=dict(type='object'),
                comment='只读复核，不批准申请、不更改正式分配。',action_source=dict(type='tool',box_id=box_id,tool_id=tid),
                condition=dict(object_type_id=subject,field=prop,operation='==',value_from='const',value=value),
                parameters=[dict(name='record_key',type='string',value_from='property',value=field,comment='日历记录编号' if is_calendar else '任务编号')])
            api(ROOT+'/action-types',{'entries':[at]})
        elif actions[aid]['action_source'].get('tool_id')!=tid:
            raise ValueError('review action binding conflict '+aid)
        obj=api(ROOT+'/object-types/'+code)
        obj=obj['entries'][0] if isinstance(obj,dict) and 'entries' in obj else obj[0] if isinstance(obj,list) else obj
        e=obj['event']
        if not any(h['action_type_id']==aid for h in e.get('handlings',[])):
            e['handlings']=e.get('handlings',[])+[dict(action_type_id=aid,mode='suggest')]
            api(ROOT+'/object-types/'+code,dict(name=obj['name'],kinds=['event'],event=e),'PUT')

def refresh(api):
    """Run only checks owned by this sample. Check runs reconcile existing hits."""
    import time
    names={code+'_recognition' for code,*_ in RULES}
    for attempt in range(12):
        schedules=api(ROOT+'/action-schedules?limit=100')['entries']
        selected=[x for x in schedules if x.get('action_type_id') in names]
        if {s['action_type_id'] for s in selected}==names:break
        time.sleep(2)
    else:raise RuntimeError("缺少事件识别调度")
    for schedule in selected:
        api(ROOT+'/action-schedules/'+schedule['id']+'/run',None,'POST')

def verify(api):
    import time
    classes={x['id']:x for x in api(ROOT+'/object-types?limit=100')['entries']}
    actions={x['id']:x for x in api(ROOT+'/action-types?limit=100')['entries']}
    for event,action in definitions():
        code=event['id']
        actual=classes[code]['event']
        if actual['source']!='rule' or actual['subject']!=event['event']['subject']:
            raise ValueError('事件主体错误 '+code)
        if actions[action['id']]['operation_config'].get('event_class')!=code:
            raise ValueError('事件识别未绑定 '+code)
        aid=code+'_evaluate'
        if actions[aid]['object_type_id']!=actual['subject'] or not any(
            h['action_type_id']==aid and h['mode']=='suggest' for h in actual.get('handlings',[])):
            raise ValueError('缺少复核行动 '+code)
    if classes['tp_first_request']['event']['source']!='report':raise ValueError('缺少分配登记')
    for _ in range(20):
        checks={x['event_type']:x for x in api(ROOT+'/rule-checks')['entries']}
        if all(checks.get(code,{}).get('status')=='ok' and checks[code]['hits']==expected
            for code,expected in [('tp_calendar_review',12),('tp_delivery_risk',8)]):return
        time.sleep(2)
    raise ValueError('事件检查未产生预期结果')
