# Spec Delta

## MODIFIED Requirements

### Requirement: Declare reviewed runtime host-access policy
The system SHALL accept an optional closed `[runtime.host-access]` table in `jigbox.toml`. An absent table SHALL be equivalent to disabled host access. The table SHALL support `enabled`, `mode`, and `proxy-port`; enabled host access SHALL require `mode` to be exactly `docker-gateway` or `external-address`, and `proxy-port`, when present, SHALL be an integer from 1 through 65535.

#### Scenario: Host access is absent by default
- **WHEN** `[runtime.host-access]` is absent or declares only `enabled = false`
- **THEN** validation SHALL treat host access as disabled
- **AND** launch SHALL NOT require machine-local host-access state

#### Scenario: Rejecting contradictory disabled policy
- **WHEN** disabled host access also declares `mode` or `proxy-port`
- **THEN** validation SHALL reject the reviewed inventory with an actionable path-specific error

#### Scenario: Validating enabled policy
- **WHEN** host access is enabled
- **THEN** validation SHALL require a supported mode
- **AND** SHALL reject unknown keys, unsupported modes, booleans used as ports, and ports outside 1 through 65535

### Requirement: Consume host-access state through the host-only local companion
Runtime host-access planning SHALL consume machine-local address state only from `[host-access]` in the host-only companion defined by `local-project-configuration`. Reviewed `[runtime.host-access]` SHALL continue to own portable enablement, mode, and proxy-port policy. Local host-access state SHALL NOT override reviewed policy or require cache or corporate-network configuration.

The system MAY derive and pass only `HOST_ACCESS_ADDRESS`, `HOST_PROXY_PORT`, host mappings, and launch arguments explicitly authorized by the runtime host-access contract. It SHALL NOT copy, mount, publish, serialize, or otherwise expose `jigbox.local.toml`, its path, its original representation, or unrelated local tables to the runtime container or effective runtime dependency projection.

#### Scenario: Resolving enabled launch state
- **WHEN** reviewed runtime host access is enabled and valid local address state exists
- **THEN** launch planning SHALL derive only the mapping and environment values authorized by the selected host-access mode
- **AND** SHALL NOT expose the companion or unrelated local configuration to the container

#### Scenario: Host access is disabled
- **WHEN** reviewed runtime host access is disabled
- **THEN** local `[host-access]` state SHALL produce no host mapping or host-access environment variables
- **AND** cache and corporate-network settings SHALL remain independently usable by their owning capabilities

#### Scenario: Runtime projection is produced
- **WHEN** an effective runtime dependency projection is serialized or mounted
- **THEN** it SHALL exclude host-access mode, host address, proxy port, local companion paths, and aggregate local state
- **AND** the local companion SHALL NOT be mounted or copied separately
