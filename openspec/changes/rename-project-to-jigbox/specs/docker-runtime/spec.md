# Spec Delta

## MODIFIED Requirements

### Requirement: Expose only effective runtime dependency metadata to the container
The project SHALL derive a narrow effective runtime projection from the reviewed `runtime` section of `jigbox.toml` after applying validated runtime overrides. Each reviewed runtime extension SHALL own an artifact catalog keyed by exact version, with exact artifact identity and integrity in every entry, and its selected default version SHALL have a matching catalog entry. Before container launch, the host SHALL materialize each selected artifact into a verified content-addressed cache beneath the resolved machine-local constructor cache root. The projection SHALL contain only effective package identity, version, canonical mounted-artifact identity, checksum/integrity, and validation metadata required for runtime installation; it SHALL exclude downloadable URLs, host cache paths, the reviewed source, unselected artifact alternatives, build entries, and host-only runtime metadata.

#### Scenario: Mounting runtime dependency configuration and artifacts
- **WHEN** the constructor facade launches a container
- **THEN** it SHALL validate and mount the generated effective runtime projection read-only at `/run/jigbox/jigbox.runtime.toml`
- **AND** it SHALL mount each unique selected artifact as an individual read-only file beneath `/run/jigbox/runtime-artifacts`
- **AND** it SHALL NOT mount the artifact cache root, an unselected artifact, `jigbox.toml`, or a host-side effective build projection

#### Scenario: Isolating concurrent runtime projections
- **WHEN** multiple runtime launches use different effective selections
- **THEN** each launch SHALL atomically create and mount a private projection beneath the selected constructor project's external project-state runtime namespace
- **AND** no projection SHALL be created beneath the constructor project or any primary or extra workspace
- **AND** one launch SHALL NOT rewrite another launch's mounted projection
- **AND** each launch SHALL mount only its selected immutable cache blobs
- **AND** the launcher SHALL remove its private projection after Docker exits or launch fails without deleting shared published cache blobs

#### Scenario: Applying a runtime override
- **WHEN** a supported runtime override is supplied to `run`
- **THEN** the resolver SHALL validate it against policy in the reviewed runtime source entry
- **AND** it SHALL select the reviewed artifact catalog entry whose exact version key matches the effective overridden version
- **AND** host launch planning SHALL retain that entry's exact URL and integrity for materialization
- **AND** the mounted projection SHALL contain the selected version, canonical mounted-artifact identity, and matching integrity but SHALL omit the URL and host path
- **AND** an otherwise policy-valid version with no matching reviewed catalog entry SHALL be rejected before materialization
- **AND** the resolver SHALL NOT discover artifacts over the network, synthesize an artifact URL, or reuse integrity from another version
- **AND** the reviewed `jigbox.toml` SHALL remain unchanged

#### Scenario: Installing Pi extensions from mounted artifacts
- **WHEN** the entrypoint or protected installer detects a missing or mismatched configured Pi extension
- **THEN** it SHALL locate the selected artifact only beneath the fixed mounted-artifact root
- **AND** it SHALL reject a missing, writable, symlinked, non-regular, traversal, identity-mismatched, or integrity-mismatched artifact
- **AND** it SHALL verify the declared checksum/integrity before package execution
- **AND** package execution SHALL consume the exact verified bytes without reopening a mutable named file
- **AND** it SHALL install idempotently into the mounted Pi home
- **AND** it SHALL validate installed package identity, version, and ownership after installation

#### Scenario: Avoiding runtime artifact downloads
- **WHEN** protected runtime installation requires an artifact
- **THEN** container code SHALL read the individually mounted read-only blob
- **AND** it SHALL NOT download the artifact, query a registry, consume the reviewed URL, or create a download workspace

#### Scenario: Rejecting host-only metadata at runtime
- **WHEN** the effective runtime projection is generated and validated
- **THEN** its closed DTO schema SHALL reject downloadable URLs, host cache roots or paths, build entries, update-provider metadata, update/override policy, and source fields not needed for mounted-artifact validation
- **AND** runtime code SHALL NOT require those fields

### Requirement: Expose one constructor CLI facade
The project SHALL expose `docker/jigbox.py` as the sole supported user-facing command entry point. The facade SHALL provide primary commands `build`, `run`, and `check-updates` and auxiliary commands `validate`, `show`, `doctor`, and `verify`; it SHALL NOT expose a `schema` command.

#### Scenario: Delegating a facade command
- **WHEN** a user invokes any supported constructor command with command-specific or global flags
- **THEN** the facade SHALL parse and validate user arguments, coordinate prompts, render output, and map errors to exit codes
- **AND** it SHALL delegate inventory, networking, project selection, provider, Docker orchestration, and verification behavior to internal APIs

#### Scenario: Verifying through the facade
- **WHEN** a user invokes `jigbox.py verify` with selected verification flags
- **THEN** internal verification APIs SHALL execute the requested checks and return structured results
- **AND** the facade SHALL only select checks and present those results

#### Scenario: Avoiding competing entry points
- **WHEN** maintained documentation or repository-owned automation invokes constructor behavior
- **THEN** it SHALL use `docker/jigbox.py`
- **AND** it SHALL NOT invoke `versions.py`, `launch-pi.py`, standalone verification scripts, Compose, or `build_wrapper.py` as user-facing commands

### Requirement: Include bundled π skills and extensions
The system SHALL make bundled π assets available in the runtime home directory through constructor-managed runtime setup and SHALL NOT ship the obsolete `/home/dev/install-pi-extensions.sh` compatibility endpoint.

#### Scenario: Omitting the legacy extension setup wrapper
- **WHEN** the runtime image is assembled
- **THEN** it SHALL NOT copy `docker/install-pi-extensions.sh` into the image
- **AND** `/home/dev/install-pi-extensions.sh` SHALL be absent

#### Scenario: Installing supported extensions after mounting the Pi home
- **WHEN** `docker/jigbox.py run` launches a container with the effective runtime projection and `/home/dev/.pi` mounted
- **THEN** the root entrypoint SHALL repair mounted Pi-home ownership before privilege drop
- **AND** the protected internal runtime installer SHALL run as user `dev`
- **AND** it SHALL install or validate the configured Pi extensions from exact verified local artifacts
- **AND** each extension SHALL match the projected package identity and explicit version
- **AND** the setup SHALL target the mounted Pi home rather than an image-layer directory

#### Scenario: Registering rtk integration
- **WHEN** constructor-managed runtime setup completes extension installation against the mounted Pi home
- **THEN** the entrypoint SHALL apply `rtk init -g --agent pi` as user `dev`
- **AND** it SHALL disable rtk telemetry
- **AND** repeated container launches SHALL not duplicate configuration

#### Scenario: Rejecting an unavailable Pi home
- **WHEN** the effective runtime projection is present but the expected Pi home is not mounted
- **THEN** protected runtime setup SHALL fail with an actionable error before launching Pi
- **AND** it SHALL not install extensions or rtk configuration into the image-provided `/home/dev/.pi`

#### Scenario: Following the supported migration path
- **WHEN** a user needs runtime extension setup after removal of the image-local wrapper
- **THEN** maintained documentation SHALL direct the user through `docker/jigbox.py run`
- **AND** it SHALL NOT present direct internal installer invocation as a second public constructor facade

### Requirement: Present a consistent Pi container interface
The project SHALL identify the developer image, direct Docker build command, launcher command, and supported documentation as Pi-oriented interfaces without requiring a Compose service.

#### Scenario: Following documented build instructions
- **WHEN** a user follows a build command from any maintained README translation
- **THEN** the command SHALL invoke `./docker/jigbox.py build`
- **AND** SHALL produce the canonical tagged Pi runtime image

#### Scenario: Following documented run instructions
- **WHEN** a user follows runtime launch instructions from any maintained README translation
- **THEN** the launcher SHALL invoke the Pi image and Pi CLI through direct Docker
- **AND** SHALL NOT require Compose files or a Compose service

### Requirement: Mount host workspaces 1:1
The system SHALL run the container directly against host workspace directories without remapping their paths or using Compose fragments. Public CLI, domain, TUI, rendering, diagnostics, verification, tests, and maintained documentation SHALL use primary/extra workspace terminology and SHALL NOT retain main/additional project aliases.

#### Scenario: Launching with a primary workspace
- **WHEN** `./docker/jigbox.py run --workspace PATH` starts the Pi image through `docker run`
- **THEN** `WORKSPACE_PATH_1` SHALL identify the selected primary workspace
- **AND** the container working directory SHALL be set to `WORKSPACE_PATH_1`
- **AND** the same absolute host path SHALL be bind-mounted into the same absolute path inside the container

#### Scenario: Adding extra workspaces
- **WHEN** the user repeats `--extra-workspace PATH`
- **THEN** each selected path SHALL be added as a separate 1:1 bind mount
- **AND** corresponding consecutive `WORKSPACE_PATH_2..N` environment values SHALL be passed to the container

#### Scenario: Rejecting duplicate workspaces
- **WHEN** normalized primary and extra workspace selections contain the same path more than once
- **THEN** runtime configuration SHALL fail with an actionable workspace-selection error
- **AND** SHALL NOT silently promote, discard, or renumber a duplicate

### Requirement: Preserve runtime artifact failures across descriptor release
Protected runtime artifact installation SHALL explicitly own its mounted-artifact descriptor and attempt release once on every terminal path. Ordinary close failures SHALL NOT replace active operation failures. The image SHALL package required filesystem lifecycle modules independently of the source repository. Existing artifact policy and runtime diagnostics SHALL remain unchanged.

#### Scenario: Preserve runtime artifact policy during ownership migration
- **WHEN** mounted-artifact descriptor ownership is migrated
- **THEN** artifact selection, no-follow opening, read-only mount assumptions, integrity verification and existing runtime error types and messages SHALL remain unchanged except for the specified sole-close mapping
- **AND** ordinary release failure SHALL NOT replace an active stat, safety-validation, read, integrity, identity or installation failure
- **AND** the single opened descriptor SHALL receive one release attempt on every terminal path

#### Scenario: Installed runtime resolves filesystem lifecycle modules
- **WHEN** the runtime installer is imported from the image's `/usr/local/lib/jigbox` Python layout
- **AND** the source repository is absent from `sys.path`
- **THEN** its `docker.filesystem` lifecycle imports SHALL resolve from `/usr/local/lib/jigbox/docker/filesystem/`
- **AND** import SHALL NOT depend on a host checkout or ambient `PYTHONPATH`

#### Scenario: Runtime artifact validation and close both fail
- **WHEN** stat, type, mode, identity, or integrity validation of the opened artifact fails
- **AND** releasing the descriptor reports an ordinary close failure
- **THEN** the validation or integrity failure SHALL remain authoritative
- **AND** the close failure SHALL remain observable as secondary diagnostic context
- **AND** the descriptor SHALL not be closed again

#### Scenario: Foreign-owned artifact uses the no-atime compatibility fallback
- **WHEN** opening a host-owned artifact with `O_NOATIME` reports `PermissionError`
- **THEN** installation SHALL retry the same no-follow read-only open without `O_NOATIME`
- **AND** SHALL apply the existing type, mode, read, and integrity checks to the fallback descriptor
- **AND** SHALL NOT reject the artifact based on file ownership

#### Scenario: Runtime artifact read and close both fail
- **WHEN** reading the mounted artifact fails
- **AND** release also reports an ordinary close failure
- **THEN** the read failure SHALL remain authoritative
- **AND** the close failure SHALL remain observable as secondary diagnostic context

#### Scenario: Sole runtime artifact release fails
- **WHEN** artifact verification otherwise succeeds
- **AND** releasing the descriptor fails
- **THEN** `open_verified()` SHALL map the ordinary close `OSError` to `InstallError(f"cannot close artifact at {_path}: {exc}")`
- **AND** the original close `OSError` SHALL be the direct cause
- **AND** process-control interruption SHALL remain unwrapped
- **AND** callers that catch `InstallError` and the CLI/result path SHALL report the normal controlled installation failure rather than an uncaught exception
- **AND** package installation SHALL NOT execute from the verified bytes
