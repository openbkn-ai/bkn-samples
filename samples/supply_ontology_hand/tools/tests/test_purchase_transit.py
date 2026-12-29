import sys
import types

import pytest

from managed_execution import purchase_transit_details
from register_native_function_toolbox import _tool_inputs, mounted_operations

PO_ROWS = [
    {"entry_id": "109", "billno": "PO1", "supplier_number": "S1", "supplier_name": "供应商 1",
     "material_number": "M1", "material_name": "物料", "deliverdate": "2027-02-26T23:59:00+08:00",
     "open_qty": 2.25, "is_in_transit": 1},
    {"entry_id": "110", "billno": "PO1", "supplier_number": "S1", "supplier_name": "供应商 1",
     "material_number": "M1", "material_name": "物料", "deliverdate": "2027-02-25T12:00:00+08:00",
     "open_qty": 4, "is_in_transit": 1},
    {"entry_id": "111", "billno": "PO1", "supplier_number": "S1", "supplier_name": "供应商 1",
     "material_number": "M1", "material_name": "物料", "deliverdate": "2027-02-25T12:00:00+08:00",
     "open_qty": 3, "is_in_transit": 0},
    {"entry_id": "112", "billno": "PO2", "supplier_number": "S2", "supplier_name": "供应商 2",
     "material_number": "M2", "material_name": "物料", "deliverdate": "2027-02-27T00:00:00+08:00",
     "open_qty": 11, "is_in_transit": 1},
]


def query_po(**request):
    assert (request["kn_id"], request["ot_id"]) == ("supply_ontology_hand", "supply_ontology_hand_po")
    flag, start, end = request["condition"]["sub_conditions"]
    assert flag == {"field": "is_in_transit", "operation": "==", "value": 1, "value_from": "const"}
    assert (start["field"], start["operation"], end["field"], end["operation"]) == (
        "deliverdate", ">=", "deliverdate", "<")
    assert "open_qty" in request["properties"]
    matches = [{key: row[key] for key in request["properties"]}
               for row in PO_ROWS if row["is_in_transit"] == 1 and start["value"] <= row["deliverdate"] < end["value"]]
    return {"datas": matches, "total_count": len(matches)}


def test_date_range_excludes_terminated_lines_and_preserves_range_totals_across_pages():
    filters = {"start_date": "2027-02-25", "end_date": "2027-02-26", "limit": 1}
    first = purchase_transit_details(query_po, **filters)
    second = purchase_transit_details(query_po, **filters, offset=first["next_offset"])
    assert [first["lines"][0]["entry_id"], second["lines"][0]["entry_id"]] == ["110", "109"]
    assert first["line_count"] == second["line_count"] == 2
    assert first["total_open_qty"] == second["total_open_qty"] == 6.25
    assert first["supplier_count"] == second["supplier_count"] == 1
    assert second["next_offset"] is None


@pytest.mark.parametrize("params", [
    {}, {"start_date": "2027-02-25"}, {"delivery_date": "2027-02-29"},
    {"delivery_date": "2027-02-25", "start_date": "2027-02-25"},
    {"start_date": "2027-02-26", "end_date": "2027-02-25"},
    {"delivery_date": "2027-02-25", "offset": -1},
])
def test_invalid_inputs_fail_before_a_query(params):
    with pytest.raises(ValueError):
        purchase_transit_details(lambda **_: pytest.fail("unexpected query"), **params)


def test_packaged_query_uses_the_osdk_reader_and_is_mountable(monkeypatch):
    sdk = types.ModuleType("sandbox_sdk")
    osdk = types.ModuleType("bkn_osdk")
    osdk.kn = types.SimpleNamespace(query_object_instance=query_po)
    monkeypatch.setitem(sys.modules, "bkn_osdk", osdk)
    sdk.tool = lambda fn: fn
    monkeypatch.setitem(sys.modules, "sandbox_sdk", sdk)
    monkeypatch.setattr(sys, "path", list(sys.path))
    namespace = {}
    definition = _tool_inputs()["purchase_transit_query"]
    exec(definition["code"], namespace)
    result = namespace["purchase_transit_query"](date="2027-02-25")
    assert result["line_count"] == 1 and result["lines"][0]["entry_id"] == "110"
    assert result["total_open_qty"] == 4
    assert "purchase_transit_query" in mounted_operations()
    assert definition["name"] == "在途采购明细查询"
    assert result["next_offset"] is None
    fields = {field["name"]: field["type"] for field in definition["outputs"] if field["required"]}
    assert fields.keys() == result.keys() - {"next_offset"}
    assert fields == {"start_date": "string", "end_date": "string", "line_count": "number",
                      "supplier_count": "number", "total_open_qty": "number", "lines": "array", "offset": "number"}
