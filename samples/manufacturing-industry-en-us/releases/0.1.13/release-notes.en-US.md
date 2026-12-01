# 0.1.13: Edition-aware sample installation on OpenBKN 0.2.2

The same package supports Community, Professional and Enterprise. Fixes #320, where Community installation failed while registering Execution Factory functions.

- Community keeps sample data, objects, relations and source bindings, skipping object metrics, Execution Factory functions, capability mounts, actions and platform Skill registration and checks.
- Professional installs the declared computation and execution capabilities. When Workshop is absent, apps and their component packages are skipped and the base sample still installs.
- Enterprise also installs any Workshop apps the sample carries. The actual applications and computation capabilities depend on this sample's contents.
- Unsupported capabilities are reported as skipped. Real errors in data, models or supported capabilities remain failures.

Only installation compatibility changes; edition tiers share the same business data. Existing installations use the standard uninstall/install flow, which removes sample-owned data and resources; no in-place migration is provided.

The 0.1.12 business-content notes follow. Fresh installation and business acceptance must be repeated against this new fixed package; earlier evidence does not verify this version.

Data, rule functions, actions and the Machine Scheduling app are the same as in 0.1.11.

- **Objects show by name**: twelve object types whose names are unique now take the name as their display key, in place of the ID: bills of materials, customers, equipment capabilities, inventory locations, maintenance plans, manufacturing sites, operators, production machines, products, routings, suppliers and work centres. A machine now reads "5-axis Mill 3" rather than MACH-MILL-03 in titles, lists and detail panels. The IDs stay the primary keys. Operations, process steps, routing operations, quality specifications, inspection results and shifts keep their IDs, as many of them share a name.
- Upgrading from 0.1.11 means uninstalling 0.1.11 first. The 50 existing bkn-eval answers are unchanged.
