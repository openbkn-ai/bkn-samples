"""采购与积压函数共用的读写与校验，安装时拼在每个函数前面。"""
from datetime import datetime, timezone, timedelta
import bkn_osdk
BASE_DATE = "2026-12-29"
STALE_BEFORE = "2026-10-01"  # 下单日期早于这一天的未拣完订单算历史积压，与网络里的口径一致
V = "/api/vega-backend/v1/resources"
# 数据资源编号，安装时换成本次安装的编号。
PO, PL, BC = "wwi_dataset_purchase_order", "wwi_dataset_purchase_order_line", "wwi_dataset_backlog_confirmation"
ITEM, SUP, CU = "wwi_resource_stock_item_supply", "wwi_resource_suppliers", "wwi_resource_customers"
SO, SL = "wwi_resource_orders", "wwi_resource_order_lines"


def _query(rid, **eq):
    cond = [{"field": k, "operation": "==", "value": v, "value_from": "const"} for k, v in eq.items()]
    body = {"paging": {"limit": 10000}, "filter_condition": cond[0] if len(cond) == 1 else {"operation": "and", "sub_conditions": cond}}
    r = bkn_osdk.call(f"{V}/{rid}/data", method="POST", body=body, headers={"X-HTTP-Method-Override": "GET"})
    return [{k: v for k, v in e.items() if k not in ("_id", "_score")} for e in r.get("entries", [])]


def _put(rid, key, row): bkn_osdk.call(f"{V}/{rid}/data/{key}", method="PUT", body=row)


def _delete(rid, keys): bkn_osdk.call(f"{V}/{rid}/data/{','.join(keys)}", method="DELETE")


def _now(): return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _po(po_no):
    r = _query(PO, po_no=po_no)
    if not r: raise ValueError(f"采购单 {po_no} 不存在")
    return r[0]


def _lines(po_no): return _query(PL, po_no=po_no)


def _item(i):
    r = _query(ITEM, stock_item_id=int(i))
    if not r: raise ValueError(f"商品 {int(i)} 不存在")
    return r[0]


def _date(s):
    d = str(s)[:10]; datetime.strptime(d, "%Y-%m-%d")
    if d < BASE_DATE: raise ValueError(f"预计到货日期不能早于 {BASE_DATE}")
    return d


def _outers(n):
    if float(n) != int(float(n)) or int(float(n)) <= 0: raise ValueError("订购箱数必须是大于 0 的整数")
    return int(float(n))


def _price(item_id):
    # 每箱单价 = 最近成本价 × 每箱件数；227 个商品的最近一次采购价都等于它。
    item = _item(item_id)
    return round(float(item["last_cost_price"]) * int(item["quantity_per_outer"]), 2)


def _save_po(po, lines):
    if not po.get("purchase_order_id"):  # 新单也带上关联用的编号
        s = _query(SUP, supplier_id=int(po["supplier_id"]))[0]
        po.update(purchase_order_id=int(po["po_no"][2:]), delivery_method_id=s["delivery_method_id"], contact_person_id=s["primary_contact_person_id"])
    po.update(line_count=len(lines), total_amount=round(sum(float(l["line_amount"]) for l in lines), 2), updated_at=_now())
    _put(PO, po["po_no"], po)


def _new_line(po, item_id, outers, lines):
    item = _item(item_id)
    if int(item["supplier_id"]) != int(po["supplier_id"]): raise ValueError(f"商品 {int(item_id)} 不由供应商 {po['supplier_id']} 供货")
    if any(int(l["stock_item_id"]) == int(item_id) for l in lines): raise ValueError(f"采购单里已有商品 {int(item_id)}，请直接修改箱数")
    n, price = _outers(outers), _price(item_id)
    seq = max([int(l["line_no"].rsplit("-", 1)[1]) for l in lines] or [0]) + 1
    l = {"line_no": f"{po['po_no']}-{seq}", "po_no": po["po_no"], "stock_item_id": int(item_id), "ordered_outers": n, "received_outers": 0,
         "unit_price_per_outer": price, "line_amount": round(n * price, 2), "line_status": po["po_status"], "change_reason": ""}
    l["package_type_id"] = item["outer_package_id"]
    _put(PL, l["line_no"], l); return l


def _bc(no):
    r = _query(BC, confirm_no=no)
    if not r: raise ValueError(f"积压确认单 {no} 不存在")
    return r[0]


def _backlog(item_id, customer_id):
    old = {int(o["order_id"]) for o in _query(SO, customer_id=int(customer_id)) if str(o["order_date"])[:10] < STALE_BEFORE}
    q = [int(l["quantity"]) for l in _query(SL, stock_item_id=int(item_id), line_status="未拣完") if int(l["order_id"]) in old]
    return len(q), sum(q)


def _save_bc(b): b["updated_at"] = _now(); _put(BC, b["confirm_no"], b)


def _due(s):
    d = str(s)[:10]; datetime.strptime(d, "%Y-%m-%d")
    if d < BASE_DATE: raise ValueError(f"答复期限不能早于 {BASE_DATE}")
    return d
