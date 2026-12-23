"""Only the approved Workshop action can create the sample's simulated business record."""
import re
import datetime
from decimal import Decimal, ROUND_DOWN
from urllib.parse import quote
import bkn_osdk
from sandbox_sdk import tool


def require(condition, message):
    if not condition:
        raise ValueError(message)


def approval(task_id, event_id, key):
    task = bkn_osdk.call("/api/workshop/v1/tasks/" + task_id)
    require(task["id"] == task_id and re.fullmatch(UUID, task["app_id"]), "审批任务不匹配")
    app = "/api/workshop/v1/apps/" + task["app_id"]
    require(bkn_osdk.call(app)["kn"]["id"] == KN_ID, "知识网络不匹配")
    event = bkn_osdk.call(app + "/events/" + event_id)
    require(event["id"] == event_id and event["kn_id"] == KN_ID and event["event_type"] == EVENT_ID
            and event["object_type"] == SUBJECT and event["object_key"] == key
            and event["status"] == "verified", "请核实申请及关联对象")
    links = [link.get("handling_id") for link in event.get("tasks", []) if link["task_id"] == task_id]
    votes = [h for h in task.get("handlings") or [] if h["id"] in links and h["scope"] == [event_id]
             and h["status"] == "done" and h["strategy"] == DECISION
             and h.get("decided_by") and h.get("reason", "").strip()]
    require(len(votes) == 1, "须单独审批这份申请并填写审批意见")
    return event["detail"], votes[0]


def lookup(table, field, value, optional=False):
    query = dict(limit=2, need_total=True, condition={"field": field, "operation": "==",
                                                      "value": value, "value_from": "const"})
    payload = bkn_osdk.call("/api/ontology-query/v1/knowledge-networks/" + KN_ID + "/object-types/" + table,
                            method="POST", headers={"X-HTTP-Method-Override": "GET"}, body=query)
    records = payload["datas"]
    require(not payload.get("partial") and len(records) <= 1 and
            int(payload.get("total_count", len(records))) == len(records), "业务记录不唯一或查询不完整")
    if optional and not records:
        return None
    require(records and records[0][field] == value, "未找到对应记录")
    return records[0]


UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


@tool
def apply_simulation(record_key: str, event_id: str) -> dict:
    require(re.fullmatch(UUID + ":" + UUID, event_id), "请从已审批的申请执行")
    task_id, ref = event_id.split(":")
    detail, vote = approval(task_id, ref, record_key)
    previous = lookup(LEDGER, "business_key", record_key, True)
    if previous:
        require(previous["request_ref"] == ref, "此对象已有模拟执行结果，请先核对台账")
        return {"summary": "已执行，未重复写入 · " + previous["outcome"]}
    amount = Decimal(str(detail["amount"]))
    require(amount.is_finite() and amount > 0 and amount.as_tuple().exponent >= -2,
            "申请量应为正数，最多两位小数")
    require(detail.get("evidence", "").strip(), "请填写申请依据")
    row = simulate(record_key, amount)
    row.update(business_key=record_key, request_ref=ref, approved_amount=str(amount),
               decision_note=vote["reason"], approved_by=vote["decided_by"],
               executed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
    latest, now = approval(task_id, ref, record_key)
    require(now["id"] == vote["id"] and latest == detail, "申请或审批已变更")
    # One target document per source record. Retries never add the amount twice.
    bkn_osdk.call("/api/vega-backend/v1/resources/" + RID + "/data/" + quote(record_key, safe=""),
                  method="PUT", body=row)
    return {"summary": "模拟执行完成 · " + record_key + " · " + row["outcome"]}
