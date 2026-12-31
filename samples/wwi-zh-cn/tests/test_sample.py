"""Offline checks of the WWI sample: its definitions agree, its functions follow the rules, it installs on each edition."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1]))


def module(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


DB = module("wwi_database", "db/database.py")
PLATFORM = module("wwi_platform", "platform/network.py")
APP = yaml.safe_load((ROOT / "workshop/apps/purchasing.app.yaml").read_text(encoding="utf-8"))
OBJECTS = PLATFORM.object_types()


def definition(kind, name):
    return (ROOT / "kn" / kind / (name + ".bkn")).read_text(encoding="utf-8")


def names(kind):
    return {path.stem for path in (ROOT / "kn" / kind).glob("*.bkn")}


def walk(node):
    if isinstance(node, dict):
        yield node
    for child in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
        yield from walk(child)


class Platform:
    """The parts of the platform the hook and the functions call, kept in memory."""

    def __init__(self, tables=None):
        self.stores = {name: {} for name in PLATFORM.DATASETS}
        self.tables = tables or {}
        self.network, self.tools, self.calls = None, {}, []

    def rows(self, resource):
        name = resource.lower().removeprefix("wwi_dataset_").removeprefix("wwi_resource_")
        return self.stores[name] if name in self.stores else {i: row for i, row in enumerate(self.tables.get(name, []))}

    def data(self, method, path, body=None):
        resource, _, keys = path.removeprefix(PLATFORM.VEGA + "/").partition("/data")
        store, keys = self.rows(resource), [key for key in keys.strip("/").split(",") if key]
        if method == "PUT" and keys:
            store[keys[0]] = dict(body)
            return {}
        if method == "PUT":
            store.update({row["_id"]: {k: v for k, v in row.items() if k != "_id"} for row in body["entries"]})
            return {"entries": [{"status": 200} for _ in body["entries"]]}
        if method == "DELETE":
            for key in keys:
                del store[key]
            return {}
        condition = body.get("filter_condition")
        wanted = {c["field"]: c["value"] for c in (condition.get("sub_conditions") or [condition])} if condition else {}
        found = [dict(row) for row in store.values() if all(row[k] == v for k, v in wanted.items())]
        for order in body.get("sort", []):
            found.sort(key=lambda row: row[order["field"]], reverse=order["direction"] == "desc")
        return {"entries": found[:body["paging"]["limit"]], "total_count": len(found)}

    def api(self, method, path, body=None, headers=None):
        self.calls.append((method, path))
        if path == PLATFORM.VEGA:
            return {"id": "WWI_DATASET_" + body["name"].upper()}
        if path == PLATFORM.VEGA + "/query":
            return {"entries": [{"stock_item_id": k, "suggested_outers": v} for k, v in PLATFORM.BASELINE.items()]}
        if path.startswith(PLATFORM.VEGA):
            return self.data(method, path, body)
        if path == PLATFORM.TOOLS:
            return {"box_id": "WWI_BOX_PURCHASING"}
        if path.endswith("/tool"):
            identity = f"tool-{len(self.tools)}"
            self.tools[identity] = body["function_input"]
            return {"success_ids": [identity]}
        if path.startswith(PLATFORM.TOOLS):
            return {"tools": [{"tool_id": key, "status": "enabled"} for key in self.tools]}
        if "/object-types/" in path:
            self.network["colors"][path.split("/")[-1].split("?")[0]] = body["color"]
            return {}
        return self.network

    def cli(self, *args):
        if args[:3] == ("vega", "resource", "list"):
            if "dataset" in args:
                return []
            return [{"name": "wwi_zh_cn." + name, "id": "WWI_RESOURCE_" + name.upper()}
                    for name in [*DB.definitions("tables.sql"), *DB.definitions("views.sql")]]
        if args[:2] == ("bkn", "list"):
            return []
        if args[:2] == ("bkn", "push"):
            self.pushed(args[2])
        return {}

    def pushed(self, folder):
        text = "".join(path.read_text(encoding="utf-8") for path in folder.rglob("*.bkn"))
        assert not re.search(r"wwi_(resource|dataset|box|tool)_", text), "a token was not replaced"
        head = yaml.safe_load((folder / "network.bkn").read_text(encoding="utf-8").split("---")[1])
        read = lambda kind: {p.stem: p.read_text(encoding="utf-8") for p in (folder / kind).glob("*.bkn")}
        self.network = {"tags": head["tags"], "colors": {}, "object_types": [
            {"id": name, "data_source": {"id": re.search(r"^\| resource \| (\S+)", body, re.M)[1]},
             "data_properties": [{"name": item["property"]} for item in OBJECTS[name][1]]}
            for name, body in read("object_types").items()],
            "relation_types": [{"id": name} for name in read("relation_types")],
            "action_types": [{"id": name, "action_source": dict(zip(("box_id", "tool_id"), re.search(
                r"^\| tool \| (\S+) \| (\S+) \|", body, re.M).groups()))} for name, body in read("action_types").items()]}


class DefinitionTests(unittest.TestCase):
    def test_properties_are_columns_of_their_source(self):
        columns = {name: set(re.findall(r"^  `(\w+)`", text, re.M)) for name, text in DB.definitions("tables.sql").items()}
        views = DB.definitions("views.sql")
        columns["stock_item_supply"] = columns["stock_items"] | columns["stock_item_holdings"] | set(
            re.findall(r"AS (\w+)", views["stock_item_supply"]))
        columns["customer_backlog"] = set(re.findall(r"(?:AS |\w\.)(\w+)(?=,|\n)", views["customer_backlog"]))
        for name, (token, properties) in OBJECTS.items():
            if name not in PLATFORM.DATASETS:
                with self.subTest(name):
                    self.assertLessEqual({item["name"] for item in properties}, columns[token.removeprefix("wwi_resource_")])

    def test_snapshot_matches_the_lock_and_dataset_objects(self):
        tables, _ = DB.snapshot()
        self.assertEqual(set(tables), set(DB.definitions("tables.sql")))
        count = yaml.safe_load((ROOT / "sample.yaml").read_text(encoding="utf-8"))["spec"]["database"]["expectedTables"]
        self.assertEqual(len(tables) + len(DB.VIEWS), count)
        for name, key in PLATFORM.DATASETS.items():
            rows = PLATFORM.dataset_rows(name)
            self.assertEqual(len({row["_id"] for row in rows}), len(rows))
            self.assertEqual({field for row in rows for field in row} - {"_id"}, {item["name"] for item in OBJECTS[name][1]})

    def test_relations_and_actions_refer_to_defined_objects(self):
        fields = {name: {item["property"] for item in properties} for name, (_, properties) in OBJECTS.items()}
        for name in names("relation_types"):
            text = definition("relation_types", name)
            source, target = re.search(r"^\| (\w+) \| (\w+) \| direct \|", text, re.M).groups()
            left, right = re.search(r"Mapping Rules.*?^\| (\w+) \| (\w+) \|$", text, re.M | re.S).groups()
            self.assertIn(left, fields[source], name)
            self.assertIn(right, fields[target], name)
        inputs = {item["id"]: {i["name"]: i["required"] for i in item["inputs"]} for item in PLATFORM.functions()["functions"]}
        for name in names("action_types"):
            text = definition("action_types", name)
            tool = re.search(r"wwi_tool_(\w+)", text)[1]
            bound = re.search(r"Bound Object.*?^\| (\w+) \|$", text, re.M | re.S)[1]
            parameters = dict(re.findall(r"^\| (\w+) \| \w+ \|  \|  \| \w+ \| (\w*) \|", text, re.M))
            self.assertLessEqual(set(parameters), set(inputs[tool]), name)
            self.assertLessEqual({key for key, required in inputs[tool].items() if required}, set(parameters), name)
            self.assertLessEqual({value for value in parameters.values() if value}, fields[bound], name)

    def test_files_carry_no_identity_of_another_platform(self):
        for path in ROOT.rglob("*"):
            if path.suffix in (".bkn", ".json", ".yaml", ".py", ".js", ".md", ".sql"):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-", path.name)

    def test_app_uses_what_the_network_and_package_define(self):
        from installer import workshop_apps
        self.assertEqual(workshop_apps.validate(APP, PLATFORM.KN, workshop_apps.component_types(ROOT), {}), [])
        self.assertTrue(workshop_apps.packages(ROOT))
        box = PLATFORM.functions()
        for _, ref in workshop_apps.rule_refs(APP):
            self.assertEqual(ref["boxName"], box["name"])
            self.assertIn(ref["name"], {item["name"] for item in box["functions"]})
        pages, sources = {page["id"] for page in APP["pages"]}, {source["id"] for source in APP["sources"]}
        for source in APP["sources"]:
            self.assertTrue(source["objectType"].startswith("model:") or source["objectType"] in OBJECTS, source["id"])
        for node in walk(APP):
            self.assertNotEqual(node.get("type"), "analysisView", "analyses belong to one platform")
            for key, allowed in (("opens", pages), ("page", pages), ("action", names("action_types")), ("source", sources | {"upload"})):
                if isinstance(node.get(key), str):
                    self.assertIn(node[key], allowed, key)
            for key in ("path", "link"):
                steps = node.get(key)
                for step in [steps] if isinstance(steps, str) else steps or []:
                    self.assertIn(step, names("relation_types"))


class FunctionTests(unittest.TestCase):
    def setUp(self):
        item = {"supplier_id": 7, "quantity_per_outer": 24, "last_cost_price": "7.50", "outer_package_id": 6}
        orders = [(1, "2026-09-30"), (2, "2026-10-01"), (3, "2025-01-05")]
        self.platform = Platform({
            "stock_item_supply": [{"stock_item_id": 193, **item}, {"stock_item_id": 204, **item},
                                  {"stock_item_id": 1, **item, "supplier_id": 5}],
            "suppliers": [{"supplier_id": 7, "delivery_method_id": 2, "primary_contact_person_id": 33}],
            "customers": [{"customer_id": 50}],
            "orders": [{"order_id": key, "customer_id": 50, "order_date": day} for key, day in orders],
            "order_lines": [{"order_id": key, "stock_item_id": 193, "line_status": "未拣完", "quantity": 100} for key, _ in orders]})
        for name in PLATFORM.DATASETS:
            self.platform.stores[name] = {row.pop("_id"): row for row in PLATFORM.dataset_rows(name)}
        call = lambda path, method="GET", body=None, headers=None: self.platform.data(method, path, body)
        stubs = {"bkn_osdk": types.SimpleNamespace(call=call), "sandbox_sdk": types.SimpleNamespace(tool=lambda f: f)}
        self.functions = {}
        with patch.dict(sys.modules, stubs):
            for definition_ in PLATFORM.functions()["functions"]:
                scope = {}
                exec(compile(definition_["code"], definition_["id"], "exec"), scope)
                self.functions[definition_["id"]] = scope[definition_["id"]]

    def run_function(self, name, **values):
        return self.functions[name](**values)

    def refuse(self, name, message, **values):
        with self.assertRaisesRegex(ValueError, message):
            self.run_function(name, **values)

    def test_purchase_order_from_draft_to_submitted(self):
        run, orders, lines = self.run_function, self.platform.stores["purchase_order"], self.platform.stores["purchase_order_line"]
        number = run("po_create", stock_item_id=193.0, ordered_outers=305.0, expected_delivery_date="2027-01-12")["po_no"]
        self.assertEqual(number, "PO02075")
        self.assertEqual((orders[number]["total_amount"], orders[number]["contact_person_id"]), (54900.0, 33))
        run("line_add", po_no=number, stock_item_id=204, ordered_outers=10)
        self.refuse("line_add", "不由供应商", po_no=number, stock_item_id=1, ordered_outers=1)
        self.refuse("line_add", "已有商品", po_no=number, stock_item_id=204, ordered_outers=1)
        run("line_update", line_no=number + "-1", ordered_outers=300, change_reason="按有效需求")
        self.assertEqual((orders[number]["line_count"], orders[number]["total_amount"]), (2, 55800.0))
        run("line_delete", line_no=number + "-2")
        run("po_submit", po_no=number)
        self.assertEqual((orders[number]["po_status"], lines[number + "-1"]["line_status"]), ("待到货", "待到货"))
        self.refuse("po_delete", "只有草稿可以删除", po_no=number)
        self.refuse("po_update", "不能早于", po_no=number, expected_delivery_date="2026-12-01")
        self.refuse("line_update", "修改原因", line_no=number + "-1", ordered_outers=1, change_reason=" ")
        self.assertEqual(set(orders[number]), {item["name"] for item in OBJECTS["purchase_order"][1]})
        self.assertEqual(set(lines[number + "-1"]), {item["name"] for item in OBJECTS["purchase_order_line"][1]})

    def test_backlog_confirmation(self):
        run, store = self.run_function, self.platform.stores["backlog_confirmation"]
        created = run("bc_create", stock_item_id=193, customer_id=50, due_date="2027-01-08")
        number = created["confirm_no"]
        self.assertEqual((number, created["backlog_qty"]), ("BC0015", 200))  # the order of 2026-10-01 is current demand
        self.assertEqual(set(store[number]), {item["name"] for item in OBJECTS["backlog_confirmation"][1]})
        self.refuse("bc_create", "已有确认单", stock_item_id=193, customer_id=50, due_date="2027-01-08")
        self.refuse("bc_reply", "0 到 200", confirm_no=number, confirmed_qty=201)
        self.assertEqual(run("bc_reply", confirm_no=number, confirmed_qty=50)["customer_reply"], "部分需要")
        self.refuse("bc_delete", "不能删除", confirm_no=number)
        run("bc_delete", confirm_no="BC0009")
        self.assertNotIn("BC0009", store)

    def test_plan_trial(self):
        item = {"stock_item_id": 193, "stock_item_name": "A", "quantity_on_hand": 50, "quantity_per_outer": 24,
                "effective_demand_qty": 7368, "stale_demand_qty": 59928}
        line = {"line_no": "PO02070-1", "stock_item_id": 193, "ordered_outers": 2803, "unit_price_per_outer": 180}
        inputs = {"items": [item], "lines": [line], "replies": [row for row in self.platform.stores["backlog_confirmation"].values()]}
        plan = lambda **params: self.run_function("plan_trial", params=params, inputs=inputs)["rows"][0]
        self.assertEqual(plan(keep_rate=0, use_reply="不计入")["required"], 305)
        self.assertEqual(plan(keep_rate=0, use_reply="计入")["kept_qty"], 120)
        self.assertEqual(plan(keep_rate=100, use_reply="不计入")["need_qty"], 67296)


class InstallTests(unittest.TestCase):
    def hook(self, mode, platform, folder, edition):
        payload = {"sample": PLATFORM.SAMPLE, "version": "0.1.0", "edition": edition,
                   "knowledgeNetwork": {"id": PLATFORM.KN}, "catalog": {"id": "catalog"}}
        paths = {"BKN_SAMPLE_INPUT": folder / "input", "BKN_SAMPLE_OUTPUT": folder / "output", "BKN_SAMPLE_RECEIPT": folder / "receipt"}
        PLATFORM.persist(paths["BKN_SAMPLE_INPUT"], payload)
        with patch.dict(os.environ, {key: str(value) for key, value in paths.items()}), \
                patch.object(PLATFORM, "api", platform.api), patch.object(PLATFORM, "cli", platform.cli), \
                patch.object(sys, "argv", ["network.py", mode]), contextlib.redirect_stdout(io.StringIO()):
            PLATFORM.main()
        return PLATFORM.load(paths["BKN_SAMPLE_OUTPUT"])

    def test_each_edition_installs_and_retries_without_reloading(self):
        for edition in ("community", "professional", "enterprise"):
            with self.subTest(edition), tempfile.TemporaryDirectory() as temporary:
                platform, folder = Platform(), Path(temporary)
                result = self.hook("install", platform, folder, edition)
                community = edition == "community"
                self.assertEqual(result["resources"]["ownedExecution"]["toolboxes"], [] if community else ["WWI_BOX_PURCHASING"])
                self.assertEqual(len(platform.tools), 0 if community else 12)
                self.assertEqual(len(platform.network["action_types"]), 0 if community else 13)
                self.assertEqual(platform.network["colors"], PLATFORM.COLORS)
                platform.stores["purchase_order"]["PO02074"]["remark"] = "changed by a user"
                platform.calls.clear()
                self.hook("install", platform, folder, edition)
                self.hook("verify", platform, folder, edition)
                self.assertEqual([call for call in platform.calls if call[0] != "GET"], [])
                self.assertEqual(platform.stores["purchase_order"]["PO02074"]["remark"], "changed by a user")

    def test_a_network_of_someone_else_is_left_alone(self):
        platform = Platform()
        listing = platform.cli
        platform.cli = lambda *args: [{"id": PLATFORM.KN, "tags": ["mine"]}] if args[:2] == ("bkn", "list") else listing(*args)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(ValueError, "ownership"):
            self.hook("install", platform, Path(temporary), "enterprise")
        self.assertEqual(platform.calls, [])


if __name__ == "__main__":
    unittest.main()
