@tool
def po_create(stock_item_id: float, ordered_outers: float, expected_delivery_date: str, remark: str = "") -> dict:
    """新建一张草稿采购单，带一行明细。"""
    item, due = _item(stock_item_id), _date(expected_delivery_date); _outers(ordered_outers); _price(stock_item_id)
    r = bkn_osdk.call(f"{V}/{PO}/data", method="POST", body={"paging": {"limit": 1}, "sort": [{"field": "po_no", "direction": "desc"}]}, headers={"X-HTTP-Method-Override": "GET"})
    no = f"PO{int(r['entries'][0]['po_no'][2:]) + 1:05d}"
    po = {"po_no": no, "supplier_id": int(item["supplier_id"]), "order_date": BASE_DATE, "expected_delivery_date": due, "po_status": "草稿", "supplier_reference": "", "remark": remark or ""}
    line = _new_line(po, stock_item_id, ordered_outers, [])
    _save_po(po, [line])
    return {"po_no": no, "total_amount": po["total_amount"], "message": f"已新建草稿采购单 {no}"}
