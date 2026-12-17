# Shared-database offline delivery follow-up

The five candidates tracked in [#173](https://github.com/openbkn-ai/bkn-samples/issues/173) were prepared for the 0.2.0 delivery plan. Use the fixed versions in the [0.2.2 catalog](../../catalogs/0.2.2/catalog.json) for the remaining acceptance work.

| Sample | Candidate in #173 | 0.2.2 replacement and verification |
| --- | --- | --- |
| Order Basics | 0.1.3 | Retired. Historical recognition and uninstall remain supported. |
| Supply Chain | 0.1.7 | [0.1.33](../../samples/supply_ontology_hand/releases/0.1.33/verification.json) |
| Supply Chain EN | 0.1.2 | [0.1.26](../../samples/supply_ontology_en/releases/0.1.26/verification.json) |
| World Cup | 0.1.3 | [0.1.9](../../samples/world-cup/releases/0.1.9/verification.json) |
| World Cup EN | 0.1.1 | [0.1.5](../../samples/world-cup-en/releases/0.1.5/verification.json) |

Each of the four replacement versions has a published `package.tar.gz`. The downloaded archive for each version matched both the manifest and verification record digests. All four passed the local offline importer with platform version 0.2.2 and the arm64 shared-database runtime. The [three-edition acceptance run](sample-editions-0.2.2-320.md) verified fixed-package installation, standard hooks, live-object queries, and supported resource ownership. The [offline procedure](../offline-installation.md) defines the broader disconnected lifecycle.

The verification records still show retries with the same artifacts and uninstall without the package or catalog as unverified. Run those checks for each exact package on an isolated 0.2.2 environment with external access blocked and sample-specific image caches removed. Keep a second sample installed during uninstall and verify its resources afterward. Exercise an unavailable internal service and confirm that the operation ends in a retryable state. Record results against the published digests and preserve historical assets.
