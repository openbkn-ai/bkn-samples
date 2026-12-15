# Workshop apps in a sample

A sample can bring Workshop apps that open on its own knowledge network right after installation. The same file is how an app moves to a customer environment: export it from the app list, import it there.

## What an app file is

An app file (`<name>.app.yaml`) is the app's draft exactly as the app list exports it.

- `dependencies.knowledgeNetwork` names the network the app is built on.
- `sources[].objectType`, action IDs (`…operations[].action.id`) and field names point at that network's object types, actions and properties by ID.
- Rule functions (`programRuleTools[]` and `resourceRuleTools[]`) name their function by `tool.boxName` (toolbox name) and `tool.toolName` (function name). An export also carries `tool.box` / `tool.tool`, the IDs in the environment it came from. They are not used elsewhere: Workshop calls the function of the same toolbox and function name when the IDs are not found there.
- `app.id` is the exported app's ID. Importing or installing gives the new app its own.
- `components[]` lists the custom components the pages draw with: each `type` (`x-<prefix>.<name>`) and the `package` that draws it. Workshop keeps a package by the SHA-256 of its files, so the same files have the same package ID in every environment. The app list's export carries only this file, not the packages. A sample's app file may leave `package` out; installing writes in the ID the upload gets.
- Metric cards and chart series name an object metric by `metric: { id, version }`. The platform gives every metric it creates a new ID, so the ID is wrong in another environment; a metric's `code` is unique in a network and stays the same.

## Adding an app to a sample

1. Install the sample, and build the app in Workshop on the sample's knowledge network, using the project and resource scheduling components for scheduling apps.
2. In the app list, export it.
3. Save the file as `samples/<sample>/workshop/apps/<name>.app.yaml`. The installer accepts an export as it is. Keeping the repository copy free of environment IDs is tidier: delete `app.id` and the `box` / `tool` lines.
4. A sample in another language gets its own app, built on that sample's network with copy in that language.
5. If the app draws with custom components, put each package in `samples/<sample>/workshop/components/<folder>/`: the package's files with `manifest.json` at the top. `workshop pull` writes them that way into the project's `components/`, so the folders can be copied over. A component that is built (bundling three.js, for example) does not commit its build: keep the source in `workshop/component-sources/<folder>/` with `package.json` (its `build` script writes the package files to `dist/`) and `package-lock.json`, keep only `manifest.json` and the other files in the package folder, and delete the `package` line from the app file. Building a candidate runs `npm ci --ignore-scripts` and `npm run build` in a scratch folder and puts the files in `dist/` into the package folder.
6. If the app shows object metrics, put each metric's definition (as `bkn pull` writes it) in `samples/<sample>/kn/object_metrics/<code>.json` and keep its exported `id`: it is the sample's name for the metric, and the app file's `metric.id` keeps naming it. The sample's platform install step creates and publishes the metrics.

The installer checks every file:

- `apiVersion` is `workshop.openbkn.ai/v1`;
- the app has a name of at most 128 characters;
- `dependencies.knowledgeNetwork.id` is the sample's knowledge network;
- there is at least one page;
- every rule function has `boxName` and `toolName`;
- every component in `components[]` has a package folder in `workshop/components/` whose `manifest.json` gives that `type`; no two folders give the same type, and each packs to at most 5 MiB;
- every `metric.id` is the `id` of a definition in `kn/object_metrics/`.

Building a candidate also checks that every source folder has `package.json` and `package-lock.json`, that its build succeeds and writes files to `dist/`, and that none of them is already tracked.

Two apps of one sample cannot share a name.

## Installation and removal

- Packages carry the `workshop/` folder and declare the capability `sample.workshop-apps`, `sample.workshop-components` when they bring component packages, and `sample.workshop-metrics` when their apps show object metrics; a sample service without them rejects the package before downloading.
- After the platform checks pass, the installer:
  1. looks each rule function up by toolbox name and function name, only in the toolboxes this installation created, and writes their IDs in; if one is missing, the installation fails before any app is created, and the error names the missing functions. It turns each `metric.id` into the metric's `code` by the definitions in `kn/object_metrics/`, looks the code up among the published metrics of the sample's network and writes that metric's ID and version in; a missing metric also fails the installation before any app is created, and the error names the missing metrics;
  2. creates each app on the sample's network with the file as its draft;
  3. uploads into it, as zips, the component packages it draws with; where the file names no package ID, or another one than Workshop answers, it saves the draft with the answered ID;
  4. publishes it, so its pages open from the app list;
  5. keeps the app IDs in the installation record (`workshopApps`), written after every change.
- Installing again, or retrying a failed installation, first deletes the recorded apps and any app of the same name on the sample's network, then creates them again.
- Uninstalling deletes the recorded apps first, then the knowledge network they are built on. Component packages stay stored: Workshop has no way to delete one, and an app elsewhere may draw with the same package.
- The installing administrator needs permission to create Workshop apps.
- Workshop is part of the enterprise edition. On a platform without it, every Workshop route answers 404. The installer then installs the sample without its apps, and diagnostics record the skipped step.

## Reusing an app in a customer environment (for FDEs)

### 1. Export

In the app list, open the app's menu and export it. You get the draft as `<app id>.app.yaml`. A sample's app is also in the sample repository under `workshop/apps/`.

### 2. Prepare the customer environment

The app reads and writes only what its file names. Before importing, the customer environment needs:

- **A knowledge network with the same IDs.** Each `sources[].objectType`, with the properties the app uses (look for `field`, `start`, `resourceKey`, `taskName`, `target`, `pairs` and the like), must exist under the same ID. For the supply app this is the forecast, plan, production line and line stoppage object types, plus product for the line check. Installing the sample gives you all of them; on a customer's own network, create or map them first.
- **The actions the app runs.** These are the `action.id` values under `operations`, for example `<network>_kitplan_create` and `<network>_kitplan_adjust` for the supply app. Each must exist on that network with the parameters the file maps.
- **The rule functions.** Each must be mounted in a toolbox whose name is the file's `boxName` and enabled under the file's `toolName`, for example `供应链原生计算函数` / `齐套检查` and `产线可生产` (zh) or `Supply_EN_Functions` / `Kit_Check` and `Line_Can_Build` (en). A function that cannot be found shows as "could not check" on the page, and the scenario cannot be applied.

### 3. Import

1. In the app list, choose **Import** and pick the file.
2. Workshop matches `dependencies.knowledgeNetwork` to a network you can see: by ID, then by name. It checks the object types and actions against that network, and creates a new draft app.
3. Change the name in the file first if an app of that name is already there, so the copy is easy to tell apart.
4. Open the draft from the builder's preview, or publish it so business users can open its pages.

The sample installer resolves functions by name and uploads component packages. For a manual import, verify package availability and function bindings in the destination environment.

### 4. Fit it to the customer's data

- **Different network or object type IDs:** edit the file before importing. Change `dependencies.knowledgeNetwork.id`, every `objectType`, and the action IDs. Keep field names in step with the customer's properties.
- **Different status values** (for example a cancelled or closed status): change the values in `where`, `finishedValue`, `active` and the `classify` cases together. The page's derived sets, such as the unscheduled demand, depend on them matching.
- **Different labels and language:** page titles, layer labels and computed field labels are plain text in the file. Translate them together with the classify values that filters compare against.
- If a toolbox or function is renamed, update its reference under `resourceRuleTools`.

### Supply chain · Kit Scheduling

Both versions of `kit-schedule.app.yaml` have a delivery view and a line scheduling view. The separate Chinese `schedule.app.yaml` includes the approval workflow.

1. Select forecast `YCD2026100200000061` and check for six products. Select product `U00-000151` on that forecast. An unscheduled product has no matching active plan. Material availability and delivery risk still need assessment.
2. In Production Line view, select a pending demand and choose a line and dates. Check capability, parallel capacity, downtime and kit readiness. Other bookings continue to consume capacity.
3. Use Create plan for new bookings or Adjust plan for existing ones. Resolve conflicts before adding a change. Compare dates against demand in the first view. Adoption writes back. Discard training changes.

### Manufacturing: Machine Scheduling

The manufacturing samples bring one app each, `workshop/apps/machine-scheduling.app.yaml`: **机台排产** on `manufacturing_industry_zh_cn` and **Machine Scheduling** on `manufacturing_industry_en_us`. It schedules operations and maintenance work orders on production machines and changes those objects directly, so it has a single page and no plan records.

What the customer environment needs, by ID:

- **Scheduled objects:** `manufacturing_operations` (dates `planned_start_date` / `planned_end_date`, machine `planned_machine_id`, `status`, `production_order_id`, `operation_name`, `predecessor_operation_id`) and `maintenance_work_orders` (`planned_start_date` / `planned_end_date`, `machine_id`, `planned_date` as the due date, `status`, `maintenance_plan_id`).
- **Resources and lookups:** `production_machines` (`machine_name`, `work_center_id`), `work_centers` (`work_center_name`), `production_orders` (`due_date`, the operations' target) and `maintenance_plans` (`plan_name`, shown in the maintenance editor), with the relations the file names: the operation's production order and predecessor operation, the machine's work center, the maintenance order's plan.
- **Actions:** `<network>_adjust_operation_schedule` (operation, planned machine, start, end) and `<network>_adjust_maintenance_work_order` (maintenance order, start, end). A maintenance order moves only in time; it stays on its machine's row.
- **Rule functions,** in toolbox `制造业排程规则` (zh) or `Manufacturing_Schedule_Rules` (en): `工单齐套` / `Work_Order_Kit`, `设备能力` / `Machine_Capability`, `人员资质与班次` / `Operator_Qualification_And_Shift`, `换型提示` / `Changeover`. They read the network's material, capability, roster and routing objects themselves; a customer network needs the same object types for them, or functions of its own under these names. On the page the English rules are labelled Work order kit, Machine capability, Operator qualification and shift and Changeover; the label is `name`, the function is `tool.toolName`.

#### Rehearse a machine conflict

1. Both Resource Scheduling Gantt views share a scenario and the same exclusive machines. Operations block maintenance and vice versa. The finished status is `completed` in English and `已完成` in Chinese.
2. Set the base date to 2027-03-01. In the lower view extend maintenance order `MWO-042` through March 14. Its machine is fixed. Operation `OP-2703-09-10` blocks the change on Mill 4. Close the trial.
3. Select that operation in the upper view. Mill 4 has suspended milling capability. Keep March 13–14 and select `MACH-MILL-01`. Review the kit, capability and staffing results. Acknowledge the changeover advisory and add the move to the scenario.
4. Retry the maintenance change. Mill 4 is now free for those dates. Check the order due date, successive operations and the two date fields on the maintenance change. Discard training changes. Recheck occupancy and permissions before adoption.
