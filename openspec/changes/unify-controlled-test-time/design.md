# Design

## Context

See proposal.md for motivation. At the planning baseline, HEAD is `421755c`; implementation must reread current sources rather than rely on historical line numbers or passing results.

Existing patterns differ in how time advances:
- `tests/test_process_stop_policy.py` has a `Clock` whose sleep advances time, plus patches of the shared `time.monotonic` attribute.
- `tests/test_process_compatibility_action_gate.py` replaces the process module's time reference with a fixed clock and gives phase completion a separate real watchdog.
- `tests/test_npm_environment_phase4_lifecycle.py` advances time on selected supervisor waits.
- `tests/enforcement/test_ci_lifecycle_scheduling.py` accounts for an interrupted join and its remaining polling budget.
- `SinkDispatcher` already accepts a clock; other test families have specialized fake clocks and waiters.

The coordinator combines logical deadline arithmetic with real worker/event synchronization. Replacing arithmetic alone does not make thread scheduling deterministic, and frozen time cannot terminate a pending policy loop.

## Goals / Non-Goals

**Goals:**
- One reusable thread-safe clock core and explicit adapters, usable by both pytest functions and unittest cases.
- Preserve exact fault injection, first-failure authority, ownership, once-only release, retained-owner continuation, and independent cleanup assertions while removing irrelevant scheduler time.
- Distinguish a simulated elapsed interval, a real synchronization wait, and a real test watchdog in both APIs and documentation.
- Establish a reviewed repository-wide inventory of suitable and deliberately retained timing tests.

**Non-Goals:**
- No changes to production code, public signatures, shutdown budgets/semantics, or product specifications.
- No universal virtual scheduler, automatic thread scheduling, global fake-time plugin, or additional dependency.
- No replacement of real integration proofs with virtual-time-only assertions and no assertion weakening to tolerate skipped action starts.

## Decisions

### 1. A test-only clock core with composable adapters

Use `tests/clock_support.py` (or an equivalent repository-conventional test-support name) with a `ManualClock` exposing side-effect-free `monotonic()` and explicit `advance(seconds)`. Initialization accepts a finite logical origin; advances must be finite and nonnegative and must not produce a nonfinite time. Invalid advancement leaves state unchanged. Serialize time and an immutable-view progression journal with a lock. The journal records deltas and optional scenario labels so tests can prove expenditure without relying on wall time or call counts.

Do not make every read tick the clock. Read frequency and interleaving are implementation details, not elapsed time. Reuse the core with existing callable injection where available; retain specialized fake clocks when their behavior is not equivalent (for example, intentional clock failures or wall-clock timestamps).

### 2. Advance only at scenario-owned boundaries

Provide small, explicit adapters for these distinct uses:

| Use | Clock behavior | Real synchronization |
| --- | --- | --- |
| Immediate fake-child precedence | Frozen unless explicitly advanced | Completion events with bounded real watchdogs |
| Stage consumption | Selected `_policy_pause` advances the requested interval | Barriers where other workers must progress |
| Supervisor expiry | Selected supervisor wait models a timeout and advances its interval | Observe already-set events without charging an interval |
| Interrupted join | Scenario advances the known partial expenditure before raising | Existing real callback/readiness barriers retained |

A wait adapter must preserve the event's boolean result and exception identity. An already-signalled event consumes no simulated timeout. A modelled unsignalled timeout consumes the selected interval; an interrupt consumes only a scenario-specified partial interval, not the entire requested timeout. Reject or delegate unbounded waits explicitly rather than trying to advance by `None`. Expose wait expenditure for assertions.

Do not blindly wrap every wait/join. Real barriers, readiness waits, and completion observations remain real, and the scenario chooses which component owns each advancement. Fixed-time tests are eligible only if their policy loops terminate through observation or fault; pending loops need explicit advancement or release.

Alternative rejected: one auto-advancing fake wait for all threads. It double-charges shared time and can expire one owner's budget while another merely synchronizes.

### 3. Module-local patching, scoped owner attachment, real watchdogs

Patch a target module's `time` reference with a namespace/proxy delegating untouched operations to real time, overriding only intended clock functions. Do not patch attributes of the shared standard-library `time` module, global `threading.Event.wait`, or global `Thread.join` as part of the shared helper. An existing fault test may retain a narrowly filtered interception when that is the boundary it proves.

Use explicit attachment/context APIs for concrete owner events and selected startup hooks when waits must be installed before supervision starts. Restore every patch on success, assertion failure, and interruption. Clock scope must cover launch through final settlement of affected workers; do not restore real time while a retained owner still uses logical timestamps.

Policy budgets are unchanged. A separately named real watchdog bounds test coordination; it waits for actual completion and reports failure on expiry, never manufactures completion or advances policy time. It is a ceiling, not an added sleep. It must not override the timeout semantics in a test whose subject is caller waiting or bounded return. Readiness/phase/join waits must be reviewed individually: replacing only `_phase_done.wait` is not automatically sufficient.

One module-patched context has one timeline, shared by all participating owners. Nested incompatible timelines for the same module are rejected or explicitly unsupported. Tests needing independent per-owner clocks remain outside this migration; no production seam is added to accommodate them.

### 4. Inventory before claiming completeness

Audit the entire test tree for clocks, deadlines, budgets, sleeps, waits, joins, timeout doubles, and existing timing fixtures. Follow shared launch/factory/fixture helpers to callers; direct text matches alone miss affected tests and include false positives such as source-contract assertions and child-program strings.

Maintain a local inventory under `docs/verification/unify-controlled-test-time/` with test identities (including materially different parameter cases), timing dependency, classification, migrated mechanism or retention reason, and relevant helper relationships. Classify each candidate as:
- suitable immediate/frozen policy-time test;
- suitable explicit progression/budget test;
- synchronization-order test needing barriers rather than time replacement;
- real integration/bounded-return proof to retain;
- specialized clock or independent timeline to retain with rationale;
- non-executable/source-contract match.

Initial migrations include the four reference patterns, stop-policy fault matrices and strict-action transport cases, fake-child deadline cases, suitable captured-helper scenarios, and dispatcher callback/drain budget tests. These are seeds, not a closed scope. Migrate all reviewed suitable candidates; retain real integration portions of mixed tests or split policy proofs from integration proofs without losing coverage.

### 5. Documentation and regression protection

`docs/testing.md` will explain selection criteria, helper usage for frozen/stage/supervisor/interrupted-join cases, scoped patch lifetimes, real watchdogs, and when not to virtualize. New suitable tests should use the common support rather than duplicate clocks or inflate production policy budgets for scheduling tolerance.

Add focused helper tests for read purity, validation, concurrent advances, event results, partial interrupted expenditure, repeated observations without new budget, module isolation, and restoration on exceptional exits. Add relevant scheduling-regression checks under `tests/enforcement/`, using deliberate barriers/scheduler pauses outside logical expenditure to prove that fault stages remain eligible. Preserve existing real-time and source-contract enforcement coverage; do not remove checks simply because fixtures change.

## Risks / Trade-offs

- [One worker advances time past another owner's deadline] → Scenario-owned advancement and barriers; no automatic global wait accounting.
- [Frozen clock hangs a pending loop] → Classify loop termination before migration, use explicit progression/release, and retain an independent real watchdog.
- [Virtual proof conceals real shutdown regression] → Retain real subprocess/pipe/signal and bounded-return integration checks.
- [Patches outlive or underlive helper threads] → Keep contexts active through settlement, release scenario barriers in finally blocks, and verify no leftover workers.
- [A shared abstraction hides fault ordering] → Keep injection and advancement sites explicit in test bodies; share mechanics, not test-specific orchestration.
- [A green run is mistaken for exhaustive migration] → Reconcile direct and transitive inventory entries; require a disposition for every reviewed candidate.

## Migration Plan

[tasks.md](tasks.md) is the binding implementation and acceptance contract. Its dependency table defines the phase DAG and deliverables; its phase execution rules define RED → GREEN → INTROSPECT → VALIDATE and stop conditions. Follow its atomic tasks and command/evidence protocol rather than inferring an execution order from the architectural decisions above.

The complete migration scope, inventory classifications, original matrix budgets, phase-local documentation obligations and final acceptance procedure are specified there and are not duplicated here.

Verification records identify the checked revision, presence of local changes, exact commands and results. Content and index fingerprints are optional. Staging and verification-document edits do not invalidate checks. Changes to checked code, tests or configuration affecting checks require fresh verification; applicability is judged by those changes rather than index state or fingerprint equality.

Rollback is test-only: revert a migration batch together with its helper usage while preserving unrelated work. The constraints in tasks.md continue to apply during rollback.
