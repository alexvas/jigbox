# Tasks

## Binding execution contract

This entire document is mandatory, including unnumbered rules, tables, phase entry conditions and deliverables. A checked box means its stated completion criterion has been met and recorded, not merely attempted. Execute only after an explicit apply request. Updating this plan does not authorize implementation, host deletion, Git staging, commits or rollback.

### Scope and required outcomes

Deliver one breaking rename with no old-name wrappers, import shims, configuration fallback, cache migration or old-image compatibility. Preserve all behavior unrelated to product naming. The required mapping is:

| Existing identifier | Required identifier |
| --- | --- |
| docker-constructor.toml | jigbox.toml |
| docker-constructor.local.toml | jigbox.local.toml |
| docker-constructor.local.example.toml | jigbox.local.example.toml |
| docker/docker-constructor.py | docker/jigbox.py |
| docker/constructor_cli.py; docker.constructor_cli | docker/jigbox_cli.py; docker.jigbox_cli |
| docker/versioning/constructor_project.py | docker/versioning/jigbox_project.py |
| ConstructorProject; resolve_constructor_project | JigboxProject; resolve_jigbox_project |
| constructor_project; constructor_project_root | jigbox_project; jigbox_project_root |
| ConstructorProjectBuildLock | JigboxProjectBuildLock |
| acquire_constructor_project_build_lock | acquire_jigbox_project_build_lock |
| _constructor_cache_root | _jigbox_cache_root |
| _bootstrap_constructor_project_lock_parent | _bootstrap_jigbox_project_lock_parent |
| constructor_cache_home | jigbox_cache_home |
| test_constructor_* and product-branded test classes/helpers | corresponding test_jigbox_* and Jigbox names |
| pi-cli-pi:latest | jigbox:latest |
| /run/pi-cli | /run/jigbox |
| /usr/local/lib/pi-cli | /usr/local/lib/jigbox |
| docker-constructor.runtime.toml and tokenized runtime projections | jigbox.runtime.toml and corresponding jigbox.runtime.*.toml |
| docker-constructor.build.effective.toml | jigbox.build.effective.toml |
| default cache child docker-constructor | jigbox |
| constructor-artifacts | jigbox-artifacts |
| io.docker-constructor.*; com.docker-constructor.* | io.jigbox.*; com.jigbox.* |
| package docker-constructor | jigbox |
| current repository alexvas/docker-constructor | alexvas/jigbox |

Classify other product-owned tags, script defaults, environment/build arguments, messages and generated names in P1; replace only product branding. A Jigbox project owns configuration/build inputs; primary and extra workspaces are mounted user projects. Never rename a qualified Jigbox-project boundary to ambiguous `Project` or `project_root` merely for brevity. Existing generic names need not be changed wholesale.

Preserve `docker/`, package `docker`, explicit `docker.filesystem` submodule imports, `docker.process`, `.docker-local`, `.docker-generated`, `.docker-cache`, upstream Pi names, `/opt/pi`, `/home/dev/.pi`, `pi-N` allocation and genuine object-constructor terminology. Preserve existing capability paths, including `constructor-project-root`. Preserve historical evidence and archived plans, including historical files inside active change directories. Historical `pi-cli/versioning` references are not current lookup aliases.

Do not upgrade dependencies, install a new command into PATH, change workspace semantics, redesign lifecycles or implement unrelated pending changes. Do not edit main specifications or another change's planning text during code implementation; use the separate approved planning workflows specified in P3 and Workflow follow-up.

### Safety and responsibility

- The implementation agent edits repository code/tests/docs only during apply. The author performs GitHub rename, optional checkout relocation and all destructive host cleanup. External operations remain pending until evidence is supplied.
- The ignored local companion must retain identical bytes and remain ignored. Do not print, commit, embed in fixtures or publish its contents or preservation hash. Store its comparison state privately; durable evidence records only equality success/failure. Explicit `[cache].dir` remains unchanged even if it contains old branding.
- No old cache/image/container deletion is permitted before P4 acceptance. P1/P3 inventories are read-only. Never run general Docker/builder pruning, broad deletion masks, forced image deletion or automatic cache migration. Do not stop the running agent's environment to satisfy this plan; request author coordination instead.
- Before proposing cache deletion, reject any candidate equal to, inside, or containing an active new cache, workspace, Pi home or unrelated resource. Resolve actual host paths; do not infer host paths from container paths or use symlink-following deletion. An old explicit cache still used by Jigbox is protected, not a deletion candidate.
- Before proposing image removal, inspect image references and container users. Prefer exact old tag removal; an ID shared with a new tag must not be removed by ID. Do not guess resources from name substrings alone.

### Stage rules and evidence

Every phase executes RED, then GREEN, then INTROSPECT, then VALIDATE. No GREEN work starts before that phase's RED evidence exists. No later phase starts before every prerequisite phase has passed VALIDATE. Checkbox order is execution order within each stage unless a task explicitly states otherwise.

RED for product behavior means a test fails because the new behavior is absent, not because of syntax errors, missing tools or accidental import failures. For preparation/external/cleanup phases RED means an evidence-backed unmet readiness predicate; do not deliberately break working code or delete resources to manufacture RED. An already-satisfied predicate is recorded as such with fresh proof; never fabricate a failure or undo valid work. If every predicate is already satisfied, RED records that fact and GREEN verifies the existing deliverable rather than repeats a destructive operation.

Use `.venv/bin/python -m pytest <explicit-test-paths> -n 8 --dist loadfile --tb=short -q` for focused tests. Each test-writing task records its exact test paths/node IDs and expected assertion in the phase evidence before executing it; after a file rename, update that command explicitly. Focused tests do not replace `scripts/check-green`. Follow `docs/testing.md` and `docs/python-checks.md` for prerequisites and full checks. Required acceptance check is `scripts/check-green`: zero unresolved Ruff/ty findings, full-inventory format/syntax success, and the complete mandated parallel suite passing with only reviewed skips and no unexpected xfail/xpass. Never change skip policy to hide a regression.

Capture full stdout/stderr temporarily for every verification command and preserve its actual exit status. A nonzero verification command fails that criterion. Expected RED nonzero results demonstrate only RED, never acceptance. Do not use a filter/upload/tee status as runner status. Preserve warnings and limitations. Temporary logs need not be committed and must not be durable evidence links.

Create durable implementation evidence beneath `docs/verification/rename-project-to-jigbox/` during apply, not inside specifications: `inventory.md`, `p1.md` through `p5.md`, `host-runbook.md`, and `plan-reconciliation.md`. Evidence must include source revision plus a deterministic tracked/untracked maintained-source fingerprint (exclude private/ignored configuration bytes), exact commands, relevant Python/Node/npm/Docker environment, statuses, result counts, reviewed skips, significant warnings and limitations. Record private local preservation only as a Boolean. Name the image ID/digest for host acceptance. P4 facts must be collected automatically by `scripts/verify-jigbox-rename`, delivered in P2; the author must not be required to reconstruct commands, counts or statuses manually. The runner produces a private host bundle (`summary.md`, `results.json`, complete per-step logs); preserve only the sanitized self-contained summary as durable repository evidence in `p4.md`, with the review decision. Full logs remain private host diagnostics and need not be committed. A report without this information does not satisfy a task.

Run `scripts/check-green` after each completed major source unit and before any commit, not just the final phase. P2 is one coherent source unit; no intermediate host/runtime state may be represented as releasable. Source edits after acceptance invalidate the checked source fingerprint: repeat affected tests and run `scripts/check-green` against the final source state; Dockerfile/image-path edits additionally require fresh Dockerfile checking, rebuild and runtime acceptance. Downstream evidence must identify the revised prerequisite fingerprint. This is revalidation of the same ordered phases, not a forward dependency.

If tools, host access, author approval or required evidence are missing, leave the task unchecked and stop at the relevant boundary. Do not substitute a mock, old image retag or prose assertion for host acceptance.

### Stale-brand enforcement and pending planning dispositions

Task 2.19 enforces `docker/`, `tests/`, `scripts/`, `.github/`, `Dockerfile`, `.gitignore`, `.dockerignore`, `.env.example`, `.hadolint.yaml`, `pyproject.toml`, lock metadata, reviewed `jigbox.toml`, README translations, maintained `docs/` user/developer guides and additional maintained root configuration/template files included by the P1 inventory. P1 records the concrete guide/root-input file lists; every additional tracked maintained root input must be included and assigned to 2.16 or receive an explicit justified non-applicability disposition. Do not silently extend or exclude categories. Narrow historical/negative-test/cleanup literal exceptions within this set require per-file justification; the injected-reference regression test must inject into this enforced set and fail.

P1 must enumerate and inspect tracked `.pi/**`, tracked `docs/research/**` and root `AGENTS.md`, recording the exact checked file list and source fingerprint. The currently inspected `.pi/**` and research files contain no relevant branding; `AGENTS.md`'s `constructor inputs` means object-constructor arguments and must remain unchanged. Reverify these findings against the implementation candidate; they are source-specific dispositions, not permanent directory exclusions. Reassess changed files and newly discovered relevant references.

Do not require pending OpenSpec changes to be applied in P2. Enumerate every affected main-spec file under `openspec/specs/**` as `pending sync` until explicit sync/archive. Enumerate affected current-authority files for each not-yet-reconciled active change directory as `pending reconciliation`, grouped by directory, to be cleared through P3.6. Include explanatory old-to-new references in this change's artifacts with their stated role. Record these dispositions in `p2.md` and resolve active-plan entries in `p3.md` / `plan-reconciliation.md`; pending planning work is not a historical, negative-test or cleanup exception. P2 acceptance permits enumerated pending planning updates; P3 acceptance does not permit unresolved required active-plan reconciliation. Main-spec sync remains a separate workflow follow-up and does not block P2/P3.

Keep evidence at the established location for this plan, `docs/verification/rename-project-to-jigbox/`, explicitly separate from maintained guides. Enumerate these generated-artifact exceptions individually in `p2.md`: `inventory.md`, `p1.md`, `p2.md`, `p3.md`, `p4.md`, `p5.md`, `host-runbook.md`, `plan-reconciliation.md`. They may quote old identifiers only to describe mapping, reconciliation, historical results or cleanup, and are not user/developer documentation deliverables of 2.20/2.21. No blanket exception for `docs/verification/**`, `docs/` or all active changes is allowed. Privacy requirements still apply. Generated evidence stays outside the source fingerprint.

### Host acceptance runner contract

Deliver importable `scripts/verify_jigbox_rename.py` and executable thin `#!/bin/sh` wrapper `scripts/verify-jigbox-rename` in P2; do not defer implementation to host acceptance. Follow the `check-green` / `green_checks.py` precedent: wrapper selects repository `.venv/bin/python`, emits a nonzero missing-interpreter error, and delegates preserving actual exit status; module import performs no acceptance actions. Unit tests use `importlib.util.spec_from_file_location` with a unique module name (register in `sys.modules` when required) and injected command execution. Source-inventory tests must prove Python-module inclusion in lint/format/compile and shell-wrapper classification as non-Python, without exclusions or weakened inventory rules. Its required options are `--workspace`, `--extra-workspace`, `--pi-home`, `--output-dir`, each an explicit absolute path. Both workspaces must be distinct dedicated acceptance directories; Pi home must be a dedicated acceptance home. Reject missing/unsafe overlapping inputs and existing output destinations before effects. Do not silently mount working Pi state or infer author paths. Document supported facade flags from the implemented CLI; do not invent flags in the runbook.

First perform host preflight before acceptance checks or any image build: verify executable `.venv/bin/python`, documented Python version and Ruff/ty availability, `pytest` and `xdist` importable through that interpreter, Node `24.18.0`, npm `11.16.0`, Docker client/daemon access and prerequisites of `scripts/check-dockerfile`, including access to its configured pinned Hadolint image (local availability or successful retrieval). Do not require a host Hadolint binary. Bootstrap interpreter absence produces a nonzero wrapper error; otherwise record per-prerequisite status and actionable failure reason in runner evidence. A failed preflight returns nonzero, marks dependent steps not-run and prevents image builds; do not auto-install host tools. Unit tests must prove failure reasons and zero image-build calls for missing prerequisites.

After preflight, the runner invokes bare `scripts/check-green` with no arguments against the final source state; do not forward runner arguments or narrow its scope. It then performs: host Dockerfile checking; facade configuration validation; actual facade build of `jigbox:latest`; finite noninteractive facade launch; live mount inspection; image-local Python import checking without source checkout; facade build/runtime verification including primary/extra 1:1 workspace mounts and dedicated Pi home. Bound readiness and execution waits. Release only invocation-created helper resources, not old resources. Continue independent checks where possible; mark blocked dependent steps not-run with reasons. Never reinterpret nonzero status as success.

All new runner subprocess coordination must use `docker.process.OwnedProcess.launch`, with StopPolicy stages selected at launch, not shutdown overrides. Stage work and child waiting share one total shutdown budget and local-cleanup reserve. Borrowed children/pipes must not be independently signalled, waited/reaped or closed. Observe incomplete cleanup through the same owners' `cleanup_status` / `wait_cleanup`; repeated cleanup must not relaunch shutdown or allocate a new budget. Child exit alone does not prove cleanup completion or successful external work.

Name exactly one filesystem owner for every new runner acquisition, transfer, wrapper and cleanup branch: use `DirectoryDescriptor` for directories and child operations; immediately adopt raw fds into `OwnedDescriptor` with constructor inputs prepared before acquisition; adopt other already fd-owning streams into `OwnedStream` without separately owning their fileno. Captured child pipes are internally owned by `OwnedProcess`; do not adopt borrowed pipes again. Python wrappers over owned raw fds use `os.fdopen(..., closefd=False)`. Apply this to source reads, logs, summaries/results and partial-evidence writes, not only the happy path. Import explicit filesystem submodules. Preserve active operation failures over ordinary close failures, expose secondary diagnostics, attempt every independent release once, and never retry close or rely on garbage collection. A sole-close failure or incomplete cleanup prevents acceptance. Task 2.6 must cover these new paths with operation-plus-close, sole-close, interruption, repeat-cleanup and independent-cleanup tests, plus handoff/concurrency where applicable.

Produce owner-private `summary.md`, `results.json` and complete per-step stdout/stderr logs beneath the new host output directory. Summary/results contain the checked revision, deterministic source fingerprint, actual post-build image ID/available digest, commands with private values replaced by named placeholders, allowlisted tool/environment versions, actual statuses, test/check counts, reviewed skips, warnings, limitations and outcome. Raw logs are private diagnostics, not publication-ready. Do not dump environment variables, private TOML, credentials or private configuration hashes; use safe diagnostics, not revealing network output. Suspected sensitive output requires review before sharing. The sanitized summary must be self-contained without permanent raw-log retention.

The source fingerprint covers sorted relative paths, executable modes and bytes of maintained production/test/script/CI inputs, Dockerfile/ignore files, package/lock metadata and reviewed `jigbox.toml`, including untracked maintained inputs. Exclude private/ignored configuration, `.git`, environments, caches, generated evidence and acceptance directories; document the selection algorithm. Compute before and after checks using identical selection. Any change invalidates acceptance. Bind launch/verification to the image ID from this run's successful build; tag replacement fails acceptance. Missing tools/observations, failed checks, unparseable mandatory counts/skip disposition, output-write failure, interruption, timeout or incomplete helper cleanup yield nonzero status and failed/incomplete evidence where writing remains possible. No interrupted/crashed run leaves a success marker. Re-runs require a fresh output destination and fresh checks.

### Phase DAG

| Phase | Depends only on | Deliverables required to exit |
| --- | --- | --- |
| P1 Preparation | none | classified inventory, executable host-runbook draft, private preservation baseline, baseline `scripts/check-green` evidence |
| P2 Coherent rename | P1 | renamed implementation/configuration, tested executable host acceptance runner, regression tests, maintained docs, successful `scripts/check-green` results and audit evidence |
| P3 External coordination | P2 | author-confirmed repository/checkout state, reconciled active planning references and evidence |
| P4 Final acceptance | P3 | successful `scripts/check-green` on the final source state, host Dockerfile check, rebuilt image, real launch/runtime verification and acceptance record |
| P5 Deferred cleanup | P4 | exact author-approved cleanup commands, author execution results, post-cleanup usability evidence |

The edges are P1 → P2 → P3 → P4 → P5. No phase may depend on a later phase or require a later deliverable to pass. P1's runbook contains commands/checks, not future acceptance results. P5 alone fills destructive targets and executes author-reviewed cleanup. A phase is complete only when every box in its four stages is checked and all listed deliverables exist.

## 1. P1 — Preparation (depends on none)

Entry: implementation has been explicitly requested; old resources remain untouched.

### RED

- [ ] 1.1 Assess inventory readiness; completion: `p1.md` names each missing classification, host prerequisite and preservation baseline, or provides fresh proof that it already exists. Do not claim the current old-name source is defective merely because rename work is pending.

### GREEN

- [ ] 1.2 Produce the rename inventory; completion: `inventory.md` lists each current authoritative old-name path/reference, required replacement or per-file disposition and concrete maintained-guide/root-input file sets, covering hidden scripts/CI, ignored-file names and active plans without exposing ignored contents. Explicitly include `.env.example`, `.hadolint.yaml`, `_bootstrap_constructor_project_lock_parent`, `constructor_cache_home` and evidence-script `CONSTRUCTOR_*` producers/consumers. Inventory every assertion, import, import-baseline entry, signature string, node-ID literal and Dockerfile COPY expectation under `tests/enforcement/` that pins a renamed identifier or path; record file, old value and required equivalent, not just the example files in 2.18. Give each additional tracked maintained root configuration/template an enforced-set/task assignment or justified non-applicability disposition. Record the checked tracked-file list and fingerprint for `.pi/**`, `docs/research/**` and `AGENTS.md`, confirming source-specific non-applicability and preserved object-constructor wording. Enumerate affected main specs as pending sync and affected current files grouped by active change directory as pending reconciliation, not history.
- [ ] 1.3 Establish the private local-companion baseline; completion: a private comparison mechanism can later report byte equality and `p1.md` records only baseline established plus whether an explicit cache override exists, without its value or hash.
- [ ] 1.4 Write the host-runbook draft; completion: `host-runbook.md` supplies concrete read-only Docker image/container inspection commands, host cache inspection instructions, required build/run/verify command forms and explicit placeholders for author-selected paths. Destructive commands are marked unavailable until P5 and no guessed targets appear.
- [ ] 1.5 Record verification prerequisites; completion: `p1.md` records actual project Python/pytest/xdist/Ruff/ty and reviewed Node/npm availability against testing docs, plus whether Docker/Hadolint host checking requires author execution; missing mandatory local tools are resolved before 1.8.

### INTROSPECT

- [ ] 1.6 Audit inventory exclusions; completion: `p1.md` explains why each retained constructor/Pi/Docker reference is non-branding or historical, and identifies current authority separately from evidence inside active changes.
- [ ] 1.7 Audit runbook safety; completion: `p1.md` confirms no destructive command can be mistaken for a P1 step, host/container paths are distinguished, and shared explicit cache/image-ID hazards are stated before commands.

### VALIDATE

- [ ] 1.8 Establish the baseline `scripts/check-green` result; completion: `scripts/check-green` exits zero with full captured output and required summary in `p1.md`. If baseline fails, record it and stop; do not silently absorb unrelated fixes into the rename.
- [ ] 1.9 Accept P1 deliverables; completion: `p1.md` lists the inventory, runbook and private-baseline status, confirms 1.1–1.8 criteria, and records the baseline source fingerprint. No product source has been renamed and no legacy resource has been deleted.

## 2. P2 — Coherent source rename (depends on P1)

Entry: P1 VALIDATE passed. Keep all changes below within one coherent candidate; do not launch/build an intermediate state.

### RED

- [ ] 2.1 Add new-name configuration regression tests; completion: recorded tests fail on expected path assertions for `jigbox.toml`/`jigbox.local.toml`, old-only rejection, both-generation new-only selection and no workspace/ancestor/installation fallback. Keep imports executable against the pre-rename source so RED is meaningful.
- [ ] 2.2 Add new-name privacy regression tests; completion: recorded tests fail because new reviewed/local names are not yet protected against wildcard COPY, ignore re-inclusion or authoritative-source overwrite, using synthetic configuration only.
- [ ] 2.3 Add new-name cache regression tests; completion: recorded tests fail on Jigbox default-root assertions and cover absolute/absent/relative XDG, unchanged explicit override, untouched legacy roots and workspace-neutral canonical-project identity.
- [ ] 2.4 Add new-name runtime contract tests; completion: recorded tests fail on expected new image, projection/artifact paths, installed Python prefix and BuildKit context while asserting upstream Pi paths and `pi-N` remain unchanged. Do not use missing imports as the expected failure.
- [ ] 2.5 Add public identity contract tests; completion: recorded tests fail on old executable/module paths, package metadata, branded label/script defaults or maintained documentation, with path presence/content assertions rather than failed test collection.

- [ ] 2.6 Add host-runner regression tests; completion: tests load `scripts/verify_jigbox_rename.py` using `importlib.util.spec_from_file_location` with a unique module name and required `sys.modules` registration; import has no acceptance effects. Tests prove source-inventory classification of the Python module and shebangd shell wrapper, argument-free `scripts/check-green` execution, and preflight reason reporting/nonzero outcome/no image-build calls for missing venv, pytest/xdist, reviewed Node/npm, Ruff/ty or Docker/Hadolint prerequisites. Injected-command tests fail on missing runner behavior, not unavailable Docker, and specify required check order/dependencies, real child exit-status preservation, partial evidence, timeout/interruption, unknown skips/counts, before/after source drift, image-ID/tag binding, private output, no-overwrite, required explicit acceptance paths, repeat-run isolation and prohibition on legacy deletion/prune. Add failure-injection tests for every new acquisition, transfer, wrapper and cleanup branch: operation-plus-close preserves the operation failure and exposes secondary close diagnostics; sole-close fails acceptance; interruption releases or retains explicit continuation; repeat cleanup performs no second close or new shutdown budget; independent cleanup attempts every independent release once even if another fails. Test applicable handoff failure and concurrent stdout/stderr/log-finalization paths. Assert commands launch through `OwnedProcess.launch` with launch-selected StopPolicy, one total shutdown budget/local-cleanup reserve, and incomplete cleanup remains non-successful and observable through the same owners' `cleanup_status` / `wait_cleanup`. Record exact test commands, lifecycle case-to-path coverage and assertion failures in `p2.md`.

### GREEN

- [ ] 2.7 Protect the new configuration names; completion: `.gitignore`, `.dockerignore`, build-context confinement and source-overwrite guards pass 2.2's focused tests before any Docker build. Keep old-name exclusions until 2.8 finishes if needed to protect the still-present local file.
- [ ] 2.8 Rename configuration files; completion: reviewed/example files use the required new names, the ignored author companion has identical bytes, `git check-ignore jigbox.local.toml` succeeds, and old live configuration paths are absent. If a destination already exists, stop without overwriting and request author resolution.
- [ ] 2.9 Update configuration resolution; completion: project selection, shared document validation and local-companion consumers pass all 2.1 tests and retain schema/diagnostic confidentiality behavior.
- [ ] 2.10 Rename the CLI executable and importable facade; completion: `docker/jigbox.py` delegates to `docker.jigbox_cli`, direct and interpreter help invocations succeed equivalently, the executable bit and portable Python shebang are preserved, and old branded wrappers/modules are absent. Do not stage files to establish mode evidence.
- [ ] 2.11 Rename qualified Jigbox-project APIs; completion: the mapping for types, module, resolver, fields, arguments, lock API and test-only cache hook is reflected in all imports/callers/patches, and focused project-selection/locking tests pass without ambiguous workspace boundary names.
- [ ] 2.12 Change default cache identity; completion: all 2.3 tests pass and explicit author cache configuration bytes remain unchanged; no migration, deletion or chmod of legacy roots has been introduced.
- [ ] 2.13 Change host/runtime path contracts; completion: launcher, entrypoint, installer, rendering and verifiers agree on `/run/jigbox/jigbox.runtime.toml`, `/run/jigbox/runtime-artifacts` and renamed generated basenames, and related 2.4 tests pass.
- [ ] 2.14 Change image-internal packaging; completion: Dockerfile COPY/import paths use `/usr/local/lib/jigbox`, default image references use `jigbox:latest`, and image-layout/source tests pass without relocating the `docker` package or upstream Pi assets.
- [ ] 2.15 Rename BuildKit context identity; completion: Dockerfile consumers and execution/dry-run renderers use `jigbox-artifacts`, with prospective-state, attestation and immutable snapshot tests passing unchanged except identifier expectations.
- [ ] 2.16 Rename remaining product-owned operational identifiers and maintained root inputs; completion: inventoried labels, build arguments, environment identifiers, helper-script tags/defaults and CI references have matching producers/consumers, and focused contract tests pass. `.env.example` references `jigbox.toml` and `./docker/jigbox.py`; `.hadolint.yaml` uses Jigbox terminology for this application. Every additional root input from P1 is updated or has its recorded justified disposition. Preserve configuration behavior, all Hadolint rules and external standardized variable names; verify focused root-template/configuration checks.
- [ ] 2.17 Rename package and lock metadata; completion: project/lock names are `jigbox` and comparison with the P1 baseline proves dependency versions and dependency selections did not change.
- [ ] 2.18 Rename branded test identities; completion: update every P1-inventoried assertion, import, import-baseline entry, signature string, node-ID literal and Dockerfile COPY expectation under `tests/enforcement/` to its recorded renamed equivalent. Examples, not an exhaustive list: `test_descriptor_close_convergence.py` signatures/bootstrap/acquire lock names; `test_native_file_contract.py` and `test_process_integrated_convergence.py` COPY destinations; `test_ci_fixture_isolation.py` renamed test-module imports/inventory paths; `test_filesystem_convergence.py` CLI import baseline; `test_green_skip_policy.py` node-ID literals. Test filenames/classes/helpers and IDs in both policy modules agree with actual renamed tests; imports and full collection succeed with no tests lost or newly skipped because of the rename. Run `.venv/bin/python -m pytest tests/enforcement -n 8 --dist loadfile --tb=short -q` and require success without deletion, skipping or weakening of existing assertions, failure semantics or source-selection rules; also require the later complete `scripts/check-green` run in 2.26. Record every old/new pair, collection-count comparison and exact commands/results in `p2.md`, explaining added tests.
- [ ] 2.19 Add stale-brand enforcement; completion: an enforcement test scans exactly the production/automation/test/CI/config/maintained-documentation set in the binding enforcement section and detects an injected stale reference inside that set. `p2.md` enumerates per-file historical/negative-test/cleanup exceptions and the eight named generated evidence files separately from pending-sync main specs and pending-reconciliation active-plan files. No unclassified affected planning file remains. P2 passes with enumerated pending planning work, not with unexplained current-source references; it must not require P3 reconciliation or archive. No blanket docs/scripts/active-change exclusion or weakened existing gate is permitted.
- [ ] 2.20 Update maintained user documentation; completion: Russian/English/Chinese READMEs have equivalent new-name build/run/update/maintenance commands, new image/cache/config names and explicit Jigbox-project/workspace terminology, verified by the documentation tests and a recorded translation checklist.
- [ ] 2.21 Update maintained developer documentation; completion: CLI/API, cache, safety, runtime, test-command references and current repository URLs match the implemented mapping and related focused documentation checks pass. Existing specifications and historical evidence are not edited.

- [ ] 2.22 Implement the host acceptance runner; completion: importable `scripts/verify_jigbox_rename.py` plus thin executable `#!/bin/sh` wrapper `scripts/verify-jigbox-rename` implement the binding layout, preflight and bare argument-free `scripts/check-green` invocation, and pass 2.6's orchestration and lifecycle tests and the binding host-runner contract, with no Docker required by its unit tests. Deliver a resource-to-owner table in `p2.md` naming the sole owner of every acquired directory, raw descriptor, fd-owning stream and captured child pipe, including source reads, logs and evidence writes. Use `OwnedProcess.launch` for subprocess coordination and select StopPolicy stages at launch; preserve one total shutdown budget/local-cleanup reserve and the same incomplete-cleanup continuation. Use explicit `docker.filesystem` owners as specified in the host-runner contract. Verify failure precedence, one release attempt per resource, all independent releases attempted and no success with incomplete cleanup. No required-check bypass or legacy-cleanup mode is exposed.
- [ ] 2.23 Document the one-command host workflow; completion: `host-runbook.md` includes a copy-paste runner invocation with all four required absolute-path options, prerequisite checks, dedicated acceptance-directory guidance, bundle inspection/sharing instructions and failure/re-run instructions; documentation tests match the implemented `--help` and command forms.

### INTROSPECT

- [ ] 2.24 Audit rename completeness; completion: every P1 inventory entry, including every enforcement pin and maintained root input, has a verified replacement or justified disposition; fresh hidden/current-source scans contain no unexplained old authority and all mapping pairs have producer/consumer checks in `p2.md`. Verify the concrete enforced file lists include all applicable inventoried root inputs and no occurrence is hidden by an incomplete list. Recheck `.pi/**`, `docs/research/**` and `AGENTS.md` non-applicability against the candidate file list/fingerprint, reassessing changed/new relevant files rather than reusing stale findings. Pending OpenSpec sync/reconciliation remains explicitly separated under the binding rules and does not become a forward dependency.
- [ ] 2.25 Audit privacy and scope; completion: `p2.md` records private companion equality, ignored status, preserved explicit override, unchanged upstream/Docker namespaces, absent compatibility machinery and no unrelated dependency/behavior changes; no private bytes or hashes appear in evidence or diff output.

### VALIDATE

- [ ] 2.26 Validate the coherent candidate with `scripts/check-green`; completion: `scripts/check-green` exits zero on the complete renamed source, with complete temporary output, exact status/counts, every reviewed skip and source fingerprint in `p2.md`. Unknown skips or unexpected xfail/xpass block completion.
- [ ] 2.27 Accept P2 deliverables; completion: `p2.md` links the exact focused test commands/results and scope audits, lists implementation/test/doc deliverables, confirms 2.1–2.26 criteria, and states that no old resource was deleted or intermediate image accepted.

## 3. P3 — External coordination and planning consistency (depends on P2)

Entry: P2 VALIDATE passed. This phase must not change product behavior.

### RED

- [ ] 3.1 Assess external readiness; completion: `p3.md` records fresh evidence for GitHub name/repository/remote state, author checkout-location decision and active-plan reconciliation status, marking each unmet predicate explicitly without assuming GitHub redirects prove completion.

### GREEN

- [ ] 3.2 Obtain the author's repository rename result; completion: author-confirmed evidence identifies `alexvas/jigbox` as the renamed repository, not merely an edited link. If the name is unavailable, stop and revise the plan with the author.
- [ ] 3.3 Update the checkout remote after author approval; completion: `git remote -v` points to the renamed repository for fetch/push and preserves the selected transport; no staging, commit or unrelated Git configuration change occurred.
- [ ] 3.4 Resolve external callers/integrations; completion: every caller/integration inventoried in P1 has a recorded author-confirmed update or an explicit evidence-backed non-applicability disposition in `p3.md`; an unavailable required integration remains pending.
- [ ] 3.5 Fix the final checkout location; completion: the author records either no relocation or completed relocation, and `p3.md` records the final canonical Jigbox-project path and verified effective cache ownership/location privately where sensitive. Do not move an active agent checkout implicitly.
- [ ] 3.6 Reconcile active plans through the separate approved update-change workflow; completion: `plan-reconciliation.md` resolves each P2 pending-reconciliation entry by change directory and affected file through approved planning edits or an explicit explanatory-reference disposition, preserving historical evidence. `p3.md` records the resolution for every required active-plan entry; unapproved/unresolved affected plans block P3, not P2, and do not authorize code-apply edits. Main-spec pending-sync entries remain explicit until the separate sync/archive follow-up.

### INTROSPECT

- [ ] 3.7 Audit external evidence; completion: `p3.md` distinguishes author-observed remote/host facts from agent-local facts and contains no unsupported availability or integration success claim.
- [ ] 3.8 Audit planning reconciliation boundaries; completion: `plan-reconciliation.md` confirms required active-plan entries are cleared, main-spec pending-sync files remain explicitly enumerated, existing capability paths/historical evidence are preserved, and no main-spec synchronization or unrelated implementation occurred during code apply.

### VALIDATE

- [ ] 3.9 Validate final-path local readiness; completion: new CLI help and local configuration validation succeed from the final checkout, the P2 maintained-source fingerprint is unchanged or `scripts/check-green` has passed again after source changes, and no old namespace was adopted/deleted merely due to relocation.
- [ ] 3.10 Accept P3 deliverables; completion: `p3.md` records 3.1–3.9 evidence, final repository/checkout state and reconciliation ledger, with no unresolved external prerequisite before host acceptance.

## 4. P4 — Final checks and real host acceptance (depends on P3)

Entry: P3 VALIDATE passed and the tested runner was delivered in P2. The author supplies dedicated acceptance paths and a fresh host output destination using the exact invocation documented by 2.23. All check commands and results below are executed/captured by that single runner invocation; reviewers inspect its generated evidence, not manually recreate it. Missing or incorrect runner behavior requires a source fix, another successful `scripts/check-green` run and a new host run before acceptance.

### RED

- [ ] 4.1 Assess acceptance readiness for the current source; completion: `p4.md` identifies missing or stale results for `scripts/check-green`, Dockerfile validation, new-image build, real launch and runtime verification, with the required source fingerprint. Existing old images or retagging do not satisfy these predicates.

### GREEN

- [ ] 4.2 Obtain the author's host runner execution; completion: the author runs the documented `scripts/verify-jigbox-rename` command once with explicit acceptance paths and supplies the generated sanitized summary/results plus actual runner exit status. Full logs remain available privately for diagnosis; missing host access leaves the task pending.
- [ ] 4.3 Verify the generated `scripts/check-green` result; completion: runner evidence records `scripts/check-green` status zero, complete test/check counts, reviewed skips and warnings on the final source fingerprint; no manual transcription substitutes for collected results.
- [ ] 4.4 Verify the generated Dockerfile result; completion: runner evidence records host `scripts/check-dockerfile` status zero with environment and command identity.
- [ ] 4.5 Verify the generated configuration result; completion: runner evidence records facade validation status zero for the selected renamed project without configuration mutation.
- [ ] 4.6 Verify the generated image-build result; completion: runner evidence records successful actual facade build and post-build image ID/available digest for `jigbox:latest`, with launch/verification bound to that ID rather than an old-image retag.
- [ ] 4.7 Verify the generated launch/isolation result; completion: runner evidence proves finite real facade launch, primary/extra 1:1 mounts, primary working directory, dedicated Pi home, read-only `/run/jigbox/jigbox.runtime.toml` and individual selected artifacts under `/run/jigbox/runtime-artifacts`, with no reviewed/local configuration or cache-root mount.
- [ ] 4.8 Verify the generated Python-import result; completion: runner evidence records a successful image-local runtime-installer/filesystem import check under `/usr/local/lib/jigbox` with the source checkout absent from import paths.
- [ ] 4.9 Verify the generated tool/runtime result; completion: runner evidence records successful facade build/runtime verification, exact safe command forms and check counts for the accepted image, with required tools working and no missing mandatory observations.

### INTROSPECT

- [ ] 4.10 Audit acceptance provenance; completion: every P4 result refers to the same final source candidate and rebuilt image, no retag/mock or filtered result substitutes for a required check, and evidence distinguishes build success from launch/runtime success.
- [ ] 4.11 Audit protected legacy state; completion: fresh read-only host inventory confirms old resources have not been deleted by the rename, and the effective new cache/image and any shared explicit cache are marked protected for P5.

### VALIDATE

- [ ] 4.12 Accept the new installation; completion: `p4.md` preserves the runner's sanitized self-contained summary and explicit review of 4.1–4.11, including equal before/after source fingerprints, consistent image ID, successful runner/required-step statuses and no blocking limitations. The author does not manually compose check results. Only this acceptance permits entry to P5.

## 5. P5 — Author-only legacy cleanup (depends on P4)

Entry: P4 VALIDATE passed. The agent prepares/reviews commands; only the author executes destructive host commands. No new cleanup utility/service is introduced.

### RED

- [ ] 5.1 Assess cleanup readiness; completion: `p5.md` records fresh read-only legacy inventory, missing target approvals and protected-resource comparisons, or proves that no legacy target remains. Do not delete anything to obtain this evidence.

### GREEN

- [ ] 5.2 Finalize exact cache deletion targets; completion: the host runbook lists author-reviewed quoted canonical legacy paths with existence/type checks and explicit non-overlap proof against active Jigbox storage, workspace/Pi-home paths and unrelated resources. Shared active overrides and symlinked/ambiguous candidates are excluded; unresolved candidates block deletion.
- [ ] 5.3 Finalize exact Docker deletion targets; completion: the runbook lists reviewed old container names if necessary and exact old image references, with fresh container-user/image-tag checks and protection for the new image ID/tags. No broad selector, force removal or builder/system prune appears.
- [ ] 5.4 Deliver the author-executable cleanup block; completion: `host-runbook.md` contains ordered precondition checks, exact stop/remove/cache commands for only 5.2/5.3 targets, fail-stop instructions on any error and a no-op disposition if inventory is empty. The block requires author confirmation of P4 acceptance and does not include private configuration values.
- [ ] 5.5 Obtain confirmation that old processes are stopped; completion: the author supplies host evidence that no targeted old process/container still uses the deletion candidates, without stopping the active agent/new environment implicitly.
- [ ] 5.6 Obtain author cleanup execution results; completion: the author reports actual commands and exit statuses for the reviewed block, or confirms the approved no-op inventory. Leave unchecked until received; the agent must not execute deletion or infer it from command delivery.

### INTROSPECT

- [ ] 5.7 Audit cleanup scope; completion: read-only post-cleanup inventory shows targeted legacy resources absent, protected new/shared resources present and no general prune performed, with any unexpected removal or failed command treated as a blocking incident in `p5.md`.

### VALIDATE

- [ ] 5.8 Verify post-cleanup usability; completion: an author-run launch and applicable runtime verification of the same accepted `jigbox:latest` image succeed after cleanup, and the active effective cache remains usable; record exact commands/statuses in `p5.md`.
- [ ] 5.9 Accept change completion; completion: `p5.md` identifies all P1–P5 accepted deliverables, confirms no unchecked required tasks or unresolved safety incidents remain, and records cleanup scope/results without claiming historical checks apply to changed source.

## Workflow follow-up

- Synchronize approved deltas to main specifications through an explicitly invoked OpenSpec sync/archive workflow; do not perform synchronization as an implementation task or rename capability directories.
- Review and archive only after the contract's tracked tasks and author-only host operations are satisfied. Archive itself is outside tracked implementation progress.
