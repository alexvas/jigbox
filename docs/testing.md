# Running tests and checks

Run commands from the repository root. This is the canonical test-running guide
for this project; README files and agent instructions should link here instead
of maintaining their own commands.

## Python tests

Use the project virtual environment with `pytest` and `pytest-xdist` installed.
If these test-runner dependencies are missing, install them with:

```bash
.venv/bin/python -m pip install pytest pytest-xdist
```

The default local full-suite command uses eight workers, distributing whole files:

```bash
.venv/bin/python -m pytest tests -n 8 --dist loadfile --tb=short -q
```

`scripts/check-green` defaults to eight workers locally. The CI workflow sets
`GREEN_CHECKS_WORKERS=2` for its two-core runner, changing only pytest parallelism,
not the suite or other checks. `GREEN_CHECKS_WORKERS` accepts any integer from
`1` through `1024` (inclusive); invalid values fail before checks run.
To reproduce the CI gate locally, run `GREEN_CHECKS_WORKERS=2 scripts/check-green`.

For a focused enforcement-only check (not a substitute for the full suite):

```bash
.venv/bin/python -m pytest tests/enforcement -n 8 --dist loadfile --tb=short -q
```

The ordinary suite does not invoke Docker, but its local HTTPS/npm research
fixtures execute **Node 24.18.0 and npm 11.16.0**. Use the project image or
provision that Node version with your host's version manager, then install and
verify the reviewed npm version:

```bash
npm install --global npm@11.16.0
node --version                         # must report v24.18.0
npm --version                          # must report 11.16.0
```

CI provisions both explicitly; the runner's preinstalled Node/npm are not
assumed suitable. These are test-environment prerequisites, not changes to the
managed image inventory. Corporate CA tests use public test certificates and
must not require a developer's ignored `.docker-local` trust bundle.

The tests use unittest-compatible cases. The parallel
runner requires pytest and pytest-xdist; do not use serial `unittest discover`
as the default. If a task explicitly requires `unittest discover`, run that
command as well: pytest does not replace an explicitly required verification.

Shared test-support modules, including the controlled logical clock, are
documented in [Controlled logical time in tests](#controlled-logical-time-in-tests).

### Capturing results

Capture complete stdout/stderr temporarily and preserve the runner's exit
status. Run this Bash block in a subshell or separate shell because it exits:

```bash
log=$(mktemp /tmp/jigbox-pytest.XXXXXX.log)
.venv/bin/python -m pytest tests -n 8 --dist loadfile --tb=short -q \
  >"$log" 2>&1
status=$?
printf 'Temporary full test log: %s\nExit status: %s\n' "$log" "$status"
tail -n 80 "$log"
exit "$status"
```

Keep the complete log available while diagnosing failures and preparing the
verification summary. If the tail is insufficient, read the complete log or
extract the failure section:

```bash
awk '/^=+ (FAILURES|ERRORS) =+/{show=1} show' "$log"
```

Never use a filtered pipeline such as `... | grep "FAIL:"` as verification:
it hides errors and the final summary, and its exit status is not the runner's
status. Every nonzero runner status means unsuccessful verification. Do not
exclude failures or suppress warnings to claim success.

Keep verification data locally under `docs/verification/<change>/`, separate
from specifications. This whole tree is ephemeral and Git-ignored, excluded
from source fingerprints and Docker build contexts; never stage or commit any
of it, including summaries and inventories. Root `.gitignore`/`.dockerignore`
provide repository defaults, and production confinement protects the selected
project's generic verification tree against Docker ignore re-inclusion and
Dockerfile-specific precedence. A build context rooted within that tree is
rejected; no private payload needs to be read to enforce exclusion.

Verification protection additionally requires `docs/verification` and every
existing ancestor (including `docs`, the selected project and higher ancestors)
to be real directories, never symlinks, including dangling links. Planning
inspects metadata root-to-leaf without following links, before build effects
or context transmission. Non-directory entries and inspection errors fail
closed with `ConfinementError`; missing directories are allowed, but do not
skip inspection of their existing ancestors or remove the forced exclusion.
An external symlink target is not an alternative protected location: the
selection is rejected even when that target lies inside the chosen context.
This restriction is specific to verification protection; existing configuration
and Dockerfile symlink behavior is unchanged. This planning-time validation
is not a lock against concurrent filesystem replacement.

Forced exclusions are literal context-relative Docker ignore paths, not patterns.
Planning rejects a leading `#`, `!` or Unicode BOM, glob/escape syntax (`*`, `?`, brackets,
backslash), line breaks and boundary whitespace rather than risk Docker treating
an exclusion as a comment, negation, wildcard or injected rule. This includes
project-directory prefixes introduced by ancestor contexts. No guessed escaping
or external-target alternative is used. Ordinary interior spaces, Unicode and
interior `#`/`!` remain literal. A special character outside the context-relative
protected entry (for example, in the context root name) is not itself rejected.
Constructed plans are checked again by the rule emitter and before generated
confinement state is allocated. Existing user rules and Dockerfile-specific
precedence remain unchanged; validated forced exclusions are appended last.

While verification is needed, retain a self-contained local summary: checked
revision, presence of local changes, exact commands, relevant environment,
exit statuses, result counts, significant warnings and limitations. Content and
index fingerprints are optional. Staging and verification-document edits do
not invalidate checks. Changes to checked code, tests or configuration affecting
checks require fresh verification; applicability is judged by those changes,
not by index state or fingerprint equality. Historical results apply only to
the state they checked. No permanent storage or commit of summaries/full logs
is required.
After a successful archive, the workflow may offer cleanup of the exact change
subdirectory; deletion requires separate explicit confirmation. Pending
preservation comparisons protect their baseline. Cleanup is optional and never
removes other changes' data or follows symlinks. After removal, rerun checks
when proof is needed again; a missing log is not a passing result. Do not use
temporary container-local paths as permanent evidence dependencies.

### Verification archive cleanup contract

This maintained document is the durable authority for verification cleanup;
generated archive prompts/skills are workflow adapters, not its source of truth.
After successful archive, offer **Keep** (default) or separately confirmed
removal of the original change's exact local verification directory. Archive
approval is not deletion permission. Never commit verification data or move it
into the OpenSpec archive.

Determine the implementation repository independently of any standalone planning
store. Use only `<implementation-root>/docs/verification/<original-change-name>/`,
not the dated archive path or store root; if the implementation root is unknown,
ask or skip cleanup. Show the exact full target and obtain separate explicit
confirmation before deleting. Validate that it is a real directory beneath the
verified implementation repository's `docs/verification/`, with no symlinked or
ambiguous candidate/ancestors. Protect every baseline still needed for a pending
preservation comparison, even if archive proceeded with incomplete tasks.
Never sweep other changes, use broad masks or force deletion. A missing directory
is a no-op; cleanup outcome is separate from archive success. Missing old data
requires fresh checks when proof is needed again, not an assumed passing result.

`openspec init/update` may overwrite generated instruction files from the
installed CLI's workflow templates, regardless of their recorded `generatedBy`
version. Reapply the custom step-7 block and its reference to this maintained
contract in **both** `.pi/prompts/opsx-archive.md` and
`.pi/skills/openspec-archive-change/SKILL.md` after regeneration. Review the
regenerated workflow for coherence; do not merely bump generator metadata or
weaken the enforcement test. Before using the regenerated archive workflow, run:

```bash
.venv/bin/python -m pytest tests/enforcement/test_ephemeral_verification_policy.py -n 8 --dist loadfile --tb=short -q
```

Missing cleanup markers or boundaries must produce an actionable assertion naming
the affected file and this recovery procedure, never an indexing failure. The
full green-gate rule still applies after a completed change and before commits.

### Type checks

Run the type checker independently of the Python tests and preserve its exit
status:

```bash
scripts/check-types
```

This checks maintained production modules under `docker/` using the Python 3.14
semantics configured in `pyproject.toml`. Run it in the project image, which
provides `ty` and the intended Python installation.

### Python source checks

The shared lint, format and syntax-compilation checks run over one inventory of
repository-owned Python source. Installation, exact commands, source-selection
rules and the temporary migration-backlog distinction are documented in
[python-checks.md](python-checks.md).

## Controlled logical time in tests

Fault-precedence, stage-deadline and budget tests must not depend on how long
the scheduler needs to interleave their threads. A test therefore has two
timelines and they are not interchangeable:

- **logical time** is the timeline policy arithmetic reads: stage deadlines,
  supervisor deadlines, shutdown budgets and reserves. It moves only where the
  scenario advances it.
- **wall time** is what real integration evidence uses: child-process startup
  and exit, pipes, signals, blocked callbacks, interpreter startup, bounded
  return and real readiness watchdogs. Those proofs stay real; a counter never
  replaces them.

The shared core is `tests/clock_support.py`. Use it for a new timing-sensitive
test instead of adding another local `Clock` class or widening a production
policy budget to tolerate scheduling.

| Call | Contract |
| --- | --- |
| `ManualClock(origin=...)` | A finite logical epoch. Non-finite or non-numeric origins are rejected. |
| `clock.monotonic()` | Reads logical time. It never advances time and never records anything, so read frequency and thread interleaving cannot change a scenario. |
| `clock.advance(seconds, label=...)` | The only way logical time moves: one scenario-owned boundary charging a finite nonnegative delta, returning the new logical time. `label` names which boundary paid. |
| `clock.journal()` | Immutable tuple of accepted `Advancement(seconds, label)` records: proof of the intended expenditure without wall time or call counts. |
| `clock.elapsed()` | The charge: the sum of the journalled deltas, taken from the journal itself. It always equals `sum(record.seconds for record in clock.journal())`, whatever the epoch or delta magnitudes, so an interval too small to move `monotonic()` is still accounted for. Costs `O(len(journal))`. |

Advancement is a scenario decision, so the core provides no sleep and no
automatic wait accounting. A rejected advancement — negative, non-finite,
non-numeric, or one whose resulting logical time or resulting journal sum would
not be finite — raises an actionable `ValueError`, `TypeError` or
`OverflowError` and changes neither time nor journal, which is what makes a
charged-once assertion meaningful. There is no second accumulator for
expenditure: the journal is its single source of truth, and the same summation
path both reports the charge and guards it. Time and the journal are updated
under one lock, so concurrent scenario workers share one coherent timeline.

### Example

```python
from tests.clock_support import Advancement, ManualClock

clock = ManualClock(origin=100.0)
assert clock.monotonic() == 100.0 and clock.journal() == ()  # reads are pure
assert clock.advance(0.25, label="stage-1") == 100.25
assert clock.advance(0.5, label="stage-2") == 100.75
assert clock.journal() == (
    Advancement(0.25, "stage-1"),
    Advancement(0.5, "stage-2"),
)
assert clock.elapsed() == 0.75
```

Each assertion above appears in the passing focused test
`tests/test_clock_support.py::test_explicit_advance_moves_logical_time_once_per_call`,
and the block is executable as written. Verified with:

```bash
.venv/bin/python -m pytest tests/test_clock_support.py -n 8 --dist loadfile --tb=short -q
```

Use exact-representable increments (`0.25`, `0.5`, `0.125`, `0.0625`) when a
test asserts an exact deadline or an exact sum; other deltas are accepted but
must be compared with `pytest.approx`.

The timeline and the expenditure answer different questions. `monotonic()` is
what a deadline comparison reads; `elapsed()` and the journal are what the
scenario paid. If an epoch is so large that its own floating-point spacing
exceeds a delta, `monotonic()` cannot resolve that delta while the journal and
the charge still record it; that absorbed interval remains charged, and it is
refused outright if summing the journal would stop being finite. Keep the epoch
at the magnitude the scenario's budgets actually use (`0.0` or `100.0` above)
instead of an arbitrary huge value, and keep this distinction pinned by
`tests/test_clock_support.py::test_elapsed_accounts_for_deltas_the_origin_absorbs`
and `test_elapsed_does_not_inherit_epoch_rounding_from_a_large_origin`.

When a test compares a sum of many deltas, compare it to the journal sum (or to
`math.fsum` as an independently exact reference), never to a hand-added or
loop-accumulated total. Python's `sum` uses compensated summation, which a
running total in a loop does not reproduce: 1000 advances of `0.01` journal a sum
of `10.0` while a naive accumulator drifts to `9.999999999999831`, and `1e16` plus
1000 advances of `1.0` journals `1.0000000000001e16` while a naive accumulator
absorbs every unit. Pin this with
`test_elapsed_matches_journal_sum_for_many_ordinary_inexact_deltas`,
`test_elapsed_matches_journal_sum_when_deltas_are_absorbed_by_the_total` and
`test_elapsed_matches_journal_sum_for_many_absorbed_and_inexact_deltas`.

### Related passing focused tests

| Behaviour | Test in `tests/test_clock_support.py` |
| --- | --- |
| Read purity, single and concurrent readers | `test_reads_are_pure_and_read_frequency_never_elapses_logical_time`, `test_concurrent_reads_never_advance_logical_time_or_journal`, `test_concurrent_reads_observe_only_published_logical_times` |
| Rejected advancement leaves time and journal untouched | `test_invalid_advance_changes_neither_time_nor_journal`, `test_non_numeric_advance_changes_neither_time_nor_journal`, `test_overflowing_advance_is_rejected_and_keeps_logical_time_finite`, `test_accumulated_advances_toward_the_finite_limit_stop_before_overflow` |
| Journal records each accepted advance once and cannot be mutated by its consumer | `test_each_accepted_advance_is_recorded_once_in_order`, `test_journal_snapshot_is_a_point_in_time_view`, `test_journal_snapshot_cannot_mutate_clock_state`, `test_advancement_record_defaults_to_no_label_and_is_immutable` |
| Thread-safe progression under concurrent advancement | `test_concurrent_advances_lose_no_updates_or_journal_entries`, `test_concurrent_invalid_advances_are_rejected_without_state_change` |
| Accepted zero-length boundary and monotonicity | `test_zero_advance_is_an_accepted_labelled_boundary_without_time_change`, `test_logical_time_is_never_rewound_by_reads_or_zero_advances` |
| Charged time stays exact, finite and journal-derived at magnitudes the timeline cannot resolve | `test_elapsed_matches_journal_sum_for_many_ordinary_inexact_deltas`, `test_elapsed_matches_journal_sum_when_deltas_are_absorbed_by_the_total`, `test_elapsed_matches_journal_sum_for_many_absorbed_and_inexact_deltas`, `test_elapsed_accounts_for_deltas_the_origin_absorbs`, `test_elapsed_does_not_inherit_epoch_rounding_from_a_large_origin`, `test_elapsed_equals_journal_sum_for_mixed_absorbed_and_resolved_deltas`, `test_charged_total_overflow_is_rejected_without_state_mutation` |

### Scoped adapters

The core never installs itself anywhere. A scenario chooses the single place its
logical time enters the code under test, and the adapters keep that scope narrow.
Every adapter is a context manager that restores what it replaced on normal exit,
assertion failure and interruption, and none of them patches the shared
standard-library `time` module, `threading.Event.wait` or `threading.Thread.join`.

| Adapter | Installs on | Charges logical time |
| --- | --- | --- |
| `module_clock(module, clock)` | one module's own `time` reference, overriding only the selected zero-argument clock reads | never: clock reads stay free |
| `stage_pause(module, clock, function=..., label=...)` | one policy pause function of that module | the finite nonnegative interval the policy asked for, per accepted call |
| `model_event_wait(event, clock, label=...)` | one selected event's `wait` attribute | the requested interval per modelled expiry; an already-set event costs nothing |
| `join_budget(clock, total=..., label=...)` | nothing; it models one join allowance the scenario spends | observation steps through `charge_poll`, one interruption through `interrupt_after`/`interrupt` |
| `owner_waits(owner, clock, modelled=..., watchdogs=..., settle=...)` | the selected events of one owner | through the adapter selected for each event |
| `attached_waits(cls, clock, startup=..., modelled=..., watchdogs=...)` | one startup hook plus the selected events of every owner that hook publishes | through the adapter selected for each event |
| `real_watchdog(event, seconds, name=...)`, `await_event(event, seconds, name=...)` | a real coordination ceiling | never: real waiting is not policy time |

#### Process scenario fixtures and FOCUSED checks

Process modules opt in through markers registered in `tests/conftest.py`. The
autouse `_process_time` fixture installs one `ManualClock` on the module selected
by the test, and only for that test:

| Marker | Effect |
| --- | --- |
| `process_time` | Freeze `docker.process` policy reads through `module_clock`. Use it for fake-child policy, deadline and lifecycle arithmetic. |
| `real_process_time` | Keep operating-system process timing real. Use it for real subprocess/pipe/signal evidence and for a retained case whose bounded real wait is the condition under test. |
| `own_process_time` | The scenario installs its own shared timeline. The autouse fixture stays out of the way instead of installing a second clock on the same module. |
| none | Real time, exactly as an unmarked test ran before this support existed. |

A marked file normally uses a module-level `pytestmark = pytest.mark.process_time`
and adds `pytest.mark.real_process_time` to individual real-integration tests.
The `process_clock` fixture is frozen: it changes only deadline and budget reads
and never advances on its own. A scenario that must advance a policy pause asks
for `process_stage_pause`; that fixture advances the selected stage pause by the
interval the policy requested, once per call. Pending actions, readers and other
continuations still need their own explicit release barriers. The examples below
show that split for pending actions, multiple owners and interrupted joins.

Run a whole affected file, not a single parametrized case, for a FOCUSED result:

```bash
.venv/bin/python -m pytest tests/test_process_stop_policy_faults.py \
  -n 8 --dist loadfile --tb=short -q
```

FOCUSED proves the migrated file and its matrix in isolation; it does not replace
the full `.venv/bin/python -m pytest tests -n 8 --dist loadfile --tb=short -q`
GATE. Keep complete output while diagnosing and preserve the runner's exit status,
as described in [Capturing results](#capturing-results).

Each example below is an excerpt from, or the exact setup of, a passing
reference test named after it. The four reference mechanisms are the migrated
stage, compatibility, supervisor and interrupted-join tests; the adapter table
above remains the general contract.

#### Frozen policy time at the compatibility action gate

The compatibility gate freezes `docker.process` policy time while keeping one
real watchdog for the owner's `_phase_done` event. This is the decorator used by
`tests/test_process_compatibility_action_gate.py::test_poll_and_action_failure_preserve_authority_and_independent_cleanup`:

```python
import functools
from contextlib import ExitStack
from unittest import mock

from tests.clock_support import ManualClock, module_clock, real_watchdog
from tests.test_process_stop_policy import launch

def policy_time(test):
    @functools.wraps(test)
    def run(api, *args, **kwargs):
        original_launch = launch
        clock = ManualClock()
        with ExitStack() as stack:
            def prepared_launch(*args, **kwargs):
                owner = original_launch(*args, **kwargs)
                stack.enter_context(
                    real_watchdog(owner._phase_done, 5.0, name="phase-done")
                )
                return owner
            stack.enter_context(module_clock(api, clock))
            stack.enter_context(mock.patch(__name__ + ".launch", prepared_launch))
            return test(api, *args, **kwargs)
    return run
```

`launch` is the fixture launcher imported into that test module. The clock is
frozen at its origin, so a scheduler pause cannot select which failure path a
pure fake-child case exercises; `real_watchdog` keeps the event wait real and
bounded. The migrated test still proves the same primary/failure authority,
action call sequence, repeat cleanup and worker settlement. An unrelated module
keeps its own real clock, and incompatible timelines on one module are rejected
with `ClockDomainError`. Pinned by
`test_module_clock_replaces_only_selected_reads_of_the_selected_module`,
`test_each_patched_module_keeps_one_timeline_while_other_clocks_stay_real`,
`test_module_clock_never_patches_the_shared_standard_library_time_module` and
`test_overlapping_incompatible_module_clock_domains_are_rejected_actionably`.

#### Stage progression in the stop-policy fixture

`tests/test_process_stop_policy.py::test_stage_clock_starts_before_initiation_and_wait_shares_cap`
and `test_stage_clock_fault_after_launch_settles_on_logical_time` share one
scenario that uses a logical epoch, launches inside the installed timeline, and
charges only the action boundary and the policy's own requested pause:

```python
import pytest

from tests.test_process_stop_policy import StageClockScenario

# api is the test's docker.process fixture; use own_process_time for this test.
scenario = StageClockScenario(api)
scenario.run()
assert scenario.attachment.settled
assert scenario.settled.complete and scenario.alive == ()
assert [a.contexts[0].deadline for a in scenario.actions] == pytest.approx(
    [100.01, 100.02, 100.03]
)
```

Only that named pause advances time, and only by the interval the policy itself
requested; a refused interval (negative, non-finite, non-numeric) charges
nothing. Reading the module's clock a thousand times still charges nothing, and
a real scheduler delay inside the action is not policy time. The launch sits
inside the clock scope so the continuation and both readers are published already
reading logical time. Its attachment settlement callback attempts shutdown and
`wait_cleanup(1)` independently: even a shutdown exception cannot skip settlement.
An active scenario failure remains the original exception object; secondary
cleanup failures are reported in notes. Without a scenario failure, failed cleanup
raises `SettlementIncomplete` with the cleanup error as its cause.

Recording observations alone does not permit restoration. An incomplete result,
a surviving worker, or a cleanup exception fails settlement. The attachment then
retains the module clock and selected waits; the separately held patch stack also
keeps the stage pause (or `PublicationGap`'s phase-wait interception) installed.
An ordinary context manager around those patches would restore too early.
`PublicationGap` unconditionally releases its publication barrier, guards every
started-thread join independently, and attempts owner settlement even after join
failures. Its settlement exceptions receive the same failure-preservation policy.

Recovery is explicit: remove fault injections, release any remaining scenario
barriers, then call `scenario.attachment.settle_and_restore()`. It reruns the
settlement checks, restores patches only on success, and is a no-op after success.
It never manufactures completion or treats merely recording live workers as
settlement. Regressions for both helpers are
`test_scenario_retains_patches_until_explicit_recovery`,
`test_stage_shutdown_failure_still_attempts_settlement`, and
`test_publication_join_failure_does_not_skip_other_cleanup` in
`tests/test_process_stop_policy.py`; they cover ordinary failure, interruption,
incomplete results, surviving workers, independent cleanup and repeated recovery.
The stage-deadline
arithmetic, immediate progression and complete action sequences are unchanged
from the pre-migration test. Pinned by
`test_selected_stage_pause_advances_only_the_requested_interval_once_per_call`,
`test_stage_pause_refuses_an_invalid_interval_without_charging` and
`test_stage_pause_charges_nothing_for_clock_reads`, and exercised against real
scheduler pauses by
`tests/enforcement/test_ci_lifecycle_scheduling.py::test_stage_fixture_does_not_charge_scheduler_pause_to_stage_cap`.

#### Supervisor deadline progression

`tests/test_npm_environment_phase4_lifecycle.py::TestDeadlineSupervisor::test_deadline_shorter_than_poll_interval_is_not_delayed`
attaches the modelled wait after `_start_supervisor` has published the deadline,
so the continuation's pre-supervision readiness polls stay real:

```python
from contextlib import ExitStack
from unittest import mock

from docker.process import OwnedProcess
from tests.clock_support import ManualClock, module_clock, owner_waits

clock = ManualClock()
attachments = []
with ExitStack() as stack:
    stack.enter_context(module_clock(process, clock))

    def supervise(owner):
        start_supervisor(owner)          # sets _launched_at and _supervising
        attachments.append(
            stack.enter_context(
                owner_waits(
                    owner, clock, modelled=("_request", "supervisor-poll")
                )
            )
        )

    start_supervisor = OwnedProcess._start_supervisor
    stack.enter_context(
        mock.patch.object(OwnedProcess, "_start_supervisor", supervise)
    )
    owner = OwnedProcess.launch(
        ["client"], factory=lambda *a, **k: proc,
        deadline_seconds=0.02, grace_seconds=0.05,
    )
    result = owner.capture()

attachment = attachments[0]
waits = list(attachment.modelled_waits[0].charged)
assert result.timed_out and waits == [0.01, 0.01]
assert clock.elapsed() == 0.02          # the deadline, not the scheduler, paid
assert owner.wait_cleanup(1).complete
```

Each modelled poll charges exactly its requested interval, and the deadline is
reached after the two `0.01 s` polls; a real scheduler pause is not added to the
supervisor budget. An already-set event costs nothing, and unbounded or invalid
waits raise `UnsupportedTimeout` instead of advancing by `None`. Pinned by
`test_already_set_event_returns_true_without_charging_a_simulated_timeout`,
`test_modelled_unsignalled_timeout_returns_false_and_charges_its_interval`,
`test_modelled_timeout_never_blocks_and_charges_exactly_its_interval`,
`test_modelled_wait_reports_the_real_settled_state_after_charging` and
`test_modelled_wait_rejects_an_unbounded_wait_explicitly`, and exercised against
real scheduler pauses by
`tests/enforcement/test_ci_lifecycle_scheduling.py::test_deadline_fixture_does_not_charge_scheduler_pause_to_supervisor_deadline`.

#### Interrupted-join accounting

`tests/enforcement/test_ci_lifecycle_scheduling.py::test_normal_dispatcher_interrupted_join_keeps_original_bound`
uses one armed `0.05 s` allowance for the initial interrupted join and its
completion polls:

```python
import pytest

from tests.clock_support import ManualClock, join_budget, module_clock

clock = ManualClock()
with (
    module_clock(streaming, clock),
    join_budget(clock, total=0.05, label="dispatcher join") as budget,
):
    # The real callback barrier is still blocked here.
    budget.interrupt_after(0.02, failure)   # initial join attempt already spent
    # completion poll: waits.append(timeout); budget.charge_poll(timeout)
    assert sum(waits) == pytest.approx(0.03)
    assert budget.deadline == pytest.approx(0.05)
    assert budget.remaining() == 0.0
    before = (len(attempts), len(waits), clock.journal())
    assert owners[0].join(100) == (failure,)  # observing again charges nothing
    dispatchers[0].finish()
    assert (len(attempts), len(waits), clock.journal()) == before
```

The allowance is armed once, on entry, and every charge is measured against what
that armed deadline still allows. The interrupted join and the three completion
polls consume the same budget; a repeat join observation and the final dispatcher
finish cannot re-arm it or charge again. The raised object is the scenario's
original error, so error identity and precedence assertions survive. Pinned by
`test_join_budget_arms_one_deadline_and_lets_charges_consume_it`,
`test_partial_interrupted_join_charges_once_and_preserves_the_error_object`,
`test_interrupted_join_re_raises_the_original_error_on_observation`,
`test_join_budget_refuses_a_charge_beyond_the_remaining_budget`,
`test_join_budget_refuses_a_poll_beyond_what_a_prior_interruption_left`,
`test_join_budget_charges_respect_advancement_by_another_scenario_boundary`,
`test_join_budget_accepts_a_poll_of_exactly_the_remaining_allowance` and
`test_join_budget_rejects_invalid_intervals_without_charging`, and exercised
against real scheduler pauses by
`tests/enforcement/test_ci_lifecycle_scheduling.py::test_interrupted_join_fixture_does_not_charge_scheduler_pause_to_budget`.

#### Dispatcher callback and drain budgets

`SinkDispatcher` already takes its own clock, so a dispatcher budget test injects
the shared `ManualClock` through that existing parameter instead of patching a
module reference or sleeping. No production seam is added: `clock` is the
seam the shipped dispatcher already has, and the dispatcher's own join, queue
and thread settlement stay real.

This is the exact setup of
`tests/test_npm_environment_streaming.py::TestSinkDispatcher::test_drain_budget_exhaustion_discards_and_notices`:

```python
from docker.npm_environment import (
    SINK_QUEUE_CAPACITY,
    STREAM_STDOUT,
    TRUNCATION_NOTICE,
    SinkDispatcher,
    StreamChunk,
)
from tests.clock_support import ManualClock, await_event
from tests.dispatcher_finalization_support import GuaranteedFinalization

compliant_seconds = 0.0625          # each callback stays under the 1.0 budget
drain_budget = 0.25                 # 64 callbacks at 0.0625 exceed it
clock = ManualClock(origin=100.0)
delivered = []


def sink(chunk):
    await_event(
        dispatcher.draining_event, 5.0, name="dispatcher drain started"
    )
    clock.advance(compliant_seconds, label=f"callback:{chunk.text}")
    delivered.append(chunk.text)


dispatcher = SinkDispatcher(
    sink,
    callback_budget=1.0,
    drain_budget=drain_budget,
    clock=clock.monotonic,
)
with GuaranteedFinalization(
    dispatcher, barriers=(dispatcher.draining_event,)
) as guard:
    for index in range(SINK_QUEUE_CAPACITY):
        assert dispatcher.submit(StreamChunk(STREAM_STDOUT, str(index)))
    notice = dispatcher.finish()

assert notice == TRUNCATION_NOTICE
assert delivered == [str(index) for index in range(4)]  # 0.25 / 0.0625
assert [r.seconds for r in clock.journal()] == [compliant_seconds] * 4
assert guard.settled and not dispatcher.is_alive()
```

**A callback cannot spend drain time before the drain begins.** `finish()` takes
the drain deadline from the same injected clock at the moment it closes
acceptance, and `_run` measures every later callback against that one deadline.
Any callback that returns *before* `finish()` has advanced the shared timeline
without consuming the drain budget at all, so the delivered prefix is whatever
the scheduler happened to deliver first - exactly the nondeterminism the sleep
form had. The `dispatcher.draining_event` barrier is therefore part of the
expenditure model, not decoration: it holds every callback until finalization
has started draining, which is what makes the four-chunk prefix and the
four-entry journal exact. Charge a callback before the drain starts only when the
scenario models that pre-drain interval explicitly, and then say so.

#### Barrier release is not finalization

A scenario barrier only makes a held callback returnable. Setting it closes no
acceptance, enqueues no stop sentinel and waits for no worker, so a scenario that
fails between the first submission and `finish()` leaves a live dispatcher thread
blocked in a callback whose barrier nobody releases again. Wrapping the scenario
body in `tests.dispatcher_finalization_support.GuaranteedFinalization` gives the
failure path the three releases it still owes, in the only order that can settle
the worker:

1. release every scenario barrier, so a held callback can return;
2. request finalization **once** through the dispatcher's own `finish()`; and
3. verify settlement through the dispatcher's public liveness observation under a
   finite real ceiling.

Step 3 is never delegated to a second `finish()`: once acceptance is closed that
call returns its retained notice immediately *without joining*, which is exactly
what `tests/test_npm_environment_dispatcher_finalization.py::TestDispatcherFailurePathFinalization::test_finalization_after_acceptance_closed_reobserves_settlement`
shows against the real dispatcher. Polling the public liveness seam stays real:
a real worker exit is real behavior, not policy time, and it charges nothing on
the scenario clock. Each release is attempted at most once; a settlement ceiling
that expires keeps reporting the same unsettled worker, and a scenario that
recovers afterwards re-observes settlement rather than issuing a second
finalization.

The scenario's own failure stays authoritative. An assertion failure or an
interruption inside the guarded body propagates unchanged; a cleanup step that
also fails is attached to it as a note and is re-raised only when the scenario
itself succeeded. `tests/test_npm_environment_dispatcher_finalization.py` pins
each of those properties, including that the replaced event-only cleanup left the
worker live and acceptance open.

The other two migrated rows use the same injection with different scenario
boundaries. `TestSinkDispatcher::test_callback_over_100ms_budget_fails` charges
one over-budget callback interval and gates the callback on a real
`await_event(submitted, …)` barrier, because the old form relied on 150 ms of
wall time to keep both submissions ahead of the failing callback; the journal
assertion then shows that the discarded second chunk charged nothing.
`TestSinkDispatcher::test_slow_compliant_sink_delivers_all_in_order` charges one
exact interval per delivered callback and asserts one journal entry per chunk,
which is the charged-once proof that the two budget rows depend on.

Use exact-representable intervals (`0.015625`, `0.0625`, `0.25`) here: the drain
cutoff is a `>=` comparison against a summed timeline, and accumulated `0.05`
or `0.01` drift moves which callback pays. The recorded negative probes for
this family install three dispatcher defects one at a time and require a named
assertion to reject each: callback duration never charged to the callback
budget, the drain deadline re-armed on every chunk, the drain expiry never
recognised, and one callback charged twice.

What stays real in these tests: the dispatcher thread, its queue, the bounded
join in `finish()` and worker settlement. A blocked callback that must return in
bounded time is real integration evidence and keeps its real waits
(`test_queue_overflow_drops_only_excess_with_one_notice`,
`test_submit_acceptance_and_enqueue_are_atomic_vs_finish`,
`test_concurrent_submitters_race_finalization`,
`TestFacadeDirectEnqueuePath::test_blocking_lookalike_does_not_block_reader_threads`
and
`TestSplitDiagnosticSink::test_saturated_dispatcher_never_drops_or_delays_the_direct_channel`
are deliberately not virtualized). Run the affected file whole:

```bash
.venv/bin/python -m pytest tests/test_npm_environment_streaming.py \
  -n 8 --dist loadfile --tb=short -q
```

#### Process pending actions and multiple owners

A pending managed action is not released by logical time. The shared stage pause
only advances the policy deadline; the scenario must still release the action's
own completion barrier and any live reader, then observe the same owner.

`tests/test_process_stop_policy_faults.py::test_live_reader_and_pending_action_keep_exact_owners`
uses the autouse `process_stage_pause` fixture:

```python
def test_live_reader_and_pending_action_keep_exact_owners(
    api, process_stage_pause
):
    action = Action(api, pending=True)          # observe() never completes
    blocked, release = threading.Event(), threading.Event()
    # ... live reader blocks on release; the reader stays joined to the owner
    owner = launch(api, plan(api, action, drain=True, wait=True), child)
    try:
        assert blocked.wait(1)
        result = owner.shutdown()               # stage pause advances 0.005 s
        assert not result.complete              # pending action is not done
        assert child.stdout.attempts == 0 and child.stderr.attempts == 1
        action.release.set()                    # releases the managed action
        assert not owner.wait_cleanup(0.01).complete
    finally:
        release.set()                           # releases the live reader
        action.release.set()
        assert owner.wait_cleanup(1).complete
```

The policy pause is the only step that advances shared logical time. It expires
the stage but cannot make the pending action complete, so shutdown returns an
incomplete snapshot while retaining both owners. `action.release.set()` releases
the managed action and `release.set()` releases the live reader; only after both
barriers are set does the same owner's `wait_cleanup` settle.

Multiple owners keep independent release authority even when one action fails.
`tests/test_process_stop_policy_faults.py::test_each_action_boundary_preserves_primary_and_independent_release`
runs the original 0.01/0.01-second stages with a 0.025-second reserve and 0.08
grace on frozen policy time:

```python
policy = api.StopPolicy(
    (api.StopStage(0.01, action), api.StopStage(0.01, other)), 0.025
)
owner = api.OwnedProcess.launch(
    ["child"], grace_seconds=0.08, stop_policy=policy,
    factory=lambda *a, **k: child,
)
try:
    result = owner.shutdown(primary=primary)
    assert authority(result) is (primary if kind is OSError else error)
    assert other.calls == ["prepare", "start", "cancel"]
    assert child.stdout.attempts == child.stderr.attempts == 1
    assert owner.wait_cleanup(1).complete
finally:
    owner.wait_cleanup(1)
```

No scenario step advances time: both immediate stages fit the frozen budgets,
and scheduler contention cannot select one of them. The first action's failure
and cancellation release that owner; the second action and both child pipes
retain their own release paths. `owner.wait_cleanup(1)` is the real barrier that
settles the continuation; action call sequences, error identity and repeat
cleanup are unchanged from the pre-migration matrix.

`tests/test_process_captured_action_faults.py::test_main_and_captured_helper_faults_share_precedence_and_single_owners`
is the multiple-owner capture example: the main process and its captured helper
are separate `OwnedProcess` owners, and the helper is always reached through the
generic captured adapter rather than a reconstructed owner. It also uses frozen
policy time; real `action.done`, helper and main release events settle the
owners, and `owner.wait_cleanup(1)` plus `helper_owner.wait_cleanup(1)` are the
barriers. There is no second clock and no import of a local process clock.

#### Patch lifetime: stay installed until the workers settle

```python
import threading

from tests.clock_support import Advancement, ManualClock, await_event, owner_waits


class ScenarioOwner:
    """The owner shape this adapter needs: events, a startup step, a settle step."""

    def __init__(self) -> None:
        self._request = threading.Event()
        self._completion = threading.Event()

    def start_supervision(self) -> None:
        threading.Thread(target=self._supervise, name="scenario-supervisor").start()

    def _supervise(self) -> None:
        for _ in range(3):                       # terminated by logical expiry, not by waiting
            self._request.wait(0.015625)
        self._completion.set()

    def settle(self) -> None:
        assert self._completion.wait(5.0), "the scenario worker did not settle"


clock = ManualClock(origin=100.0)
owner = ScenarioOwner()
with owner_waits(
    owner,
    clock,
    modelled=("_request", "supervisor-expiry"),
    watchdogs=("_completion", 5.0),
    settle=owner.settle,
) as attached:
    assert attached.attributes == ("_request", "_completion")
    owner.start_supervision()                    # the worker inherits the installed waits
    assert await_event(owner._completion, 5.0, name="supervisor settled")
    assert clock.journal() == (Advancement(0.015625, "supervisor-expiry"),) * 3
```

`settle` runs **before** anything is restored, so an owner that still reads
logical timestamps never sees real time again mid-scenario. Every replaced
attribute and hook is then undone exactly once, on normal exit, assertion failure
and interruption alike, and an already-propagating scenario error stays
authoritative.

**A settlement step that fails is not a licence to restore.** A failed `settle`
means a participant may still be running, so nothing is restored: the event
adapters, the startup hook and the module time reference of that attachment's
clock stay installed; the original settlement error is preserved as the cause of
the reported `SettlementIncomplete`; and a scenario error keeps authority with
the settlement failure attached to it as a note. An enclosing `module_clock`
refuses to leave its timeline for the same reason — retaining only the event
adapters would hand real time back to a worker that still reads logical
timestamps. When several `module_clock` frames of the same timeline are retained,
recovery replays them in the order they unwound - innermost first - because each
frame remembers the reference its own entry found, so the outermost frame is the
one that puts the module's real-time reference back and no wrapper of an already
exited frame survives.

Recovery is explicit and is the only supported way out: release the
scenario barriers in a `finally` block, wait for the workers, then call
`attachment.settle_and_restore()`. It re-runs the settlement step and restores
the waits, the hook and the retained module references exactly once — or refuses
again, everything still armed, while the participants have not settled.
`attached.settled` and `attached.settlement_failure` make that state observable.
While a module is retained it is also closed to a new `module_clock` context,
even with the same clock: `module_clock` refuses with `ClockDomainError` naming
the recovery call, before touching any state, because re-entering would hide the
reference a live participant may still read. Compatible same-clock nesting stays
available whenever nothing is retained, and retention for one module never closes
another module of the same clock - although that context is retained on exit too,
while the clock still has unsettled participants.

```python
import threading

from tests.clock_support import ManualClock, SettlementIncomplete, owner_waits


class FragileOwner:
    """An owner whose settlement step fails until its barrier is released."""

    def __init__(self) -> None:
        self._request = threading.Event()
        self.entered, self.release = threading.Event(), threading.Event()
        self.settle_attempts = 0
        self.worker: threading.Thread | None = None

    def start_supervision(self) -> None:
        self.worker = threading.Thread(target=self._supervise, name="fragile-worker")
        self.worker.start()

    def _supervise(self) -> None:
        self.entered.set()
        self.release.wait(5.0)                      # the scenario barrier
        self._request.wait(0.015625)                # the scenario's modelled wait

    def settle(self) -> None:
        self.settle_attempts += 1
        if self.settle_attempts == 1:
            raise OSError("this worker is not settleable yet")
        self.release.set()
        assert self.worker is not None
        self.worker.join(5)


owner, attached = FragileOwner(), None
try:
    with owner_waits(
        owner,
        ManualClock(),
        modelled=("_request", "supervisor-expiry"),
        settle=owner.settle,
    ) as attachment:
        attached = attachment
        owner.start_supervision()
        assert owner.entered.wait(5.0)
except SettlementIncomplete as retained:
    assert "settle_and_restore" in str(retained)

assert attached is not None and attached.settled is False
assert "wait" in vars(owner._request)             # still the scenario's wait

owner.release.set()                               # release the barrier in the scenario
attached.settle_and_restore()                     # the explicit recovery path
assert "wait" not in vars(owner._request)
assert attached.settled is True
```

Use `attached_waits(cls, clock, startup="_start_supervisor", ...)` when the waits
must exist before a worker is published: the attachment installs them in the
startup hook, before the original hook starts the thread, and owners that are
never published through it stay untouched. A failing settlement step keeps that
hook replaced too, so a later owner cannot be published with real waits into a
still-patched timeline. Pinned by
`test_owner_waits_are_installed_before_the_worker_uses_the_wait`,
`test_startup_hook_installs_waits_on_participating_owners_only`,
`test_attachment_restores_after_exceptional_exit_once_workers_settle`,
`test_attachment_settle_failure_retains_scenario_waits_until_recovery`,
`test_failed_settlement_keeps_scenario_waits_until_the_worker_settles`,
`test_module_clock_refuses_to_leave_a_timeline_with_unsettled_participants`,
`test_nested_module_clock_frames_recover_the_original_reference_last`,
`test_module_clock_refuses_reentry_while_a_retained_context_awaits_recovery`,
`test_attached_waits_keeps_the_startup_hook_until_the_worker_settles` and
`test_attachment_refuses_a_double_installed_attribute_and_missing_hooks`.

#### Named readiness and settlement barriers

A sleep between a publication and the step that consumes it is not a clock
question: the scenario only knows that some worker has not published yet. Replace
it with `await_condition`, which states the condition, bounds the wait, moves no
clock, and names the barrier when the ceiling expires. Use it for entry
(readiness that a worker reached a point), release/acknowledgement (a parent
observed a child's outcome before the child may proceed) and settlement (a
scenario's own workers left the process table before its assertions) waits.

```python
from tests.clock_support import await_condition

stdout_parked = threading.Event()
await_condition(
    stdout_parked.is_set,
    5.0,
    name="stdout reader parked in the blocked read",
)
```

Selection rules:

- Prefer `await_condition` over `time.sleep`, over a hand-written
  `while time.monotonic() < deadline: … time.sleep(…)` poll, and over a
  `Event.wait()` whose result is checked only to decide whether to proceed. A
  hand-written poll that ends by asserting the same condition it polled for is
  the same barrier written worse: an expired ceiling silently falls through to
  the assertion below it, while `await_condition` raises `WatchdogTimeout`
  naming the condition that never arrived.
- Never use it where the *bounded return itself* is the behaviour under test: an
  expired policy budget, a join that must give up, a blocked renderer that must
  stay inside its shutdown reserve. Those stay measured on real wall time.
- A barrier that runs in a helper thread must deliver its effect even when the
  barrier fails, and record the failure for the scenario to assert. Otherwise a
  broken barrier becomes a hang instead of a named failure. The pattern used in
  `tests/test_npm_diagnostic_collection_phase8.py::_signal_after` and
  `tests/test_npm_environment_phase3_deadline.py::_interrupt_after` collects the
  `WatchdogTimeout` into a list that the test body asserts is empty.
- For multiprocess contenders, the barrier is an explicit `Event`/`Queue`
  handoff, not a fixed hold: the lock winner keeps the lock until the parent has
  collected every contender's outcome, which is what makes the serialization
  count exact instead of probable (see
  `tests/test_jigbox_build_generation_integration.py::_contender`).

Verified with:

```bash
.venv/bin/python -m pytest tests/test_clock_support.py \
  -n 8 --dist loadfile --tb=short -q
```

(`test_await_condition_returns_once_the_named_condition_holds`,
`test_await_condition_expiry_names_the_condition_and_fabricates_nothing`,
`test_await_condition_charges_no_logical_time_and_rejects_a_zero_ceiling`.)

#### One shared policy timeline for owner and fake-child scenarios

The timeline attachment owns the stage-pause context as well as settlement.
Failed settlement retains `_policy_pause` together with both module clocks;
`attachment.settle_and_restore()` restores them only after settlement succeeds.
This applies in either poll mode. Required worker cleanup belongs in an in-body
`try/finally` or settlement callback. Never rely on unittest `addCleanup` for
that cleanup: those callbacks run after the decorated method returns, outside
its timeline. Unrelated temporary-directory cleanup may remain registered.
The lifecycle and that unittest boundary are tested in
`tests/test_process_policy_timeline_support.py`.

When a scenario's subject is a *policy* budget — a total deadline, a grace
reserve, a cleanup-stage cap — the deadline arithmetic and the pauses that spend
it must move on one timeline, because they are one sequence. `tests/process_policy_timeline.py`
installs that timeline for a whole scenario:

| Handle | Effect |
| --- | --- |
| `policy_timeline(...)` | one `ManualClock` on the module time references the scenario reads, plus a charged `stage_pause`; the total deadline, the grace reserve and the stage caps then read and spend the same logical time |
| `policy_scenario(...)` | the same timeline around a whole test body and its settlement check; required worker cleanup must run in an in-body `try/finally`, not unittest `addCleanup` callbacks (which run after the wrapper exits) |
| `model_poll=False` | leaves the supervisor's bounded poll real and uses `settlement_guard` without poll or startup interception: select it when the end of supervision is not a total deadline (an interruption, a reader fault, an external client), because charging a poll no deadline bounds spins the supervisor and charges intervals the scenario never asked for |
| `settle_policy_workers(ceiling)` | the settlement barrier: it runs before the clock is restored, so an unsettled worker keeps the timeline armed instead of mixing logical and wall time |

Use `tests.process_policy_timeline`, not a new per-file timeline, for a fake-child
`run_streaming`/`collect_streams` scenario or an `OwnedProcess` lifecycle
scenario whose budget is the subject. Assert which boundaries charged
(`timeline.charged_polls`, `timeline.charged_stages`) rather than measuring a
watch, and keep reader readiness, joins and completion observation on real
synchronization. Do not apply it to a real-pipe or real-process scenario: its
wall-clock bound is the behaviour. A scenario whose path contains no policy-budget
wait at all — a cancellation whose every stage settles on the first observation —
gains nothing from the timeline and keeps the real time reference.

Verified with:

```bash
.venv/bin/python -m pytest tests/test_npm_environment_phase3_deadline.py \
  tests/test_npm_environment_streaming.py \
  tests/test_npm_environment_phase4_lifecycle.py \
  -n 8 --dist loadfile --tb=short -q
```

#### New timing-sensitive tests

Reach for the shared support before writing anything local:
`CallableClock` at an already-injected callable clock seam (heartbeat, sink
latency, TTL) instead of another local `_FakeClock`; `await_condition` instead of
`time.sleep`; `policy_timeline`/`policy_scenario` instead of a file-private clock
or a widened production budget. Never raise a policy deadline, grace or stage cap
to make a test pass: pass a smaller value to an existing public policy input, or
put the budget on the shared timeline.

#### Real watchdogs

```python
import threading
from types import SimpleNamespace

from tests.clock_support import WatchdogTimeout, await_event, real_watchdog

owner = SimpleNamespace(phase_done=threading.Event())
sibling_ready, never_set = threading.Event(), threading.Event()
sibling_ready.set()                              # the real readiness actually happened

assert await_event(sibling_ready, 5.0, name="reader thread ready")  # real waiting, zero charge
with real_watchdog(owner.phase_done, 0.05, name="phase settlement"):
    # The scenario ceiling governs, and the real unfinished state is reported.
    assert owner.phase_done.wait(30.0) is False
try:
    await_event(never_set, 0.01, name="absent completion")
    raise AssertionError("an unmet condition must not pass a real watchdog")
except WatchdogTimeout as expired:
    assert "absent completion" in str(expired)
```

A watchdog is a ceiling on coordination, not a sleep and not policy time: it
never advances the clock, never reports completion the real component did not
reach, and it waits through the real wait the event's **class** provides, so a
scenario-installed wait override on that event is bypassed however it is bound -
a modelled wait, another watchdog, a closure or a helper bound to its own
adapter object. A real expiry therefore still raises `WatchdogTimeout` while a
`model_event_wait` or `real_watchdog` adapter covers the same event, and the
ceiling the caller asked for governs: an installed adapter's ceiling never
replaces it and an override never answers in place of waiting. An object whose
class exposes no `wait` is refused with an actionable error instead of being
awaited through an instance attribute, which is what an adapter installs.
Do not apply it to a wait whose timeout semantics **are** the subject of the
test; model that wait with `model_event_wait` or leave it real. The same
class-level rule also gates installation: a target whose class exposes no `wait`
is refused by `real_watchdog`, by `owner_waits(watchdogs=...)` and by
`attached_waits`, before any attribute is replaced, so a half-installed owner is
impossible and a fabricated success can never be installed as a real ceiling.
Pinned by
`test_real_watchdog_requires_actual_completion_before_reporting_success`,
`test_real_watchdog_expiry_reports_failure_without_fabricating_completion`,
`test_real_watchdog_waiting_advances_no_logical_time`,
`test_installed_real_watchdog_uses_its_ceiling_not_the_callers_budget`,
`test_installed_real_watchdog_is_restored_on_every_exit_path`,
`test_await_event_bypasses_an_installed_modelled_wait`,
`test_await_event_expiry_under_a_modelled_wait_charges_nothing`,
`test_await_event_uses_its_own_ceiling_under_an_installed_real_watchdog`,
`test_await_event_ignores_a_wait_override_that_is_not_bound_to_the_event`,
`test_await_event_refuses_an_object_with_no_class_level_real_wait`,
`test_real_watchdog_refuses_an_object_with_only_an_instance_level_wait`,
`test_attached_watchdog_refuses_an_unsupported_target_before_any_replacement` and
`test_startup_hook_attachment_refuses_an_unsupported_watchdog_target`.

#### Adapter boundaries a scenario must keep

- **A pending loop needs a settlement owner.** A modelled wait does not block, so
  a policy loop that would otherwise spin must terminate because its logical
  deadline expired (charge it with `stage_pause` or `model_event_wait`) or
  because the scenario released the work through a real event or barrier.
  Classify loop termination before migrating; never rely on the watchdog to end
  the loop.
- **One timeline per patched module.** Every participating owner in one
  `module_clock` context shares that clock, so only the scenario step that owns
  an interval may charge it. Independent per-owner timelines are not supported
  by the shared support; a test that genuinely needs one stays as it is with a
  recorded reason rather than gaining a production seam. Compatible same-clock
  nesting of that module's own context stays allowed, and retention never closes
  a *different* module of the same clock.
- **Finish recovery before re-entering a retained module.** A module whose
  `module_clock` context was retained by a failed settlement step cannot enter a
  new clock context - same clock or another one - until the scenario settles its
  participants and calls `attachment.settle_and_restore()`; the refusal is a
  `ClockDomainError` that states that sequence, and it changes nothing. Re-entry
  would hide a patched reference a live participant may still be reading.
- **One adapter per wait.** Registering both a modelled interval and a real
  watchdog on the same owner event raises an error: one wait has one timeout
  authority. A watchdog additionally refuses a target whose class has no real
  `wait`, before installing anything.
- **What stays real.** Real subprocesses, signals, pipes, blocked callbacks,
  interpreter startup, bounded return and real readiness remain real integration
  evidence. Use exact-representable intervals (`0.015625`, `0.03125`, `0.0625`)
  whenever a test asserts an exact deadline or remaining budget.

Write new timing-sensitive tests with these adapters rather than another local
`Clock`, a patched standard-library attribute or a widened production budget.

| Adapter boundary | Test in `tests/test_clock_support.py` |
| --- | --- |
| Restoration on normal, assertion and interruption exits | `test_module_clock_reference_is_restored_on_every_exit_path`, `test_stage_pause_is_restored_after_an_exceptional_exit`, `test_modelled_wait_is_restored_on_every_exit_path`, `test_installed_real_watchdog_is_restored_on_every_exit_path`, `test_join_budget_charges_nothing_by_itself_on_every_exit_path`, `test_every_installed_adapter_is_restored_on_every_exit_path` |
| One shared timeline, rejected overlap, no standard-library patching | `test_reentrant_module_clock_context_shares_one_timeline_and_restores_once`, `test_overlapping_incompatible_module_clock_domains_are_rejected_actionably`, `test_module_clock_refuses_reentry_while_a_retained_context_awaits_recovery`, `test_module_clock_never_patches_the_shared_standard_library_time_module`, `test_module_clock_reads_never_advance_logical_time_however_often_read` |

Do not attach the clock to production code, and do not patch the shared
standard-library `time` module, `threading.Event.wait` or `threading.Thread.join`
from a test: one timeline belongs to one selected module or owner set, and it
must stay installed until that scenario's workers settle. Use the scoped adapters
above for that installation instead of reaching for `mock.patch` on a
standard-library attribute; the narrow filtered interception an existing fault
test already performs may stay when that interception **is** the boundary the
test proves.

## Docker image tests

Changes that modify the Dockerfile must be checked on the host, from the
repository root, using the Hadolint-based script:

```bash
scripts/check-dockerfile
```

The script requires Docker, which is available on the host but not inside the
container where the agent runs. It uses the immutably pinned official Hadolint
image; Hadolint is not installed through Python.

Python tests do not replace this check. Preserve the script's exit status and
report any failure. If the host-side check cannot be run, explicitly report it
as not performed rather than claiming successful verification.
