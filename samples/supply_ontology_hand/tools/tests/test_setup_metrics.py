import json
from decimal import Decimal

import pytest

from fn.planning import is_open_po
from setup_metrics import SAMPLE_DIR, definitions, ordered, references, run, unavailable
from support_bkn_rows import table

CONFIG = {"openbkn": {"kn_id": "supply_ontology_hand"}}


class Platform:
    """The metric API: created metrics get new IDs; publishing marks them published."""

    def __init__(self, existing=()):
        self.records = {item["code"]: dict(item) for item in existing}
        self.calls = []

    def __call__(self, args):
        path, method = args[3], args[5]
        body = json.loads(args[7]) if len(args) > 7 else None
        self.calls.append((method, path, body))
        if path.endswith("/object-metrics/capabilities"):
            if getattr(self, "absent", False):
                raise RuntimeError("openbkn failed (1): 404 page not found")
            return json.dumps({"metric_types": ["atomic", "derived", "composite"]})
        if method == "GET":
            return json.dumps({"entries": [{"definition": d} for d in self.records.values()]})
        if path.endswith("/object-metrics"):
            record = {**body, "id": f"new-{len(self.records)}", "version": 1, "lifecycle": {"status": "draft"}}
            self.records[body["code"]] = record
            return json.dumps({"definition": record})
        metric = path.split("/object-metrics/")[1].split("/")[0]
        record = next(d for d in self.records.values() if d["id"] == metric)
        if "/validate?" in path:
            record["lifecycle"] = {"status": "validated"}
            return json.dumps({"definition": record})
        assert record["lifecycle"]["status"] == "validated", "publish requires a validated version"
        record["lifecycle"] = {"status": "published"}
        return json.dumps({"definition": record})


def test_sample_metrics_cover_the_control_tower_and_are_complete():
    items = definitions()
    assert len(items) == 21 and len({item["code"] for item in items}) == 21
    ids = {item["id"] for item in items}
    assert all(set(references(item["specification"])) <= ids for item in items)
    assert all("status" not in item.get("lifecycle", {}) for item in items)


def test_metrics_are_created_after_the_ones_they_use_with_new_ids():
    platform = Platform()
    report = run(CONFIG, cmd=platform)
    assert report["metrics"] == 21 and len(report["created"]) == 21 and len(report["published"]) == 21
    new = {code: record["id"] for code, record in platform.records.items()}
    for method, path, body in platform.calls:
        if method == "POST" and path.endswith("/object-metrics"):
            for ref in references(body["specification"]):
                assert ref.startswith("new-"), (body["code"], ref)
    rate = platform.records["so_delivery_completion_rate"]
    assert {r for r in references(rate["specification"])} == {new["so_shipping_qty_total"], new["signing_quantity_total"]}


def test_rerun_reuses_metrics_by_code_and_publishes_drafts():
    platform = Platform()
    run(CONFIG, cmd=platform)
    platform.records["po_count"]["lifecycle"] = {"status": "draft"}
    platform.calls.clear()
    report = run(CONFIG, cmd=platform)
    assert report["created"] == [] and report["published"] == ["po_count"]


def test_rerun_publishes_an_already_validated_metric_without_revalidating():
    platform = Platform()
    run(CONFIG, cmd=platform)
    platform.records["po_count"]["lifecycle"] = {"status": "validated"}
    platform.calls.clear()
    report = run(CONFIG, cmd=platform)
    assert report["created"] == [] and report["published"] == ["po_count"]
    assert not any("/validate?" in path for _, path, _ in platform.calls)


def test_failed_validation_does_not_publish_the_metric():
    platform = Platform()

    def fail_validation(args):
        if "/validate?" in args[3]:
            raise RuntimeError("invalid metric definition")
        return platform(args)

    with pytest.raises(RuntimeError, match="invalid metric definition"):
        run(CONFIG, cmd=fail_validation)
    assert not any("/publish?" in path for _, path, _ in platform.calls)


def test_a_cycle_or_unknown_dependency_is_refused():
    a = {"id": "a", "code": "a", "specification": {"base_metric": {"metric_id": "b"}}}
    b = {"id": "b", "code": "b", "specification": {"base_metric": {"metric_id": "a"}}}
    with pytest.raises(ValueError):
        ordered([a, b])
    with pytest.raises(ValueError):
        ordered([a])


def test_a_platform_without_object_metrics_installs_without_them():
    platform = Platform()
    platform.absent = True
    report = run(CONFIG, cmd=platform)
    assert report["metrics"] == 0 and report["skipped"]
    assert [m for m, _p, _b in platform.calls] == ["GET"]


@pytest.mark.parametrize("text", ["openbkn failed (1): 404 page not found", "HTTP 404 Not Found",
                                  '{"code": 404, "message": "not found"}'])
def test_a_404_in_any_wording_means_no_object_metrics(text):
    assert unavailable(RuntimeError(text))


@pytest.mark.parametrize("text", ["openbkn failed (1): 403 forbidden", "timed out after 4040 ms", "500 internal error"])
def test_other_failures_are_not_taken_for_missing_metrics(text):
    assert not unavailable(RuntimeError(text))


def _holds(row, condition):
    """Evaluate a metric filter on a CSV row: the and-groups and eq/lt predicates the sample metrics use."""
    if condition["node_type"] == "group":
        assert condition["boolean_operator"] == "and"
        return all(_holds(row, child) for child in condition["children"])
    left = row[condition["left"]["property_ref"]["property_name"]]
    (right,) = condition["right"]
    right = right["value"] if right["source"] == "literal" else row[right["property_ref"]["property_name"]]
    if condition["comparison_operator"] == "eq":
        return left == right
    if condition["comparison_operator"] == "lt":
        return Decimal(left) < Decimal(right)
    raise AssertionError(condition["comparison_operator"])


def test_open_purchase_orders_are_the_lines_in_transit():
    """未完结采购订单数 counts the Skill's in-transit lines: open, not terminated and not fully received."""
    metric = next(item for item in definitions() if item["code"] == "po_open_count")
    rows = table("erp_purchase_order")
    counted = [row for row in rows if _holds(row, metric["specification"]["business_qualifiers"]["filters"])]
    assert counted == [row for row in rows if is_open_po(row)]
    assert (len(counted), len({row["billno"] for row in counted})) == (517, 337)
    # Overdue lines are filtered by delivery date; a line is named by its material code.
    dimensions = [ref["property_name"] for ref in metric["query_capabilities"]["analysis_dimensions"]]
    assert {"deliverdate", "material_number"} <= set(dimensions)


def test_metric_dimensions_are_ones_the_platform_accepts():
    """A derived metric only exposes its base's dimensions, and a time range needs one time dimension or an
    event time: with more, the platform refuses time ranges and Workshop cards lose the as-of date and comparisons."""
    items = {item["id"]: item for item in definitions()}
    kn = json.loads((SAMPLE_DIR / "kn" / "supply_ontology_hand.json").read_text(encoding="utf-8"))
    types = {(o["id"], p["name"]): p["type"] for o in kn["object_types"] for p in o["data_properties"]}
    for item in items.values():
        capabilities = item["query_capabilities"]
        for ref in capabilities["time_dimensions"]:
            assert types[(ref["object_type_id"], ref["property_name"])] in {"date", "datetime", "timestamp"}, item["code"]
        event_time = (item["specification"].get("business_qualifiers") or {}).get("event_time")
        assert len(capabilities["time_dimensions"]) == 1 or event_time, item["code"]
        base = item["specification"].get("base_metric")
        if base:
            supported = items[base["metric_id"]]["query_capabilities"]
            for kind in ("analysis_dimensions", "time_dimensions"):
                assert all(ref in supported[kind] for ref in capabilities[kind]), (item["code"], kind)
