"""Record a date change request and send alert notices: the sample's stand-ins for the counterpart.

A real deployment sends the request to the supplier or customer and waits for their answer. The
sample approves it on submission: it writes one row into the date change order dataset with the
requested date as the approved date, and the original purchase or sales order is left unchanged.
An alert notice is only recorded in the Function result; no mail is sent.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fn import CannotCompute
from fn.kitplan import day
from managed_execution import OBJECT_ID_PREFIX

OT_CHANGE = f"{OBJECT_ID_PREFIX}datechange"
FORMS = ("采购改期申请", "订单交期变更")
APPROVED, EFFECTIVE = "已通过", "是"
APPROVER = "样例自动批准"
ZONE = timezone(timedelta(hours=8))


def _text(params: Mapping[str, Any], key: str) -> str:
    return str(params.get(key) or "").strip()


def _date(value: str, label: str) -> str:
    try:
        return date.fromisoformat(day(value)).isoformat()
    except ValueError as error:
        raise CannotCompute(f"{label}要是日期，如 2027-03-05：{value}") from error


def record_change(params: Mapping[str, Any], write: Callable[[str, dict], Any], *,
                  now: datetime | None = None) -> dict[str, Any]:
    """Write one approved date change for a purchase order line or a sales order."""
    form = _text(params, "form_type")
    if form not in FORMS:
        raise CannotCompute(f"表单类型只能是{'、'.join(FORMS)}")
    key, target = _text(params, "object_key"), _text(params, "object_type")
    if not key:
        raise CannotCompute("请提供单号")
    purchase = form == FORMS[0]
    part = _text(params, "item_code")
    if purchase and not part:
        raise CannotCompute("采购改期要提供物料编码，和单号一起定位采购订单行")
    requested = _date(_text(params, "new_value"), "新日期")
    old = _text(params, "old_value")
    old = _date(old, "原日期") if old else ""
    if requested == old:
        raise CannotCompute(f"新日期和原日期都是 {requested}，不用变更")
    moment = (now or datetime.now(ZONE)).astimezone(ZONE).replace(microsecond=0)
    change_id = f"DC-{moment:%Y%m%d%H%M%S}-{secrets.token_hex(2).upper()}"
    row = {
        "change_id": change_id, "change_type": form, "target_type": target,
        "material_number": part if purchase else "", "sales_order_id": "" if purchase else key, "bill_no": key,
        "partner_name": _text(params, "object_name"), "item_name": _text(params, "extra"),
        "field_name": _text(params, "field"), "old_date": old, "requested_date": requested, "approved_date": requested,
        "status": APPROVED, "effective": EFFECTIVE, "reason": _text(params, "reason"),
        "applicant": _text(params, "applicant"), "approver": APPROVER,
        "submitted_at": moment.isoformat(), "approved_at": moment.isoformat(),
    }
    row = {k: v for k, v in row.items() if v != ""}
    write(change_id, row)
    return {"action": "approved", "change": row,
            "note": "样例里提交即批准：已写入交期变更单，原单据不变。"}


def alert_notice(params: Mapping[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """Return the notice that would be sent; the sample records it and sends nothing."""
    to = [item.strip() for item in _text(params, "to").replace("；", ",").replace(";", ",").split(",") if item.strip()]
    if not to:
        raise CannotCompute("请提供收件人")
    alert = _text(params, "alert_type") or "告警"
    target = _text(params, "object_type") or "对象"
    subject = f"【{alert}】{target} {_text(params, 'object_key')} {_text(params, 'object_name')}".strip()
    body = "；".join(item for item in (_text(params, "extra"), _text(params, "note")) if item)
    moment = (now or datetime.now(ZONE)).astimezone(ZONE).replace(microsecond=0)
    return {"status": "已记录", "sent": False, "to": to, "subject": subject, "body": body,
            "recorded_at": moment.isoformat(), "note": "样例只记录告警，不真发邮件。"}


__all__ = ["APPROVED", "EFFECTIVE", "FORMS", "OT_CHANGE", "alert_notice", "record_change"]
