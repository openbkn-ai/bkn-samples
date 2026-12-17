"""Build a Workshop entry point around the sample's unchanged dispatch algorithm."""
import json

NAME = "dispatch_review"
SOURCES = ("response_events", "flexibility_offers", "dispatch_allocations", "devices",
           "sites", "device_constraints", "baselines", "load_forecasts")

def definition(root, kn_id):
    contract = json.loads((root / "model-contract.json").read_text())
    contract = {"block_durations": contract["block_durations"], "object_types": {
        t: {key: contract["object_types"][t][key] for key in ("primary_key", "fields")}
        for t in SOURCES}}
    code = "\n".join((root / "tools" / name).read_text() for name in ("energy.py", "managed_execution.py"))
    code += "\nKN_ID = " + repr(kn_id) + "\nCONTRACT = " + repr(contract) + "\n" + ENTRY
    return dict(name=NAME, description="以同日同时段全部事件重算申报上限、承诺和可新增量，只读。",
                script_type="python", code=code,
                inputs=[dict(name=k, type=t, description=l, required=True) for k,t,l in (
                    ("asOf", "string", "观察日"), ("params", "object", "选中事件"), ("inputs", "object", "事件范围"))],
                outputs=[dict(name="result",type="object",description="调度核算结果",required=True)])


ENTRY = """
from sandbox_sdk import tool
import bkn_osdk

def read_rows(kn_id, ot_id, **query):
    query["need_total"] = True
    return bkn_osdk.call("/api/ontology-query/v1/knowledge-networks/" + kn_id + "/object-types/" + ot_id,
                         method="POST", body=query, headers={"X-HTTP-Method-Override": "GET"})

@tool
def dispatch_review(asOf: str, params: dict, inputs: dict) -> dict:
    event = params.get("event")
    if not event or event not in {r.get("event_id") for r in inputs.get("events", [])}:
        return {"rows":[]}
    scope = dict(event_ids=[event], as_of_date=asOf, knowledge_date=asOf)
    tables = load_sources(read_rows, KN_ID, CONTRACT, scope)
    available = execute("flexibility_assessment", tables, CONTRACT, scope)["rows"][0]
    plan = execute("dispatch_plan", tables, CONTRACT, scope)["rows"][0]
    row = {key: None if plan.get(key) is None else float(plan[key]) for key in
           ("target_kw","committed_kw","new_kw","total_kw","shortfall_kw")}
    capacity = available.get("eligible_kw")
    row["eligible_kw"] = None if capacity is None else float(capacity)
    row["event_id"] = event
    row["conclusion"] = ("已取消" if plan["status_code"] == "cancelled" else
        "待补证" if plan["status_code"] != "planned" or row["shortfall_kw"] is None else
        "需补调" if row["shortfall_kw"] > 0 else "方案覆盖")
    return {"rows":[row]}
"""
