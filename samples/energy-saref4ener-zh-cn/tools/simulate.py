def simulate(key, amount):
    # A separate, synthetic reserve contract per event, outside the original shared pool.
    scope = dict(event_ids=[key], as_of_date="2027-02-28", knowledge_date="2027-02-28")
    tables = load_sources(read_rows, KN_ID, CONTRACT, scope)
    event = next(e for e in tables["response_events"] if e["event_id"] == key)
    require(event["response_date"] > scope["as_of_date"] and event["announced_date"] <= scope["knowledge_date"],
            "仅可补调已公告的未来响应")
    plan = execute("dispatch_plan", tables, CONTRACT, scope)["rows"][0]
    require(plan["status_code"] == "planned" and plan.get("shortfall_kw") is not None,
            "调度计划未就绪，无法补调")
    before, target, gap = [Decimal(str(plan[k])) for k in ("total_kw", "target_kw", "shortfall_kw")]
    require(0 < amount <= min(gap, Decimal("50")) and target - before == gap,
            "补调量须在本次缺口与独立备用合同的 50 kW 上限内")
    total, missing = before + amount, gap - amount
    return dict(context_label=event["name"], original=f"{before:g}", adjusted=f"{total:g}",
                target=f"{target:g}", remaining=f"{missing:g}", basis=f"{gap:g}",
                after_value=f"{total / target:.2%}",
                outcome=f"已补调 {amount:g} kW · 可安排 {total:g} kW · 剩余缺口 {missing:g} kW")
