"""Exercise both app exports against the packaged engine and actual sample rows."""
import csv
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from installer import workshop_apps
from installer.remote_bundle import check_platform_version

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
KIND = "x-openbkn.resourceSchedulingGantt"


class MachineAppTest(unittest.TestCase):
    def test_machine_platform_range(self):
        for locale in ("zh-cn", "en-us"):
            folder = SAMPLES / ("manufacturing-industry-" + locale)
            current = json.loads((folder / "sample.yaml").read_text())["spec"]["platformVersion"]
            previous = json.loads((folder / "releases/0.1.13/sample.json").read_text())["spec"]["requires"]["platformVersion"]
            with self.subTest(locale=locale):
                check_platform_version("0.2.2", previous)
                check_platform_version("0.3.0", current)
                with self.assertRaises(ValueError):
                    check_platform_version("0.2.2", current)
                with self.assertRaises(ValueError):
                    check_platform_version("0.4.0", current)

    def test_both_exports(self):
        for locale in ("zh-cn", "en-us"):
            with self.subTest(locale=locale):
                folder = SAMPLES / ("manufacturing-industry-" + locale)
                spec = workshop_apps.load(folder / "workshop/apps/machine-scheduling.app.yaml")
                types = workshop_apps.component_types(folder)
                self.assertEqual(workshop_apps.validate(spec, folder.name.replace("-", "_"), types), [])
                self.assertNotIn("scheduleModel", spec)
                cells = spec["pages"][0]["regions"]["cells"]
                self.assertNotIn("scheduleGantt", [cell["type"] for cell in cells])
                plans = [cell["config"] for cell in cells if cell["type"] == KIND]
                self.assertEqual(len(plans), 2)
                self.assertEqual(len(list(workshop_apps.rule_refs(spec))), 4)
                sources = {source["id"]: source for source in spec["sources"]}
                rows = {}
                for key, source in sources.items():
                    with (folder / "data" / (source["objectType"] + ".csv")).open() as f:
                        rows[key] = [dict(row, _object={"id": row[source["key"]]}) for row in csv.DictReader(f)]
                for plan, other in [plans, plans[::-1]]:
                    self.assertEqual(plan["calendarSource"], other["source"])
                    self.assertEqual(plan["lineSource"], other["lineSource"])
                    self.assertTrue(plan["exclusive"])
                    change = sources[plan["source"]]["operations"][0]
                    self.assertEqual(change["id"], plan["adjustOperation"])
                    self.assertEqual({effect["field"] for effect in change["effects"]},
                                     {plan["start"], plan["end"]} | (set() if plan.get("fixedResource") else {plan["resourceKey"]}))
                self.assertTrue(plans[1]["fixedResource"])
                self.assertEqual(sources[plans[0]["source"]]["follows"][0]["gapDays"], 1)
                if shutil.which("node"):
                    # Declare ESM for the test copy without changing the uploaded package.
                    with tempfile.TemporaryDirectory() as tmp:
                        module = shutil.copytree(types[KIND], Path(tmp) / "component")
                        (module / "package.json").write_text('{"type":"module"}', encoding="utf-8")
                        subprocess.run(["node", "--input-type=module", "-e", ENGINE],
                                       cwd=module, input=json.dumps([plans, rows]), text=True, check=True)


ENGINE = """
import fs from 'node:fs';
import assert from 'node:assert/strict';
globalThis.HTMLElement = class {};
const {scheduleModel,checkSlot}=await import('./engine.js');
const {poolFor}=await import('./pool.js');
const {stamp,endOf}=await import('./shared.js');
const [[op,repair],rows]=JSON.parse(fs.readFileSync(0,'utf8'));
function model(c){
  const data={rows:rows[c.source],lines:{rows:rows[c.lineSource]},calendar:{rows:rows[c.calendarSource]}};
  const m=scheduleModel(data,c);
  poolFor(m.tasks,null,c);
  assert.equal(m.groups.size,11);
  assert.ok(m.tasks.every(t=>t.knownTiming && m.groups.has(t.resource)));
  return m;
}
const machine='MACH-MILL-04';
const production=model(op);
assert.equal(production.tasks.filter(t=>t.done).length,105);
const step=production.tasks.find(t=>t.key==='OP-2703-09-10');
assert.ok(checkSlot(production.groups.get(machine),step.id,stamp('2027-03-10'),endOf('2027-03-10')).some(s=>s.includes('MWO-042')));
function blocked(){
  const maintenance=model(repair);
  const order=maintenance.tasks.find(t=>t.key==='MWO-042');
  return checkSlot(maintenance.groups.get(machine),order.id,step.start,step.end);
}
assert.ok(blocked().some(s=>s.includes(step.key)));
step.row[op.resourceKey]='MACH-MILL-01';
assert.deepEqual(blocked(),[]);
"""
