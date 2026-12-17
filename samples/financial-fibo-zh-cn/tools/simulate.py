def simulate(key, amount):
    item = lookup("limit_assessments", "assessment_id", key)
    require(item["view_kind"] == "计划" and item["assessment_status"] == "超限"
            and item.get("issuer_exposure_id"), "仅支持计划发行方集中度超限，实际或证据不足请退回核查")
    exposure = lookup("issuer_exposures", "exposure_id", item["issuer_exposure_id"])
    limit = lookup("mandate_limits", "limit_id", item["limit_id"])
    day = item["as_of_date"][:10]
    require(exposure["view_kind"] == "计划" and exposure["exposure_status"] == "完整"
            and exposure["as_of_date"][:10] == day and exposure["currency"] == "USD"
            and limit["portfolio_id"] == exposure["portfolio_id"] and limit["entity_id"] == exposure["issuer_id"]
            and limit["approval"] == "已批准" and limit["measure"] == "发行方集中度"
            and limit["effective_from_date"][:10] <= day <= limit["effective_to_date"][:10]
            and limit["decision_date"][:10] <= item["known_date"][:10], "限额版本或风险敞口不匹配")
    base = Decimal(str(exposure["denominator_amount"]))
    original = Decimal(str(exposure["exposure_amount"]))
    cap = Decimal(str(limit["threshold"]))
    require(base > 0 and 0 < cap < 1 and original > base * cap and amount <= original,
            "敞口已变化或调减金额超过原敞口")
    new = original - amount
    remaining = max(Decimal(0), new - (base * cap).quantize(Decimal("0.01"), rounding=ROUND_DOWN))
    ratio = new / base
    result = "已回到限额内" if remaining == 0 else f"仍需调减 {remaining:.2f} USD"
    return dict(context_label=limit["portfolio_id"] + " · " + limit["entity_id"],
                original=f"{original:.2f}", adjusted=f"{new:.2f}", basis=f"{base:.2f}",
                target=f"{cap:.4%}", after_value=f"{ratio:.4%}", remaining=f"{remaining:.2f}",
                outcome=f"集中度 {original / base:.4%} → {ratio:.4%} · {result}")
