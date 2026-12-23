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
from types import SimpleNamespace
import yaml
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
TOOL_MODULES = ("register_capabilities", "register_skills", "ownership_receipt", "function_bundle", "managed_execution", "risk_monitor", "dispatch_baseline")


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
        for edition in ("professional", "enterprise", None):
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

    def test_disabled_components_are_not_registered_or_verified(self):
        for name in ("supply_ontology_hand", "supply_ontology_en"):
            module = load(SAMPLES / name / "platform/install_supply.py", "install_disabled_" + name)
            with self.subTest(sample=name), contextlib.redirect_stderr(io.StringIO()):
                kept = {Path(argv[1]).name for argv in module.commands(
                    Path("c.yaml"), "professional", {"functions": False, "skills": False, "metrics": False})}
                self.assertFalse(kept & self.PROFESSIONAL)
            module = load(SAMPLES / name / "platform/verify_platform.py", "verify_disabled_" + name)
            checks = module.build_checks(data_ok=True, run_cli=lambda args: self.fail(str(args)),
                                         components={"functions": False, "skills": False, "metrics": False})
            self.assertTrue(all(check["ok"] for check in checks))

    def test_bilingual_install_hooks_keep_data_and_skip_professional_commands(self):
        for name in ("supply_ontology_hand", "supply_ontology_en"):
            module = load(SAMPLES / name / "platform/install_supply.py", "install_full_" + name)
            for edition in ("community", "professional", "enterprise"):
                with self.subTest(sample=name, edition=edition), tempfile.TemporaryDirectory() as tmp:
                    directory = Path(tmp)
                    payload = hook_input(SAMPLES / name, edition)
                    manifest = yaml.safe_load((SAMPLES / name / "sample.yaml").read_text())
                    payload["knowledgeNetwork"]["displayName"] = manifest["spec"]["knowledgeNetwork"]["displayName"]
                    payload["database"].update(host="db", port=3306, user="sample", password="test")
                    payload["catalog"]["name"] = "sample"
                    payload["components"] = manifest["spec"]["components"]
                    (directory / "input.json").write_text(json.dumps(payload))
                    env = {"BKN_SAMPLE_INPUT": str(directory / "input.json"),
                           "BKN_SAMPLE_OUTPUT": str(directory / "output.json"),
                           "BKN_SAMPLE_CONFIG": str(directory / "config.yaml"),
                           "BKN_SAMPLE_RECEIPT": str(directory / "receipt.json")}
                    scheduler = unittest.mock.Mock()
                    with patch.dict(os.environ, env), patch.dict(sys.modules, {"scheduling": scheduler}), patch.object(module, "run_sample_command",
                            return_value=subprocess.CompletedProcess([], 0)) as run, contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(module.main(), 0)
                    called = {Path(call.args[0][1]).name for call in run.call_args_list}
                    self.assertIn("import_kn.py", called)
                    self.assertIn("bind_kn_resources.py", called)
                    if name == "supply_ontology_hand":
                        self.assertEqual(scheduler.run.called, edition == "enterprise")
                    self.assertEqual(bool(called & self.PROFESSIONAL), edition != "community")
                    self.assertTrue(json.loads((directory / "output.json").read_text())["ok"])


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

    def test_bilingual_platform_hooks_keep_dataset_bindings_in_both_phases(self):
        for language in ("zh-cn", "en-us"):
            sample = SAMPLES / f"manufacturing-industry-{language}"
            module = load(sample / "platform/sample_platform.py", "manufacturing_platform_" + language)
            specs = json.loads((sample / "model-contract.json").read_text())["object_types"]
            for stage in ("install", "verify"):
                with self.subTest(language=language, stage=stage), tempfile.TemporaryDirectory() as tmp:
                    directory = Path(tmp)
                    payload = hook_input(sample, "community")
                    tags = ["bkn-samples", "bkn-sample-" + module.SAMPLE,
                            "bkn-samples-version-" + payload["version"].replace(".", "-")]
                    (directory / "input.json").write_text(json.dumps(payload))
                    def cli(*args):
                        if args[:2] == ("vega", "resource") or args[:3] == ("vega", "catalog", "resources"):
                            return {"entries": [{"name": name, "id": "res-" + name} for name in specs]}
                        if args[0] == "call" and args[1].endswith("/data"):
                            rows = json.loads(args[args.index("-d") + 1])["entries"]
                            return {"entries": [{"status": 200} for _ in rows]}
                        if args[:3] == ("bkn", "object-type", "get"):
                            return {"data_source": {"type": "resource", "id": "res-" + args[4]}}
                        if args[:3] == ("bkn", "object-type", "query"):
                            return {"entries": [{specs[args[4]]["primary_key"]: n} for n in (1, 2)]}
                        if args[:2] == ("bkn", "get"):
                            return {"tags": tags, "object_types": [
                                {"id": name, "data_source": {"type": "resource", "id": "res-" + name}}
                                for name in specs], "relation_types": [{}] * module.RELATIONS}
                        self.fail(str(args))
                    env = {"BKN_SAMPLE_INPUT": str(directory / "input.json"),
                           "BKN_SAMPLE_OUTPUT": str(directory / "output.json"),
                           "BKN_SAMPLE_RECEIPT": str(directory / "receipt.json")}
                    with patch.dict(os.environ, env), patch("sys.argv", ["hook", stage]), \
                         patch.object(module, "cli", side_effect=cli), \
                         patch.object(module, "run_sample_command", return_value=subprocess.CompletedProcess([], 0, json.dumps({"tags": tags}))), \
                         patch.object(module, "register_skills", side_effect=AssertionError("must skip Skills")), \
                         contextlib.redirect_stdout(io.StringIO()):
                        module.main()
                    result = json.loads((directory / "output.json").read_text())
                    self.assertTrue(result["ok"])
                    self.assertEqual(result["resources"]["ownedExecution"], {"toolboxes": [], "skills": []})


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

        has_center = sample in ("financial-fibo-zh-cn", "energy-saref4ener-zh-cn")
        with_center = has_center and edition in ("enterprise", None)
        event_calls = []
        def cli(*args):
            if args[:3] == ("vega", "catalog", "resources"):
                self.assertTrue(with_center)
                return [{"name": module.LEDGER, "id": "ds"}]
            if args[0] == "call":
                self.assertTrue(with_center)
                binding = sys.modules[module.ensure_event.__module__]
                if args[1].endswith("/action-types?limit=100"):
                    return {"entries": [dict(id=binding.ACTION, name=binding.SPEC["decision"],
                        object_type_id=module.EVENT["event"]["subject"],
                        action_source=dict(type="tool",box_id="box",tool_id="act"))]}
                ledger = dict(id=module.LEDGER, data_source={"id":"ds"}, primary_keys=["business_key"],
                              data_properties=[{"name": k} for k in binding.SPEC["columns"]])
                if args[1].endswith("/" + module.LEDGER):
                    return {"entries":[ledger]}
                self.assertTrue(args[1].endswith("/object-types?limit=100"))
                event_calls.append(args)
                return {"entries": [module.EVENT, ledger]}
            if args[:2] == ("vega", "resource"):
                return {"entries": [{"name": name, "id": "res-" + name} for name in specs]}
            if args[:3] == ("bkn", "object-type", "get"):
                return {"data_source": {"type": "resource", "id": "res-" + args[4]}}
            if args[:3] == ("bkn", "object-type", "query"):
                key = specs[args[4]]["primary_key"]
                return {"entries": [{key: 1}, {key: 2}]}
            if args[:2] == ("bkn", "get"):
                return {"tags": tags, "object_types": list(specs) + ([module.EVENT, module.LEDGER] if with_center else []), "relation_types": [{}] * relations + ([{"id": module.EVENT["id"] + "_subject"}] if with_center else [])}
            raise AssertionError(args)

        def register(kn, apply, ledger=None):
            self.assertEqual(ledger, "ds" if with_center else None)
            registered.append(apply)
            return {"ownedExecution": {"toolboxes": ["box"], "skills": ["skill"]}, "toolbox_id":"box", "tool_ids": {"a": 1, "b": 2, "c": 3, **({"review": 4, module.ensure_event.__globals__["ACTION"]: "act"} if with_center else {})},
                    "skills": {"skills": [1, 2]}}

        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / "in.json").write_text(json.dumps(hook_input(sample_dir, edition)))
            env = {"BKN_SAMPLE_INPUT": str(directory / "in.json"), "BKN_SAMPLE_OUTPUT": str(directory / "out.json")}
            existing = subprocess.CompletedProcess([], 0, json.dumps({"tags": tags}), "")
            with contextlib.ExitStack() as stack, patch.dict(os.environ, env), patch("sys.argv", ["hook", stage]), patch.object(module, "cli", side_effect=cli), \
                    patch.object(module, "run_sample_command", return_value=existing), \
                    patch.object(module, "register_capabilities", side_effect=register), contextlib.redirect_stdout(io.StringIO()):
                if has_center:
                    monitor = stack.enter_context(patch("risk_monitor.install_monitor"))
                    if sample.startswith("energy"):
                        baseline = stack.enter_context(patch("dispatch_baseline.ensure"))
                module.main()
                if has_center:
                    self.assertEqual(monitor.call_count, int(with_center))
                    if with_center:
                        self.assertEqual(monitor.call_args.args[1:], (module.KN, stage == "install"))
                    if sample.startswith("energy"):
                        self.assertEqual(baseline.call_count, int(with_center))
            self.assertEqual(len(event_calls), 2 * int(with_center))
            return json.loads((directory / "out.json").read_text()), registered

    def test_community_registers_no_functions_or_skills_and_records_an_empty_receipt(self):
        for sample in ("retail-gs1-zh-cn", "retail-gs1-en-us", "energy-saref4ener-zh-cn", "energy-saref4ener-en-us", "financial-fibo-en-us", "financial-fibo-zh-cn"):
            for stage in ("install", "verify"):
                with self.subTest(sample=sample, stage=stage):
                    result, registered = self.run_hook(sample, "community", stage)
                    self.assertTrue(result["ok"])
                    self.assertEqual(registered, [])
                    self.assertEqual(result["resources"]["ownedExecution"], {"toolboxes": [], "skills": []})

    def test_professional_registers_functions_and_skills_as_before(self):
        for sample in ("retail-gs1-zh-cn", "retail-gs1-en-us", "energy-saref4ener-zh-cn",
                       "energy-saref4ener-en-us", "financial-fibo-en-us", "financial-fibo-zh-cn"):
            for edition in ("professional", "enterprise", None):
                for stage in ("install", "verify"):
                    with self.subTest(sample=sample, edition=edition, stage=stage):
                        result, registered = self.run_hook(sample, edition, stage)
                        self.assertEqual(registered, [stage == "install"])
                        self.assertEqual(result["resources"]["ownedExecution"], {"toolboxes": ["box"], "skills": ["skill"]})


class WorldCupHooksTest(unittest.TestCase):
    def test_community_verify_does_not_ask_for_skills(self):
        module = load(SAMPLES / "world-cup-en/platform/verify_worldcup.py", "verify_worldcup_en")
        names = lambda checks: {item["name"] for item in checks}
        self.assertIn("skills-published", names(module.build_checks(data_ok=True, model_ok=True, skills_ok=True)))
        self.assertNotIn("skills-published", names(module.build_checks(data_ok=True, model_ok=True, skills_ok=None)))

    def test_bilingual_install_and_verify_skip_unavailable_skills(self):
        for sample_name in ("world-cup", "world-cup-en"):
            sample = SAMPLES / sample_name
            for phase in ("install", "verify"):
                module = load(sample / ("platform/install_worldcup.py" if phase == "install"
                                        else "platform/verify_worldcup.py"), "worldcup_" + sample_name + phase)
                with self.subTest(sample=sample_name, phase=phase), tempfile.TemporaryDirectory() as tmp:
                    directory = Path(tmp)
                    payload = hook_input(sample, "community")
                    payload["database"].update(host="db", port=3306, user="sample", password="test")
                    payload["catalog"]["name"] = "sample"
                    (directory / "input.json").write_text(json.dumps(payload))
                    env = {"BKN_SAMPLE_INPUT": str(directory / "input.json"),
                           "BKN_SAMPLE_OUTPUT": str(directory / "output.json"),
                           "BKN_SAMPLE_RECEIPT": str(directory / "receipt.json")}
                    with contextlib.ExitStack() as stack:
                        stack.enter_context(patch.dict(os.environ, env))
                        stack.enter_context(patch.dict(sys.modules, {
                            "register_skills": SimpleNamespace(run=lambda **kwargs: self.fail("must skip Skill registration")),
                            "db.verify_worldcup": SimpleNamespace(main=lambda: 0)}))
                        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                        if phase == "install":
                            stack.enter_context(patch.object(module, "_unclaimed_network", return_value=False))
                            stack.enter_context(patch.object(module, "run_sample_command", return_value=subprocess.CompletedProcess([], 0)))
                        else:
                            stack.enter_context(patch.object(module, "skills_ready", side_effect=AssertionError("must skip Skill verification")))
                            if hasattr(module, "model_ready"):
                                stack.enter_context(patch.object(module, "model_ready", return_value=True))
                        self.assertEqual(module.main(), 0)
                    result = json.loads((directory / "output.json").read_text())
                    self.assertTrue(result["ok"])
                    self.assertFalse(any("skill" in item["name"] for item in result["checks"]))


if __name__ == "__main__":
    unittest.main()
