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
revision or source-state fingerprint, exact commands, relevant environment,
exit statuses, result counts, significant warnings and limitations. Historical
results apply only to their checked source state; source changes require fresh
checks. No permanent storage or commit of summaries/full logs is required.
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

Each example below is executable and has a passing focused test in
`tests/test_clock_support.py`.

#### Frozen time for one module

```python
import time

import docker.process as process
from tests.clock_support import ManualClock, module_clock

clock = ManualClock(origin=100.0)
with module_clock(process, clock):
    assert process.time.monotonic() == 100.0   # this module reads logical time
    assert process.time.sleep is time.sleep    # every other operation stays real
assert process.time is time                    # restored on every exit path
```

An unrelated module keeps its own real clock, and a second `module_clock` on the
same module with a different clock or a different override set raises
`ClockDomainError` instead of nesting two timelines: one module-patched context
has one timeline. Pinned by
`test_module_clock_replaces_only_selected_reads_of_the_selected_module`,
`test_each_patched_module_keeps_one_timeline_while_other_clocks_stay_real`,
`test_module_clock_never_patches_the_shared_standard_library_time_module` and
`test_overlapping_incompatible_module_clock_domains_are_rejected_actionably`.

#### Stage progression

```python
import docker.process as process
from tests.clock_support import ManualClock, module_clock, stage_pause

clock = ManualClock(origin=100.0)
with (
    module_clock(process, clock),
    stage_pause(process, clock, label="stage-1") as pause,
):
    process._policy_pause(min(0.015625, max(0.0, 100.03125 - process.time.monotonic())))
    assert clock.monotonic() == 100.015625
    assert pause.charged == (0.015625,)
```

Only that named function advances time, and only by the interval the policy
itself requested; a refused interval (negative, non-finite, non-numeric) charges
nothing. Reading the module's clock a thousand times still charges nothing, which
is what makes the charge evidence meaningful. Pinned by
`test_selected_stage_pause_advances_only_the_requested_interval_once_per_call`,
`test_stage_pause_refuses_an_invalid_interval_without_charging` and
`test_stage_pause_charges_nothing_for_clock_reads`.

#### Supervisor timeout

```python
import threading

from tests.clock_support import Advancement, ManualClock, model_event_wait

clock = ManualClock(origin=100.0)
expiry = threading.Event()
with model_event_wait(expiry, clock, label="supervisor-expiry") as wait:
    assert wait.wait(0.03125) is False   # modelled expiry: charged, and it never blocks
    expiry.set()
    assert wait.wait(0.5) is True        # completion observed: no interval charged
    assert clock.journal() == (Advancement(0.03125, "supervisor-expiry"),)
```

A modelled wait never blocks, so it cannot be used to synchronize anything: it
charges the interval the scenario is modelling and reports what the real event
actually says afterwards. An unbounded `wait(None)`, `wait(math.inf)` or negative
timeout raises `UnsupportedTimeout` rather than advancing by `None`. Pinned by
`test_already_set_event_returns_true_without_charging_a_simulated_timeout`,
`test_modelled_unsignalled_timeout_returns_false_and_charges_its_interval`,
`test_modelled_timeout_never_blocks_and_charges_exactly_its_interval`,
`test_modelled_wait_reports_the_real_settled_state_after_charging` and
`test_modelled_wait_rejects_an_unbounded_wait_explicitly`.

#### Interrupted-join accounting

```python
from tests.clock_support import Advancement, ManualClock, join_budget

clock = ManualClock(origin=100.0)
with join_budget(clock, total=0.0625, label="join") as budget:
    assert budget.charge_poll(0.015625) is True   # one observation step pays its own interval
    try:
        budget.interrupt_after(0.03125, OSError("join interrupted while live"))
    except OSError as interrupted:
        error = interrupted
    assert error.args == ("join interrupted while live",)
    assert budget.remaining() == 0.015625          # the same single armed deadline
    budget.interrupt_after(0.03125)                # observing that result again charges nothing
    assert clock.journal() == (
        Advancement(0.015625, "join poll"),
        Advancement(0.03125, "join interrupted"),
    )
```

The allowance is armed once, on entry, and every charge is measured against
what that armed deadline still allows. A poll, the one modelled interruption and
any other scenario boundary that advanced the shared clock all draw on the same
allowance, so a charge larger than the remainder is refused before time or
journal changes, while a charge of exactly the remainder is legal and exhausts
it. Repeated observation of an interrupted join cannot re-arm the deadline and
charges nothing at all, because it is an observation rather than an expenditure.
The raised object is the scenario's original error, so error identity and
precedence assertions survive; a non-positive or non-finite allowance is refused
when the context is entered. Pin this with
`test_join_budget_arms_one_deadline_and_lets_charges_consume_it`,
`test_partial_interrupted_join_charges_once_and_preserves_the_error_object`,
`test_interrupted_join_re_raises_the_original_error_on_observation`,
`test_join_budget_refuses_a_charge_beyond_the_remaining_budget`,
`test_join_budget_refuses_a_poll_beyond_what_a_prior_interruption_left`,
`test_join_budget_charges_respect_advancement_by_another_scenario_boundary`,
`test_join_budget_accepts_a_poll_of_exactly_the_remaining_allowance` and
`test_join_budget_rejects_invalid_intervals_without_charging`.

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
