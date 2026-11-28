"""The sample hooks on the Community edition: Professional steps are skipped, everything else runs unchanged.

From 0.2.2 Execution Factory (functions, actions), capability mounts, object metrics and Skills are part of the
Professional edition. The installer tells the hook which edition the platform is (``edition`` in the hook input)."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import yaml
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
TOOL_MODULES = ("register_capabilities", "register_skills", "ownership_receipt", "function_bundle", "managed_execution")


def load(path, name):
    for module in TOOL_MODULES:  # every sample has its own tools of the same names
        sys.modules.pop(module, None)
    tools = str(Path(path).parents[1] / "tools")
    sys.path.insert(0, tools)
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(tools)
    return module


def hook_input(sample_dir, edition, **extra):
    manifest = yaml.safe_load((sample_dir / "sample.yaml").read_text())
    body = {"sample": manifest["metadata"]["name"], "version": manifest["metadata"].get("version", "0.1.0"),
            "knowledgeNetwork": {"id": manifest["spec"]["knowledgeNetwork"]["id"]},
            "database": {"name": manifest["spec"]["knowledgeNetwork"]["id"]}, "catalog": {"id": "cat-1"}, **extra}
    if edition:
        body["edition"] = edition
    return body


class SupplyHooksTest(unittest.TestCase):
    PROFESSIONAL = {"setup_metrics.py", "register_native_function_toolbox.py", "register_skills.py"}

    def test_community_install_skips_functions_metrics_and_skills_with_a_note(self):
        for name in ("supply_ontology_hand", "supply_ontology_en"):
            module = load(SAMPLES / name / "platform/install_supply.py", "install_" + name)
            everything = {Path(argv[1]).name for argv in module.commands(Path("c.yaml"))}
            self.assertTrue(self.PROFESSIONAL & everything)
            with self.subTest(sample=name), patch("sys.stderr") as stderr:
                kept = {Path(argv[1]).name for argv in module.commands(Path("c.yaml"), "community")}
                note = "".join(call.args[0] for call in stderr.write.call_args_list)
            self.assertEqual(kept, everything - self.PROFESSIONAL)
            self.assertIn("import_kn.py", kept)
            self.assertIn("Professional edition", note)

    def test_professional_and_unknown_editions_keep_every_step(self):
        module = load(SAMPLES / "supply_ontology_hand/platform/install_supply.py", "install_supply_hand_all")
        everything = module.commands(Path("c.yaml"))
        for edition in ("professional", None):
            self.assertEqual(module.commands(Path("c.yaml"), edition), everything)

    def test_community_verify_checks_data_only(self):
        module = load(SAMPLES / "supply_ontology_hand/platform/verify_platform.py", "verify_supply_hand")
        for edition, expected in (("community", {"tables-discovered", "object-query", "cross-table-query"}), ("professional", None)):
            with self.subTest(edition=edition), tempfile.TemporaryDirectory() as directory:
                directory = Path(directory)
                (directory / "in.json").write_text(json.dumps(hook_input(SAMPLES / "supply_ontology_hand", edition)
                                                              | {"sample": "supply-chain"}))
                asked = []

                def cli(args):
                    asked.append(args)
                    raise RuntimeError("stop")

                env = {"BKN_SAMPLE_INPUT": str(directory / "in.json"), "BKN_SAMPLE_OUTPUT": str(directory / "out.json"),
                       "BKN_SAMPLE_CONFIG": str(directory / "c.yaml")}
                smoke = subprocess.CompletedProcess([], 0)
                with patch.dict(os.environ, env), patch.object(module, "run_sample_command", return_value=smoke), \
                        patch.object(module, "_openbkn", side_effect=cli), contextlib.redirect_stdout(io.StringIO()):
                    if edition == "community":
                        self.assertEqual(module.main(), 0)
                        checks = {item["name"] for item in json.loads((directory / "out.json").read_text())["checks"]}
                        self.assertEqual(checks, expected)
                        self.assertEqual(asked, [])  # no capability, Skill or metric route is asked about
                    else:
                        with self.assertRaises(RuntimeError):  # Professional still checks functions, so it asks the platform
                            module.main()
                        self.assertTrue(asked)


class ManufacturingHooksTest(unittest.TestCase):
    def test_community_binds_the_datasets_and_registers_nothing_else(self):
        for language in ("zh-cn", "en-us"):
            module = load(SAMPLES / f"manufacturing-industry-{language}/tools/register_capabilities.py", "manufacturing_" + language)
            calls = []

            def cli(*args):
                calls.append(args)
                return {"entries": [{"name": name, "id": "res-" + name} for name in module.SCHEDULED]}

            with self.subTest(language=language):
                result = module.run(cli, "kn", apply=False, catalog_id="cat-1", professional=False)
                self.assertEqual(result["datasets"], {name: "res-" + name for name in module.SCHEDULED})
                for key in ("toolbox_ids", "tool_ids", "source_sha256"):
                    self.assertEqual(result[key], {})
                for key in ("action_ids", "mounted_tool_ids"):
                    self.assertEqual(result[key], [])
                self.assertTrue(all(call[0] == "vega" for call in calls), calls)

    def test_professional_still_registers_functions(self):
        module = load(SAMPLES / "manufacturing-industry-zh-cn/tools/register_capabilities.py", "manufacturing_professional")
        asked = []

        def cli(*args):
            asked.append(args)
            return {"entries": [{"name": name, "id": "res-" + name} for name in module.SCHEDULED]}

        with self.assertRaises(ValueError):  # apply=False and no owned toolbox yet
            module.run(cli, "kn", apply=False, catalog_id="cat-1")
        self.assertTrue(any(call[0] == "toolbox" for call in asked))


class NetworkHooksTest(unittest.TestCase):
    """retail, energy and financial share one hook shape: import the network, then register capabilities."""

    def run_hook(self, sample, edition, stage="install"):
        sample_dir = SAMPLES / sample
        module = load(sample_dir / "platform/network.py", "network_" + sample + str(edition))
        specs = json.loads((sample_dir / "model-contract.json").read_text())["object_types"]
        registered = []
        tags = ["bkn-samples", "bkn-sample-" + module.SAMPLE]
        version = yaml.safe_load((sample_dir / "sample.yaml").read_text())["metadata"].get("version", "0.1.0")
        tags.append("bkn-samples-version-" + version.replace(".", "-"))
        relations = 30 if sample.startswith("retail") else 29 if sample.startswith("financial") else sum(
            len(s.get("foreign_keys", {})) for s in specs.values())

        def cli(*args):
            if args[:2] == ("vega", "resource"):
                return {"entries": [{"name": name, "id": "res-" + name} for name in specs]}
            if args[:3] == ("bkn", "object-type", "get"):
                return {"data_source": {"type": "resource", "id": "res-" + args[4]}}
            if args[:3] == ("bkn", "object-type", "query"):
                key = specs[args[4]]["primary_key"]
                return {"entries": [{key: 1}, {key: 2}]}
            if args[:2] == ("bkn", "get"):
                return {"tags": tags, "object_types": list(specs), "relation_types": [{}] * relations}
            raise AssertionError(args)

        def register(kn, apply):
            registered.append(apply)
            return {"ownedExecution": {"toolboxes": ["box"], "skills": ["skill"]}, "tool_ids": {"a": 1, "b": 2, "c": 3},
                    "skills": {"skills": [1, 2]}}

        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / "in.json").write_text(json.dumps(hook_input(sample_dir, edition)))
            env = {"BKN_SAMPLE_INPUT": str(directory / "in.json"), "BKN_SAMPLE_OUTPUT": str(directory / "out.json")}
            existing = subprocess.CompletedProcess([], 0, json.dumps({"tags": tags}), "")
            with patch.dict(os.environ, env), patch("sys.argv", ["hook", stage]), patch.object(module, "cli", side_effect=cli), \
                    patch.object(module, "run_sample_command", return_value=existing), \
                    patch.object(module, "register_capabilities", side_effect=register), contextlib.redirect_stdout(io.StringIO()):
                module.main()
            return json.loads((directory / "out.json").read_text()), registered

    def test_community_registers_no_functions_or_skills_and_records_an_empty_receipt(self):
        for sample in ("retail-gs1-zh-cn", "retail-gs1-en-us", "energy-saref4ener-zh-cn", "financial-fibo-en-us"):
            for stage in ("install", "verify"):
                with self.subTest(sample=sample, stage=stage):
                    result, registered = self.run_hook(sample, "community", stage)
                    self.assertTrue(result["ok"])
                    self.assertEqual(registered, [])
                    self.assertEqual(result["resources"]["ownedExecution"], {"toolboxes": [], "skills": []})

    def test_professional_registers_functions_and_skills_as_before(self):
        for edition in ("professional", None):
            with self.subTest(edition=edition):
                result, registered = self.run_hook("retail-gs1-zh-cn", edition)
                self.assertEqual(registered, [True])
                self.assertEqual(result["resources"]["ownedExecution"], {"toolboxes": ["box"], "skills": ["skill"]})


class WorldCupHooksTest(unittest.TestCase):
    def test_community_verify_does_not_ask_for_skills(self):
        module = load(SAMPLES / "world-cup-en/platform/verify_worldcup.py", "verify_worldcup_en")
        names = lambda checks: {item["name"] for item in checks}
        self.assertIn("skills-published", names(module.build_checks(data_ok=True, model_ok=True, skills_ok=True)))
        self.assertNotIn("skills-published", names(module.build_checks(data_ok=True, model_ok=True, skills_ok=None)))


if __name__ == "__main__":
    unittest.main()
