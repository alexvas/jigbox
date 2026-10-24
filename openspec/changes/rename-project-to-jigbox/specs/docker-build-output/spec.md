# Spec Delta

## MODIFIED Requirements

### Requirement: Stream build progress in text mode
The constructor SHALL expose Docker build stdout and stderr to the host terminal as they are produced when an actual build runs in text output mode. It SHALL preserve the selected native `--progress auto`, `plain`, or `tty` argument and SHALL NOT buffer the complete build before displaying it.

#### Scenario: Long-running text build
- **WHEN** a user runs `jigbox.py build` in text output mode and Docker emits BuildKit progress before exiting
- **THEN** that progress is visible on the host before the Docker process exits

#### Scenario: Explicit progress style
- **WHEN** a user runs a text-mode build with `--progress plain` or `--progress tty`
- **THEN** Docker receives the selected progress style and controls its native presentation

### Requirement: Configure host output through the local companion
The host-only local companion defined by `local-project-configuration` SHALL accept an optional closed `[output]` table containing only `host_heartbeat` and `network_url_display`. `host_heartbeat` SHALL accept exactly `interactive`, `lines`, or `off` and SHALL default to `interactive` when the key or table is absent. `network_url_display` SHALL accept exactly `redacted`, `host-path`, or `exact` and SHALL default to `redacted` when the key or table is absent. Unknown output keys, unsupported values, incorrect value types, duplicate definitions, and placement of either setting outside local `[output]` SHALL be rejected with an actionable error that identifies the local configuration path without exposing unrelated local values. The former `show_network_hosts` field SHALL be an unknown key and SHALL NOT be accepted, migrated, or reinterpreted.

Output policy SHALL remain host-side presentation state. Neither setting SHALL be accepted in reviewed `jigbox.toml`, included in reviewed inventory serialization or update discovery, persisted as transient runtime state, or included in effective build or runtime dependency projections. The facade SHALL resolve `network_url_display` before materialization and MAY pass that immutable typed enum through host materialization, Pi assembly, and assembler execution requests solely to configure live diagnostic selection and the single retained tail before stream capture. This presentation-only field SHALL NOT be a semantic assembly input and SHALL be excluded from assembler/input/output identities, hashing and equality used for cache lookup or reuse, verification and assembler evidence, publication decisions, and primary-result semantics. `host_heartbeat` SHALL remain facade-local and SHALL NOT enter those requests. The companion, `[output]` table, and derived output policy SHALL NOT be copied or mounted into build or runtime containers. No command-line option or environment-variable alias SHALL be introduced for either setting.

#### Scenario: Local output settings are absent
- **WHEN** the resolved local companion omits `[output]` or either output key
- **THEN** `host_heartbeat` SHALL resolve to `interactive` and `network_url_display` SHALL resolve to `redacted` for each absent value
- **AND** the defaults SHALL affect only host-side live and retained presentation selection, including the presentation-only selector propagated to collector configuration

#### Scenario: Local output settings are valid
- **WHEN** local `[output]` contains one of `interactive`, `lines`, or `off` for `host_heartbeat` and one of `redacted`, `host-path`, or `exact` for `network_url_display`
- **THEN** local configuration validation SHALL accept the values exactly
- **AND** facade presentation SHALL receive the resulting immutable policy
- **AND** the typed `network_url_display` value MAY propagate through host-side materialization and assembly requests to collector configuration for live and retained diagnostic selection
- **AND** domain heartbeat and external safe diagnostic event production SHALL remain independent of those values

#### Scenario: Local output settings are invalid
- **WHEN** local configuration contains an unknown `[output]` key including `show_network_hosts`, an unsupported heartbeat or network URL display value, a wrong value type, a duplicate definition, or either setting outside `[output]`
- **THEN** validation SHALL reject it before build, materialization, transport, assembler, or Docker effects
- **AND** the error SHALL safely identify the local configuration path and invalid field

#### Scenario: Output policy remains host-only
- **WHEN** reviewed inventory serialization, update discovery, effective build or runtime projection, build-container construction, or runtime launch is produced
- **THEN** `host_heartbeat`, `network_url_display`, the `[output]` table, and the local companion SHALL be absent
- **AND** host-side requests MAY carry only the typed `network_url_display` presentation field as specified above
- **AND** no CLI option or environment-variable alias SHALL provide another source for the settings

#### Scenario: Presentation selection does not alter assembly semantics
- **WHEN** three otherwise equivalent host materialization and assembly requests differ only by `network_url_display = redacted`, `host-path`, or `exact`
- **THEN** their assembler identity, assembler-input identity, assembled-output identity, cache lookup and reuse, and verification and assembler evidence SHALL be identical
- **AND** their npm and Docker argv, network behavior, timeouts, lifecycle events, publication decisions, cleanup, and primary result SHALL be identical
- **AND** only live diagnostic presentation and retained failure content MAY differ
