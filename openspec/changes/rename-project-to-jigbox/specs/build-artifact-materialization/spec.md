# Spec Delta

## MODIFIED Requirements

### Requirement: Deliver selected artifacts and verified derived environments through a named build context
Each non-dry-run build SHALL create an owner-private immutable per-transaction snapshot containing only the selected SHA-256-verified artifacts, a deterministic artifact manifest, and derived assembled environments with their assembler canonical evidence and any required consumer evidence after host-side validation against their assembly results. The snapshot SHALL finalize selected prebuilt-artifact files as `0444`, finalize each derived-environment file with every write bit removed while preserving its assembler- or consumer-evidence-validated executable bits, and remove every write bit from snapshot directories before named-context import. The invoking host user's Docker client SHALL read that snapshot and pass it as a dedicated BuildKit named context without relaxing checkout or ancestor permissions. Dockerfile stages SHALL obtain imported copies from the named context rather than host cache paths or network URLs and SHALL make those in-build copies readable by the stage user. Stages SHALL reverify each selected prebuilt artifact against its reviewed digest before installation, and SHALL verify each derived environment against the expected assembled output identity, canonical output-tree digest, canonical assembler-evidence digest, and deterministic consumer-launcher-evidence digest supplied by a post-materialization transaction/build-plan attestation, then against its assembler canonical evidence and required consumer evidence, before copying it into its final layout.

#### Scenario: Rendering a selected build snapshot
- **WHEN** all selected artifacts and derived environments have completed their required host validation
- **THEN** the build vector SHALL identify the finalized transaction snapshot as the dedicated named context
- **AND** the snapshot SHALL expose stable logical filenames only for selected prebuilt artifacts
- **AND** the snapshot SHALL expose each derived environment and its evidence only beneath its isolated derived-environment path
- **AND** selected prebuilt-artifact files SHALL have mode `0444`
- **AND** derived-environment files SHALL retain their canonical-evidence-validated executable bits while having no write bit for owner, group, or other
- **AND** snapshot directories SHALL have no write bit for owner, group, or other

#### Scenario: Cleaning a hard-linked snapshot without mutating cache blobs
- **GIVEN** a finalized snapshot payload is a hard link to a verified persistent cache blob
- **WHEN** the snapshot is cleaned after build success, failure, or interruption
- **THEN** cleanup SHALL NOT chmod, chown, truncate, or otherwise mutate the shared payload inode
- **AND** SHALL change permissions only on snapshot directories as required for removal
- **AND** SHALL unlink only the snapshot pathname
- **AND** the cache blob SHALL remain invoking-user-owned, mode `0444`, digest-valid, and reusable by the next build

#### Scenario: Reusing cached blobs after independent rootless-Docker permission maintenance
- **GIVEN** a successful build has cleaned its transaction snapshot
- **AND** verified cache blobs remain in the external constructor-project namespace
- **WHEN** an operator independently performs recursive ownership and permission maintenance on the constructor project and workspaces between builds, such as assigning them to `docker-dev:docker-dev` and applying `g+rwX`
- **AND** the original invoking user retains the required read and traversal access
- **THEN** the next build SHALL reuse digest-valid cache blobs without downloading them again
- **AND** the cache blobs SHALL remain invoking-user-owned and mode `0444`
- **AND** project-scoped operator maintenance SHALL NOT modify the external project namespace
- **AND** the build SHALL NOT report the reusable blobs as unsafe or corrupt

#### Scenario: Verifying an imported derived environment
- **WHEN** a host-validated derived environment with its assembler canonical evidence and required consumer evidence is imported through the named context
- **THEN** the consuming Dockerfile stage SHALL first require `DerivedEnvironment` and match the environment’s assembled output identity, canonical tree digest, assembler-evidence digest, and consumer-launcher-evidence digest to their expected values supplied by the post-materialization transaction/build-plan attestation, then verify both evidence sets before final-layout copy
- **AND** an invalid, incomplete, evidence-mismatched, or substituted environment/evidence pair SHALL fail the stage without entering the final image

#### Scenario: Consuming an imported snapshot with a remapped user
- **WHEN** the invoking host user has imported the snapshot into BuildKit and a build stage runs as `dev` under a different numeric UID
- **THEN** `dev` SHALL read the selected copies inside the BuildKit filesystem
- **AND** SHALL not receive a bind mount or direct path to the host snapshot or private cache-control state

#### Scenario: Preserving project and cache-root boundaries
- **WHEN** the invoking user imports a snapshot from the owner-private external project namespace while the source project is owned by a different user
- **THEN** named-context import SHALL rely on that invoking user's existing read access to project inputs and owner access to external state
- **AND** the constructor SHALL NOT require ownership of or broaden permissions on the project, its parents, the home directory, or cache-root parents

#### Scenario: Rendering a dry-run prospective context
- **WHEN** a dry-run renders the planned Docker build
- **THEN** its structured context SHALL be `{ "name": "jigbox-artifacts", "state": "prospective", "path": null, "attestation": { "state": "prospective" } }`
- **AND** text output SHALL display `--build-context jigbox-artifacts=<prospective:not-materialized>` beneath an explicit `Planned build (not executable)` label
- **AND** the value SHALL be presentation metadata rather than a filesystem path or executable argument
- **AND** dry-run SHALL perform no lock acquisition, directory creation, artifact inspection, download, snapshot publication, cache mutation, or Docker capability probe

#### Scenario: Rejecting an unresolved context in execution
- **WHEN** executable argument rendering receives a build plan with any prospective context
- **THEN** it SHALL reject the plan before producing executable argv or invoking Docker
- **AND** SHALL require every named context to be materialized with a real platform-native path and one valid closed attestation: `NoDerivedEnvironment` or `DerivedEnvironment(assembledOutputIdentity, canonicalTreeDigest, assemblerEvidenceDigest, consumerLauncherEvidenceDigest)`

#### Scenario: Rendering prospective context across host platforms
- **WHEN** the same dry-run is rendered under POSIX and Windows host path semantics
- **THEN** its prospective structured context and display token SHALL be byte-identical
- **AND** neither renderer SHALL interpret the display token as a host path

#### Scenario: Lacking named-context support
- **WHEN** Docker does not support BuildKit named contexts
- **THEN** the constructor SHALL fail with actionable prerequisite guidance before artifact download or Docker build execution

#### Scenario: Detecting a prebuilt-artifact boundary integrity failure
- **WHEN** bytes received by a Dockerfile stage do not match the supplied reviewed digest
- **THEN** that stage SHALL fail
- **AND** the artifact SHALL NOT enter the final image
