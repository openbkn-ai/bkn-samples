@tool
def po_update(po_no: str, expected_delivery_date: str = "", remark: str = "") -> dict:
    """修改采购单的预计到货日期或备注。"""
    po = _po(po_no)
    if po["po_status"] not in ("草稿", "待到货"): raise ValueError(f"{po_no} 是{po['po_status']}，不能修改")
    if not expected_delivery_date and not remark: raise ValueError("至少填一项要修改的内容")
    if expected_delivery_date: po["expected_delivery_date"] = _date(expected_delivery_date)
    if remark: po["remark"] = remark
    _save_po(po, _lines(po_no))
    return {"po_no": po_no, "message": f"已修改 {po_no}"}
