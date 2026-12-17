# 0.1.33: Edition-aware sample installation on OpenBKN 0.2.2

The same package supports Community, Professional and Enterprise. Fixes #320, where Community installation failed while registering Execution Factory functions.

- Community keeps sample data, objects, relations and source bindings, skipping object metrics, Execution Factory functions, capability mounts, actions and platform Skill registration and checks.
- Professional installs the declared computation and execution capabilities. When Workshop is absent, apps and their component packages are skipped and the base sample still installs.
- Enterprise also installs any Workshop apps the sample carries. The actual applications and computation capabilities depend on this sample's contents.
- Metrics follow the 0.2.2 lifecycle: validate before publishing, reusing validated or published versions on retry.
- The control tower default date is a quoted string so its YAML draft can be submitted as JSON.
- Unsupported capabilities are reported as skipped. Real errors in data, models or supported capabilities remain failures.

Only installation compatibility changes; edition tiers share the same business data. Existing installations use the standard uninstall/install flow, which removes sample-owned data and resources; no in-place migration is provided.

The 0.1.32 business-content notes follow. Fresh installation and business acceptance must be repeated against this new fixed package; earlier evidence does not verify this version.

Based on 0.1.31. Business data, objects, relations, actions, functions and object metrics are unchanged.

**Control tower app**: a new Workshop app, 供应链决策智能控制塔, with 8 pages for the risk overview, the supply-demand chain, order delivery countdowns and delay ripple simulation, and 4 chat assistants. The pages run the date change and alert actions 0.1.31 added, and the order countdown recalculates with the approved dates in the date change orders. The pages draw with 6 custom components; their packages are in `workshop/components/` and are uploaded into the app on installation. The app needs the enterprise edition (Workshop); on a platform without Workshop the sample installs without it.

**Metric cards**: the app's metric cards show the 0.1.31 object metrics. The platform gives each metric a new ID, and the installer binds the app's metrics to this installation's by metric code. This needs a sample service supporting `sample.workshop-metrics`; a service without it rejects the version before downloading.

Existing installations keep their version; changing versions follows the standard uninstall/install flow, which removes sample-owned data and resources. No in-place migration is provided.
