@tool
def line_delete(line_no: str) -> dict:
    """删除草稿采购单里的一行明细。"""
    po_no = line_no.rsplit("-", 1)[0]; po, lines = _po(po_no), _lines(po_no)
    if not any(x["line_no"] == line_no for x in lines): raise ValueError(f"明细 {line_no} 不存在")
    if po["po_status"] != "草稿": raise ValueError(f"{po_no} 是{po['po_status']}，只有草稿可以删明细")
    _delete(PL, [line_no]); _save_po(po, [x for x in lines if x["line_no"] != line_no])
    return {"line_no": line_no, "message": f"已删除明细 {line_no}"}
