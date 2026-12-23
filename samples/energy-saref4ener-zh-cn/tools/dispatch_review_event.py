"""Install a sample-owned execution dataset and bind its action to a reported event."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "tools/decision.json").read_text())
LEDGER = SPEC["ledger"]
ACTION = SPEC["action"]
EVENT = SPEC["event"]
KEY = "business_key"


def call(cli, path, body=None):
    if body is None:
        return cli("call", path)
    return cli("call", path, "-X", "POST", "-d", json.dumps(body, ensure_ascii=False))


def ensure_ledger(cli, kn, catalog, apply):
    props = [dict(name=k, display_name=v, type="string") for k, v in SPEC["columns"].items()]
    datasets = cli("vega", "catalog", "resources", catalog, "--category", "dataset", "--limit", "-1")
    if not isinstance(datasets, list):
        datasets = next(datasets[k] for k in ("entries", "resources", "data") if k in datasets)
    matches = [ds for ds in datasets if ds["name"] == LEDGER]
    path = "/api/bkn-backend/v1/knowledge-networks/" + kn + "/object-types"
    def current():
        return next((i for i in call(cli, path + "?limit=100")["entries"] if i["id"] == LEDGER), None)
    obj = current()
    if len(matches) > 1 or (not matches and (obj or not apply)):
        raise ValueError("Missing or ambiguous dataset " + LEDGER)
    dataset = matches[0] if matches else call(cli, "/api/vega-backend/v1/resources", dict(
        name=LEDGER, description=SPEC["title"], catalog_id=catalog, category="dataset", schema_definition=props))
    rid = dataset["id"]
    if not obj and apply:
        call(cli, path, {"entries": [dict(id=LEDGER, name=SPEC["title"], primary_keys=[KEY],
             display_key=KEY, data_source=dict(type="resource", id=rid),
             data_properties=[dict(p, mapped_field=p) for p in props])]})
        obj = current()
    if not obj or obj.get("data_source", {}).get("id") != rid:
        raise ValueError("Incorrect dataset binding " + LEDGER)
    detail = call(cli, path + "/" + LEDGER)["entries"][0]
    if detail["primary_keys"] != [KEY] or not set(SPEC["columns"]) <= {p["name"] for p in detail["data_properties"]}:
        raise ValueError("Unexpected schema for " + LEDGER)
    return rid


def definition(kn, rid):
    constants = dict(KN_ID=kn, RID=rid, DECISION=SPEC["decision"], LEDGER=LEDGER,
                     EVENT_ID=EVENT["id"], SUBJECT=EVENT["event"]["subject"])
    preamble = "".join(f"{k} = {v!r}\n" for k, v in constants.items())
    if SPEC.get("dispatch"):
        from dispatch_model import definition as dispatch
        # Use the same joint dispatch calculation as the read-only scenario.
        preamble += dispatch(ROOT, kn)["code"].split("@tool\ndef dispatch_review")[0]
    code = preamble + "\n" + (ROOT / "tools/simulate.py").read_text() + "\n" + (ROOT / "tools/apply_simulation.py").read_text()
    compile(code, ACTION, "exec")
    return dict(name=ACTION, description=SPEC["decision"], script_type="python", code=code,
                inputs=[dict(name="event_id", type="string", required=True, description="审批关联"),
                        dict(name="record_key", type="string", required=True, description="对象主键")],
                outputs=[dict(name="summary", type="string", required=False, description="执行回执")])


def ensure_action(cli, kn, tools, apply):
    path = "/api/bkn-backend/v1/knowledge-networks/" + kn + "/action-types"
    source = dict(type="tool", box_id=tools["toolbox_id"], tool_id=tools["tool_ids"][ACTION])
    action = dict(id=ACTION, name=SPEC["decision"], action_type="modify",
                  object_type_id=EVENT["event"]["subject"], operation_config={"type": "object"},
                  action_source=source, branch="main", parameters=[
                      dict(name="record_key", type="string", value_from="property", value=SPEC["key"]),
                      dict(name="event_id", type="string", value_from="input", comment="审批关联")])
    def find():
        return next((i for i in call(cli, path + "?limit=100")["entries"] if i["id"] == ACTION), None)
    current = find()
    if current is None and apply:
        call(cli, path, {"entries": [action]})
        current = find()
    if not current or any(current.get(k) != action[k] for k in ("action_source", "object_type_id", "name")):
        raise ValueError("Missing or conflicting action " + ACTION)


def ensure_event(cli, network, apply):
    path = "/api/bkn-backend/v1/knowledge-networks/" + network + "/object-types"
    def find():
        entries = call(cli, path + "?limit=100")["entries"]
        return next((it for it in entries if it["id"] == EVENT["id"]), None)
    current = find()
    if current is None and apply:
        call(cli, path, {"entries": [EVENT]})
        current = find()
    if not current or "event" not in current.get("kinds", []) or current["name"] != EVENT["name"]:
        raise ValueError("Missing or conflicting event: " + EVENT["id"])
    for key in ("source", "subject", "severity", "handlings"):
        if current.get("event", {}).get(key) != EVENT["event"][key]:
            raise ValueError(EVENT["id"] + " differs on " + key)
