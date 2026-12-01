# 0.1.26: Edition-aware sample installation on OpenBKN 0.2.2

The same package supports Community, Professional and Enterprise. Fixes #320, where Community installation failed while registering Execution Factory functions.

- Community keeps sample data, objects, relations and source bindings, skipping object metrics, Execution Factory functions, capability mounts, actions and platform Skill registration and checks.
- Professional installs the declared computation and execution capabilities. When Workshop is absent, apps and their component packages are skipped and the base sample still installs.
- Enterprise also installs any Workshop apps the sample carries. The actual applications and computation capabilities depend on this sample's contents.
- Unsupported capabilities are reported as skipped. Real errors in data, models or supported capabilities remain failures.

Only installation compatibility changes; edition tiers share the same business data. Existing installations use the standard uninstall/install flow, which removes sample-owned data and resources; no in-place migration is provided.

The 0.1.25 business-content notes follow. Fresh installation and business acceptance must be repeated against this new fixed package; earlier evidence does not verify this version.

Based on 0.1.24. Business data, objects, relations, actions and the Kit Scheduling app are unchanged.

**Actions such as "Adjust Kit Schedule Plan" complete**: when Workshop applies a scenario, or an action runs in a conversation, the functions read the BOM, stock and purchase requests page by page with the cursor the query service returns instead of an offset. These hold more than 10,000 records; the second page used to be refused, so the action failed and no plan was written. All records are now read. 0.1.24 fixed the kit checks on the page; this version fixes the same issue for actions and conversations. The calculations are unchanged.

Existing installations keep their version; changing versions follows the standard uninstall/install flow, which removes sample-owned data and resources. No in-place migration is provided.
