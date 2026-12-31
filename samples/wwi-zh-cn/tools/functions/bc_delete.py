@tool
def bc_delete(confirm_no: str) -> dict:
    """删除待答复的确认单。"""
    b = _bc(confirm_no)
    if b["confirm_status"] != "待答复": raise ValueError(f"{confirm_no} 已答复，要留作依据，不能删除")
    _delete(BC, [confirm_no])
    return {"confirm_no": confirm_no, "message": f"已删除 {confirm_no}"}
