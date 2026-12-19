"""Native event recognition for an independently installable enterprise sample."""
import json
import time
from pathlib import Path

SPEC = json.loads(Path(__file__).with_name("monitor.json").read_text())
EVENTS = {r["id"] for r in SPEC["rules"]}
LINKS = {link[0] for link in SPEC["links"]} | {k + "_subject" for k in EVENTS}


def matches(expected, actual):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(matches(v, actual.get(k)) for k, v in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(expected) == len(actual) and all(
            matches(x, y) for x, y in zip(expected, actual))
    return expected == actual


def definitions():
    for code, title, source, target, left, right in SPEC["links"]:
        yield "relation-types", dict(id=code, name=title, type="direct",
            source_object_type_id=source, target_object_type_id=target,
            mapping_rules=[dict(source_property=dict(name=left), target_property=dict(name=right))])
    for r in SPEC["rules"]:
        code, subject = r["id"], r["subject"]
        yield "object-types", dict(id=code, name=r["title"], kinds=["event"],
            event=dict(source="rule", subject=subject, severity="P2", handling_note=r["note"],
                       escalation=dict(after_hours=r["hours"], severity="P1")))
        yield "action-types", dict(id=code + "_check", name="识别" + r["title"], branch="main",
            action_type="add", object_type_id=subject, comment=r["note"],
            operation_config=dict(type="event", event_class=code, targets=dict(cypher=dict(query=r["query"]))),
            schedule=dict(type="CRON", expression=str({"request_missing":1, "order_missing":2, "arrival_shortfall":3}.get(code,0))+" 8 * * *", timezone="Asia/Shanghai"))


def create_definition(api, path, kind, spec):
    """A cold data source can fail the backend's trial query during rule creation."""
    for attempt in range(3):
        try:
            api(path, dict(entries=[spec]))
            return
        except RuntimeError as exc:
            # Never retry a malformed rule, permission error or unrelated write.
            if (kind != "action-types" or attempt == 2
                    or "trial: the Cypher query failed: BknBackend.Cypher.QueryFailed" not in str(exc)):
                raise
            time.sleep(2 ** (attempt + 1))
            if any(row["id"] == spec["id"] for row in api(path + "?limit=200")["entries"]):
                # The caller reads back and compares the complete definition.
                return


def install_monitor(api, kn, apply):
    root = "/api/bkn-backend/v1/knowledge-networks/" + kn
    known = {}
    for kind, spec in definitions():
        path = root + "/" + kind
        if kind not in known:
            known[kind] = {r["id"] for r in api(path + "?limit=200")["entries"]}
        if spec["id"] not in known[kind]:
            if not apply:
                raise ValueError("Missing monitoring definition " + spec["id"])
            create_definition(api, path, kind, spec)
        actual = api(path + "/" + spec["id"])["entries"][0]
        if not matches(spec, actual):
            raise ValueError("Monitoring definition conflict " + spec["id"] + " " +
                             str([k for k in spec if not matches(spec[k], actual.get(k))]))

    expected = {key + "_check" for key in EVENTS}
    path = root + "/action-schedules"
    for _ in range(15):
        jobs = [j for j in api(path + "?limit=100")["entries"] if j["action_type_id"] in expected]
        if (len(jobs) == len(expected) and {j["action_type_id"] for j in jobs} == expected
                and all(j["status"] == "active" for j in jobs)):
            break
        time.sleep(2)
    else:
        raise ValueError("Missing active risk checks")
    def results():
        return {c["event_type"]: c for c in api(root + "/rule-checks?limit=100")["entries"]}
    # Each procurement rule reads the same live BOM view. Start them serially.
    # A failed downstream query can leave no rule-check row. Retry recognition
    # only during initial provisioning, never an approval or a ledger action.
    for job in jobs:
        key = job["action_type_id"][:-6]
        before = results().get(key, {}).get("last_ok", 0) if apply else 0
        for attempt in range(2 if apply else 1):
            if apply:
                api(path + "/" + job["id"] + "/run", None, "POST")
            for _ in range(15 if attempt == 0 else 30):
                current = results().get(key, {})
                if current.get("status") == "ok" and current["last_ok"] > before:
                    break
                time.sleep(2)
            else:
                continue
            break
        else:
            raise RuntimeError("No fresh successful check for " + key)


def bind_arrival_view(api, kn, catalog, apply):
    """Bind only the view owned by this sample's discovered catalog."""
    table = "sh_arrival_watch"
    root = "/api/bkn-backend/v1/knowledge-networks/" + kn + "/object-types"
    vega = "/api/vega-backend/v1/resources"
    names = dict(alert_id="预警编号", stage="采购环节", fid="预测明细", bill="预测单号", product="产品编码", code="最早需用的风险物料",
                 need_date="倒排用料日", gap_qty="该项缺口", gaps="风险项数",
                 days_left="距用料日天数", reason="风险依据", finding="预警摘要")
    view, = [d for d in api(vega + "?catalog_id=" + catalog + "&limit=100")["entries"]
             if d["name"] == table and d["catalog_id"] == catalog]
    schema = api(vega + "/" + view["id"])["entries"][0]["schema_definition"]
    props = [dict(name=p["name"], display_name=names[p["name"]], type=p["type"],
                  mapped_field=dict(name=p["name"],type=p["type"])) for p in schema]
    if {p["name"] for p in props} != set(names):
        raise ValueError("物料到货预警视图字段不完整")
    obj = dict(id=table,name="逐级倒排物料到货风险",primary_keys=["alert_id"],
               display_key="finding",data_source=dict(type="resource",id=view["id"]),data_properties=props)
    if apply and not any(o["id"] == table for o in api(root+"?limit=200")["entries"]):
        api(root, dict(entries=[obj]))
    actual = api(root+"/"+table)["entries"][0]
    if actual["data_source"]["id"] != view["id"] or actual["primary_keys"] != obj["primary_keys"]:
        raise ValueError("物料到货预警绑定冲突")
