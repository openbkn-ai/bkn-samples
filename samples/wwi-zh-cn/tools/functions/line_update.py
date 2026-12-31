@tool
def line_update(line_no: str, ordered_outers: float, change_reason: str) -> dict:
    """修改一行采购明细的订购箱数。"""
    po_no = line_no.rsplit("-", 1)[0]; po, lines = _po(po_no), _lines(po_no)
    l = next((x for x in lines if x["line_no"] == line_no), None)
    if not l: raise ValueError(f"明细 {line_no} 不存在")
    if po["po_status"] not in ("草稿", "待到货"): raise ValueError(f"{po_no} 是{po['po_status']}，不能修改")
    n, old = _outers(ordered_outers), int(l["ordered_outers"])
    if n < int(l["received_outers"]): raise ValueError(f"不能少于已收的 {l['received_outers']} 箱")
    if not (change_reason or "").strip(): raise ValueError("请填写修改原因")
    l.update(ordered_outers=n, line_amount=round(n * float(l["unit_price_per_outer"]), 2), change_reason=change_reason.strip())
    _put(PL, line_no, l); _save_po(po, lines)
    return {"line_no": line_no, "before": old, "after": n, "message": f"{line_no} 由 {old} 箱改为 {n} 箱"}
