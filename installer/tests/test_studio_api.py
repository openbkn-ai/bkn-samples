import json
import hashlib
import tempfile
import unittest
from pathlib import Path

from installer.contract import OFFICIAL_SOURCE_REPO
from installer.deploy_database import DeployError
from installer.studio_api import (
    get_sample_experience_set,
    ApiError,
    create_sample_installation,
    get_sample_installation,
    get_sample_release_notes,
    installation_view,
    list_samples,
    retry_sample_installation,
)

DIGEST = "a" * 64


def index(name: str = "supply-chain", digest: str = DIGEST) -> dict:
    return {
        "sourceRepo": OFFICIAL_SOURCE_REPO,
        "version": "0.1.0",
        "samples": [
            {
                "name": name,
                "displayName": "Supply",
                "summary": "Orders and stock.",
                "licenseNote": "Demo",
                "questions": ["Can this order ship?"],
                "expectedTables": 12,
                "knowledgeNetworkId": "supply_ontology_hand",
                "knowledgeNetworkDisplayName": "Supply network",
                "manifestSha256": digest,
            }
        ],
    }


class StudioApiTest(unittest.TestCase):
    def test_conflict_display_codes(self):
        for stage, message, expected in [
            ("database", "Missing or incompatible product commerce workload.", "service_conflict"),
            ("database", "A database already belongs to another installation.", "database_conflict"),
            ("discover", "Catalog already exists", "resource_conflict"),
            ("knowledge", "Knowledge network already exists", "ownership_conflict"),
        ]:
            with self.subTest(stage=stage, message=message):
                stages = dict.fromkeys(("database", "discover", "knowledge"), "succeeded")
                stages[stage] = "failed"
                record = {"status": "failed", "stages": stages,
                          "error": {"code": "ownership_conflict", "message": message}}
                view = installation_view(record, "admin")
                self.assertEqual(view["status"], "conflict")
                self.assertEqual(view["error"]["code"], expected)

    def test_new_offline_sample_notes_before_installation(self):
        content = "Offline release notes"
        notes = {"version": "0.1.2", "defaultLocale": "en-US", "documents": [{
            "locale": "en-US", "content": content,
            "digest": "sha256:" + hashlib.sha256(content.encode()).hexdigest()}]}
        with tempfile.TemporaryDirectory() as directory:
            args = dict(sample="new-sample", version="0.1.2", actor_role="admin",
                pinned_version="0.1.0", image_index=index(), repo_index=index(),
                state_dir=Path(directory), imported_release_notes=notes)
            result = get_sample_release_notes(**args)
            self.assertEqual(result["content"], content)
            self.assertEqual(result["resolvedLocale"], "en-US")
            with self.assertRaises(ApiError) as wrong_version:
                get_sample_release_notes(**{**args, "version": "0.1.3"})
            self.assertEqual(wrong_version.exception.status, 404)
            with self.assertRaises(ApiError) as forbidden:
                get_sample_release_notes(**{**args, "actor_role": "anonymous"})
            self.assertEqual(forbidden.exception.status, 401)
            notes["documents"][0]["content"] = "tampered"
            with self.assertRaises(ApiError) as corrupted:
                get_sample_release_notes(**args)
            self.assertEqual(corrupted.exception.status, 500)

    def test_catalog_comes_from_the_index_and_hides_install_for_users(self):
        catalog = list_samples(
            pinned_version="0.1.0",
            image_index=index(),
            repo_index=index(),
            state_dir=Path(tempfile.mkdtemp()),
            actor_role="user",
        )
        sample = catalog["samples"][0]
        self.assertEqual(sample["name"], "supply-chain")
        self.assertEqual(sample["status"], "not_installed")
        self.assertFalse(sample["installable"])
        self.assertEqual(sample["questions"], ["Can this order ship?"])

    def test_sha_mismatch_is_not_installable(self):
        catalog = list_samples(
            pinned_version="0.1.0",
            image_index=index(digest="b" * 64),
            repo_index=index(),
            state_dir=Path(tempfile.mkdtemp()),
            actor_role="admin",
        )
        sample = catalog["samples"][0]
        self.assertEqual(sample["status"], "unavailable")
        self.assertFalse(sample["installable"])

    def test_install_retry_and_conflict_follow_the_control_plane(self):
        state = Path(tempfile.mkdtemp())
        database = {"name": "supply_demo_hand", "host": "db", "port": 3306, "user": "bkn_sample", "password": "secret"}
        calls = {"deploy": 0}

        def deploy(_sample):
            calls["deploy"] += 1

        def openbkn(args):
            if "resources" in args:
                return {"entries": [{}] * 12}
            if "list" in args:
                return {"entries": []}
            return {"id": "cat-1", "name": "bkn-sample-supply-chain"}

        def hook(_stage, _payload):
            return {"ok": True, "resources": {"knowledgeNetworkId": "supply_ontology_hand"}}

        created = create_sample_installation(
            sample="supply-chain",
            actor_role="admin",
            state_dir=state,
            version="0.1.0",
            database=database,
            openbkn=openbkn,
            hook_runner=hook,
            deploy=deploy,
            expected_tables=12,
            knowledge_network={"id": "supply_ontology_hand", "displayName": "供应链本体知识网络-手工版"},
        )
        self.assertEqual(created["status"], "installed")
        self.assertEqual(calls["deploy"], 1)
        self.assertNotIn("secret", json.dumps(created))
        loaded = get_sample_installation(
            sample="supply-chain",
            installation_id=created["id"],
            state_dir=state,
            actor_role="user",
        )
        self.assertEqual(loaded["id"], created["id"])

        again = list_samples(
            pinned_version="0.1.0",
            image_index=index(),
            repo_index=index(),
            state_dir=state,
            actor_role="admin",
        )
        self.assertEqual(again["samples"][0]["status"], "installed")
        self.assertFalse(again["samples"][0]["installable"])
        self.assertFalse(again["samples"][0]["updateAvailable"])
        saved = json.loads((state / "supply-chain.json").read_text(encoding="utf-8"))
        saved["version"] = "0.0.1"
        (state / "supply-chain.json").write_text(json.dumps(saved), encoding="utf-8")
        newer = list_samples(
            pinned_version="0.1.0",
            image_index=index(),
            repo_index=index(),
            state_dir=state,
            actor_role="admin",
        )
        self.assertTrue(newer["samples"][0]["updateAvailable"])
        self.assertEqual(newer["samples"][0]["installedVersion"], "0.0.1")
        self.assertFalse(newer["samples"][0]["installable"])
        self.assertEqual(again["samples"][0]["questions"], ["Can this order ship?"])
        with self.assertRaises(ApiError) as caught:
            create_sample_installation(
                sample="supply-chain",
                actor_role="admin",
                state_dir=state,
                version="0.1.0",
                database=database,
                openbkn=openbkn,
                hook_runner=hook,
                deploy=deploy,
                expected_tables=12,
                knowledge_network={"id": "supply_ontology_hand", "displayName": "供应链本体知识网络-手工版"},
            )
        self.assertEqual(caught.exception.code, "already_installed")
        self.assertEqual(caught.exception.status, 409)

    def test_non_admin_cannot_install(self):
        calls = {"deploy": 0}

        def deploy(_sample):
            calls["deploy"] += 1

        with self.assertRaises(ApiError) as caught:
            create_sample_installation(
                sample="supply-chain",
                actor_role="user",
                state_dir=Path(tempfile.mkdtemp()),
                version="0.1.0",
                database={"name": "supply_demo_hand"},
                openbkn=lambda _args: {"entries": []},
                hook_runner=lambda *_args: {"ok": True},
                deploy=deploy,
                expected_tables=12,
                knowledge_network={"id": "supply_ontology_hand", "displayName": "供应链"},
            )
        self.assertEqual(caught.exception.code, "forbidden")
        self.assertEqual(caught.exception.status, 403)
        self.assertEqual(calls["deploy"], 0)

    def test_retry_uses_the_existing_installation_id(self):
        state = Path(tempfile.mkdtemp())
        (state / "supply-chain.json").write_text(
            json.dumps(
                {
                    "id": "inst-supply-chain",
                    "sample": "supply-chain",
                    "version": "0.1.0",
                    "status": "failed",
                    "stages": {"discover": "succeeded"},
                    "error": {"code": "verify_failed", "message": "smoke failed"},
                }
            ),
            encoding="utf-8",
        )

        def openbkn(args):
            if "resources" in args:
                return {"entries": [{}] * 12}
            if "list" in args:
                return {"entries": [{"id": "cat-1", "name": "bkn-sample-supply-chain", "tags": ["bkn-samples", "bkn-sample-supply-chain", "bkn-samples-version-0-1-0"]}]}
            return {"id": "cat-1"}

        retried = retry_sample_installation(
            sample="supply-chain",
            installation_id="inst-supply-chain",
            actor_role="admin",
            state_dir=state,
            version="0.1.0",
            database={"name": "supply_demo_hand"},
            openbkn=openbkn,
            hook_runner=lambda *_args: {"ok": True, "resources": {}},
            deploy=lambda _sample: None,
            expected_tables=12,
            knowledge_network={"id": "supply_ontology_hand", "displayName": "供应链本体知识网络-手工版"},
        )
        self.assertEqual(retried["status"], "installed")
        self.assertEqual(retried["id"], "inst-supply-chain")

    def test_database_stage_stays_running_until_the_database_is_ready(self):
        state = Path(tempfile.mkdtemp())

        def deploy(_sample):
            record = json.loads((state / "supply-chain.json").read_text(encoding="utf-8"))
            self.assertEqual(record["status"], "installing")
            view = installation_view(record, "admin")
            self.assertEqual(view["stages"][0], {"id": "database", "name": "准备样例库", "state": "running"})
            raise DeployError("database_not_ready", "the sample database did not become ready")

        with self.assertRaises(ApiError) as caught:
            create_sample_installation(
                sample="supply-chain",
                actor_role="admin",
                state_dir=state,
                version="0.1.0",
                database={"name": "supply_demo_hand"},
                openbkn=lambda _args: {"entries": []},
                hook_runner=lambda *_args: {"ok": True},
                deploy=deploy,
                expected_tables=12,
                knowledge_network={"id": "supply_ontology_hand", "displayName": "供应链"},
            )
        self.assertEqual(caught.exception.code, "database_not_ready")
        view = installation_view(json.loads((state / "supply-chain.json").read_text(encoding="utf-8")), "admin")
        self.assertEqual(view["stages"][0]["state"], "failed")
        self.assertEqual(view["stages"][1]["state"], "pending")

    def test_name_conflict_can_be_retried_by_an_admin(self):
        state = Path(tempfile.mkdtemp())
        (state / "supply-chain.json").write_text(
            json.dumps(
                {
                    "id": "inst-supply-chain",
                    "sample": "supply-chain",
                    "version": "0.1.0",
                    "status": "failed",
                    "stages": {"database": "succeeded", "discover": "succeeded"},
                    "error": {"code": "ownership_conflict", "message": "knowledge network already exists"},
                }
            ),
            encoding="utf-8",
        )
        admin = list_samples(
            pinned_version="0.1.0",
            image_index=index(),
            repo_index=index(),
            state_dir=state,
            actor_role="admin",
        )["samples"][0]
        user = list_samples(
            pinned_version="0.1.0",
            image_index=index(),
            repo_index=index(),
            state_dir=state,
            actor_role="user",
        )["samples"][0]
        self.assertEqual(admin["status"], "conflict")
        self.assertTrue(admin["installable"])
        self.assertFalse(user["installable"])
        view = get_sample_installation(
            sample="supply-chain",
            installation_id="inst-supply-chain",
            state_dir=state,
            actor_role="admin",
        )
        self.assertEqual([stage["state"] for stage in view["stages"]], ["succeeded", "succeeded", "failed", "pending", "pending"])


if __name__ == "__main__":
    unittest.main()



class ExperienceSetApiTest(unittest.TestCase):
    NETWORK = "supply_ontology_hand"
    RECORDED = {"kind": "ExperienceSet", "spec": {"cases": []}}

    def write(self, state: Path, name: str, **record) -> None:
        record.setdefault("experienceSet", self.RECORDED)
        record.setdefault("resources", {"knowledgeNetworkId": self.NETWORK})
        (state / f"{name}.json").write_text(json.dumps({"sample": name, "version": "0.1.12", **record}),
                                            encoding="utf-8")

    def read(self, state: Path, network: str = NETWORK) -> dict:
        return get_sample_experience_set(knowledge_network=network, state_dir=state, actor_role="user")

    def test_the_installed_sample_that_owns_the_network_answers(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary)
            self.write(state, "world-cup", status="installed", resources={"knowledgeNetworkId": "world_cup"})
            self.write(state, "supply-chain", status="installed")
            self.assertEqual(self.read(state), {"sample": "supply-chain", "version": "0.1.12",
                                                "knowledgeNetwork": self.NETWORK, "experienceSet": self.RECORDED})

    def test_other_networks_and_unfinished_installations_have_none(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary)
            for status in ("installing", "failed", "uninstalled"):
                self.write(state, "supply-chain", status=status)
                with self.subTest(status=status), self.assertRaises(ApiError) as raised:
                    self.read(state)
                self.assertEqual(raised.exception.code, "experience_set_unavailable")
            self.write(state, "supply-chain", status="installed", experienceSet=None)
            with self.assertRaises(ApiError):
                self.read(state)
            self.write(state, "supply-chain", status="installed")
            with self.assertRaises(ApiError):
                self.read(state, "hand_made_network")

    def test_reading_requires_a_signed_in_role(self):
        with tempfile.TemporaryDirectory() as temporary, self.assertRaises(ApiError):
            get_sample_experience_set(knowledge_network=self.NETWORK, state_dir=Path(temporary), actor_role="")
