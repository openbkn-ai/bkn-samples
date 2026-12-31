#!/usr/bin/env python3
"""Smoke-check the supply-chain platform hook. Does not call kubectl."""

from __future__ import annotations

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

DATA_CHECKS = ("tables-discovered", "object-query", "cross-table-query")
BOX_NAME = "供应链原生计算函数"
SAMPLE_DIR = Path(__file__).resolve().parents[1]


def _entries(payload: dict, *keys: str) -> list:
    for key in keys:
        inner = payload.get(key)
        if isinstance(inner, list):
            return inner
    return []


def capability_ready(run_cli) -> bool:
    """Calculation and schedule-rule tools are mounted on the network; the kit-schedule tool backs the three plan
    actions, and the date change and alert tools the five actions on orders and stock."""
    sys.path.insert(0, str(SAMPLE_DIR / "tools"))
    from function_catalog import (ACTION_TOOLS, DATE_ACTIONS, FUNCTION_CATALOG, KIT_PLAN_ACTIONS, KIT_SCHEDULE,
                                  PURCHASE_TRANSIT_QUERY, SCHEDULE_RULES)

    calculations = {spec["name"] for spec in [*FUNCTION_CATALOG.values(), *SCHEDULE_RULES.values(), PURCHASE_TRANSIT_QUERY]}
    if not calculations:
        return False
    listing = run_cli(["toolbox", "list", "--keyword", BOX_NAME, "--limit", "100"])
    box = next((item for item in _entries(listing, "data", "entries") if item.get("box_name") == BOX_NAME), None)
    if not box or not box.get("box_id"):
        return False
    tools = run_cli(["tool", "list", "--toolbox", box["box_id"], "--all"])
    enabled = {item.get("name"): item.get("tool_id")
               for item in _entries(tools, "tools", "data", "entries")
               if item.get("status") == "enabled" and item.get("tool_id")}
    action_tools = {operation: spec["name"] for operation, spec in ACTION_TOOLS.items()}
    if not calculations | {KIT_SCHEDULE["name"], *action_tools.values()} <= enabled.keys():
        return False
    # Calculations are mounted on the network. An entry derived from an action has an empty binding ID and
    # execute_tool does not accept it, so only real bindings count.
    bindings = run_cli(["bkn", "capability", "list", "supply_ontology_hand", "--limit", "100"])
    mounted = {item.get("capability_id") for item in _entries(bindings, "entries")
               if item.get("capability_type") == "function" and item.get("box_id") == box["box_id"] and item.get("id")}
    listing = run_cli(["bkn", "action-type", "list", "supply_ontology_hand"])
    bound = {item.get("id"): (item.get("action_source") or {}).get("tool_id") for item in _entries(listing, "entries")
             if (item.get("operation_config") or {}).get("type") == "object"
             and (item.get("action_source") or {}).get("box_id") == box["box_id"]}
    expected = {f"supply_ontology_hand_kitplan_{key}": enabled[KIT_SCHEDULE["name"]] for key in KIT_PLAN_ACTIONS}
    expected.update({f"supply_ontology_hand_{key}": enabled[action_tools[item[2]]] for key, item in DATE_ACTIONS.items()})
    return ({enabled[name] for name in calculations} <= mounted
            and all(bound.get(action) == tool for action, tool in expected.items()))


def metrics_ready(run_cli) -> bool:
    """Every object metric the sample defines is published on the network; a platform without object
    metrics (below the professional edition) has none to check."""
    sys.path.insert(0, str(SAMPLE_DIR / "tools"))
    from setup_metrics import CAPABILITIES, definitions, unavailable

    try:
        run_cli(["call", CAPABILITIES, "-X", "GET"])
    except RuntimeError as error:
        if unavailable(error):
            return True
        raise
    listing = run_cli(["call", "/api/bkn-backend/v1/knowledge-networks/supply_ontology_hand/object-metrics"
                       "?status=published&limit=500", "-X", "GET"])
    published = {(item.get("definition") or {}).get("code") for item in _entries(listing, "entries")
                 if ((item.get("definition") or {}).get("lifecycle") or {}).get("status") == "published"}
    expected = {item["code"] for item in definitions()}
    return bool(expected) and expected <= published

def skills_ready(run_cli) -> bool:
    sys.path.insert(0, str(SAMPLE_DIR / "tools"))
    from register_skills import local_skills

    expected = {name for name, _path in local_skills()}
    listing = run_cli(["skill", "list", "--all"])
    found = {}
    for item in _entries(listing, "data", "entries", "skills"):
        if item.get("status") not in (None, "published"):
            continue
        if item.get("name"):
            found[str(item["name"])] = item.get("skill_id") or item.get("id")
    if not expected <= found.keys() or not all(found[name] for name in expected):
        return False
    bindings = run_cli(["bkn", "capability", "list", "supply_ontology_hand", "--limit", "100"])
    mounted = {item.get("capability_id") for item in _entries(bindings, "entries")
               if item.get("capability_type") == "skill"}
    return {found[name] for name in expected} <= mounted


def build_checks(*, data_ok: bool, run_cli, components: dict) -> list[dict]:
    checks = [{"name": name, "ok": data_ok} for name in DATA_CHECKS]
    if components.get("functions"):
        checks.append({"name": "capability-callable", "ok": capability_ready(run_cli)})
    if components.get("skills"):
        checks.append({"name": "skill-discoverable", "ok": skills_ready(run_cli)})
    if components.get("metrics"):
        checks.append({"name": "metrics-published", "ok": metrics_ready(run_cli)})
    return checks


def _openbkn(args: list[str]) -> dict:
    from install_client import run_sample_command

    completed = run_sample_command(["openbkn", "--json", *args], check=False, capture_output=True, text=True)
    if completed.returncode:
        # The output says why, such as the 404 of a route the platform does not have.
        raise RuntimeError("openbkn command failed: " + (completed.stderr or completed.stdout or "").strip()[:200])
    payload = json.loads(completed.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("openbkn command failed")
    return payload


def main() -> int:
    raw = json.loads(Path(os.environ["BKN_SAMPLE_INPUT"]).read_text(encoding="utf-8"))
    if raw.get("sample") != "supply-chain":
        print("unexpected sample", file=sys.stderr)
        return 1
    config = os.environ.get("BKN_SAMPLE_CONFIG", "")
    if not config:
        print("missing BKN_SAMPLE_CONFIG", file=sys.stderr)
        return 1
    smoke = run_sample_command(
        [sys.executable, str(SAMPLE_DIR / "tools" / "smoke_test.py"), "--config", config],
        check=False,
    )
    document = yaml.safe_load((SAMPLE_DIR / "sample.yaml").read_text(encoding="utf-8"))
    components = {**document["spec"]["components"], **(raw.get("components") or {})}
    if raw.get("edition") == "community":
        # Functions, Skills and object metrics are Professional from 0.2.2; the sample is installed without them.
        components.update(functions=False, skills=False, metrics=False)
    checks = build_checks(
        data_ok=smoke.returncode == 0,
        run_cli=_openbkn,
        components=components,
    )
    if raw.get('edition') not in ('community', 'professional'):
        import scheduling
        scheduling.run(raw['catalog']['id'], verify=True)
    passed = all(item["ok"] for item in checks)
    body = {
        "ok": passed,
        "stage": "platform-verify",
        "resources": {
            "catalogId": raw["catalog"]["id"],
            "knowledgeNetworkId": raw["knowledgeNetwork"]["id"],
        },
        "checks": checks,
        "degrade": [],
        "message": "" if passed else "supply verification failed",
    }
    output = os.environ.get("BKN_SAMPLE_OUTPUT", "")
    if output:
        Path(output).write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(body, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
