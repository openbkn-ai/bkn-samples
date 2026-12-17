"""Guard the portable scheduling exports and their installed packages."""
import unittest
from pathlib import Path

from installer import workshop_apps as apps

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


class SchedulingExportsTest(unittest.TestCase):
    def test_no_legacy_placements_in_samples(self):
        for path in SAMPLES.glob("*/workshop/apps/*.app.yaml"):
            with self.subTest(path=path):
                spec = apps.load(path)
                self.assertNotIn("scheduleModel", spec)
                for page in spec["pages"]:
                    for cells in page["regions"].values():
                        for cell in cells:
                            self.assertNotEqual(cell["type"], "scheduleGantt")

    def test_kit_views_keep_plan_actions_and_share_scope(self):
        for network in ("supply_ontology_hand", "supply_ontology_en"):
            with self.subTest(network=network):
                folder = SAMPLES / network
                spec = apps.load(folder / "workshop/apps/kit-schedule.app.yaml")
                packages = apps.component_types(folder)
                self.assertEqual(apps.validate(spec, network, packages), [])
                configs = {cell["type"]: cell["config"] for page in spec["pages"] for cell in page["regions"]["cells"]}
                scope = configs["x-openbkn.demandScope"]
                project = configs["x-openbkn.programSchedulingGantt"]
                plan = configs["x-openbkn.resourceSchedulingGantt"]
                self.assertEqual(scope["source"], project["source"])
                self.assertEqual(scope["billOutput"], project["scopeBill"])
                self.assertEqual(scope["productOutput"], project["scopeProduct"])
                self.assertEqual(plan["linkBill"], scope["billOutput"])
                self.assertEqual(plan["linkProduct"], scope["productOutput"])
                self.assertEqual(len(list(apps.rule_refs(spec))), 2)
                sources = {s["id"]: s for s in spec["sources"]}
                for source, operation in [("source", "adjust"), ("backlogSource", "create")]:
                    view = sources[plan[source]]
                    ops = sources[view["from"]["source"]]["operations"]
                    op = next(o for o in ops if o["id"] == plan[operation + "Operation"])
                    self.assertEqual(op["action"]["id"], network + "_kitplan_" + operation)
                self.assertEqual(plan["demandBill"], scope["bill"])
                self.assertEqual(plan["demandProduct"], scope["product"])
                self.assertTrue(plan["matchDemand"])
                self.assertEqual(sources[plan["calendarSource"]]["objectType"], network + "_stoppage")
