# OpenBKN 0.2.2 sample edition compatibility (#320)

Source samples still listed in `tools/publication/candidates-0.2.2.json` share one
package per sample across Community, Professional and Enterprise. Order Basics
remains excluded from 0.2.2. Earlier product catalogs and published artifacts
are immutable.

| Component | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| Data, objects, relations, source and dataset bindings | Install | Install | Install |
| Declared object metrics, functions, mounts, actions and platform Skills | Skip installation and checks | Install | Install |
| Bundled Workshop apps and component packages | Skip | Skip | Install |

Components not declared by a sample are not added. Manufacturing's scheduling
datasets belong to the data layer and must remain bound on Community. Workshop
is checked separately from object metrics: a Professional platform without
Workshop must retain its Professional capabilities.

The runtime passes the effective component switches and edition to both hooks.
Supply Chain and World Cup also honor explicit disabled component switches in
their installation and verification steps. Unsupported capabilities produce
skip diagnostics; base-data checks still run. Workshop availability is checked
before resolving app dependencies. A failed supported component remains a
failure, with a bounded, redacted subprocess cause in the installation record.

`requires.capabilities` describes installer adapters, not the target platform's
license inventory. Keep those requirements so older sample services cannot
silently accept packages they cannot process. The runtime currently uses the
object-metrics capability route to identify Community, and Workshop availability
to decide whether apps can be installed. Timeouts and authentication failures
are not interpreted as absent Workshop.

## Release checklist

Changing only the sample service does not fix the published 0.1.30 Supply Chain
package: its hook ignores the edition and component switches. Rebuild all twelve
new versions from the fixed source and deploy the matching sample service.

1. Run the installer regression suite and publication/manifest validators.
2. Build the fixed candidate set; check archive integrity and offline import on
   both architecture metadata paths. These checks do not run a platform install.
3. Install the exact packages on 0.2.2 Community (including unactivated/trial),
   Professional and Enterprise. Confirm data and bindings on every tier, absent
   function/Skill/metric calls on Community, no Workshop mutations on Professional,
   and published apps with current function/metric bindings on Enterprise.
4. Exercise retry, uninstall and reinstall. Confirm a real supported-capability
   failure is visible and that its cause is retained without credentials.
5. Only after fixed-package platform acceptance, publish the same archives with
   new manifests and genuine verification evidence, then update the 0.2.2 catalog
   to their immutable references. Do not overwrite old packages or reuse their
   acceptance receipts. Do not change the 0.2.0/0.2.1 catalogs.

Component upgrades and in-place sample migration are outside this release fix.

## Fixed-package result

All twelve candidates passed on Community, Professional and Enterprise using
identical package bytes (36 installations). See the [acceptance record](acceptance/sample-editions-0.2.2-320.md)
for exact digests, resource counts, deployment prerequisites and limits. New
service/package publication and catalog promotion are still pending.
