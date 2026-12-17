import base64
import io
import sys
import tempfile
import zipfile

_SUPPLY_SOURCE = '__SOURCE_ARCHIVE__'
_FIXED_OPERATION = 'kit_check_rule'
root = tempfile.mkdtemp(prefix="supply_native_function_")
with zipfile.ZipFile(io.BytesIO(base64.b64decode(_SUPPLY_SOURCE))) as archive:
    archive.extractall(root)
sys.path.insert(0, root)

from sandbox_sdk import bkn, tool
import bkn_osdk
import schedule_rules

@tool
def schedule_rule(tasks: list | None = None, scenario: dict | None = None, mode: str | None = None,
                  task: dict | None = None, locale: str | None = None, query: dict | None = None) -> dict:
    """Check schedule-Gantt tasks (kit-schedule plans), or with mode "detail" explain one task as a table."""
    # The tasks already carry the scenario's changes; the edits only say which ones moved.
    # The SDK reader only inside a conversation: touching it elsewhere leaves a directory in the shared workspace.
    read = schedule_rules.tool_query(bkn.query_object_instance if schedule_rules.in_conversation(bkn) else None,
                                     bkn_osdk.call)
    raw=read
    def read(**kw):
        if kw.get('ot_id')=='supply_ontology_hand_kitplan':kw['ot_id']='sh_trial_booking'
        return raw(**kw)
    if _FIXED_OPERATION == "kit_check_rule" and mode == "detail":
        return schedule_rules.kit_check_detail(task, read, scenario=scenario, locale=locale, page=query)
    if _FIXED_OPERATION == "kit_check_rule":
        return schedule_rules.kit_check(tasks, read, scenario=scenario, locale=locale)
    return schedule_rules.line_check(tasks, read)
