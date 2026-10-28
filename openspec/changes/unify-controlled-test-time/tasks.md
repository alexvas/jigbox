# Tasks

## Binding implementation contract

This document is the implementation contract for `unify-controlled-test-time`. Every unchecked task is required. A task may be checked only after its stated completion criterion is satisfied. Completing implementation means completing every task, not merely obtaining one passing test run.

### Scope and required outcomes

1. Inspect the entire `tests/` tree, including tests with no direct time calls that inherit timing behavior from imported helpers, fixtures, launch functions, factories and adapters.
2. Deliver shared test-only clock support in `tests/clock_support.py`, with focused tests in `tests/test_clock_support.py`. Use the same clock core for equivalent semantics; preserve specialized semantics explicitly rather than forcing an invalid abstraction.
3. Unify the stage clock and fixed-clock cases in `tests/test_process_stop_policy.py`, `_policy_time` in `tests/test_process_compatibility_action_gate.py`, supervisor progression in `tests/test_npm_environment_phase4_lifecycle.py`, and interrupted-join accounting in `tests/enforcement/test_ci_lifecycle_scheduling.py`.
4. Migrate every suitable candidate found by the inventory. Suitability means its proof concerns logical policy time or timing-independent fault/ownership behavior, and the scenario can explicitly control advancement and settle its workers without changing the assertion's meaning. Retain real integration/bounded-return proofs, non-equivalent specialized clocks and independent-timeline cases with a test-specific reason. Mixed tests must preserve their real integration proof even if a logical policy proof is extracted.
5. Restore `test_each_action_boundary_preserves_primary_and_independent_release` to two 0.01-second stages, a 0.025-second reserve, and 0.08-second total grace. Preserve every existing action-sequence, error-authority and release assertion.
6. Update `docs/testing.md` as the mechanism becomes usable. It must instruct implementers of suitable new tests to use shared support and distinguish policy time, synchronization and real watchdogs.
7. Deliver a reconciled local inventory and source-state-specific verification summary under `docs/verification/unify-controlled-test-time/`. This directory is ephemeral and must never be staged or committed.

### Constraints and prohibited shortcuts

- Do not change production files, production APIs, product requirements, dependencies or runner configuration. In particular, do not add `clock=` to `OwnedProcess.launch`.
- Do not inflate policy deadlines, grace, stage caps or reserves to tolerate contention. A separately named real test watchdog is allowed only for coordination that is not the timeout behavior under test.
- Do not weaken error identity/precedence, exact action calls, single release, independent cleanup, retained-owner, repeat-observation or worker-settlement assertions. Do not accept zero starts where a test requires one start.
- Do not replace real subprocess, signal, pipe, blocked-callback or bounded-return integration evidence with virtual-only checks.
- Do not globally replace attributes of the standard-library `time` module, `Event.wait` or `Thread.join` in shared support. Patch the selected module reference and selected owner events/hooks. Existing narrowly filtered fault interception may remain when it is the fault boundary being tested.
- Clock reads do not advance time. Only named scenario boundaries may advance it. One selected wait timeout is charged once, not once per observer or thread. Already-signalled events consume no simulated timeout; an interrupt consumes only explicitly modelled expenditure.
- Keep each patched time domain active from initialization of its timestamps through settlement of its participating workers. Do not restore real time while an owner still uses logical timestamps. Release scenario barriers in `finally` blocks.
- One module-patched context has one timeline. Do not attempt independent per-owner clocks in that context or automatically advance all concurrent waits. Retain such cases with a specific reason instead of adding production seams.
- Preserve resource ownership in migrated fixtures: existing `OwnedProcess` remains the coordinator and existing filesystem owners remain the sole release authorities. Do not introduce new descriptor acquisitions, release wrappers or independent child signalling/reaping for this refactor.
- Do not modify planning artifacts during implementation except task completion boxes. Store inventories, RED evidence, review findings and verification results in the local verification directory.

### Phase execution rules

Each phase executes **RED → GREEN → INTROSPECT → VALIDATE**, in that order. Finish every task in a stage before beginning the next stage. RED tests may intentionally fail; no later phase starts until the current phase's VALIDATE stage is complete. A phase's deliverables include its review record and passing validation evidence, not only its source changes.

Each RED task identifies the expected failure and the exact command or inspection that demonstrates it. A collection/import failure counts as RED only where the task expressly permits an absent new helper/API. Environment errors and unrelated failures never count. A flaky scheduling failure is not required: use a deterministic barrier or a controlled, temporary mutation of the property under test. Record the selected mutation, expected diagnostic and actual result. Remove mutations before GREEN completion. Never leave disabled tests or accept xfail as the final implementation.

For audit/documentation-only work, RED is a rejected incomplete deliverable, not an artificial product bug. For final acceptance, RED exercises the acceptance procedure against a copied, intentionally incomplete evidence set; it does not modify production or invalidate the actual source candidate.

If a RED probe does not detect the intended defect, repair the probe before implementing. If an INTROSPECT task finds a defect, correct the same phase's work and rerun its affected tests before VALIDATE. This is rework inside the phase, not a new dependency on a later phase.

Stop and report rather than silently reducing scope when a candidate cannot be classified, a planned proof cannot be retained, a required worker cannot be settled safely, or satisfying a task would require a prohibited production change. Unknown skips, unexpected xfails/xpasses and unresolved diagnostics block acceptance. If a required full gate fails for an unrelated reason, preserve the failure, report the blocker and do not mark the phase validated.

### Commands and evidence protocol

Run commands from the repository root in the documented project environment; reread `docs/testing.md` and `docs/python-checks.md` first. Capture complete stdout/stderr to a temporary file and preserve the command's actual exit status before summarizing. Never use a filtered pipeline as the verification command.

- `FOCUSED(paths)` means the exact command `.venv/bin/python -m pytest <paths> -n 8 --dist loadfile --tb=short -q`, with `<paths>` replaced by the explicit files selected by that task. Record the expanded command before running it. No deselection, failure exclusions or warning suppression are permitted.
- `GATE` means `scripts/check-green` with `GREEN_CHECKS_WORKERS` unset, so the documented local default is eight. Successful validation requires actual exit status 0, all mandated source checks, reviewed applicability/environment skips only, and no unexpected xfails/xpasses.
- `REPEAT(paths, 20)` means execute the expanded `FOCUSED(paths)` command 20 separate times, preserving each status and result. All 20 must pass. Do not retry failures until they disappear; a failure blocks acceptance and requires diagnosis and fresh verification after correction.
- Record each phase's checked revision, presence of local changes, exact commands, relevant environment, actual statuses, result counts, significant warnings, skips and limitations. Content and index fingerprints are optional, not acceptance requirements. Full logs may remain temporary; the local summary must be self-contained without permanent links to container-local temporary files.
- Staging and verification-document edits do not invalidate checks. Changes to checked code, tests or configuration affecting checks require fresh verification; applicability is judged by those changes, not by index state or fingerprint equality. Run GATE after each completed cohesive implementation unit, even if it is smaller than the phase, and on the final candidate. A successful RED is negative evidence only and never substitutes for a passing check.

### Deliverable inventory format

Use `docs/verification/unify-controlled-test-time/inventory.md` for the audit. Each row must contain: stable test identity; materially different parameter cases; direct/transitive timing source; helper/fixture callers; proof obligation; classification; chosen adapter or retention reason; phase assignment; migrated/retained outcome; focused verification command/result.

Allowed classifications are `frozen-policy`, `explicit-progression`, `barrier-coordination`, `real-integration`, `specialized-clock`, `independent-timeline`, and `non-executable-match`. The last category covers source-contract assertions and strings, not tests that happen to be hard to migrate. No candidate may be left as `unknown`, and no retention may use only "out of scope", "flaky" or "too difficult" as its reason.

### Dependency DAG and phase gates

| Phase | Depends on | Required deliverables |
| --- | --- | --- |
| P1 | None | Current-state baseline; complete candidate inventory; explicit migration/retention classification |
| P2 | P1 | Clock core; core tests; initial clock documentation |
| P3 | P2 | Scoped time/wait/watchdog adapters; adapter tests; usage documentation |
| P4 | P3 | Four reference mechanisms unified; scheduling regression coverage |
| P5 | P4 | Eligible process/lifecycle migrations; original matrix budgets restored |
| P6 | P5 | Dispatcher logical callback/drain tests migrated |
| P7 | P6 | Remaining suitable repository candidates migrated; inventory fully reconciled |
| P8 | P7 | Repeated regression verification; final green gate; acceptance summary |

The only phase edges are P1 → P2 → P3 → P4 → P5 → P6 → P7 → P8. Transitive earlier dependencies are implicit in this chain. Do not add a forward or circular dependency. A new issue is resolved in the current phase or reported as a blocker; do not defer required current-phase deliverables to a later phase. Documentation and tests belonging to a phase must land in that phase.

## 1. P1 — Current-state audit and candidate classification

Deliverables: baseline, inventory and audit review. Dependency: none.

### RED

- [x] 1.1 Establish the audit rejection criteria by evaluating a deliberately incomplete copy of an inventory containing only direct time-call matches; completion criterion: a local RED record identifies the missing transitive callers and at least one non-executable false positive, and rejects that inventory as incomplete.

### GREEN

- [x] 1.2 Record the current source/environment baseline; completion criterion: the local baseline names the checked revision, presence of local changes, Python/Node/npm versions and prerequisite availability, and explicitly labels earlier reported results as historical.
- [x] 1.3 Enumerate direct timing sites throughout `tests/`; completion criterion: the inventory includes reviewed searches for clock APIs, deadlines/budgets, sleeps, waits/joins, timeout doubles and existing timing fixtures, with every match assigned a test or non-executable identity.
- [x] 1.4 Trace timing behavior through shared helpers and fixtures to their test callers; completion criterion: every timing-bearing shared helper has its caller set recorded, and newly discovered callers appear in the inventory even without direct clock references.
- [x] 1.5 Classify and assign each candidate to a migration phase or retention category; completion criterion: every row uses an allowed classification, identifies the proof to preserve and has a specific mechanism or retention reason, including materially different parameter cases.

### INTROSPECT

- [x] 1.6 Review inventory completeness against direct sites and transitive caller relationships; completion criterion: a local review lists reconciled counts, verifies inclusion of all four reference mechanisms, process faults, captured helpers, dispatcher, npm, presentation, activity-monitor, networking and evidence/cache families, and reports zero unclassified candidates.

### VALIDATE

- [x] 1.7 Validate the real inventory using the rejection criteria from 1.1; completion criterion: the local validation record accepts the inventory and demonstrates that the deliberately incomplete copy is still rejected.
- [x] 1.8 Run baseline GATE; completion criterion: actual exit 0 and a self-contained baseline result record, or an explicit blocker with this task left unchecked.

## 2. P2 — Manual clock core

Deliverables: `ManualClock` core, focused core tests and initial documentation. Dependency: P1.

### RED

- [x] 2.1 Add core contract tests in `tests/test_clock_support.py`; completion criterion: FOCUSED on that file fails because the new clock API is absent or its required behavior is missing, and the RED record identifies that exact cause. Cover read purity, finite origin, valid advance, invalid advance with no mutation, journal snapshots and concurrent advances.

### GREEN

- [x] 2.2 Implement the side-effect-free manual clock and validated explicit advancement in `tests/clock_support.py`; completion criterion: tests prove monotonic reads, finite time, rejection of negative/nonfinite/overflowing deltas without state mutation, and deterministic sums for exact-representable test increments.
- [x] 2.3 Implement thread-safe progression journaling; completion criterion: tests prove each accepted advance is recorded once, snapshot consumers cannot mutate internal state and concurrent advances lose no updates or journal entries.
- [x] 2.4 Document the clock core in `docs/testing.md`; completion criterion: the section shows explicit advancement and read purity, identifies logical time as distinct from wall time and maps its example to a passing focused test.

### INTROSPECT

- [x] 2.5 Review clock state and locking; completion criterion: the local review confirms that rejected operations change neither time nor journal, returned observations do not expose mutable internals and read frequency cannot change elapsed time.

### VALIDATE

- [x] 2.6 Run FOCUSED on `tests/test_clock_support.py`; completion criterion: actual exit 0 with core results recorded.
- [x] 2.7 Run GATE; completion criterion: actual exit 0 and current-state evidence for the completed clock-core unit.

## 3. P3 — Scoped adapters and real watchdogs

Deliverables: module-local time patching, selected wait/pause/accounting/watchdog adapters, focused adapter tests and usage documentation. Dependency: P2.

### RED

- [x] 3.1 Add adapter contract tests to `tests/test_clock_support.py`; completion criterion: FOCUSED on that file fails for absent adapter behavior, specifically module isolation, event result semantics, selected timeout charging, partial interruption expenditure, unchanged repeat-observation budget and exceptional restoration. An absent new adapter import is allowed as the initial failure only.

### GREEN

- [x] 3.2 Implement module-local time-reference replacement; completion criterion: tests prove untouched operations delegate to real time, unrelated modules retain their clocks and the selected module reference is restored after normal exit, assertion failure and control-flow interruption. Reject overlapping incompatible clock contexts for the same module with an actionable error.
- [x] 3.3 Implement the selected stage-pause adapter; completion criterion: tests prove one selected pause advances only the requested finite nonnegative duration and never advances merely because a clock was read.
- [x] 3.4 Implement selected event-timeout modelling; completion criterion: tests prove an already-set event returns true without advancing, a modelled unsignalled timeout returns false and charges exactly its interval, and unbounded simulated waits are rejected explicitly rather than advanced by `None`. Real synchronization is delegated through a separate real-wait path.
- [x] 3.5 Implement explicit partial-expenditure accounting for interrupted waits/joins; completion criterion: tests prove the scenario-specified partial interval is charged once, the original exception object is preserved, and repeated result observations do not create a new deadline or expenditure.
- [x] 3.6 Implement scoped attachment to selected owner events/startup hooks; completion criterion: tests prove attachment occurs before the selected worker begins using the wait, unrelated owners/events are untouched and all replaced attributes/hooks are restored after exceptional exits once participating workers are settled.
- [x] 3.7 Implement separately named real-watchdog coordination support; completion criterion: tests prove actual readiness/completion is required for success, watchdog expiry reports failure, and watchdog waiting advances no logical time and fabricates no completion. Do not apply it to a wait whose timeout semantics are the test subject.
- [x] 3.8 Document adapters in `docs/testing.md`; completion criterion: runnable examples mapped to focused tests cover frozen time, stage progression, supervisor timeout and interrupted-join accounting, and explain pending-loop termination, shared timelines, patch lifetime and real integration exclusions.

### INTROSPECT

- [x] 3.9 Review adapter boundaries; completion criterion: the local review identifies every advancement owner and confirms no global standard-library patching, no automatic charging of arbitrary concurrent waits and no path restoring clocks before the scenario's workers are settled.

### VALIDATE

- [x] 3.10 Run FOCUSED on `tests/test_clock_support.py`; completion criterion: actual exit 0 with adapter results recorded.
- [x] 3.11 Run GATE; completion criterion: actual exit 0 and current-state evidence for the adapter unit.

## 4. P4 — Four reference mechanisms

Deliverables: four reference migrations, scheduler-independence regressions and matching documentation examples. Dependency: P3.

### RED

- [x] 4.1 Establish deterministic negative probes for the four reference proof obligations; completion criterion: locally recorded probes detect respectively scheduler-charged stage expiry, frozen-policy stage omission under a real-clock mutation, incorrect supervisor timeout charging, and interrupted-join budget restart/double charging. Use barriers or temporary mutations; identify the expected assertion for each and do not rely on a flaky run.

### GREEN

- [x] 4.2 Replace `Clock` and equivalent time patches in `tests/test_process_stop_policy.py` with shared support; completion criterion: FOCUSED on that file passes with unchanged stage-deadline arithmetic, immediate progression and complete action-sequence assertions.
- [x] 4.3 Replace `_policy_time` internals in `tests/test_process_compatibility_action_gate.py` with shared support; completion criterion: FOCUSED on that file passes with unchanged failure authority, action calls, repeat cleanup and worker-settlement assertions.
- [x] 4.4 Replace supervisor progression in `tests/test_npm_environment_phase4_lifecycle.py` with shared support; completion criterion: FOCUSED on that file passes and preserves the original requested-interval and deadline assertions.
- [x] 4.5 Replace interrupted-join clock accounting in `tests/enforcement/test_ci_lifecycle_scheduling.py` with shared support; completion criterion: FOCUSED on that file passes with unchanged partial-expenditure, remaining-budget and repeat-observation assertions.
- [x] 4.6 Add or adapt targeted regressions under `tests/enforcement/` for scheduler independence; completion criterion: each probe from 4.1 passes on the migrated source and rejects its recorded temporary defect, with all mutations removed afterward.
- [x] 4.7 Align `docs/testing.md` examples with the four migrated mechanisms; completion criterion: each documented example points to an existing passing test and uses the actual helper API rather than pseudocode presented as executable code.

### INTROSPECT

- [x] 4.8 Review the four migrations and their inventory rows; completion criterion: the local review confirms preserved proof obligations, identifies real versus logical waits explicitly and reports no surviving equivalent local clock implementation at these reference sites.

### VALIDATE

- [x] 4.9 Run FOCUSED with all four reference files and `tests/test_clock_support.py`; completion criterion: actual exit 0 with expanded command and results recorded.
- [x] 4.10 Run GATE; completion criterion: actual exit 0 on the completed reference-migration state.

## 5. P5 — Process policy and lifecycle migrations

Deliverables: eligible process migrations, restored original matrix budgets and barrier-based coordination where applicable. Dependency: P4.

### RED

- [x] 5.1 Establish negative probes for each distinct process timing mechanism selected by the inventory; completion criterion: a probe table links every selected mechanism to a deterministic failed assertion under scheduler-time contamination, omitted advancement or incorrect barrier ordering. Include the original fault matrix at its original budgets; do not count an unrelated exception as RED.

### GREEN

- [x] 5.2 Migrate `test_each_action_boundary_preserves_primary_and_independent_release` to shared support and restore its original budgets; completion criterion: FOCUSED on `tests/test_process_stop_policy_faults.py` passes every matrix case with 0.01/0.01-second stages, 0.025 reserve and 0.08 grace, preserving exact action calls, observer repair and independent release.
- [x] 5.3 Migrate the remaining eligible immediate fault matrices in `tests/test_process_stop_policy_faults.py`; completion criterion: its inventory rows and FOCUSED result show all selected cases preserve error identity, precedence and repeat-cleanup assertions.
- [x] 5.4 Migrate eligible strict-action transport cases in `tests/test_process_strict_actions_and_reporting.py`; completion criterion: FOCUSED on that file passes with unchanged selected failure kind/phase/identity, exact required starts and sole/independent release assertions.
- [x] 5.5 Migrate eligible fake-child deadline cases in process/lifecycle files assigned to P5; completion criterion: each assigned inventory row names the preserved deadline/progress assertion and has a passing FOCUSED result for its whole file.
- [x] 5.6 Migrate eligible captured-helper scenarios assigned to P5; completion criterion: FOCUSED on `tests/test_process_captured_action_faults.py` passes, and selected rows retain owner identity, handoff, operation-plus-close/interruption precedence and same-continuation late settlement without adding a second timeline.
- [x] 5.7 Replace selected process coordination sleeps with explicit entry/publication barriers; completion criterion: assigned `barrier-coordination` rows have a passing whole-file FOCUSED result, and failure-path tests show barriers are released and participating workers settle.
- [x] 5.8 Document process-specific pending-action and multiple-owner examples in `docs/testing.md`; completion criterion: examples map to passing migrated tests and explicitly identify which scenario step advances shared time and which barrier releases pending work.

### INTROSPECT

- [x] 5.9 Review process migration coverage and cleanup safety; completion criterion: every P5 row is migrated or has a test-specific permitted retention reason, all original proof obligations are mapped to assertions and the local review confirms no increased policy budgets, weakened assertions, independent child cleanup or lost real integration tests.

### VALIDATE

- [x] 5.10 Run FOCUSED on every file changed by P5, with explicit paths from the inventory; completion criterion: actual exit 0 and a recorded file list covering every P5 migration and negative probe restored to valid source.
- [x] 5.11 Run GATE; completion criterion: actual exit 0 on the completed process-migration state.

## 6. P6 — Dispatcher callback and drain policy

Deliverables: compliant callback, callback-budget and drain-budget tests using explicit logical expenditure and barriers. Dependency: P5.

### RED

- [x] 6.1 Add deterministic negative probes for dispatcher callback and drain limits; completion criterion: probes reject a callback-duration accounting defect and a drain-budget restart/ignored-expiry defect without relying on real callback sleeps.

### GREEN

- [x] 6.2 Migrate `TestSinkDispatcher.test_slow_compliant_sink_delivers_all_in_order` through the existing injected-clock parameter; completion criterion: FOCUSED on `tests/test_npm_environment_streaming.py` passes with exact delivery order, no loss and settled dispatcher, without a scheduling sleep in that callback.
- [x] 6.3 Migrate `TestSinkDispatcher.test_callback_over_100ms_budget_fails` to explicit callback expenditure; completion criterion: the whole-file FOCUSED run passes with the original exact delivery/truncation assertions and the callback-limit negative probe detects its defect.
- [x] 6.4 Migrate `TestSinkDispatcher.test_drain_budget_exhaustion_discards_and_notices` to explicit drain/callback barriers and expenditure; completion criterion: the whole-file FOCUSED run passes with nonempty bounded delivered prefix, truncation notice and settled dispatcher, and the drain-limit negative probe detects its defect.
- [x] 6.5 Document dispatcher clock injection and the drain-start barrier in `docs/testing.md`; completion criterion: its example corresponds to a passing migrated test and explains why callbacks cannot consume drain time before drain begins unless that is explicitly modelled.

### INTROSPECT

- [x] 6.6 Review dispatcher expenditure and inventory dispositions; completion criterion: the local review confirms callback and drain share the intended timeline without double charging, retains real blocked-callback bounded-return checks and resolves every P6 row.

### VALIDATE

- [x] 6.7 Run FOCUSED on `tests/test_npm_environment_streaming.py` and `tests/test_clock_support.py`; completion criterion: actual exit 0 with dispatcher results recorded.
- [x] 6.8 Run GATE; completion criterion: actual exit 0 on the completed dispatcher-migration state.

## 7. P7 — Remaining repository families

Deliverables: every remaining suitable candidate migrated, justified retentions and fully reconciled inventory. Dependency: P6.

### RED

- [x] 7.1 Establish a negative probe for each remaining distinct mechanism classified for migration; completion criterion: the local probe table covers every remaining migration row by mechanism and identifies a failed preserved assertion under an explicit temporary defect or missing barrier. Rows classified for retention are not artificially broken.

### GREEN

- [x] 7.2 Migrate remaining suitable npm deadline/streaming candidates; completion criterion: every assigned npm row is resolved and its whole-file FOCUSED run passes with its original timeout, interruption, failure-projection and cleanup proof intact.
- [x] 7.3 Migrate remaining suitable presentation/activity-monitor candidates; completion criterion: every assigned row is resolved with a passing whole-file FOCUSED result, while real renderer/blocked-consumer bounded-return proofs remain real.
- [x] 7.4 Consolidate equivalent networking clock primitives; completion criterion: assigned networking rows use shared support where semantics match, all retained wall-clock/failure-specialized cases have specific reasons and whole-file FOCUSED runs pass.
- [x] 7.5 Consolidate equivalent evidence/cache clock primitives; completion criterion: assigned evidence/cache rows use shared support where semantics match, preserved timestamp/failure-specialized cases have specific reasons and whole-file FOCUSED runs pass.
- [x] 7.6 Migrate suitable candidates in other families identified by P1; completion criterion: each remaining assigned row names its migration and passing whole-file FOCUSED result, or a specific permitted retention reason. If P1 found none in this category, verify and record an empty assigned set rather than inventing work.
- [x] 7.7 Complete `docs/testing.md` guidance for the migrated families; completion criterion: every distinct shared mechanism used by the final inventory has a documented selection rule and tested example, and the section explicitly recommends shared support for suitable new tests rather than duplicate clocks or inflated budgets.

### INTROSPECT

- [x] 7.8 Reconcile the final inventory with a fresh direct/transitive scan of current sources; completion criterion: the local review records newly discovered matches, resolves every candidate, reports counts by classification/outcome and demonstrates zero unknown or unexplained exclusions.
- [x] 7.9 Review all P7 preserved proof obligations; completion criterion: the local review maps each migration to its original assertions and confirms that specialized retentions reflect semantic differences, not implementation difficulty.

### VALIDATE

- [x] 7.10 Run FOCUSED on all files changed by P7 using explicit recorded paths; completion criterion: actual exit 0 and results cover every P7 migration, including each negative probe restored to valid source.
- [x] 7.11 Run GATE; completion criterion: actual exit 0 on the fully migrated source state.

## 8. P8 — Final acceptance

Deliverables: acceptance review, 20 repeated focused passes, final green gate and self-contained summary. Dependency: P7.

### RED

- [ ] 8.1 Exercise the acceptance checklist against a copied evidence set with one unresolved inventory row, one nonzero verification status and one stale verification result claimed as current after a change to checked code, tests or configuration affecting checks without rerunning the required checks; completion criterion: the local RED record independently rejects each defect with a named reason. Do not alter the actual source candidate or actual evidence to manufacture this result.

### GREEN

- [ ] 8.2 Assemble the actual acceptance evidence set; completion criterion: a local index links the reconciled inventory, all phase reviews, probe outcomes and the checked revision with presence of local changes, with no missing required deliverable or temporary mutation left in source.

### INTROSPECT

- [ ] 8.3 Review the complete change diff against this contract; completion criterion: the local review confirms no production/API/dependency/runner changes, restored original matrix budgets, preserved real integration checks, no weakened fault/ownership assertions and only intended source/documentation changes.
- [ ] 8.4 Apply the acceptance checklist to the actual evidence set; completion criterion: every criterion rejected in 8.1 is satisfied and the review reports zero unresolved inventory rows or phase deliverables. Final execution results remain pending until VALIDATE and must not be claimed in advance.

### VALIDATE

- [ ] 8.5 Run REPEAT(paths, 20) with paths equal to all migrated/support/enforcement files listed in the inventory, including the complete original fault module; completion criterion: all 20 expanded eight-worker loadfile commands exit 0, all statuses/counts are recorded and no exclusion hides a failing candidate.
- [ ] 8.6 Run final GATE; completion criterion: actual exit 0 on the final candidate with all mandated checks, only reviewed skips and no unexpected xfails/xpasses.
- [ ] 8.7 Finalize the local acceptance summary; completion criterion: it names the checked revision, presence of local changes, environment, expanded commands, every repeat status, gate status, result counts, warnings, skip review and limitations, and states acceptance only if all prior tasks are complete on that source state. If checked code, tests or configuration affecting checks changes after 8.5 or 8.6, rerun both before completing this task. Staging and verification-document edits alone require no rerun; content and index fingerprints are optional.
