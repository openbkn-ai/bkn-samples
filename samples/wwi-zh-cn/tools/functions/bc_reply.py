@tool
def bc_reply(confirm_no: str, confirmed_qty: float, remark: str = "") -> dict:
    """登记客户仍需要的数量。"""
    b = _bc(confirm_no); total = int(b["backlog_qty"])
    if float(confirmed_qty) != int(float(confirmed_qty)) or not 0 <= int(float(confirmed_qty)) <= total: raise ValueError(f"仍需数量必须是 0 到 {total} 的整数")
    n = int(float(confirmed_qty))
    b.update(confirmed_qty=n, confirm_status="已答复", reply_date=BASE_DATE, customer_reply="不再需要" if n == 0 else "全部仍需要" if n == total else "部分需要")
    if remark: b["remark"] = remark
    _save_bc(b)
    return {"confirm_no": confirm_no, "customer_reply": b["customer_reply"], "message": f"{confirm_no} 已登记：{b['customer_reply']}，仍需 {n} 件"}
