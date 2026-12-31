"""Install and verify the AdventureWorks network.

The network files name their data sources by token (``aw_resource_<table>``). The receipt keeps the resource ID
each token stands for and the finished phases, so an interrupted installation continues.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import yaml

try:
    from installer.sample_logging import run as run_command
except ImportError:
    run_command = subprocess.run

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = "adventureworks-zh-cn"
KN = "adventureworks_zh_cn"
NETWORK = "/api/bkn-backend/v1/knowledge-networks/" + KN
VEGA = "/api/vega-backend/v1/resources"
TOKEN = "aw_resource_"
KINDS = ("object_types", "relation_types", "concept_groups")
# Work orders due in 2026 and the late ones among them, counted from the source data without the network.
BASELINE = (34146, 11394)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def persist(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def entries(value):
    if isinstance(value, list):
        return value
    for key in ("entries", "data", "resources"):
        if isinstance(value.get(key), list):
            return value[key]
    raise ValueError("expected a result list")


def cli(*args):
    result = run_command(["openbkn", "--json", *map(str, args)], capture_output=True, text=True, timeout=1200)
    if result.returncode:
        # Error output and arguments can contain credentials.
        raise RuntimeError("OpenBKN operation failed: " + " ".join(map(str, args[:2])))
    return json.loads(result.stdout or "{}")


def api(method, path, body=None):
    request = Request(os.environ["BKN_BASE_URL"].rstrip("/") + path, method=method,
                      data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
                      headers={"Authorization": "Bearer " + os.environ["BKN_TOKEN"], "Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=180) as response:
            raw = response.read()
        return json.loads(raw) if raw else {}
    except HTTPError as error:
        try:
            detail = json.loads(error.read(8192))
            code = detail.get("error_code") or detail.get("code") or ""
        except (ValueError, OSError):
            code = ""
        code = code if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{0,160}", code) else ""
        raise RuntimeError(f"platform API returned HTTP {error.code} {code} at {path.split('?')[0]}") from None


class State:
    def __init__(self):
        self.path = Path(os.environ["BKN_SAMPLE_RECEIPT"])
        self.owned = load(self.path) if self.path.exists() else {"toolboxes": [], "skills": []}
        self.value = self.owned.setdefault("deployment", {"sample": SAMPLE, "kn_id": KN, "map": {}, "phases": []})
        require(self.value["sample"] == SAMPLE and self.value["kn_id"] == KN, "receipt identity conflict")

    def save(self):
        persist(self.path, self.owned)

    def render(self, text):
        return re.sub(TOKEN + r"\w+", lambda found: self.value["map"][found[0]], text)

    def done(self, phase):
        return phase in self.value["phases"]

    def finish(self, phase):
        self.value["phases"].append(phase)
        self.save()


def names(kind):
    return {path.stem for path in (ROOT / "kn" / kind).glob("*.bkn")}


def object_types():
    """``{object type: (data source token, [property])}`` as the network files define them."""
    found = {}
    for path in sorted((ROOT / "kn/object_types").glob("*.bkn")):
        text = path.read_text(encoding="utf-8")
        rows = re.findall(r"^\| (\w+) \| [^|]* \| (\w+) \| [^|]* \| (\w+) \|$", text, re.M)
        found[path.stem] = (re.search(r"^\| resource \| (\S+) \|", text, re.M)[1],
                            [{"property": name, "type": kind, "field": field} for name, kind, field in rows])
    return found


def bind_tables(state, catalog):
    listed = entries(cli("vega", "resource", "list", "--catalog-id", catalog, "--category", "table", "--limit", "200"))
    for token in sorted({token for token, _ in object_types().values()}):
        table = token.removeprefix(TOKEN)
        found = [item for item in listed if item["name"].rsplit(".", 1)[-1] == table]
        require(len(found) == 1, "missing or ambiguous table resource: " + table)
        state.value["map"][token] = found[0]["id"]
    state.save()


def push_network(state, tags):
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / "kn"
        shutil.copytree(ROOT / "kn", folder)
        for path in folder.rglob("*.bkn"):
            path.write_text(state.render(path.read_text(encoding="utf-8")), encoding="utf-8")
        path = folder / "network.bkn"
        _, head, body = path.read_text(encoding="utf-8").split("---", 2)
        head = yaml.safe_dump({**yaml.safe_load(head), "tags": sorted(tags | {"制造", "经营分析"})},
                              allow_unicode=True, sort_keys=False)
        path.write_text("---\n" + head + "---" + body, encoding="utf-8")
        cli("bkn", "validate", folder)
        cli("bkn", "push", folder, "--import-mode", "overwrite")
    state.finish("network")


def verify(state, tags):
    network = api("GET", NETWORK + "?mode=export")
    require(tags <= set(network.get("tags") or []), "network ownership differs")
    objects = {item["id"]: item for item in network.get("object_types") or []}
    expected = object_types()
    require(set(objects) == set(expected), "object types differ")
    for name, (token, properties) in expected.items():
        require((objects[name].get("data_source") or {}).get("id") == state.value["map"][token], "data source differs: " + name)
        require({item["name"] for item in objects[name]["data_properties"]} == {item["property"] for item in properties},
                "properties differ: " + name)
    for kind in KINDS[1:]:
        require({item["id"] for item in network.get(kind) or []} == names(kind), kind.replace("_", " ") + " differ")
    resource = state.value["map"][TOKEN + "annual_summary"]
    answer = api("POST", VEGA + "/query", {
        "query": "SELECT work_order_count, late_count FROM {{" + resource + "}} WHERE year = 2026",
        "query_format": "sql", "paging": {"mode": "single", "limit": 10, "offset": 0}})
    found = [(int(row["work_order_count"]), int(row["late_count"])) for row in entries(answer)]
    require(found == [BASELINE], "late work orders differ")
    return ["network", "data-sources", "business-baseline"]


def main():
    mode = sys.argv[1]
    require(mode in ("install", "verify"), "expected install or verify")
    payload = load(os.environ["BKN_SAMPLE_INPUT"])
    require(payload["sample"] == SAMPLE and payload["knowledgeNetwork"]["id"] == KN, "installation identity differs")
    tags = {"bkn-samples", "bkn-sample-" + SAMPLE, "bkn-samples-version-" + payload["version"].replace(".", "-")}
    catalog = payload["catalog"]["id"]
    state = State()
    if mode == "install":
        existing = next((item for item in entries(cli("bkn", "list", "--limit", "1000")) if item["id"] == KN), None)
        # A network this sample did not create is never overwritten.
        require(existing is None or tags <= set(existing.get("tags") or []), "network ownership conflict")
        bind_tables(state, catalog)
        if not state.done("network"):
            push_network(state, tags)
    checks = verify(state, tags)
    result = {"ok": True, "stage": "platform-" + mode,
              "resources": {"catalogId": catalog, "knowledgeNetworkId": KN, "ownedExecution": state.owned},
              "checks": [{"name": name, "ok": True} for name in checks], "degrade": [], "message": ""}
    persist(os.environ["BKN_SAMPLE_OUTPUT"], result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        result = {"ok": False, "code": "adventureworks_sample_hook_failed", "message": f"{type(error).__name__}: {str(error)[:300]}"}
        if os.environ.get("BKN_SAMPLE_OUTPUT"):
            persist(os.environ["BKN_SAMPLE_OUTPUT"], result)
        print(json.dumps(result))
        sys.exit(1)
