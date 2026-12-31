@tool
def po_submit(po_no: str) -> dict:
    """把草稿采购单转为待到货。"""
    po, lines = _po(po_no), _lines(po_no)
    if po["po_status"] != "草稿": raise ValueError(f"{po_no} 是{po['po_status']}，只有草稿可以下单")
    if not lines: raise ValueError(f"{po_no} 没有明细，不能下单")
    for l in lines: l["line_status"] = "待到货"; _put(PL, l["line_no"], l)
    po["po_status"] = "待到货"; _save_po(po, lines)
    return {"po_no": po_no, "message": f"{po_no} 已下单"}
