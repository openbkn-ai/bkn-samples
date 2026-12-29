"""Published Function metadata and the code bundle stay in step with the calculations."""

import re
import sys
import types

import pytest

from function_catalog import FUNCTION_CATALOG, KIT_SCHEDULE
from managed_execution import OPERATIONS
from native_function_bundle import build_native_function_code
from register_native_function_toolbox import _operation_inputs, _tool_inputs, run
from support_bkn_rows import FakeObjectQuery


def test_catalog_publishes_exactly_the_two_calculations():
    assert tuple(FUNCTION_CATALOG) == OPERATIONS
    for operation, spec in FUNCTION_CATALOG.items():
        names = {item["name"] for item in _operation_inputs(operation)}
        assert set(spec["minimum_business_inputs"]) <= names
        assert {"substitute_enabled", "warehouse_scope", "need_by", "chase_overdue_po"} <= names


def test_dry_run_lists_the_tools_without_calling_the_platform():
    preview = run(box_name="供应链原生计算函数", apply=False)
    assert preview["operations"] == [*OPERATIONS, "kit_schedule", "date_change", "alert_notice", "kit_check_rule",
                                     "line_check_rule", "purchase_transit_query"]
    assert preview["needs_external_service"] is False


@pytest.mark.parametrize("network_id", [None, "supply-release-a", "supply-release-b"])
@pytest.mark.parametrize("operation", OPERATIONS)
def test_bundled_function_runs_with_the_osdk_reader(monkeypatch, network_id, operation):
    from managed_execution import KN_ID

    query = FakeObjectQuery()
    visited = []

    def scoped_query(**args):
        visited.append(args["kn_id"])
        return query(**args)
    sdk = types.ModuleType("sandbox_sdk")
    osdk = types.ModuleType("bkn_osdk")
    osdk.kn = types.SimpleNamespace(query_object_instance=scoped_query)
    monkeypatch.setitem(sys.modules, "bkn_osdk", osdk)
    sdk.tool = lambda fn: fn
    monkeypatch.setitem(sys.modules, "sandbox_sdk", sdk)
    for name in [m for m in sys.modules if m == "fn" or m.startswith("fn.") or m == "managed_execution"]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "path", list(sys.path))
    namespace: dict = {}
    definition = _tool_inputs()[operation]
    exec(definition["code"], namespace)
    options = {"kn_id": network_id} if network_id is not None else {}
    if operation == "build_capacity":
        result = namespace["supply_function"](products=["526-000006"], **options)
        assert result["products"][0]["available_to_promise"] == 8
        assert result["data_source"]["loaded_rows"]["sales_order"] > 0
    else:
        result = namespace["supply_function"](demands=[{"product": "367-000097", "qty": 13}], **options)
        assert result["demands"][0]["manufacture_qty"] == 4
    fields = {field["name"]: field for field in definition["outputs"] if field["required"]}
    assert fields.keys() == result.keys()
    assert {p["name"] for p in fields["data_source"]["sub_parameters"]} == result["data_source"].keys()
    for key, value in result.items():
        expected = {list: "array", dict: "object", bool: "boolean"}[type(value)]
        assert fields[key]["type"] == expected
    assert result["data_source"]["knowledge_network_id"] == (network_id or KN_ID)
    assert visited and set(visited) == {network_id or KN_ID}


def test_tool_names_and_descriptions_fit_the_platform_limits():
    # Toolbox names and descriptions must satisfy the operator-integration validator:
    # word characters or Chinese only, at most 50 characters; descriptions at most 255.
    import re
    from function_catalog import native_tool_description
    assert len(native_tool_description()) <= 255
    for spec in FUNCTION_CATALOG.values():
        assert re.fullmatch(r"[\w\u4e00-\u9fff]{1,50}", spec["name"]), spec["name"]
        assert len(spec["description"]) <= 255, spec["name"]


@pytest.mark.parametrize("network_id", [None, "supply-release-b"])
def test_bundled_kit_schedule_writes_the_plan_as_the_caller(monkeypatch, network_id):
    from managed_execution import KN_ID
    from kit_schedule import OT_PLAN
    query = FakeObjectQuery({OT_PLAN: []})
    visited = []
    expected = network_id or KN_ID

    def scoped_query(**args):
        visited.append(args["kn_id"])
        return query(**args)

    sdk = types.ModuleType("sandbox_sdk")
    sdk.bkn = types.SimpleNamespace(query_object_instance=scoped_query)
    sdk.tool = lambda fn: fn
    calls = []

    def call(path, method="GET", body=None):
        calls.append((method, path, body))
        if method == "GET":
            assert f"/knowledge-networks/{expected}/object-types/{OT_PLAN}" in path
            return {"entries": [{"id": OT_PLAN, "data_source": {"type": "resource", "id": "res-plan"}}]}
        return {"id": path.rsplit("/", 1)[1]}
    osdk = types.ModuleType("bkn_osdk")
    osdk.call = call
    monkeypatch.setitem(sys.modules, "sandbox_sdk", sdk)
    monkeypatch.setitem(sys.modules, "bkn_osdk", osdk)
    for name in [m for m in sys.modules if m in ("fn", "managed_execution", "kit_schedule") or m.startswith("fn.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "path", list(sys.path))
    namespace: dict = {}
    exec(build_native_function_code(fixed_operation="kit_schedule"), namespace)
    options = {"kn_id": network_id} if network_id is not None else {}
    result = namespace["kit_schedule"](bill_no="YCD2026102100000073", product_code="P61-000331", line_code="L-SZ-UGV",
                                       planned_start="2027-04-12", planned_finish="2027-04-14", plan_status="已排",
                                       source_scenario="四月排产", planner="朱杰倩", **options)
    assert result["action"] == "created" and result["plan"]["kit_status"] == "齐套"
    assert visited and set(visited) == {expected}
    method, path, body = calls[-1]
    assert (method, path) == ("PUT", "/api/vega-backend/v1/resources/res-plan/data/KP-2026102100000073-P61-000331-01")
    assert body["plan_id"] == "KP-2026102100000073-P61-000331-01" and body["quantity"] == 1


def test_three_plan_actions_are_object_actions_run_by_the_kit_schedule_tool():
    from register_native_function_toolbox import kit_action_definitions, kit_tool_inputs
    inputs = {item["name"] for item in kit_tool_inputs()}
    actions = {a["id"]: a for a in kit_action_definitions("supply_ontology_hand", "box", "tool-kit")}
    assert set(actions) == {f"supply_ontology_hand_kitplan_{k}" for k in ("create", "adjust", "cancel")}
    for action in actions.values():
        assert action["operation_config"] == {"type": "object"}
        assert action["object_type_id"] == "supply_ontology_hand_kitplan"
        assert action["action_source"] == {"type": "tool", "box_id": "box", "tool_id": "tool-kit"}
        assert {p["name"] for p in action["parameters"]} <= inputs
    create = actions["supply_ontology_hand_kitplan_create"]
    rebased = kit_action_definitions("supply-release-b", "box", "tool-kit")
    assert {action["id"] for action in rebased} == set(actions)
    for action in rebased:
        parameter = next(item for item in action["parameters"] if item["name"] == "kn_id")
        assert (parameter["value_from"], parameter["value"]) == ("const", "supply-release-b")
    assert create["action_type"] == "add" and {p["value_from"] for p in create["parameters"] if p["name"] != "kn_id"} == {"property"}
    cancel = {p["name"]: p for p in actions["supply_ontology_hand_kitplan_cancel"]["parameters"]}
    assert cancel["plan_status"] == {"name": "plan_status", "type": "string", "value_from": "const",
                                     "comment": cancel["plan_status"]["comment"], "value": "已取消"}
    assert cancel["plan_id"]["value_from"] == "property"
    assert re.fullmatch(r"[\w一-鿿]{1,50}", KIT_SCHEDULE["name"]) and len(KIT_SCHEDULE["description"]) <= 255


def test_bundled_date_change_writes_one_approved_change(monkeypatch):
    from date_change import OT_CHANGE
    sdk = types.ModuleType("sandbox_sdk")
    sdk.tool = lambda fn: fn
    calls = []

    def call(path, method="GET", body=None):
        calls.append((method, path, body))
        if method == "GET":
            return {"entries": [{"id": OT_CHANGE, "data_source": {"type": "resource", "id": "res-change"}}]}
        return {"id": path.rsplit("/", 1)[1]}
    osdk = types.ModuleType("bkn_osdk")
    osdk.call = call
    monkeypatch.setitem(sys.modules, "sandbox_sdk", sdk)
    monkeypatch.setitem(sys.modules, "bkn_osdk", osdk)
    for name in [m for m in sys.modules if m in ("fn", "managed_execution", "date_change") or m.startswith("fn.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "path", list(sys.path))
    namespace: dict = {}
    exec(build_native_function_code(fixed_operation="date_change"), namespace)
    result = namespace["date_change"](form_type="采购改期申请", object_type="采购订单", object_key="CGDD001",
                                      item_code="M-1", field="交货日期", old_value="2027-03-01 00:00:00",
                                      new_value="2027-03-05", reason="供应商产能")
    method, path, body = calls[-1]
    assert method == "PUT" and path == f"/api/vega-backend/v1/resources/res-change/data/{body['change_id']}"
    assert body["approved_date"] == "2027-03-05" and body["old_date"] == "2027-03-01" and body["effective"] == "是"
    assert result["change"] == body

    namespace = {}
    exec(build_native_function_code(fixed_operation="alert_notice"), namespace)
    notice = namespace["alert_notice_tool"](to="a@x.com, b@x.com", alert_type="逾期欠货", object_type="销售订单",
                                            object_key="SO-1", object_name="客户甲")
    assert notice["sent"] is False and notice["to"] == ["a@x.com", "b@x.com"] and "SO-1" in notice["subject"]


def test_five_date_and_alert_actions_match_the_control_tower():
    from register_native_function_toolbox import action_tool_inputs, date_action_definitions
    actions = {a["id"]: a for a in date_action_definitions("supply_ontology_hand", "box",
                                                           {"date_change": "tool-dc", "alert_notice": "tool-al"})}
    assert set(actions) == {f"supply_ontology_hand_{k}" for k in
                            ("po_reschedule", "so_change_promise", "so_alert_email", "po_alert_email", "inv_alert_email")}
    for action in actions.values():
        tool = action["action_source"]["tool_id"]
        inputs = {p["name"] for p in action_tool_inputs("date_change" if tool == "tool-dc" else "alert_notice")}
        assert {p["name"] for p in action["parameters"]} <= inputs
        assert action["operation_config"] == {"type": "object"} and action["action_type"] == "modify"
    promise = {p["name"]: p for p in actions["supply_ontology_hand_so_change_promise"]["parameters"]}
    assert promise["qty"]["type"] == "number" and promise["old_value"]["value"] == "promised_delivery_date"
    assert {p["name"] for p in promise.values() if p["value_from"] == "input"} == {"new_value", "reason", "applicant"}
    assert actions["supply_ontology_hand_po_reschedule"]["object_type_id"] == "supply_ontology_hand_po"
    assert actions["supply_ontology_hand_inv_alert_email"]["action_source"]["tool_id"] == "tool-al"
