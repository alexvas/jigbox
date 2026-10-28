# Proposal

## Why

Short wall-clock budgets make fault-precedence and lifecycle tests depend on xdist scheduling rather than the behavior they intend to prove. Existing logical-clock patterns already solve parts of this problem but are duplicated and inconsistently isolate policy time from real synchronization and watchdogs.

## What Changes

- Introduce shared test-only controlled-clock support and narrowly scoped waiting adapters, unifying the stage-cap clock, supervisor-wait progression, interrupted-join accounting, and fixed policy-time fixture.
- Audit all of `tests/`, including transitive use through shared launch helpers, and migrate every suitable timing-dependent test found by that audit. Record reasons for retained specialized clocks and real-time checks rather than treating a textual search as an exhaustive inventory.
- Replace scheduling sleeps with explicit readiness/barriers where appropriate; preserve real integration checks for subprocesses, signals, pipes, blocked callbacks, and bounded caller return.
- Restore the original small policy budgets in the stop-policy fault matrix currently using two 5-second stages and an 11-second shutdown budget, without weakening its assertions.
- Document the shared mechanism, selection criteria, and separate real watchdogs in `docs/testing.md`.
- Keep production behavior and code unchanged, including the public `OwnedProcess.launch` signature. No public `clock=` parameter or new production seam is introduced.

## Capabilities

### New Capabilities

None. This is a test-infrastructure refactor and testing-guidance change, not a new system capability.

### Modified Capabilities

None. Existing product requirements remain unchanged. Delta specifications are intentionally omitted with `skip_specs: true` in this change's metadata.

## Impact

- New test support and focused support tests, with migrations across process lifecycle, npm streaming/deadline, and other suitable test families discovered during the repository-wide audit.
- Initial reference sites: `tests/test_process_stop_policy.py`, `tests/test_process_compatibility_action_gate.py`, `tests/test_npm_environment_phase4_lifecycle.py`, and `tests/enforcement/test_ci_lifecycle_scheduling.py`.
- Testing documentation changes in `docs/testing.md`; no new runtime or test-runner dependencies expected.
- Real-time integration coverage and lifecycle ownership/failure assertions remain in place. The full default eight-worker green gate remains the acceptance check.
