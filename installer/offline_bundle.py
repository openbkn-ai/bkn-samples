"""Admin-imported fixed packages. No catalog fetch or hook execution on upload."""

import json
import re
import shutil
import tempfile
from pathlib import Path
from threading import Lock

from installer.catalog_source import object_pairs
from installer.contract import load_sample, validate_document
from installer.remote_bundle import compatibility, extract_package, require, safe_path, sha
from installer import diagnostics
from installer.remote_installation import _retry_with_current_executor, executor_digest
from installer.offline_image import (file_sha, validate_layout, MAX_OFFLINE_ARCHIVE,
                                     MAX_OFFLINE_CONTENT, MAX_OFFLINE_FILE)
from installer.state_store import write_json
from installer.studio_api import ApiError, _card, _read_state, timestamp


def validate_product_services(directory, release, document):
    from installer.product_service import CAPABILITY, DATABASE, SAMPLE, service_contract
    require("serviceImages" not in release and not (directory / "services.lock").exists()
            and not (directory / "runtime/services").exists(), "embedded service images are not supported")
    enabled = CAPABILITY in release["requires"]["capabilities"]
    require(bool(document["spec"].get("services")) == enabled, "product service requirements differ")
    if enabled:
        require(release.get("databaseRuntime") == "shared-mariadb", "expected shared database")
        if document["metadata"]["name"] == SAMPLE and document["spec"]["database"]["name"] != DATABASE:
            raise ApiError(400, "offline_database_incompatible",
                           f"This ecommerce package targets a different database. Import a package for {DATABASE}.")
        service_contract(document)


class OfflinePackages:
    def __init__(self, root, state_dir, runtime):
        self.root, self.state_dir, self.runtime = root, state_dir, runtime
        self.directory = state_dir / "offline"
        self.lock = Lock()

    def inspect(self, directory, digest):
        descriptor = directory / "offline-release.json"
        require(descriptor.stat().st_size <= 2 * 1024 * 1024, "offline metadata exceeds size limit")
        release = json.loads(descriptor.read_text(encoding="utf-8"), object_pairs_hook=object_pairs)
        require(release.get("apiVersion") == "samples.openbkn.ai/offline.v2", "requires a self-contained offline.v2 package")
        require(isinstance(release.get("version"), str) and re.fullmatch(r"\d+\.\d+\.\d+", release["version"]),
                "invalid offline version")
        shared = release.get("databaseRuntime") == "shared-mariadb"
        if shared:
            require("database.shared" in release["requires"]["capabilities"], "missing shared database capability")
            require(not release.get("dataImageRef"), "shared runtime packages must not require a sample image")
        else:
            require(isinstance(release.get("dataImageRef"), str) and
                    re.fullmatch(r"[a-z0-9][a-z0-9./:_-]*@sha256:[a-f0-9]{64}", release["dataImageRef"]),
                    "legacy offline data image must have a fixed digest")
        compatibility(release["requires"], self.runtime.platform_version,
                      self.runtime.architecture, self.runtime.capabilities)
        document = load_sample(directory)
        require(not validate_document(directory, document), "invalid sample contract")
        require(re.fullmatch(r"[a-z][a-z0-9-]{0,31}", document["metadata"]["name"]), "invalid sample identity")
        require(document["spec"]["data"]["mode"] == "embedded", "offline package requires embedded data")
        files = release["files"]
        require(isinstance(files, list) and files, "missing file digests")
        expected = {}
        for item in files:
            path = safe_path(item["path"]).as_posix()
            require(path not in expected and path != "offline-release.json", "duplicate or reserved file")
            expected[path] = item["digest"]
        actual = {p.relative_to(directory).as_posix() for p in directory.rglob("*")
                  if p.is_file() and p != descriptor}
        require(actual == set(expected), "offline file inventory differs")
        for path, expected_digest in expected.items():
            require(file_sha(directory / path) == expected_digest, "offline file digest differs")
        if not shared:
            require((directory / "runtime/prepare_offline.py").is_file(), "offline image preparation tool is missing")
            validate_layout(directory / "runtime/oci", release["dataImageRef"], release["requires"]["architectures"])
        validate_product_services(directory, release, document)
        notes = []
        for note in release["releaseNotes"]:
            require(re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", note["locale"]), "invalid notes locale")
            path = safe_path(note["path"]).as_posix()
            require(expected.get(path) == note["digest"], "notes digest differs")
            require((directory / path).stat().st_size <= 256 * 1024, "notes exceed size limit")
            content = (directory / path).read_text(encoding="utf-8")
            require(content.strip(), "empty release notes")
            notes.append({"locale": note["locale"], "content": content, "digest": note["digest"]})
        require(notes and len({n["locale"] for n in notes}) == len(notes), "missing or duplicate notes")
        return {"sample": document["metadata"]["name"], "version": release["version"],
                "packageDigest": digest, "manifestSha256": sha((directory / "sample.yaml").read_bytes())[7:],
                "document": document, "dataImageRef": release.get("dataImageRef"),
                "releaseNotes": {"version": release["version"], "defaultLocale": notes[0]["locale"], "documents": notes}}

    def import_package(self, archive, role):
        if role != "admin":
            raise ApiError(403, "forbidden", "an administrator must import the sample")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with diagnostics.context(operation="import", stage="download"), diagnostics.step("offline-import"), \
                self.lock, tempfile.TemporaryDirectory(dir=self.directory) as temporary:
            try:
                digest = file_sha(archive)
                extracted = Path(temporary) / "sample"
                extract_package(archive, extracted, {"digest": digest},
                                max_archive=MAX_OFFLINE_ARCHIVE, max_content=MAX_OFFLINE_CONTENT, max_file=MAX_OFFLINE_FILE)
                release = self.inspect(extracted, digest)
                diagnostics.emit("offline.validated", sample_id=release["sample"], version=release["version"], digest=digest)
                destination = self.directory / release["sample"]
                if destination.exists():
                    existing = json.loads((destination / "release.json").read_text(encoding="utf-8"))
                    if existing["packageDigest"] != digest:
                        raise ApiError(409, "offline_package_conflict",
                                       "A different package for this sample is already imported. Remove it before importing this one.")
                    return {"sample": release["sample"], "version": release["version"], "packageDigest": digest}
                used = sum(p.stat().st_size for p in self.directory.glob("*/package.tar.gz"))
                require(used + archive.stat().st_size <= 3 * MAX_OFFLINE_ARCHIVE, "offline cache exceeds 3 GiB")
                staged = Path(temporary) / "stored"
                staged.mkdir(mode=0o700)
                shutil.copyfile(archive, staged / "package.tar.gz")
                (staged / "package.tar.gz").chmod(0o600)
                write_json(staged / "release.json", release)
                staged.rename(destination)
                return {"sample": release["sample"], "version": release["version"], "packageDigest": digest}
            except (ValueError, KeyError, TypeError, OSError) as error:
                raise ApiError(400, "invalid_package", "Offline package is invalid, incomplete, or conflicts with an imported package. Use a complete offline.v2 package with embedded sample data.") from error

    def releases(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.directory.glob("*/release.json"))]

    def find(self, sample):
        return next((r for r in self.releases() if r["sample"] == sample), None)

    def delete_package(self, sample, role):
        if role != "admin":
            raise ApiError(403, "forbidden", "an administrator must remove the offline sample")
        destination = self.directory / sample
        with self.lock:
            if not destination.exists():
                return {"sample": sample, "deleted": False}
            current = _read_state(self.state_dir, sample)
            if current and (current.get("status") in {"installing", "installed", "uninstalling", "uninstall_failed"}
                            or (current.get("status") == "failed" and current.get("offlineRelease"))):
                raise ApiError(409, "offline_in_use", "the offline package is required by installation or retry")
            shutil.rmtree(destination)
        return {"sample": sample, "deleted": True}

    def merge(self, result, role):
        result["canImport"] = role == "admin"
        for release in self.releases():
            document = release["document"]
            spec = document["spec"]
            item = {**document["metadata"], **spec["studio"], "manifestSha256": release["manifestSha256"],
                    "expectedTables": spec["database"]["expectedTables"], "components": spec["components"],
                    "knowledgeNetworkId": spec["knowledgeNetwork"]["id"],
                    "knowledgeNetworkDisplayName": spec["knowledgeNetwork"]["displayName"],
                    "releaseNotes": release["releaseNotes"]}
            old = next((c for c in result["samples"] if c["name"] == release["sample"]), None)
            # Legacy packages can reuse an explicit language from their catalog card.
            item["language"] = item.get("language") or (old or {}).get("language")
            card = _card(item, release["version"], _read_state(self.state_dir, release["sample"]), role, False)
            card["source"] = "offline"
            card["versions"][0]["manifestSha256"] = release["manifestSha256"]
            if old:
                result["samples"][result["samples"].index(old)] = card
            else:
                result["samples"].append(card)

    def prepare(self, release, retry=False):
        with self.lock:
            if self.find(release["sample"]) != release:
                raise ApiError(409, "version_changed", "offline package changed; reload and confirm again")
            return self._prepare(release, retry)

    def _prepare(self, release, retry=False):
        sample = release["sample"]
        current = _read_state(self.state_dir, sample)
        try:
            self.runtime.require_executor()
        except ValueError as error:
            raise ApiError(409, "runtime_upgrade_required", str(error)) from error
        if retry:
            if not current or current.get("status") != "failed":
                raise ApiError(409, "already_installing", "only a failed installation can be retried")
            fixed = current.get("offlineRelease") or {}
            if fixed.get("packageDigest") != release["packageDigest"]:
                raise ApiError(409, "version_changed", "retry requires the original package")
            _retry_with_current_executor(fixed, executor_digest(self.root), self.runtime.executor_image, sample)
            current["offlineRelease"] = fixed
            current["status"] = "installing"
            current.pop("error", None)
        else:
            if current:
                code = {"installed": "already_installed", "failed": "use_retry", "installing": "already_installing", "uninstalling": "already_installing", "uninstall_failed": "use_retry"}.get(current.get("status"))
                if code:
                    raise ApiError(409, code, "an installation already exists")
            current = {"id": f"inst-{sample}", "sample": sample, "version": release["version"],
                       "status": "installing", "stages": {}, "startedAt": timestamp(),
                       "manifestSha256": release["manifestSha256"], "packageDigest": release["packageDigest"],
                       "dataImageRef": release.get("dataImageRef"), "releaseNotesSnapshot": release["releaseNotes"],
                       "offlineRelease": {"packageDigest": release["packageDigest"],
                                          "executorDigest": executor_digest(self.root),
                                          "executorImage": self.runtime.executor_image}}
        write_json(self.state_dir / f"{sample}.json", current)

    def execute(self, release, install, retry=False):
        with tempfile.TemporaryDirectory(dir=self.directory) as temporary:
            root = Path(temporary)
            sample_dir = root / "samples" / release["sample"]
            with diagnostics.context(stage="download"), diagnostics.step("offline-extract"):
                extract_package(self.directory / release["sample"] / "package.tar.gz", sample_dir,
                                {"digest": release["packageDigest"]},
                                max_archive=MAX_OFFLINE_ARCHIVE, max_content=MAX_OFFLINE_CONTENT, max_file=MAX_OFFLINE_FILE)
            with diagnostics.context(stage="preflight"), diagnostics.step("offline-validate"):
                require(self.inspect(sample_dir, release["packageDigest"]) == release, "cached offline package changed")
            (root / "VERSION").write_text(release["version"])
            return install(root, release["version"], release.get("dataImageRef"), retry)
