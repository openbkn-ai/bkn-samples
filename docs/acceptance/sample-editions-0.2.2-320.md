# OpenBKN 0.2.2 edition installation acceptance (#320)

Twelve fixed sample packages passed installation on all three editions (36
installations). The exact package digest for each sample is in
[sample-editions-0.2.2-320.json](sample-editions-0.2.2-320.json); identical bytes
were used on each edition. Package source is
`69ac559917dda217d6202a4a76f9181c3786ab59`.

| Target | Installed | Published metrics | Owned toolboxes | Published platform Skills | Published sample apps |
| --- | --- | --- | --- | --- | --- |
| Enterprise, localhost:8081 | 12/12 | 21 | 12 | 22 | 6 |
| Professional, localhost:8082 | 12/12 | 21 | 12 | 22 | 0 |
| Community, localhost:8083 | 12/12 | 0 | 0 | 0 | 0 |

All recorded standard hook checks passed. All twelve packages have matching
object-type and relation counts across the three targets. Manufacturing retains
38 resource bindings, two dataset bindings and 40 live-object queries per
language on Community. Community installation receipts have empty toolboxes and
Skills and name the skipped Professional components.

The Community instance was a fresh installation with `state=trial` and
`activated=false`; object-metric capabilities, Execution Factory toolbox and
Workshop endpoints all returned 404. Both Community Supply Chain packages
installed successfully under the conditions reported in #320. Professional's
object metrics are available while Workshop returns 404; its supported
computation/execution capabilities installed and the apps were explicitly
skipped. Enterprise published the control tower and kit scheduling apps and the
manufacturing apps, including their component packages.

## Environment and fixed-package checks

- The three arm64 kind instances ran serially. Existing Enterprise target
  samples were backed up and uninstalled through the installer before installing
  the candidates, with explicit user approval. Other apps and Order Basics were
  preserved. Professional had only Supply Chain installed initially; it was
  backed up before standard uninstall/reinstall. Other Professional samples and
  all Community samples were fresh installations.
- Sample service for all targets:
  `swr.cn-east-3.myhuaweicloud.com/openbkn-ai/bkn-sample-studio:0.2.2-main.20261129072053.sha79219f3-arm64`.
  Professional's old `sha72394a5` service rejected the control tower package
  because it lacks Workshop component/metric adapters. With explicit user
  approval it was updated to the Enterprise-tested sample service; other
  Professional platform components were unchanged.
- Fresh Enterprise installation exposed two sample defects, fixed before the
  successful package set: metrics must be validated before publication, and
  the control tower YAML date must be quoted for JSON submission.
- Community used the fixed main component Chart versions resolved by the
  deployment tools. The deployment mirror's MinIO release has no arm64 image;
  this local test used the already available official-source build of the same
  release, `RELEASE.2025-09-07T16-13-09Z`, commit
  `01ce918d8279a20e4706b96a64396146894adee4`, image ID
  `sha256:cc2f71dc7c274f9b1e197abd407b4169bf1a7abedfa776f763d8add5e5b4cc92`.
  Runtime reports linux/arm64. No existing platform data volumes were shared.
- All twelve archives passed integrity and offline-import metadata validation
  for amd64 and arm64 and rejection by a 0.2.0 runtime. Native platform execution
  was arm64 only.
- Installer tests: 456 run, passed with two existing skips. Supply Chain tests:
  Chinese 170 passed, English 143 passed. Official publication validators,
  manifest-index checks, Helm 3 lint and `git diff --check` passed.

## Limits and publication

This verifies fixed offline package installation, the standard hook queries,
source/dataset bindings, resource ownership/counts and published sample apps.
It does not claim browser interaction, LLM question answering, native amd64
execution, full business-function correctness or platform fault injection.
The additional service changes in this branch (disabled component switches,
failure-cause propagation and JSON validation) have local regression coverage;
the deployed service was the pinned `sha79219f3` build, not a new image from this
branch. A final service build still needs its own deployment smoke check.

No Release assets, official catalogs, acceptance receipts for historical
versions or existing published package bytes were modified. Candidate package
acceptance does not publish them: the new service/package releases and immutable
0.2.2 catalog references remain the release step. Order Basics is retired and is
excluded from the twelve-package set; historical recognition/uninstall remain.
