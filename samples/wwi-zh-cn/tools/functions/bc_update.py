@tool
def bc_update(confirm_no: str, due_date: str = "", remark: str = "") -> dict:
    """修改答复期限或备注。"""
    b = _bc(confirm_no)
    if not due_date and not remark: raise ValueError("至少填一项要修改的内容")
    if due_date:
        if b["confirm_status"] != "待答复": raise ValueError(f"{confirm_no} 已答复，不能再改答复期限")
        b["due_date"] = _due(due_date)
    if remark: b["remark"] = remark
    _save_bc(b)
    return {"confirm_no": confirm_no, "message": f"已修改 {confirm_no}"}
