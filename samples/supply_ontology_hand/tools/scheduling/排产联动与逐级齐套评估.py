
import base64
import io
import sys
import tempfile
import zipfile
_PACKED_RULE = '__SOURCE_ARCHIVE__'
_rule_dir = tempfile.mkdtemp(prefix="pmc_kit_tree_")
with zipfile.ZipFile(io.BytesIO(base64.b64decode(_PACKED_RULE))) as _modules:
    _modules.extractall(_rule_dir)
sys.path.insert(0, _rule_dir)

"""Create a Workshop task tree from the hand sample's installed kit rule.

The tool wrapper imports the source archive of the installed read-only 齐套检查
function. Optional bookings constrain the root window, without any production-plan API calls.
"""


import json
from collections import defaultdict
from decimal import Decimal
from graphlib import TopologicalSorter
from datetime import date, timedelta
from typing import Any

from fn.kitrules import prepare
from fn.planning import is_open_po
from managed_execution import KN_ID
from schedule_rules import FIELDS, OT_MATERIAL, OT_FORECAST, _facts, _reader

OT_BOM = f"{KN_ID}_bom"
MAX_RESULT_ROWS = 5000

def day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def payload(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def match_windows(forecasts, bookings):
    """Accept one complete booking per demand. Never spread an order across products."""
    grouped = defaultdict(list)
    for f in forecasts:
        grouped[f["billno"], f["material_number"]].append(f)
    matched = {}
    for (bill, product), demands in grouped.items():
        options = [r for r in bookings if r.get("bill_no")==bill
                   and r.get("product_code") in (None, "", product) and r.get("plan_status")!="已取消"]
        if not options:
            continue
        row = options[0]
        start, end = day(row.get("planned_start")), day(row.get("planned_finish"))
        error = ""
        if len(options)!=1 or len(demands)!=1 or not row.get("product_code"):
            error = "整单、拆单或重复需求无法唯一匹配，请核实分批关系"
        elif not row.get("line_code") or not start or not end or end<start:
            error = "资源或排产起止日期缺失、顺序异常"
        elif row.get("quantity") not in (None,"") and Decimal(str(row["quantity"])) != Decimal(str(demands[0]["qty"])):
            error = "排产数量与需求不一致，请核实分批数量"
        elif row.get("quantity") in (None,"") and row.get("plan_id"):
            error = "已有计划缺少排产数量，请核实"
        matched[bill, product] = {"error":error} if error else {
            "start":str(start), "end":str(end), "resource":row["line_code"],
            "plan_id":row.get("plan_id") or "", "quantity":row.get("quantity"),
            "origin":"有效计划或其方案调整" if row.get("plan_id") else "新建试排，按该行整量评估"}
    return matched


def build_rows(forecasts, rows, materials, business_date, params, trial, windows=None):
    facts = prepare(rows, business_date)
    plan = facts["plan"]
    today = day(business_date)
    buffer = params["bufferDays"]
    stock = plan.pool()
    products = {r["material_number"] for r in forecasts}
    # Identify only orders that actually consumed the material.
    from fn.planning import unshipped
    reserved={}
    for order in plan.backlog_orders:
        product=order.get("product_code")
        if product not in products or (product,0,product) not in plan.templates: continue
        before=dict(stock)
        plan.allocate(stock,product,unshipped(order))
        for code,amount in before.items():
            if stock[code]<amount:
                reserved.setdefault(code,order.get("sales_order_id") or "")
    arrivals = defaultdict(list)
    for eta, code, qty, po, entry in facts["arrivals"]:
        arrivals[code].append([day(eta), qty, po, entry])
    nodes, by_code, parents, roots = [], defaultdict(list), defaultdict(set), []
    one = timedelta(days=1)

    def create(f, code, identity, parent=None, usage=1, level=0):
        if len(nodes) >= MAX_RESULT_ROWS or level > 100:
            raise ValueError("任务树超出单次计算范围，请缩小范围或核对 BOM 循环。")
        product = f["material_number"]
        mat = materials.get(code, {})
        data = {"product":product, "bill":f["billno"], "as_of":business_date,
                "target":str(day(f.get("startdate")) or ""), "data_gaps":[],
                "attribute":mat.get("materialattr",""), "assessment":"逐级倒排"}
        title = mat.get("material_name") or (f.get("material_name") if not parent else None) or code
        node = {"id":identity,"parent":parent,"code":code,"d":data,"name":title,
                "children":[],"usage":Decimal(str(usage)), "f":f}
        nodes.append(node)
        if parent:
            parent["children"].append(node)
            parents[code].add(parent["code"])
            data["material"]=code
        else:
            roots.append(node)
        by_code[code].append(node)
        for i, (item,) in enumerate(plan._positions(product, level, code, False)):
            child=str(item["material_code"])
            create(f, child, f"{identity}/{item.get('seq_no') or i}:{i}:{child}",node,item["standard_usage"],level+1)
        return node

    for f in forecasts:
        create(f,f["material_number"],f"{f['billno']}/{f['id']}")
    # A material can occur at multiple depths. Collect all parent net requirements
    # before allocating its inventory, and consume each PO line at most once.
    sequence=list(TopologicalSorter({c:parents[c] for c in by_code}).static_order())
    for code in sequence:
        group=by_code[code]
        for n in group:
            d, p, f = n["d"], n["parent"], n["f"]
            n["issue"]=False
            n["unknown"]=False
            n["make"]=Decimal(0)
            n["qty"]=p["make"]*n["usage"] if p else Decimal(str(f["qty"]))
            n["when"]=p["start"] if p else day(d["target"])
            n["start"]=None
            n["ready"]=None
            if n["qty"]<0:
                raise ValueError(f"{code} 需求量为负，请检查用量")
        group.sort(key=lambda n:(n["when"] or date.max,n["d"]["product"],n["id"]))
        for n in group:
            d, p, qty, need=n["d"],n["parent"],n["qty"],n["when"]
            d.update(need=float(qty),need_by=str(need or ""),allocated=0)
            if not qty:
                d["readiness_basis"]="上级已覆盖或无新增需求，本层无需备料"
                continue
            if not need or (not p and (n["f"].get("closestatus_title")=="已关闭" or
                                      (d["bill"],code) in facts["started"])):
                n["unknown"]=True
                d["data_gaps"].append("需求关闭、已有工单领料或缺交期，核对剩余需求与实绩")
                continue
            used=min(max(stock[code],Decimal(0)),qty) if p else Decimal(0)
            stock[code]-=used
            left=qty-used
            d["stock_qty"]=float(used)
            d["po_lines"]=[]
            available=today
            if p:
                for a in arrivals[code]:
                    if a[0]>need or not left: break
                    take=min(left,a[1])
                    if take<=0: continue
                    a[1]-=take
                    left-=take
                    available=max(available,a[0])
                    d["po_lines"].append(f"{a[2]} / {a[3]} · {a[0]} · {float(take):g}")
            d["allocated"]=float(qty-left)
            d["inbound_qty"]=float(qty-used-left)
            if not left:
                n["ready"]=available
                d["readiness_basis"]="按期在途覆盖，待收货确认" if d["po_lines"] else "可分配库存覆盖"
                continue
            if not p or (n["children"] and d["attribute"] in ("自制","委外")):
                mat=materials.get(code,{})
                lead=mat.get("product_fixedleadtime")
                basis="物料生产固定提前期"
                if not p and params.get("productionDays"):
                    lead=params["productionDays"]
                    basis="方案覆盖总装工期"
                if d["attribute"]=="委外":
                    basis="委外暂按生产固定提前期，待核实加工及运输周期"
                    d["data_gaps"].append(basis)
                if not n["children"] or not lead or not str(lead).isdigit() or not 1<=int(lead)<=365:
                    n["unknown"]=True
                    d["data_gaps"].append("缺完整 BOM 或有效生产工期，不能推定齐套")
                    continue
                days=int(lead)
                finish=need-one if p else need-timedelta(days=buffer)
                n["start"]=finish-timedelta(days=days-1)
                n["make"]=left
                d.update(make_qty=float(left),lead_basis=basis,
                         trial_window={"start":str(n["start"]),"end":str(finish)},
                         assumptions={"production_days":days,"buffer_days":0 if p else buffer})
                booking = (windows or {}).get((d["bill"], code)) if not p else None
                if booking and booking.get("error"):
                    d["data_gaps"].append(booking["error"])
                    d["booking_error"]=booking["error"]
                    d["assessment"]="排产待核实，暂按目标倒排"
                elif booking:
                    d["booking"]=booking
                    d["assessment"]="按排产开工日联合核算"
                    n["start"]=day(booking["start"])
                    n["booked_finish"]=day(booking["end"])
                    d["finish_delta"]=(n["booked_finish"]-finish).days
                    if (n["booked_finish"]-n["start"]).days+1<days:
                        d["data_gaps"].append("排产短于制造工期，交期仍按最短制造工期测算，需重新确认资源")
                        d["window_short"]=True
                d["child_need"]=str(n["start"])
                if not p:d["need_by"]=d["child_need"]
                d["readiness_basis"]=f"{basis} {days} 天，子件须在 {n['start']} 开工前齐套"
                continue
            if d["attribute"] not in ("外购","委外"):
                n["unknown"]=True
                d["data_gaps"].append("供给方式或下级 BOM 未确认")
                continue
            n["issue"]=True
            d["gap"]=float(left)
            d["cause"]="可分配库存及按期到货不足"
            n["left"]=left
        # Late receipts remaining after all on-time allocations are only a projection.
        for n in group:
            if not n["issue"]:continue
            d=n["d"]
            uncovered=n["left"]
            ref=None
            for a in arrivals[code]:
                if a[0]<=n["when"] or a[1]<=0:continue
                take=min(uncovered,a[1])
                a[1]-=take
                uncovered-=take
                ref=(a[2],a[3])
                d["po_lines"].append(f"{a[2]} / {a[3]} · {a[0]} · 延后 {float(take):g}")
                if not uncovered:
                    n["ready"]=a[0]
                    d["cause"]="采购到货晚于父件用料日"
                    break
            if not ref and facts["overdue"].get(code):
                ref=facts["overdue"][code][0]
                d["cause"]="在途已逾期，须核实到货"
            order=reserved.get(code,"")
            po,entry=ref or ("","")
            e={"purchase_order":po, "purchase_entry":entry, "sales_order":order,
               "ready_is_estimate":bool(uncovered)}
            if trial and entry==trial["entry"]:
                e.update(original_arrival=trial["from"],simulated_arrival=trial["to"])
            d["evidence"]=e
            n["unknown"]=bool(uncovered)

    # Forward pass: child output is available the morning after completion.
    for n in reversed(nodes):
        d=n["d"]
        children=[x for x in n["children"] if x["qty"]]
        d["dependencies"]=[x["id"] for x in children]
        d["predecessors"]=[x["id"] for x in children if x["risk"]]
        if n["make"]:
            n["unknown"]=any(x["unknown"] for x in children) or bool(d.get("booking_error"))
            first=max([today,n["start"]]+[x["ready"] for x in children if x["ready"]])
            end=first+timedelta(days=d["assumptions"]["production_days"]-1)
            if "booked_finish" in n:
                # A late kit does not guarantee the original line is still free.
                end=max(end,n["booked_finish"])
                d["slot_missed"]=first>n["start"] or end>n["booked_finish"]
                d["delivery_floor"]=str(end+timedelta(days=buffer))
            n["ready"]=end+one if n["parent"] else end+timedelta(days=buffer)
            d["kit_date"]="" if n["unknown"] else str(max([today]+[x["ready"] for x in children if x["ready"]]))
        late=(n["ready"]-n["when"]).days if n["ready"] and n["when"] else 0
        n["risk"]=n["issue"] or n["unknown"] or late>0 or bool(d["predecessors"])
        if n["parent"]:
            d["ready"]=str(n["ready"]) if n["ready"] and not n["unknown"] else ""
            n["status"]=("缺料" if n["issue"] else "下级缺料" if d["predecessors"] else "待核实" if n["unknown"]
                         else "预计延期" if late>0 else "试算就绪" if n["qty"] else "无需备料")
        else:
            if late>0:
                d.update(minimum_days_late=late,decision="预计延期",impact=f"保留缓冲，最早 {n['ready']} 交付，至少晚 {late} 天")
            elif n["unknown"]:
                d["decision"]="交期有风险" if d["predecessors"] else "待核实"
                d["impact"]=f"{d['target']} 交付待确认，存在未落实的供给或工期"
            else:
                d.update(decision="条件可达",impact=f"按逐级倒排的工期与供给，可在 {d['target']} 交付，未校验产能")
            if d.get("booking"):
                booking=d["booking"]
                prefix=f'{booking["resource"]} 排产 {booking["start"]} 至 {booking["end"]}。'
                if n["unknown"]:
                    d["impact"]=prefix+f'供给未落实，即使及时补齐也不早于 {d["delivery_floor"]} 交付，实际交期待确认'
                    if late>0:d["impact"]+=f"，至少晚 {late} 天"
                elif d["slot_missed"]:
                    d["impact"]=prefix+f'即使连续生产也要到 {d["delivery_floor"]} 才能交付'
                    if late>0:d["impact"]+=f"，至少晚 {late} 天"
                elif late>0:
                    d["impact"]=prefix+d["impact"]
                else:
                    d["impact"]=prefix+f'按目前供给与缓冲，预计 {n["ready"]} 交付，目标 {d["target"]}'
                if d["slot_missed"]:
                    d["impact"]+="。原排产窗口无法满足，需重新确认产线"
                    if late<=0:d["decision"]="交期有风险"
            if d.get("booking_error"):
                d["impact"]=d["booking_error"]+"。该计划未参与分配，暂按目标倒排，实际交期待核实"
            if not n["unknown"] and not d.get("slot_missed"):d["estimated_delivery"]=str(n["ready"])
            n["status"]={"预计延期":"预计延期","交期有风险":"试算缺料","待核实":"待评估","条件可达":"试算齐套"}[d["decision"]]
            if d.get("slot_missed") and late<=0:
                n["status"]="排产待调整"
    shared=defaultdict(list)
    for n in nodes:
        d=n["d"]
        root=n["parent"]["root"] if n["parent"] else n
        n["root"]=root
        if n["parent"]:
            d.update(impact=root["d"]["impact"],decision=root["d"]["decision"])
            if root["d"].get("booking"):
                d["planned_start"]=root["d"]["booking"]["start"]
                d["assessment"]="按上级排产逐级倒排"
        if n["issue"]:
            shared[n["code"]].append(dict(product=d["product"],task=root["id"],need_by=d["need_by"],
                                           gap=d["gap"],impact=d["impact"],assessment=d["assessment"]))
    output=[]
    for n in nodes:
        p,d,code=n["parent"],n["d"],n["code"]
        if p:
            d["bom_products"]=sorted({x["d"]["product"] for x in by_code[code]})
            if n["issue"]:
                d["shared_shortages"]=shared[code]
                chain=[]
                cursor=n
                while cursor:
                    chain.append({"task":cursor["id"],"material":cursor["code"],"name":cursor["name"]})
                    cursor=cursor["parent"]
                d["path"]=chain[::-1]
        output.append(dict(id=n["id"],parent=p["id"] if p else "",displayName=n["name"],code=code,
                           target="" if p else d["target"],status=n["status"],detail=payload(d)))
    return output


def trace_supply(code, entries, plans, requests, orders, attribute, trial, as_of):
    """Only follow this demand's documents or the order selected by the allocation rule."""
    first = min(entries, key=lambda item: item["need_by"])
    need = day(first["need_by"])
    plan_numbers = {row["billno"] for row in plans if row.get("billno")}
    linked = [r for r in requests if r.get("srcbillnumber") in plan_numbers]
    request_lines = {(r["billno"], str(r["entry_id"])) for r in linked if r.get("entry_id")}
    allocated = {(e["purchase_order"], str(e["purchase_entry"])) for e in
                 (item["evidence"] for item in entries) if e.get("purchase_entry")}
    evidence, actions = [], []

    def suggest(label):
        if label not in actions:
            actions.append(label)

    for order in orders:
        key = (order.get("billno"), str(order.get("entry_id")))
        source = (order.get("srcbillnumber"), str(order.get("srcbillentryid")))
        if source not in request_lines and key not in allocated:
            continue
        number = f"PO {key[0]} · 行 {key[1]}"
        if not is_open_po(order):
            state = order.get("rowterminatestatus_title")
            closed = state if state and state != "正常" else order.get("rowclosestatus_title")
            evidence.append(f"{number} · {closed} · 实收 {float(order.get('actqty') or 0):g}")
            continue
        simulated = trial and key[1] == trial["entry"]
        eta = day(trial["to"] if simulated else order.get("deliverdate"))
        remaining = float(order["qty"]) - float(order.get("actqty") or 0)
        evidence.append(f"{number} · 未到 {remaining:g} · {'模拟' if simulated else '预计'}到货 {eta or '待确认'} · {order.get('operatorname') or '采购员待确认'}")
        if not eta or not need:
            suggest("确认 PO 交期")
        elif eta < as_of:
            suggest("核实逾期 PO 并催交")
        elif eta > need:
            suggest("催交 PO，确认提前或分批到货")
        else:
            suggest("跟踪按期 PO，核实剩余缺口")

    for request in linked:
        state = request.get("rowclosestatus_title")
        active = state == request.get("rowterminatestatus_title") == "正常"
        remaining = float(request["qty"]) - float(request.get("joinqty") or 0)
        evidence.append(f"PR {request['billno']} · {state} · 申请 {float(request['qty']):g} · 已转单 {float(request.get('joinqty') or 0):g}")
        if active and remaining > 0:
            suggest("推进 PR 转 PO" if request.get("auditdate") else "核查 PR 审核")
    for plan in plans:
        state = plan.get("dropstatus_title")
        evidence.append(f"MRP {plan['billno']} · {state} · {plan.get('closestatus_title')}")
        if plan.get("closestatus_title") == "正常" and state in ("未投放", "部分投放"):
            suggest("核实 MRP 剩余投放量并下推")
    if not plans:
        evidence.append("未匹配本预测单的物料 MRP")
    if len(requests) > len(linked):
        evidence.append(f"同料另有 {len(requests)-len(linked)} 条 PR 未关联本单，未计入推进依据")
    if attribute == "自制":
        actions = ["核查自制工单和下级齐套"]
    if not actions:
        if attribute == "外购":
            suggest("复核剩余需求，确认补购" if linked else "核查 MRP 投放与 PR 关联")
        else:
            suggest("核查自制工单和下级齐套" if attribute == "自制" else "确认供给方式与来源")
        evidence.append("缺口未匹配可跟进的在途 PO")
    if any(item["evidence"].get("sales_order") for item in entries):
        actions.insert(0, "复核已签订单占用")
    margins = []
    for item in entries:
        available = day(item.get("ready"))
        required = day(item["need_by"])
        if available and required:
            margins.append((available - required).days)
    return {"key": code, "date": first["need_by"], "quantity": round(sum(e["gap"] for e in entries), 6),
            "count": len({e["product"] for e in entries}), "delay": max(margins) if len(margins) == len(entries) else None,
            "estimated": any(e["evidence"]["ready_is_estimate"] for e in entries),
            "action": "，".join(actions), "records": list(reversed(evidence))}


def add_follow_up(tasks, read, bill, trial, as_of, materials):
    groups = defaultdict(dict)
    targets = []
    for task in tasks:
        task["followUp"] = ""
        detail = json.loads(task["detail"])
        if detail.get("gap"):
            code = detail["material"]
            groups[code][task["id"]] = detail
            targets.append((task, code))
    if not groups:
        return
    codes = sorted(groups)
    plans, requests, orders = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in read(f"{KN_ID}_mrp", "rootdemandbillno", [bill]):
        plans[row.get("materialplanid_number")].append(row)
    for row in read(f"{KN_ID}_pr", "material_number", codes):
        requests[row["material_number"]].append(row)
    for row in read(f"{KN_ID}_po", "material_number", codes):
        orders[row["material_number"]].append(row)
    summaries = {code: payload(trace_supply(code, list(groups[code].values()), plans[code], requests[code],
                                          orders[code], materials.get(code, {}).get("materialattr"), trial, as_of)) for code in codes}
    for task, code in targets:
        task["followUp"] = summaries[code]


def apply_trial(rows, params):
    case, _, line = str(params.get("supplyCase") or "").partition(" · ")
    if case != "模拟线束到货延迟":
        return rows, None
    entry, _, date_text = str(line or params.get("trialSupply") or "").partition("@")
    simulated = day(date_text)
    buffer = params.get("bufferDays")
    if not entry or not simulated or not isinstance(buffer, int) or not 0 <= buffer <= 30:
        raise ValueError("模拟供给需要有效的采购行、预计到货日期及 0–30 天交付缓冲。")
    purchases = rows.get("purchase_order", [])
    original = next((row for row in purchases if str(row.get("entry_id")) == entry), None)
    if not original:
        raise ValueError("在这次排程所需的有效在途里没有找到模拟采购行。")
    changed = [{**row, "deliverdate": str(simulated)} if row is original else row for row in purchases]
    return {**rows, "purchase_order": changed}, {
        "entry": entry, "from": str(day(original.get("deliverdate")) or ""),
        "to": str(simulated), "buffer_days": buffer,
    }


def run(inputs, params, as_of, query):
    if params.get("network") not in (None, KN_ID):
        raise ValueError("此模型仅用于手工版供应链网络。")
    forecast = params.get("forecast")
    selected = [row for row in inputs.get("demand") or [] if not forecast or row.get("billno") == forecast]
    bills = sorted({str(row["billno"]) for row in selected if row.get("billno")})
    if not bills:
        return {"rows": []}
    if len(bills) != 1:
        raise ValueError("请先选择一个预测单，再计算交期与齐套。")
    business_date = str(day(as_of) or "")
    if not business_date:
        raise ValueError("需要有效的业务日期。")
    if "materialattr" not in FIELDS[OT_MATERIAL]:
        FIELDS[OT_MATERIAL].append("materialattr")
    read = _reader(query, KN_ID)
    wanted = {str(row["key"]) for row in selected}
    forecasts = [row for row in read(OT_FORECAST, "billno", bills) if str(row["id"]) in wanted]
    if {str(row["id"]) for row in forecasts} != wanted:
        raise ValueError("预测单明细不完整，无法联合分配。")
    if "product_fixedleadtime" not in FIELDS[OT_MATERIAL]:
        FIELDS[OT_MATERIAL].append("product_fixedleadtime")
    production = params.get("productionDays",0)
    buffer = params.get("bufferDays")
    if not isinstance(production,int) or not 0<=production<=60 or not isinstance(buffer,int) or not 0<=buffer<=30:
        raise ValueError("总装覆盖工期为 0–60 天，缓冲为 0–30 天。")
    selected_plans = [{"key":str(f["id"]), "start":str(day(f.get("startdate")) or business_date),
                       "values":{"bill_no":f["billno"],"product_code":f["material_number"]}} for f in forecasts]
    rows, materials = _facts(read, query, selected_plans, business_date, KN_ID)
    rows, trial = apply_trial(rows,params)
    bom_rows = rows.get("bom", [])
    included = {row["bom_material_code"] for row in bom_rows}
    missing = sorted({row["material_number"] for row in forecasts} - included)
    if missing:
        bom_rows = [*bom_rows, *read(OT_BOM, "bom_material_code", missing)]
    rows["bom"]=bom_rows
    codes=sorted(({r["material_number"] for r in forecasts}|{r["material_code"] for r in bom_rows})-set(materials))
    if codes:
        materials.update({m["material_code"]:m for m in read(OT_MATERIAL,"material_code",codes)})
    link=params.get("scheduleBasis","跟随有效排产")=="跟随有效排产" and "bookings" in inputs
    windows=match_windows(forecasts,inputs["bookings"]) if link else {}
    tasks=build_rows(forecasts,rows,materials,business_date,params,trial,windows)
    add_follow_up(tasks, read, bills[0], trial, day(as_of), materials)
    for task in tasks:
        data = json.loads(task["detail"])

        rules = []
        def check(name, severity, text):
            rules.append({"name": name, "severity": severity, "text": text})
        if not task["parent"]:
            if data.get("booking_error") or data.get("slot_missed"):
                check("排产窗口","block",data.get("booking_error") or "物料就绪或制造周期超出已排窗口，需重新确认资源")
            elif data.get("booking"):
                check("排产窗口","warn" if data["finish_delta"]>0 else "pass",
                      f'对比目标完工日，排产偏差 {data["finish_delta"]:+d} 天')
            check("交付判断", {"条件可达":"pass","预计延期":"block","交期有风险":"warn"}.get(data["decision"], "unknown"), data["impact"])

        elif data.get("gap"):
            check("用料缺口", "block", f"需要 {data['need']:g} · 分配 {data['allocated']:g} · 缺 {data['gap']:g}")
            check("供给日期", "warn" if data["ready"] else "unknown", data["ready"] or "未落实，采购提前期估算不计入已确认供给")

        elif data.get("predecessors"):
            check("前置任务", "block", f"{len(data['predecessors'])} 个直接前置任务受阻")
        else:
            check("联合齐套", "pass" if task["status"] in ("试算就绪","无需备料") else "unknown", data.get("readiness_basis", task["status"]))
        task["checks"] = payload(rules)
        task["decision"] = data["decision"] if not task["parent"] else ""
    return {"rows": tasks}


from sandbox_sdk import bkn, tool
import bkn_osdk
from schedule_rules import in_conversation, tool_query

@tool
def program_kit_tree(asOf: str, params: dict, inputs: dict) -> dict:
    """Read and project one forecast's kit results as a Workshop task tree. No writes."""
    read = tool_query(bkn.query_object_instance if in_conversation(bkn) else None, bkn_osdk.call)
    return run(inputs, params, asOf, read)
