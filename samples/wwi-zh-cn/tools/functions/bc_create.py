@tool
def bc_create(stock_item_id: float, customer_id: float, due_date: str, remark: str = "") -> dict:
    """新建一张积压确认单，状态为待答复。"""
    due, item = _due(due_date), _item(stock_item_id)
    if not _query(CU, customer_id=int(customer_id)): raise ValueError(f"客户 {int(customer_id)} 不存在")
    for b in _query(BC, stock_item_id=int(stock_item_id), customer_id=int(customer_id)):
        raise ValueError(f"这位客户的这种商品已有确认单 {b['confirm_no']}，请直接修改或登记答复")
    n, qty = _backlog(stock_item_id, customer_id)
    if not qty: raise ValueError("这位客户的这种商品没有历史积压，无需确认")
    r = bkn_osdk.call(f"{V}/{BC}/data", method="POST", body={"paging": {"limit": 1}, "sort": [{"field": "confirm_no", "direction": "desc"}]}, headers={"X-HTTP-Method-Override": "GET"})
    last = int(r["entries"][0]["confirm_no"][2:]) if r.get("entries") else 0
    no = f"BC{last + 1:04d}"
    _save_bc({"confirm_no": no, "stock_item_id": int(stock_item_id), "customer_id": int(customer_id), "backlog_lines": n, "backlog_qty": qty, "confirm_status": "待答复",
              "customer_reply": "尚未答复", "confirmed_qty": 0, "created_date": BASE_DATE, "due_date": due, "reply_date": None, "remark": remark or ""})
    return {"confirm_no": no, "backlog_qty": qty, "message": f"已新建 {no}，涉及 {n} 行积压订单，共 {qty} 件"}
