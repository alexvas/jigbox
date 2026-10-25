# Spec Delta

## REMOVED Requirements

### Requirement: Preserve the runtime interface after tool isolation
**Reason**: Replaced by a current-tool interface contract without obsolete integration scenarios.
**Migration**: Use "Expose isolated developer tools" below.

### Requirement: Include bundled π skills and extensions
**Reason**: Replaced by a current bundled-assets contract without obsolete integration scenarios.
**Migration**: Use "Set up bundled Pi assets" below.

## MODIFIED Requirements

### Requirement: Build a developer runtime image
The system SHALL provide a multi-stage Docker image for running π inside an isolated container.

#### Scenario: Builder stage installs developer tooling
- **WHEN** the image is built
- **THEN** the builder stage uses `node:24-trixie-slim`
- **AND** installs developer tooling including git, vim, curl, jq, ripgrep, build-essential, Rust, uv, ty, pi, and fd
- **AND** bootstraps the MCP Yarn workspace under `/home/dev/mcp`

#### Scenario: Runtime stage includes interactive shell environment
- **WHEN** the runtime stage is built
- **THEN** it uses `node:24-trixie-slim`
- **AND** installs runtime tools including git, vim, less, bat, jq, ripgrep, openssh-client, gh, rpm, gosu, socat, bash, and zsh
- **AND** configures locale `ru_RU.UTF-8`
- **AND** exposes `pi` on the runtime `PATH`

### Requirement: Verify tools against the effective inventory
The runtime image SHALL expose a root-owned read-only effective version inventory, and runtime verification SHALL compare installed tools and extensions with those effective values.

#### Scenario: Verifying configured runtime tools
- **WHEN** the runtime smoke check runs as `dev`
- **THEN** it SHALL verify Node, Rust/Cargo, rustfmt/clippy, uv, Python, ty, Pi, OpenSpec, and fd against the effective inventory
- **AND** SHALL report actionable version mismatches

#### Scenario: Verifying configured Pi extensions
- **WHEN** the protected Pi extension setup script installs extensions into the mounted Pi home
- **THEN** it SHALL obtain package identity from each entry's npm source metadata and its version from the same effective inventory entry
- **AND** runtime extension verification SHALL compare installed package metadata with those values
- **AND** neither the runtime entry nor the setup script SHALL duplicate the npm package identity

## ADDED Requirements

### Requirement: Expose isolated developer tools
The runtime image SHALL expose Pi, OpenSpec, Rust/Cargo tools, uv, ty, and fd on the existing runtime `PATH` after their build stages or installation prefixes are isolated. The Rust toolchain SHALL use rustup's minimal profile and SHALL explicitly include the stable-toolchain `rustfmt` and `clippy` components. `fd` SHALL be supplied by a verified pinned prebuilt release artifact.

#### Scenario: Running isolated tools in the final image
- **WHEN** the final runtime container is started as user `dev`
- **THEN** `pi`, `openspec`, `cargo`, `rustc`, `rustfmt`, `uv`, `ty`, and `fd` SHALL resolve from `PATH`
- **AND** each required command SHALL execute without requiring build-stage cache mounts
- **AND** `cargo clippy --version` SHALL succeed

#### Scenario: Verifying the minimal Rust profile
- **WHEN** the runtime verification script checks the Rust installation
- **THEN** the active stable toolchain SHALL be available through rustup
- **AND** `rustfmt` SHALL be installed as an explicit component
- **AND** `clippy` SHALL be installed as an explicit component
- **AND** the verification SHALL fail with an actionable error if either component is unavailable

#### Scenario: Running prebuilt Rust tools
- **WHEN** the final runtime container is started as user `dev`
- **THEN** `fd --version` SHALL report the pinned release version

#### Scenario: Runtime network isolation
- **WHEN** the final runtime stage is assembled
- **THEN** it SHALL copy the verified `fd` executable from its artifact stage
- **AND** SHALL NOT download or install that release from the network

### Requirement: Set up bundled Pi assets
The system SHALL make bundled π assets available in the runtime home directory through constructor-managed runtime setup and SHALL NOT ship the obsolete `/home/dev/install-pi-extensions.sh` compatibility endpoint.

#### Scenario: Omitting the legacy extension setup wrapper
- **WHEN** the runtime image is assembled
- **THEN** it SHALL NOT copy `docker/install-pi-extensions.sh` into the image
- **AND** `/home/dev/install-pi-extensions.sh` SHALL be absent

#### Scenario: Installing supported extensions after mounting the Pi home
- **WHEN** `docker/docker-constructor.py run` launches a container with the effective runtime projection and `/home/dev/.pi` mounted
- **THEN** the root entrypoint SHALL repair mounted Pi-home ownership before privilege drop
- **AND** the protected internal runtime installer SHALL run as user `dev`
- **AND** it SHALL install or validate the configured Pi extensions from exact verified local artifacts
- **AND** each extension SHALL match the projected package identity and explicit version
- **AND** the setup SHALL target the mounted Pi home rather than an image-layer directory

#### Scenario: Rejecting an unavailable Pi home
- **WHEN** the effective runtime projection is present but the expected Pi home is not mounted
- **THEN** protected runtime setup SHALL fail with an actionable error before launching Pi
- **AND** it SHALL not install extensions into the image-provided `/home/dev/.pi`

#### Scenario: Following the supported migration path
- **WHEN** a user needs runtime extension setup after removal of the image-local wrapper
- **THEN** maintained documentation SHALL direct the user through `docker/docker-constructor.py run`
- **AND** it SHALL NOT present direct internal installer invocation as a second public constructor facade
