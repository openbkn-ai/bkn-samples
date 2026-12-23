#!/usr/bin/env python3
"""Run the supply-chain platform hook from BKN_SAMPLE_INPUT. Does not call kubectl."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess

try:
    from installer.sample_logging import run as run_sample_command
except ImportError:
    # Older installers retain the original subprocess behavior.
    run_sample_command = subprocess.run
import sys
from pathlib import Path

import yaml

SAMPLE_DIR = Path(__file__).resolve().parents[1]
TOOLS = SAMPLE_DIR / "tools"
KN_ID = "supply_ontology_hand"


def load_input() -> dict:
    path = os.environ.get("BKN_SAMPLE_INPUT", "")
    if not path:
        raise SystemExit("missing BKN_SAMPLE_INPUT")
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("sample") != "supply-chain":
        raise SystemExit("platform/install.sh only installs supply-chain")
    return payload


def build_config(payload: dict) -> dict:
    database = payload["database"]
    return {
        "openbkn": {"kn_id": KN_ID, "kn_name": payload["knowledgeNetwork"]["displayName"]},
        "database": {
            "engine": "mysql",
            "host": database["host"],
            "port": int(database["port"]),
            "database": database["name"],
            "user": database["user"],
            "password": database["password"],
        },
        "vega": {
            "catalog_id": payload["catalog"]["id"],
            "catalog_name": payload["catalog"]["name"],
            "catalog_host": database["host"],
            "connector_type": "mysql",
        },
    }


def ownership_tags(payload: dict) -> list[str]:
    version = str(payload.get("version") or "")
    return [
        "bkn-samples",
        f"bkn-sample-{payload['sample']}",
        "bkn-samples-version-" + version.replace(".", "-"),
    ]


# Steps that need the Professional edition: from 0.2.2 Execution Factory (functions, actions), object metrics
# and Skills are not part of the Community edition.
PROFESSIONAL_STEPS = {
    "setup_metrics.py": "metrics",
    "register_native_function_toolbox.py": "functions",
    "register_skills.py": "skills",
}


def commands(config_path: Path, edition: str | None = None, components: dict | None = None) -> list[list[str]]:
    python = sys.executable
    steps = [
        [python, str(TOOLS / "import_kn.py")],
        [python, str(TOOLS / "setup_catalog.py"), "--config", str(config_path)],
        [python, str(TOOLS / "bind_kn_resources.py"), "--config", str(config_path)],
        [python, str(TOOLS / "setup_kit_plan_dataset.py"), "--config", str(config_path)],
        [python, str(TOOLS / "setup_metrics.py"), "--config", str(config_path)],
        [python, str(TOOLS / "register_native_function_toolbox.py"), "--apply", "--kn-id", KN_ID],
        [python, str(TOOLS / "register_skills.py"), "--apply", "--kn-id", KN_ID],
    ]
    enabled = components or {}
    skipped = [Path(step[1]).name for step in steps
               if Path(step[1]).name in PROFESSIONAL_STEPS
               and (edition == "community" or enabled.get(PROFESSIONAL_STEPS[Path(step[1]).name]) is False)]
    if skipped:
        reason = "requires the Professional edition" if edition == "community" else "components disabled"
        print(f"skipped ({reason}): " + ", ".join(skipped), file=sys.stderr)
    return [step for step in steps if Path(step[1]).name not in skipped]


def capability_summary(payload: dict) -> str:
    """Hash the function and skill files this sample publishes."""
    components = payload.get("components") or {}
    digest = hashlib.sha256()
    if components.get("functions"):
        for name in ("function_catalog.py", "native_function_bundle.py", "kit_schedule.py", "schedule_rules.py",
                     "date_change.py"):
            path = TOOLS / name
            digest.update(name.encode())
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    if components.get("skills"):
        for path in sorted(item for item in (SAMPLE_DIR / "skills").rglob("*") if item.is_file()):
            digest.update(path.relative_to(SAMPLE_DIR).as_posix().encode())
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def write_output(payload: dict, ok: bool, message: str = "", code: str = "") -> None:
    path = os.environ.get("BKN_SAMPLE_OUTPUT", "")
    if not path:
        return
    body = {
        "ok": ok,
        "stage": "platform-install",
        "resources": {
            "catalogId": payload["catalog"]["id"],
            "knowledgeNetworkId": KN_ID,
            "capabilitySummary": capability_summary(payload),
            **({"ownedExecution": json.loads(Path(os.environ["BKN_SAMPLE_RECEIPT"]).read_text())}
               if os.environ.get("BKN_SAMPLE_RECEIPT") and Path(os.environ["BKN_SAMPLE_RECEIPT"]).exists() else {}),
        },
        "checks": [],
        "degrade": [],
        "code": code,
        "message": message,
    }
    Path(path).write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    payload = load_input()
    recorded = payload.get("capabilitySummary")
    if recorded and recorded != capability_summary(payload):
        write_output(
            payload,
            False,
            "published capabilities do not match the installation record",
            code="ownership_conflict",
        )
        return 1
    config = build_config(payload)
    config_path = Path(os.environ.get("BKN_SAMPLE_CONFIG", "")) if os.environ.get("BKN_SAMPLE_CONFIG") else None
    if config_path is None:
        config_path = SAMPLE_DIR / "platform" / ".config.yaml"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    os.environ.setdefault("BKN_SAMPLE_RECEIPT", str(config_path.parent / "owned-execution.json"))
    receipt = Path(os.environ["BKN_SAMPLE_RECEIPT"])
    if not receipt.exists():
        receipt.write_text(json.dumps({"toolboxes": [], "skills": []}), encoding="utf-8")
    os.environ["BKN_SAMPLE_OWNERSHIP_TAGS"] = ",".join(ownership_tags(payload))
    if os.environ.get("BKN_SAMPLE_PRINT_ONLY") == "1":
        print(json.dumps(commands(config_path, payload.get("edition"), payload.get("components")), ensure_ascii=False))
        write_output(payload, True)
        return 0
    for argv in commands(config_path, payload.get("edition"), payload.get("components")):
        result = run_sample_command(argv, check=False)
        if result.returncode == 2 and Path(argv[1]).name == "import_kn.py":
            write_output(
                payload,
                False,
                "knowledge network already exists and is not managed by this installer",
                code="ownership_conflict",
            )
            return 1
        if result.returncode != 0:
            write_output(payload, False, f"{Path(argv[1]).name} failed")
            return result.returncode
    if payload.get('edition') not in ('community', 'professional'):
        import scheduling
        scheduling.run(payload['catalog']['id'], verify=False)
    write_output(payload, True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
