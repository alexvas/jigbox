# Spec Delta

## Purpose

Define consistent public Jigbox product identifiers while distinguishing Docker implementation paths and upstream Pi identities from product branding.

## ADDED Requirements

### Requirement: Expose one Jigbox product identity
The maintained product SHALL identify itself as Jigbox, use package name `jigbox`, default image `jigbox:latest`, and repository URL `https://github.com/alexvas/jigbox`. Product-owned labels and generated filenames SHALL use Jigbox identifiers consistently.

#### Scenario: Following the supported workflow
- **WHEN** the author follows maintained build, launch and verification instructions
- **THEN** commands SHALL use `docker/jigbox.py` and the default image SHALL be `jigbox:latest`
- **AND** package metadata, lock metadata, help, automation and README translations SHALL agree on the new identity

### Requirement: Make a clean breaking cutover
The system SHALL support only the new product-owned configuration names, CLI path and image layout. It SHALL NOT introduce old-name wrappers, fallback discovery, dual-name precedence, automatic cache migration or support for old images through the new CLI.

#### Scenario: Only old reviewed configuration exists
- **WHEN** a command requiring reviewed configuration selects a directory containing only `docker-constructor.toml`
- **THEN** it SHALL fail for missing `jigbox.toml` without reading the old file

#### Scenario: Both configuration generations exist
- **WHEN** old and new branded configuration files coexist
- **THEN** configuration resolution SHALL use only `jigbox.toml` and optional `jigbox.local.toml`
- **AND** SHALL NOT merge, modify or fall back to old files

### Requirement: Preserve non-product namespaces
The rename SHALL preserve the technical `docker/` tree and package, `.docker-local`, `.docker-generated`, `.docker-cache`, upstream Pi identities, and genuine object-constructor terminology. Documentation SHALL distinguish a Jigbox project owning configuration/build inputs from mounted primary and extra workspaces.

#### Scenario: Launching multiple workspaces
- **WHEN** one Jigbox project launches primary and extra workspaces
- **THEN** namespace identity SHALL remain the canonical Jigbox-project path
- **AND** workspace mounts, `/home/dev/.pi`, `/opt/pi`, Pi command names and `pi-N` container allocation SHALL retain their existing contracts

### Requirement: Keep local configuration private through cutover
The renamed `jigbox.local.toml` SHALL remain ignored by Git and excluded from Docker build contexts and runtime mounts. Renaming the author's local companion SHALL preserve its contents, including explicit cache paths, without publishing local values.

#### Scenario: Renaming the author's companion
- **WHEN** the ignored local companion is renamed during cutover
- **THEN** its content SHALL remain unchanged and the new path SHALL remain ignored
- **AND** build-context confinement SHALL protect the renamed reviewed and local documents even against ignore-file re-inclusion

### Requirement: Defer destructive legacy cleanup to the author
Normal Jigbox operations SHALL leave old caches and images untouched. One-time cleanup guidance SHALL enumerate exact author-reviewed paths, containers and image references and permit deletion only after the new image has built, launched and passed runtime verification. It SHALL NOT use general Docker pruning or delete the active Jigbox cache/image.

#### Scenario: New acceptance has not succeeded
- **WHEN** new-image build, launch or verification is incomplete or unsuccessful
- **THEN** old cache and image deletion SHALL remain unexecuted

#### Scenario: Author performs accepted cleanup
- **WHEN** new-image acceptance succeeds and the author reviews the host inventory
- **THEN** provided deletion commands SHALL target only explicitly identified legacy resources
- **AND** an explicit cache override shared with the new installation SHALL be excluded from deletion
- **AND** shared Docker build cache, unrelated resources and mounted Pi/workspace data SHALL remain untouched
