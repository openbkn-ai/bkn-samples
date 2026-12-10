import importlib.util
import unittest
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "samples/supply_ontology_hand/platform/verify_platform.py"
_SPEC = importlib.util.spec_from_file_location("verify_platform", _PATH)
VERIFY = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(VERIFY)


def _cli(answers: dict):
    def run(args):
        key = tuple(args[:2])
        if key not in answers:
            raise AssertionError(args)
        return answers[key]

    return run


class SupplyVerifyTest(unittest.TestCase):
    def test_data_smoke_does_not_mark_capabilities_ready(self):
        checks = VERIFY.build_checks(
            data_ok=True,
            components={"functions": True, "skills": True},
            run_cli=_cli(
                {
                    ("toolbox", "list"): {"data": []},
                    ("skill", "list"): {"data": []},
                }
            ),
        )
        by_name = {item["name"]: item["ok"] for item in checks}
        self.assertTrue(by_name["tables-discovered"])
        self.assertFalse(by_name["capability-callable"])
        self.assertFalse(by_name["skill-discoverable"])

    def test_enabled_tool_and_published_skills_pass(self):
        import sys

        sys.path.insert(0, str(VERIFY.SAMPLE_DIR / "tools"))
        from register_skills import local_skills
        from function_catalog import ACTION_TOOLS, DATE_ACTIONS, FUNCTION_CATALOG, KIT_PLAN_ACTIONS, KIT_SCHEDULE, PURCHASE_TRANSIT_QUERY, SCHEDULE_RULES
        from setup_metrics import definitions

        names = [{"name": name, "skill_id": name, "status": "published"} for name, _path in local_skills()]
        tools = [{"name": spec["name"], "tool_id": operation, "status": "enabled"}
                 for operation, spec in [*FUNCTION_CATALOG.items(), ("kit_schedule", KIT_SCHEDULE), *SCHEDULE_RULES.items(),
                                         ("purchase_transit_query", PURCHASE_TRANSIT_QUERY), *ACTION_TOOLS.items()]]
        bindings = [{"capability_type": "skill", "capability_id": item["skill_id"]} for item in names]
        bindings += [{"id": f"binding-{operation}", "capability_type": "function", "box_id": "box-1", "capability_id": operation}
                     for operation in [*FUNCTION_CATALOG, *SCHEDULE_RULES, "purchase_transit_query"]]
        actions = [{"id": f"supply_ontology_hand_kitplan_{key}", "operation_config": {"type": "object"},
                     "action_source": {"type": "tool", "box_id": "box-1", "tool_id": "kit_schedule"}} for key in KIT_PLAN_ACTIONS]
        actions += [{"id": f"supply_ontology_hand_{key}", "operation_config": {"type": "object"},
                     "action_source": {"type": "tool", "box_id": "box-1", "tool_id": item[2]}} for key, item in DATE_ACTIONS.items()]
        metrics = [{"definition": {"code": item["code"], "lifecycle": {"status": "published"}}} for item in definitions()]
        checks = VERIFY.build_checks(
            data_ok=True,
            components={"functions": True, "skills": True, "metrics": True},
            run_cli=_cli(
                {
                    ("toolbox", "list"): {"data": [{"box_name": VERIFY.BOX_NAME, "box_id": "box-1"}]},
                    ("tool", "list"): {"tools": tools},
                    ("bkn", "capability"): {"entries": bindings},
                    ("bkn", "action-type"): {"entries": actions},
                    ("skill", "list"): {"data": names},
                    ("call", "/api/bkn-backend/v1/object-metrics/capabilities"): {"metric_types": []},
                    ("call", "/api/bkn-backend/v1/knowledge-networks/supply_ontology_hand/object-metrics"
                             "?status=published&limit=500"): {"entries": metrics},
                }
            ),
        )
        self.assertEqual([item["name"] for item in checks if not item["ok"]], [])
        self.assertIn("metrics-published", [item["name"] for item in checks])

    def test_a_date_action_bound_to_another_tool_or_a_missing_metric_fails(self):
        import sys
        sys.path.insert(0, str(VERIFY.SAMPLE_DIR / "tools"))
        from function_catalog import ACTION_TOOLS, DATE_ACTIONS, FUNCTION_CATALOG, KIT_PLAN_ACTIONS, KIT_SCHEDULE, PURCHASE_TRANSIT_QUERY, SCHEDULE_RULES
        from setup_metrics import definitions
        tools = [{"name": spec["name"], "tool_id": operation, "status": "enabled"}
                 for operation, spec in [*FUNCTION_CATALOG.items(), ("kit_schedule", KIT_SCHEDULE), *SCHEDULE_RULES.items(),
                                         ("purchase_transit_query", PURCHASE_TRANSIT_QUERY), *ACTION_TOOLS.items()]]
        bindings = [{"id": f"binding-{operation}", "capability_type": "function", "box_id": "box-1", "capability_id": operation}
                    for operation in [*FUNCTION_CATALOG, *SCHEDULE_RULES, "purchase_transit_query"]]
        actions = [{"id": f"supply_ontology_hand_kitplan_{key}", "operation_config": {"type": "object"},
                    "action_source": {"type": "tool", "box_id": "box-1", "tool_id": "kit_schedule"}} for key in KIT_PLAN_ACTIONS]
        actions += [{"id": f"supply_ontology_hand_{key}", "operation_config": {"type": "object"},
                     "action_source": {"type": "tool", "box_id": "box-1", "tool_id": "alert_notice"}} for key in DATE_ACTIONS]
        run = _cli({
            ("toolbox", "list"): {"data": [{"box_name": VERIFY.BOX_NAME, "box_id": "box-1"}]},
            ("tool", "list"): {"tools": tools},
            ("bkn", "capability"): {"entries": bindings},
            ("bkn", "action-type"): {"entries": actions},
            ("call", "/api/bkn-backend/v1/object-metrics/capabilities"): {"metric_types": []},
            ("call", "/api/bkn-backend/v1/knowledge-networks/supply_ontology_hand/object-metrics"
                     "?status=published&limit=500"): {"entries": [
                {"definition": {"code": item["code"], "lifecycle": {"status": "published"}}} for item in definitions()[1:]]},
        })
        self.assertFalse(VERIFY.capability_ready(run))
        self.assertFalse(VERIFY.metrics_ready(run))

    def test_a_platform_without_object_metrics_passes_the_metric_check(self):
        def run(args):
            raise RuntimeError("openbkn command failed: 404 page not found")
        self.assertTrue(VERIFY.metrics_ready(run))

    def test_published_tools_without_actions_or_skill_bindings_fail(self):
        import sys
        sys.path.insert(0, str(VERIFY.SAMPLE_DIR / "tools"))
        from function_catalog import FUNCTION_CATALOG
        from register_skills import local_skills
        run = _cli({
            ("toolbox", "list"): {"data": [{"box_name": VERIFY.BOX_NAME, "box_id": "box-1"}]},
            ("tool", "list"): {"tools": [{"name": spec["name"], "tool_id": operation, "status": "enabled"}
                                             for operation, spec in FUNCTION_CATALOG.items()]},
            ("skill", "list"): {"data": [{"name": name, "skill_id": name, "status": "published"}
                                            for name, _path in local_skills()]},
            ("bkn", "capability"): {"entries": []},
            ("bkn", "action-type"): {"entries": []},
        })
        self.assertFalse(VERIFY.capability_ready(run))
        self.assertFalse(VERIFY.skills_ready(run))

    def test_absent_functions_and_skills_are_not_required(self):
        calls = []

        def run(args):
            calls.append(args)
            raise AssertionError(args)

        checks = VERIFY.build_checks(data_ok=True, components={"functions": False, "skills": False}, run_cli=run)
        self.assertEqual([item["name"] for item in checks], list(VERIFY.DATA_CHECKS))
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()


class SupplyMountedFunctionTest(unittest.TestCase):
    def test_an_entry_derived_from_an_action_is_not_a_mount(self):
        import sys
        sys.path.insert(0, str(VERIFY.SAMPLE_DIR / "tools"))
        from function_catalog import FUNCTION_CATALOG, KIT_PLAN_ACTIONS, KIT_SCHEDULE, PURCHASE_TRANSIT_QUERY, SCHEDULE_RULES
        tools = [{"name": spec["name"], "tool_id": operation, "status": "enabled"}
                 for operation, spec in [*FUNCTION_CATALOG.items(), ("kit_schedule", KIT_SCHEDULE), *SCHEDULE_RULES.items(),
                                         ("purchase_transit_query", PURCHASE_TRANSIT_QUERY)]]
        derived = [{"id": "", "capability_type": "function", "box_id": "box-1", "capability_id": operation,
                    "sources": [{"kind": "action_type"}]} for operation in [*FUNCTION_CATALOG, *SCHEDULE_RULES, "purchase_transit_query"]]
        actions = [{"id": f"supply_ontology_hand_kitplan_{key}", "operation_config": {"type": "object"},
                    "action_source": {"type": "tool", "box_id": "box-1", "tool_id": "kit_schedule"}} for key in KIT_PLAN_ACTIONS]
        ready = VERIFY.capability_ready(_cli({
            ("toolbox", "list"): {"data": [{"box_name": VERIFY.BOX_NAME, "box_id": "box-1"}]},
            ("tool", "list"): {"tools": tools},
            ("bkn", "capability"): {"entries": derived},
            ("bkn", "action-type"): {"entries": actions},
        }))
        self.assertFalse(ready)
