# Proposal

## Why

RTK is no longer wanted in the managed development environment. Remove its complete managed dependency graph and perform a one-time cleanup of the sole user's existing Pi integration while executing this change, rather than maintaining a migration feature.

## What Changes

- **BREAKING** Remove RTK from the reviewed inventory schema, effective build projections, Docker arguments, update discovery, artifact selection, transaction snapshots, and image assembly. Any leftover configuration is handled as ordinary unknown schema input; do not retain a blacklist, dedicated rejection rule, migration handler, or special diagnostic.
- Stop invoking `rtk init` and telemetry configuration at runtime; retain independent installation and verification of other Pi extensions.
- Remove RTK version/integration checks while preserving checks for all remaining tools and artifact integrity/cache boundaries.
- Perform one-time cleanup during implementation: remove identified RTK integration leftovers accessible to the implementer, provide the user exact commands for any inaccessible leftovers, and verify the final state. Do not add cleanup to ordinary build/run/verify.
- Remove RTK mentions from maintained product documentation; do not add migration, backup, or rollback instructions. OpenSpec planning/history and local implementation evidence are not product documentation.
- Adapt existing affected tests to the remaining functionality. Do not add dedicated RTK presence/absence tests or a migration test suite.
- Do not introduce RTK-specific cache cleanup; ordinary existing retention continues unchanged.
- Remove RTK concepts from the target capability specifications entirely, including negative guarantees, legacy-cache scenarios, and cleanup requirements. Specs describe only current tools and the existing generic rejection of unknown configuration; one-time cleanup belongs only in this change's design/tasks.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docker-runtime`: Describe the current developer toolset and bundled extension setup without obsolete integration scenarios.
- `docker-build-caching`: Remove the RTK stage while preserving independent fd and remaining tool cache boundaries.
- `docker-build-reproducibility`: Remove RTK inventory, projection, update, and verification expectations.
- `build-artifact-materialization`: Exclude RTK from selected artifacts and snapshots while preserving remaining acquisition guarantees.

## Impact

Affected areas include `jigbox.toml`, `docker/versioning/`, `docker/versions.py`, `Dockerfile`, `docker/entrypoint.sh`, runtime verification, `scripts/validate-phase5`, tests/fixtures, and all maintained README translations. There is no current Compose file to change; supported build/run paths use direct Docker.

The active `add-locked-image-owned-pi-extensions` plan still preserves RTK registration and must be reconciled separately before its implementation can reintroduce that behavior. That change and other existing planning artifacts are deliberately not edited in this proposal workflow. Archived changes remain historical.
