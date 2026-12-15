"""Import and query the sample through standard OpenBKN CLI APIs."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KN = "team_planning"
sys.path.insert(0,str(ROOT/"tools"))
import scheduling,setup_metrics,ownership_receipt,coordination
from register import register


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cli(*args):
    import time
    for attempt in range(16):
        result = subprocess.run(["openbkn", "--json", *args], capture_output=True, text=True)
        if result.returncode==0 or "Proxy.SyncPending" not in result.stderr or args[:3]!=("bkn","object-type","query"):
            break
        time.sleep(2)
    if result.returncode:
        raise RuntimeError("API failure "+str(args[:2])+" "+(result.stderr or result.stdout)[:350])
    return json.loads(result.stdout) if result.stdout.strip() else {}


def api(path, body=None, method=None):
    args=["call", "-X", method or ("POST" if body is not None else "GET"), path]
    if body is not None:
        args.extend(["-d",json.dumps(body,ensure_ascii=False)])
    return cli(*args)


def entries(value):
    if isinstance(value, list):
        return value
    for key in ("entries", "datas", "data", "instances"):
        if isinstance(value.get(key), list):
            return value[key]
    raise ValueError("missing result entries")


def main():
    payload = json.loads(Path(os.environ["BKN_SAMPLE_INPUT"]).read_text())
    require(payload["sample"] == "team-planning", "unexpected sample")
    require(payload["knowledgeNetwork"]["id"] == KN, "unexpected network")
    require(payload["database"]["name"] == KN, "unexpected database")
    professional = payload.get("edition") != "community"
    tags = {"bkn-samples", "bkn-sample-team-planning", "bkn-samples-version-" + payload["version"].replace(".", "-")}
    if sys.argv[1] == "install":
        receipt = os.environ.get("BKN_SAMPLE_RECEIPT")
        if receipt and not Path(receipt).exists():
            Path(receipt).write_text(json.dumps({"toolboxes":[],"skills":[]}))
        resources = entries(cli("vega", "resource", "list", "--catalog-id", payload["catalog"]["id"], "--category", "table", "--limit", "100"))
        source = json.loads((ROOT / "kn/team_planning.json").read_text())
        source["tags"] = sorted(tags)
        for obj in source["object_types"]:
            matches = [r for r in resources if r["name"].rsplit(".", 1)[-1] == obj["id"]]
            require(len(matches) == 1, "missing or ambiguous data resource")
            source_id = matches[0]["id"]
            obj["data_source"] = {"type": "resource", "id": source_id, "name": matches[0]["name"]}
        existing = subprocess.run(["openbkn", "--json", "bkn", "get", KN], capture_output=True, text=True)
        if existing.returncode == 0:
            current = json.loads(existing.stdout)
            require(tags <= set(current.get("tags", [])), "knowledge network ownership conflict")
            for obj in source["object_types"]:
                found = cli("bkn", "object-type", "get", KN, obj["id"])
                found = entries(found)[0] if isinstance(found, list) or (isinstance(found, dict) and "entries" in found) else found
                require(found["data_source"]["id"] == obj["data_source"]["id"], "knowledge network binding conflict")
        else:
            require("404" in existing.stderr + existing.stdout, "cannot confirm that knowledge network is absent")
            cli("call", "-X", "POST", "/api/bkn-backend/v1/knowledge-networks",
                "-d", json.dumps(source, ensure_ascii=False))
        if professional:
            setup_metrics.run({"openbkn":{"kn_id":KN}})
            box_id=register(cli,ROOT)
            coordination.install(api)
            coordination.register_reviews(api,ROOT,box_id)
            scheduling.run(payload['catalog']['id'])
            coordination.refresh(api)
        checks = [{"name":"network-import","ok":True}]
    elif sys.argv[1]=="verify":
        for table,count in {'tp_dept': 4, 'tp_role': 8, 'tp_kind': 5, 'tp_skill': 8, 'tp_ability': 12, 'tp_member': 32, 'tp_expert': 42, 'tp_project': 12, 'tp_task': 100, 'tp_assignment': 102, 'tp_edge': 108, 'tp_event': 55}.items():
            rows=entries(cli("bkn","object-type","query",KN,table,"--body",'{"limit":200}'))
            require(len(rows)==count,"unexpected count "+table)
            if table=="tp_task":require(sum(int(x["risky"]) for x in rows)==8,"risk mismatch")
        expected={r["id"] for r in json.loads((ROOT/"kn/team_planning.json").read_text())["relation_types"]}
        if professional:
            expected.update(code+"_subject" for code in ("tp_delivery_risk","tp_calendar_review","tp_first_request"))
        require(expected <= {r["id"] for r in entries(api(coordination.ROOT+"/relation-types?limit=100"))},"relationship mismatch")
        checks = [{"name": "project-task-links", "ok": True}]
        if professional:
            scheduling.run(payload["catalog"]["id"], verify=True)
            coordination.verify(api)
            checks.append({"name": "event-action-links", "ok": True})
    else:
        raise ValueError("expected install or verify")
    result = {"ok": True, "stage": "platform-" + sys.argv[1],
              "resources": {"catalogId": payload["catalog"]["id"], "knowledgeNetworkId": KN,
                            "ownedExecution": ownership_receipt.read()},
              "checks": checks, "degrade": [], "message": ""}
    Path(os.environ["BKN_SAMPLE_OUTPUT"]).write_text(json.dumps(result, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
