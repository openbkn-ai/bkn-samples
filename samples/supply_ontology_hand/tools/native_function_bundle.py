"""Build the self-contained OpenBKN native Function payload.

The Foundry Function Runtime executes an ``@tool`` entrypoint in an isolated
sandbox. This builder packages the planning calculations and uses the OSDK
for calculation and purchase queries, including runs outside an MCP session.
"""

from __future__ import annotations

import base64
import io
import textwrap
import zipfile
from pathlib import Path


TOOLS = Path(__file__).resolve().parent


ENTRY_SOURCE = r'''
from sandbox_sdk import tool
from bkn_osdk import kn
from managed_execution import execute_from_bkn_rows, load_bkn_rows, resolve_network_id

@tool
def supply_function(
    products: list | None = None, demands: list | None = None,
    substitute_enabled: bool | None = None, warehouse_scope: str | None = None,
    need_by: str | None = None, chase_overdue_po: bool | None = None,
    reserve_signed_backlog: bool | None = None, use_finished_goods: bool | None = None,
    business_date: str | None = None, kn_id: str | None = None,
) -> dict:
    """Run the fixed calculation with facts the Function reads itself."""
    # An action sends every declared input; an empty string means "not set" (e.g. no need_by).
    params = {key: value for key, value in locals().items() if key != "kn_id" and value is not None and value != ""}
    network_id = resolve_network_id(kn_id)
    rows = load_bkn_rows(_FIXED_OPERATION, kn.query_object_instance, params, kn_id=network_id)
    result = execute_from_bkn_rows(_FIXED_OPERATION, rows, params)
    result["data_source"] = {"knowledge_network_id": network_id,
                             "loaded_rows": {name: len(items) for name, items in rows.items()}}
    return result
'''

KIT_ENTRY_SOURCE = r'''
from sandbox_sdk import bkn, tool
import bkn_osdk
from kit_schedule import OT_PLAN, schedule
from managed_execution import resolve_network_id

@tool
def kit_schedule(
    bill_no: str | None = None, product_code: str | None = None, line_code: str | None = None,
    planned_start: str | None = None, planned_finish: str | None = None, plan_status: str | None = None,
    source_scenario: str | None = None, planner: str | None = None, plan_id: str | None = None,
    kn_id: str | None = None,
) -> dict:
    """Create, reschedule or cancel one kit-schedule plan and record its kit check."""
    params = {key: value for key, value in locals().items() if key != "kn_id" and value is not None}
    network_id = resolve_network_id(kn_id)
    definition = bkn_osdk.call(f"/api/bkn-backend/v1/knowledge-networks/{network_id}/object-types/{OT_PLAN}")
    entries = definition.get("entries") if isinstance(definition, dict) else None
    resource = ((entries[0] if entries else definition) or {}).get("data_source", {}).get("id")
    if not resource:
        raise ValueError("kit-schedule plan object has no dataset")

    def write(plan_id: str, row: dict):
        return bkn_osdk.call(f"/api/vega-backend/v1/resources/{resource}/data/{plan_id}", method="PUT", body=row)

    return schedule(params, bkn.query_object_instance, write, kn_id=network_id)
'''


RULE_ENTRY_SOURCE = r'''
from sandbox_sdk import bkn, tool
import bkn_osdk
import schedule_rules

@tool
def schedule_rule(tasks: list | None = None, scenario: dict | None = None, mode: str | None = None,
                  task: dict | None = None, locale: str | None = None, query: dict | None = None,
                  kn_id: str | None = None) -> dict:
    """Check schedule-Gantt tasks (kit-schedule plans), or with mode "detail" explain one task as a table."""
    # The tasks already carry the scenario's changes; the edits only say which ones moved.
    # The SDK reader only inside a conversation: touching it elsewhere leaves a directory in the shared workspace.
    read = schedule_rules.tool_query(bkn.query_object_instance if schedule_rules.in_conversation(bkn) else None,
                                     bkn_osdk.call)
    if _FIXED_OPERATION == "kit_check_rule" and mode == "detail":
        return schedule_rules.kit_check_detail(task, read, scenario=scenario, locale=locale, page=query, kn_id=kn_id)
    if _FIXED_OPERATION == "kit_check_rule":
        return schedule_rules.kit_check(tasks, read, scenario=scenario, locale=locale, kn_id=kn_id)
    return schedule_rules.line_check(tasks, read, kn_id=kn_id)
'''

CHANGE_ENTRY_SOURCE = r'''
from sandbox_sdk import tool
import bkn_osdk
from date_change import OT_CHANGE, record_change
from managed_execution import resolve_network_id

@tool
def date_change(
    form_type: str | None = None, object_type: str | None = None, object_key: str | None = None,
    item_code: str | None = None, object_name: str | None = None, extra: str | None = None,
    field: str | None = None, old_value: str | None = None, new_value: str | None = None,
    reason: str | None = None, applicant: str | None = None, qty: float | None = None, done_qty: float | None = None,
    kn_id: str | None = None,
) -> dict:
    """Approve one date change request and write it into the date change order."""
    params = {key: value for key, value in locals().items() if key != "kn_id" and value is not None}
    network_id = resolve_network_id(kn_id)
    definition = bkn_osdk.call(f"/api/bkn-backend/v1/knowledge-networks/{network_id}/object-types/{OT_CHANGE}")
    entries = definition.get("entries") if isinstance(definition, dict) else None
    resource = ((entries[0] if entries else definition) or {}).get("data_source", {}).get("id")
    if not resource:
        raise ValueError("date change order object has no dataset")

    def write(change_id: str, row: dict):
        return bkn_osdk.call(f"/api/vega-backend/v1/resources/{resource}/data/{change_id}", method="PUT", body=row)

    return record_change(params, write)
'''


ALERT_ENTRY_SOURCE = r'''
from sandbox_sdk import tool
from date_change import alert_notice

@tool
def alert_notice_tool(
    to: str | None = None, alert_type: str | None = None, object_type: str | None = None,
    object_key: str | None = None, object_name: str | None = None, extra: str | None = None, note: str | None = None,
) -> dict:
    """Record one alert notice; the sample sends no mail."""
    return alert_notice({key: value for key, value in locals().items() if value is not None})
'''

PURCHASE_TRANSIT_ENTRY_SOURCE = r'''
from sandbox_sdk import tool
from bkn_osdk import kn
from managed_execution import purchase_transit_details

@tool
def purchase_transit_query(date: str | None = None, start_date: str | None = None,
                           end_date: str | None = None, offset: int = 0, limit: int = 50, kn_id: str | None = None) -> dict:
    """Query currently in-transit PO lines by scheduled delivery date."""
    return purchase_transit_details(kn.query_object_instance, delivery_date=date,
                                    start_date=start_date, end_date=end_date, offset=offset, limit=limit, kn_id=kn_id)
'''

ENTRIES = {"kit_schedule": KIT_ENTRY_SOURCE, "date_change": CHANGE_ENTRY_SOURCE, "alert_notice": ALERT_ENTRY_SOURCE,
           "purchase_transit_query": PURCHASE_TRANSIT_ENTRY_SOURCE}


def _archive_source() -> str:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for file_path in sorted((TOOLS / "fn").rglob("*.py")):
            archive.write(file_path, file_path.relative_to(TOOLS))
        archive.write(TOOLS / "managed_execution.py", "managed_execution.py")
        archive.write(TOOLS / "kit_schedule.py", "kit_schedule.py")
        archive.write(TOOLS / "schedule_rules.py", "schedule_rules.py")
        archive.write(TOOLS / "date_change.py", "date_change.py")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def build_native_function_code(*, fixed_operation: str) -> str:
    """Return Foundry-compatible Function code fixed to one operation."""
    bootstrap = textwrap.dedent(
        f'''\
        import base64
        import io
        import sys
        import tempfile
        import zipfile

        _SUPPLY_SOURCE = {_archive_source()!r}
        _FIXED_OPERATION = {fixed_operation!r}
        root = tempfile.mkdtemp(prefix="supply_native_function_")
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(_SUPPLY_SOURCE))) as archive:
            archive.extractall(root)
        sys.path.insert(0, root)
        '''
    )
    entry = ENTRIES.get(fixed_operation) or (RULE_ENTRY_SOURCE if fixed_operation.endswith("_rule") else ENTRY_SOURCE)
    return bootstrap + "\n" + textwrap.dedent(entry).lstrip()
