# Spec Delta

## Purpose

Define consistent public Jigbox product identifiers while distinguishing Docker implementation paths and upstream Pi identities from product branding. Also govern the privacy and lifecycle of project-local verification evidence: Git-ignore rules, production Docker build-context confinement and its pre-build/acceptance checks, ephemeral retention, and separately confirmed cleanup through the OpenSpec archive workflow. This scope includes generic verification protection beyond identifier replacement; it does not replace the existing configuration-document exposure contracts.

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

### Requirement: Confine private preservation state and diagnostic evidence before builds
All verification data under the selected project's generic `docs/verification/` tree SHALL remain Git-ignored and outside source fingerprints. Production confinement SHALL exclude the whole tree from every effective Docker context containing it, despite re-inclusion, Dockerfile-specific precedence and wildcard COPY. Production rules SHALL NOT name an individual change. Git-ignore alone SHALL NOT satisfy Docker confinement. Tests/shared summaries SHALL NOT expose private payloads or hashes.

#### Scenario: Selecting verification state as the context
- **WHEN** the selected build context is rooted at or inside the project's verification tree
- **THEN** production planning SHALL fail before build effects without reading verification payloads

#### Scenario: Building with a repository-local private evidence directory
- **WHEN** the selected build context contains the private evidence subtree
- **THEN** effective confinement SHALL exclude the whole subtree, not only known baseline or log filenames
- **AND** wildcard COPY SHALL NOT make any subtree payload available to the build
- **AND** synthetic regression tests SHALL cover unrelated change names, summaries outside `evidence/`, future payload names, and default/ancestor contexts without reading private data

#### Scenario: Ignore rules attempt to re-include private evidence
- **WHEN** user rules re-include private evidence or a Dockerfile-specific ignore file supersedes root rules
- **THEN** production confinement SHALL preserve the subtree exclusion in the final effective rules
- **AND** synthetic regression tests SHALL verify both attacks without transmitting private bytes

### Requirement: Verify evidence confinement before builds and acceptance
Production build orchestration SHALL assert evidence-subtree exclusion before context transmission and fail closed if exclusion is missing, failed or unverifiable. P2 acceptance SHALL require fresh candidate proof and passing synthetic regressions. P4 preflight SHALL independently assert exclusion; relevant source/context/ignore changes SHALL require reassertion before building, not reuse of historical proof.

#### Scenario: Accepting the P2 candidate
- **WHEN** the coherent source candidate is reviewed for P2 acceptance
- **THEN** acceptance SHALL require passing synthetic subtree and runner fail-closed regression tests
- **AND** a fresh successful production assertion SHALL identify the final selected context, Dockerfile and applicable ignore rules without transmitting a context

#### Scenario: Building through the P4 host runner
- **WHEN** the host runner prepares an image build
- **THEN** preflight SHALL independently assert subtree exclusion for the actual context, Dockerfile and applicable ignore rules
- **AND** relevant source/context/ignore changes after preflight SHALL invalidate its proof and require reassertion before any image-build call

#### Scenario: Pre-build evidence confinement cannot be established
- **WHEN** production orchestration or host-runner preflight cannot assert effective evidence-subtree exclusion for the actual build selection
- **THEN** it SHALL return nonzero before context transmission or image-build invocation
- **AND** the host runner SHALL record a sanitized failure reason and build-dependent steps as not-run
- **AND** P2/P4 acceptance SHALL remain incomplete until fresh successful proof exists

### Requirement: Keep verification results ephemeral
Verification summaries, inventories, runbooks, preservation state and raw logs SHALL remain local under `docs/verification/<change>/` and SHALL NOT be committed or moved into the OpenSpec archive. Results SHALL remain self-contained while needed, but permanent retention SHALL NOT be required. Cleanup SHALL require separate explicit confirmation and SHALL preserve baselines needed by unfinished comparisons.

#### Scenario: Creating verification data in a fresh checkout
- **WHEN** verification creates a new change directory without a nested ignore file
- **THEN** the repository's root Git-ignore rule SHALL exclude all its contents
- **AND** source fingerprints and effective Docker contexts SHALL exclude the same generic project-local tree

#### Scenario: Offering cleanup after archive
- **WHEN** a change has been successfully archived
- **THEN** the workflow MAY offer to delete only its exact local verification directory
- **AND** keeping it SHALL be the default
- **AND** archive approval alone SHALL NOT authorize deletion
- **AND** ambiguous or symlinked targets and pending preservation baselines SHALL block deletion
- **AND** other changes' verification data SHALL remain untouched

#### Scenario: Verification is needed after local cleanup
- **WHEN** previous verification data was removed and proof is needed again
- **THEN** fresh checks SHALL produce new results
- **AND** missing historical evidence SHALL NOT be treated as passing verification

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
