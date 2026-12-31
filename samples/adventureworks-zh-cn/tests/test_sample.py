"""Offline checks of the AdventureWorks sample: its definitions agree and it installs on an in-memory platform."""

import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import sys
import tempfile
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


DB = module("adventureworks_database", "db/database.py")
PLATFORM = module("adventureworks_platform", "platform/network.py")
APP = yaml.safe_load((ROOT / "workshop/apps/operations.app.yaml").read_text(encoding="utf-8"))
OBJECTS = PLATFORM.object_types()
FIELDS = {name: {item["property"] for item in properties} for name, (_, properties) in OBJECTS.items()}


def relations():
    found = {}
    for path in (ROOT / "kn/relation_types").glob("*.bkn"):
        text = path.read_text(encoding="utf-8")
        ends = re.search(r"^\| (\w+) \| (\w+) \| direct \|", text, re.M).groups()
        found[path.stem] = (*ends, *re.search(r"Mapping Rules.*?^\| (\w+) \| (\w+) \|$", text, re.M | re.S).groups())
    return found


def walk(node, source=None):
    """Every mapping of a component with the source its fields belong to."""
    if isinstance(node, dict):
        source = node.get("source", source)
        yield node, source
    for child in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
        yield from walk(child, source)


class Platform:
    """The parts of the platform the hook calls, kept in memory."""

    def __init__(self, existing=None):
        self.network, self.existing, self.pushes = None, existing or [], 0

    def api(self, method, path, body=None):
        if path == PLATFORM.VEGA + "/query":
            return {"entries": [dict(zip(("work_order_count", "late_count"), PLATFORM.BASELINE))]}
        return self.network

    def cli(self, *args):
        if args[:3] == ("vega", "resource", "list"):
            return [{"name": "adventureworks_zh_cn." + name, "id": "RESOURCE_" + name.upper()}
                    for name in [*DB.definitions("tables.sql"), *DB.DERIVED]]
        if args[:2] == ("bkn", "list"):
            return self.existing
        if args[:2] == ("bkn", "push"):
            self.pushed(args[2])
        return {}

    def pushed(self, folder):
        assert not re.search(PLATFORM.TOKEN, "".join(p.read_text(encoding="utf-8") for p in folder.rglob("*.bkn")))
        head = yaml.safe_load((folder / "network.bkn").read_text(encoding="utf-8").split("---")[1])
        listed = lambda kind: [{"id": path.stem} for path in (folder / kind).glob("*.bkn")]
        self.pushes += 1
        self.network = {"tags": head["tags"], "relation_types": listed("relation_types"), "concept_groups": listed("concept_groups"),
                        "object_types": [{"id": name, "data_properties": [{"name": field} for field in FIELDS[name]], "data_source": {
                            "id": re.search(r"^\| resource \| (\S+)", (folder / f"object_types/{name}.bkn").read_text(encoding="utf-8"), re.M)[1]}}
                            for name in OBJECTS]}
        self.existing = [{"id": PLATFORM.KN, "tags": head["tags"]}]


class DefinitionTests(unittest.TestCase):
    def test_snapshot_matches_the_lock(self):
        tables, _ = DB.snapshot()
        self.assertEqual(set(tables), set(DB.definitions("tables.sql")))
        self.assertEqual(tuple(DB.definitions("derived.sql")), DB.DERIVED)
        count = yaml.safe_load((ROOT / "sample.yaml").read_text(encoding="utf-8"))["spec"]["database"]["expectedTables"]
        self.assertEqual(len(tables) + len(DB.DERIVED), count)

    def test_payment_card_data_is_left_out(self):
        created = DB.definitions("tables.sql")
        self.assertNotIn("card_number", created["credit_card"])
        self.assertNotIn("approval_code", created["sales_order_header"])

    def test_properties_are_columns_of_their_source(self):
        columns = {name: set(re.findall(r"^  `(\w+)`", text, re.M)) for name, text in DB.definitions("tables.sql").items()}
        base = {"product_supply": columns["product"], "vendor_quality": columns["vendor"]}
        for name, text in DB.definitions("derived.sql").items():
            selected = text[text.index("\nSELECT "):text.index("\nFROM ")]
            columns[name] = base.get(name, set()) | set(re.findall(r"(?:AS |\w\.)(\w+)(?=,|$)", selected, re.M))
        for name, (token, properties) in OBJECTS.items():
            with self.subTest(name):
                self.assertLessEqual({item["field"] for item in properties}, columns[token.removeprefix(PLATFORM.TOKEN)])

    def test_relations_and_groups_refer_to_defined_objects(self):
        for name, (source, target, left, right) in relations().items():
            self.assertIn(left, FIELDS[source], name)
            self.assertIn(right, FIELDS[target], name)
        for path in (ROOT / "kn/concept_groups").glob("*.bkn"):
            members = re.findall(r"^\| (\w+) \|", path.read_text(encoding="utf-8").split("Object Types", 1)[1], re.M)
            self.assertLessEqual(set(members) - {"ID"}, set(OBJECTS), path.stem)

    def test_files_carry_no_identity_of_another_platform(self):
        for path in ROOT.rglob("*"):
            if path.suffix in (".bkn", ".json", ".yaml", ".py", ".md", ".sql"):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-", path.name)


class AppTests(unittest.TestCase):
    def test_app_uses_what_the_network_defines(self):
        from installer import workshop_apps
        self.assertEqual(workshop_apps.validate(APP, PLATFORM.KN, {}, {}), [])
        sources = {source["id"]: source for source in APP["sources"]}
        known = {}
        for name, source in sources.items():
            origin = sources[source["from"]["source"]] if "from" in source else source
            known[name] = FIELDS[source["objectType"]] | {item["name"] for item in origin.get("computed", [])}
            self.assertEqual(source["objectType"], origin["objectType"], name)
            self.assertLessEqual({item["field"] for item in source.get("from", {}).get("where", [])}, known[name], name)
        for page in APP["pages"]:
            for item in [*page["regions"]["cells"], *([page["detail"]] if "detail" in page else [])]:
                config = item["config"]
                for node, source_id in walk(config):
                    fields = known.get(source_id, set())
                    if "objectType" in node:  # records a detail drawer lists along a path
                        fields = FIELDS[node["objectType"]]
                        at = sources[config["source"]]["objectType"]
                        for step in node["path"]:
                            left, right, *_ = relations()[step]
                            self.assertIn(at, (left, right), step)
                            at = right if at == left else left
                        self.assertEqual(at, node["objectType"])
                    used = [node[key] for key in ("field", "valueField", "dateField", "dimension", "category", "segmentBy", "sortField") if key in node]
                    self.assertLessEqual({*used, *node.get("fields", [])}, fields, f"{page['id']}.{item['id']}")

    def test_sentences_name_the_figures_they_use(self):
        for page in APP["pages"]:
            for item in page["regions"]["cells"]:
                if item["type"] == "text":
                    self.assertEqual(set(re.findall(r"\{(\w+)\}", item["config"]["content"])),
                                     {value["name"] for value in item["config"]["values"]}, page["id"])


class InstallTests(unittest.TestCase):
    def hook(self, mode, platform, folder):
        paths = {"BKN_SAMPLE_INPUT": folder / "input", "BKN_SAMPLE_OUTPUT": folder / "output", "BKN_SAMPLE_RECEIPT": folder / "receipt"}
        PLATFORM.persist(paths["BKN_SAMPLE_INPUT"], {"sample": PLATFORM.SAMPLE, "version": "0.1.0",
                                                     "knowledgeNetwork": {"id": PLATFORM.KN}, "catalog": {"id": "catalog"}})
        with patch.dict(os.environ, {key: str(value) for key, value in paths.items()}), \
                patch.object(PLATFORM, "api", platform.api), patch.object(PLATFORM, "cli", platform.cli), \
                patch.object(sys, "argv", ["network.py", mode]), contextlib.redirect_stdout(io.StringIO()):
            PLATFORM.main()
        return PLATFORM.load(paths["BKN_SAMPLE_OUTPUT"])

    def test_installs_once_and_verifies(self):
        with tempfile.TemporaryDirectory() as temporary:
            platform = Platform()
            for mode in ("install", "install", "verify"):
                self.assertTrue(self.hook(mode, platform, Path(temporary))["ok"])
            self.assertEqual(platform.pushes, 1)
            platform.network["object_types"].pop()
            with self.assertRaisesRegex(ValueError, "object types differ"):
                self.hook("verify", platform, Path(temporary))

    def test_a_network_of_someone_else_is_left_alone(self):
        platform = Platform([{"id": PLATFORM.KN, "tags": ["mine"]}])
        with tempfile.TemporaryDirectory() as temporary, self.assertRaisesRegex(ValueError, "ownership"):
            self.hook("install", platform, Path(temporary))
        self.assertEqual(platform.pushes, 0)


if __name__ == "__main__":
    unittest.main()
