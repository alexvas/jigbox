# Tasks

## Binding execution contract

This checklist defines the complete scope and acceptance conditions for implementation of `remove-rtk-integration`. Every task and phase deliverable is required. Check a box only when its own stated completion criterion is demonstrated. This planning update does not start implementation or authorize cleanup now.

### Required outcomes

| ID | Acceptance condition |
| --- | --- |
| O1 | The reviewed inventory, model, effective projection, serialization and Docker arguments no longer support RTK. Removing its schema registration makes old entries ordinary unknown input, rejected by existing generic closed-schema validation before external effects. No named blacklist, dedicated rejection branch, special diagnostic, optional placeholder or migration handler is introduced. |
| O2 | Update discovery has no RTK target, provider request, result or suggestion; remaining configured dependencies retain their discovery behavior. |
| O3 | Selected prebuilt inputs are exactly rustup, uv and fd. RTK is not downloaded, put in snapshots/manifests, built or copied into the runtime image. Pi derived environments and evidence remain included independently. |
| O4 | Startup and verification no longer invoke RTK initialization, telemetry, version or integration commands. Remaining tool/extension validation and fd integrity/cache isolation remain effective. |
| O5 | Maintained product documentation, including all three README translations, has no RTK mentions. No migration, cleanup, backup or rollback guide is added. Target capability specifications also contain no RTK concepts, including negative guarantees and legacy/cleanup scenarios. This change's proposal/design/tasks, historical artifacts and local evidence may describe the removal; they are not enduring capability requirements. |
| O6 | During execution of this change only, the sole user's identified Pi integration leftovers are cleaned: accessible targets by the implementer, inaccessible residuals through exact commands given to the user. The actual final cleanup and Pi startup result are verified; unrelated state is preserved. |
| O7 | No recurring cleanup hook, new public cleanup command, RTK-specific cache purge, retention exception, or dedicated RTK presence/absence or migration test is added. Existing affected tests are adapted to remaining functionality and all mandatory checks pass. |

### Scope, limits and pitfalls

- Remove RTK only. Preserve remaining reviewed pins, tool interfaces, extension setup, artifact integrity/evidence, cache publication/retention, workspace behavior and ownership rules. Do not implement image-owned extensions or refactor process/descriptor lifecycles.
- Do not add new RTK regression suites, RTK recording doubles, absence assertions, sentinel images or migration rehearsals. Update existing tests/fixtures and retarget generic artifact behavior to fd where RTK used to be the example. Existing tests for a removed RTK-only feature may be removed, but generic integrity/cache/provider coverage must survive.
- Do not add dedicated unknown-RTK schema rules or assertions. Retain existing generic unknown-field/unknown-extension validation and tests; after removal they handle former configuration on the same basis as any unknown input. The target specs must not add special behavior for old cached bytes, configuration or integration files.
- One-time operational verification is required; permanent tests asserting RTK presence/absence are not. In particular, verifying the user's actual cleanup result is not a request for a reusable migration feature or test suite.
- No automatic cleanup belongs in shipped build/run/verify code. One-time cleanup is performed by execution commands during apply, not a new repository script. Do not delete source files or user state during this planning workflow.
- Do not guess that the agent's `$HOME` is the user's host Pi home. Resolve the actual selected Pi home and host/container mount mapping first. Do not delete arbitrary `*rtk*` matches, follow symlinks to delete targets, recurse over `agent/`, or overwrite shared settings wholesale. Stop and ask if a candidate's identity or a settings edit is ambiguous.
- No backup/rollback procedure is required. Automatic cleanup may remove only confirmed RTK integration files and explicit loading references, preserving unrelated settings. Inaccessible targets require concrete host-side manual commands and verification output, not silent omission.
- Use the supported direct-Docker constructor interface and current `jigbox` paths. No current Compose file exists; do not recreate one or restore historical names from older spec text.
- Do not edit other active changes, main specs or archives during implementation. This change's planning artifacts may only receive task completion checkmarks then. Reconciliation with `add-locked-image-owned-pi-extensions` and `rename-project-to-jigbox` remains separate approved planning work; do not restore their stale RTK behavior.

### Phases and dependency DAG

```text
P1 Cohesive RTK removal and current documentation
 │
 ▼
P2 One-time user cleanup and host acceptance
```

| Phase | Direct prerequisites | Required deliverables |
| --- | --- | --- |
| P1 | None | Complete RTK graph removal; adapted existing tests/fixtures and fd validation procedure; current product documentation without RTK; diff review; successful host Dockerfile check and G. |
| P2 | P1 accepted | Actual Pi-home/target inventory; completed accessible cleanup; exact manual residual commands and verified results where needed; real build/startup and fd integrity/cache evidence; final Dockerfile check, G and local acceptance summary. |

Dependencies point only to earlier phases. Do not start P2 before P1 VALIDATE passes. Within each phase execute RED → GREEN → INTROSPECT → VALIDATE in the listed order. P1 contains the mutually dependent schema/consumer edits because splitting them would leave required imports/fields broken. Each task has one objective; individual edits inside P1 are not releasable phase boundaries. Do not introduce temporary RTK compatibility stubs to pretend an incomplete graph is accepted.

### Verification protocol

1. Read `docs/testing.md` before implementation and provision its Python/pytest-xdist and reviewed Node/npm prerequisites. Run repository checks from repository root.
2. RED means establish the relevant before-state and expose the changes needed. For existing test adaptation, update remaining-tool fixtures/expectations first and record any resulting assertion failures before production changes. A passing baseline is valid recorded information, not a failed test. Do not invent RTK absence tests or infrastructure failures to manufacture RED. P2 RED is the actual cleanup preflight; the existing fd integrity negative control runs within the phase5 procedure during P2 GREEN.
3. Existing full-suite command: `.venv/bin/python -m pytest tests -n 8 --dist loadfile --tb=short -q`. Mandatory gate: `scripts/check-green`, preserving every existing required check. Dockerfile gate: host `scripts/check-dockerfile`. Host artifact integration procedure: `scripts/validate-phase5` after its fd adaptation.
4. Capture complete stdout/stderr temporarily and preserve the actual runner exit status before summarizing. No filtered pipeline substitutes for a check. Every nonzero verification status is unsuccessful; RED failures are historical before-state evidence only. An expected inner fd-tamper rejection counts only when the enclosing procedure validates the intended integrity failure and exits 0.
5. Each phase VALIDATE requires G: zero unresolved Ruff/ty diagnostics, successful full-inventory format/syntax checks and complete mandated parallel pytest, with only reviewed environmental/non-applicability skips. Unknown skips and unexpected xfails/xpasses block acceptance. Source changes invalidate prior results; repeat affected review/checks. Run G after any additional cohesive implementation unit and before any commit.
6. Host Docker/BuildKit is required for host tasks. If unavailable, leave those boxes unchecked and report blocked, not passed. Likewise, an inaccessible host cleanup target is not complete merely because commands were provided; require direct verification or user-supplied output establishing the final state.
7. Record concise results in `docs/verification/remove-rtk-integration/summary.md`: checked source fingerprint excluding verification output, exact commands, relevant environment, actual statuses, counts, warnings, reviewed skips and limitations. Separate historical RED/pre-cleanup observations from final results. Keep cleanup paths/results local to evidence or the conversation, not product docs. Never stage/commit verification data, change the index without permission, or use container-local temporary paths as durable evidence links.

## 1. P1 — Cohesive RTK removal and current documentation

**Prerequisites:** None. **Deliverables:** O1–O5 and the implementation constraints of O7; adapted existing tests and fd procedure; current docs; host Dockerfile check and G. O6 is deliberately deferred until P2 so the user's extension is not cleaned before a working replacement exists.

### RED

- [ ] 1.1 Inventory the current RTK graph using `rg -n -i rtk docker Dockerfile jigbox.toml scripts tests README.md README.en.md README.zh.md` and inspection of affected modules; completion requires a local before-state list covering schema/model, projection/rendering, update targets, materialization/snapshot, Dockerfile, startup/verification and product-doc references. Treat rg exit 1 as no matches; inspection errors must be resolved.
- [ ] 1.2 Adapt existing build/provider/snapshot fixtures and generic assertions to the remaining dependency set before production removal; completion requires recorded test IDs and exact pytest commands showing the intended remaining-tool expectations, with any old-graph assertion failures distinguished from setup/import errors. Retarget generic RTK artifact-change examples to fd rather than adding RTK absence tests.
- [ ] 1.3 Adapt existing startup/verification test expectations to the remaining supported behavior; completion requires obsolete RTK initialization/telemetry/version assertions removed without adding absence assertions, and the existing unrelated setup, tool and extension checks retained and runnable with recorded baseline results.

### GREEN

- [ ] 1.4 Remove the complete reviewed RTK stage from `jigbox.toml`; completion requires a diff showing every other reviewed dependency value unchanged.
- [ ] 1.5 Remove RTK model/schema support and compatibility exports in `docker/versioning/model.py`, `inventory.py`, and `docker/versions.py`; completion requires existing inventory tests from 1.2 and generic unknown-input tests to pass using the remaining-tool model, with no optional placeholder, named rejection rule or special diagnostic.
- [ ] 1.6 Remove RTK effective resolution and projection/build-vector mappings in `effective.py` and `rendering.py`; completion requires the affected existing projection round-trip and argument-rendering tests to pass without retaining retired data fields.
- [ ] 1.7 Remove RTK update targets and replacement-block mappings in `updates.py`; completion requires the existing update/provider tests to pass for all remaining configured dependencies, including fd suggestions.
- [ ] 1.8 Remove RTK artifact selection/admission/snapshot filename entries in `build_materialization.py`, `logical_resource.py`, and `build_snapshot.py`; completion requires existing materialization/snapshot/orchestration tests to pass using rustup/uv/fd and the retained Pi derived environment/evidence.
- [ ] 1.9 Remove RTK Dockerfile arguments, stage and final runtime copy; completion requires inspection of the actual stage/input graph to show only the removed RTK edges changed and fd still consuming its named-context artifact with SHA-256 verification.
- [ ] 1.10 Delete entrypoint RTK initialization/telemetry setup, messages and related failure exits; completion requires existing startup tests from 1.3 to pass with unrelated installer, privilege drop and workspace behavior preserved. Do not add conditional registration or cleanup.
- [ ] 1.11 Remove RTK command/expectation entries from `docker/versioning/verification.py` and `docker/verify-runtime.sh`; completion requires existing verification tests from 1.3 to pass while remaining exact-version, Rust component and extension checks stay enabled.
- [ ] 1.12 Adapt `scripts/validate-phase5` to fd-based smoke, tamper and cache-boundary checks; completion requires the procedure still to distinguish digest rejection from generic build failure and to retain rustup/uv/Pi/OpenSpec cache eligibility checks, without RTK targets or new removal-specific test machinery.
- [ ] 1.13 Complete adaptation of all affected existing tests to the remaining functionality; completion requires every fixture/case identified in 1.2/1.3 to have a recorded disposition: adapted, retargeted to fd for generic coverage, or removed solely because it exercised an unsupported RTK-only feature. No new RTK presence/absence or migration tests may be introduced.
- [ ] 1.14 Remove RTK references from maintained product documentation, including `README.md`, `README.en.md`, `README.zh.md` and applicable maintained files under `docs/` outside verification evidence; completion requires equivalent current component descriptions in all translations and zero remaining RTK product-doc mentions. Do not replace removed text with migration, cleanup, inventory-compatibility or cache advice about RTK.

### INTROSPECT

- [ ] 1.15 Review the complete resulting dependency graph against O1–O4; completion requires a recorded source/diff review tracing inventory through updates, snapshot, Dockerfile and runtime, with no surviving managed RTK consumer or newly introduced compatibility path. This is one-time review, not a permanent absence test.
- [ ] 1.16 Review preservation of unrelated contracts; completion requires a recorded diff review confirming unchanged remaining pins, fd integrity/stage isolation, Pi evidence, cache retention/publication, extension validation and workspace behavior, plus no new resource-ownership or cleanup code.
- [ ] 1.17 Review documentation and test scope against O5/O7; completion requires no RTK product-doc text, no new removal-specific test suite or absence assertions, and preserved generic remaining-tool coverage. Exclude OpenSpec planning/history and ephemeral evidence from the product-doc condition.

### VALIDATE

- [ ] 1.18 Run the affected existing test files selected in 1.2/1.3 with `.venv/bin/python -m pytest <recorded-file-list> -n 8 --dist loadfile --tb=short -q`; completion requires the concrete expanded command recorded and exit 0. The placeholder must be replaced with actual existing paths before execution.
- [ ] 1.19 Run host `scripts/check-dockerfile`; completion requires exit 0 with captured full output/status on the P1 source state.
- [ ] 1.20 Run `scripts/check-green`; completion requires G and a source-bound local evidence entry for the complete P1 candidate. Do not start user cleanup if this gate is unsuccessful.

## 2. P2 — One-time user cleanup and host acceptance

**Prerequisites:** P1 VALIDATE accepted; access to host Docker/BuildKit for integration. **Deliverables:** O6 completed on the user's actual Pi home; exact residual commands if needed and verified execution; real build/startup/fd evidence; final host Dockerfile check, G and local acceptance summary. No persistent cleanup script, documentation, backup workflow or test suite is delivered.

### RED

- [ ] 2.1 Identify the actual Pi home selected by the user and its host/container mount mapping; completion requires an exact recorded path/mapping or user confirmation. Do not substitute the agent home merely because it is accessible; unresolved identity blocks cleanup.
- [ ] 2.2 Inventory confirmed RTK integration leftovers only within that selected home; completion requires exact paths for generated extension files such as `agent/extensions/rtk.ts` and exact explicit loading references, with access/permission and symlink status recorded. Ambiguous files/settings require clarification before inclusion; no broad wildcard deletion list is acceptable.
- [ ] 2.3 Record the initial cleanup state and unrelated settings to preserve; completion requires a concrete expected-after-state for the targets in 2.2 and a record of unrelated settings sufficient to review targeted edits. If no RTK leftovers exist, record that as already clean; do not fabricate a RED defect or a migration rehearsal.

### GREEN

- [ ] 2.4 Automatically remove accessible, confirmed RTK integration files from the exact target list during this change's execution; completion requires each accessible file's deletion or already-absent state recorded. Use exact file paths, do not follow symlinks to targets, do not remove parent directories or modify inaccessible host state by guessing another path.
- [ ] 2.5 Remove accessible, confirmed explicit RTK loading references from shared settings; completion requires a targeted settings diff showing only those references removed and every unrelated setting preserved. If no references exist, record not applicable; ambiguity blocks editing rather than permitting wholesale rewrite.
- [ ] 2.6 Give the user exact manual commands for any inaccessible residual targets/references; completion requires commands shown in the conversation with concrete quoted paths, the required host/machine specified and a verification command for each result. A verified standard host layout may use `rm -- "$HOME/.pi/agent/extensions/rtk.ts"`; do not give that command unless the user's host HOME/layout was established in 2.1. If nothing remains inaccessible, explicitly report that no manual cleanup is needed.
- [ ] 2.7 Verify completion of automatic and manual cleanup against the full target list; completion requires directly observed results or user-supplied output establishing that identified files/loading references are gone and unrelated settings preserved. Merely sending commands does not complete this task; wait for results when necessary.
- [ ] 2.8 Build the candidate image through the current supported constructor build CLI on the Docker-capable host; completion requires exit 0 and recorded exact command, source fingerprint and image identity. Do not use an old tagged image as evidence for the new source.
- [ ] 2.9 Restart Pi using the cleaned actual Pi home through the supported launch path; completion requires observed successful startup, remaining configured extensions available, and the reported loaded-extension state consistent with the cleanup in 2.7. If the agent cannot observe the host session, obtain user-supplied output; do not create a permanent RTK load/absence test.
- [ ] 2.10 Run existing configured-tool verification against the built image; completion requires all remaining tool/version/component/extension checks to pass with recorded command and actual status, without introducing an RTK-specific inspection test.
- [ ] 2.11 Run `scripts/validate-phase5` on the host; completion requires enclosing exit 0 proving intended fd SHA-256 tamper rejection and fd-only invalidation with unrelated rustup/uv/Pi/OpenSpec cache eligibility. Record exact invocation and outputs; arbitrary package-extraction failure alone is not a digest proof.

### INTROSPECT

- [ ] 2.12 Review cleanup boundaries and results against O6/O7; completion requires every inventoried target accounted for, any manual results verified, unrelated state preserved and confirmation that no cleanup command was embedded in shipped code or product docs. Do not generalize this one-time procedure into a maintained feature.
- [ ] 2.13 Review integration evidence for stale or unsupported claims; completion requires image identity/source agreement, actual remaining-tool and extension startup observations, and no unavailable host step, nonzero check or unverified manual action presented as success.
- [ ] 2.14 Review overlapping plan conflicts without editing them; completion requires a recorded note that the existing active changes remain untouched and their RTK blocks need separate approved reconciliation before conflicting apply/archive operations.

### VALIDATE

- [ ] 2.15 Run final host `scripts/check-dockerfile` on the final source state; completion requires exit 0 and captured status/output.
- [ ] 2.16 Run final `scripts/check-green` on that source state; completion requires G, all skips reviewed and source-bound results. Cleanup of external user state does not replace source verification, and source checks alone do not prove cleanup.
- [ ] 2.17 Finalize `docs/verification/remove-rtk-integration/summary.md`; completion requires an O1–O7 result table with source fingerprint, exact commands, image identity, environment, statuses/counts, warnings/limitations and verified one-time cleanup results. All phase deliverables, including user-executed residual cleanup, must be complete; otherwise report blocked. Verify evidence is not staged without changing the index.

## Workflow follow-up

- Obtain separate approval to reconcile the overlapping RTK blocks in `add-locked-image-owned-pi-extensions` and `rename-project-to-jigbox` before their conflicting behavior is applied/archived. Do not silently edit those artifacts during this implementation.
- Before sync/archive, verify the four delta-spec files contain no RTK references and their merged target retains every unrelated requirement/scenario; use the explicit requirement replacements recorded in design, not negative absence/legacy/cleanup requirements. One-time cleanup remains design/task execution work only.
- Before sync/archive, compare overlapping main-spec blocks with then-current approved plans. Request planning reconciliation where necessary; preserve unrelated behavior and do not restore RTK from stale full requirement blocks.
