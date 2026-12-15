import json
from ownership_receipt import require_owned,remember

def register(cli,root):
    api='/api/agent-operator-integration/v1/tool-box'
    def post(path,data):
        return cli("call",api+path,"-X","POST","-d",json.dumps(data,ensure_ascii=False))
    name="团队调度检查规则"
    listing=cli("toolbox","list","--keyword",name,"--limit","100")
    box=next((x for x in listing.get("data",listing.get("entries",[])) if x["box_name"]==name),None)
    if box:
        require_owned("toolboxes",box["box_id"])
    else:
        box=post("",dict(box_name=name,box_desc="从项目管理网络核对任务依赖、人员技能和空闲日",box_category="data_process",metadata_type="function",source="custom"))
        remember("toolboxes",box["box_id"])
    bid=box['box_id']
    ids=[]
    for key,title in [('delivery','项目验收交期检查'),('staff','人员技能与可用日检查')]:
        name='tp_'+key+'_rule'
        old=next((x for x in cli("tool","list","--toolbox",bid,"--all").get("tools",[]) if x['name']==name),None)
        def arg(n,t,d):return dict(name=n,type=t,description=d,required=False)
        inputs=[dict(arg("tasks","array","待核对的任务"),sub_parameters=[arg("items","object","任务属性及日期")]),arg("scenario","object","试排改动")]
        fn=dict(name=name,description=title,script_type="python",code=(root/'tools/rule.py').read_text().replace('IS_STAFF = False','IS_STAFF = '+str(key=='staff')),inputs=inputs,outputs=[arg("results","array","逐任务结论")])
        tid=old['tool_id'] if old else post('/'+bid+'/tool',dict(metadata_type='function',use_rule=title,function_input=fn))['success_ids'][0]
        if not old or old.get('status')!='enabled':cli("tool","enable","--toolbox",bid,tid)
        ids.append(tid)
    if box.get('status')!='published':cli('toolbox','publish',bid)
    cli('bkn','capability','attach','team_planning','--box',bid,'--tool',','.join(ids))
    return bid
