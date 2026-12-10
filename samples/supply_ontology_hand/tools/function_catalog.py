"""Single source of truth for Agent-facing supply calculation Tool guidance."""

from __future__ import annotations

EXECUTION_USE_RULE = (
    '函数已挂载到知识网络，通过 execute_tool 直接调用；从发现结果原样复制 toolbox_id=owner_id、tool_id=capability_id，不重构 ID。'
    '替代料、仓范围、需求日期、逾期在途等是业务假设，用户没说时按说明里的默认值显式传入，并在回答里说明。'
    '检查 body.exit_code 和 result，HTTP 200 不等于计算成功。只查数、汇总、追关系的问题用 Cypher，不要调用函数。'
)


def _spec(name: str, operation: str, description: str, *, use_when: str, do_not_use_when: str,
          minimum_business_inputs: list[str]) -> dict[str, object]:
    return {
        "name": name,
        "operation": operation,
        "description": description,
        "use_rule": EXECUTION_USE_RULE,
        "use_when": use_when,
        "do_not_use_when": do_not_use_when,
        "minimum_business_inputs": minimum_business_inputs,
    }


FUNCTION_CATALOG = {
    "build_capacity": _spec(
        "产品可做数量与可承诺量",
        "build_capacity",
        "按 BOM 逐层净扣，算每个产品各自的成品库存、还能生产的最大套数、已签约欠货、可承诺量（成品+可做−欠货），"
        "以及再多做一套时卡住的物料。默认只用现有可用库存、全仓、不用替代料；"
        "传 need_by 计入该日前按交期到货的在途，传 chase_overdue_po=true 计入逾期在途。",
        use_when="问某个或某几个产品现在能做多少、能卖多少、还能接多少新单、被哪颗料卡住，或某日前在途到货后能多做多少。"
                 "几个产品要一起看时一次传入 products，不要逐个调用。",
        do_not_use_when="只问库存、欠货、预测、在途数量或 BOM 清单时用 Cypher。",
        minimum_business_inputs=["products"],
    ),
    "demand_coverage": _spec(
        "需求齐套与缺料",
        "demand_coverage",
        "按数组顺序在同一库存池上逐条评估需求：先用成品，再按 BOM 逐层净扣，返回每条需求能否满足、"
        "需生产套数和最底层缺料数量。reserve_signed_backlog 默认 false，仅明确要求先保已签欠货时传 true；"
        "use_finished_goods=false 表示排生产工单、不用成品。在途与替代料参数同可做数量函数。",
        use_when="问一张或几张需求（新单、欠单、计划工单）够不够、缺什么料、缺多少，或多单同时来时怎么分库存。",
        do_not_use_when="只问最多能做多少套时用可做数量函数。",
        minimum_business_inputs=["demands"],
    ),
}


PURCHASE_TRANSIT_QUERY = {
    "name": "在途采购明细查询",
    "description": "按交货日期查询在途采购订单行。适用于今天应到但还没到齐的采购、某日应到哪些采购，或一段日期内的在途明细。"
                   "返回采购单号、采购行号、供应商、物料编码、未到数量及范围合计。按 PO 的在途标记筛选，供货范围不含关闭和终止行。",
    "use_rule": "查询某天或起止日期内的在途采购明细时使用。date 与 start_date、end_date 两种传参方式选一；起止日期均包含。",
}


KIT_SCHEDULE = {
    "name": "齐套排产",
    "operation": "kit_schedule",
    "description": "把一张需求预测单（整单）或其中一个产品排到产线上，按计划开工日检查物料是否齐套"
                   "（先保已签约欠货，不动成品，只算开工前按期到货的在途），结果记到齐套排产计划，不改预测单。"
                   "同一张单的同一产品只保留一条有效计划：再次排产就更新这条计划并记一次改期，取消后可以重新排产。",
    # Agents reach it only through the three plan actions; their inputs are described on each parameter.
    "use_rule": "由建立、调整、取消齐套排产计划三个行动使用，不单独调用；查已排计划和齐套结论用知识网络查询。",
}
# Calling details (tasks, detail mode, paging) are on the tool parameters; this text is shown to business users.
RULE_USE = "排程甘特图检查计划时使用，问答里检查已排计划时也可以用；一次最多检查 200 条计划。"
SCHEDULE_RULES = {
    "kit_check_rule": {
        "name": "齐套检查",
        "description": "检查计划开工时物料是否齐套：先保已签约欠货，再按已确认、已排的顺序和开工先后分配现有库存与按期到货的在途。"
                       "缺料时指出关键物料、缺口和预计到货；还没下采购的物料按采购提前期估算到货日。"
                       "开工早于最早可开工日的计划不能采用。选中一条计划可以查看缺料明细。",
        "use_rule": RULE_USE,
    },
    "line_check_rule": {
        "name": "产线可生产",
        "description": "检查计划排到的产线能否生产这些产品：产品所属的产品线要在产线的可生产产品线之内，整单逐个产品检查；"
                       "排到工厂或不存在的产线也不通过，这样的计划不能采用。",
        "use_rule": RULE_USE,
    },
}
KIT_PLAN_ACTIONS = {
    "create": ("建立齐套排产计划", "add",
               "为一张需求预测单（整单）或其中一个产品建立齐套排产计划，并记录计划开工时的齐套结论。"
               "这张单的这个产品已有有效计划时，改为更新那条计划，不会重复建立。"),
    "adjust": ("调整齐套排产计划", "modify",
               "对选中的计划改产线、计划开工或计划完工，并重新检查齐套；计划完工有变化时记一次改期。"),
    "cancel": ("取消齐套排产计划", "modify", "取消选中的计划；取消后这张单可以重新排产。"),
}

# Tools run only by actions on purchase orders, sales orders and inventory; the sample stands in for
# the counterpart: a date change is approved on submission and an alert is recorded, not mailed.
ACTION_TOOLS = {
    "date_change": {
        "name": "交期变更",
        "description": "提交采购订单行改期或销售订单承诺交期变更，样例里提交即批准：写入一条交期变更单"
                       "（原日期、申请日期、批准日期、原因），不改原始单据；订单倒计时等页面按批准日期计算。",
        "use_rule": "由“申请采购改期”“变更订单承诺交期”两个行动使用，不单独调用；查已批准的变更用知识网络查询交期变更单。",
        "output": "写入的交期变更单（变更单号、批准日期、状态）。",
    },
    "alert_notice": {
        "name": "告警通知",
        "description": "把采购订单、销售订单或库存的告警整理成通知（收件人、标题、正文）；样例只记录在执行结果里，不真发邮件。",
        "use_rule": "由三个发送告警邮件的行动使用，不单独调用。",
        "output": "整理好的通知（收件人、标题、正文）与记录时间；sent 为 false 表示没有真发。",
    },
}
CHANGE_INPUTS = [
    ("form_type", "表单类型：采购改期申请或订单交期变更。"),
    ("object_type", "对象类型名称。"),
    ("object_key", "对象编号：采购单号或销售订单号。"),
    ("item_code", "物料编码，与单号一起定位采购订单行；订单交期变更不传。"),
    ("object_name", "对象名称。"),
    ("extra", "补充信息。"),
    ("field", "要改的字段名称。"),
    ("old_value", "改前的值。"),
    ("new_value", "新日期 YYYY-MM-DD。"),
    ("reason", "变更原因。"),
    ("applicant", "申请人，可不填。"),
]
CHANGE_NUMBER_INPUTS = [("qty", "数量。"), ("done_qty", "已完成数量。")]
ALERT_INPUTS = [
    ("to", "收件人邮箱，多个用逗号分隔。"),
    ("alert_type", "告警类型，由页面按告警规则给出。"),
    ("object_type", "告警对象的类型名称。"),
    ("object_key", "告警对象的编号。"),
    ("object_name", "告警对象的名称。"),
    ("extra", "补充信息。"),
    ("note", "发件人备注，可不填。"),
]
CHANGE_DESCRIPTION = "当前样例提交即批准，结果写入交期变更单（不改原始单据），订单倒计时按批准日期计算。"
ALERT_DESCRIPTION = "样例只记录不真发。"
# id suffix: (name, bound object, tool, description, {parameter: value_from or (kind, value)}, {parameter: description})
DATE_ACTIONS = {
    "po_reschedule": ("申请采购改期", "po", "date_change",
                      "对选中的采购订单行提交改期申请（新交货日期与原因）。" + CHANGE_DESCRIPTION,
                      {"form_type": ("const", "采购改期申请"), "object_type": ("const", "采购订单"),
                       "object_key": ("property", "billno"), "item_code": ("property", "material_number"),
                       "object_name": ("property", "supplier_name"), "extra": ("property", "material_name"),
                       "field": ("const", "交货日期"), "old_value": ("property", "deliverdate"),
                       "new_value": "input", "reason": "input", "applicant": "input"},
                      {"new_value": "新交货日期，如 2026-12-05。"}),
    "so_change_promise": ("变更订单承诺交期", "salesorder", "date_change",
                          "对选中的销售订单提交承诺交期变更（新日期与原因）。" + CHANGE_DESCRIPTION,
                          {"form_type": ("const", "订单交期变更"), "object_type": ("const", "销售订单"),
                           "object_key": ("property", "sales_order_id"), "object_name": ("property", "customer_name"),
                           "extra": ("property", "product_name"), "field": ("const", "承诺交期"),
                           "old_value": ("property", "promised_delivery_date"), "new_value": "input",
                           "reason": "input", "applicant": "input", "qty": ("property", "signing_quantity"),
                           "done_qty": ("property", "shipping_quantity")},
                          {"new_value": "新承诺交期，如 2026-12-20。"}),
    "so_alert_email": ("发送销售订单告警邮件", "salesorder", "alert_notice",
                       "把选中销售订单的告警（如逾期欠货）以邮件发给负责人；" + ALERT_DESCRIPTION,
                       {"to": "input", "alert_type": "input", "object_type": ("const", "销售订单"),
                        "object_key": ("property", "sales_order_id"), "object_name": ("property", "customer_name"),
                        "extra": ("property", "product_name"), "note": "input"}, {}),
    "po_alert_email": ("发送采购订单告警邮件", "po", "alert_notice",
                       "把选中采购订单的告警（如逾期未入库）以邮件发给负责人；" + ALERT_DESCRIPTION,
                       {"to": "input", "alert_type": "input", "object_type": ("const", "采购订单"),
                        "object_key": ("property", "billno"), "object_name": ("property", "supplier_name"),
                        "extra": ("property", "material_name"), "note": "input"}, {}),
    "inv_alert_email": ("发送库存告警邮件", "inventory", "alert_notice",
                        "把选中库存记录的告警（如不良库存）以邮件发给负责人；" + ALERT_DESCRIPTION,
                        {"to": "input", "alert_type": "input", "object_type": ("const", "库存"),
                         "object_key": ("property", "id"), "object_name": ("property", "material_name"),
                         "extra": ("property", "warehouse"), "note": "input"}, {}),
}


def native_tool_description() -> str:
    """Return a concise description of the native Function collection."""
    operations = "；".join(f"{operation}（{spec['name']}）" for operation, spec in FUNCTION_CATALOG.items())
    return (
        f"供应链计划计算函数：{operations}。"
        "函数在运行时通过 sandbox_sdk.bkn 读取已绑定的知识网络；未传 business_date 时按 2027-02-25 计算。"
    )


def native_operation_description() -> str:
    return "可用具名函数：" + "、".join(FUNCTION_CATALOG)


__all__ = ["ACTION_TOOLS", "ALERT_INPUTS", "CHANGE_INPUTS", "CHANGE_NUMBER_INPUTS", "DATE_ACTIONS", "FUNCTION_CATALOG", "KIT_PLAN_ACTIONS", "KIT_SCHEDULE", "SCHEDULE_RULES", "native_operation_description", "native_tool_description"]
