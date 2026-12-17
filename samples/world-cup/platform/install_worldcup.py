#!/usr/bin/env python3
"""Run the existing world-cup platform steps from BKN_SAMPLE_INPUT. Does not call kubectl."""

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

SAMPLE_DIR = Path(__file__).resolve().parents[1]
KN_ID = "worldcup_vega_catalog_bkn"


def load_input() -> dict:
    path = os.environ.get("BKN_SAMPLE_INPUT", "")
    if not path:
        raise SystemExit("missing BKN_SAMPLE_INPUT")
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("sample") != "world-cup":
        raise SystemExit("platform/install.sh only installs world-cup")
    return payload


def embedding_enabled() -> bool:
    if os.environ.get("BKN_SAMPLE_EMBEDDING", "1") == "0":
        return False
    return bool(os.environ.get("EMBEDDING_MODEL_NAME", "").strip())


def degrade_notes() -> list[dict]:
    if embedding_enabled():
        return []
    return [
        {
            "code": "keyword-index",
            "message": "No embedding model is configured. Indexes use keyword search only.",
        }
    ]


def capability_summary(payload: dict) -> str:
    """Hash the Skills this sample publishes."""
    components = payload.get("components") or {}
    digest = hashlib.sha256()
    if components.get("skills"):
        for skill in sorted((SAMPLE_DIR / "skills").glob("*/SKILL.md")):
            digest.update(skill.parent.name.encode() + b"\0")
            digest.update(skill.read_bytes())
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
        "degrade": degrade_notes(),
        "code": code,
        "message": message,
    }
    Path(path).write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def command_env(payload: dict) -> dict:
    database = payload["database"]
    env = os.environ.copy()
    env.update(
        {
            "DB_HOST": str(database["host"]),
            "DB_PORT": str(database["port"]),
            "DB_NAME": str(database["name"]),
            "DB_USER": str(database["user"]),
            "DB_PASS": str(database["password"]),
            "VEGA_CATALOG_ID": str(payload["catalog"]["id"]),
            "VEGA_CATALOG_NAME": str(payload["catalog"]["name"]),
            "VEGA_SKIP_CREATE": "1",
            "SKIP_DOWNLOAD": "1",
            "SKIP_IMPORT": "1",
        }
    )
    if not embedding_enabled():
        env["EMBEDDING_MODEL_NAME"] = ""
    return env


def _ownership_tags(payload: dict) -> set[str]:
    version = str(payload.get("version") or "").replace(".", "-")
    return {"bkn-samples", f"bkn-sample-{payload['sample']}", f"bkn-samples-version-{version}"}


def _unclaimed_network(payload: dict) -> bool:
    """True when this sample's knowledge network exists but this installer did not create it."""
    result = run_sample_command(
        ["openbkn", "--json", "bkn", "get", KN_ID],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return False
    try:
        network = json.loads(result.stdout or "null")
    except json.JSONDecodeError:
        return False
    if not isinstance(network, dict) or network.get("id") != KN_ID:
        return False
    return not _ownership_tags(payload).issubset(set(network.get("tags") or []))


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
    if os.environ.get("BKN_SAMPLE_PRINT_ONLY") == "1":
        print(json.dumps(["./run.sh", "--from", "4"], ensure_ascii=False))
        write_output(payload, True)
        return 0
    if _unclaimed_network(payload):
        write_output(
            payload,
            False,
            "knowledge network already exists and is not managed by this installer",
            code="ownership_conflict",
        )
        return 1
    if os.environ.get("BKN_SAMPLE_RECEIPT"):
        receipt = Path(os.environ["BKN_SAMPLE_RECEIPT"])
        if not receipt.exists():
            receipt.write_text(json.dumps({"toolboxes": [], "skills": []}), encoding="utf-8")
    result = run_sample_command(["./run.sh", "--from", "4"], cwd=SAMPLE_DIR, env=command_env(payload), check=False)
    if result.returncode != 0:
        write_output(payload, False, "run.sh failed")
        return result.returncode
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from register_skills import run as register_skills

    if payload.get("edition") == "community" or (payload.get("components") or {}).get("skills") is False:
        # From 0.2.2 Skills are part of the Professional edition: the sample is installed without them.
        print("skipped: Skill registration needs the Professional edition", file=sys.stderr)
    else:
        register_skills(apply=True, kn_id=KN_ID)
    write_output(payload, True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
