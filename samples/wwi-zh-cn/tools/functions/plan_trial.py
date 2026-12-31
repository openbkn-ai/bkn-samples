@tool
def plan_trial(asOf: str = "", params: dict = None, inputs: dict = None) -> dict:
    """逐行试算在途采购明细的应订箱数。"""
    p, d = params or {}, inputs or {}
    rate = float(p.get("keep_rate") or 0) / 100; use = p.get("use_reply") == "计入"
    item = {int(i["stock_item_id"]): i for i in d.get("items", [])}
    done, keep = {}, {}
    for b in d.get("replies", []) if use else []:
        if b["confirm_status"] != "已答复": continue
        k = int(b["stock_item_id"]); done[k] = done.get(k, 0) + int(b["backlog_qty"]); keep[k] = keep.get(k, 0) + int(b["confirmed_qty"])
    rows = []
    for l in d.get("lines", []):
        k = int(l["stock_item_id"]); i = item.get(k)
        if not i: continue
        stale = int(i["stale_demand_qty"])
        kept = keep.get(k, 0) + round((stale - done.get(k, 0)) * rate)   # 已答复的按答复，其余按假设
        need = int(i["effective_demand_qty"]) + kept
        outers = max(0, -((int(i["quantity_on_hand"]) - need) // int(i["quantity_per_outer"])))
        price, now = float(l["unit_price_per_outer"]), int(float(l["ordered_outers"]))
        over = max(0, now - outers)
        rows.append({"line_no": l["line_no"], "item_name": i["stock_item_name"], "kept_qty": kept, "need_qty": need, "ordered": now, "required": outers,
                     "over": over, "required_amount": round(outers * price, 2), "over_amount": round(over * price, 2)})
    return {"rows": rows}
