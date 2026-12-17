"""Facts the native Functions read inside their sandbox, and the calculation they run.

The caller supplies business parameters only. The Function reads the BOM trees of the
requested products, stock of every material in them, and, when the question needs them,
purchase lines and signed sales orders through ``sandbox_sdk.bkn``; then it runs
``fn.planning``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fn import CannotCompute, build_capacity, demand_coverage, resolve_warehouse_scope
from fn.read_complete import read_complete

OBJECT_ID_PREFIX = "supply_ontology_hand_"
# Existing callers that omit kn_id still target the original, unversioned sample.
LEGACY_NETWORK_ID = OBJECT_ID_PREFIX.removesuffix("_")
KN_ID = LEGACY_NETWORK_ID  # Compatibility for sample scripts that import the old name.


def resolve_network_id(kn_id: str | None) -> str:
    if kn_id is None or kn_id == "":
        return LEGACY_NETWORK_ID
    if not isinstance(kn_id, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", kn_id):
        raise CannotCompute("Invalid knowledge network ID")
    return kn_id

OPERATIONS = ("build_capacity", "demand_coverage")
_OBJECT_TYPES = {
    "bom": "supply_ontology_hand_bom",
    "inventory": "supply_ontology_hand_inventory",
    "purchase_order": "supply_ontology_hand_po",
    "sales_order": "supply_ontology_hand_salesorder",
}
# Large pages and only the fields the calculations use: the reads, not the netting, set the run time.
_PAGE_SIZE = 10_000
_MAX_ROWS_PER_DATASET = 50_000
_READERS = 6
# Each projection keeps the object's primary key, so two rows never look alike to the complete read.
PROPERTIES = {
    "bom": ["bom_version", "bom_material_code", "seq_no", "bom_level", "material_code", "material_name",
            "parent_material_code", "standard_usage", "alt_priority", "alt_part", "alt_group_no"],
    "inventory": ["id", "material_code", "warehouse", "stock_status", "available_inventory_qty"],
    "purchase_order": ["entry_id", "billno", "material_number", "qty", "actqty", "deliverdate",
                       "rowclosestatus_title", "rowterminatestatus_title"],
    "sales_order": ["sales_order_id", "product_code", "signing_quantity", "shipping_quantity", "promised_delivery_date"],
}


def _equal(field: str, value: Any) -> dict[str, Any]:
    return {"field": field, "operation": "==", "value": value, "value_from": "const"}


def _in(field: str, values: list[str]) -> dict[str, Any]:
    return {"field": field, "operation": "in", "value": values, "value_from": "const"}


def _and(conditions: list[dict[str, Any]]) -> dict[str, Any]:
    return conditions[0] if len(conditions) == 1 else {"operation": "and", "sub_conditions": conditions}


def _page_rows(page: Mapping[str, Any]) -> list[dict[str, Any]]:
    for key in ("datas", "data", "rows"):
        rows = page.get(key)
        if isinstance(rows, list):
            return [dict(row) for row in rows if isinstance(row, Mapping)]
    return []


def _products(operation: str, params: Mapping[str, Any]) -> list[str]:
    if operation == "build_capacity":
        products = params.get("products")
        if not isinstance(products, list) or not [p for p in products if str(p or "").strip()]:
            raise CannotCompute("请提供至少一个产品编码")
        return sorted({str(p).strip() for p in products if str(p or "").strip()})
    demands = params.get("demands")
    if not isinstance(demands, list) or not demands:
        raise CannotCompute('请按 [{"product": "产品编码", "qty": 数量}] 提供至少一条需求')
    products = []
    for demand in demands:
        if not isinstance(demand, Mapping) or not str(demand.get("product") or "").strip() or not demand.get("qty"):
            raise CannotCompute("每条需求都要有产品编码和大于 0 的数量")
        products.append(str(demand["product"]).strip())
    return sorted(set(products))


def load_bkn_rows(operation: str, query_object_instance: Callable[..., Mapping[str, Any]],
                  parameters: Mapping[str, Any] | None = None,
                  extra: Mapping[str, Callable[[list[str]], Any]] | None = None, *,
                  kn_id: str | None = None) -> dict[str, Any]:
    """Read only the facts the question needs, filtered on the server.

    ``extra`` reads that need the BOM's material codes run in parallel with stock and purchases;
    their results are returned under their own names."""
    if operation not in OPERATIONS:
        raise CannotCompute(f"未知函数：{operation}")
    network_id = resolve_network_id(kn_id)
    params = dict(parameters or {})
    products = _products(operation, params)

    def read(dataset: str, condition: dict[str, Any]) -> list[dict[str, Any]]:
        return read_complete(query_object_instance, {"kn_id": network_id, "ot_id": _OBJECT_TYPES[dataset], "condition": condition,
                                                     "properties": PROPERTIES[dataset]},
                             _page_rows, page_size=_PAGE_SIZE, max_rows=_MAX_ROWS_PER_DATASET)

    # The BOM trees in one read (the service handles one large read faster than several in parallel);
    # substitute lines only when substitutes are allowed.
    trees = _in("bom_material_code", products)
    bom = read("bom", trees if params.get("substitute_enabled") else _and([trees, _equal("alt_priority", 0)]))
    codes = sorted(set(products) | {str(row.get("material_code") or "") for row in bom} - {""})
    stock = [_in("material_code", codes), _equal("stock_status", "可用")]
    warehouses = resolve_warehouse_scope(params.get("warehouse_scope", "all"))
    if warehouses:
        stock.append(_in("warehouse", warehouses))
    reads = {"inventory": ("inventory", _and(stock))}
    if params.get("need_by") or params.get("chase_overdue_po"):
        reads["purchase_order"] = ("purchase_order", _and([_in("material_number", codes),
                                                               _equal("rowclosestatus_title", "正常"),
                                                               _equal("rowterminatestatus_title", "正常")]))
    if operation == "build_capacity" or params.get("reserve_signed_backlog"):
        reads["sales_order"] = ("sales_order", _in("product_code", products))
    with ThreadPoolExecutor(max_workers=_READERS) as pool:
        found = {name: pool.submit(read, *args) for name, args in reads.items()}
        found.update({name: pool.submit(reader, codes) for name, reader in (extra or {}).items()})
        rows = {"bom": bom, **{name: future.result() for name, future in found.items()}}
    return rows


def execute_from_bkn_rows(operation: str, rows: Mapping[str, list[dict[str, Any]]],
                          parameters: Mapping[str, Any] | None = None) -> dict[str, Any]:
    params = dict(parameters or {})
    common = {key: params[key] for key in ("substitute_enabled", "warehouse_scope", "need_by", "chase_overdue_po",
                                           "business_date") if params.get(key) is not None}
    if operation == "build_capacity":
        products = list(dict.fromkeys(str(p).strip() for p in params["products"] if str(p or "").strip()))
        return {"products": [build_capacity(rows, product, **common) for product in products]}
    if operation == "demand_coverage":
        extra = {key: params[key] for key in ("reserve_signed_backlog", "use_finished_goods") if params.get(key) is not None}
        return demand_coverage(rows, list(params["demands"]), **common, **extra)
    raise CannotCompute(f"未知函数：{operation}")


def purchase_transit_details(query_object_instance: Callable[..., Mapping[str, Any]], *,
                             kn_id: str | None = None,
                             delivery_date: str | None = None, start_date: str | None = None,
                             end_date: str | None = None, offset: int = 0, limit: int = 50) -> dict:
    """Read currently open PO lines for an inclusive range of scheduled delivery dates."""
    if delivery_date is not None:
        if start_date is not None or end_date is not None:
            raise ValueError("请提供 date 或 start_date 和 end_date，两种方式不能同时使用")
        start_date = end_date = delivery_date
    if start_date is None or end_date is None:
        raise ValueError("请提供 date 或同时提供 start_date 和 end_date")
    try:
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
        end_exclusive = end + timedelta(days=1)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("交货日期须为有效的 YYYY-MM-DD") from error
    if start_date != start.isoformat() or end_date != end.isoformat() or start > end:
        raise ValueError("日期须为 YYYY-MM-DD，且开始日期不能晚于结束日期")
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("offset 须为非负整数，limit 须为 1 至 100 的整数")

    condition = _and([
        _equal("is_in_transit", 1),
        {"field": "deliverdate", "operation": ">=", "value": f"{start:%Y-%m-%d}T00:00:00+08:00", "value_from": "const"},
        {"field": "deliverdate", "operation": "<", "value": f"{end_exclusive:%Y-%m-%d}T00:00:00+08:00", "value_from": "const"},
    ])
    properties = ["entry_id", "billno", "supplier_number", "supplier_name", "material_number",
                  "material_name", "deliverdate", "open_qty"]
    rows = read_complete(query_object_instance, {
        "kn_id": resolve_network_id(kn_id), "ot_id": _OBJECT_TYPES["purchase_order"], "condition": condition, "properties": properties,
    }, _page_rows, page_size=500, max_rows=_MAX_ROWS_PER_DATASET)
    rows.sort(key=lambda row: (row["deliverdate"], row["billno"], str(row["entry_id"])))
    total = sum((Decimal(str(row["open_qty"])) for row in rows), Decimal(0))
    details = rows[offset:offset + limit]
    return {
        "start_date": start_date, "end_date": end_date,
        "line_count": len(rows), "supplier_count": len({row["supplier_number"] for row in rows}),
        "total_open_qty": int(total) if total == total.to_integral_value() else float(total),
        "lines": details, "offset": offset,
        "next_offset": offset + len(details) if offset + len(details) < len(rows) else None,
    }


__all__ = ["KN_ID", "OPERATIONS", "execute_from_bkn_rows", "load_bkn_rows"]
