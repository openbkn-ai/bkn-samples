import base64
import io
import sys
import tempfile
import zipfile

_SUPPLY_SOURCE = '__SOURCE_ARCHIVE__'
_FIXED_OPERATION = 'kit_schedule'
root = tempfile.mkdtemp(prefix="supply_native_function_")
with zipfile.ZipFile(io.BytesIO(base64.b64decode(_SUPPLY_SOURCE))) as archive:
    archive.extractall(root)
sys.path.insert(0, root)

from sandbox_sdk import bkn, tool
import bkn_osdk
from kit_schedule import OT_PLAN, schedule
from managed_execution import KN_ID



KN='supply_ontology_hand'
QUERY='/api/ontology-query/v1/knowledge-networks/supply_ontology_hand'
TARGET='sh_trial_booking'
SUBJECT='supply_ontology_hand_forecast'
BASE='supply_ontology_hand_kitplan'
ID='plan_id'
RID='__LEDGER_ID__'
EVENT='sh_first_request'
DECISION='同意排产并写入生产安排台账'
from sandbox_sdk import bkn
from kit_schedule import schedule,OT_PLAN
def prepare(key,d,start,end,current,h):
    demand=next(x for x in read_ot(SUBJECT) if x['id']==key)
    bill,product=demand['billno'],demand['material_number']
    active=[x for x in current if x.get('plan_status')!='已取消']
    require(not any(x['bill_no']==bill and (x.get('product_code') or product)==product and x.get('plan_status')!='已取消' for x in active+read_ot(BASE)),'整单或产品已有计划')
    line=d['resource']
    info=next(x for x in read_ot(KN+'_line') if x['line_code']==line)
    for w in read_ot(KN+'_stoppage'):
        if w['resource_code'] in [line,info.get('parent_code')]:
            require(w['start_time'][:10]>end or w['end_time'][:10]<start,'停线窗口冲突')
    for i in range((date.fromisoformat(end)-date.fromisoformat(start)).days+1):
        from datetime import timedelta
        day=str(date.fromisoformat(start)+timedelta(days=i))
        require(sum(x['line_code']==line and x['planned_start'][:10]<=day<=x['planned_finish'][:10] for x in active)<int(info['max_parallel']),'超出并行容量')
    def query(**kwargs):
        if kwargs.get('ot_id')==OT_PLAN:kwargs['ot_id']=TARGET
        return bkn.query_object_instance(**kwargs)
    r=schedule(dict(bill_no=bill,product_code=product,line_code=line,planned_start=start,planned_finish=end,planner=h['decided_by_name'],source_scenario='首次排产申请'),query,lambda *args:None)
    require(r['action']=='created','不可覆盖原计划')
    row=r['plan']
    if row.get('kit_status')!='齐套':
        require('占位' in h['reason'],'未齐套需明确批准占位')
        row['plan_status']='待齐套占位'
    return row,line+' · '+str(row.get('kit_status'))+' · '+str(row.get('key_material') or '')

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
    return dict(summary='生产安排台账已写入 '+row[ID]+' · '+summary)
