# 0.1.6: Edition-aware sample installation on OpenBKN 0.2.2

The same package supports Community, Professional and Enterprise. Fixes #320, where Community installation failed while registering Execution Factory functions.

- Community keeps sample data, objects, relations and source bindings, skipping object metrics, Execution Factory functions, capability mounts, actions and platform Skill registration and checks.
- Professional installs the declared computation and execution capabilities. When Workshop is absent, apps and their component packages are skipped and the base sample still installs.
- Enterprise also installs any Workshop apps the sample carries. The actual applications and computation capabilities depend on this sample's contents.
- Unsupported capabilities are reported as skipped. Real errors in data, models or supported capabilities remain failures.

Only installation compatibility changes; edition tiers share the same business data. Existing installations use the standard uninstall/install flow, which removes sample-owned data and resources; no in-place migration is provided.

The 0.1.5 business-content notes follow. Fresh installation and business acceptance must be repeated against this new fixed package; earlier evidence does not verify this version.

Based on 0.1.4. The three calculations (inventory as of a date, order allocation and replenishment, and recall control assessment) analyse the network without changing any object, so they are mounted on the knowledge network as functions again instead of running as tool actions, and the 0.1.4 tool actions are removed. The Agent calls them with Context Loader `execute_tool`, and platform verification now requires each enabled function to be mounted on the network. Objects, relations, business data, calculation logic and the business scope of the Skills are unchanged. It keeps the 0.1.4 fix to the experience card on stock that cannot be determined (Q-41), which now gives root causes.

Requires OpenBKN 0.2.2 or later.

Existing installations keep their version. To change versions, uninstall and install as usual; uninstalling removes the sample data and owned resources. No in-place migration is provided.
