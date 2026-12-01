# 0.1.9: Edition-aware sample installation on OpenBKN 0.2.2

The same package supports Community, Professional and Enterprise. Fixes #320, where Community installation failed while registering Execution Factory functions.

- Community keeps sample data, objects, relations and source bindings, skipping object metrics, Execution Factory functions, capability mounts, actions and platform Skill registration and checks.
- Professional installs the declared computation and execution capabilities. When Workshop is absent, apps and their component packages are skipped and the base sample still installs.
- Enterprise also installs any Workshop apps the sample carries. The actual applications and computation capabilities depend on this sample's contents.
- Unsupported capabilities are reported as skipped. Real errors in data, models or supported capabilities remain failures.

Only installation compatibility changes; edition tiers share the same business data. Existing installations use the standard uninstall/install flow, which removes sample-owned data and resources; no in-place migration is provided.

The 0.1.8 business-content notes follow. Fresh installation and business acceptance must be repeated against this new fixed package; earlier evidence does not verify this version.

Installation, binding, capability registration and verification scripts use optional subprocess diagnostics with operation/resource labels, exit codes and failure reasons. Data, ontology, calculation semantics and receipt protocols are unchanged. Updated installers emit redacted events; older installers retain the original execution path.

This candidate is not yet published or installed. Historical release packages remain unchanged.
