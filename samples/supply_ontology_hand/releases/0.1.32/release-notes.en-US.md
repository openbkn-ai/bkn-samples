# 0.1.32: The supply chain control tower app comes with the sample

Based on 0.1.31. Business data, objects, relations, actions, functions and object metrics are unchanged.

**Control tower app**: a new Workshop app, 供应链决策智能控制塔, with 8 pages for the risk overview, the supply-demand chain, order delivery countdowns and delay ripple simulation, and 4 chat assistants. The pages run the date change and alert actions 0.1.31 added, and the order countdown recalculates with the approved dates in the date change orders. The pages draw with 6 custom components; their packages are in `workshop/components/` and are uploaded into the app on installation. The app needs the enterprise edition (Workshop); on a platform without Workshop the sample installs without it.

**Metric cards**: the app's metric cards show the 0.1.31 object metrics. The platform gives each metric a new ID, and the installer binds the app's metrics to this installation's by metric code. This needs a sample service supporting `sample.workshop-metrics`; a service without it rejects the version before downloading.

Existing installations keep their version; changing versions follows the standard uninstall/install flow, which removes sample-owned data and resources. No in-place migration is provided.
