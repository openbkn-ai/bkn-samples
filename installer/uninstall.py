"""Sample uninstall using recorded resource IDs, ownership checks and progress."""
import json
import os
import re
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, HTTPRedirectHandler, ProxyHandler, build_opener

import yaml

from installer import shared_database, workshop_apps
from installer.control_plane import catalog_name, ownership_tags
from installer.deploy_database import NAMESPACE, _workload_name, database_read_error
from installer.history import read_installation_history, record_terminal_installation
from installer.state_store import write_json
from installer.studio_api import ApiError, _read_state, timestamp
from installer import diagnostics

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


# Cleanup only contacts the configured platform endpoint. Do not route through
# a workstation proxy or follow an internal API redirect to an external site.
urlopen = build_opener(ProxyHandler({}), _NoRedirect()).open

SAMPLE_NAME_RE = re.compile(r"^[a-z0-9-]{1,32}$")

UNINSTALL_STAGES = (("preflight", "检查样例资源归属"), ("knowledge", "删除知识网络和指标"), ("capabilities", "删除函数和 Skill"),
                    ("discover", "删除数据源"), ("database", "删除样例库和存储"), ("verify", "验证清理结果"))


class PlatformFailure(ApiError):
    """Only status, a bounded code and known safe reasons leave the HTTP client."""
    def __init__(self, status, code="", *, proxy_pending=False):
        self.upstream = {"status": status}
        if code:
            self.upstream["code"] = code
        label = f"HTTP {status}" + (f", {code}" if code else "")
        if proxy_pending:
            self.upstream["reason"] = "proxy_sync_pending"
            super().__init__(409, "uninstall_proxy_sync_pending",
                             f"Knowledge network proxy synchronization is pending ({label}); retry the uninstall after synchronization completes.")
        else:
            super().__init__(500, "uninstall_failed",
                             f"Platform resource operation failed ({label}); retry the uninstall.")


def _platform_failure(error, method, path):
    try:
        raw = error.read(16385)
        payload = json.loads(raw) if len(raw) <= 16384 else {}
    except (ValueError, OSError):
        payload = {}
    finally:
        error.close()
    if not isinstance(payload, dict):
        payload = {}
    code = payload.get("error_code", "")
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,159}", code):
        code = ""
    pending = (method == "DELETE" and error.code == 409
               and re.fullmatch(r"/api/bkn-backend/v1/knowledge-networks/[^/?]+", path)
               and code == "BknBackend.KnowledgeNetwork.InternalError"
               and payload.get("error_details") == "knowledge network proxy synchronization is pending")
    return PlatformFailure(error.code, code, proxy_pending=bool(pending))


def platform_client(authorization):
    base = os.environ["BKN_BASE_URL"].rstrip("/")
    def call(method, path, body=None):
        # A component package goes as its zip; everything else is JSON.
        if isinstance(body, workshop_apps.Upload):
            data, content_type = body.data, body.content_type
        else:
            data, content_type = (json.dumps(body).encode() if body is not None else None), "application/json"
        request = Request(base + path, method=method, data=data,
                          headers={"Authorization": authorization, "Content-Type": content_type})
        for attempt in range(2):
            try:
                with diagnostics.secrets([authorization, authorization.removeprefix("Bearer ")]), \
                        diagnostics.step("http", method=method, url=diagnostics.safe_url(base + path),
                                         attempt=attempt + 1, timeout_seconds=30), \
                        urlopen(request, timeout=30) as response:
                    diagnostics.emit("http.response", status=response.status)
                    raw = response.read()
                    return json.loads(raw) if raw else {}
            except HTTPError as error:
                failure = _platform_failure(error, method, path)
                if error.code == 404:
                    return None
                if failure.code == "uninstall_proxy_sync_pending":
                    raise failure from None
                # DELETE is idempotent. Retry a platform conflict only once;
                # a persistent conflict must remain a visible uninstall failure.
                if method == "DELETE" and error.code == 409 and attempt == 0:
                    time.sleep(1)
                    continue
                raise failure from None
    return call


def _delete_network(api, path, required_tags, uninstall_deadline):
    # Generations are internal Backend fields, so the authoritative DELETE guard
    # decides convergence. Retry only its known pending-sync rejection, not every
    # 409. Recheck ownership after each wait; never weaken the server's guard.
    deadline = min(uninstall_deadline, time.monotonic() + 120)
    last_failure = None
    for attempt in range(60):
        if time.monotonic() >= deadline:
            break
        try:
            return api("DELETE", path)
        except PlatformFailure as error:
            if error.code != "uninstall_proxy_sync_pending":
                raise
            last_failure = error
        remaining = deadline - time.monotonic()
        if attempt == 59 or remaining <= 0:
            break
        time.sleep(min(2, remaining))
        if time.monotonic() >= deadline:
            break
        resource = _single(api("GET", path))
        if resource is None:
            return
        if not required_tags.issubset(set(resource.get("tags") or [])):
            raise ApiError(409, "ownership_conflict", "The knowledge network no longer belongs to this sample; cleanup stopped.")
    failure = ApiError(409, "uninstall_proxy_sync_timeout",
                       "Knowledge network proxy synchronization did not complete within the uninstall wait budget; retry the uninstall after synchronization completes.")
    if last_failure is not None:
        failure.upstream = last_failure.upstream
        failure.message += f" (HTTP {last_failure.upstream['status']}, {last_failure.upstream.get('code', '')})"
    raise failure


def _single(value):
    if isinstance(value, dict) and "entries" in value:
        entries = value["entries"]
        if isinstance(entries, list) and len(entries) <= 1:
            return entries[0] if entries else None
        raise ApiError(500, "uninstall_failed", "Ambiguous resource response.")
    if value is not None and not isinstance(value, dict):
        raise ApiError(500, "uninstall_failed", "Invalid resource response.")
    return value


def _path(prefix, resource_id):
    if not isinstance(resource_id, str) or not resource_id:
        raise ApiError(409, "ownership_conflict", "The sample resource receipt is incomplete.")
    return prefix + quote(resource_id, safe="")


def _catalog_datasets(api, catalog_id):
    """Datasets the sample wrote into its own catalog. Vega does not delete them with the catalog
    (``protected_resources``), so they are removed first; they belong to the sample with its catalog."""
    found = api("GET", "/api/vega-backend/v1/resources?catalog_id=" + quote(catalog_id, safe="") + "&category=dataset&limit=-1")
    if found is None:
        return []
    if not isinstance(found, dict) or not isinstance(found.get("entries"), list) or any(
            not isinstance(item, dict) or item.get("catalog_id") != catalog_id or item.get("category") != "dataset"
            for item in found["entries"]):
        raise ApiError(500, "uninstall_failed", "Cannot check the sample catalog datasets.")
    return [_path("/api/vega-backend/v1/resources/", item.get("id")) for item in found["entries"]]


def _failed_resources(state_dir, sample, record):
    """Recover only this installation's local receipts, never infer ownership from a new package."""
    resources = dict(record.get("resources") or {})
    shared = state_dir / sample
    history, _ = read_installation_history(state_dir, sample, record)
    hook_started = any(
        any(stage in (attempt.get("stages") or {}) for stage in ("knowledge", "capabilities", "verify"))
        for attempt in [record, *history]
        if attempt.get("id") == record.get("id") and attempt.get("operation") != "uninstall"
    )
    hook_started = hook_started or bool(resources.get("knowledgeNetworkId"))
    catalog_id = record.get("catalogId")
    try:
        if (shared / "config.yaml").exists():
            config = yaml.safe_load((shared / "config.yaml").read_text())
            if (resources.get("knowledgeNetworkId") not in (None, config["openbkn"]["kn_id"])
                    or catalog_id not in (None, config["vega"]["catalog_id"])):
                raise ValueError("local configuration differs from installation receipt")
            resources.setdefault("knowledgeNetworkId", config["openbkn"]["kn_id"])
            catalog_id = catalog_id or config["vega"]["catalog_id"]
            hook_started = True
        receipts = [resources["ownedExecution"]] if "ownedExecution" in resources else []
        if (shared / "owned-execution.json").exists():
            receipts.append(json.loads((shared / "owned-execution.json").read_text()))
            hook_started = True
        if hook_started and (not resources.get("knowledgeNetworkId") or not receipts):
            raise ValueError("missing hook receipt")
        owned = {"toolboxes": [], "skills": []}
        for receipt in receipts:
            for kind in owned:
                ids = receipt[kind]
                if not isinstance(ids, list) or any(not isinstance(id_, str) or not id_ for id_ in ids):
                    raise ValueError("invalid hook receipt")
                owned[kind] = list(dict.fromkeys([*owned[kind], *ids]))
        resources["ownedExecution"] = owned
        resources.setdefault("knowledgeNetworkId", None)
    except (ValueError, KeyError, TypeError, OSError, yaml.YAMLError):
        raise ApiError(409, "ownership_receipt_missing", "The failed installation resource receipt is incomplete; nothing will be deleted.") from None
    return resources, catalog_id


def prepare_uninstall(state_dir, sample, installation_id, role, confirmation=None):
    if role != "admin":
        raise ApiError(403, "forbidden", "An administrator must uninstall the sample.")
    record = _read_state(state_dir, sample) or {}
    # Samples are registered through the catalog at runtime.  The installation
    # record and its ownership receipt are the authority; do not maintain a
    # second static allowlist here.
    if not SAMPLE_NAME_RE.fullmatch(sample) or record.get("sample") != sample or record.get("id") != installation_id:
        raise ApiError(404, "uninstall_failed", "Sample installation not found.")
    if record.get("status") not in {"installed", "failed", "uninstall_failed"}:
        raise ApiError(409, "already_installing", "Only an installed sample, a failed installation or a failed uninstall can be cleaned up.")
    historical = None
    if confirmation is not None:
        candidate = shared_database.historical_cleanup(record)
        if not candidate or candidate[0]["confirmation"] != confirmation:
            raise ApiError(409, "database_conflict", "Historical database changed. Refresh and confirm again.")
        historical = candidate[1]
    failed_resources = _failed_resources(state_dir, sample, record) if record["status"] == "failed" else None
    resources = record.get("resources") or {}
    receipt = resources.get("ownedExecution")
    if failed_resources is None and (not isinstance(receipt, dict) or any(not isinstance(receipt.get(k), list) for k in ("toolboxes", "skills"))):
        raise ApiError(409, "ownership_receipt_missing", "This installation has no execution resource ownership receipt; automatic uninstall is unavailable.")
    record_terminal_installation(state_dir, record)
    if failed_resources is not None:
        record["resources"], record["catalogId"] = failed_resources
    record.update(status="uninstalling", operation="uninstall", stages={})
    record.pop("error", None)
    write_json(state_dir / f"{sample}.json", record)
    return historical


def execute_uninstall(state_dir, sample, api, kubectl, historical=None):
    record = _read_state(state_dir, sample)
    destination = state_dir / f"{sample}.json"
    deadline = time.monotonic() + 300
    original_api, original_kubectl = api, kubectl
    def remaining():
        if time.monotonic() >= deadline:
            raise ApiError(500, "uninstall_failed", "Uninstall timed out; continue cleanup to resume from the recorded resources.")
    def api(*args, **kwargs):
        remaining()
        return original_api(*args, **kwargs)
    def kubectl(*args, **kwargs):
        remaining()
        return original_kubectl(*args, **kwargs)
    def checkpoint(stage, state):
        previous = {**record, "stages": dict(record["stages"])}
        record["stages"][stage] = state
        changes = diagnostics.stage_changes(previous, record)
        write_json(destination, record)
        diagnostics.transitions(previous, record, changes=changes)
    try:
        checkpoint("preflight", "running")
        resources = record["resources"]
        network_id = resources["knowledgeNetworkId"]
        network_path = _path("/api/bkn-backend/v1/knowledge-networks/", network_id) if network_id else None
        if not record.get("catalogId"):
            name = catalog_name(sample)
            found = api("GET", "/api/vega-backend/v1/catalogs?name=" + quote(name, safe="") + "&limit=-1")
            if not isinstance(found, dict) or not isinstance(found.get("entries"), list) or any(not isinstance(item, dict) for item in found["entries"]):
                raise ApiError(500, "uninstall_failed", "Cannot check the failed installation catalog.")
            matches = [item for item in found["entries"] if item.get("name") == name]
            if len(matches) > 1:
                raise ApiError(409, "ownership_conflict", "The sample catalog is ambiguous; nothing will be deleted.")
            if matches:
                record["catalogId"] = matches[0].get("id")
                _path("/api/vega-backend/v1/catalogs/", record["catalogId"])
                write_json(destination, record)
        catalog_path = _path("/api/vega-backend/v1/catalogs/", record["catalogId"]) if record.get("catalogId") else None
        required = set(ownership_tags(sample, record["version"]))
        # Validate every resource before the first deletion. Missing IDs are already removed.
        for path in (network_path, catalog_path):
            if path is None:
                continue
            value = _single(api("GET", path))
            if value is not None and not required.issubset(set(value.get("tags") or [])):
                if path == network_path and resources.get("knowledgeNetworkPlanned") is True:
                    # A failed hook's intended target is not a receipt of ownership.
                    # Leave an unrelated existing network untouched and clean only owned resources.
                    network_path = None
                    continue
                raise ApiError(409, "ownership_conflict", "A resource no longer belongs to this sample; nothing will be deleted.")
        dataset_paths = _catalog_datasets(api, record["catalogId"]) if catalog_path else []
        # Workshop apps the installation created on the sample's knowledge network; they are removed
        # before the network they are built on.
        apps = record.get("workshopApps") or []
        if not isinstance(apps, list) or any(not isinstance(app, dict) or not isinstance(app.get("id"), str) or not app["id"]
                                             for app in apps):
            raise ApiError(409, "ownership_receipt_missing", "The Workshop app receipt is invalid; nothing will be deleted.")
        app_paths = [_path("/api/workshop/v1/apps/", app["id"]) for app in apps]
        execution_paths = [_path("/api/agent-operator-integration/v1/skills/", id_)
                            for id_ in resources["ownedExecution"]["skills"]]
        execution_paths += [_path("/api/agent-operator-integration/v1/tool-box/", id_)
                            for id_ in resources["ownedExecution"]["toolboxes"]]
        name = _workload_name(sample)
        database_resources = []
        if record.get("databaseRuntime"):
            if historical:
                shared_database.validate_owner(historical, historical=True)
            else:
                shared_database.validate_owner(record)
        else:
            for kind, resource in (("statefulset", name), ("service", name), ("secret", name), ("pvc", f"data-{name}-0")):
                result = kubectl(["get", kind, resource, "-n", NAMESPACE, "--ignore-not-found", "-o", "json"])
                if result.returncode:
                    raise database_read_error(result, kind)
                if not (result.stdout or "").strip():
                    continue
                value = json.loads(result.stdout)
                annotations = value.get("metadata", {}).get("annotations", {})
                expected = {"openbkn.ai/sample-id": sample, "openbkn.ai/sample-version": record["version"],
                            "openbkn.ai/sample-data-image": record.get("dataImageRef")}
                if not expected["openbkn.ai/sample-data-image"] or any(annotations.get(k) != v for k, v in expected.items()):
                    raise ApiError(409, "ownership_conflict", "Sample database ownership is missing or differs; nothing will be deleted.")
                database_resources.append((kind, resource, value["metadata"]["uid"]))
        # The standard network DELETE atomically removes its versioned metrics.
        # Published metric versions are immutable and cannot be deleted through
        # the draft API. Ownership is checked above before deleting this scope.
        checkpoint("preflight", "succeeded")
        if record.get("managedServices"):
            from installer.product_service import ProductService
            ProductService(kubectl, record["managedServices"]["namespace"], state_dir).stop(record)
        for stage, paths in (("knowledge", [*app_paths, *([network_path] if network_path else [])]), ("capabilities", execution_paths), ("discover", [*dataset_paths, catalog_path] if catalog_path else [])):
            checkpoint(stage, "running")
            for path in paths:
                resource = _single(api("GET", path))
                if resource is None:
                    diagnostics.emit("skipped", stage=stage, step="remove-resource", reason="resource already absent")
                    continue
                if path == network_path and not required.issubset(set(resource.get("tags") or [])):
                    raise ApiError(409, "ownership_conflict", "The knowledge network no longer belongs to this sample; cleanup stopped.")
                if stage == "capabilities":
                    if resource.get("status") == "published":
                        method = "PUT" if "/skills/" in path else "POST"
                        api(method, path + "/status", {"status": "offline"})
                if path == network_path:
                    _delete_network(api, path, required, deadline)
                else:
                    api("DELETE", path)
                for attempt in range(10):
                    if _single(api("GET", path)) is None:
                        break
                    time.sleep(1)
                else:
                    raise ApiError(500, "uninstall_failed", "Resource deletion has not completed; continue the uninstall.")
            checkpoint(stage, "succeeded")
        checkpoint("database", "running")
        if record.get("databaseRuntime"):
            remaining()
            if historical:
                shared_database.remove(historical, historical=True)
            else:
                shared_database.remove(record)
        for kind, resource, uid in database_resources:
            # UID preconditions prevent deleting a replacement with the same name.
            group = "/apis/apps/v1" if kind == "statefulset" else "/api/v1"
            plural = {"statefulset": "statefulsets", "service": "services", "secret": "secrets", "pvc": "persistentvolumeclaims"}[kind]
            result = kubectl(["delete", "--raw", f"{group}/namespaces/{NAMESPACE}/{plural}/{resource}", "-f", "-"],
                             json.dumps({"apiVersion": "v1", "kind": "DeleteOptions", "preconditions": {"uid": uid}}))
            if result.returncode:
                raise ApiError(500, "uninstall_failed", "Sample database deletion failed; retry the uninstall.")
        checkpoint("database", "succeeded")
        checkpoint("verify", "running")
        for kind, resource, _uid in database_resources:
            for attempt in range(30):
                result = kubectl(["get", kind, resource, "-n", NAMESPACE, "--ignore-not-found", "-o", "name"])
                if result.returncode:
                    raise ApiError(500, "uninstall_failed", "Cannot verify database cleanup.")
                if not (result.stdout or "").strip():
                    break
                time.sleep(2)
            else:
                raise ApiError(500, "uninstall_failed", "Database cleanup is still pending; retry the uninstall.")
        checkpoint("verify", "succeeded")
        record.update(status="uninstalled", finishedAt=timestamp())
        record.pop("error", None)
        record.pop("workshopApps", None)
        record.pop("managedServices", None)
        for filename in ("owned-execution.json", "config.yaml", "database-credentials.json"):
            (state_dir / sample / filename).unlink(missing_ok=True)
    except Exception as error:
        active_stage = next((name for name, state in record["stages"].items() if state == "running"), "uninstall")
        diagnostics.record_failure(error, stage=active_stage, step="uninstall")
        record.update(status="uninstall_failed", finishedAt=timestamp(),
                      error={"code": getattr(error, "code", "uninstall_failed"),
                             "message": diagnostics.redact(getattr(error, "message", "Uninstall failed; retry the uninstall."))})
        if isinstance(error, ApiError) and hasattr(error, "upstream"):
            record["error"]["upstream"] = error.upstream
        previous = {**record, "stages": dict(record["stages"])}
        for stage, value in record["stages"].items():
            if value == "running":
                record["error"]["stage"] = stage
                record["stages"][stage] = "failed"
        changes = diagnostics.stage_changes(previous, record)
        write_json(destination, record)
        diagnostics.transitions(previous, record, changes=changes)
    write_json(destination, record)
    record_terminal_installation(state_dir, record)
