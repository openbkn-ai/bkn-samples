#!/usr/bin/env python3
"""Create and publish the sample's object metrics on its knowledge network.

The definitions are in ``kn/object_metrics/``, one file per metric. Their ``id`` is the sample's own
name for the metric: the platform gives every new metric a new ID, so a metric is matched by its
``code`` (unique in a network) and the IDs a derived or composite metric names are rewritten to the
ones this installation created. Metrics are created in dependency order and each is published
before a metric that uses it. Re-running is idempotent: a metric whose code exists is reused, and
published if it is still a draft. Apps that show these metrics are resolved by code the same way.

Object metrics are part of the professional edition and above. Below it every metric route answers
404, and the sample is installed without its metrics; the Workshop apps that show them need the
enterprise edition, which has them.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

import yaml

try:
    from installer.sample_logging import run as run_sample_command
except ImportError:
    run_sample_command = subprocess.run

SAMPLE_DIR = Path(__file__).resolve().parents[1]
METRICS_DIR = SAMPLE_DIR / "kn" / "object_metrics"
BKN = "/api/bkn-backend/v1"
PAGE = 500
CAPABILITIES = f"{BKN}/object-metrics/capabilities"


def unavailable(error: Exception) -> bool:
    """Whether a failed capabilities call is the platform having no object metrics: their routes answer 404.

    The capabilities route names no network, so a 404 there can only mean the routes are absent, however
    the gateway or the CLI words it ("404 page not found", "HTTP 404", a JSON error body)."""
    return re.search(r"(?<!\d)404(?!\d)", str(error)) is not None


def run_cmd(args: list[str]) -> str:
    proc = run_sample_command(args, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"openbkn failed ({proc.returncode}): {(proc.stderr or proc.stdout or '').strip()}")
    return proc.stdout


def definitions(folder: Path = METRICS_DIR) -> list[dict[str, Any]]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]


def references(node: Any) -> list[str]:
    """The metric IDs a definition names (a derived metric's base, a composite's dependencies)."""
    found = []
    if isinstance(node, dict):
        if isinstance(node.get("metric_id"), str):
            found.append(node["metric_id"])
        for value in node.values():
            found += references(value)
    elif isinstance(node, list):
        for value in node:
            found += references(value)
    return found


def ordered(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The definitions with every metric after the ones it uses."""
    by_id = {item["id"]: item for item in items}
    done: list[dict[str, Any]] = []
    seen: set[str] = set()

    def visit(item: dict[str, Any], path: tuple[str, ...]) -> None:
        if item["id"] in seen:
            return
        if item["id"] in path:
            raise ValueError(f"metric {item['code']} depends on itself")
        for ref in references(item["specification"]):
            if ref not in by_id:
                raise ValueError(f"metric {item['code']} uses {ref}, which the sample does not define")
            visit(by_id[ref], (*path, item["id"]))
        seen.add(item["id"])
        done.append(item)

    for item in items:
        visit(item, ())
    return done


def _rewrite(node: Any, ids: dict[str, str]) -> Any:
    if isinstance(node, dict):
        return {key: (ids[value] if key == "metric_id" and value in ids else _rewrite(value, ids))
                for key, value in node.items()}
    if isinstance(node, list):
        return [_rewrite(value, ids) for value in node]
    return node


def run(config: dict, *, cmd: Callable[[list[str]], str] = run_cmd, folder: Path = METRICS_DIR) -> dict[str, Any]:
    kn_id = config["openbkn"]["kn_id"]
    base = f"{BKN}/knowledge-networks/{quote(kn_id, safe='')}/object-metrics"

    def call(path: str, method: str = "GET", body: Any = None) -> Any:
        args = ["openbkn", "--json", "call", path, "-X", method]
        if body is not None:
            args += ["-d", json.dumps(body, ensure_ascii=False)]
        output = cmd(args).strip()
        return json.loads(output) if output else {}

    try:
        call(CAPABILITIES)
    except RuntimeError as error:
        if unavailable(error):
            return {"metrics": 0, "created": [], "published": [], "skipped": "the platform has no object metrics"}
        raise
    existing: dict[str, dict[str, Any]] = {}
    offset = 0
    while True:
        page = call(f"{base}?limit={PAGE}&offset={offset}")
        entries = page.get("entries") or [] if isinstance(page, dict) else []
        for record in entries:
            definition = record.get("definition") or {}
            if definition.get("code"):
                existing[definition["code"]] = definition
        if len(entries) < PAGE:
            break
        offset += PAGE

    ids: dict[str, str] = {}
    created, published = [], []
    for item in ordered(definitions(folder)):
        found = existing.get(item["code"])
        if found is None:
            body = _rewrite(copy.deepcopy(item), ids)
            record = call(base, "POST", body)
            found = record.get("definition") or record
            created.append(item["code"])
        if (found.get("lifecycle") or {}).get("status") != "published":
            metric = f"{base}/{quote(found['id'], safe='')}"
            version = int(found.get("version") or 1)
            if (found.get("lifecycle") or {}).get("status") != "validated":
                call(f"{metric}/validate?version={version}", "POST")
            call(f"{metric}/publish?version={version}", "POST")
            published.append(item["code"])
        ids[item["id"]] = found["id"]
    return {"metrics": len(ids), "created": created, "published": published}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args(argv)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    print(json.dumps(run(config), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
