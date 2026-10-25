# Spec Delta

## REMOVED Requirements

### Requirement: Preserve stable layers across tool version changes
**Reason**: Replaced by a current-tool layer-scoping contract; obsolete tool-specific scenarios are withdrawn rather than retained as negative guarantees.
**Migration**: Use "Scope version inputs to independent build stages" below.

### Requirement: Preserve independent artifact-stage invalidation with named inputs
**Reason**: Replaced by the current selected-artifact contract without obsolete artifact scenarios.
**Migration**: Use "Isolate selected artifact inputs" below.

## MODIFIED Requirements

### Requirement: Build prebuilt Rust tools independently
The build SHALL provide an independent `fd` artifact stage and SHALL copy only its required executable into the runtime image. The fd release version and expected SHA-256 digest SHALL come from the validated effective build projection.

#### Scenario: Building the runtime
- **WHEN** the runtime image is assembled
- **THEN** it SHALL copy `fd` from the `fd` artifact stage
- **AND** the runtime stage SHALL perform no network download for that tool

## ADDED Requirements

### Requirement: Scope version inputs to independent build stages
The Docker build SHALL scope version build arguments and order layers so that changing one independently versioned tool does not invalidate unrelated operating-system or toolchain setup. `fd` SHALL be supplied as a pinned prebuilt artifact with a verified SHA-256 digest in its own build stage.

#### Scenario: Upgrading OpenSpec only
- **WHEN** an image has been built and only `OPENSPEC_VERSION` is changed
- **THEN** the subsequent build SHALL reuse cached Debian package, dev-user, Rust, uv, Cargo-tool, and Pi installation results
- **AND** SHALL rebuild the OpenSpec installation and required final assembly only

#### Scenario: Repeating an unchanged build
- **WHEN** the same Dockerfile, context, build arguments, base-image digest, and builder cache are used for a second build
- **THEN** all deterministic build layers SHALL be reused from cache

#### Scenario: Changing the fd release
- **WHEN** only the pinned `fd` release or digest changes
- **THEN** unrelated toolchain and Node-tool stages SHALL remain cacheable
- **AND** the runtime SHALL receive the newly verified `fd` executable

#### Scenario: Artifact integrity failure
- **WHEN** a supplied `fd` artifact does not match its configured SHA-256 digest
- **THEN** the corresponding build stage SHALL fail
- **AND** the invalid artifact SHALL NOT be copied into the runtime image

### Requirement: Isolate selected artifact inputs
Each selected logical prebuilt artifact SHALL retain its scoped consuming Docker stage and stable named-context filename. Changing one selected artifact or digest SHALL invalidate its consuming stage and dependent assembly while leaving unrelated artifact stages cacheable.

#### Scenario: Changing only the fd artifact
- **WHEN** only the reviewed fd bytes or digest change in the named context
- **THEN** the fd stage and dependent final assembly SHALL rebuild
- **AND** the rustup, uv, Pi, and OpenSpec stages SHALL remain eligible for BuildKit cache reuse
