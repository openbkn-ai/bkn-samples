import base64
import json
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, call, patch
from pathlib import Path

from installer.control_plane import ControlError
from installer.runtime import database_config, install_sample, openbkn_json, retry_sample, run_platform_hook
from installer.deploy_database import DeployError
from installer.studio_api import ApiError, get_sample_experience_set, installation_view, _write_installing

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "secret-password"


def completed(stdout: str = "", code: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr="")


class RuntimeTest(unittest.TestCase):
    def test_services_are_opt_in_and_require_a_provider(self):
        from installer.runtime import service_options
        from unittest.mock import Mock
        provider = Mock()
        self.assertEqual(service_options(ROOT, "supply-chain", provider), {})
        provider.preflight.assert_not_called()
        document = {"spec": {"services": [{"name": "admin"}]}}
        with patch("installer.runtime._sample", return_value=(ROOT, document)):
            with self.assertRaises(DeployError):
                service_options(ROOT, "demo", None)
            options = service_options(ROOT, "demo", provider)
            self.assertIs(options["service_step"], provider.preflight.return_value)

    def test_kubectl_timeout_does_not_override_in_cluster_client_config(self):
        from installer.runtime import kubectl_run
        with patch("installer.runtime.subprocess.run", return_value=completed()) as run:
            kubectl_run(["get", "statefulset", "sample", "-n", "samples"])
        self.assertEqual(run.call_args.args[0], ["kubectl", "get", "statefulset", "sample", "-n", "samples"])
        self.assertEqual(run.call_args.kwargs["timeout"], 30)

    def test_deploy_error_is_reported_at_database_without_false_success(self):
        for retry, code in ((retry, code) for retry in (False, True)
                            for code in ("install_failed", "database_permission_denied", "ownership_conflict")):
            with self.subTest(retry=retry, code=code), tempfile.TemporaryDirectory() as directory:
                state = Path(directory)
                def deploy(_sample):
                    raise DeployError(code, "Database preflight failed")
                kwargs = {}
                if retry:
                    _write_installing(state, "supply-chain", "0.1.0")
                    kwargs = {"installation_id": "inst-supply-chain", "accepted": True}
                with patch("installer.runtime.shared_database.configured", return_value=True), \
                     patch("installer.runtime.shared_database.prepare", side_effect=DeployError(code, "Database preflight failed")), \
                     self.assertRaises(ApiError):
                    (retry_sample if retry else install_sample)(
                        sample="supply-chain", actor_role="admin", state_dir=state,
                        root=ROOT, version="0.1.0", deploy=deploy,
                        kubectl=lambda *_: self.fail("Must not read credentials"),
                        run=lambda *_: self.fail("Must not execute hooks"), **kwargs)
                record = json.loads((state / "supply-chain.json").read_text())
                view = installation_view(record, "admin")
                self.assertEqual(view["error"]["stage"], "database")
                self.assertEqual([s["state"] for s in view["stages"]],
                                 ["failed", "pending", "pending", "pending", "pending"])

    def test_hook_keeps_a_structured_failure_without_a_code(self):
        def run(_argv, env):
            Path(env["BKN_SAMPLE_OUTPUT"]).write_text(
                json.dumps({"ok": False, "code": "", "message": "import_kn.py failed"}),
                encoding="utf-8",
            )
            return completed(code=1)

        result = run_platform_hook(
            ROOT, "platform-install", {"sample": "supply-chain"}, run
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["message"], "import_kn.py failed")

    def test_hook_failure_preserves_the_cause_and_redacts_credentials(self):
        for structured in (False, True):
            with self.subTest(structured=structured):
                def run(_argv, env):
                    if structured:
                        Path(env["BKN_SAMPLE_OUTPUT"]).write_text(json.dumps({
                            "ok": False, "code": "", "message": "register_native_function_toolbox.py failed"}))
                    return subprocess.CompletedProcess([], 1, "",
                        "toolbox list: 404 page not found; Bearer admin-token; database=" + PASSWORD)

                result = run_platform_hook(ROOT, "platform-install", {
                    "sample": "supply-chain", "database": {"password": PASSWORD}}, run,
                    env={"BKN_TOKEN": "admin-token"})
                self.assertFalse(result["ok"])
                self.assertIn("toolbox list: 404 page not found", result["message"])
                self.assertNotIn("admin-token", result["message"])
                self.assertNotIn(PASSWORD, result["message"])
                if structured:
                    self.assertIn("register_native_function_toolbox.py failed", result["message"])

    @patch("installer.runtime.shared_database.configured", return_value=True)
    @patch("installer.runtime.shared_database.prepare", return_value={"name": "supply_demo_hand", "host": "shared-db", "port": 3306, "user": "sample-user", "password": PASSWORD})
    def test_install_passes_the_secret_to_the_hook_and_hides_it(self, prepare, configured):
        seen = {}

        def deploy(_sample):
            return {
                "service": "bkn-sample-supply-chain",
                "namespace": "openbkn-samples",
                "host": "bkn-sample-supply-chain.openbkn-samples.svc",
                "port": 3306,
                "database": "supply_demo_hand",
                "user": "bkn_sample",
                "image": "ghcr.io/openbkn-ai/bkn-samples@sha256:" + "a" * 64,
            }

        def kubectl(_args, stdin=None):
            return completed(base64.b64encode(PASSWORD.encode("utf-8")).decode("ascii"))

        def run(argv, env):
            if argv[0] == "openbkn":
                seen["token"] = (env or {}).get("BKN_TOKEN")
                if "resources" in argv:
                    return completed(json.dumps({"entries": [{}] * 15}))
                if "list" in argv:
                    return completed(json.dumps({"entries": []}))
                return completed(json.dumps({"id": "cat-1", "name": "bkn-sample-supply-chain"}))
            payload = json.loads(env["_BKN_HOOK_INPUT"])
            seen["password"] = payload["database"]["password"]
            seen["network"] = payload["knowledgeNetwork"]["id"]
            seen["edition"] = payload.get("edition")
            seen["hook_token"] = env.get("BKN_TOKEN")
            seen.setdefault("configs", []).append(env.get("BKN_SAMPLE_CONFIG"))
            self.assertFalse((Path(env["BKN_SAMPLE_CONFIG"]).parents[1] / "supply-chain.json").exists())
            Path(env["BKN_SAMPLE_OUTPUT"]).write_text(json.dumps({"ok": True, "resources": {
                "ownedExecution": {"toolboxes": ["box-1"], "skills": []}}}), encoding="utf-8")
            return completed()

        state_dir = Path(tempfile.mkdtemp())
        from installer.tests.test_workshop_apps import Workshop
        workshop = Workshop(boxes={"box-1": ("供应链原生计算函数", {"齐套检查": "tool-kit", "产线可生产": "tool-line",
            "排产联动与逐级齐套评估": "tool-tree", "sh_trial_booking_check": "tool-check"})})
        # The platform hook created the sample's metrics; they have new IDs here.
        from installer.workshop_apps import metric_codes
        workshop.metrics = {code: (f"metric-{code}", 1) for code in metric_codes(ROOT / "samples" / "supply_ontology_hand").values()}
        with patch("installer.uninstall.platform_client", return_value=workshop) as client:
            view = install_sample(
                sample="supply-chain",
                actor_role="admin",
                state_dir=state_dir,
                root=ROOT,
                version="0.1.0",
                deploy=deploy,
                kubectl=kubectl,
                run=run,
                authorization="Bearer admin-token",
            )
        # The sample's Workshop apps are created with the caller's sign-in and recorded.
        # One client tells the edition (by the object metrics route), another creates the apps.
        self.assertEqual(client.call_args_list, [call("Bearer admin-token")] * 2)
        self.assertEqual(seen["edition"], "enterprise")
        self.assertEqual([app["name"] for app in workshop.apps.values()], ["供应链决策智能控制塔", "齐套排产", "供应链指挥中心 · 交付与生产调度"])
        self.assertEqual(json.loads((state_dir / "supply-chain.json").read_text(encoding="utf-8"))["workshopApps"],
                         [{"id": "app-1", "name": "供应链决策智能控制塔"}, {"id": "app-2", "name": "齐套排产"},
                          {"id": "app-3", "name": "供应链指挥中心 · 交付与生产调度"}])
        from installer.workshop_apps import metric_refs, rule_refs
        self.assertEqual({(ref["box"], ref["tool"]) for _, ref in rule_refs(workshop.apps["app-2"]["draft"])},
                         {("box-1", "tool-kit"), ("box-1", "tool-line")})
        tower = workshop.apps["app-1"]
        self.assertTrue({ref["id"] for _, ref in metric_refs(tower["draft"])} <= set(dict(workshop.metrics.values())))
        self.assertEqual(len(tower["draft"]["components"]), 6)
        self.assertTrue(all(item["package"] in workshop.packages for item in tower["draft"]["components"]))
        prepare.assert_called_once()
        self.assertEqual(seen["password"], PASSWORD)
        self.assertEqual(seen["network"], "supply_ontology_hand")
        self.assertEqual(seen["token"], "admin-token")
        self.assertEqual(seen["hook_token"], "admin-token")
        self.assertEqual(len(seen["configs"]), 2)
        self.assertTrue(seen["configs"][0])
        self.assertNotEqual(seen["configs"][0], seen["configs"][1])
        self.assertNotIn(PASSWORD, Path(seen["configs"][0]).read_text(encoding="utf-8") if Path(seen["configs"][0]).is_file() else "")
        self.assertEqual(view["status"], "installed")
        rendered = json.dumps(view)
        self.assertNotIn(PASSWORD, rendered)
        self.assertNotIn("admin-token", rendered)
        record = json.loads((state_dir / "supply-chain.json").read_text(encoding="utf-8"))
        record.setdefault("resources", {})["knowledgeNetworkId"] = "supply_ontology_hand"
        (state_dir / "supply-chain.json").write_text(json.dumps(record), encoding="utf-8")
        served = get_sample_experience_set(knowledge_network="supply_ontology_hand", state_dir=state_dir,
                                           actor_role="user")
        self.assertEqual(served["experienceSet"]["kind"], "ExperienceSet")
        self.assertEqual(served["experienceSet"]["metadata"]["language"], "zh-CN")

    def test_user_retry_does_not_deploy(self):
        state = Path(tempfile.mkdtemp())
        (state / "supply-chain.json").write_text(
            json.dumps({"id": "inst-supply-chain", "sample": "supply-chain", "status": "failed", "stages": {}}),
            encoding="utf-8",
        )
        calls = {"deploy": 0}

        def deploy(_sample):
            calls["deploy"] += 1

        with self.assertRaises(ApiError) as caught:
            retry_sample(
                sample="supply-chain",
                installation_id="inst-supply-chain",
                actor_role="user",
                state_dir=state,
                root=ROOT,
                version="0.1.0",
                deploy=deploy,
                kubectl=lambda *_args, **_kwargs: completed(),
                run=lambda *_args, **_kwargs: completed(),
            )
        self.assertEqual(caught.exception.status, 403)
        self.assertEqual(calls["deploy"], 0)

    def test_cli_failure_keeps_the_reason_and_drops_the_password(self):
        def run(_argv, _env):
            return subprocess.CompletedProcess(
                args=[],
                returncode=1,
                stdout="",
                stderr='Request failed: invalid tag\n{"password":"secret-value"}',
            )

        with self.assertRaises(ControlError) as caught:
            openbkn_json(["vega", "catalog", "list"], run)
        self.assertIn("invalid tag", caught.exception.message)
        self.assertNotIn("secret-value", caught.exception.message)

    def test_cli_null_body_is_an_empty_success(self):
        def run(_argv, _env):
            return subprocess.CompletedProcess(args=[], returncode=0, stdout="null\n", stderr="")

        self.assertEqual(openbkn_json(["vega", "catalog", "enable", "catalog-id"], run), {})

    def test_hook_keeps_an_ownership_code_when_the_script_exits(self):
        def run(_argv, env):
            Path(env["BKN_SAMPLE_OUTPUT"]).write_text(
                json.dumps(
                    {
                        "ok": False,
                        "code": "ownership_conflict",
                        "message": "knowledge network already exists and is not managed by this installer",
                    }
                ),
                encoding="utf-8",
            )
            return completed(code=1)

        result = run_platform_hook(
            ROOT,
            "platform-install",
            {"sample": "supply-chain", "version": "0.1.0"},
            run,
            env={},
            state_dir=Path(tempfile.mkdtemp()),
        )
        self.assertEqual(result["code"], "ownership_conflict")

    def test_database_config_reads_the_secret(self):
        config = database_config(
            {"service": "bkn-sample-supply-chain", "namespace": "openbkn-samples", "host": "db", "port": 3306, "database": "supply_demo_hand", "user": "bkn_sample"},
            lambda _args: completed(base64.b64encode(b"secret").decode("ascii")),
        )
        self.assertEqual(config["password"], "secret")



    def test_bundled_deploy_requires_ownership_and_pins_retry_image(self):
        from unittest.mock import patch
        from installer.runtime import deploy
        image = "ghcr.io/openbkn-ai/bkn-samples@sha256:" + "a" * 64
        with patch("installer.runtime.deploy_database", return_value={"image": image}) as called:
            deploy(ROOT, "supply-chain", data_image_ref=image)
        self.assertTrue(called.call_args.kwargs["require_ownership"])
        self.assertEqual(called.call_args.kwargs["data_image_ref"], image)

    def test_resolved_image_allows_retry_with_empty_chart_reference(self):
        from unittest.mock import patch
        from installer.runtime import _record_database_image
        from installer.studio_api import _write_installing, _read_state
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            image = "ghcr.io/openbkn-ai/bkn-samples@sha256:" + "a" * 64
            _write_installing(state, "supply-chain", "0.1.0", data_image_ref=None)
            _record_database_image(state, "supply-chain", "0.1.0", {"image": image})
            current = _read_state(state, "supply-chain")
            self.assertEqual(current["dataImageRef"], image)
            current["status"] = "failed"
            (state / "supply-chain.json").write_text(json.dumps(current))
            def stop_after_deploy(_sample):
                self.assertEqual(_read_state(state, "supply-chain")["dataImageRef"], image)
                raise ControlError("install_failed", "sentinel")
            with patch("installer.runtime.configured_image_ref", return_value=None), \
                 patch("installer.runtime.shared_database.configured", return_value=True), \
                 patch("installer.runtime.shared_database.prepare", side_effect=ControlError("install_failed", "sentinel")), \
                 self.assertRaises(ApiError) as error:
                retry_sample(sample="supply-chain", installation_id=current["id"], actor_role="admin", state_dir=state,
                             root=ROOT, version="0.1.0", deploy=stop_after_deploy, kubectl=lambda _: None, run=lambda *_: None)
            self.assertEqual(error.exception.code, "install_failed")


class WorkshopAppStepTest(unittest.TestCase):
    network = {"id": "supply_ontology_hand", "displayName": "供应链本体知识网络-手工版"}
    resources = {"ownedExecution": {"toolboxes": ["box-1"], "skills": []}}

    def step(self):
        from installer.runtime import workshop_app_step
        return workshop_app_step(ROOT, "supply-chain", self.network, "Bearer admin-token")

    def test_without_workshop_the_sample_installs_without_its_apps(self):
        from installer.tests.test_workshop_apps import Workshop
        remembered = []
        with patch("installer.uninstall.platform_client", return_value=Workshop(edition=False)), \
             patch("installer.workshop_apps.specs", side_effect=AssertionError("must skip app dependencies")):
            self.step()([], remembered.append, self.resources)
        self.assertEqual(remembered, [[]])

    def test_an_unreachable_workshop_fails_the_step(self):
        def api(method, path, body=None):
            raise TimeoutError("timed out")
        with patch("installer.uninstall.platform_client", return_value=api):
            with self.assertRaises(ControlError) as caught:
                self.step()([], lambda apps: None, self.resources)
        self.assertEqual(caught.exception.code, "workshop_unavailable")

    def test_a_missing_function_names_it(self):
        from installer.tests.test_workshop_apps import Workshop
        with patch("installer.uninstall.platform_client", return_value=Workshop(boxes={})):
            with self.assertRaises(ControlError) as caught:
                self.step()([], lambda apps: None, self.resources)
        self.assertEqual(caught.exception.code, "workshop_function_missing")
        self.assertIn("供应链原生计算函数 / 齐套检查", caught.exception.message)


class PlatformEditionTest(unittest.TestCase):
    def edition(self, api, authorization="Bearer admin-token"):
        from installer.runtime import platform_edition
        with patch("installer.uninstall.platform_client", return_value=api):
            return platform_edition(authorization)

    def test_workshop_is_enterprise_only_on_install_and_retry(self):
        from installer.tests.test_workshop_apps import Workshop
        for sample in ("supply-chain", "team-planning", "energy-saref4ener-zh-cn", "financial-fibo-zh-cn",
                       "ecommerce-ops-zh-cn"):
            for edition in ("community", "professional", "enterprise"):
                for retry in (False, True):
                    with self.subTest(sample=sample, edition=edition, retry=retry), tempfile.TemporaryDirectory() as tmp:
                        api = Workshop(edition=edition == "enterprise", object_metrics=edition != "community")
                        state = {"status": "failed", "id": "attempt", "version": "1.0.0"}
                        method = "retry_installation" if retry else "create_installation"
                        with patch("installer.uninstall.platform_client", return_value=api), \
                             patch("installer.runtime.shared_database.configured", return_value=True), \
                             patch("installer.runtime.shared_database.prepare"), \
                             patch("installer.runtime._read_state", return_value=state), \
                             patch("installer.runtime.record_experience_set"), \
                             patch("installer.runtime.installation_view"), \
                             patch("installer.runtime." + method) as install:
                            (retry_sample if retry else install_sample)(
                                sample=sample, actor_role="admin", root=ROOT, state_dir=Path(tmp),
                                version="1.0.0", authorization="Bearer admin-token", run=None,
                                deploy=None, kubectl=None, service_provider=Mock(), **({"installation_id": "attempt"} if retry else {}))
                            self.assertEqual(install.call_args.kwargs["edition"], edition)
                            self.assertEqual(callable(install.call_args.kwargs["workshop_apps"]), edition == "enterprise")

    def test_a_platform_with_metrics_and_workshop_is_enterprise(self):
        from installer.tests.test_workshop_apps import Workshop
        self.assertEqual(self.edition(Workshop()), "enterprise")

    def test_professional_without_workshop_is_still_professional(self):
        # Workshop is Enterprise only: its routes answer 404 on Professional, which keeps its Professional steps.
        from installer.tests.test_workshop_apps import Workshop
        self.assertEqual(self.edition(Workshop(edition=False)), "professional")

    def test_a_platform_whose_object_metrics_route_answers_404_is_community(self):
        from installer.tests.test_workshop_apps import Workshop
        self.assertEqual(self.edition(Workshop(edition=False, object_metrics=False)), "community")

    def test_an_unreachable_platform_or_a_missing_sign_in_leaves_the_edition_unknown(self):
        def api(method, path, body=None):
            raise TimeoutError("timed out")
        self.assertIsNone(self.edition(api))
        self.assertIsNone(self.edition(api, authorization=None))


if __name__ == "__main__":
    unittest.main()
