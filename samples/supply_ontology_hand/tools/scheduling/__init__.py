"""Install sample-owned scheduling definitions. Reuse only the sample catalog and toolbox."""
import json
import time
from pathlib import Path
from urllib.parse import quote
from ownership_receipt import require_owned

HERE = Path(__file__).resolve().parent
VEGA = '/api/vega-backend/v1/resources'


def install(api, cli, catalog, verify=False):
    config = json.loads((HERE/'schedule.json').read_text())
    kn, ledger, base, event, action = (config[k] for k in ('network','ledger','base','event','action'))
    root = '/api/bkn-backend/v1/knowledge-networks/' + kn
    def index(kind):
        return {o['id']:o for o in api(root+'/'+kind+'?limit=200')['entries']}
    objects = index('object-types')
    original = api(root+'/object-types/'+base)['entries'][0]
    key, = original['primary_keys']
    props = [{k:v for k,v in p.items() if k in ('name','display_name','type')} for p in original['data_properties']]
    props.extend([dict(name='request_ref',display_name='申请事件号',type='string'),
                  dict(name='decision_note',display_name='审批意见',type='string')])
    datasets = cli('vega','catalog','resources',catalog,'--category','dataset','--limit','-1')
    datasets = datasets if isinstance(datasets,list) else next(datasets[k] for k in ('entries','resources','data') if k in datasets)
    by_name = [ds for ds in datasets if ds['name']==ledger]
    if len(by_name)>1 or (not by_name and (verify or ledger in objects)):
        raise ValueError('无法唯一确认排程台账归属')
    ds = by_name[0] if by_name else api(VEGA,dict(name=ledger,description=config['label'],catalog_id=catalog,
                                                  category='dataset',schema_definition=props))
    rid = ds['id']
    if ledger not in objects and not verify:
        rows = cli('bkn','object-type','query',kn,base,'--body','{"limit":500,"need_total":true}')
        data = next(rows[k] for k in ('entries','datas','instances','data') if isinstance(rows.get(k),list))
        if not data or len(data)>=500 or len(data)!=rows.get('total_count',len(data)):
            raise ValueError('初始计划数据不完整')
        for row in data:
            values = {p['name']: str(row[p['name']])[:10] if p['type']=='date' else row[p['name']]
                      for p in props if row.get(p['name']) is not None}
            api(VEGA+'/'+rid+'/data/'+quote(str(row[key]),safe=''),values,'PUT')
        api(root+'/object-types',dict(entries=[dict(id=ledger,name=config['label'],primary_keys=[key],
            display_key=original['display_key'],data_source=dict(type='resource',id=rid),
            data_properties=[dict(p,mapped_field=p) for p in props])]))
    if index('object-types')[ledger]['data_source']['id'] != rid:
        raise ValueError('排程台账绑定冲突')
    listing = cli('toolbox','list','--keyword',config['box'],'--limit','100')
    bid, = [x['box_id'] for x in listing.get('data',listing.get('entries',[])) if x['box_name']==config['box']]
    require_owned('toolboxes',bid)
    path = '/api/agent-operator-integration/v1/tool-box/'+bid
    tools = {t['name']:t for t in cli('tool','list','--toolbox',bid,'--all')['tools']}
    ids = {}
    for name,meta in config['functions'].items():
        code = (HERE/(name+'.py')).read_text().replace('__LEDGER_ID__',rid)
        if '__SOURCE_ARCHIVE__' in code:
            from native_function_bundle import _archive_source
            code = code.replace('__SOURCE_ARCHIVE__',_archive_source())
        compile(code,name,'exec')
        fn = dict(meta['function_input'],name=name,description=meta['description'],code=code)
        body = dict(metadata_type='function',function_input=fn,use_rule=meta['use_rule'])
        if name not in tools and not verify:
            tid = api(path+'/tool',body)['success_ids'][0]
        else:
            tid = tools[name]['tool_id']
            old = api(path+'/tool/'+tid)
            if old['use_rule']!=meta['use_rule'] or old['metadata']['function_content']['code']!=code:
                if verify: raise ValueError('函数版本不符 '+name)
                api(path+'/tool/'+tid,dict(body,name=name,tool_name=name,description=meta['description'],tool_description=meta['description']))
        ids[name]=tid
    if not verify:
        api(path+'/tools/status',[dict(tool_id=i,status='enabled') for i in ids.values()])
        cli('bkn','capability','attach',kn,'--box',bid,'--tool',','.join(ids.values()))
    action['action_source']=dict(type='tool',box_id=bid,tool_id=ids[action['id']])
    if action['id'] not in index('action-types') and not verify:
        api(root+'/action-types',dict(entries=[action]))
    if index('action-types')[action['id']]['action_source']!=action['action_source']:
        raise ValueError('行动指向错误的函数')
    if event['id'] not in objects and not verify:
        api(root+'/object-types',dict(entries=[event]))
    actual = api(root+'/object-types/'+event['id'])['entries'][0]['event']
    if any(actual.get(k)!=event['event'][k] for k in ('subject','source','handlings')):
        raise ValueError('申请与审批行动未正确关联')
    from .risk_monitor import install_monitor, bind_arrival_view
    bind_arrival_view(api, kn, catalog, not verify)
    install_monitor(api, kn, not verify)
    return bid


def run(catalog, verify=False):
    from install_client import execute_cli
    def cli(*args):
        for attempt in range(20):
            p = execute_cli(['openbkn','--json',*args],text=True,capture_output=True)
            if not p.returncode:
                return json.loads(p.stdout) if p.stdout.strip() else {}
            if 'SyncPending' not in p.stderr+p.stdout: break
            time.sleep(2)
        raise RuntimeError('排程配置失败 '+(p.stderr or p.stdout)[:350])
    def api(path,body=None,method=None):
        args = ['call',path,'-X',method or ('GET' if body is None else 'POST')]
        if body is not None: args.extend(['-d',json.dumps(body,ensure_ascii=False)])
        return cli(*args)
    return install(api,cli,catalog,verify)
