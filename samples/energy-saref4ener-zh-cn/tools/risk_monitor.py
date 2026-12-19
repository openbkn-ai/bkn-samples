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
            schedule=dict(type="CRON", expression="0 8 * * *", timezone="Asia/Shanghai"))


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
            api(path, dict(entries=[spec]))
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
    before = results() if apply else {}
    if apply:
        for job in jobs:
            api(path + "/" + job["id"] + "/run", None, "POST")
    for _ in range(30):
        current = results()
        if all(current.get(k, {}).get("status") == "ok" and
               current[k]["last_ok"] > before.get(k, {}).get("last_ok", 0) for k in EVENTS):
            return
        time.sleep(2)
    raise RuntimeError("Risk checks did not complete successfully")
