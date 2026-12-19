"""Contract checks for all three standalone enterprise packages."""
import csv
from decimal import Decimal, ROUND_DOWN, ROUND_CEILING
from pathlib import Path
import sys
from unittest.mock import Mock, patch
import runpy
import unittest
import yaml
from installer.workshop_apps import specs

ROOT = Path(__file__).resolve().parents[2] / 'samples'


class RiskTests(unittest.TestCase):
    def setUp(self):
        self.paths = [
            ROOT / "supply_ontology_hand/tools/scheduling/monitor.json",
            ROOT / "energy-saref4ener-zh-cn/tools/monitor.json",
            ROOT / "financial-fibo-zh-cn/tools/monitor.json",
        ]

    def test_native_recognition(self):
        for path in self.paths:
            module = runpy.run_path(str(path.with_name("risk_monitor.py")))
            definitions = list(module["definitions"]())
            rules = [s for kind, s in definitions if kind == "action-types"]
            expected = 5 if "supply_ontology_hand" in path.parts else 2
            self.assertEqual(len(rules), expected)
            self.assertEqual(len({r["operation_config"]["event_class"] for r in rules}), expected)
            for rule in rules:
                self.assertEqual(rule["operation_config"]["type"], "event")
                self.assertNotIn("action_source", rule)
                self.assertIn(" AS key", rule["operation_config"]["targets"]["cypher"]["query"])
                minute = {"request_missing_check":1, "order_missing_check":2, "arrival_shortfall_check":3}.get(rule["id"],0)
                self.assertEqual(rule["schedule"]["expression"], f"{minute} 8 * * *")
                self.assertEqual(rule["schedule"]["timezone"], "Asia/Shanghai")

    def test_risk_inboxes_are_separate_from_approval(self):
        for path in self.paths:
            sample = path.parents[2] if path.parent.name == "scheduling" else path.parents[1]
            apps = specs(sample, sample.name.replace("-", "_"))
            app, = [a for a in apps if any(p["id"] == "riskTracking" for p in a["pages"])]
            page, = [p for p in app["pages"] if p["id"] == "riskTracking"]
            types = {e["id"]: e for e in app["eventTypes"]}
            risk = yaml.safe_load(path.read_text())["rules"]
            ids = [r["id"] for r in risk]
            self.assertEqual(len(set(types) - set(ids)), 1)
            for r in risk:
                self.assertEqual(types[r["id"]]["dueHours"], r["hours"])
                self.assertNotIn("report", types[r["id"]])
            cells = page["regions"]["cells"]
            self.assertEqual([c["config"]["types"] for c in cells if c["type"] == "eventList"],
                             [["delivery_material","request_missing","order_missing","arrival_shortfall"],["booking_pending"]] if len(ids)==5 else [[ids[0]],[ids[1]]])
            inbox, = [c for c in cells if c["type"] == "taskInbox"]
            self.assertCountEqual(inbox["config"]["types"], ids)
            self.assertFalse(inbox["config"].get("approvalMode"))

    @patch("time.sleep")
    def test_supply_rule_trial_retries_only_transient_creates(self, sleep):
        create = runpy.run_path(str(self.paths[0].with_name("risk_monitor.py")))["create_definition"]
        spec = {"id": "order_missing_check"}
        route = "/test/action-types"
        failure = RuntimeError("trial: the Cypher query failed: BknBackend.Cypher.QueryFailed")
        empty = {"entries": []}
        api = Mock(side_effect=[failure, empty, {}])
        create(api, route, "action-types", spec)
        self.assertEqual(api.call_count, 3)
        self.assertEqual(api.call_args_list[0], api.call_args_list[2])
        sleep.assert_called_once_with(2)

        # If the first request was persisted, only the caller's readback remains.
        api = Mock(side_effect=[failure, {"entries": [spec]}])
        create(api, route, "action-types", spec)
        self.assertEqual(api.call_count, 2)
        self.assertEqual(api.call_args.args, (route + "?limit=200",))

        for kind, errors in [
            ("action-types", [failure, empty, failure, empty, failure]),
            ("action-types", [RuntimeError("permission denied")]),
            ("object-types", [failure]),
        ]:
            api = Mock(side_effect=errors)
            with self.assertRaises(RuntimeError):
                create(api, "/test/" + kind, kind, spec)
            self.assertEqual(api.call_count, len(errors))

    def test_repeat_install_neither_duplicates_nor_approves(self):
        for path in self.paths:
            m = runpy.run_path(str(path.with_name("risk_monitor.py")))
            stored = {}
            checks = {}
            missing = {"request_missing"} if "supply_ontology_hand" in path.parts else set()
            def api(path, body=None, method=None):
                route = path.split("/knowledge-networks/test/")[1].split("?")[0]
                kind, *parts = route.split("/")
                if kind == "action-schedules":
                    if method == "POST":
                        self.assertEqual(parts[-1], "run")
                        code = parts[0].removesuffix("_check")
                        self.assertIn(code, m["EVENTS"])
                        if code in missing:
                            missing.remove(code)
                            return {}  # a downstream failure produced no fresh success
                        checks[code] = dict(event_type=code, status="ok",
                                            last_ok=checks.get(code, {}).get("last_ok", 0) + 1)
                        return {}
                    return dict(entries=[dict(action_type_id=k, id=k, status="active")
                                         for k in stored["action-types"]])
                if kind == "rule-checks":
                    return dict(entries=list(checks.values()))
                bucket = stored.setdefault(kind, {})
                if body:
                    spec, = body["entries"]
                    self.assertNotIn(spec["id"], bucket)
                    bucket[spec["id"]] = spec
                return dict(entries=[bucket[parts[0]]] if parts else list(bucket.values()))
            with patch("time.sleep"):
                for apply in (True, True, False):
                    m["install_monitor"](api, "test", apply)
                self.assertFalse(missing)
                if "request_missing" in checks:
                    stale = checks.pop("request_missing")
                    with self.assertRaises(RuntimeError):
                        m["install_monitor"](api, "test", False)
                    checks["request_missing"] = stale
            self.assertEqual({k: v["last_ok"] for k, v in checks.items()}, dict.fromkeys(m["EVENTS"], 2))
            next(iter(stored["action-types"].values()))["schedule"]["expression"] = "0 0 * * *"
            with self.assertRaises(ValueError):
                m["install_monitor"](api, "test", True)

    def test_delivery_and_resource_evidence_are_independent(self):
        for path in self.paths:
            spec = yaml.safe_load(path.read_text())
            goal, resources = (r["query"] for r in spec["rules"][:2])
            if "supply_ontology_hand" in path.parts:
                self.assertNotIn("sh_trial_booking", goal)
                self.assertIn("sh_trial_booking", resources)
                self.assertNotIn("mrp", resources)
            else:
                ledger = spec["links"][0][3]
                self.assertIn(ledger, goal)
                self.assertNotIn(ledger, resources)
                self.assertIn("remaining", goal)
                self.assertIn("executed_at", goal)

    def test_dispatch_baseline_uses_joint_capacity(self):
        tools = ROOT / "energy-saref4ener-zh-cn/tools"
        with patch.object(sys, "path", [str(tools), *sys.path]), patch.dict(sys.modules):
            module = runpy.run_path(str(tools / "dispatch_baseline.py"))
            rows = list(module["plans"]())
        self.assertEqual(len(rows), len({r["event_id"] for r in rows}))
        peak, = [r for r in rows if r["event_id"] == "EVT-061"]
        self.assertEqual(peak["available_kw"], 342)
        self.assertEqual(peak["as_of"], "2027-02-28")

    def test_planned_reduction_boundary(self):
        tools = ROOT / "financial-fibo-zh-cn/tools"
        app, = specs(tools.parent, "financial_fibo_zh_cn")
        checks, = [source for source in app["sources"] if source["id"] == "checks"]
        self.assertGreaterEqual(checks["formats"]["overAmount"]["decimals"], 4)
        self.assertEqual(checks["formats"]["ceiling"]["decimals"], 6)

        def lookup(table, field, key):
            with (tools.parent / "data" / (table + ".csv")).open(encoding="utf-8-sig") as stream:
                row, = [r for r in csv.DictReader(stream) if r[field] == key]
                return row
        simulate = runpy.run_path(str(tools / "simulate.py"), init_globals={
            "lookup": lookup, "require": self.assertTrue, "Decimal": Decimal, "ROUND_DOWN": ROUND_DOWN
        })["simulate"]
        key = "LA-LIM-049-I1-NEXT-5"
        result = simulate(key, Decimal("3300"))
        self.assertEqual(result["adjusted"], "13711.06")
        self.assertEqual(result["after_value"], "19.9534%")
        minimum = (Decimal(result["original"]) - Decimal(result["basis"]) * Decimal("0.20")).quantize(
            Decimal("0.01"), rounding=ROUND_CEILING)
        self.assertEqual(minimum, Decimal("3268.01"))
        self.assertEqual(simulate(key, minimum)["remaining"], "0.00")
        self.assertEqual(simulate(key, minimum - Decimal("0.01"))["remaining"], "0.01")
