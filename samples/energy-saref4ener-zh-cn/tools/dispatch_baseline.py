"""The published sample represents the joint planning round known on 28 February."""
import csv
import json
from pathlib import Path
from energy import execute
from dispatch_model import SOURCES

ROOT = Path(__file__).resolve().parents[1]
DAY = "2027-02-28"
TABLE = "dispatch_baseline"


def plans():
    contract = json.loads((ROOT / "model-contract.json").read_text())
    tables = {}
    for name in SOURCES:
        with (ROOT / "data" / (name + ".csv")).open(encoding="utf-8-sig") as stream:
            tables[name] = list(csv.DictReader(stream))
    keys = [r["event_id"] for r in tables["response_events"]
            if r["status_code"] == "active" and r["announced_date"] <= DAY < r["response_date"]]
    for start in range(0, len(keys), 20):
        batch = keys[start:start + 20]
        scope = dict(event_ids=batch, as_of_date=DAY, knowledge_date=DAY)
        rows = execute("dispatch_plan", tables, contract, scope)["rows"]
        if [r["event_id"] for r in rows] != batch or any(r["status_code"] != "planned" for r in rows):
            raise ValueError("Incomplete dispatch plan")
        for row in rows:
            yield dict(event_id=row["event_id"], available_kw=float(row["total_kw"]), as_of=DAY)


def ensure(api, kn, catalog, datasets, apply):
    path = "/api/bkn-backend/v1/knowledge-networks/" + kn + "/object-types"
    vega = "/api/vega-backend/v1/resources"
    matches = [r for r in datasets if r["name"] == TABLE]
    existing = next((r for r in api(path + "?limit=100")["entries"] if r["id"] == TABLE), None)
    props = [dict(name=n, display_name=l, type=t) for n, l, t in (
        ("event_id", "响应事件", "string"), ("available_kw", "联合可安排功率", "float"),
        ("as_of", "推演基准日", "string"))]
    if len(matches) > 1 or (not matches and (existing or not apply)):
        raise ValueError("计划基线绑定不明确")
    dataset = matches[0] if matches else api(vega, dict(name=TABLE, description="共享设备联合调度基线",
        category="dataset", catalog_id=catalog, schema_definition=props))
    rid = dataset["id"]
    if not existing and apply:
        for row in plans():
            api(vega + "/" + rid + "/data/" + row["event_id"], row, "PUT")
        api(path, dict(entries=[dict(id=TABLE, name="联合调度基线", primary_keys=["event_id"],
            display_key="event_id", data_source=dict(type="resource", id=rid),
            data_properties=[dict(p, mapped_field=p) for p in props])]))
    if api(path + "/" + TABLE)["entries"][0]["data_source"]["id"] != rid:
        raise ValueError("调度基线来源不匹配")
