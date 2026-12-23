"""Read-only acceptance of a Workshop sample after an approved simulated action.

Supply the original alert and the request event ID from the execution ledger.
Does not trigger checks, acknowledge events, or issue an approval.
"""
import argparse
import json
import os
from urllib.parse import quote
from urllib.request import Request, urlopen


# Network -> (detected risk, expected action, daily rule count)
CASES = {
    "supply_ontology_hand": ("booking_pending", "sh_first_request_apply", 5),
    "energy_saref4ener_zh_cn": ("response_shortfall", "dispatch_reserve_apply", 2),
    "financial_fibo_zh_cn": ("issuer_excess", "portfolio_adjust_apply", 2),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(get, app_id, risk_id, request_id):
    app = "/api/workshop/v1/apps/" + quote(app_id, safe="")
    info = get(app)
    require(info["status"] == "published", "Expected a published sample app")
    network = info["kn"]["id"]
    risk_type, action, count = CASES[network]
    root = "/api/bkn-backend/v1/knowledge-networks/" + network
    checks = {c["event_type"]: c for c in get(root + "/rule-checks?limit=100")["entries"]}
    jobs = [j for j in get(root + "/action-schedules?limit=100")["entries"]
            if j["action_type_id"].endswith("_check")]
    require(len(jobs) == count == len({j["action_type_id"] for j in jobs}), "Unexpected check count")
    for job in jobs:
        key = job["action_type_id"][:-6]
        minute = {"request_missing": 1, "order_missing": 2, "arrival_shortfall": 3}.get(key, 0)
        require(job["status"] == "active" and
                job["cron_expression"] == f"CRON_TZ=Asia/Shanghai {minute} 8 * * *",
                f"Inactive or unexpected daily schedule for {key}")
        require(checks.get(key, {}).get("status") == "ok", f"No successful check for {key}")
    risk = get(app + "/events/" + quote(risk_id, safe=""))
    request = get(app + "/events/" + quote(request_id, safe=""))
    subject = risk["object_key"]
    require(risk["event_type"] == risk_type and risk["status"] == "closed" and risk["ended_at"],
            "Original risk was not resolved")
    require(any(item["action"] == "recovered" and item["actor_type"] == "rule"
                and item["time"] == risk["ended_at"] for item in risk["history"]),
            "Expected recovery by the rule, not a manual closure")
    require(request["object_key"] == subject and request["object_type"] == risk["object_type"],
            "The request concerns another business object")
    require(len(request["tasks"]) == 1, "Expected one approval task")
    task = get("/api/workshop/v1/tasks/" + quote(request["tasks"][0]["task_id"], safe=""))
    require(task["status"] == "closed", "Task is still open")
    completed = [h for h in task["handlings"] if h["status"] == "done" and h["decided_by"]
                 and h["execution"]["action"] == action and h["time"] <= risk["ended_at"]]
    require(len(completed) == 1, "Expected one completed action before recovery")
    results = completed[0]["execution"]["results"]
    require(len(results) == 1 and results[0]["key"] == subject and results[0]["status"] == "done",
            "Execution receipt not found for this object")
    return dict(network=network, subject=subject, task=task["id"], action=action,
                recovered=risk["ended_at"], checks={k: c["hits"] for k, c in checks.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base-url", "app", "risk", "request"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    token = os.environ["OPENBKN_TOKEN"]

    def get(path):
        request = Request(args.base_url.rstrip("/") + path, headers={"Authorization": "Bearer " + token})
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    print(json.dumps(verify(get, args.app, args.risk, args.request), ensure_ascii=False))


if __name__ == "__main__":
    main()
