import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from installer.control_plane import ControlError, _table_count, create_installation, edition_components, ownership_tags, retry_installation

_INSTALL_PATH = Path(__file__).resolve().parents[2] / "samples/supply_ontology_hand/platform/install_supply.py"
_SPEC = importlib.util.spec_from_file_location("install_supply", _INSTALL_PATH)
_INSTALL = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_INSTALL)
build_config = _INSTALL.build_config
commands = _INSTALL.commands

ROOT = Path(__file__).resolve().parents[2]
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
NETWORK = {"id": "supply_ontology_hand", "displayName": "供应链本体知识网络-手工版"}
DATABASE = {
    "engine": "mariadb",
    "host": "bkn-sample-supply-chain.openbkn-samples.svc",
    "port": 3306,
    "name": "supply_demo_hand",
    "user": "bkn_sample",
    "password": "secret-value",
}


class OpenBKN:
    def __init__(self, catalogs: list[dict] | None = None, tables: int = 12):
        self.catalogs = list(catalogs or [])
        self.tables = tables
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]):
        self.calls.append(args)
        if args[:2] == ["bkn", "get"]:
            return {}
        if args[:3] == ["vega", "catalog", "list"]:
            name = args[args.index("--name") + 1]
            return {"entries": [item for item in self.catalogs if item.get("name") == name]}
        if args[:3] == ["vega", "catalog", "create"]:
            config = json.loads(args[args.index("--connector-config") + 1])
            created = {
                "id": "cat-new",
                "name": args[args.index("--name") + 1],
                "tags": args[args.index("--tags") + 1].split(","),
                "database": config["database"],
            }
            self.catalogs.append(created)
            return created
        if args[:3] == ["vega", "catalog", "resources"]:
            return {"entries": [{"name": f"t{index}"} for index in range(self.tables)]}
        if args[:3] == ["vega", "catalog", "enable"]:
            return {"id": args[3], "enabled": True}
        if args[:3] in (["vega", "catalog", "test-connection"], ["vega", "catalog", "discover"]):
            return {"ok": True}
        raise AssertionError(args)


def hooks(stage: str, payload: dict) -> dict:
    assert "kubectl" not in json.dumps(payload)
    return {
        "ok": True,
        "stage": stage,
        "resources": {
            "catalogId": payload["catalog"]["id"],
            "knowledgeNetworkId": "supply_ontology_hand",
            "capabilitySummary": "declared",
        },
        "checks": [{"name": "tables-discovered", "ok": True}],
    }


class ControlPlaneTest(unittest.TestCase):
    def test_event_check_runs_only_after_workshop_publication(self):
        calls = []
        def hook(stage, payload):
            calls.append("event-check" if payload.get("workshopPublished") else stage)
            result = hooks(stage, payload)
            result["resources"]["postWorkshopCheck"] = True
            return result
        def publish(recorded, remember, resources):
            calls.append("published")
            remember([{"id": "demo", "name": "example"}])
        with tempfile.TemporaryDirectory() as tmp:
            create_installation(sample="supply-chain", version=VERSION, actor_role="admin",
                                database=DATABASE, state_dir=Path(tmp), openbkn=OpenBKN(),
                                hook_runner=hook, expected_tables=12, knowledge_network=NETWORK,
                                service_step=lambda saved, remember: {"admin": {"actions": "http://internal"}},
                                workshop_apps=publish)
        self.assertEqual(calls, ["platform-install", "platform-verify", "published", "event-check"])

    def test_optional_service_checkpoint_before_hooks_and_retry(self):
        client = OpenBKN()
        calls = []
        def node(saved, remember):
            self.assertEqual(client.calls[-1][:3], ["vega", "catalog", "resources"])
            if not saved:
                remember({"admin": {"uid": "owned"}})
                raise ControlError("service_not_ready", "Not ready")
            self.assertEqual(saved["admin"]["uid"], "owned")
            return {"admin": {"url": "http://admin.internal"}}

        def hook(stage, payload):
            calls.append(stage)
            self.assertEqual(payload["services"]["admin"]["url"], "http://admin.internal")
            return hooks(stage, payload)

        with tempfile.TemporaryDirectory() as tmp:
            options = dict(sample="supply-chain", version=VERSION, actor_role="admin",
                           database=DATABASE, state_dir=Path(tmp), openbkn=client,
                           hook_runner=hook, expected_tables=12, knowledge_network=NETWORK,
                           service_step=node)
            with self.assertRaises(ControlError):
                create_installation(**options)
            self.assertEqual(calls, [])
            result = retry_installation(**options)
            self.assertEqual(result["managedServices"]["admin"]["uid"], "owned")
            self.assertEqual(calls, ["platform-install", "platform-verify"])

    def test_ownership_tags_are_accepted_by_vega(self):
        tags = ownership_tags("supply-chain", "0.1.0")
        self.assertEqual(tags, ["bkn-samples", "bkn-sample-supply-chain", "bkn-samples-version-0-1-0"])
        self.assertFalse(any(":" in tag or "." in tag for tag in tags))

    def test_rejects_non_admin(self):
        with self.assertRaises(ControlError) as caught:
            create_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="member",
                database=DATABASE,
                state_dir=Path(tempfile.mkdtemp()),
                openbkn=OpenBKN(),
                hook_runner=hooks,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(caught.exception.code, "forbidden")

    def test_stops_on_unowned_catalog(self):
        client = OpenBKN([{"id": "cat-old", "name": "bkn-sample-supply-chain", "tags": [], "database": "other"}])
        with self.assertRaises(ControlError) as caught:
            create_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="admin",
                database=DATABASE,
                state_dir=Path(tempfile.mkdtemp()),
                openbkn=client,
                hook_runner=hooks,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(caught.exception.code, "ownership_conflict")
        self.assertFalse(any(call[:3] == ["vega", "catalog", "create"] for call in client.calls))

    def test_install_then_reject_duplicate(self):
        state = Path(tempfile.mkdtemp())
        client = OpenBKN()
        record = create_installation(
            sample="supply-chain",
            version=VERSION,
            actor_role="admin",
            database=DATABASE,
            state_dir=state,
            openbkn=client,
            hook_runner=hooks,
                expected_tables=12,
                knowledge_network=NETWORK,
        )
        self.assertEqual(record["status"], "installed")
        create_call = next(call for call in client.calls if call[:3] == ["vega", "catalog", "create"])
        self.assertEqual(create_call[create_call.index("--connector-type") + 1], "mysql")
        self.assertIn("secret-value", create_call[create_call.index("--connector-config") + 1])
        self.assertNotIn("secret-value", json.dumps({k: v for k, v in record.items() if k != "resources"}))
        with self.assertRaises(ControlError) as caught:
            create_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="admin",
                database=DATABASE,
                state_dir=state,
                openbkn=client,
                hook_runner=hooks,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(caught.exception.code, "already_installed")

    def test_discovery_failure_finishes_running_stages_and_preserves_diagnostics(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary)
            with patch("installer.control_plane.scan_catalog", side_effect=ControlError(
                    "discover_incomplete", "discovered 2 tables, expected 12")):
                with self.assertRaises(ControlError) as caught:
                    create_installation(
                        sample="supply-chain", version=VERSION, actor_role="admin", database=DATABASE,
                        state_dir=state, openbkn=OpenBKN(), hook_runner=hooks,
                        expected_tables=12, knowledge_network=NETWORK,
                    )
            saved = json.loads((state / "supply-chain.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "failed")
            self.assertEqual(saved["catalogId"], "cat-new")
            self.assertEqual(saved["stages"], {"database": "succeeded", "discover": "failed"})
            self.assertEqual(saved["error"], {"code": caught.exception.code, "message": caught.exception.message})
            history = list((state / "history" / "supply-chain").glob("*.json"))
            self.assertEqual(len(history), 1)
            self.assertEqual(json.loads(history[0].read_text(encoding="utf-8")), saved)

    def test_missing_execution_receipt_is_not_assumed_empty_without_explicit_declarations(self):
        from installer.studio_api import ApiError
        from installer.uninstall import prepare_uninstall
        for components in (None, {}, {"functions": False}, {"functions": True, "skills": False},
                           {"functions": False, "skills": True}):
            with self.subTest(components=components), tempfile.TemporaryDirectory() as directory:
                state = Path(directory)
                with self.assertRaises(ControlError):
                    create_installation(sample="supply-chain", version=VERSION, actor_role="admin", database=DATABASE,
                        state_dir=state, openbkn=OpenBKN(), hook_runner=lambda *_: {"ok": False, "message": "hook failed"},
                        expected_tables=12, knowledge_network=NETWORK, components=components)
                saved = json.loads((state / "supply-chain.json").read_text())
                self.assertNotIn("ownedExecution", saved["resources"])
                with self.assertRaises(ApiError) as caught:
                    prepare_uninstall(state, "supply-chain", saved["id"], "admin")
                self.assertEqual(caught.exception.code, "ownership_receipt_missing")

    def test_preflight_conflict_does_not_invent_or_clear_receipts_from_an_earlier_hook(self):
        from installer.state_store import write_json
        for receipt in (None, {"toolboxes": ["owned-box"], "skills": ["owned-skill"]}):
            with self.subTest(receipt=receipt), tempfile.TemporaryDirectory() as directory:
                state = Path(directory)
                resources = {"knowledgeNetworkId": NETWORK["id"]}
                if receipt is not None:
                    resources["ownedExecution"] = receipt
                write_json(state / "supply-chain.json", {"id": "inst-supply-chain", "sample": "supply-chain",
                    "version": VERSION, "status": "installing", "stages": {"knowledge": "failed"}, "resources": resources})
                catalog = OpenBKN()
                def openbkn(args):
                    if args[:2] == ["bkn", "get"]:
                        return {"entries": [{"id": NETWORK["id"], "tags": []}]}
                    return catalog(args)
                with self.assertRaises(ControlError) as caught:
                    create_installation(sample="supply-chain", version=VERSION, actor_role="admin", database=DATABASE,
                        state_dir=state, openbkn=openbkn, hook_runner=lambda *_: self.fail("hook ran"),
                        expected_tables=12, knowledge_network=NETWORK, components={"functions": True, "skills": True})
                self.assertEqual(caught.exception.code, "ownership_conflict")
                saved = json.loads((state / "supply-chain.json").read_text())
                self.assertEqual(saved["resources"], resources)

    def test_owned_or_inconclusive_network_lookup_still_runs_the_hook(self):
        owned = {"id": NETWORK["id"], "tags": ownership_tags("supply-chain", VERSION)}
        for result in (owned, {"entries": [owned]}, [owned], {}, ControlError("install_failed", "not found"),
                       ValueError("invalid lookup JSON")):
            with self.subTest(result=result), tempfile.TemporaryDirectory() as directory:
                catalog = OpenBKN()
                calls = []
                def openbkn(args):
                    if args[:2] == ["bkn", "get"]:
                        if isinstance(result, Exception):
                            raise result
                        return result
                    return catalog(args)
                def hook(stage, payload):
                    calls.append(stage)
                    return hooks(stage, payload)
                record = create_installation(sample="supply-chain", version=VERSION, actor_role="admin", database=DATABASE,
                    state_dir=Path(directory), openbkn=openbkn, hook_runner=hook,
                    expected_tables=12, knowledge_network=NETWORK, components={"functions": True, "skills": True})
                self.assertEqual(record["status"], "installed")
                self.assertEqual(calls, ["platform-install", "platform-verify"])

    def test_each_finished_step_is_saved_before_the_next_one(self):
        state = Path(tempfile.mkdtemp())
        seen: dict = {}

        def hook(stage, payload):
            if stage == "platform-install":
                saved = json.loads((state / "supply-chain.json").read_text(encoding="utf-8"))
                seen["status"] = saved["status"]
                seen["stages"] = saved["stages"]
            return hooks(stage, payload)

        create_installation(
            sample="supply-chain",
            version=VERSION,
            actor_role="admin",
            database=DATABASE,
            state_dir=state,
            openbkn=OpenBKN(),
            hook_runner=hook,
            expected_tables=12,
            knowledge_network=NETWORK,
        )
        self.assertEqual(seen["status"], "installing")
        self.assertEqual(seen["stages"]["discover"], "succeeded")
        self.assertEqual(seen["stages"]["knowledge"], "running")
        final = json.loads((state / "supply-chain.json").read_text(encoding="utf-8"))
        self.assertEqual(final["status"], "installed")
        self.assertEqual(final["stages"]["verify"], "succeeded")

    def test_retry_continues_after_a_name_conflict_is_cleared(self):
        state = Path(tempfile.mkdtemp())

        def conflict(_stage, _payload):
            return {"ok": False, "code": "ownership_conflict", "message": "knowledge network already exists"}

        with self.assertRaises(ControlError) as caught:
            create_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="admin",
                database=DATABASE,
                state_dir=state,
                openbkn=OpenBKN(),
                hook_runner=conflict,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(caught.exception.code, "ownership_conflict")
        saved = json.loads((state / "supply-chain.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], "failed")
        self.assertEqual(saved["stages"]["discover"], "succeeded")
        self.assertEqual(saved["stages"]["knowledge"], "failed")
        self.assertEqual(saved["resources"]["knowledgeNetworkId"], NETWORK["id"])
        retried = retry_installation(
            sample="supply-chain",
            version=VERSION,
            actor_role="admin",
            database=DATABASE,
            state_dir=state,
            openbkn=OpenBKN(),
            hook_runner=hooks,
            expected_tables=12,
            knowledge_network=NETWORK,
        )
        self.assertEqual(retried["status"], "installed")
        self.assertNotIn("error", retried)

    def test_retry_after_failed_hook(self):
        state = Path(tempfile.mkdtemp())
        client = OpenBKN()

        def fail_once(stage, payload):
            if stage == "platform-verify":
                return {"ok": False, "message": "smoke failed"}
            return hooks(stage, payload)

        with self.assertRaises(ControlError) as caught:
            create_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="admin",
                database=DATABASE,
                state_dir=state,
                openbkn=client,
                hook_runner=fail_once,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(caught.exception.code, "verify_failed")
        with self.assertRaises(ControlError) as denied:
            create_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="admin",
                database=DATABASE,
                state_dir=state,
                openbkn=client,
                hook_runner=hooks,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(denied.exception.code, "use_retry")
        retried = retry_installation(
            sample="supply-chain",
            version=VERSION,
            actor_role="admin",
            database=DATABASE,
            state_dir=state,
            openbkn=client,
            hook_runner=hooks,
            expected_tables=12,
            knowledge_network=NETWORK,
        )
        self.assertEqual(retried["status"], "installed")
        self.assertEqual(retried["capabilitySummary"], "declared")

    def test_changed_capability_summary_is_a_conflict(self):
        state = Path(tempfile.mkdtemp())
        (state / "supply-chain.json").write_text(
            json.dumps(
                {
                    "sample": "supply-chain",
                    "version": VERSION,
                    "status": "failed",
                    "stages": {"knowledge": "succeeded"},
                    "capabilitySummary": "recorded-summary",
                }
            ),
            encoding="utf-8",
        )
        seen = []

        def hook(stage, payload):
            seen.append(payload.get("capabilitySummary"))
            return {
                "ok": False,
                "code": "ownership_conflict",
                "message": "published capabilities do not match the installation record",
            }

        with self.assertRaises(ControlError) as caught:
            retry_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="admin",
                database=DATABASE,
                state_dir=state,
                openbkn=OpenBKN(),
                hook_runner=hook,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(caught.exception.code, "ownership_conflict")
        self.assertEqual(seen, ["recorded-summary"])
        saved = json.loads((state / "supply-chain.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["capabilitySummary"], "recorded-summary")
        self.assertNotEqual(saved["stages"].get("capabilities"), "succeeded")

    def test_stops_before_the_hook_when_tables_are_missing(self):
        client = OpenBKN(tables=3)
        ran = {"hook": 0}

        def hook(stage, payload):
            ran["hook"] += 1
            return hooks(stage, payload)

        with patch("installer.control_plane.time.sleep"), self.assertRaises(ControlError) as caught:
            create_installation(
                sample="supply-chain",
                version=VERSION,
                actor_role="admin",
                database=DATABASE,
                state_dir=Path(tempfile.mkdtemp()),
                openbkn=client,
                hook_runner=hook,
                expected_tables=12,
                knowledge_network=NETWORK,
            )
        self.assertEqual(caught.exception.code, "discover_incomplete")
        self.assertEqual(ran["hook"], 0)
        self.assertTrue(any(call[:3] == ["vega", "catalog", "enable"] for call in client.calls))


class TableCountTest(unittest.TestCase):
    def test_installer_metadata_table_is_not_counted(self):
        entries = [{"name": f"supply_demo_hand.t{index}"} for index in range(12)]
        entries.append({"name": "supply_demo_hand.bkn_sample_meta"})
        self.assertEqual(_table_count({"entries": entries}), 12)


class InstallSupplyTest(unittest.TestCase):
    def test_config_uses_mysql_and_existing_catalog(self):
        payload = {
            "sample": "supply-chain",
            "database": DATABASE,
            "catalog": {"id": "cat-1", "name": "bkn-sample-supply-chain"},
            "knowledgeNetwork": {"id": "supply_ontology_hand", "displayName": "供应链本体知识网络-手工版"},
        }
        config = build_config(payload)
        self.assertEqual(config["database"]["engine"], "mysql")
        self.assertEqual(config["vega"]["catalog_name"], "bkn-sample-supply-chain")
        self.assertEqual(config["vega"]["catalog_id"], "cat-1")
        rendered = json.dumps(commands(Path("config.yaml")))
        self.assertNotIn("kubectl", rendered)
        self.assertIn("import_kn.py", rendered)
        self.assertIn("register_skills.py", rendered)
        self.assertNotIn("power_layer.py", rendered)

    def test_supply_hook_stops_before_commands_when_the_summary_differs(self):
        payload = {
            "sample": "supply-chain",
            "components": {"functions": True, "skills": True},
            "database": DATABASE,
            "catalog": {"id": "cat-1", "name": "bkn-sample-supply-chain"},
            "knowledgeNetwork": {"id": "supply_ontology_hand", "displayName": "供应链本体知识网络-手工版"},
            "capabilitySummary": "not-the-sample",
        }
        directory = Path(tempfile.mkdtemp())
        source = directory / "input.json"
        output = directory / "output.json"
        source.write_text(json.dumps(payload), encoding="utf-8")
        env = {
            "BKN_SAMPLE_INPUT": str(source),
            "BKN_SAMPLE_OUTPUT": str(output),
            "BKN_SAMPLE_CONFIG": str(directory / "config.yaml"),
        }
        with patch.dict(os.environ, env, clear=False):
            status = _INSTALL.main()
        self.assertEqual(status, 1)
        body = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(body["code"], "ownership_conflict")
        self.assertFalse((directory / "config.yaml").exists())
        self.assertNotIn(DATABASE["password"], output.read_text(encoding="utf-8"))


class EditionTest(unittest.TestCase):
    declared = {"objects": True, "relations": True, "metrics": True, "functions": True, "skills": True}

    def install(self, edition, components=None, events=None):
        payloads = []

        def hook(stage, payload):
            payloads.append(payload)
            return hooks(stage, payload)

        with tempfile.TemporaryDirectory() as directory, \
                patch("installer.diagnostics.emit", side_effect=lambda *a, **k: events is not None and events.append((a, k))):
            record = create_installation(sample="supply-chain", version=VERSION, actor_role="admin", database=DATABASE,
                state_dir=Path(directory), openbkn=OpenBKN(), hook_runner=hook, expected_tables=12,
                knowledge_network=NETWORK, components=components or self.declared, edition=edition)
            saved = json.loads((Path(directory) / "supply-chain.json").read_text())
        return record, saved, payloads

    def test_community_turns_the_professional_components_off_for_the_hooks(self):
        events = []
        record, saved, payloads = self.install("community", events=events)
        self.assertEqual(record["status"], "installed")
        for payload in payloads:
            self.assertEqual(payload["edition"], "community")
            self.assertEqual(payload["components"], {"objects": True, "relations": True, "metrics": False,
                                                     "functions": False, "skills": False})
        self.assertEqual(saved["skippedForEdition"], ["functions", "skills", "metrics"])
        notes = [k.get("reason", "") for a, k in events if a and a[0] == "skipped"]
        self.assertTrue(any("Professional edition" in n and "functions, skills, metrics" in n for n in notes), notes)

    def test_community_keeps_what_the_sample_does_not_declare_off_without_a_professional_note(self):
        _record, saved, payloads = self.install("community", {"objects": True, "relations": True, "metrics": False,
                                                              "functions": False, "skills": False})
        self.assertNotIn("skippedForEdition", saved)
        self.assertEqual(payloads[0]["components"]["functions"], False)

    def test_professional_and_unknown_editions_run_unchanged(self):
        for edition in ("professional", None):
            with self.subTest(edition=edition):
                record, saved, payloads = self.install(edition)
                self.assertEqual(record["status"], "installed")
                self.assertEqual(payloads[0]["components"], self.declared)
                self.assertNotIn("skippedForEdition", saved)
                self.assertEqual("edition" in payloads[0], edition is not None)

    def test_a_community_install_with_every_professional_component_off_has_an_empty_execution_receipt(self):
        _record, saved, _payloads = self.install("community", {"objects": True, "functions": True, "skills": True})
        self.assertEqual(saved["resources"].get("ownedExecution", {"toolboxes": [], "skills": []}),
                         {"toolboxes": [], "skills": []})

    def test_edition_components_is_pure(self):
        original = dict(self.declared)
        self.assertEqual(edition_components(original, "community")[1], ["functions", "skills", "metrics"])
        self.assertEqual(original, self.declared)
        self.assertEqual(edition_components(None, "community"), ({}, []))
        self.assertEqual(edition_components(original, "professional"), (original, []))


if __name__ == "__main__":
    unittest.main()
