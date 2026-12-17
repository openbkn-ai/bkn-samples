"""Appended to the scheduling engine at packaging time."""
@tool
def review(record_key:str)->dict:
    """复核当前业务记录，仅读取正式数据，不修改申请或任务。"""
    cache={}
    def read(name):
        if name not in cache:cache[name]=rows(name)
        return cache[name]
    records=read("event")
    if not IS_STAFF:
        task=next((r for r in read('task') if r['task_id']==record_key),None)
        if not task:raise ValueError('任务不存在')
        result=evaluate([{'key':record_key}],{},read,latest(records),[])['results'][0]
        return {'summary':' · '.join(str(v) for v in (record_key,task['task_name'],task['reason'],result['text']) if v)}
    row=next((r for r in records if r['event_id']==record_key),None)
    if not row or row['action_name']!='待审批':raise ValueError('请选待审批的日历申请')
    hypothesis={'edits':[dict(operation='activateEvent',source='calendarEvents',key=record_key,params={'state':'模拟生效'})]}
    effective,changes=event_plan(records,hypothesis)
    impacted=[a for a in read("assignment") if a['member_id']==row['member_id'] and
              dt(a['starts'])<=dt(row['finishes']) and dt(a['finishes'])>=dt(row['starts'])]
    result=evaluate([dict(key=a['assignment_id'],resource=a['member_id'],start=a['starts'],end=a['finishes']) for a in impacted],hypothesis,read,effective,changes)
    output=[row['doc']+' 假设批准，未改变审批状态']
    output.extend(x['key']+' '+x['text'] for x in result['results'])
    output.extend(x['key']+' '+x['before']+' → '+x['after']+'，延期 '+str(x['delay'])+' 个工作日' for x in result['impact'])
    if not impacted:output.append('未匹配到重叠分配')
    if not result['impact'] and impacted:output.append('交期影响待复核')
    return {'summary':'；'.join(output)}
