"""Install and verify the WWI network, its writable datasets and its functions.

Every platform ID the package needs is a token (``wwi_resource_<table>``, ``wwi_dataset_<object type>``,
``wwi_box_purchasing``, ``wwi_tool_<function>``). The receipt keeps the ID each token stands for and the
finished phases, so an interrupted installation continues, and rows users changed are not loaded over.
"""

import copy
import gzip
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
SAMPLE = "wwi-zh-cn"
KN = "wwi_zh_cn"
NETWORK = "/api/bkn-backend/v1/knowledge-networks/" + KN
VEGA = "/api/vega-backend/v1/resources"
TOOLS = "/api/agent-operator-integration/v1/tool-box"
BOX = "wwi_box_purchasing"
# {object type: its key}. The actions write these, so their rows are in datasets, not in the database.
DATASETS = {"purchase_order": "po_no", "purchase_order_line": "line_no", "backlog_confirmation": "confirm_no"}
# Colors of the object types the graph analysis draws. Importing a network clears them.
COLORS = {"purchase_order_line": "#1D4ED8", "stock_item": "#D97706", "purchase_order": "#0891B2",
          "supplier": "#7C3AED", "backlog_confirmation": "#DC2626", "customer": "#059669"}
# Boxes to buy of two products, computed from the source data without the network.
BASELINE = {193: 305, 204: 484}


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


def api(method, path, body=None, headers=None):
    request = Request(os.environ["BKN_BASE_URL"].rstrip("/") + path, method=method,
                      data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
                      headers={"Authorization": "Bearer " + os.environ["BKN_TOKEN"],
                               "Content-Type": "application/json", **(headers or {})})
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

    def set(self, token, value):
        self.value["map"][token] = value
        self.save()

    def render(self, text):
        return re.sub(r"wwi_(?:resource|dataset|box|tool)_\w+", lambda found: self.value["map"][found[0]], text)

    def done(self, phase):
        return phase in self.value["phases"]

    def finish(self, phase):
        self.value["phases"].append(phase)
        self.save()


def object_types():
    """``{object type: (data source token, [property])}`` as the network files define them."""
    found = {}
    for path in sorted((ROOT / "kn/object_types").glob("*.bkn")):
        text = path.read_text(encoding="utf-8")
        rows = re.findall(r"^\| (\w+) \| ([^|]*) \| (\w+) \| ([^|]*) \| (\w+) \|$", text, re.M)
        found[path.stem] = (re.search(r"^\| resource \| (\S+) \|", text, re.M)[1],
                            [{"name": field, "property": name, "display_name": label.strip(), "type": kind,
                              "description": description.strip()} for name, label, kind, description, field in rows])
    return found


def functions():
    """The toolbox definition, each function with its complete source."""
    box = load(ROOT / "tools/functions/functions.json")
    common = (ROOT / "tools/functions/common.py").read_text(encoding="utf-8")
    for item in box["functions"]:
        own = (ROOT / "tools/functions" / (item["id"] + ".py")).read_text(encoding="utf-8")
        item["code"] = "from sandbox_sdk import tool\n" + common + "\n\n" + own
    return box


def bind_tables(state, catalog):
    listed = entries(cli("vega", "resource", "list", "--catalog-id", catalog, "--category", "table", "--limit", "100"))
    for token in sorted({token for token, _ in object_types().values() if token.startswith("wwi_resource_")}):
        table = token.removeprefix("wwi_resource_")
        found = [item for item in listed if item["name"].rsplit(".", 1)[-1] == table]
        require(len(found) == 1, "missing or ambiguous table resource: " + table)
        state.value["map"][token] = found[0]["id"]
    state.save()


def dataset_schema(properties):
    exact = [{"name": "keyword", "display_name": "", "feature_type": "keyword", "description": "", "ref_property": "",
              "is_default": True, "is_native": False, "config": {"ignore_above": 256}}]
    return [{"name": item["name"], "display_name": item["display_name"], "type": item["type"], "filterable": True,
             "description": item["description"], "features": exact if item["type"] == "string" else []}
            for item in properties]


def dataset_rows(name):
    with gzip.open(ROOT / "data/datasets" / (name + ".jsonl.gz"), "rt", encoding="utf-8") as source:
        return [{"_id": row[DATASETS[name]], **row} for row in map(json.loads, source)]


def load_datasets(state, catalog):
    definitions = object_types()
    listed = {item["name"]: item["id"] for item in entries(cli(
        "vega", "resource", "list", "--catalog-id", catalog, "--category", "dataset", "--limit", "100"))}
    for name in DATASETS:
        token, properties = definitions[name]
        # The catalog is this installation's own, so a dataset of that name is from an interrupted attempt.
        resource = listed.get(name) or api("POST", VEGA, {
            "catalog_id": catalog, "name": name, "category": "dataset",
            "description": "WWI 采购样例的可写数据，由知识网络的行动新建、修改和删除",
            "schema_definition": dataset_schema(properties)})["id"]
        state.set(token, resource)
        rows = dataset_rows(name)
        for start in range(0, len(rows), 500):
            part = rows[start:start + 500]
            answer = api("PUT", f"{VEGA}/{resource}/data", {"entries": part}).get("entries") or []
            require(len(answer) == len(part) and not any(item.get("error_code") for item in answer),
                    "dataset load is incomplete: " + name)
    state.finish("datasets")


def register_functions(state):
    box = functions()
    known = state.value["map"]
    if BOX not in known:
        created = api("POST", TOOLS, {"box_name": box["name"], "box_desc": box["description"], "source": "custom",
                                      "metadata_type": "function", "box_category": "data_process"})["box_id"]
        state.owned["toolboxes"].append(created)
        state.set(BOX, created)
    for item in box["functions"]:
        token = "wwi_tool_" + item["id"]
        if token not in known:
            created = api("POST", f"{TOOLS}/{known[BOX]}/tool", {"metadata_type": "function", "function_input": {
                "name": item["name"], "description": item["description"], "script_type": "python",
                "code": state.render(item["code"]), "dependencies": [], "dependencies_url": "",
                "inputs": item["inputs"], "outputs": item["outputs"]}})
            require(not created.get("failure_count") and len(created.get("success_ids") or []) == 1,
                    "function was not created: " + item["id"])
            state.set(token, created["success_ids"][0])
        cli("tool", "enable", "--toolbox", known[BOX], known[token])
    cli("toolbox", "publish", known[BOX])
    state.finish("functions")


def without_actions(folder):
    """Community edition runs no functions, so the network goes in without its actions."""
    shutil.rmtree(folder / "action_types")
    path = folder / "network.bkn"
    path.write_text(re.sub(r"^### Action Types\n.*?(?=^#|\Z)", "", path.read_text(encoding="utf-8"), flags=re.M | re.S),
                    encoding="utf-8")


def push_network(state, tags, community):
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / "kn"
        shutil.copytree(ROOT / "kn", folder)
        if community:
            without_actions(folder)
        for path in folder.rglob("*.bkn"):
            path.write_text(state.render(path.read_text(encoding="utf-8")), encoding="utf-8")
        path = folder / "network.bkn"
        _, head, body = path.read_text(encoding="utf-8").split("---", 2)
        head = yaml.safe_dump({**yaml.safe_load(head), "tags": sorted(tags | {"采购", "经营决策"})},
                              allow_unicode=True, sort_keys=False)
        path.write_text("---\n" + head + "---" + body, encoding="utf-8")
        cli("bkn", "validate", folder)
        cli("bkn", "push", folder, "--import-mode", "overwrite")
    imported = {item["id"]: item for item in api("GET", NETWORK + "?mode=export")["object_types"]}
    for name, color in COLORS.items():
        api("PUT", f"{NETWORK}/object-types/{name}?branch=main", {**copy.deepcopy(imported[name]), "color": color})
    state.finish("network")


def verify_baseline(state):
    """The snapshot's own figures. Checked once: later on the actions may have changed the rows."""
    if state.done("baseline"):
        return
    resource = state.value["map"]["wwi_resource_stock_item_supply"]
    answer = api("POST", VEGA + "/query", {
        "query": "SELECT stock_item_id, suggested_outers FROM {{" + resource + "}} WHERE stock_item_id IN ("
                 + ", ".join(map(str, BASELINE)) + ")",
        "query_format": "sql", "paging": {"mode": "single", "limit": 10, "offset": 0}})
    found = {int(row["stock_item_id"]): int(row["suggested_outers"]) for row in entries(answer)}
    require(found == BASELINE, "suggested boxes differ")
    for name in DATASETS:
        answer = api("POST", f"{VEGA}/{state.value['map']['wwi_dataset_' + name]}/data",
                     {"paging": {"limit": 1}, "need_total": True}, {"X-HTTP-Method-Override": "GET"})
        require(answer.get("total_count") == len(dataset_rows(name)), "dataset row count differs: " + name)
    state.finish("baseline")


def verify(state, tags, community):
    network = api("GET", NETWORK + "?mode=export")
    require(tags <= set(network.get("tags") or []), "network ownership differs")
    known = state.value["map"]
    objects = {item["id"]: item for item in network.get("object_types") or []}
    expected = object_types()
    require(set(objects) == set(expected), "object types differ")
    for name, (token, properties) in expected.items():
        require((objects[name].get("data_source") or {}).get("id") == known[token], "data source differs: " + name)
        require({item["name"] for item in objects[name]["data_properties"]} == {item["property"] for item in properties},
                "properties differ: " + name)
    relations = {path.stem for path in (ROOT / "kn/relation_types").glob("*.bkn")}
    require({item["id"] for item in network.get("relation_types") or []} == relations, "relation types differ")
    actions = {item["id"]: item for item in network.get("action_types") or []}
    checks = ["network", "data-sources"]
    if community:
        require(not actions, "community edition must have no actions")
    else:
        require(set(actions) == {path.stem for path in (ROOT / "kn/action_types").glob("*.bkn")}, "action types differ")
        tools = {known[token] for token in known if token.startswith("wwi_tool_")}
        for name, item in actions.items():
            source = item.get("action_source") or {}
            require(source.get("box_id") == known[BOX] and source.get("tool_id") in tools, "action function differs: " + name)
        installed = {item["tool_id"]: item.get("status") for item in api("GET", f"{TOOLS}/{known[BOX]}").get("tools") or []}
        require(all(installed.get(tool) == "enabled" for tool in tools), "functions are not all enabled")
        checks += ["functions", "actions"]
    verify_baseline(state)
    return checks + ["business-baseline"]


def main():
    mode = sys.argv[1]
    require(mode in ("install", "verify"), "expected install or verify")
    payload = load(os.environ["BKN_SAMPLE_INPUT"])
    require(payload["sample"] == SAMPLE and payload["knowledgeNetwork"]["id"] == KN, "installation identity differs")
    tags = {"bkn-samples", "bkn-sample-" + SAMPLE, "bkn-samples-version-" + payload["version"].replace(".", "-")}
    community = payload.get("edition") == "community"
    catalog = payload["catalog"]["id"]
    state = State()
    if mode == "install":
        existing = next((item for item in entries(cli("bkn", "list", "--limit", "1000")) if item["id"] == KN), None)
        # A network this sample did not create is never overwritten.
        require(existing is None or tags <= set(existing.get("tags") or []), "network ownership conflict")
        bind_tables(state, catalog)
        if not state.done("datasets"):
            load_datasets(state, catalog)
        if not community and not state.done("functions"):
            register_functions(state)
        if not state.done("network"):
            push_network(state, tags, community)
    checks = verify(state, tags, community)
    result = {"ok": True, "stage": "platform-" + mode,
              "resources": {"catalogId": catalog, "knowledgeNetworkId": KN, "ownedExecution": state.owned},
              "checks": [{"name": name, "ok": True} for name in checks], "degrade": [], "message": ""}
    persist(os.environ["BKN_SAMPLE_OUTPUT"], result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        result = {"ok": False, "code": "wwi_sample_hook_failed", "message": f"{type(error).__name__}: {str(error)[:300]}"}
        if os.environ.get("BKN_SAMPLE_OUTPUT"):
            persist(os.environ["BKN_SAMPLE_OUTPUT"], result)
        print(json.dumps(result))
        sys.exit(1)
