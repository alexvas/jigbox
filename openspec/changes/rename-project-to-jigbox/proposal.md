# Proposal

## Why

The author is the only user and wants a shorter, consistent product name: Jigbox. Rename the repository and all product-owned docker-constructor / pi-cli identifiers in one breaking cutover, without maintaining migration or compatibility machinery.

## What Changes

- **BREAKING**: use `jigbox.toml`, `jigbox.local.toml`, `jigbox.local.example.toml`, executable `docker/jigbox.py`, and importable `docker.jigbox_cli`; remove old branded entry points and configuration discovery.
- **BREAKING**: use `jigbox:latest`, `/run/jigbox/`, `/usr/local/lib/jigbox/`, Jigbox projection filenames, `jigbox-artifacts`, Jigbox labels, and the default `jigbox` cache root consistently across host, image, verification and automation.
- Rename project identity APIs to `JigboxProject` / `jigbox_project`, preserving their explicit distinction from mounted primary/extra workspaces. Preserve technical `docker/`, package `docker`, `docker.filesystem`, `docker.process`, and `.docker-*` paths; preserve genuine object-constructor terminology and Pi's upstream identity.
- Rename the author's ignored local TOML without publishing its contents. Keep explicit cache directory configuration authoritative and unchanged. Keep all verification data (including inventories, summaries, runbooks, preservation state and logs) local and ephemeral under the generic project-owned `docs/verification/` tree, never staged or committed. Exclude that entire tree from effective Docker contexts using a generic production rule independent of change names, including against re-inclusion and Dockerfile-specific ignore precedence. Require synthetic regressions and fail-closed production/host-runner pre-build assertions before context transmission; P2 acceptance and P4 preflight must verify this protection.
- Update package metadata/lock, maintained documentation/translations, scripts, tests, CI references and current repository URLs. Reconcile active plans separately through the planning workflow; synchronize approved deltas to main specs separately, without rewriting historical verification evidence or archives.
- Deliver an importable host acceptance runner with a thin executable wrapper, fail-fast host prerequisite checks, complete mandatory checks and automatically collected private logs/sanitized evidence. Keep generated per-change evidence separate from maintained guides and outside source fingerprints. Offer optional cleanup of the exact change-local verification directory after successful archive, with separate explicit confirmation and preservation-baseline protection; do not archive the data or require permanent retention. Enumerate pending main-spec sync and active-plan reconciliation without making P2 depend on later phases.
- Prepare inventory-based one-time host cleanup instructions. The author executes deletion only after the renamed image builds, launches and passes runtime verification; no automatic migration or pruning is added.

## Capabilities

### New Capabilities

- `product-identity`: consistent Jigbox product identifiers, deliberate namespace exclusions, breaking cutover and deferred operator-only cleanup; also project-local verification privacy/lifecycle, including Git-ignore policy, production Docker-context confinement and acceptance checks, ephemeral retention and separately confirmed OpenSpec archive-workflow cleanup. This expanded scope is explicit in the capability Purpose; existing configuration-document exposure contracts remain with their existing capabilities.

### Modified Capabilities

- `constructor-project-root`: fixed Jigbox configuration basenames; existing capability path retained.
- `local-project-configuration`: renamed sole host-only local companion.
- `configuration-document-validation`: renamed document identities without changed validation semantics.
- `corporate-network-configuration`: local trust configuration belongs to the renamed companion.
- `user-cache-storage`: new default root, unchanged security and project identity, old caches left untouched.
- `docker-build-reproducibility`: renamed reviewed source, CLI/modules and runtime paths.
- `docker-runtime`: renamed facade, mount paths and installed Python layout.
- `build-artifact-materialization`: renamed BuildKit context.
- `build-networking`: renamed facade invocations and protected reviewed source.
- `docker-build-output`: renamed command and reviewed source references.
- `project-launcher`: renamed facade references, unchanged workspace behavior.
- `runtime-host-access`: renamed reviewed/local documents, unchanged policy and isolation.

## Impact

The host CLI, Dockerfile and image-internal code must change together; an old image is not supported by the new CLI. External author-owned invocations and the GitHub repository/remote need manual coordination. New default caches start cold; existing caches/images remain available until successful host acceptance. No dependency-version upgrades, package relocation, workspace contract change, new PATH-installed command, general Docker prune, or lifecycle redesign is included. Planning creates only this change's artifacts; it does not alter implementation or existing specifications.
