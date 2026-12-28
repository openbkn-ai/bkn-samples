"""In-cluster install runtime. The database password stays out of returned errors."""

from __future__ import annotations

import base64
from contextlib import ExitStack
import json
import os
import subprocess
import tempfile
import signal
import sys

from installer.hook_process import run_hook
from installer import diagnostics
from installer.process_output import collect, OutputLimitExceeded

from installer import experience_set, shared_database, workshop_apps as apps_module
from pathlib import Path

from installer.control_plane import ControlError, create_installation, retry_installation
from installer.deploy_database import NAMESPACE, DeployError, _sample, configured_image_ref, deploy_database
from installer.state_store import write_json
from installer.studio_api import ApiError, _installation_id, _read_state, _write_failed, installation_view


def database_config(deployed: dict, kubectl) -> dict:
    result = kubectl(
        [
            "get",
            "secret",
            deployed["service"],
            "-n",
            deployed.get("namespace", NAMESPACE),
            "-o",
            "jsonpath={.data.mariadb-password}",
        ]
    )
    if result.returncode != 0 or not (result.stdout or "").strip():
        raise DeployError("database_not_ready", "the sample database secret is missing")
    return {
        "name": deployed["database"],
        "host": deployed["host"],
        "port": deployed["port"],
        "user": deployed["user"],
        "password": base64.b64decode(result.stdout).decode("utf-8"),
    }


def sample_contract(root: Path, sample: str) -> tuple[int, dict, dict]:
    _sample_dir, document = _sample(root, sample)
    spec = document["spec"]
    return int(spec["database"]["expectedTables"]), spec["knowledgeNetwork"], spec["components"]


def caller_env(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        return {}
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        return {}
    # Preserve the executor environment (especially PATH) when passing the
    # bearer token to hooks and the CLI.  Replacing it outright makes
    # subprocess hooks unable to resolve `openbkn` on local/offline installs.
    return {**os.environ, "BKN_TOKEN": token}


def _command_failure(completed) -> str:
    detail = diagnostics.command_failure(completed).replace("\n", " ")
    if len(detail) > 400:
        detail = detail[:400]
    if not detail:
        return "openbkn command failed"
    return f"openbkn command failed: {detail}"


command_details = diagnostics.command_details


def openbkn_json(args: list[str], run, env: dict | None = None) -> dict:
    # Only the command path is a label. Never log full argv (JSON bodies and
    # connector configuration can contain credentials or business data).
    values = [(env or {}).get("BKN_TOKEN")]
    if "--connector-config" in args:
        index = args.index("--connector-config") + 1
        if index < len(args):
            try:
                values.extend(diagnostics.sensitive_values(json.loads(args[index])))
            except (ValueError, TypeError):
                pass
    with diagnostics.secrets(values), diagnostics.step("cli", **command_details(args)):
        completed = run(["openbkn", "--json", *args], env)
        if completed.returncode != 0:
            raise ControlError("install_failed", _command_failure(completed))
        payload = json.loads(completed.stdout or "{}")
        if payload is None:
            return {}
        if not isinstance(payload, (dict, list)):
            raise ControlError("install_failed", "openbkn command failed")
        return payload


def run_platform_hook(root: Path, stage: str, payload: dict, run, env: dict | None = None, state_dir: Path | None = None) -> dict:
    sample_dir, document = _sample(root, payload["sample"])
    hook_name = "platformInstall" if stage == "platform-install" else "platformVerify"
    script = sample_dir / document["spec"]["hooks"][hook_name]
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        output = directory / "output.json"
        hook_env = dict(env or {})
        hook_env["BKN_SAMPLE_INPUT"] = "/dev/stdin"
        hook_env["BKN_SAMPLE_OUTPUT"] = str(output)
        hook_env["BKN_SAMPLE_PHASE"] = stage
        if state_dir is not None:
            shared = state_dir / payload["sample"]
            shared.mkdir(parents=True, exist_ok=True, mode=0o700)
            shared.chmod(0o700)
            hook_env["BKN_SAMPLE_CONFIG"] = str(shared / "config.yaml")
            hook_env["BKN_SAMPLE_RECEIPT"] = str(shared / "owned-execution.json")
        with diagnostics.context(stage=stage), diagnostics.secrets([
                (env or {}).get("BKN_TOKEN"), (payload.get("database") or {}).get("password")]), \
                diagnostics.step("hook", hook=script.name) as outcome:
            completed = run_hook(sample_dir, script, run, hook_env, input_data=json.dumps(payload))
            outcome.update(ok=False, returncode=completed.returncode)
            diagnostics.emit("process.exited", returncode=completed.returncode)
            if completed.returncode:
                diagnostics.emit("failed", level="error", reason=completed.stderr or "platform hook failed")
            if output.is_file():
                try:
                    result = json.loads(output.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    result = None
                if isinstance(result, dict) and (completed.returncode == 0 or result.get("ok") is False or result.get("code")):
                    # Older sample hooks report only the failed script name. Keep
                    # the subprocess cause in the installation record as well.
                    if completed.returncode and completed.stderr:
                        detail = diagnostics.command_failure(completed)
                        message = result.get("message") or "platform hook failed"
                        if detail and detail not in message:
                            result["message"] = f"{message}: {detail}"
                    if isinstance(result.get("message"), str):
                        result["message"] = diagnostics.redact(result["message"])
                    outcome["ok"] = completed.returncode == 0 and result.get("ok") is True
                    if not outcome["ok"]:
                        outcome["reason"] = result.get("message") or "platform hook failed"
                    return result
            detail = diagnostics.command_failure(completed) if completed.returncode else ""
            return {"ok": False, "message": "platform hook failed" + (f": {detail}" if detail else "")}


def _record_database_image(state_dir, sample, version, deployed):
    image = deployed.get("image")
    if not image:
        return
    current = _read_state(state_dir, sample)
    if not current:
        from installer.studio_api import _write_installing
        _write_installing(state_dir, sample, version, data_image_ref=image)
        return
    if current.get("dataImageRef") and current["dataImageRef"] != image:
        raise ApiError(409, "version_changed", "database image differs from the installation receipt")
    current["dataImageRef"] = image
    write_json(state_dir / f"{sample}.json", current)


# Object metrics are part of the Professional edition and above; below it this route answers 404.
OBJECT_METRICS_CAPABILITIES = "/api/bkn-backend/v1/object-metrics/capabilities"


def platform_edition(authorization: str | None) -> str | None:
    """Detect data-only, professional and Workshop capabilities independently.

    Only a missing route is a negative response. Never turn authorization or
    connectivity errors into a successful installation of a reduced edition.
    """
    if not authorization:
        return None
    from installer.uninstall import platform_client
    try:
        api = platform_client(authorization)
        if api("GET", OBJECT_METRICS_CAPABILITIES) is None:
            return "community"
        return "enterprise" if apps_module.available(api) else "professional"
    except Exception as error:  # an unreachable or failing probe must not change what the install does
        diagnostics.emit("progress", stage="capabilities", step="edition",
                         reason=f"the edition could not be told ({type(error).__name__}); installing as declared")
        return None


def workshop_app_step(root: Path, sample: str, knowledge_network: dict, authorization: str | None):
    """The install step for the Workshop apps the sample brings, or None when it brings none."""
    sample_dir, _document = _sample(root, sample)
    if not apps_module.files(sample_dir):
        return None
    network = {"id": knowledge_network["id"], "name": knowledge_network.get("displayName") or knowledge_network["id"]}

    def step(recorded, remember, resources):
        from installer.uninstall import platform_client
        try:
            if not authorization:
                raise apps_module.AppError("workshop_unavailable", "Creating the sample's Workshop apps needs the caller's sign-in.")
            api = platform_client(authorization)
            if not apps_module.available(api):
                diagnostics.emit("skipped", stage="verify", step="workshop-apps",
                                 reason="the platform has no Workshop; the sample is installed without its apps")
                remember([])
                return
            specs = apps_module.specs(sample_dir, network["id"])
            toolboxes = ((resources.get("ownedExecution") or {}).get("toolboxes") or []) if isinstance(resources, dict) else []
            apps_module.install(api, specs, network, recorded, remember, toolboxes, apps_module.packages(sample_dir),
                                apps_module.metric_codes(sample_dir))
        except apps_module.AppError as error:
            raise ControlError(error.code, error.message) from None
        except ApiError as error:
            raise ControlError("workshop_unavailable", f"Workshop did not accept the sample's apps: {error.message}") from None
        except Exception as error:  # a timeout, a dropped connection or a reply that is not JSON
            raise ControlError("workshop_unavailable",
                               f"Workshop could not be reached to create the sample's apps: {type(error).__name__}") from None
    return step


def record_experience_set(root: Path, sample: str, state_dir: Path) -> None:
    """Keeps the installed version's experience set with its installation; packages are not kept."""
    current = _read_state(state_dir, sample)
    if not current or current.get("status") != "installed":
        return
    sample_dir, document = _sample(root, sample)
    relative = document["spec"]["studio"].get("experienceSet")
    if relative:
        current["experienceSet"] = experience_set.load(sample_dir / relative)
    else:
        current.pop("experienceSet", None)
    write_json(state_dir / f"{sample}.json", current)


def service_options(root, sample, provider, kubectl=None, state_dir=None):
    """Only an operator-provided service backend may process a service declaration."""
    directory, document = _sample(root, sample)
    services = document["spec"].get("services")
    if not services:
        return {}
    if provider is None and kubectl:
        from installer.product_service import configured_provider
        provider = configured_provider(kubectl, state_dir)
    if provider is None:
        raise DeployError("runtime_upgrade_required", "This sample requires a managed service provider.")
    step = provider.preflight(directory, document)
    if not callable(step):
        raise DeployError("service_not_ready", "The managed service provider is unavailable.")
    return {"service_step": step}


@diagnostics.operation_context
def install_sample(*, sample: str, actor_role: str, state_dir: Path, root: Path, version: str, deploy, kubectl, run, authorization: str | None = None, service_provider=None) -> dict:
    if actor_role != "admin":
        raise ApiError(403, "forbidden", "an administrator must install the sample")
    cli_env = caller_env(authorization)
    try:
        if not shared_database.configured():
            raise DeployError("runtime_upgrade_required", "The product sample database is not configured; upgrade the sample service Chart.")
        options = service_options(root, sample, service_provider, kubectl, state_dir)
        database = shared_database.prepare(root, sample, version, state_dir, run)
        expected_tables, knowledge_network, components = sample_contract(root, sample)
        edition = platform_edition(authorization)
        record = create_installation(
            **options,
            sample=sample,
            version=version,
            actor_role=actor_role,
            database=database,
            state_dir=state_dir,
            openbkn=lambda args: openbkn_json(args, run, cli_env),
            hook_runner=lambda stage, payload: run_platform_hook(root, stage, payload, run, cli_env, state_dir),
            expected_tables=expected_tables,
            knowledge_network=knowledge_network,
            components=components,
            workshop_apps=(workshop_app_step(root, sample, knowledge_network, authorization)
                           if edition not in ("community", "professional") else None),
            edition=edition,
        )
        record_experience_set(root, sample, state_dir)
    except DeployError as exc:
        _write_failed(state_dir, sample, version, exc.code, exc.message, stage="database")
        raise ApiError(500, exc.code, diagnostics.redact(exc.message)) from exc
    except ControlError as exc:
        status = 403 if exc.code == "forbidden" else 409 if exc.code in {"already_installed", "use_retry", "ownership_conflict"} else 500
        raise ApiError(status, exc.code, diagnostics.redact(exc.message)) from exc
    return installation_view(record, actor_role)


@diagnostics.operation_context
def retry_sample(*, sample: str, installation_id: str, actor_role: str, state_dir: Path, root: Path, version: str, deploy, kubectl, run, authorization: str | None = None, accepted: bool = False, data_image_ref: str | None = None, service_provider=None) -> dict:
    current = _read_state(state_dir, sample)
    if not current or _installation_id(current) != installation_id:
        raise ApiError(404, "install_failed", "installation not found")
    if actor_role != "admin":
        raise ApiError(403, "forbidden", "an administrator must install the sample")
    if current.get("version") != version:
        raise ApiError(409, "version_changed", "retry requires the original installed artifacts")
    if current.get("status") != ("installing" if accepted else "failed"):
        raise ApiError(409, "already_installed" if current.get("status") == "installed" else "already_installing",
                       "only a failed installation can be retried")
    cli_env = caller_env(authorization)
    try:
        if not shared_database.configured():
            raise DeployError("runtime_upgrade_required", "The product sample database is not configured; upgrade the sample service Chart.")
        options = service_options(root, sample, service_provider, kubectl, state_dir)
        database = shared_database.prepare(root, sample, version, state_dir, run)
        expected_tables, knowledge_network, components = sample_contract(root, sample)
        edition = platform_edition(authorization)
        record = retry_installation(
            **options,
            sample=sample,
            version=version,
            actor_role=actor_role,
            database=database,
            state_dir=state_dir,
            openbkn=lambda args: openbkn_json(args, run, cli_env),
            hook_runner=lambda stage, payload: run_platform_hook(root, stage, payload, run, cli_env, state_dir),
            expected_tables=expected_tables,
            knowledge_network=knowledge_network,
            components=components,
            accepted=accepted,
            workshop_apps=(workshop_app_step(root, sample, knowledge_network, authorization)
                           if edition not in ("community", "professional") else None),
            edition=edition,
        )
        record_experience_set(root, sample, state_dir)
    except (DeployError, ControlError) as exc:
        if isinstance(exc, DeployError):
            _write_failed(state_dir, sample, version, exc.code, exc.message, stage="database")
        code = getattr(exc, "code", "install_failed")
        status = 409 if code in {"already_installed", "use_retry", "ownership_conflict"} else 500
        raise ApiError(status, code, diagnostics.redact(exc.message)) from exc
    return installation_view(record, actor_role)


def kubectl_run(argv: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["kubectl", *argv], input=stdin, text=True, capture_output=True, check=False, timeout=30)


def process_run(argv: list[str], env: dict | None) -> subprocess.CompletedProcess:
    identity = (env or {}).get("_BKN_HOOK_UID")
    if identity is not None:
        if sys.platform != "linux" or os.geteuid() != 0:
            raise ControlError("hook_isolation_unavailable", "Sample hooks require the product's Linux installation runtime.")
        # Hook environments are an allowlist, never the parent service environment.
        merged = {key: value for key, value in env.items() if key not in {"_BKN_HOOK_UID", "_BKN_HOOK_INPUT"}}
        identity_options = {"user": int(identity), "group": int(identity), "extra_groups": [], "umask": 0o077}
    else:
        merged = os.environ.copy()
        if env:
            merged.update(env)
        identity_options = {}
    # Bound the whole hook process tree, including children spawned by shell scripts.
    input_data = (env or {}).get("_BKN_HOOK_INPUT")
    with ExitStack() as stack:
        source = None
        if input_data is not None:
            # An anonymous memory file avoids credential storage on disk. Assign
            # ownership before starting the child so /dev/stdin can be reopened
            # by existing hooks after the UID switch, without a timing race.
            descriptor = os.memfd_create("bkn-hook-input", os.MFD_CLOEXEC)
            source = stack.enter_context(os.fdopen(descriptor, "w+b"))
            source.write(input_data.encode("utf-8"))
            source.flush()
            source.seek(0)
            os.fchown(descriptor, int(identity), int(identity))
            os.fchmod(descriptor, 0o400)
        process = stack.enter_context(subprocess.Popen(
            argv, env=merged, stdin=source, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, start_new_session=True, **identity_options))
        with diagnostics.secrets([merged.get("BKN_TOKEN"), merged.get("MYSQL_PASSWORD")]), \
                diagnostics.step("process", executable=Path(argv[0]).name) as outcome:
            try:
                timeout = 1800 if (env or {}).get("BKN_SAMPLE_PHASE") == "platform-install" else 300
                stdout, stderr = collect(process, timeout=timeout,
                                         log_stdout=not (Path(argv[0]).name == "openbkn" and "--json" in argv))
            except BaseException as error:
                # Kill even when the leader exited but descendants still own pipes.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
                diagnostics.emit("process.terminated", returncode=process.returncode, signal="SIGKILL",
                                 reason="timeout" if isinstance(error, subprocess.TimeoutExpired) else type(error).__name__)
                if isinstance(error, subprocess.TimeoutExpired):
                    raise ControlError("operation_timeout", "Sample operation timed out; retry the operation.") from None
                if isinstance(error, OutputLimitExceeded):
                    raise ControlError("operation_output_limit", str(error)) from None
                raise
            diagnostics.emit("process.exited", returncode=process.returncode)
            outcome.update(ok=process.returncode == 0, returncode=process.returncode)
        return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def deploy(root: Path, sample: str, data_image_ref: str | None = None,
           sample_release_version: str | None = None) -> dict:
    return deploy_database(root, sample, kubectl_run, data_image_ref=data_image_ref,
                           require_ownership=True, sample_release_version=sample_release_version)
