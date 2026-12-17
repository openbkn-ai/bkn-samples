from datetime import datetime, timedelta, timezone

import pytest

from date_change import alert_notice, record_change
from fn import CannotCompute

NOW = datetime(2027, 2, 25, 10, 30, 0, tzinfo=timezone(timedelta(hours=8)))
PO = {"form_type": "采购改期申请", "object_type": "采购订单", "object_key": "CGDD001", "item_code": "M-1",
      "object_name": "供应商甲", "extra": "电机", "field": "交货日期", "old_value": "2027-03-01",
      "new_value": "2027-03-05", "reason": "供应商产能", "applicant": "朱杰倩"}


def test_purchase_reschedule_is_approved_and_written_by_line():
    writes = []
    result = record_change(PO, lambda key, row: writes.append((key, row)), now=NOW)
    key, row = writes[0]
    assert key == row["change_id"] and key.startswith("DC-20270225103000-")
    assert row["bill_no"] == "CGDD001" and row["material_number"] == "M-1" and "sales_order_id" not in row
    assert row["approved_date"] == row["requested_date"] == "2027-03-05" and row["status"] == "已通过"
    assert row["approved_at"] == "2027-02-25T10:30:00+08:00" and result["change"] == row


def test_sales_promise_change_is_keyed_by_order():
    params = {**PO, "form_type": "订单交期变更", "object_type": "销售订单", "object_key": "SO-1", "item_code": "",
              "field": "承诺交期", "old_value": "2027-03-01T00:00:00+08:00", "qty": 10, "done_qty": 2}
    writes = []
    record_change(params, lambda key, row: writes.append(row), now=NOW)
    assert writes[0]["sales_order_id"] == "SO-1" and "material_number" not in writes[0]
    assert writes[0]["old_date"] == "2027-03-01"


@pytest.mark.parametrize("change", [{"form_type": "退货"}, {"object_key": ""}, {"item_code": ""},
                                    {"new_value": "下周"}, {"new_value": "2027-02-30"}, {"new_value": "2027-03-01"}])
def test_bad_requests_write_nothing(change):
    writes = []
    with pytest.raises(CannotCompute):
        record_change({**PO, **change}, lambda key, row: writes.append(row), now=NOW)
    assert writes == []


def test_alert_needs_a_recipient_and_sends_nothing():
    with pytest.raises(CannotCompute):
        alert_notice({"alert_type": "逾期"})
    notice = alert_notice({"to": "a@x.com；b@x.com", "alert_type": "逾期未入库", "object_type": "采购订单",
                           "object_key": "CGDD001", "object_name": "供应商甲", "note": "请催货"}, now=NOW)
    assert notice["to"] == ["a@x.com", "b@x.com"] and notice["sent"] is False
    assert notice["subject"] == "【逾期未入库】采购订单 CGDD001 供应商甲" and notice["body"] == "请催货"
