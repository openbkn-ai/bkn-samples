#!/usr/bin/env python3
"""Register one discoverable native Function Tool per supply operation.

This is the default third-party path: it needs only an authenticated OpenBKN
CLI profile.  No function server, container, host name, or service URL exists
in this flow.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from install_client import run_sample_command

from ownership_receipt import require_owned, remember
from function_catalog import (ACTION_TOOLS, ALERT_INPUTS, CHANGE_INPUTS, CHANGE_NUMBER_INPUTS, DATE_ACTIONS,
                              FUNCTION_CATALOG, KIT_PLAN_ACTIONS, KIT_SCHEDULE, PURCHASE_TRANSIT_QUERY, SCHEDULE_RULES)
from managed_execution import OBJECT_ID_PREFIX
from native_function_bundle import build_native_function_code


API = "/api/agent-operator-integration/v1"
BKN_API = "/api/bkn-backend/v1"


def _input(name: str, type_: str, description: str, *, required: bool = False) -> dict[str, Any]:
    return {"name": name, "type": type_, "required": required, "description": description}


def _network_input() -> dict[str, Any]:
    return _input("kn_id", "string", "当前绑定的知识网络 ID；旧调用可省略。")


def _network_parameter(kn_id: str) -> dict[str, Any]:
    return {"name": "kn_id", "type": "string", "value_from": "const", "value": kn_id,
            "comment": _network_input()["description"]}


def _operation_inputs(operation: str) -> list[dict[str, Any]]:
    product = _input("product", "string", "产品编码。", required=True)
    common = [
        _network_input(),
        _input("substitute_enabled", "boolean", "是否允许替代料；默认 false，用户允许时才传 true。"),
        _input("warehouse_scope", "string", "仓范围：all（默认，全公司）、finished_goods（三个成品仓）、production_available（苏州工厂生产七仓）。"),
        _input("need_by", "string", "需求日期 YYYY-MM-DD；传入后计入业务日期至该日（含）按交期到货的在途。不传只用现有库存。"),
        _input("chase_overdue_po", "boolean", "是否假设逾期在途都能催回来并计入；默认 false。"),
        _input("business_date", "string", "业务日期；默认 2027-02-25。"),
    ]
    if operation == "build_capacity":
        products = _input("products", "array", '产品编码列表，如 ["382-000005"]；多个产品各自独立计算，不共用库存。', required=True)
        products["sub_parameters"] = [{"name": "items", "type": "string", "required": True, "description": "产品编码。"}]
        return [products, *common]
    demands = _input("demands", "array", '需求列表，格式 [{"product":"382-000005","qty":50}]；数组顺序即扣减先后。', required=True)
    demands["sub_parameters"] = [{
        "name": "items", "type": "object", "required": True,
        "description": "一条需求。",
        "sub_parameters": [product, _input("qty", "number", "需求套数。", required=True)],
    }]
    return [demands, *common,
            _input("reserve_signed_backlog", "boolean", "是否先按承诺交期扣减这些产品的已签约欠货。默认 false；只有明确要求先保已签约欠货时才传 true。只核算指定生产工单或评估欠单本身时，省略或传 false。"),
            _input("use_finished_goods", "boolean", "是否先用成品库存；默认 true，排生产工单时传 false。")]


KIT_INPUTS = [
    ("bill_no", "预测单号。"),
    ("product_code", "产品编码；整单排产传空字符串。"),
    ("line_code", "产线编码，产品必须在这条产线的可生产产品线内。"),
    ("planned_start", "计划开工，日期或日期时间；只给日期时按 08:00 开工。"),
    ("planned_finish", "计划完工，日期或日期时间；只给日期时按 20:00 完工。"),
    ("plan_status", "计划状态：已排、已确认或已取消；新建通常为已排，传已取消表示取消这条计划。"),
    ("source_scenario", "采用的方案名称，用于追溯。"),
    ("planner", "排产人。"),
    ("plan_id", "要调整或取消的计划号；新建时不传。"),
]
# Parameters of the three plan actions: property = the new object's input (create) or the selected
# plan's value (adjust, cancel); input = what the caller decides; const = fixed by the action.
KIT_ACTION_PARAMETERS = {
    "create": {"bill_no": "property", "product_code": "property", "line_code": "property", "planned_start": "property",
               "planned_finish": "property", "plan_status": "property", "source_scenario": "property", "planner": "property"},
    "adjust": {"plan_id": "property", "bill_no": "property", "product_code": "property", "plan_status": "property",
               "line_code": "input", "planned_start": "input", "planned_finish": "input", "source_scenario": "input",
               "planner": "input"},
    "cancel": {"plan_id": "property", "bill_no": "property", "product_code": "property", "plan_status": ("const", "已取消"),
               "planner": "input"},
}


def rule_tool_inputs() -> list[dict[str, Any]]:
    """The schedule-Gantt rule-tool contract: tasks in, one result per task out."""
    task = {"name": "items", "type": "object", "required": True, "description": "一条任务：key、start、end、resource、values。"}
    tasks = _input("tasks", "array", "要检查的任务，一次最多 200 条；values 里有 bill_no、product_code、line_code、planned_start、plan_status。")
    tasks["sub_parameters"] = [task]
    return [_network_input(), tasks, _input("scenario", "object", "方案改动（edits）；任务里已经是改动后的值，可不传。"),
            _input("mode", "string", "传 detail 取一条任务的明细（仅齐套检查）；不传为批量检查。"),
            _input("task", "object", "明细调用的那条任务，格式同 tasks 的一条。"),
            _input("locale", "string", "明细标签的语言：zh-CN 或 en-US。"),
            _input("query", "object", "明细的筛选与分页：group、keyOnly、search、offset、limit（默认 50）。")]


def kit_tool_inputs() -> list[dict[str, Any]]:
    return [_network_input(), *(_input(name, "string", description) for name, description in KIT_INPUTS)]


def kit_action_definitions(kn_id: str, box_id: str, tool_id: str) -> list[dict[str, Any]]:
    """Three object actions on the plan object, all run by the kit-schedule Function."""
    descriptions = dict(KIT_INPUTS)
    actions = []
    for key, (name, action_type, comment) in KIT_PLAN_ACTIONS.items():
        parameters = [_network_parameter(kn_id)]
        for param, source in KIT_ACTION_PARAMETERS[key].items():
            kind, value = source if isinstance(source, tuple) else (source, param)
            item = {"name": param, "type": "string", "value_from": kind, "comment": descriptions[param]}
            if kind != "input":
                item["value"] = value
            parameters.append(item)
        actions.append({
            "id": f"{OBJECT_ID_PREFIX}kitplan_{key}", "name": name, "branch": "main",
            "operation_config": {"type": "object"}, "object_type_id": f"{OBJECT_ID_PREFIX}kitplan",
            "action_type": action_type, "action_intent": action_type,
            "action_source": {"type": "tool", "box_id": box_id, "tool_id": tool_id},
            "parameters": parameters, "comment": comment,
        })
    return actions


def action_tool_inputs(operation: str) -> list[dict[str, Any]]:
    if operation == "alert_notice":
        return [_input(name, "string", description) for name, description in ALERT_INPUTS]
    return ([_network_input(), *(_input(name, "string", description) for name, description in CHANGE_INPUTS)]
            + [_input(name, "number", description) for name, description in CHANGE_NUMBER_INPUTS])


def date_action_definitions(kn_id: str, box_id: str, tool_ids: dict[str, str]) -> list[dict[str, Any]]:
    """Five object actions on purchase orders, sales orders and inventory: date changes and alerts."""
    actions = []
    for key, (name, bound, tool, comment, parameters, overrides) in DATE_ACTIONS.items():
        inputs = {item["name"]: item for item in action_tool_inputs(tool)}
        items = [_network_parameter(kn_id)] if tool == "date_change" else []
        for param, source in parameters.items():
            kind, value = source if isinstance(source, tuple) else (source, None)
            item = {"name": param, "type": inputs[param]["type"], "value_from": kind,
                    "comment": overrides.get(param, inputs[param]["description"])}
            if kind != "input":
                item["value"] = value
            items.append(item)
        actions.append({
            "id": f"{OBJECT_ID_PREFIX}{key}", "name": name, "branch": "main",
            "operation_config": {"type": "object"}, "object_type_id": f"{OBJECT_ID_PREFIX}{bound}",
            "action_type": "modify", "action_intent": "modify",
            "action_source": {"type": "tool", "box_id": box_id, "tool_id": tool_ids[tool]},
            "parameters": items, "comment": comment,
        })
    return actions


def mounted_operations() -> list[str]:
    """Functions that only calculate are mounted on the network and run with execute_tool; only what
    changes objects (the plan actions) is an action."""
    return [*FUNCTION_CATALOG, *SCHEDULE_RULES, "purchase_transit_query"]


def _call(args: list[str]) -> Any:
    completed = run_sample_command(
        ["openbkn", "--json", *args], check=False, capture_output=True, text=True
    )
    if completed.returncode:
        detail = (completed.stderr or completed.stdout).strip()
        raise RuntimeError(detail or f"openbkn 调用失败（退出码 {completed.returncode}）")
    output = completed.stdout.strip()
    if not output and args[0] == "call" and "-X" in args and args[args.index("-X") + 1] == "PUT":
        return {}
    return json.loads(output)


def _output(name: str, type_: str, description: str, *, item_type: str = "") -> dict[str, Any]:
    field = {"name": name, "type": type_, "required": True, "description": description}
    if item_type:
        field["sub_parameters"] = [_output("items", item_type, description + "中的单项")]
    return field


def _calculation_outputs(operation: str) -> list[dict[str, Any]]:
    # The executor already wraps the handler return value in body.result.
    source = _output("data_source", "object", "查询数据来源")
    source["sub_parameters"] = [
        _output("knowledge_network_id", "string", "知识网络 ID"),
        _output("loaded_rows", "object", "各数据集读取行数"),
    ]
    if operation == "build_capacity":
        return [_output("products", "array", "产品可做数量及可承诺量", item_type="object"), source]
    if operation == "demand_coverage":
        return [
            _output("all_covered", "boolean", "是否全部齐套"),
            _output("demands", "array", "各需求的齐套及缺料结果", item_type="object"),
            _output("reserved_backlog_orders", "array", "预留的销售订单编号", item_type="string"),
            _output("basis", "object", "计算依据"),
            source,
        ]
    raise ValueError(f"未知计算函数：{operation}")


def _tool_inputs() -> dict[str, dict[str, Any]]:
    tools = {
        operation: {
            "name": spec["name"],
            "description": spec["description"],
            "script_type": "python",
            "code": build_native_function_code(fixed_operation=operation),
            "inputs": _operation_inputs(operation),
            "outputs": _calculation_outputs(operation),
        }
        for operation, spec in FUNCTION_CATALOG.items()
    }
    tools["kit_schedule"] = {
        "name": KIT_SCHEDULE["name"], "description": KIT_SCHEDULE["description"], "script_type": "python",
        "code": build_native_function_code(fixed_operation="kit_schedule"), "inputs": kit_tool_inputs(),
        "outputs": [{"name": "result", "type": "object", "required": True,
                     "description": "写入的计划（计划号、齐套状态、齐套日、关键物料、缺料说明）与缺料明细。"}],
    }
    for operation, spec in ACTION_TOOLS.items():
        tools[operation] = {
            "name": spec["name"], "description": spec["description"], "script_type": "python",
            "code": build_native_function_code(fixed_operation=operation), "inputs": action_tool_inputs(operation),
            "outputs": [{"name": "result", "type": "object", "required": True, "description": spec["output"]}],
        }
    for operation, spec in SCHEDULE_RULES.items():
        tools[operation] = {
            "name": spec["name"], "description": spec["description"], "script_type": "python",
            "code": build_native_function_code(fixed_operation=operation), "inputs": rule_tool_inputs(),
            "outputs": [{"name": "results", "type": "array", "required": False,
                         "description": "检查：每条任务一个结果（key、pass、severity、text、related、at、counts、detail）；明细调用返回明细表。"}],
        }
    tools["purchase_transit_query"] = {
        "name": PURCHASE_TRANSIT_QUERY["name"], "description": PURCHASE_TRANSIT_QUERY["description"],
        "script_type": "python", "code": build_native_function_code(fixed_operation="purchase_transit_query"),
        "inputs": [
            _network_input(),
            _input("date", "string", "单个交货日期 YYYY-MM-DD；与起止日期二选一。"),
            _input("start_date", "string", "起始交货日期 YYYY-MM-DD，包含当天。"),
            _input("end_date", "string", "结束交货日期 YYYY-MM-DD，包含当天。"),
            _input("offset", "number", "起始记录偏移量，默认 0；按结果的 next_offset 翻页。"),
            _input("limit", "number", "最多返回多少条明细，默认 50，最大 100。"),
        ],
        "outputs": [
            _output("start_date", "string", "开始交货日期"),
            _output("end_date", "string", "结束交货日期"),
            _output("line_count", "number", "在途行数"),
            _output("supplier_count", "number", "供应商数"),
            _output("total_open_qty", "number", "未到总量"),
            _output("lines", "array", "当前页在途明细", item_type="object"),
            # next_offset is null on the last page. ParameterDef has no nullable number.
            _output("offset", "number", "本页起始偏移量。另返回 next_offset，末页为 null。"),
        ],
    }
    return tools


def _use_rule(operation: str) -> str:
    if operation == "purchase_transit_query":
        return PURCHASE_TRANSIT_QUERY["use_rule"]
    if operation in SCHEDULE_RULES:
        return SCHEDULE_RULES[operation]["use_rule"]
    if operation in ACTION_TOOLS:
        return ACTION_TOOLS[operation]["use_rule"]
    return KIT_SCHEDULE["use_rule"] if operation == "kit_schedule" else FUNCTION_CATALOG[operation]["use_rule"]


def _find_exact_box(name: str) -> dict[str, Any] | None:
    listing = _call(["toolbox", "list", "--keyword", name, "--limit", "100"])
    for item in listing.get("data", listing.get("entries", [])):
        if item.get("box_name") == name:
            return item
    return None


def run(*, box_name: str, apply: bool, kn_id: str | None = None) -> dict[str, Any]:
    tool_inputs = _tool_inputs()
    preview = {
        "mode": "apply" if apply else "dry_run",
        "box_name": box_name,
        "metadata_type": "function",
        "tool_names": [item["name"] for item in tool_inputs.values()],
        "operations": list(tool_inputs),
        "entrypoint": "@tool business-parameter entrypoint",
        "needs_external_service": False,
        "code_bytes_per_tool": len(next(iter(tool_inputs.values()))["code"].encode("utf-8")),
    }
    if not apply:
        return preview

    box = _find_exact_box(box_name)
    if box is not None:
        require_owned("toolboxes", box["box_id"])
    if box is None:
        box = _call(
            [
                "call",
                f"{API}/tool-box",
                "-X",
                "POST",
                "-d",
                json.dumps(
                    {
                        "box_name": box_name,
                        "box_desc": "原生供应链计算、齐套排产、交期变更与告警函数；由 OpenBKN Function Runtime 执行。",
                        "box_category": "data_process",
                        "metadata_type": "function",
                        "source": "custom",
                    },
                    ensure_ascii=False,
                ),
            ]
        )
        remember("toolboxes", box["box_id"])
    box_id = box["box_id"]
    existing = _call(["tool", "list", "--toolbox", box_id, "--all"]).get("tools", [])
    by_name = {}
    for item in existing:
        by_name.setdefault(item.get("name"), item)
    tool_ids: dict[str, str] = {}
    for operation, tool_input in tool_inputs.items():
        tool = by_name.get(tool_input["name"])
        if tool is None:
            created = _call([
                "call", f"{API}/tool-box/{box_id}/tool", "-X", "POST", "-d",
                json.dumps({"metadata_type": "function", "use_rule": _use_rule(operation), "function_input": tool_input}, ensure_ascii=False),
            ])
            tool_id = created["success_ids"][0]
            _call(["tool", "enable", "--toolbox", box_id, tool_id])
        else:
            tool_id = tool["tool_id"]
            _call([
                "call", f"{API}/tool-box/{box_id}/tool/{tool_id}", "-X", "POST", "-d",
                json.dumps({"name": tool_input["name"], "description": tool_input["description"], "use_rule": _use_rule(operation), "metadata_type": "function", "function_input": tool_input}, ensure_ascii=False),
            ])
            if tool.get("status") != "enabled":
                _call(["tool", "enable", "--toolbox", box_id, tool_id])
        by_name[tool_input["name"]] = {"tool_id": tool_id, "status": "enabled"}
        tool_ids[operation] = tool_id
    if box.get("status") != "published":
        _call(["toolbox", "publish", box_id])
    current = {item["name"] for item in tool_inputs.values()}
    retired = [item for item in existing
               if item.get("name") not in current and item.get("status") != "disabled"]
    for item in retired:
        _call(["tool", "disable", "--toolbox", box_id, item["tool_id"]])
    actions: list[dict[str, Any]] = []
    if kn_id:
        _call(["bkn", "capability", "attach", kn_id, "--box", box_id,
               "--tool", ",".join(tool_ids[operation] for operation in mounted_operations())])
        actions = [*kit_action_definitions(kn_id, box_id, tool_ids["kit_schedule"]),
                   *date_action_definitions(kn_id, box_id, tool_ids)]
        # Overwrite keeps a repeated install idempotent and follows re-created tool IDs.
        _call(["call", f"{BKN_API}/knowledge-networks/{kn_id}/action-types?import_mode=overwrite",
               "-X", "POST", "-d", json.dumps({"entries": actions}, ensure_ascii=False)])
    return {**preview, "box_id": box_id, "tool_ids": tool_ids,
            "action_ids": [item["id"] for item in actions] if kn_id else [],
            "mounted_tools": [tool_ids[operation] for operation in mounted_operations()] if kn_id else [],
            "retired_tools": [item["name"] for item in retired]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--box-name", default="供应链原生计算函数")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--kn-id", help="Mount these functions to the target knowledge network")
    args = parser.parse_args()
    print(json.dumps(run(box_name=args.box_name, apply=args.apply, kn_id=args.kn_id), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
