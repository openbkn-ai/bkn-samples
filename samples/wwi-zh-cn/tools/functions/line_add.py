@tool
def line_add(po_no: str, stock_item_id: float, ordered_outers: float) -> dict:
    """给草稿采购单加一行商品。"""
    po, lines = _po(po_no), _lines(po_no)
    if po["po_status"] != "草稿": raise ValueError(f"{po_no} 是{po['po_status']}，只有草稿可以加明细")
    line = _new_line(po, stock_item_id, ordered_outers, lines)
    _save_po(po, lines + [line])
    return {"line_no": line["line_no"], "message": f"已新增明细 {line['line_no']}"}
