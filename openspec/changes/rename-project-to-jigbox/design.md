# Design

## Context

See proposal.md for motivation and capability scope. Product identity is currently embedded in fixed project paths, CLI imports, cache defaults, BuildKit context names, runtime mount targets, installed Python paths, package metadata, tests and host acceptance scripts. The author is the sole user. Several active OpenSpec plans also use old names. Existing historical caches and images must survive until the new image has been accepted.

## Goals / Non-Goals

**Goals:** one consistent candidate source state, explicit Jigbox-project/workspace distinction, unchanged isolation and ownership guarantees, and reproducible acceptance before operator cleanup.

**Non-Goals:** dual-name compatibility, data migration, dependency upgrades, installing a command into PATH, restructuring the Docker package, changing upstream Pi paths or `pi-N` container allocation, or implementing pending lifecycle changes. Existing specification files are not edited by implementation except task checkboxes; synchronization and active-plan reconciliation are separate planning operations.

## Decisions

Capability ownership: `product-identity` deliberately covers both public product
identifiers and the privacy/lifecycle of project-local verification evidence.
Its Purpose includes Git-ignore policy, production Docker-context confinement,
pre-build/acceptance verification, ephemeral retention and separately confirmed
OpenSpec archive-workflow cleanup. Existing configuration-document exposure
contracts remain with their existing capabilities; no new capability is added.

P1 completion is historical, not a reusable current-candidate certification.
Following source edits, recompute the maintained-source fingerprint and run fresh
G; record the new candidate report locally and link it from `p1.md`. Preserve
historical results with their original source identity, never relabel them or
hash verification files to prove freshness.

### 1. Explicit rename inventory, not blanket substring replacement

Use this mapping throughout production, automation, tests and current documentation:

| Existing | Replacement |
| --- | --- |
| docker-constructor.toml | jigbox.toml |
| docker-constructor.local.toml | jigbox.local.toml |
| docker-constructor.local.example.toml | jigbox.local.example.toml |
| docker/docker-constructor.py | docker/jigbox.py |
| docker/constructor_cli.py | docker/jigbox_cli.py |
| docker/versioning/constructor_project.py | docker/versioning/jigbox_project.py |
| ConstructorProject | JigboxProject |
| resolve_constructor_project | resolve_jigbox_project |
| constructor_project / constructor_project_root | jigbox_project / jigbox_project_root |
| ConstructorProjectBuildLock | JigboxProjectBuildLock |
| acquire_constructor_project_build_lock | acquire_jigbox_project_build_lock |
| _constructor_cache_root | _jigbox_cache_root |
| _bootstrap_constructor_project_lock_parent | _bootstrap_jigbox_project_lock_parent |
| constructor_cache_home | jigbox_cache_home |
| test_constructor_* / product-branded test names and helpers | test_jigbox_* / Jigbox equivalents |
| pi-cli-pi:latest | jigbox:latest |
| /run/pi-cli | /run/jigbox |
| /usr/local/lib/pi-cli | /usr/local/lib/jigbox |
| docker-constructor.runtime.* / docker-constructor.build.effective.toml | jigbox.runtime.* / jigbox.build.effective.toml |
| default cache child docker-constructor | jigbox |
| constructor-artifacts | jigbox-artifacts |
| io.docker-constructor.* / com.docker-constructor.* | io.jigbox.* / com.jigbox.* |
| package docker-constructor; repository alexvas/docker-constructor | jigbox; alexvas/jigbox |

Audit additional branded tags, build arguments, environment identifiers, text, fixtures and script defaults by role. Existing generic `project_root`, `project_state` names need not be renamed wholesale, but new or renamed boundary APIs retain the Jigbox qualifier when confusion with a workspace is possible. Preserve object constructor terminology, `docker/`, `docker.filesystem`, `docker.process`, `.docker-*`, upstream `pi`, `/opt/pi`, `/home/dev/.pi` and `pi-N`. Historical `pi-cli/versioning` cache references remain historical, not aliases for the new cache.

Alternative: generic `Project` types lose the distinction from workspace projects; mechanical replacement of every `pi` or `constructor` occurrence damages unrelated contracts.

### 2. One source cutover and clean rebuild

Change host/runtime literals, Dockerfile COPY paths, Python import layouts, entrypoint, verification and artifact mount paths together. Rename the executable with its mode preserved and route it to `docker.jigbox_cli`. No old wrapper, import shim or filename fallback is added. Preserve all command options and result semantics unrelated to names. Both generations of configuration, if present, are not ambiguous: only the new basenames are considered.

The new host CLI is not required to support an old image. Rebuild explicitly and perform host acceptance against `jigbox:latest`; do not infer that retagging an old image proves the new runtime layout.

### 3. Privacy boundaries precede any new build

Update `.gitignore`, `.dockerignore`, build-context confinement and source-overwrite guards as one unit with document names. Test wildcard COPY and ignore re-inclusion attacks against the new names. Rename the ignored local file in place during implementation without printing or committing its values; verify content preservation by a local equality/hash check whose content is not published. Keep explicit `[cache].dir` unchanged, even if its path contains the old name. Do not silently redirect author configuration.

All verification data is ephemeral local state under the selected project's generic `docs/verification/` root: summaries, inventories, runbooks, baselines and logs are never staged or committed. This change currently uses its `rename-project-to-jigbox/` child, but production policy does not contain that name. Git-ignore rules and source-fingerprint exclusions do not protect Docker contexts. Exclude the entire generic verification tree, including arbitrary future files and unrelated change names, from the effective context for the default repository root and any selected ancestor context containing it. Add repository `.dockerignore` defense in depth and force the context-relative subtree exclusion in production confinement after applicable user rules, including Dockerfile-specific ignore selection; later re-inclusion and wildcard COPY must not bypass it. A production assertion must stop before context transmission if the exclusion is missing, failed or unverifiable; reject contexts rooted within verification state rather than attempting to build it. Production computes the generic `<selected-project>/docs/verification` entry relative to the context, without discovering or reading payloads. Root `.gitignore` and `.dockerignore` protect the same whole tree even without nested guard files. No image build is allowed while effective context protection is missing.

Tasks 2.2/2.7 own synthetic negative tests and implementation, including default/ancestor contexts, re-inclusion, Dockerfile-specific precedence and wildcard COPY. Never use private payloads or hashes as fixtures. Tasks 2.6/2.22 test and implement the same production assertion in runner preflight, with zero image-build calls and sanitized incomplete evidence on failure. Task 2.26 includes these tests in the complete gate, and 2.27 reasserts against the final context/Dockerfile/ignore selection before accepting P2 without sending a context. P4 independently verifies a fresh preflight result under 4.1/4.2 and successful immediate pre-build assertion under 4.6. Source/context/ignore drift invalidates prior proof and requires reassertion, not reuse of historical evidence.

### 4. Cold default state, delayed inventory-based cleanup

Change only the default cache root to `jigbox`; preserve XDG fallback, private permissions, containment, canonical-project-path identity, retention and workspace neutrality. Do not import or modify old state. A configured explicit root can remain shared across the cutover, so identify the effective new root before proposing deletion. A checkout relocation also changes namespace identity and must precede final acceptance if the author chooses it.

Prepare a local working host runbook with read-only inventory commands, then fill explicit quoted legacy paths, container names and image references from the author's actual host. Never use broad masks, `docker system prune`, builder pruning, forced image removal, or automatic deletion. Check whether a legacy image ID also carries a new tag before removing references. Remove only reviewed old containers, if needed, followed by old image references and cache roots that are not used by the new installation. The author runs these commands only after acceptance; absence of host access is a pending task, not evidence of success.

### 5. Current contracts versus historical records

Maintain delta specs at the existing capability paths, including `constructor-project-root`; a capability path is not a public runtime alias. Do not rename historical directories, rewrite verification results or claim old checks apply to renamed source.

P2 stale-brand enforcement covers `docker/`, `tests/`, `scripts/`, `.github/`, `Dockerfile`, `.gitignore`, `.dockerignore`, `.env.example`, `.hadolint.yaml`, `pyproject.toml`, lock metadata, reviewed `jigbox.toml`, README translations, maintained `docs/` user/developer guides and additional maintained root configuration/template files included by P1. Record concrete guide/root-input file lists. Every additional tracked maintained root input must be included and assigned to task 2.16 or explicitly justified as non-applicable; no silent category exclusions. Task 2.16 updates `.env.example` commands/config references and application branding in `.hadolint.yaml` without changing configuration behavior or Hadolint rules. Require an injected-reference regression test inside the enforced set.

P1 inventories every assertion, import, import-baseline entry, signature string, node-ID literal and Dockerfile COPY expectation under `tests/enforcement/` that pins a renamed identifier/path, with file and old/new values. Task 2.18 updates the complete derived set, not a closed example list. Known examples include descriptor-close signatures/lock names, native-file/process COPY destinations, CI fixture imports/inventory paths, filesystem CLI import baseline and green-skip-policy node IDs. Preserve all existing assertions, failure semantics and source-selection rules; no deletion, skipping or weakening to accommodate the rename. Require successful imports/collection, synchronized actual test and policy node IDs, the complete focused enforcement suite and subsequent full `scripts/check-green`.

Record the inspected tracked-file list and source fingerprint for `.pi/**`, `docs/research/**` and root `AGENTS.md` in P1. Current inspected Pi workflow/research files contain no relevant branding; `AGENTS.md`'s `constructor inputs` refers to object-constructor arguments and stays unchanged. These are source-specific non-applicability dispositions, not permanent directory exclusions. P2's completeness audit rechecks them against the candidate, reassesses changed/new relevant files, and verifies every enforcement pin and maintained root input has a resolved disposition with no coverage gaps.

OpenSpec planning authority is separately tracked, not silently treated as history: enumerate each affected `openspec/specs/**` file as `pending sync` until the explicit sync/archive workflow. Enumerate each affected current file in every not-yet-reconciled active change directory as `pending reconciliation`, grouped by directory and resolved in P3.6. Include this change's old-to-new planning references in the ledger with their explanatory role. Record dispositions in `p2.md`; P2 acceptance allows enumerated pending planning work and does not depend on P3 or archive. P3 acceptance requires clearing required active-plan reconciliation, while main-spec pending sync remains an explicit workflow follow-up. Historical evidence, negative fixtures and cleanup guidance use their own narrow per-file dispositions, never a substitute classification for pending authoritative updates.

The exact trees `docs/verification/rename-project-to-jigbox/**` and `openspec/changes/rename-project-to-jigbox/**`, including directory names and contents, are not targets of subsequent mass branding replacement. Retain intentional old-name mapping, transition and historical references there; they are not unresolved product references or P3 reconciliation work. This does not freeze the files: targeted planning corrections, checkbox changes and new or corrected evidence remain permitted. It is not an exclusion for production source or other active planning changes; the generic ephemeral `docs/verification/**` root is separately outside maintained-source branding enforcement. Keep per-file evidence dispositions and all Git privacy and private-evidence Docker-context confinement requirements in force.

Use affected file lists, authority classifications and assigned follow-up as the planning inventory's completeness criteria. Match counts for main specs and other active changes are optional discovery aids, not acceptance thresholds. This change's mapping artifacts need only an explanatory-role disposition, and archives need only a historical/preserved disposition; do not maintain occurrence or archive file totals for them. Editing this change does not require recounting its old-name references. Per-file reconciliation, maintained-source stale-brand enforcement, source fingerprints and actual verification result counts remain required.

Keep local working verification under `docs/verification/rename-project-to-jigbox/`, separate from specifications and maintained guides. The whole generic `docs/verification/**` tree is ephemeral generated data outside Git, branding enforcement, source fingerprints and Docker contexts; only its storage/protection rules are versioned. Keep self-contained summaries and full diagnostics while needed, not indefinitely. Old identifiers in these data describe mapping, reconciliation, historical results and cleanup, not product authority.

After successful archive, offer optional cleanup of the original change's exact verification directory, separately from moving OpenSpec planning artifacts. Keep by default; require explicit approval of the full path, a verified implementation-repository root and non-symlinked ancestors, and reject ambiguity or pending preservation comparisons. Never delete automatically, sweep other changes, move verification data into archives or require old logs as permanent dependencies. A later need for proof triggers fresh checks. This retention policy does not weaken result capture, reviewed-skip policy, failure statuses or current-run acceptance requirements.

Reconcile other active proposals/designs/specs through a separate update-planning operation before their implementation resumes. Synchronize this change's approved deltas separately through OpenSpec sync/archive, not by modifying main specification text during apply. Preserve historical evidence inside active change directories too: active directory does not imply every file is current authority.

### 6. Automated host acceptance and evidence

Deliver importable `scripts/verify_jigbox_rename.py` plus executable thin `#!/bin/sh` wrapper `scripts/verify-jigbox-rename`, following `scripts/check-green` / `scripts/green_checks.py`. The wrapper selects the repository `.venv/bin/python`, reports a missing interpreter with nonzero status, and delegates without swallowing exit status. The module must not execute acceptance on import. Unit tests load it with `importlib.util.spec_from_file_location` under a unique module name, registering it in `sys.modules` when required by dataclasses, and inject command execution. Inventory tests must prove the module is included in lint/format/compile coverage and the shell wrapper is classified as non-Python; do not add an exclusion or weaken source selection. The author runs it once from the final checkout, supplying explicit absolute `--workspace`, `--extra-workspace`, `--pi-home` and `--output-dir` paths. The two workspaces must be distinct dedicated acceptance directories and Pi home must be a dedicated acceptance home, not the author's working Pi state. Reject missing inputs, overlapping unsafe paths and an existing output destination before checks or Docker execution. No implicit workspace/home selection, cleanup mode or skip-required-check switches are provided.

Before acceptance checks or any image build, run a documented host preflight: verify executable `.venv/bin/python` and the documented Python version, Ruff/ty availability, `pytest` and `xdist` imports through that interpreter, Node `24.18.0`, npm `11.16.0`, Docker client/daemon access and the prerequisites of `scripts/check-dockerfile`, including availability or successful retrieval of its configured pinned Hadolint image. Hadolint is Docker-backed; do not require a host-installed Hadolint binary. The wrapper's missing-interpreter error is an early nonzero bootstrap failure; the module records all other preflight results and actionable per-prerequisite reasons in incomplete evidence where possible. On preflight failure, mark dependent checks not-run, return nonzero and do not build an image or install host tools automatically. Preflight also invokes the production private-evidence confinement assertion from decision 3 against the actual context/Dockerfile/ignore selection. Missing, failed or unverifiable exclusion fails preflight, records a sanitized reason and prevents every image-build call. Reassert before building if that selection changed after preflight. Test these fail-closed cases with synthetic payloads and injected commands without Docker; a prior P2 result or Git-ignore check alone is not proof.

After successful preflight, the runner invokes bare `scripts/check-green` with no arguments; runner flags must not be forwarded or used to narrow that check. It then performs host `scripts/check-dockerfile`, facade configuration validation, a real facade build of `jigbox:latest`, a finite noninteractive facade launch, mount inspection, installed-Python import checks and facade build/runtime verification. Resolve supported facade flags during implementation from its actual API/help; tests and the runbook must contain the exact resulting commands. Inspect the launched container while alive using bounded readiness and execution deadlines, then release only resources created by this invocation. A successful command that never exercised the required launch/runtime behavior is not acceptance. Independent checks may continue after failure, but dependent steps are marked not-run with a reason, never passed.

This runner introduces subprocess/log-resource coordination; the rename's unchanged-lifecycle assumption does not apply to these new paths. Launch every coordinated command through `docker.process.OwnedProcess.launch`, selecting StopPolicy stages at launch rather than overriding shutdown. Stage work and child waiting share one total shutdown budget and local-cleanup reserve. Never independently signal, wait/reap or close borrowed children/pipes. Incomplete cleanup retains the same owners and continuation and is observed through `cleanup_status` / `wait_cleanup`, without a retry or new budget. Child exit is distinct from cleanup completion and external-work success; incomplete cleanup blocks runner success.

Specify one sole filesystem owner for every runner acquisition, transfer, wrapper and cleanup branch, including source reads, log capture/persistence, evidence writes and partial-failure reporting. Use `DirectoryDescriptor` for directory capabilities; immediately adopt raw fds into `OwnedDescriptor` after preparing constructor inputs before acquisition; adopt other already fd-owning streams into `OwnedStream`, never also their fileno. `OwnedProcess` internally owns captured pipes; the runner must not adopt borrowed pipes a second time. Python file wrappers over raw owned fds use `os.fdopen(owner.fd, ..., closefd=False)`. Import explicit filesystem submodules, preserve active operation failures over ordinary close failures, expose secondary cleanup diagnostics, attempt each independent release once and never retry close or rely on garbage collection. Sole-close failures fail acceptance. Document the concrete resource-to-owner mapping in implementation evidence.

Each run creates an owner-private host evidence bundle containing `summary.md`, machine-readable `results.json` and complete per-step stdout/stderr logs. The summary is self-contained: checked Git revision and source fingerprint, image ID and available digest, exact command forms with private argument values replaced by named placeholders, allowlisted tool/environment versions, actual per-step exit statuses, test/check counts, reviewed skips, warnings, limitations and final outcome. Unknown/unparseable result counts or skip disposition block acceptance rather than inventing counts. Full logs are private diagnostic artifacts, not implicitly publishable evidence; never dump the process environment, local TOML, credentials or its preservation hash. Use normal safe diagnostic modes, not revealing network output. A suspected sensitive output prevents publishing the bundle until reviewed. Only the sanitized summary is suitable for sharing, and it stays local too; neither summaries nor full logs are committed, archived with the plan or required permanently.

Fingerprint a sorted manifest of relative paths, executable modes and content hashes for maintained production/test/script/CI inputs, Dockerfile, ignore files, package/lock metadata and reviewed `jigbox.toml`, including untracked maintained source. Exclude `.git`, environments, caches, generated evidence, all ignored/private local configuration and acceptance directories. Record the manifest selection algorithm. Explicitly exclude `openspec/changes/rename-project-to-jigbox/**` and the entire generic `docs/verification/**` tree before reading bytes for acceptance hashing. Never hash files under `docs/verification/**`, including in auxiliary per-file inventories. The resulting maintained-source hash may be stored in a local verification report; the report itself is not a hash input. The fingerprint identifies maintained implementation inputs, not every staged repository file. Compute the same fingerprint before checks and after completion; a mismatch invalidates the run even if commands passed. Excluded-tree edits alone do not change source identity, but planning/coherence validation remains necessary, and changes affecting tested expectations or required behavior require fresh affected checks. Existing major-change and pre-commit green-gate rules remain unchanged. Also bind the launch and verification to the image ID inspected after this run's successful build; detect replacement of its tag. Metadata/log writing, missing prerequisites, interruption, timeout, incomplete invocation-resource cleanup, failed checks or missing mandatory observations produce a nonzero runner status and failed/incomplete evidence where writing remains possible. Interrupted or crashed runs must never leave a success marker. Re-runs require a new output directory and perform fresh checks rather than adopting previous success.

Tests use the importable module with injected command execution and synthetic logs to prove orchestration, preflight failure reasons and prevention of image building, bare argument-free `scripts/check-green` invocation, source-inventory compatibility, failure/skip/count handling, source drift, image binding, privacy and output-directory behavior without Docker. Every new acquisition, transfer, wrapper and cleanup branch also has operation-plus-close, sole-close, interruption, repeat-cleanup and independent-cleanup failure-injection coverage, plus handoff/concurrency where applicable. Assert sole release authority, primary-failure precedence with observable secondary close errors, all independent release attempts despite one failure, no second close or new shutdown budget on repeat cleanup, and no successful outcome while cleanup is incomplete. Exercise concurrent captured stdout/stderr and log finalization, launch-time stop-policy selection and observation of retained cleanup continuation. Synthetic orchestration tests do not replace these ownership tests. Real host behavior is accepted only by running the actual runner in P4. The runbook documents one copy-paste invocation and how to inspect/share its sanitized summary. P4 evidence is generated by this runner, not manually reconstructed by the author; reviewers only add their explicit acceptance decision and point to the bundle. It never deletes legacy caches/images/containers, prunes Docker, changes explicit cache configuration or edits/stages source. One-time legacy cleanup remains separate in P5.

## Risks / Trade-offs

- [Stale host/image path mismatch] → coherent source cutover and real rebuilt-image acceptance, including installed imports without host checkout.
- [Local configuration exposure] → ignore/confinement tests before build, private local rename and unchanged confidentiality rules.
- [Renamed tests bypass skip review] → update exact node IDs in `tests/green_skip_policy.py`; unapproved test skips or unexpected xfail/xpass outcomes cause `scripts/check-green` to fail and prevent acceptance.
- [Cold cache and extra disk usage] → accepted temporary cost; keep old resources until acceptance and avoid shared-root deletion.
- [Plans reintroduce old names] → classified active-plan reconciliation and separate spec synchronization.
- [External integration not observable here] → author checks GitHub name availability, renames repository, updates remote/integrations; no unsupported claim that external URLs were verified.

## Migration Plan

There is no data migration. Sequence the breaking cutover as follows:

1. Inventory naming authority and host resources read-only; preserve the old environment.
2. Perform the coherent rename, local companion rename, tests and maintained docs updates. Run `scripts/check-green` after each major implementation unit and on the final candidate, preserving full temporary output and actual statuses.
3. Coordinate GitHub rename/remote updates with the author. Local checkout relocation is optional; if chosen, complete it before final verification.
4. The author runs `scripts/verify-jigbox-rename` with explicit dedicated acceptance workspaces/Pi home and a new host output directory. It runs `scripts/check-green` against the final source state, then performs Dockerfile checking, configuration validation, actual build/launch, mount/import checks and build/runtime verification, recording each result automatically.
5. Review the runner-generated `summary.md` and `results.json`; record acceptance only when all required observations passed against the same source fingerprint and rebuilt image. Keep the sanitized summary as local ephemeral evidence while needed; private full logs stay local for diagnosis. Neither is committed or a permanent archive dependency. Any source edits invalidate previous final checks.
6. Only after those checks pass, the author reviews and executes the exact one-time cleanup commands on the host. Record the outcome separately; never delete shared/new state.

Before cleanup, rollback means restoring the prior coherent source/config names through an explicit author-approved operation and using the retained old image/state; no automated Git reset or local-file deletion is part of the implementation. After cleanup, rollback requires rebuilding/reacquiring old state. Do not execute rollback or cleanup implicitly.
