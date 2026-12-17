"""Exercise the Chinese decision centers without cluster credentials."""
import csv
import json
import runpy
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from installer import workshop_apps as apps
from installer.tests.test_workshop_apps import Workshop

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
ENERGY = SAMPLES / "energy-saref4ener-zh-cn"
FINANCE = SAMPLES / "financial-fibo-zh-cn"


def rows(sample, table):
    with (sample / "data" / (table + ".csv")).open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


class DecisionCentersTest(unittest.TestCase):
    def test_reports_reuse_one_class_and_reject_conflicts(self):
        for root, module in [(FINANCE, "limit_review_event"), (ENERGY, "dispatch_review_event")]:
            hook = runpy.run_path(str(root / "tools" / (module + ".py")))
            registry = []

            def cli(*args):
                if len(args) > 2:
                    self.assertEqual(args[2:4], ("-X", "POST"))
                    registry.extend(json.loads(args[-1])["entries"])
                return {"entries": registry}

            with self.assertRaises(ValueError):
                hook["ensure_event"](cli, "kn", False)
            for apply in (True, True, False):
                hook["ensure_event"](cli, "kn", apply)
            self.assertEqual(registry, [hook["EVENT"]])
            registry[0]["event"]["subject"] = "different"
            with self.assertRaises(ValueError):
                hook["ensure_event"](cli, "kn", True)
            self.assertEqual(len(registry), 1)

    def test_native_center_install_and_retry_with_local_function_ids(self):
        for root in (FINANCE, ENERGY, SAMPLES / "supply_ontology_hand"):
            network = json.loads((root / "sample.yaml").read_text())["spec"]["knowledgeNetwork"] if root != SAMPLES / "supply_ontology_hand" else {"id": root.name}
            spec = apps.specs(root, network["id"])[-1]
            kinds = {c["type"] for page in spec["pages"] for c in page["regions"]["cells"]}
            self.assertTrue({"programSchedulingGantt", "eventList", "taskInbox"} <= kinds, kinds)
            self.assertFalse(any(k.startswith("x-") for k in kinds))
            if root == ENERGY:
                catalog = {"ENERGY_zh_cn_Functions": {"dispatch_review": "tool-review"}}
            elif root == FINANCE:
                catalog = {}
            else:
                catalog = {"供应链原生计算函数": {"排产联动与逐级齐套评估": "tool-tree",
                                         "sh_trial_booking_check": "tool-check", "产线可生产": "tool-line"}}
                self.assertIn("resourceSchedulingGantt", kinds)
            api = Workshop(boxes={"local": next(iter(catalog.items()))} if catalog else {})
            recorded = []
            for _ in range(2):
                recorded = apps.install(api, [spec], network, recorded, toolboxes=["local"] if catalog else [])
                self.assertEqual(len(api.apps), 1)
                draft = api.apps[recorded[0]["id"]]["draft"]
                self.assertEqual({ref["tool"] for _, ref in apps.rule_refs(draft)},
                                 {tid for tools in catalog.values() for tid in tools.values()})

    def test_issuer_limit_change_with_observation_held_fixed(self):
        limits = {r["limit_id"]: r for r in rows(FINANCE, "mandate_limits")}
        before, after = [limits[k] for k in ("LIM-049-I1", "LIM-049-I1-NEXT")]
        observation = next(r for r in rows(FINANCE, "limit_assessments")
                           if r["assessment_id"] == "LA-LIM-049-I1-NEXT-5")
        for key in ("portfolio_id", "entity_id", "measure"):
            self.assertEqual(before[key], after[key])
        self.assertEqual(observation["view_kind"], "计划")
        value = Decimal(observation["observed_value"])
        self.assertLess(value, Decimal(before["threshold"]))
        self.assertEqual(value - Decimal(after["threshold"]), Decimal("0.047559"))

    def test_joint_dispatch_uses_shared_capacity(self):
        model = runpy.run_path(str(ENERGY / "tools/dispatch_model.py"))
        tables = {k: rows(ENERGY, k) for k in model["SOURCES"]}

        def call(path, method, body, headers):
            self.assertEqual(headers["X-HTTP-Method-Override"], "GET")
            source = tables[path.split("/")[-1]]
            offset = body["offset"]
            return {"datas": source[offset:offset + body["limit"]], "total_count": len(source)}

        scope = {}
        with patch.dict(sys.modules, sandbox_sdk=SimpleNamespace(tool=lambda f: f),
                        bkn_osdk=SimpleNamespace(call=call)):
            exec(model["definition"](ENERGY, "demo")["code"], scope)
            review = scope["dispatch_review"]
            self.assertEqual(review("2027-02-28", {"event": "EVT-061"}, {"events": []}), {"rows": []})
            result = review("2027-02-28", {"event": "EVT-061"}, {"events": tables["response_events"]})
        self.assertEqual(result["rows"], [dict(event_id="EVT-061", target_kw=380, eligible_kw=348,
                                              committed_kw=18, new_kw=324, total_kw=342,
                                              shortfall_kw=38, conclusion="需补调")])

    def test_only_approved_actions_write_simulated_business_results(self):
        for root, module, key, amount, before, after, shortfall in (
            (ENERGY, "dispatch_review_event", "EVT-061", 38, 342, 380, 0),
            (FINANCE, "limit_review_event", "LA-LIM-049-I1-NEXT-5", 3300,
             "17011.06", "13711.06", 0),
        ):
            with self.subTest(sample=root.name):
                self.exercise_order(root, module, key, amount, before, after, shortfall)

    def exercise_order(self, root, module, key, amount, before, after, shortfall):
        from uuid import uuid4
        tool = runpy.run_path(str(root / "tools" / (module + ".py")))
        spec = tool["SPEC"]
        app, task, ref = [str(uuid4()) for _ in range(3)]
        vote = dict(id="vote", scope=[ref], status="done", strategy="退回", reason="模拟执行", decided_by="owner")
        event = dict(id=ref, tasks=[dict(task_id=task, handling_id="vote")], event_type=spec["event"]["id"],
                     kn_id="kn", object_type=spec["event"]["event"]["subject"], object_key=key,
                     status="verified", detail=dict(evidence="evidence", amount=amount))
        ledger = []

        def call(path, method="GET", body=None, headers=None):
            if "/tasks/" in path:
                return dict(id=task, app_id=app, handlings=[vote])
            if "/events/" in path:
                return event
            if "/apps/" in path:
                return {"kn": {"id": "kn"}}
            if method == "PUT":
                self.assertEqual(path, "/api/vega-backend/v1/resources/sim/data/" + key)
                ledger.append(body)
                return {}
            table = path.split("/")[-1]
            found = ledger if table == spec["ledger"] else rows(root, table)
            if "condition" in body:
                c = body["condition"]
                found = [r for r in found if r[c["field"]] == c["value"]]
            n = body.get("offset", 0)
            return {"datas": found[n:n + body["limit"]], "total_count": len(found)}

        namespace = {}
        with patch.object(sys, "path", [str(root / "tools")] + sys.path), \
                patch.dict(sys.modules, sandbox_sdk=SimpleNamespace(tool=lambda f: f),
                           bkn_osdk=SimpleNamespace(call=call)):
            exec(tool["definition"]("kn", "sim")["code"], namespace)
            def execute():
                return namespace["apply_simulation"](key, task + ":" + ref)
            with self.assertRaises(ValueError):
                execute()
            vote["strategy"] = spec["decision"]
            event["detail"]["amount"] = 999999
            with self.assertRaises(ValueError):
                execute()
            self.assertEqual(ledger, [])
            event["detail"]["amount"] = amount
            self.assertIn("模拟执行完成", execute()["summary"])
            self.assertIn("未重复", execute()["summary"])
            self.assertEqual(len(ledger), 1)
            for col, expected in [("original", before), ("adjusted", after), ("remaining", shortfall)]:
                self.assertEqual(Decimal(ledger[0][col]), Decimal(expected))
            self.assertEqual(ledger[0]["request_ref"], ref)
