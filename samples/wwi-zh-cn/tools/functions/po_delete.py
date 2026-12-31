@tool
def po_delete(po_no: str) -> dict:
    """删除草稿采购单和它的明细。"""
    po, lines = _po(po_no), _lines(po_no)
    if po["po_status"] != "草稿": raise ValueError(f"{po_no} 是{po['po_status']}，只有草稿可以删除")
    if lines: _delete(PL, [l["line_no"] for l in lines])
    _delete(PO, [po_no])
    return {"po_no": po_no, "message": f"已删除 {po_no} 和 {len(lines)} 行明细"}
