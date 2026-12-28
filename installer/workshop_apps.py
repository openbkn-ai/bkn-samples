"""Workshop apps a sample brings: created on installation, removed on uninstall.

A sample places app specs exported from Workshop (the app's draft) in ``workshop/apps/``. Rule
functions are found by ``boxName`` and ``toolName``: toolbox and tool IDs are new on every
installation, so any IDs a file carries (an export keeps its environment's, and its ``app.id``) are
not used. Installing resolves the names in the toolboxes this installation created, writes the IDs in, creates each app on the sample's knowledge network with the spec as its
draft and publishes it, so its pages open from the app workshop. A function that cannot be found
fails the installation before any app is created. The created app IDs are kept in the installation
record; uninstalling deletes them.

On a platform without Workshop (Community and Professional editions) there is nothing to create: the sample is
installed without its apps.

Workshop app names are not unique. An app of the same name on the sample's network is the
sample's own app from an earlier installation, so it is replaced, like the apps the record lists.

An app may draw pages with custom components. Their packages are folders in
``workshop/components/``, each holding the files of one package with ``manifest.json`` at its top,
as the Workshop command line pulls them. Installing uploads the packages an app names into the
app, before it is published. Workshop keeps a package by the SHA-256 of its files, so the package
ID an export names is the one the upload answers; where it is not, the draft is saved with the
uploaded package. Packages stay stored after uninstalling: apps elsewhere may draw with the same
one, and Workshop has no way to delete a package.

An app may show object metrics (``metric: {id, version}`` on a card or a series). The platform gives a
metric a new ID when it is created, so the IDs an export names are the sample's own names for its
metrics: ``kn/object_metrics/`` holds one definition per metric with that ID and its ``code``, which is
unique in a network. Installing finds each code among the published metrics of the sample's network
and writes that metric's ID and version in; a metric that cannot be found fails the installation
before any app is created.
"""

from __future__ import annotations

import copy
import io
import json
import zipfile

from pathlib import Path
from urllib.parse import quote

import yaml

API_VERSION = "workshop.openbkn.ai/v1"
APPS = "/api/workshop/v1/apps"
DIRECTORY = Path("workshop") / "apps"
COMPONENTS = Path("workshop") / "components"
METRICS = Path("kn") / "object_metrics"
MAX_SPEC = 4 * 1024 * 1024
MAX_PACKAGE = 5 * 1024 * 1024


class AppError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class Upload:
    """A request body sent as it is, of the given content type: a component package's zip."""

    def __init__(self, data: bytes, content_type: str):
        self.data = data
        self.content_type = content_type


def files(sample_dir: Path) -> list[Path]:
    folder = sample_dir / DIRECTORY
    return sorted(folder.glob("*.app.yaml")) if folder.is_dir() else []


def load(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) > MAX_SPEC:
        raise AppError("invalid_workshop_app", f"{path.name} is larger than 4 MiB")
    try:
        spec = yaml.safe_load(data.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as error:
        raise AppError("invalid_workshop_app", f"{path.name} is not valid YAML") from error
    return spec


def component_folders(sample_dir: Path) -> list[Path]:
    folder = sample_dir / COMPONENTS
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.is_dir() and not path.name.startswith("."))


def component_type(folder: Path) -> str:
    """The ``x-`` type a package folder's ``manifest.json`` gives."""
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        raise AppError("invalid_workshop_component", f"{folder.name}: manifest.json is missing or not JSON") from error
    kind = manifest.get("type") if isinstance(manifest, dict) else None
    if not isinstance(kind, str) or not kind.startswith("x-"):
        raise AppError("invalid_workshop_component", f"{folder.name}: manifest.json must give an x- type")
    return kind


def component_types(sample_dir: Path) -> dict[str, Path]:
    """``{type: folder}`` for the component packages the sample brings."""
    found = {}
    for folder in component_folders(sample_dir):
        kind = component_type(folder)
        if kind in found:
            raise AppError("invalid_workshop_component", f"{folder.name}: {found[kind].name} is a package of {kind} too")
        found[kind] = folder
    return found


def pack(folder: Path) -> bytes:
    """A package folder as the zip Workshop takes: its files at the top, hidden files and zips left out."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(item for item in folder.rglob("*") if item.is_file()):
            relative = path.relative_to(folder)
            if any(part.startswith(".") for part in relative.parts) or path.suffix.lower() == ".zip":
                continue
            archive.writestr(zipfile.ZipInfo(relative.as_posix(), (1980, 1, 1, 0, 0, 0)), path.read_bytes(),
                             zipfile.ZIP_DEFLATED)
    data = buffer.getvalue()
    if len(data) > MAX_PACKAGE:
        raise AppError("invalid_workshop_component", f"{folder.name}: the package is larger than 5 MiB")
    return data


def packages(sample_dir: Path) -> dict[str, bytes]:
    """``{type: zip}`` for the component packages the sample brings."""
    return {kind: pack(folder) for kind, folder in component_types(sample_dir).items()}


def components(spec) -> list[dict]:
    """The custom components an app spec draws with: ``{type, package}`` each."""
    listed = spec.get("components") if isinstance(spec, dict) else None
    return [item for item in listed if isinstance(item, dict)] if isinstance(listed, list) else []


def metric_codes(sample_dir: Path) -> dict[str, str]:
    """``{id: code}`` for the object metrics the sample defines in ``kn/object_metrics/``."""
    folder = sample_dir / METRICS
    found = {}
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            definition = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as error:
            raise AppError("invalid_workshop_app", f"{path.name}: the metric definition is not JSON") from error
        # Native BKN version exports wrap the metric and its release metadata.
        if isinstance(definition, dict) and "id" not in definition and "definition" in definition:
            definition = definition["definition"]
        metric_id = definition.get("id") if isinstance(definition, dict) else None
        code = definition.get("code") if isinstance(definition, dict) else None
        if not isinstance(metric_id, str) or not isinstance(code, str) or not metric_id or not code:
            raise AppError("invalid_workshop_app", f"{path.name}: a metric definition needs an id and a code")
        found[metric_id] = code
    return found


def metric_refs(spec):
    """``(where, ref)`` for every object metric the spec shows: each ``metric`` that names an ``id``."""
    def walk(node, where):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "metric" and isinstance(value, dict) and "id" in value:
                    yield f"{where}.metric", value
                else:
                    yield from walk(value, f"{where}.{key}")
        elif isinstance(node, list):
            for index, item in enumerate(node):
                yield from walk(item, f"{where}[{index}]")
    if isinstance(spec, dict):
        yield from walk(spec.get("pages"), "pages")


def validate(spec, network_id: str, component_types=None, metric_ids=None) -> list[str]:
    """Errors in one exported app spec for a sample whose knowledge network is ``network_id``.

    ``component_types`` are the types of the component packages the sample brings; when given, each
    component the app draws with must be one of them. ``metric_ids`` are the IDs of the metrics the
    sample defines; when given, each metric the app shows must be one of them."""
    if not isinstance(spec, dict):
        return ["the app spec must be a mapping"]
    errors = []
    try:
        json.dumps(spec, allow_nan=False)
    except (TypeError, ValueError):
        errors.append("the app spec must contain only JSON values; quote YAML date values")
    if spec.get("apiVersion") != API_VERSION:
        errors.append(f"apiVersion must be {API_VERSION}")
    app = spec.get("app")
    name = app.get("name") if isinstance(app, dict) else None
    if not isinstance(name, str) or not name.strip() or len(name) > 128:
        errors.append("app.name is required, at most 128 characters")
    description = app.get("description") if isinstance(app, dict) else None
    if description is not None and (not isinstance(description, str) or len(description) > 2000):
        errors.append("app.description must be text of at most 2000 characters")
    network = (spec.get("dependencies") or {}).get("knowledgeNetwork") if isinstance(spec.get("dependencies"), dict) else None
    if not isinstance(network, dict) or network.get("id") != network_id:
        errors.append(f"dependencies.knowledgeNetwork.id must be the sample's knowledge network {network_id}")
    if not isinstance(spec.get("pages"), list) or not spec["pages"]:
        errors.append("pages must list at least one page")
    # An app exported from Workshop may keep its app.id and the toolbox and tool IDs of the environment it
    # came from: the installer drops the one and replaces the others, so an export is used as it is.
    for where, ref in rule_refs(spec):
        if not isinstance(ref, dict) or not all(isinstance(ref.get(k), str) and ref[k].strip() for k in ("boxName", "name" if where.startswith("sources[") else "toolName")):
            errors.append(f"{where}: a rule function is named by boxName and toolName")
    if component_types is not None:
        for index, item in enumerate(components(spec)):
            if item.get("type") not in component_types:
                errors.append(f"components[{index}]: the sample brings no package of {item.get('type')} in workshop/components")
    if metric_ids is not None:
        for where, ref in metric_refs(spec):
            if ref.get("id") not in metric_ids:
                errors.append(f"{where}: the sample defines no metric {ref.get('id')} in kn/object_metrics")
    return errors


def rule_refs(spec):
    """``(where, tool)`` for every rule function the spec calls: the Gantt layers' ``ruleTools`` and the
    schedule model's task ``rules``."""
    def walk(node, where):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("ruleTools", "programRuleTools", "resourceRuleTools") and isinstance(value, list):
                    for index, item in enumerate(value):
                        yield f"{where}.{key}[{index}]", item.get("tool") if isinstance(item, dict) else None
                else:
                    yield from walk(value, f"{where}.{key}")
        elif isinstance(node, list):
            for index, item in enumerate(node):
                yield from walk(item, f"{where}[{index}]")
    if not isinstance(spec, dict):
        return
    yield from walk(spec.get("pages"), "pages")
    for index, source in enumerate(spec.get("sources") or []):
        model = source.get("model") if isinstance(source, dict) else None
        if isinstance(model, dict) and "tool" in model:
            yield f"sources[{index}].model.tool", model["tool"]
    model = spec.get("scheduleModel")
    for t, task in enumerate(model.get("tasks") or [] if isinstance(model, dict) else []):
        for r, rule in enumerate(task.get("rules") or [] if isinstance(task, dict) else []):
            yield f"scheduleModel.tasks[{t}].rules[{r}]", rule.get("tool") if isinstance(rule, dict) else None


def functions(api, toolboxes) -> dict:
    """``{(toolbox name, tool name): (toolbox ID, tool ID)}`` for the toolboxes this installation created."""
    found = {}
    for box_id in toolboxes:
        box = api("GET", "/api/agent-operator-integration/v1/tool-box/" + quote(str(box_id), safe=""))
        if not isinstance(box, dict):
            continue
        for tool in box.get("tools") or []:
            if isinstance(tool, dict) and tool.get("tool_id") and tool.get("name"):
                found[(box.get("box_name"), tool["name"])] = (box.get("box_id") or box_id, tool["tool_id"])
    return found


def metrics(api, network_id: str) -> dict:
    """``{code: (ID, version)}`` for the published object metrics of the network."""
    found, offset = {}, 0
    base = f"/api/bkn-backend/v1/knowledge-networks/{quote(network_id, safe='')}/object-metrics"
    for _ in range(100):
        page = api("GET", f"{base}?status=published&limit=500&offset={offset}")
        entries = page.get("entries") if isinstance(page, dict) else None
        for record in entries if isinstance(entries, list) else []:
            definition = record.get("definition") if isinstance(record, dict) else None
            if isinstance(definition, dict) and definition.get("code") and definition.get("id"):
                if (definition.get("lifecycle") or {}).get("status", "published") == "published":
                    found[definition["code"]] = (definition["id"], definition.get("version") or 1)
        if not isinstance(entries, list) or len(entries) < 500:
            return found
        offset += 500
    raise AppError("workshop_unavailable", "The metric list does not end")


def resolve(spec: dict, catalog: dict) -> dict:
    """A copy of ``spec`` whose rule functions carry this installation's toolbox and tool IDs."""
    resolved = copy.deepcopy(spec)
    missing = []
    for _where, ref in rule_refs(resolved):
        name = ref["name" if _where.startswith("sources[") else "toolName"]
        ids = catalog.get((ref["boxName"], name))
        if ids is None:
            missing.append(f"{ref['boxName']} / {name}")
        else:
            ref["box"], ref["tool"] = ids
    if missing:
        raise AppError("workshop_function_missing",
                       f"The app {spec['app']['name']} calls functions this installation does not have: "
                       + ", ".join(sorted(set(missing))))
    return resolved


def resolve_metrics(spec: dict, metric_catalog: dict, codes: dict) -> dict:
    """A copy of ``spec`` whose metrics, named by the sample's IDs (``codes``: ``{id: code}``), carry the IDs
    and versions ``metric_catalog`` gives their codes on this installation's network."""
    resolved = copy.deepcopy(spec)
    absent = []
    for _where, ref in metric_refs(resolved):
        found = (metric_catalog or {}).get((codes or {}).get(ref.get("id")))
        if found is None:
            absent.append(str((codes or {}).get(ref.get("id")) or ref.get("id")))
        else:
            ref["id"], ref["version"] = found
    if absent:
        raise AppError("workshop_metric_missing",
                       f"The app {spec['app']['name']} shows metrics the knowledge network does not have: "
                       + ", ".join(sorted(set(absent))))
    return resolved


def specs(sample_dir: Path, network_id: str) -> list[dict]:
    loaded = []
    names = set()
    types = component_types(sample_dir)
    metric_ids = set(metric_codes(sample_dir))
    for path in files(sample_dir):
        spec = load(path)
        errors = validate(spec, network_id, types, metric_ids)
        if errors:
            raise AppError("invalid_workshop_app", f"{path.name}: {'; '.join(errors)}")
        if spec["app"]["name"] in names:
            raise AppError("invalid_workshop_app", f"{path.name}: another app of the sample has the same name")
        names.add(spec["app"]["name"])
        loaded.append(spec)
    return loaded


def _entries(found) -> list[dict]:
    if found is None:
        return []
    if not isinstance(found, dict) or not isinstance(found.get("entries"), list):
        raise AppError("workshop_unavailable", "Workshop app list has an unexpected shape")
    return [item for item in found["entries"] if isinstance(item, dict)]


def _same_name(api, network_id: str, name: str) -> list[str]:
    ids, cursor = [], ""
    for _ in range(50):
        query = f"?kn_id={quote(network_id, safe='')}&name={quote(name, safe='')}&limit=200"
        found = api("GET", APPS + query + (f"&cursor={quote(cursor, safe='')}" if cursor else ""))
        ids += [item["id"] for item in _entries(found)
                if item.get("name") == name and (item.get("kn") or {}).get("id") == network_id and item.get("id")]
        cursor = (found or {}).get("next_cursor") or ""
        if not cursor:
            return ids
    raise AppError("workshop_unavailable", "Workshop app list does not end")


def available(api) -> bool:
    """Whether the platform has Workshop: it is part of the enterprise edition, and below it every
    Workshop route answers 404."""
    return api("GET", APPS + "?limit=1") is not None


def remove(api, app_id: str) -> None:
    """Deletes one app; an app already absent counts as removed."""
    path = APPS + "/" + quote(app_id, safe="")
    if api("GET", path) is None:
        return
    api("DELETE", path)


def upload_components(api, app_id: str, draft: dict, revision: int, packages: dict) -> int:
    """Uploads the packages ``draft`` draws with into the app; returns the draft revision to publish.

    Where Workshop stores a package under another ID than the draft names, the draft is saved with it."""
    named = components(draft)
    if not named:
        return revision
    base = f"{APPS}/{quote(app_id, safe='')}"
    stored = {}
    for item in named:
        kind = item.get("type")
        if kind not in stored:
            result = api("POST", base + "/component-packages", Upload(packages[kind], "application/zip"))
            package = result.get("package") if isinstance(result, dict) else None
            if not isinstance(package, dict) or not package.get("id"):
                raise AppError("workshop_unavailable", f"Workshop did not store the component package {kind}")
            stored[kind] = package["id"]
    if all(item.get("package") == stored[item.get("type")] for item in named):
        return revision
    draft["components"] = [{**item, "package": stored[item["type"]]} if isinstance(item, dict) and item.get("type") in stored
                           else item for item in draft["components"]]
    saved = api("PUT", base + "/draft", {"draft": draft, "revision": revision})
    return (saved.get("draft_revision") if isinstance(saved, dict) else None) or revision + 1


def install(api, spec_list: list[dict], network: dict, recorded: list[dict], remember=lambda apps: None,
            toolboxes=(), packages=None, codes=None) -> list[dict]:
    """Replaces the sample's apps with ``spec_list``; returns ``[{id, name}]`` for the record.

    ``recorded`` are the apps a previous attempt or installation created. ``network`` is
    ``{id, name}`` of the sample's knowledge network. ``remember`` receives the list after every
    change, so an interrupted attempt still leaves a receipt of what it created. ``toolboxes`` are the
    IDs of the toolboxes this installation created; rule functions are resolved in them first.
    ``packages`` are ``{type: zip}`` of the component packages the sample brings. ``codes`` are the
    sample's metrics as ``{id: code}``.
    """
    packages = packages or {}
    missing = sorted({item.get("type") for spec in spec_list for item in components(spec)} - set(packages))
    if missing:
        raise AppError("invalid_workshop_app", "The sample brings no component package of " + ", ".join(map(str, missing)))
    catalog = functions(api, toolboxes) if any(True for spec in spec_list for _ in rule_refs(spec)) else {}
    spec_list = [resolve(spec, catalog) for spec in spec_list]
    metric_catalog = metrics(api, network["id"]) if any(True for spec in spec_list for _ in metric_refs(spec)) else {}
    spec_list = [resolve_metrics(spec, metric_catalog, codes or {}) for spec in spec_list]
    left = [item for item in recorded if isinstance(item, dict) and item.get("id")]
    for item in list(left):
        remove(api, str(item["id"]))
        left.remove(item)
        remember(list(left))
    created = []
    for spec in spec_list:
        name = spec["app"]["name"]
        for app_id in _same_name(api, network["id"], name):
            remove(api, app_id)
        draft = {**spec, "app": {k: v for k, v in spec["app"].items() if k != "id"},
                 "dependencies": {**spec["dependencies"], "knowledgeNetwork": dict(network)}}
        app = api("POST", APPS, {"name": name, "description": spec["app"].get("description") or "",
                                 "tags": [], "references": [], "kn": dict(network), "draft": draft})
        if not isinstance(app, dict) or not app.get("id"):
            raise AppError("workshop_unavailable", f"Workshop did not create the app {name}")
        created.append({"id": app["id"], "name": name})
        remember(list(created))
        revision = upload_components(api, app["id"], draft, app.get("draft_revision") or 1, packages)
        api("POST", f"{APPS}/{quote(app['id'], safe='')}/publish",
            {"revision": revision, "note": "Installed with the sample"})
    return created
