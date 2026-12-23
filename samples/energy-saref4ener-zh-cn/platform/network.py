"""Native BKN import with explicit ownership, resource bindings and live queries."""
import json,os,re,shutil,subprocess,sys,tempfile

try:
    from installer.sample_logging import run as run_sample_command
except ImportError:
    # Older installers retain the original subprocess behavior.
    run_sample_command = subprocess.run
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from register_capabilities import run as register_capabilities
from dispatch_review_event import EVENT, LEDGER, ensure_ledger, ensure_action, ensure_event
MANIFEST=json.loads((ROOT/'sample.yaml').read_text());SAMPLE=MANIFEST['metadata']['name'];KN=MANIFEST['spec']['knowledgeNetwork']['id']
def require(ok,msg):
    if not ok:raise ValueError(msg)
def cli(*args):
    p=run_sample_command(['openbkn','--json',*args],capture_output=True,text=True)
    if p.returncode:raise RuntimeError('OpenBKN call failed: '+re.sub(r'(?i)(password\s*[:=]\s*)[^\s,]+',r'\1***',(p.stderr or p.stdout))[:600])
    return json.loads(p.stdout or '{}')
def entries(value):
    if isinstance(value,list):return value
    for key in ('entries','datas','data','instances'):
        if isinstance(value.get(key),list):return value[key]
    raise ValueError('missing entries')
def single(v):return entries(v)[0] if isinstance(v,list) or 'entries' in v else v
def bind_resources(specs,bindings,apply):
    # Read every binding before mutating any object; never replace another source.
    pending=[]
    for table in specs:
        obj=single(cli('bkn','object-type','get',KN,table))
        source=obj.get('data_source')
        if source is None:source={}
        require(isinstance(source,dict),'invalid data source '+table)
        if source.get('type')=='resource' and source.get('id')==bindings[table]:continue
        empty=not source or (set(source)<= {'type','id'} and source.get('type') in (None,'','resource') and not source.get('id'))
        require(empty,'existing binding differs: '+table)
        require(apply,'binding missing: '+table)
        pending.append((table,obj))
    with tempfile.TemporaryDirectory() as directory:
        for table,obj in pending:
            obj['data_source']={'type':'resource','id':bindings[table]}
            path=Path(directory)/(table+'.json');path.write_text(json.dumps(obj))
            cli('bkn','object-type','update',KN,table,'--body-file',str(path))
def main():
    raw=json.loads(Path(os.environ['BKN_SAMPLE_INPUT']).read_text());require(raw['sample']==SAMPLE and raw['knowledgeNetwork']['id']==KN and raw['database']['name']==KN,'ownership identity differs')
    tags={'bkn-samples','bkn-sample-'+SAMPLE,'bkn-samples-version-'+raw['version'].replace('.','-')}
    specs=json.loads((ROOT/'model-contract.json').read_text())['object_types']
    resources=entries(cli('vega','resource','list','--catalog-id',raw['catalog']['id'],'--category','table','--limit','100'))
    bindings={}
    for table in specs:
        matches=[r for r in resources if r['name'].rsplit('.',1)[-1]==table];require(len(matches)==1,'missing/ambiguous resource '+table);bindings[table]=matches[0]['id']
    if sys.argv[1]=='install':
        existing=run_sample_command(['openbkn','--json','bkn','get',KN],capture_output=True,text=True)
        if existing.returncode==0:
            current=json.loads(existing.stdout);require(tags<=set(current.get('tags',[])),'knowledge network ownership conflict')
        else:
            require('404' in existing.stderr+existing.stdout,'cannot confirm network absence')
            with tempfile.TemporaryDirectory() as d:
                dest=Path(d)/'kn';shutil.copytree(ROOT/'kn',dest)
                n=dest/'network.bkn';n.write_text(re.sub(r'^tags:.*$', 'tags: '+json.dumps(sorted(tags|{'energy','saref4ener'})),n.read_text(),flags=re.M))
                cli('bkn','validate',str(dest));cli('bkn','push',str(dest))
        bind_resources(specs,bindings,apply=True)
    elif sys.argv[1]=='verify':bind_resources(specs,bindings,apply=False)
    else:raise ValueError('expected install or verify')
    network=cli('bkn','get',KN,'--export');require(tags<=set(network.get('tags',[])),'network ownership differs')
    enterprise = raw.get("edition") not in ("community", "professional")
    # An export on retry can also contain the enterprise event class.
    objects = [item.get("id") if isinstance(item, dict) else item for item in network["object_types"]]
    if enterprise:
        import risk_monitor
        for extra in (EVENT["id"], LEDGER, *risk_monitor.EVENTS, "dispatch_baseline"):
            if extra in objects:
                objects.remove(extra)
    # An event creates a platform-managed relationship to its subject.
    relations = network["relation_types"]
    if enterprise:
        event_link = EVENT["id"] + "_subject"
        relations = [r for r in relations if (r.get("id") if isinstance(r, dict) else r) not in risk_monitor.LINKS | {event_link}]
    require(len(objects)==len(specs) and len(relations)==sum(len(s.get('foreign_keys',{})) for s in specs.values()),'model counts differ')
    for table,spec in specs.items():
        obj=single(cli('bkn','object-type','get',KN,table));require(obj['data_source']['id']==bindings[table],'binding differs')
        data=entries(cli('bkn','object-type','query',KN,table,'--body','{"limit":2}'));require(len(data)==2 and all(spec['primary_key'] in r for r in data),'live object query failed '+table)
    apply = sys.argv[1] == "install"
    ledger = ensure_ledger(cli, KN, raw["catalog"]["id"], apply) if enterprise else None
    community=raw.get('edition')=='community'  # Execution Factory and Skills are Professional from 0.2.2
    capabilities={'ownedExecution':{'toolboxes':[],'skills':[]},'skipped':'functions and Skills need the Professional edition'} if community else register_capabilities(KN, apply=apply, ledger=ledger)
    require(community or len(capabilities['tool_ids'])==(5 if enterprise else 3) and len(capabilities['skills']['skills'])==2,'capability counts differ')
    if enterprise:
        ensure_action(cli, KN, capabilities, apply)
        ensure_event(cli, KN, apply)
        def api(path, body=None, method=None):
            if method or body is not None:
                args = ["call", path, "-X", method or "POST"]
                if body is not None:
                    args.extend(["-d", json.dumps(body, ensure_ascii=False)])
                return cli(*args)
            return cli("call", path)
        import dispatch_baseline
        catalog = raw["catalog"]["id"]
        datasets = cli("vega", "catalog", "resources", catalog, "--category", "dataset", "--limit", "-1")
        if not isinstance(datasets, list):
            datasets = next(datasets[k] for k in ("entries", "resources", "data") if k in datasets)
        dispatch_baseline.ensure(api, KN, catalog, datasets, apply)
        risk_monitor.install_monitor(api, KN, apply)
    result={'ok':True,'stage':'platform-'+sys.argv[1],'resources':{'catalogId':raw['catalog']['id'],'knowledgeNetworkId':KN,'ownedExecution':capabilities['ownedExecution'],'capabilitySummary':capabilities},'checks':[{'name':n,'ok':True} for n in ('ownership','15-object-types',str(sum(len(s.get('foreign_keys',{})) for s in specs.values()))+'-relations','15-resource-bindings','15-live-object-queries')],'degrade':[],'message':''}
    Path(os.environ['BKN_SAMPLE_OUTPUT']).write_text(json.dumps(result));print(json.dumps(result))
if __name__=='__main__':
    try:main()
    except Exception as error:
        message=re.sub(r'(?i)(bearer\s+|password[\"\s:=]+|token[\"\s:=]+)[^\s,}]+',r'\1***',str(error))[:1000]
        result={'ok':False,'code':'energy_platform_hook_failed','message':message}
        if os.environ.get('BKN_SAMPLE_OUTPUT'):Path(os.environ['BKN_SAMPLE_OUTPUT']).write_text(json.dumps(result))
        print(json.dumps(result));sys.exit(1)
