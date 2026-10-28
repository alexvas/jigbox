"""Contract tests for the shared controlled clock core and its adapters.

The core contract is that logical time is read without side effects and moves
*only* through explicitly validated advancement.  The adapter contract is that
a scenario attaches that core narrowly: to one selected module's time
reference, one selected stage pause, one selected event timeout, one explicitly
modelled interrupted wait and a separately named real watchdog that never
charges logical time.  Wall time, thread scheduling and read frequency must
never contribute elapsed logical time, and every accepted advancement must be
provable afterwards through the progression journal rather than through a
stopwatch.
"""

from __future__ import annotations

import math
import threading
import time
from collections import Counter
from collections.abc import Callable
from types import ModuleType

import pytest

from tests.clock_support import (
    Advancement,
    CallableClock,
    ClockDomainError,
    ManualClock,
    SettlementIncomplete,
    UnsupportedTimeout,
    WatchdogTimeout,
    attached_waits,
    await_condition,
    await_event,
    join_budget,
    model_event_wait,
    module_clock,
    owner_waits,
    real_watchdog,
    stage_pause,
)


def test_default_origin_is_a_finite_logical_epoch() -> None:
    clock = ManualClock()
    assert clock.monotonic() == 0.0
    assert clock.elapsed() == 0.0
    assert clock.journal() == ()


@pytest.mark.parametrize("origin", [-1000.5, 100.0, 1.7e308, 0])
def test_finite_origins_are_accepted_exactly(origin: float) -> None:
    clock = ManualClock(origin=origin)
    assert clock.monotonic() == float(origin)
    assert math.isfinite(clock.monotonic())
    assert clock.journal() == ()


@pytest.mark.parametrize("origin", [math.nan, math.inf, -math.inf])
def test_non_finite_origin_is_rejected_actionably(origin: float) -> None:
    with pytest.raises(ValueError, match="origin") as raised:
        ManualClock(origin=origin)
    assert repr(origin) in str(raised.value)


@pytest.mark.parametrize("origin", ["0.0", None, object()])
def test_non_numeric_origin_is_rejected_actionably(origin: object) -> None:
    with pytest.raises(TypeError, match="origin") as raised:
        ManualClock(origin=origin)
    assert type(origin).__name__ in str(raised.value)


def test_reads_are_pure_and_read_frequency_never_elapses_logical_time() -> None:
    clock = ManualClock(origin=100.0)
    observed = {clock.monotonic() for _ in range(2000)}
    assert observed == {100.0}
    assert clock.monotonic() == clock.monotonic() == clock.monotonic()
    assert clock.journal() == ()
    assert clock.elapsed() == 0.0


def test_concurrent_reads_never_advance_logical_time_or_journal() -> None:
    clock = ManualClock(origin=100.0)
    reader_count, reads_per_reader = 8, 250
    barrier = threading.Barrier(reader_count)
    observed: list[float] = []

    def read_repeatedly() -> None:
        barrier.wait(5)
        for _ in range(reads_per_reader):
            observed.append(clock.monotonic())

    readers = [threading.Thread(target=read_repeatedly) for _ in range(reader_count)]
    for reader in readers:
        reader.start()
    for reader in readers:
        reader.join(10)
        assert not reader.is_alive(), "test reader did not settle"

    assert len(observed) == reader_count * reads_per_reader
    assert set(observed) == {100.0}
    assert clock.journal() == ()
    assert clock.elapsed() == 0.0


def test_explicit_advance_moves_logical_time_once_per_call() -> None:
    clock = ManualClock(origin=100.0)
    assert clock.monotonic() == 100.0 and clock.journal() == ()  # reads are pure
    assert clock.advance(0.25, label="stage-1") == 100.25
    assert clock.monotonic() == 100.25
    assert clock.advance(0.5, label="stage-2") == 100.75
    assert clock.monotonic() == 100.75
    assert clock.journal() == (
        Advancement(0.25, "stage-1"),
        Advancement(0.5, "stage-2"),
    )
    assert clock.elapsed() == 0.75


def test_advance_without_a_label_is_recorded_with_no_scenario_label() -> None:
    clock = ManualClock(origin=10.0)
    assert clock.advance(0.125) == 10.125
    assert clock.journal() == (Advancement(0.125, None),)


def test_zero_advance_is_an_accepted_labelled_boundary_without_time_change() -> None:
    clock = ManualClock(origin=100.0)
    assert clock.advance(0.0, label="drain-start") == 100.0
    assert clock.monotonic() == 100.0
    assert clock.elapsed() == 0.0
    assert clock.journal() == (Advancement(0.0, "drain-start"),)


def test_logical_time_is_never_rewound_by_reads_or_zero_advances() -> None:
    clock = ManualClock(origin=1.0)
    observed = [clock.monotonic()]
    for seconds in (0.5, 0.0, 0.25, 0.0):
        clock.advance(seconds)
        observed.append(clock.monotonic())
    assert observed == [1.0, 1.5, 1.5, 1.75, 1.75]
    assert observed == sorted(observed)


@pytest.mark.parametrize("seconds", [0.25, 0.5, 0.125, 2.0, 0.0, 0.0625])
def test_exact_representable_increments_leave_no_arithmetic_drift(
    seconds: float,
) -> None:
    clock = ManualClock(origin=10.0)
    clock.advance(seconds)
    assert clock.monotonic() == 10.0 + seconds
    assert clock.elapsed() == seconds
    assert sum(record.seconds for record in clock.journal()) == seconds


def test_repeated_exact_increments_and_journal_agree_exactly() -> None:
    clock = ManualClock(origin=100.0)
    increments = (0.25, 0.5, 0.125, 0.0625)
    for index, seconds in enumerate(increments * 25):
        clock.advance(seconds, label=f"stage-{index % len(increments)}")
    expected = 100.0 + 25 * sum(increments)
    assert clock.monotonic() == expected
    assert clock.elapsed() == expected - 100.0
    assert sum(record.seconds for record in clock.journal()) == clock.elapsed()
    assert len(clock.journal()) == len(increments) * 25


def test_elapsed_matches_journal_sum_for_many_ordinary_inexact_deltas() -> None:
    # Expenditure must equal the documented journal sum, not an internal
    # running total: many inexact deltas expose the difference. A three-delta
    # case passes by accident; a thousand do not.
    clock = ManualClock(origin=100.0)
    for _ in range(1000):
        clock.advance(0.01, label="poll")
    total = sum(record.seconds for record in clock.journal())
    assert len(clock.journal()) == 1000
    assert clock.elapsed() == total
    assert total == pytest.approx(10.0, abs=1e-12)
    assert clock.elapsed() != clock.monotonic() - 100.0


def test_elapsed_matches_journal_sum_when_deltas_are_absorbed_by_the_total() -> None:
    # Deltas far below the running total's spacing are invisible to naive
    # left-to-right accumulation but are recovered by the journal sum that the
    # documentation promises, so `elapsed()` must agree with that sum.
    clock = ManualClock(origin=0.0)
    clock.advance(1e16, label="epoch-scale")
    for _ in range(1000):
        clock.advance(1.0, label="unit")
    total = sum(record.seconds for record in clock.journal())
    assert len(clock.journal()) == 1001
    assert clock.elapsed() == total
    assert clock.elapsed() == 1e16 + 1000.0
    assert clock.elapsed() != 1e16


def test_elapsed_matches_journal_sum_for_many_absorbed_and_inexact_deltas() -> None:
    # Combine an epoch whose spacing absorbs the tiny exact deltas with many
    # inexact deltas of different magnitudes, and compare the single promise:
    # `elapsed()` equals `sum(record.seconds for record in clock.journal())`.
    clock = ManualClock(origin=2.0**1020)
    pattern = (2.0**960, 0.01, 2.0**968, 1.0, 0.1)
    for _ in range(200):
        for seconds in pattern:
            clock.advance(seconds)
    total = sum(record.seconds for record in clock.journal())
    assert len(clock.journal()) == 200 * len(pattern)
    assert clock.elapsed() == total
    assert clock.elapsed() == pytest.approx(math.fsum(pattern * 200), rel=1e-12)
    assert clock.elapsed() != clock.monotonic() - 2.0**1020


def test_elapsed_accounts_for_deltas_the_origin_absorbs() -> None:
    # A delta smaller than half the epoch's spacing is absorbed by the policy
    # timeline, so expenditure cannot be re-derived as `monotonic() - origin`:
    # that derivation would report zero. Both values are exact powers of two, so
    # no floating-point approximation is involved in this expectation.
    origin, tiny = 2.0**1020, 2.0**960
    assert tiny * 2 < math.ulp(origin)
    assert origin + tiny == origin
    clock = ManualClock(origin=origin)
    for _ in range(4):
        clock.advance(tiny, label="absorbed")
    assert clock.monotonic() == origin
    assert clock.journal() == (Advancement(tiny, "absorbed"),) * 4
    assert clock.elapsed() == 4 * tiny
    assert clock.elapsed() == sum(record.seconds for record in clock.journal())


def test_elapsed_does_not_inherit_epoch_rounding_from_a_large_origin() -> None:
    # The epoch's own spacing must not inflate a charged delta: re-deriving
    # expenditure from `monotonic() - origin` here returns about two spacing
    # units instead of the one charged interval.
    origin, charged = 1e308, 1e292
    clock = ManualClock(origin=origin)
    assert clock.advance(charged, label="charged") != origin  # timeline did move
    assert clock.elapsed() == charged
    assert clock.elapsed() == sum(record.seconds for record in clock.journal())
    assert clock.elapsed() != clock.monotonic() - origin


def test_elapsed_equals_journal_sum_for_mixed_absorbed_and_resolved_deltas() -> None:
    origin = 2.0**1020
    absorbed, resolved = 2.0**960, 2.0**968
    assert math.ulp(origin) == resolved
    clock = ManualClock(origin=origin)
    for seconds in (absorbed, 0.0, resolved, absorbed):
        clock.advance(seconds)
    # Only the one-spacing delta moves the policy timeline; the journal and the
    # charged total account for every accepted delta regardless of the epoch.
    assert clock.monotonic() == origin + resolved
    assert clock.elapsed() == resolved + 2 * absorbed
    assert clock.elapsed() == sum(record.seconds for record in clock.journal())
    assert clock.elapsed() != clock.monotonic() - origin


def test_charged_total_overflow_is_rejected_without_state_mutation() -> None:
    # A large negative epoch keeps the policy timeline finite while the charged
    # total would overflow, so both totals are validated before any mutation.
    origin, first, second = -1.7e308, 1e308, 9e307
    clock = ManualClock(origin=origin)
    assert clock.advance(first, label="first") == origin + first
    assert math.isfinite(clock.monotonic()) and math.isfinite(clock.elapsed())
    assert clock.elapsed() == first

    with pytest.raises(OverflowError, match="advance") as raised:
        clock.advance(second, label="second")
    assert "charged" in str(raised.value)

    assert clock.monotonic() == origin + first
    assert math.isfinite(clock.monotonic())
    assert clock.elapsed() == first
    assert clock.journal() == (Advancement(first, "first"),)


def test_negative_zero_advance_is_an_accepted_zero_length_boundary() -> None:
    # Validation is value-based: -0.0 compares equal to 0.0, so it is an
    # accepted zero-length boundary and can never rewind logical time.
    clock = ManualClock(origin=5.0)
    assert clock.advance(-0.0, label="minus-zero") == 5.0
    assert clock.monotonic() == 5.0
    assert clock.elapsed() == 0.0
    assert clock.journal() == (Advancement(0.0, "minus-zero"),)
    assert clock.advance(-0.0) == 5.0
    assert len(clock.journal()) == 2


@pytest.mark.parametrize("seconds", [-0.25, -1.0, -1e-9, math.nan, math.inf, -math.inf])
def test_invalid_advance_changes_neither_time_nor_journal(seconds: float) -> None:
    clock = ManualClock(origin=100.0)
    clock.advance(0.25, label="charged")
    time_before, journal_before = clock.monotonic(), clock.journal()

    with pytest.raises(ValueError, match="advance") as raised:
        clock.advance(seconds, label="rejected")

    message = str(raised.value)
    assert "rejected" in message
    assert repr(seconds) in message
    assert clock.monotonic() == time_before
    assert clock.journal() == journal_before
    assert clock.elapsed() == 0.25
    assert len(clock.journal()) == 1


@pytest.mark.parametrize("seconds", ["0.25", None, object()])
def test_non_numeric_advance_changes_neither_time_nor_journal(seconds: object) -> None:
    clock = ManualClock(origin=100.0)
    clock.advance(0.25, label="charged")
    time_before, journal_before = clock.monotonic(), clock.journal()

    with pytest.raises(TypeError, match="advance") as raised:
        clock.advance(seconds, label="rejected")

    assert type(seconds).__name__ in str(raised.value)
    assert clock.monotonic() == time_before
    assert clock.journal() == journal_before
    assert clock.elapsed() == 0.25


def test_overflowing_advance_is_rejected_and_keeps_logical_time_finite() -> None:
    clock = ManualClock(origin=1.7e308)
    with pytest.raises(OverflowError, match="advance") as raised:
        clock.advance(1e308, label="overflow")
    assert "overflow" in str(raised.value)
    assert clock.monotonic() == 1.7e308
    assert math.isfinite(clock.monotonic())
    assert clock.journal() == ()
    assert clock.elapsed() == 0.0


def test_accumulated_advances_toward_the_finite_limit_stop_before_overflow() -> None:
    clock = ManualClock(origin=1.7e308)
    step = 5e306
    expected = 1.7e308 + step
    assert math.isfinite(expected)
    assert clock.advance(step, label="step-1") == expected
    with pytest.raises(OverflowError, match="advance"):
        clock.advance(1e308, label="step-2")
    assert clock.journal() == (Advancement(step, "step-1"),)
    assert clock.monotonic() == expected
    assert math.isfinite(clock.monotonic())


def test_each_accepted_advance_is_recorded_once_in_order() -> None:
    clock = ManualClock(origin=100.0)
    for index, seconds in enumerate((0.25, 0.5, 0.125)):
        clock.advance(seconds, label=f"stage-{index}")
    journal = clock.journal()
    assert len(journal) == 3
    assert [record.seconds for record in journal] == [0.25, 0.5, 0.125]
    assert [record.label for record in journal] == ["stage-0", "stage-1", "stage-2"]


def test_journal_snapshot_is_a_point_in_time_view() -> None:
    clock = ManualClock(origin=100.0)
    empty = clock.journal()
    clock.advance(0.5, label="later")
    assert empty == ()
    assert clock.journal() == (Advancement(0.5, "later"),)


def test_journal_snapshot_cannot_mutate_clock_state() -> None:
    clock = ManualClock(origin=100.0)
    clock.advance(0.25, label="first")
    snapshot = clock.journal()

    assert isinstance(snapshot, tuple)
    with pytest.raises(AttributeError, match="append"):
        snapshot.append(Advancement(9.0, "injected"))
    with pytest.raises(AttributeError, match="seconds"):
        snapshot[0].seconds = 9.0
    with pytest.raises(AttributeError, match="label"):
        snapshot[0].label = "injected"

    assert clock.journal() == (Advancement(0.25, "first"),)
    assert clock.monotonic() == 100.25
    assert clock.elapsed() == 0.25


def test_advancement_record_defaults_to_no_label_and_is_immutable() -> None:
    record = Advancement(0.25)
    assert record.seconds == 0.25
    assert record.label is None
    with pytest.raises(AttributeError, match="seconds"):
        record.seconds = 9.0
    assert Advancement(0.25, "stage") == Advancement(0.25, "stage")
    assert Advancement(0.25, "stage") != Advancement(0.5, "stage")


def test_concurrent_advances_lose_no_updates_or_journal_entries() -> None:
    clock = ManualClock(origin=100.0)
    worker_count, advances_per_worker = 8, 40
    barrier = threading.Barrier(worker_count)

    def advance_repeatedly(worker: int) -> None:
        barrier.wait(5)
        for _ in range(advances_per_worker):
            clock.advance(0.25, label=f"worker-{worker}")

    workers = [
        threading.Thread(target=advance_repeatedly, args=(worker,))
        for worker in range(worker_count)
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(10)
        assert not worker.is_alive(), "test worker did not settle"

    accepted = worker_count * advances_per_worker
    journal = clock.journal()
    assert len(journal) == accepted
    assert all(record.seconds == 0.25 for record in journal)
    assert Counter(record.label for record in journal) == {
        f"worker-{worker}": advances_per_worker for worker in range(worker_count)
    }
    assert clock.monotonic() == 100.0 + accepted * 0.25
    assert clock.elapsed() == accepted * 0.25
    assert sum(record.seconds for record in journal) == clock.elapsed()


def test_concurrent_reads_observe_only_published_logical_times() -> None:
    clock = ManualClock(origin=0.0)
    advances = 400
    stop = threading.Event()
    observations: list[float] = []
    record_lock = threading.Lock()

    def read_loop() -> None:
        while not stop.is_set():
            value = clock.monotonic()
            with record_lock:
                observations.append(value)
        # Settled observation after the advancing scenario finished, so the
        # final published logical time is observed by every reader.
        with record_lock:
            observations.append(clock.monotonic())

    readers = [threading.Thread(target=read_loop) for _ in range(4)]
    for reader in readers:
        reader.start()
    try:
        for _ in range(advances):
            clock.advance(0.25, label="stage")
    finally:
        stop.set()
        for reader in readers:
            reader.join(10)
            assert not reader.is_alive(), "test reader did not settle"

    reachable = {0.25 * step for step in range(advances + 1)}
    assert observations, "logical clock reads produced no observations"
    assert set(observations) <= reachable
    assert max(observations) == 0.25 * advances
    assert clock.monotonic() == 0.25 * advances
    assert clock.elapsed() == 0.25 * advances
    assert clock.journal() == (Advancement(0.25, "stage"),) * advances


def test_concurrent_invalid_advances_are_rejected_without_state_change() -> None:
    clock = ManualClock(origin=100.0)
    clock.advance(0.25, label="charged")
    worker_count, attempts_per_worker = 6, 20
    barrier = threading.Barrier(worker_count)
    rejections: list[str] = []

    def attempt_invalid(worker: int) -> None:
        barrier.wait(5)
        for attempt in range(attempts_per_worker):
            try:
                clock.advance(-0.25, label=f"invalid-{worker}-{attempt}")
            except ValueError as error:
                rejections.append(str(error))

    workers = [
        threading.Thread(target=attempt_invalid, args=(worker,))
        for worker in range(worker_count)
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(10)
        assert not worker.is_alive(), "test worker did not settle"

    assert len(rejections) == worker_count * attempts_per_worker
    assert clock.monotonic() == 100.25
    assert clock.journal() == (Advancement(0.25, "charged"),)
    assert clock.elapsed() == 0.25


# ---------------------------------------------------------------------------
# Adapter contract: scoped time domains, selected waits, real watchdogs
# ---------------------------------------------------------------------------


def _child_module(name: str) -> ModuleType:
    """Return a module that binds the shared standard-library ``time`` reference.

    Production modules do this with ``import time``, so a scenario isolates its
    timeline by replacing *that module's* reference, never the shared module.
    """
    module = ModuleType(name)
    module.time = time
    module._policy_pause = lambda seconds: module.time.sleep(seconds)
    return module


class _SettlingEvent:
    """An event-like observation that settles between entry check and poll."""

    def __init__(self) -> None:
        self._observations = 0

    def is_set(self) -> bool:
        self._observations += 1
        return self._observations > 1


class _SupervisedOwner:
    """A test owner whose startup hook hands its waits to a worker thread."""

    def __init__(self) -> None:
        self._request = threading.Event()
        self._completion = threading.Event()
        self._other = threading.Event()
        self.uses: list[tuple[str, bool]] = []
        self.settle_saw_adapter: bool | None = None
        self.worker: threading.Thread | None = None

    def _start_supervisor(self) -> None:
        self.worker = threading.Thread(target=self._supervise, name="p3-supervisor")
        self.worker.start()

    def _supervise(self) -> None:
        for _ in range(3):
            self.uses.append(("request", self._request.wait(0.02)))
        self._completion.set()

    def settle(self) -> None:
        """Join the real worker and record whether the scenario waits remain."""
        if self.worker is not None:
            self.worker.join(5)
            assert not self.worker.is_alive(), "test worker did not settle"
        self.settle_saw_adapter = "wait" in vars(self._request)


class _SubclassedEvent(threading.Event):
    """A real event whose *class* supplies the real wait operation."""


class _FabricatingWait:
    """A scenario-installed wait that is not bound to the event it replaced.

    A plain callable object like this one - the same category as a closure or a
    ``functools.partial`` - carries no ``__self__``, which is exactly why a real
    wait may not be identified by what an installed ``wait`` happens to be bound
    to.  Calling it would report a completion the real component never reached.
    """

    def __init__(self) -> None:
        self.calls: list[float | None] = []

    def __call__(self, timeout: float | None = None) -> bool:
        self.calls.append(timeout)
        return True  # a fabricated completion, never a real observation


class _InstanceWaitOnly:
    """An object whose only ``wait`` is an instance attribute, so it has no real wait.

    The fabricated wait reports success and, when a clock is supplied, charges
    logical time: exactly the two things a real coordination path must never let
    an installed instance-level adapter do.
    """

    def __init__(self, clock: ManualClock | None = None) -> None:
        self.calls: list[float | None] = []
        self.charged: list[float] = []
        self._clock = clock
        self.wait = self._fabricate

    def _fabricate(self, timeout: float | None = None) -> bool:
        self.calls.append(timeout)
        if self._clock is not None:
            self.charged.append(0.015625)
            self._clock.advance(0.015625, label="instance-level wait")
        return True


class _MixedTargetOwner:
    """One real event plus one instance-level-only wait, for refusal ordering."""

    def __init__(self, clock: ManualClock) -> None:
        self._request = threading.Event()
        self._completion = _InstanceWaitOnly(clock)


class _UnsupportedTargetOwner:
    """An owner whose watchdog target has no class-level real wait."""

    def __init__(self, clock: ManualClock) -> None:
        self._request = threading.Event()
        self._completion = _InstanceWaitOnly(clock)

    def _start_supervisor(self) -> None:
        """The startup hook the attachment patches; this owner starts no worker."""


class _HeldWorkerOwner:
    """An owner whose worker stays inside the patched scenario window.

    The worker blocks on a scenario barrier.  Once released it records what its
    module's time reference and its own wait looked like, so a test can prove a
    live participant never observed restored real time or a restored real wait.
    ``settle_failures`` makes the scenario's settlement step fail a chosen number
    of passes, which is how the settlement-failure paths are reached without a
    race.
    """

    def __init__(self, clock: ManualClock, module: ModuleType) -> None:
        self._request = threading.Event()
        self._completion = threading.Event()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.observed: list[tuple[float, str, bool]] = []
        self.settle_passes = 0
        self.settle_failures = 0
        self.worker: threading.Thread | None = None
        self._clock = clock
        self._module = module

    def start_supervision(self) -> None:
        self.worker = threading.Thread(target=self._supervise, name="p3-held-worker")
        self.worker.start()

    def _supervise(self) -> None:
        self.entered.set()
        self.release.wait(5.0)  # scenario barrier, released by the test
        for _ in range(2):
            self.observed.append(
                (
                    self._module.time.monotonic(),
                    type(self._module.time).__name__,
                    "wait" in vars(self._request),
                )
            )
            self._request.wait(0.01)  # the scenario's modelled wait
        self._clock.advance(0.015625, label="worker-timeline")
        self._completion.set()

    def settle(self) -> None:
        """The scenario's settlement step: release the barrier, then join."""
        self.settle_passes += 1
        if self.settle_failures:
            self.settle_failures -= 1
            raise AssertionError("injected settlement failure")
        self.release.set()
        assert self.worker is not None
        self.worker.join(5)
        assert not self.worker.is_alive(), "test worker did not settle"

    @property
    def worker_is_live(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def release_barrier_and_join(self) -> None:
        """The scenario's own ``finally`` obligation: no barrier left unreleased."""
        self.release.set()
        assert self.worker is not None
        self.worker.join(5)
        assert not self.worker.is_alive(), "test worker did not settle"


def _real_seconds(action: Callable[[], object]) -> float:
    """Return the wall seconds one real-wait action took, discarding its result.

    A real wait cannot return before the ceiling it asked for, so a lower bound
    on this value proves the awaited path really blocked; an upper bound proves
    no foreign ceiling governed.  Neither bound depends on how long the
    scheduler takes to interleave a worker, because the awaited event is
    released 0.05 seconds into a 5.0-second ceiling.
    """
    started = time.monotonic()
    action()
    return time.monotonic() - started


def _expired_watchdog(event: object, ceiling: float, name: str) -> tuple[float, str]:
    """Expire one real watchdog on *event*, returning its duration and diagnostic.

    Expiry is mandatory here: an ``await_event`` that reported completion the
    real object never reached fails the test instead of yielding a duration.
    """
    started = time.monotonic()
    try:
        await_event(event, ceiling, name=name)
    except WatchdogTimeout as expired:
        return time.monotonic() - started, str(expired)
    pytest.fail(
        f"await_event({name!r}) reported a completion the real object never reached"
    )


def test_module_clock_replaces_only_selected_reads_of_the_selected_module() -> None:
    module = _child_module("jigbox_p3_child_a")
    unrelated = _child_module("jigbox_p3_child_b")
    original, clock = module.time, ManualClock(origin=100.0)

    with module_clock(module, clock) as domain:
        assert domain.module is module and domain.clock is clock
        assert module.time is not original
        assert module.time.monotonic() == 100.0
        assert clock.advance(0.5, label="stage-1") == 100.5
        assert module.time.monotonic() == 100.5
        # Every untouched operation delegates to the real standard-library module.
        assert module.time.sleep is time.sleep
        assert module.time.perf_counter is time.perf_counter
        assert module.time.monotonic_ns is time.monotonic_ns
        before_ns = module.time.monotonic_ns()
        module.time.sleep(0.001)
        assert module.time.monotonic_ns() > before_ns
        # An unrelated module keeps its own reference and a real clock.
        assert unrelated.time is original
        first_real = unrelated.time.monotonic()
        unrelated.time.sleep(0.001)
        assert unrelated.time.monotonic() > first_real
        assert unrelated.time.monotonic() != module.time.monotonic()

    assert module.time is original
    assert module.time.monotonic is time.monotonic


def test_each_patched_module_keeps_one_timeline_while_other_clocks_stay_real() -> None:
    left = _child_module("jigbox_p3_left")
    right = _child_module("jigbox_p3_right")
    untouched = _child_module("jigbox_p3_untouched")
    left_clock, right_clock = ManualClock(origin=10.0), ManualClock(origin=1000.0)

    with module_clock(left, left_clock), module_clock(right, right_clock):
        assert left.time.monotonic() == 10.0 and right.time.monotonic() == 1000.0
        left_clock.advance(2.0, label="left-stage")
        assert left.time.monotonic() == 12.0
        assert right.time.monotonic() == 1000.0
        assert right_clock.journal() == ()
        assert left_clock.elapsed() == 2.0

    assert untouched.time is time and left.time is time and right.time is time


def test_module_clock_reads_never_advance_logical_time_however_often_read() -> None:
    module, clock = _child_module("jigbox_p3_pure_reads"), ManualClock(origin=100.0)
    with module_clock(module, clock):
        observed = {module.time.monotonic() for _ in range(5000)}
    assert observed == {100.0}
    assert clock.journal() == ()
    assert clock.elapsed() == 0.0


def test_module_clock_never_patches_the_shared_standard_library_time_module() -> None:
    module = _child_module("jigbox_p3_no_stdlib_patch")
    clock, real_monotonic = ManualClock(origin=100.0), time.monotonic

    with module_clock(module, clock):
        assert time.monotonic is real_monotonic
        assert clock.advance(5.0, label="stage-1") == 105.0
        assert module.time.monotonic() == 105.0
        assert time.monotonic() != 105.0
        first_real = time.monotonic()
        time.sleep(0.001)
        assert time.monotonic() > first_real

    assert time.monotonic is real_monotonic


@pytest.mark.parametrize("exit_kind", ["normal", "assertion", "interruption"])
def test_module_clock_reference_is_restored_on_every_exit_path(
    exit_kind: str,
) -> None:
    module = _child_module(f"jigbox_p3_restore_{exit_kind}")
    clock = ManualClock(origin=100.0)

    def run() -> None:
        with module_clock(module, clock):
            assert module.time.monotonic() == 100.0
            if exit_kind == "assertion":
                assert module.time.monotonic() == 101.0, "injected scenario failure"
            if exit_kind == "interruption":
                raise KeyboardInterrupt("injected scenario interruption")

    if exit_kind == "normal":
        run()
    else:
        with pytest.raises(
            (AssertionError, KeyboardInterrupt), match="injected scenario"
        ):
            run()
    assert module.time is time
    assert module.time.monotonic is time.monotonic


def test_overlapping_incompatible_module_clock_domains_are_rejected_actionably() -> (
    None
):
    module = _child_module("jigbox_p3_overlap")
    first, second = ManualClock(origin=0.0), ManualClock(origin=500.0)

    with module_clock(module, first):
        with pytest.raises(ClockDomainError) as raised:
            with module_clock(module, second):
                pytest.fail("an incompatible clock domain must not install")
        message = str(raised.value)
        assert "jigbox_p3_overlap" in message and "timeline" in message
        assert "500.0" in message  # the rejected timeline is identified
        assert module.time.monotonic() == 0.0  # nothing was installed

        with pytest.raises(ClockDomainError, match="functions"):
            with module_clock(module, first, functions=("perf_counter",)):
                pytest.fail("a different override set must not install")
        assert module.time.monotonic() == 0.0

    assert module.time is time


def test_reentrant_module_clock_context_shares_one_timeline_and_restores_once() -> None:
    module, clock = _child_module("jigbox_p3_reentrant"), ManualClock(origin=100.0)

    with module_clock(module, clock) as outer:
        with module_clock(module, clock) as inner:
            assert inner.clock is outer.clock is clock
            clock.advance(0.25, label="inner-stage")
            assert module.time.monotonic() == 100.25
        assert module.time.monotonic() == 100.25  # the outer domain is still active
        clock.advance(0.25, label="outer-stage")
        assert module.time.monotonic() == 100.5

    assert module.time is time
    assert clock.journal() == (
        Advancement(0.25, "inner-stage"),
        Advancement(0.25, "outer-stage"),
    )


def test_selected_stage_pause_advances_only_the_requested_interval_once_per_call() -> (
    None
):
    module = _child_module("jigbox_p3_pause")
    unrelated = _child_module("jigbox_p3_pause_other")
    clock, original_pause = ManualClock(origin=100.0), module._policy_pause

    with (
        module_clock(module, clock),
        stage_pause(module, clock, label="stage-pause") as pause,
    ):
        assert module._policy_pause is not original_pause
        module._policy_pause(0.25)
        module._policy_pause(0.5)
        assert clock.monotonic() == 100.75
        assert pause.charged == (0.25, 0.5)
        assert clock.journal() == (
            Advancement(0.25, "stage-pause"),
            Advancement(0.5, "stage-pause"),
        )
        assert clock.elapsed() == 0.75

    assert module._policy_pause is original_pause
    assert unrelated._policy_pause is not module._policy_pause


@pytest.mark.parametrize(
    "seconds", [-0.25, math.nan, math.inf, -math.inf, "0.25", None]
)
def test_stage_pause_refuses_an_invalid_interval_without_charging(
    seconds: object,
) -> None:
    module, clock = _child_module("jigbox_p3_pause_invalid"), ManualClock(origin=100.0)
    with (
        module_clock(module, clock),
        stage_pause(module, clock, label="stage-pause") as pause,
    ):
        with pytest.raises((ValueError, TypeError)) as raised:
            module._policy_pause(seconds)
        message = str(raised.value)
        assert "_policy_pause" in message and "stage-pause" in message
        assert clock.monotonic() == 100.0
        assert pause.charged == ()
        assert clock.journal() == () and clock.elapsed() == 0.0


def test_stage_pause_charges_nothing_for_clock_reads() -> None:
    module, clock = _child_module("jigbox_p3_pause_reads"), ManualClock(origin=100.0)
    with (
        module_clock(module, clock),
        stage_pause(module, clock, label="stage-pause") as pause,
    ):
        for _ in range(1000):
            assert module.time.monotonic() == 100.0
        assert clock.journal() == ()
        assert clock.elapsed() == 0.0
        assert pause.charged == ()

        # A production-like capped policy step consumes one stage deadline in
        # two accepted pauses, and each step charges only its own interval.
        for expected in (100.015625, 100.03125):
            module._policy_pause(
                min(0.015625, max(0.0, 100.03125 - module.time.monotonic()))
            )
            assert clock.monotonic() == expected
        assert clock.journal() == (Advancement(0.015625, "stage-pause"),) * 2
        assert clock.elapsed() == 0.03125


def test_stage_pause_is_restored_after_an_exceptional_exit() -> None:
    module, clock = _child_module("jigbox_p3_pause_restore"), ManualClock(origin=100.0)
    original_pause = module._policy_pause

    with pytest.raises(RuntimeError, match="scenario failed"):
        with module_clock(module, clock), stage_pause(module, clock, label="stage"):
            module._policy_pause(0.25)
            raise RuntimeError("scenario failed")

    assert module._policy_pause is original_pause
    assert clock.journal() == (Advancement(0.25, "stage"),)


def test_already_set_event_returns_true_without_charging_a_simulated_timeout() -> None:
    event, clock = threading.Event(), ManualClock(origin=100.0)
    event.set()

    with model_event_wait(event, clock, label="phase") as wait:
        assert wait.wait(0.5) is True
        assert wait.wait(0.5) is True
        assert wait.charged == ()
        assert clock.journal() == () and clock.elapsed() == 0.0
        assert clock.monotonic() == 100.0

    assert "wait" not in vars(event)


def test_modelled_unsignalled_timeout_returns_false_and_charges_its_interval() -> None:
    event, clock = threading.Event(), ManualClock(origin=100.0)

    with model_event_wait(event, clock, label="supervisor-expiry") as wait:
        assert wait.wait(0.03) is False
        assert wait.charged == (0.03,)
        assert clock.journal() == (Advancement(0.03, "supervisor-expiry"),)
        assert clock.elapsed() == 0.03 and clock.monotonic() == 100.03

        assert wait.wait(0.02) is False
        assert wait.charged == (0.03, 0.02)
        assert clock.elapsed() == 0.05
        assert not event.is_set()


def test_modelled_timeout_never_blocks_and_charges_exactly_its_interval() -> None:
    event, clock = threading.Event(), ManualClock(origin=100.0)
    results: list[bool] = []
    returned = threading.Event()

    with model_event_wait(event, clock, label="supervisor-expiry") as wait:

        def attempt() -> None:
            results.append(wait.wait(30.0))
            returned.set()

        worker = threading.Thread(target=attempt, name="p3-modelled-timeout")
        worker.start()
        try:
            assert await_event(returned, 2.0, name="modelled wait returned")
        finally:
            worker.join(5)
            assert not worker.is_alive(), "test worker did not settle"

    assert results == [False]
    assert wait.charged == (30.0,)
    assert clock.journal() == (Advancement(30.0, "supervisor-expiry"),)
    assert not event.is_set()


def test_modelled_wait_reports_the_real_settled_state_after_charging() -> None:
    event, clock = _SettlingEvent(), ManualClock(origin=100.0)

    with model_event_wait(event, clock, label="poll") as wait:
        assert wait.wait(0.02) is True

    assert wait.charged == (0.02,)
    assert clock.journal() == (Advancement(0.02, "poll"),)
    assert clock.elapsed() == 0.02


def test_modelled_wait_rejects_an_unbounded_wait_explicitly() -> None:
    event, clock = threading.Event(), ManualClock(origin=100.0)

    with model_event_wait(event, clock, label="unbounded") as wait:
        for requested in (None, math.inf, -math.inf, math.nan, -0.5):
            with pytest.raises(UnsupportedTimeout) as raised:
                wait.wait(requested)
            message = str(raised.value)
            assert "unbounded" in message and "await_event" in message
        assert wait.charged == ()
        assert clock.journal() == () and clock.elapsed() == 0.0


@pytest.mark.parametrize("exit_kind", ["normal", "assertion", "interruption"])
def test_modelled_wait_is_restored_on_every_exit_path(exit_kind: str) -> None:
    event, clock = threading.Event(), ManualClock(origin=100.0)

    def run() -> None:
        with model_event_wait(event, clock, label="poll") as wait:
            assert wait.wait(0.01) is False
            if exit_kind == "assertion":
                assert wait.wait(0.01) is True, "injected scenario failure"
            if exit_kind == "interruption":
                raise KeyboardInterrupt("injected scenario interruption")

    if exit_kind == "normal":
        run()
    else:
        with pytest.raises(
            (AssertionError, KeyboardInterrupt), match="injected scenario"
        ):
            run()
    assert "wait" not in vars(event)
    assert event.wait.__func__ is threading.Event.wait
    assert event.wait.__self__ is event
    event.set()
    assert event.wait(0) is True


def test_join_budget_arms_one_deadline_and_lets_charges_consume_it() -> None:
    clock = ManualClock(origin=100.0)

    with join_budget(clock, total=0.0625, label="join") as budget:
        assert budget.deadline == 100.0625
        assert budget.remaining() == 0.0625
        assert budget.remaining() == 0.0625
        assert clock.journal() == () and clock.elapsed() == 0.0

        budget.charge_poll(0.015625)
        assert budget.remaining() == 0.046875
        assert budget.charge_poll(0.015625) is True
        assert budget.charge_poll(0.03125) is False
        assert budget.remaining() == 0.0
        assert budget.remaining() == 0.0
        assert clock.elapsed() == 0.0625
        assert clock.journal() == (
            Advancement(0.015625, "join poll"),
            Advancement(0.015625, "join poll"),
            Advancement(0.03125, "join poll"),
        )


def test_join_budget_refuses_a_charge_beyond_the_remaining_budget() -> None:
    clock = ManualClock(origin=100.0)

    with join_budget(clock, total=0.0625, label="join") as budget:
        assert budget.remaining() == 0.0625
        with pytest.raises(ValueError, match="join") as raised:
            budget.charge_poll(0.125)
        assert "0.0625" in str(raised.value)
        assert budget.remaining() == 0.0625
        assert clock.journal() == () and clock.elapsed() == 0.0


def test_partial_interrupted_join_charges_once_and_preserves_the_error_object() -> None:
    clock = ManualClock(origin=100.0)
    failure = OSError("join interrupted while live")

    with join_budget(clock, total=0.0625, label="join") as budget:
        assert budget.remaining() == 0.0625
        with pytest.raises(OSError) as raised:
            budget.interrupt_after(0.03125, failure)
        assert raised.value is failure
        assert clock.journal() == (Advancement(0.03125, "join interrupted"),)
        assert clock.elapsed() == 0.03125
        assert budget.remaining() == 0.03125

        budget.interrupt_after(0.03125)
        assert clock.journal() == (Advancement(0.03125, "join interrupted"),)
        assert clock.elapsed() == 0.03125
        assert budget.remaining() == 0.03125


def test_interrupted_join_re_raises_the_original_error_on_observation() -> None:
    clock = ManualClock(origin=100.0)
    failure = KeyboardInterrupt("join interrupted while live")

    with join_budget(clock, total=0.0625, label="join") as budget:
        with pytest.raises(KeyboardInterrupt) as first:
            budget.interrupt(failure)
        assert first.value is failure

        with pytest.raises(KeyboardInterrupt) as repeated:
            budget.interrupt(failure)
        assert repeated.value is failure

        assert clock.journal() == (Advancement(0.0625, "join interrupted"),)
        assert clock.elapsed() == 0.0625
        assert budget.remaining() == 0.0
        assert budget.remaining() == 0.0


def test_join_budget_refuses_a_poll_beyond_what_a_prior_interruption_left() -> None:
    """One armed deadline, not a poll-only ledger: interruption counts too."""
    clock = ManualClock(origin=100.0)

    with join_budget(clock, total=0.0625, label="join") as budget:
        budget.charge_poll(0.015625)
        budget.interrupt_after(0.03125)
        assert budget.remaining() == 0.015625
        journal, monotonic = clock.journal(), clock.monotonic()

        with pytest.raises(ValueError, match="join poll cannot charge") as raised:
            budget.charge_poll(0.03125)
        assert "only 0.015625" in str(raised.value)
        assert clock.journal() == journal and clock.monotonic() == monotonic
        assert budget.deadline == 100.0625 and budget.remaining() == 0.015625
        assert clock.elapsed() == 0.046875

        assert budget.charge_poll(0.015625) is False  # the remainder still fits
        assert clock.elapsed() == 0.0625 and budget.remaining() == 0.0

        with pytest.raises(ValueError, match="join poll cannot charge") as raised:
            budget.charge_poll(0.015625)
        assert "only 0.0" in str(raised.value)
        assert clock.journal() == (
            Advancement(0.015625, "join poll"),
            Advancement(0.03125, "join interrupted"),
            Advancement(0.015625, "join poll"),
        )
        assert clock.elapsed() == 0.0625 and clock.monotonic() == budget.deadline


@pytest.mark.parametrize("another_advance", (0.03125, 0.015625))
def test_join_budget_charges_respect_advancement_by_another_scenario_boundary(
    another_advance: float,
) -> None:
    """Time another boundary charged is spent from the same single allowance."""
    clock = ManualClock(origin=100.0)

    with join_budget(clock, total=0.0625, label="join") as budget:
        clock.advance(another_advance, label="stage-pause")
        assert budget.deadline == 100.0625  # observing never re-arms the deadline
        assert budget.remaining() == 0.0625 - another_advance

        with pytest.raises(ValueError, match="join poll cannot charge") as raised:
            budget.charge_poll(0.0625)
        assert f"only {0.0625 - another_advance!r}" in str(raised.value)
        assert clock.journal() == (Advancement(another_advance, "stage-pause"),)
        assert clock.elapsed() == another_advance

        with pytest.raises(ValueError, match="join interrupted wait cannot charge"):
            budget.interrupt_after(0.0625, OSError("must not be raised"))
        assert clock.journal() == (Advancement(another_advance, "stage-pause"),)
        assert clock.elapsed() == another_advance
        assert clock.monotonic() == 100.0 + another_advance

        failure = OSError("join interrupted inside the remaining allowance")
        with pytest.raises(OSError) as interrupted:
            budget.interrupt_after(0.0625 - another_advance, failure)
        assert interrupted.value is failure  # a valid charge still raises as asked
        assert clock.journal() == (
            Advancement(another_advance, "stage-pause"),
            Advancement(0.0625 - another_advance, "join interrupted"),
        )
        assert clock.elapsed() == 0.0625 and budget.remaining() == 0.0


def test_join_budget_accepts_a_poll_of_exactly_the_remaining_allowance() -> None:
    """Exact exhaustion is a legal final charge; one ulp more is refused."""
    clock = ManualClock(origin=100.0)

    with join_budget(clock, total=0.0625, label="join") as budget:
        assert budget.charge_poll(0.015625) is True
        budget.interrupt_after(0.03125)
        assert budget.remaining() == 0.015625

        assert budget.charge_poll(0.015625) is False
        assert budget.remaining() == 0.0 and clock.monotonic() == budget.deadline
        assert clock.journal() == (
            Advancement(0.015625, "join poll"),
            Advancement(0.03125, "join interrupted"),
            Advancement(0.015625, "join poll"),
        )
        assert clock.elapsed() == sum(r.seconds for r in clock.journal()) == 0.0625

        next_ulp = math.nextafter(0.015625, math.inf)
        with pytest.raises(ValueError, match="join poll cannot charge") as raised:
            budget.charge_poll(next_ulp)
        assert "only 0.0" in str(raised.value)
        assert clock.journal() == (
            Advancement(0.015625, "join poll"),
            Advancement(0.03125, "join interrupted"),
            Advancement(0.015625, "join poll"),
        )
        assert clock.elapsed() == 0.0625 and clock.monotonic() == budget.deadline


def test_join_budget_rejects_invalid_intervals_without_charging() -> None:
    for invalid in (0.0, -0.0625, math.nan, math.inf, -math.inf, "0.0625", None):
        clock = ManualClock(origin=100.0)
        with pytest.raises((ValueError, TypeError)) as raised:
            with join_budget(clock, total=invalid, label="join"):
                pytest.fail("an invalid join allowance must not install")
        assert "join allowance" in str(raised.value)
        assert clock.journal() == () and clock.elapsed() == 0.0

    clock = ManualClock(origin=100.0)
    with join_budget(clock, total=0.0625, label="join") as budget:
        for invalid in (-0.015625, math.nan, math.inf, "0.015625", None):
            with pytest.raises((ValueError, TypeError)) as raised:
                budget.charge_poll(invalid)
            assert "poll" in str(raised.value)
        assert clock.journal() == () and clock.elapsed() == 0.0
        assert budget.remaining() == 0.0625


@pytest.mark.parametrize("exit_kind", ["normal", "assertion", "interruption"])
def test_join_budget_charges_nothing_by_itself_on_every_exit_path(
    exit_kind: str,
) -> None:
    clock = ManualClock(origin=100.0)

    def run() -> None:
        with join_budget(clock, total=0.0625, label="join") as budget:
            assert budget.remaining() == 0.0625
            if exit_kind == "assertion":
                assert budget.remaining() == 0.0, "injected scenario failure"
            if exit_kind == "interruption":
                raise KeyboardInterrupt("injected scenario interruption")

    if exit_kind == "normal":
        run()
    else:
        with pytest.raises(
            (AssertionError, KeyboardInterrupt), match="injected scenario"
        ):
            run()
    assert clock.journal() == () and clock.elapsed() == 0.0


def test_owner_waits_are_installed_before_the_worker_uses_the_wait() -> None:
    clock, owner = ManualClock(origin=100.0), _SupervisedOwner()

    with owner_waits(
        owner, clock, modelled=("_request", "supervisor-expiry"), settle=owner.settle
    ) as attached:
        assert attached.attributes == ("_request",)
        assert "wait" in vars(owner._request)
        owner._start_supervisor()
        assert await_event(owner._completion, 5.0, name="supervisor settled")
        assert owner.uses == [("request", False)] * 3
        assert clock.journal() == (Advancement(0.02, "supervisor-expiry"),) * 3
        assert owner.settle_saw_adapter is None  # settle runs at context exit

    assert owner.settle_saw_adapter is True  # the wait was still installed there
    assert "wait" not in vars(owner._request)
    assert owner._request.wait.__func__ is threading.Event.wait
    assert "wait" not in vars(owner._other)
    assert owner.worker is not None and not owner.worker.is_alive()


def test_startup_hook_installs_waits_on_participating_owners_only() -> None:
    clock = ManualClock(origin=100.0)
    original_hook = _SupervisedOwner._start_supervisor
    participant, bystander = _SupervisedOwner(), _SupervisedOwner()

    with attached_waits(
        _SupervisedOwner,
        clock,
        modelled=("_request", "supervisor-expiry"),
        watchdogs=("_completion", 5.0),
    ) as attached:
        assert _SupervisedOwner._start_supervisor is not original_hook
        participant._start_supervisor()
        assert attached.attributes == ("_request", "_completion")
        assert "wait" in vars(participant._request)
        assert "wait" in vars(participant._completion)
        assert "wait" not in vars(bystander._request)
        assert "wait" not in vars(bystander._completion)
        assert "wait" not in vars(bystander._other)

        assert await_event(participant._completion, 5.0, name="supervisor settled")
        assert participant.uses == [("request", False)] * 3
        assert clock.journal() == (Advancement(0.02, "supervisor-expiry"),) * 3
        # A watchdog-installed observation stays real: it observes actual completion.
        assert participant._completion.wait(0.01) is True

    assert _SupervisedOwner._start_supervisor is original_hook
    assert "wait" not in vars(participant._request)
    assert "wait" not in vars(participant._completion)
    assert participant.worker is not None and not participant.worker.is_alive()


def test_attachment_restores_after_exceptional_exit_once_workers_settle() -> None:
    clock, owner = ManualClock(origin=100.0), _SupervisedOwner()

    with pytest.raises(RuntimeError, match="scenario failed"):
        with owner_waits(
            owner,
            clock,
            modelled=("_request", "supervisor-expiry"),
            settle=owner.settle,
        ):
            owner._start_supervisor()
            assert await_event(owner._completion, 5.0, name="supervisor settled")
            raise RuntimeError("scenario failed")

    assert owner.settle_saw_adapter is True
    assert "wait" not in vars(owner._request)
    assert owner.worker is not None and not owner.worker.is_alive()
    assert clock.journal() == (Advancement(0.02, "supervisor-expiry"),) * 3


def test_attachment_settle_failure_retains_scenario_waits_until_recovery() -> None:
    """A failing settlement step reports its cause and keeps the scenario armed."""
    clock, owner = ManualClock(origin=100.0), _SupervisedOwner()
    settlement = OSError("worker did not settle")
    outstanding = [settlement]

    def flaky_settle() -> None:
        """Fail once, so the recovery path is the only way the wait is released."""
        if outstanding:
            raise outstanding.pop()
        # This scenario started no worker, so settlement is already satisfied.

    attachment = None
    with pytest.raises(SettlementIncomplete) as raised:
        with owner_waits(
            owner,
            clock,
            modelled=("_request", "supervisor-expiry"),
            settle=flaky_settle,
        ) as attached:
            attachment = attached
            assert "wait" in vars(owner._request)

    assert raised.value.__cause__ is settlement  # the real cause, never a copy
    assert "settle_and_restore" in str(raised.value)
    assert attachment is not None
    assert attachment.settled is False
    assert attachment.settlement_failure is settlement
    assert "wait" in vars(owner._request)  # nothing restored under a live participant

    attachment.settle_and_restore()
    assert "wait" not in vars(owner._request)
    assert owner._request.wait.__func__ is threading.Event.wait
    assert attachment.settled is True and attachment.settlement_failure is None
    assert clock.journal() == ()


def test_attachment_refuses_a_double_installed_attribute_and_missing_hooks() -> None:
    clock, owner = ManualClock(origin=100.0), _SupervisedOwner()
    original_hook = _SupervisedOwner._start_supervisor

    with pytest.raises(ValueError, match="_request"):
        with owner_waits(
            owner, clock, modelled=("_request", "first"), watchdogs=(("_request", 5.0),)
        ):
            pytest.fail("one attribute cannot receive two wait adapters")
    assert "wait" not in vars(owner._request)

    with pytest.raises(AttributeError, match="no_such_hook"):
        with attached_waits(_SupervisedOwner, clock, startup="no_such_hook"):
            pytest.fail("a missing startup hook must not install anything")
    assert _SupervisedOwner._start_supervisor is original_hook

    with pytest.raises(AttributeError, match="no_such_event"):
        with owner_waits(owner, clock, modelled=("no_such_event", "poll")):
            pytest.fail("a missing owner event must not install anything")
    assert "wait" not in vars(owner._request)
    assert "wait" not in vars(owner._completion)


@pytest.mark.parametrize("scenario_failure", (False, True))
def test_failed_settlement_keeps_scenario_waits_until_the_worker_settles(
    scenario_failure: bool,
) -> None:
    """A live participant must never be handed back its real wait or real time."""
    clock = ManualClock(origin=100.0)
    module, real_time = (
        _child_module(f"jigbox_p3_settlement_retention_{scenario_failure}"),
        time,
    )
    owner = _HeldWorkerOwner(clock, module)
    owner.settle_failures = 2  # the context exit and the first recovery attempt fail
    attachment = None

    with pytest.raises(
        SettlementIncomplete if not scenario_failure else AssertionError
    ) as raised:
        with (
            module_clock(module, clock),
            owner_waits(
                owner,
                clock,
                modelled=("_request", "supervisor-expiry"),
                settle=owner.settle,
            ) as attached,
        ):
            attachment = attached
            owner.start_supervision()
            assert owner.entered.wait(5.0), "test worker never reached the barrier"
            if scenario_failure:
                raise AssertionError("injected scenario failure")

    assert attachment is not None
    notes = [str(note) for note in getattr(raised.value, "__notes__", [])]
    assert any("injected settlement failure" in note for note in notes) or (
        "injected settlement failure" in str(raised.value)
    )
    if scenario_failure:
        assert type(raised.value) is AssertionError  # the scenario error stays first
        assert "injected scenario failure" in str(raised.value)
        assert any("settle_and_restore" in note for note in notes)
    else:
        assert type(raised.value) is SettlementIncomplete
        assert isinstance(raised.value.__cause__, AssertionError)
        assert "settle_and_restore" in str(raised.value)

    assert owner.worker_is_live, "a failed settlement step must not release the worker"
    assert "wait" in vars(owner._request)
    assert module.time is not real_time
    assert module.time.monotonic() == clock.monotonic()
    assert attachment.settled is False
    assert isinstance(attachment.settlement_failure, AssertionError)

    with pytest.raises(SettlementIncomplete) as refused:
        attachment.settle_and_restore()  # the participants are still live
    assert isinstance(refused.value.__cause__, AssertionError)
    assert owner.worker_is_live and "wait" in vars(owner._request)
    assert module.time is not real_time

    try:
        owner.release_barrier_and_join()
    finally:
        attachment.settle_and_restore()

    assert attachment.settled is True and attachment.settlement_failure is None
    assert "wait" not in vars(owner._request)
    assert owner._request.wait.__func__ is threading.Event.wait
    assert module.time is real_time
    assert owner.observed and all(
        patched == "_ModuleTime" and installed
        for _, patched, installed in owner.observed
    )
    assert clock.journal() == (
        Advancement(0.01, "supervisor-expiry"),
        Advancement(0.01, "supervisor-expiry"),
        Advancement(0.015625, "worker-timeline"),
    )
    assert owner.settle_passes == 3


def test_module_clock_refuses_to_leave_a_timeline_with_unsettled_participants() -> None:
    """Retaining only the event adapters is not enough: the clock stays too."""
    clock = ManualClock(origin=100.0)
    module, real_time = _child_module("jigbox_p3_timeline_retention"), time
    owner = _HeldWorkerOwner(clock, module)
    owner.settle_failures = 1
    attachment = None

    with pytest.raises(SettlementIncomplete) as raised:
        with owner_waits(
            owner,
            clock,
            modelled=("_request", "supervisor-expiry"),
            settle=owner.settle,
        ) as attached:
            attachment = attached
            with module_clock(module, clock):
                owner.start_supervision()
                assert owner.entered.wait(5.0), "test worker never reached the barrier"

    assert "cannot leave the timeline" in str(raised.value)
    notes = [str(note) for note in getattr(raised.value, "__notes__", [])]
    assert any("injected settlement failure" in note for note in notes)
    assert module.time is not real_time
    assert "wait" in vars(owner._request) and owner.worker_is_live
    assert attachment is not None and attachment.settled is False

    try:
        owner.release_barrier_and_join()
    finally:
        attachment.settle_and_restore()

    assert module.time is real_time and "wait" not in vars(owner._request)
    assert attachment.settled is True and clock.journal() != ()


def test_nested_module_clock_frames_recover_the_original_reference_last() -> None:
    """Two retained frames of one timeline must end at the outer original.

    Each retained frame remembers what it found on entry, so the inner frame
    remembers the outer frame's patched reference.  Recovery therefore has to
    replay the frames in the order they unwound: inner first, outer last, so the
    outer frame puts the module's real-time reference back and no wrapper of an
    already exited frame survives.
    """
    clock = ManualClock(origin=100.0)
    module, original_time = _child_module("jigbox_p3_nested_retention"), time
    owner = _HeldWorkerOwner(clock, module)
    owner.settle_failures = 1
    attachment = None

    with pytest.raises(SettlementIncomplete) as raised:
        with owner_waits(
            owner,
            clock,
            modelled=("_request", "supervisor-expiry"),
            settle=owner.settle,
        ) as attached:
            attachment = attached
            with module_clock(module, clock), module_clock(module, clock):
                assert module.time is not original_time
                assert module.time.monotonic() == 100.0
                owner.start_supervision()
                assert owner.entered.wait(5.0), "test worker never reached the barrier"

    notes = [str(note) for note in getattr(raised.value, "__notes__", [])]
    assert any("keeps its logical time reference" in note for note in notes)
    assert any("injected settlement failure" in note for note in notes)
    assert type(module.time).__name__ == "_ModuleTime", "both frames must stay patched"
    assert module.time.monotonic() == clock.monotonic()
    assert "wait" in vars(owner._request) and owner.worker_is_live
    assert attachment is not None and attachment.settled is False

    try:
        owner.release_barrier_and_join()
    finally:
        attachment.settle_and_restore()
        attachment.settle_and_restore()  # repeated recovery writes nothing again

    assert module.time is original_time
    settled_before, settled_inside, settled_after = (
        time.monotonic(),
        module.time.monotonic(),
        time.monotonic(),
    )
    assert settled_before <= settled_inside <= settled_after  # the real clock is back
    assert "wait" not in vars(owner._request) and attachment.settled is True

    later = ManualClock(origin=200.0)
    with module_clock(module, later):
        assert module.time is not original_time
        assert module.time.monotonic() == 200.0
    assert module.time is original_time


def test_module_clock_refuses_reentry_while_a_retained_context_awaits_recovery() -> (
    None
):
    """A retained module stays closed to re-entry until recovery completes.

    Re-entering it, with the same clock or another one, would hide a patched
    reference that a live participant may still be reading, so the guard refuses
    before touching any state.  Retention constrains that module's entry only:
    another module of the same clock can still be entered, and it too stays
    patched on exit while the clock has unsettled participants.
    """
    clock = ManualClock(origin=100.0)
    module, original_time = _child_module("jigbox_p3_reentry_guard"), time
    neighbour, neighbour_original = _child_module("jigbox_p3_reentry_neighbour"), time
    owner = _HeldWorkerOwner(clock, module)
    owner.settle_failures = 1
    attachment = None

    with pytest.raises(SettlementIncomplete) as raised:
        with owner_waits(
            owner,
            clock,
            modelled=("_request", "supervisor-expiry"),
            settle=owner.settle,
        ) as attached:
            attachment = attached
            with module_clock(module, clock):
                owner.start_supervision()
                assert owner.entered.wait(5.0), "test worker never reached the barrier"

    assert "cannot leave the timeline" in str(raised.value)
    retained_reference = module.time
    assert type(retained_reference).__name__ == "_ModuleTime"
    assert module.time is not original_time
    assert "wait" in vars(owner._request) and owner.worker_is_live
    assert attachment is not None and attachment.settled is False
    failure = attachment.settlement_failure

    with pytest.raises(ClockDomainError, match="settle_and_restore") as refused:
        with module_clock(module, clock):  # same clock, same timeline
            raise AssertionError("a retained module must not be entered again")
    assert "retained logical time context" in str(refused.value)

    with pytest.raises(ClockDomainError, match="settle_and_restore"):
        with module_clock(module, ManualClock(origin=300.0)):  # another clock
            raise AssertionError("a retained module must not be entered again")

    assert module.time is retained_reference  # the refusals changed nothing
    assert module.time.monotonic() == clock.monotonic()
    assert attachment.settled is False and attachment.settlement_failure is failure

    with pytest.raises(SettlementIncomplete) as neighbour_left:
        # the guard is per module, so a different module of the same clock is still
        # enterable; it too stays patched on exit while participants are unsettled
        with module_clock(neighbour, clock):
            assert neighbour.time is not neighbour_original
            assert neighbour.time.monotonic() == clock.monotonic()
    assert "cannot leave the timeline" in str(neighbour_left.value)
    assert type(neighbour.time).__name__ == "_ModuleTime"  # it stays patched too
    assert module.time is retained_reference
    assert attachment.settled is False and attachment.settlement_failure is failure

    try:
        owner.release_barrier_and_join()
    finally:
        attachment.settle_and_restore()

    assert module.time is original_time and "wait" not in vars(owner._request)
    assert neighbour.time is neighbour_original
    later = ManualClock(origin=200.0)
    with module_clock(module, later):
        assert module.time.monotonic() == 200.0
    assert module.time is original_time


def test_attached_waits_keeps_the_startup_hook_until_the_worker_settles() -> None:
    """The hook that installs scenario waits stays armed with its participants."""
    clock = ManualClock(origin=100.0)
    module = _child_module("jigbox_p3_hook_retention")
    owner = _HeldWorkerOwner(clock, module)
    owner.settle_failures = 1
    original_hook = _HeldWorkerOwner.start_supervision
    attachment = None

    with pytest.raises(SettlementIncomplete):
        with attached_waits(
            _HeldWorkerOwner,
            clock,
            startup="start_supervision",
            modelled=("_request", "supervisor-expiry"),
            settle=owner.settle,
        ) as attached:
            attachment = attached
            owner.start_supervision()
            assert owner.entered.wait(5.0), "test worker never reached the barrier"

    assert attachment is not None
    assert _HeldWorkerOwner.start_supervision is not original_hook
    assert "wait" in vars(owner._request) and owner.worker_is_live

    try:
        owner.release_barrier_and_join()
    finally:
        attachment.settle_and_restore()

    assert _HeldWorkerOwner.start_supervision is original_hook
    assert "wait" not in vars(owner._request)
    assert attachment.settled is True


def test_real_watchdog_requires_actual_completion_before_reporting_success() -> None:
    clock = ManualClock(origin=100.0)
    module = _child_module("jigbox_p3_watchdog_success")
    done, progress = threading.Event(), []

    with module_clock(module, clock):

        def worker() -> None:
            progress.append(("working", module.time.monotonic()))
            done.set()
            progress.append(("settled", module.time.monotonic()))

        thread = threading.Thread(target=worker, name="p3-watchdog-worker")
        thread.start()
        try:
            assert await_event(done, 5.0, name="worker completion")
        finally:
            thread.join(5)
            assert not thread.is_alive(), "test worker did not settle"

    assert progress == [("working", 100.0), ("settled", 100.0)]
    assert clock.journal() == () and clock.elapsed() == 0.0


def test_real_watchdog_expiry_reports_failure_without_fabricating_completion() -> None:
    clock = ManualClock(origin=100.0)
    module = _child_module("jigbox_p3_watchdog_expiry")
    never = threading.Event()

    with module_clock(module, clock):
        with pytest.raises(WatchdogTimeout) as raised:
            await_event(never, 0.01, name="never-set completion")
        message = str(raised.value)
        assert "never-set completion" in message and "0.01" in message
        assert not never.is_set()  # expiry manufactures no completion
        assert never.wait(0) is False
        assert module.time.monotonic() == 100.0
        assert clock.journal() == () and clock.elapsed() == 0.0


def test_real_watchdog_waiting_advances_no_logical_time() -> None:
    clock = ManualClock(origin=100.0)
    module = _child_module("jigbox_p3_watchdog_time")
    ready, settled, missing = threading.Event(), threading.Event(), threading.Event()

    def release() -> None:
        ready.set()
        settled.set()

    worker = threading.Thread(target=release, name="p3-watchdog-release")
    with module_clock(module, clock):
        worker.start()
        try:
            assert await_event(ready, 5.0, name="worker readiness")
            assert await_event(settled, 5.0, name="worker settlement")
            with pytest.raises(WatchdogTimeout):
                await_event(missing, 0.01, name="absent completion")
        finally:
            worker.join(5)
            assert not worker.is_alive(), "test worker did not settle"
        assert module.time.monotonic() == 100.0
        assert clock.journal() == () and clock.elapsed() == 0.0


def test_installed_real_watchdog_uses_its_ceiling_not_the_callers_budget() -> None:
    clock = ManualClock(origin=100.0)
    module = _child_module("jigbox_p3_watchdog_installed")
    event = threading.Event()

    with module_clock(module, clock):
        with real_watchdog(event, 0.05, name="phase settlement") as installed:
            assert "wait" in vars(event)
            assert event.wait(30.0) is False  # ceiling expiry, no fabricated completion
            published = threading.Event()

            def finish() -> None:
                event.set()
                published.set()

            worker = threading.Thread(target=finish, name="p3-watchdog-completion")
            worker.start()
            try:
                assert await_event(published, 5.0, name="completion published")
            finally:
                worker.join(5)
                assert not worker.is_alive(), "test worker did not settle"

            assert event.wait(30.0) is True
            assert installed.calls == (30.0, 30.0)
            assert clock.journal() == () and clock.elapsed() == 0.0
        assert "wait" not in vars(event)

    assert event.wait.__func__ is threading.Event.wait
    assert event.wait.__self__ is event


def test_await_event_bypasses_an_installed_modelled_wait() -> None:
    """A modelled wait must never answer a real coordination check."""
    clock, event = ManualClock(origin=100.0), _SubclassedEvent()

    def release() -> None:
        time.sleep(0.05)  # real coordination delay, never policy time
        event.set()

    with model_event_wait(event, clock, label="supervisor-expiry") as modelled:
        worker = threading.Thread(target=release, name="p3-bypass-completion")
        worker.start()
        try:
            waited = _real_seconds(
                lambda: await_event(event, 5.0, name="real completion")
            )
            assert await_event(event, 5.0, name="completion already settled")
        finally:
            worker.join(5)
            assert not worker.is_alive(), "test worker did not settle"
        assert 0.02 <= waited < 5.0, "the modelled wait answered instead of waiting"
        assert modelled.charged == ()
        assert clock.journal() == () and clock.elapsed() == 0.0
        assert clock.monotonic() == 100.0
    assert event.is_set()


def test_await_event_expiry_under_a_modelled_wait_charges_nothing() -> None:
    """A real expiry keeps raising WatchdogTimeout and never borrows the modelled charge."""
    clock, event = ManualClock(origin=100.0), _SubclassedEvent()

    with model_event_wait(event, clock, label="supervisor-expiry") as modelled:
        waited, message = _expired_watchdog(event, 0.05, "absent completion")
        assert 0.02 <= waited < 5.0, "the modelled wait answered instead of waiting"
        assert "absent completion" in message and "0.05" in message
        assert not event.is_set()  # expiry manufactures no completion
        assert modelled.charged == ()
        assert clock.journal() == () and clock.elapsed() == 0.0
        assert clock.monotonic() == 100.0


def test_await_event_uses_its_own_ceiling_under_an_installed_real_watchdog() -> None:
    """The installed adapter's ceiling never governs the test's own watchdog."""
    clock, event = ManualClock(origin=100.0), _SubclassedEvent()

    with real_watchdog(event, 30.0, name="installed settlement") as installed:
        assert "wait" in vars(event)
        waited, message = _expired_watchdog(event, 0.05, "test ceiling")
        assert 0.02 <= waited < 5.0, "the installed 30.0-second ceiling was used"
        assert installed.calls == (), "await_event delegated to the installed adapter"
        assert "test ceiling" in message and "0.05" in message
        assert clock.journal() == () and clock.elapsed() == 0.0
        assert clock.monotonic() == 100.0
    assert "wait" not in vars(event)

    done, other = _SubclassedEvent(), threading.Event()

    def release() -> None:
        time.sleep(0.05)
        done.set()

    with real_watchdog(done, 30.0, name="installed settlement") as installed_long:
        worker = threading.Thread(target=release, name="p3-watchdog-bypass")
        worker.start()
        try:
            assert await_event(done, 5.0, name="real settlement")
            assert other.wait(0) is False  # an unselected event stays real
        finally:
            worker.join(5)
            assert not worker.is_alive(), "test worker did not settle"
        assert installed_long.calls == (), (
            "await_event delegated to the installed adapter"
        )
        assert clock.journal() == () and clock.elapsed() == 0.0
    assert "wait" not in vars(done) and "wait" not in vars(other)


def test_await_event_ignores_a_wait_override_that_is_not_bound_to_the_event() -> None:
    """An override is bypassed whatever it is bound to, so none can fabricate completion."""
    clock = ManualClock(origin=100.0)
    event, fabricator = _SubclassedEvent(), _FabricatingWait()

    event.wait = fabricator  # exactly what the adapter installation primitive does
    try:
        waited, message = _expired_watchdog(event, 0.05, "unbound override")
        assert 0.02 <= waited < 5.0, "the override answered instead of a real wait"
        assert fabricator.calls == []
        assert "unbound override" in message and "0.05" in message
        assert clock.journal() == () and clock.elapsed() == 0.0
    finally:
        del event.wait
    assert event.wait.__func__ is threading.Event.wait
    assert event.wait.__self__ is event


def test_await_event_refuses_an_object_with_no_class_level_real_wait() -> None:
    """Only an object whose class provides the real wait is a supported target."""
    clock = ManualClock(origin=100.0)
    instance_only, settling = _InstanceWaitOnly(), _SettlingEvent()

    for event in (instance_only, settling):
        with pytest.raises(ValueError, match="no real wait operation") as raised:
            await_event(event, 0.05, name=f"{type(event).__name__} target")
        assert type(event).__name__ in str(raised.value)
        assert "threading.Event" in str(raised.value)
    assert instance_only.calls == []  # an instance-level wait was never consulted
    assert clock.journal() == () and clock.elapsed() == 0.0


def test_real_watchdog_refuses_an_object_with_only_an_instance_level_wait() -> None:
    """An installed adapter must never answer a real coordination wait."""
    clock = ManualClock(origin=100.0)
    event = _InstanceWaitOnly(clock)
    original_wait = vars(event)["wait"]

    with pytest.raises(ValueError, match="no real wait operation") as watchdog:
        with real_watchdog(event, 0.01, name="instance-only target"):
            pytest.fail("an instance-level wait is not a real coordination wait")
    with pytest.raises(ValueError, match="no real wait operation") as awaited:
        await_event(event, 0.01, name="instance-only target")

    assert type(watchdog.value) is type(awaited.value)  # one real-wait rule, one error
    message = str(watchdog.value)
    assert "_InstanceWaitOnly" in message and "threading.Event" in message
    assert event.calls == [] and event.charged == []
    assert vars(event)["wait"] == original_wait  # nothing was replaced
    assert clock.journal() == () and clock.elapsed() == 0.0
    assert clock.monotonic() == 100.0


def test_attached_watchdog_refuses_an_unsupported_target_before_any_replacement() -> (
    None
):
    """One bad watchdog target refuses the whole attachment, half-installed never."""
    clock = ManualClock(origin=100.0)
    owner = _MixedTargetOwner(clock)
    completion_wait = vars(owner._completion)["wait"]

    with pytest.raises(ValueError, match="no real wait operation") as raised:
        with owner_waits(
            owner,
            clock,
            modelled=("_request", "poll"),
            watchdogs=("_completion", 0.01),
        ):
            pytest.fail("an instance-level-only watchdog target must be refused")

    message = str(raised.value)
    assert "_completion" in message and "_InstanceWaitOnly" in message
    assert "wait" not in vars(
        owner._request
    )  # the modelled wait was not installed either
    assert vars(owner._completion)["wait"] == completion_wait
    assert owner._completion.calls == [] and owner._completion.charged == []
    assert clock.journal() == () and clock.elapsed() == 0.0


def test_startup_hook_attachment_refuses_an_unsupported_watchdog_target() -> None:
    """The hook path refuses an unsupported owner and restores the hook afterwards."""
    clock = ManualClock(origin=100.0)
    owner = _UnsupportedTargetOwner(clock)
    original_hook = _UnsupportedTargetOwner._start_supervisor
    completion_wait = vars(owner._completion)["wait"]

    with attached_waits(
        _UnsupportedTargetOwner,
        clock,
        modelled=("_request", "poll"),
        watchdogs=("_completion", 0.01),
    ):
        with pytest.raises(ValueError, match="no real wait operation") as raised:
            owner._start_supervisor()
        assert "_completion" in str(raised.value)
        assert "wait" not in vars(owner._request)
        assert vars(owner._completion)["wait"] == completion_wait

    assert _UnsupportedTargetOwner._start_supervisor is original_hook
    assert clock.journal() == () and clock.elapsed() == 0.0


@pytest.mark.parametrize("exit_kind", ["normal", "assertion", "interruption"])
def test_installed_real_watchdog_is_restored_on_every_exit_path(
    exit_kind: str,
) -> None:
    event = threading.Event()

    def run() -> None:
        with real_watchdog(event, 0.05, name="coordination") as installed:
            assert installed.calls == ()
            assert event.wait(0.01) is False
            if exit_kind == "assertion":
                assert event.wait(0.01) is True, "injected scenario failure"
            if exit_kind == "interruption":
                raise KeyboardInterrupt("injected scenario interruption")

    if exit_kind == "normal":
        run()
    else:
        with pytest.raises(
            (AssertionError, KeyboardInterrupt), match="injected scenario"
        ):
            run()
    assert "wait" not in vars(event)
    assert event.wait.__func__ is threading.Event.wait
    event.set()
    assert event.wait(0) is True


@pytest.mark.parametrize("exit_kind", ["normal", "assertion", "interruption"])
def test_every_installed_adapter_is_restored_on_every_exit_path(
    exit_kind: str,
) -> None:
    module = _child_module(f"jigbox_p3_restore_all_{exit_kind}")
    clock = ManualClock(origin=100.0)
    event, owner = threading.Event(), _SupervisedOwner()
    original_module_time, original_pause = module.time, module._policy_pause

    def run() -> None:
        with (
            module_clock(module, clock),
            stage_pause(module, clock, label="stage-pause"),
            model_event_wait(event, clock, label="poll"),
            real_watchdog(owner._other, 0.05, name="coordination"),
            owner_waits(owner, clock, modelled=("_request", "supervisor-expiry")),
            join_budget(clock, total=0.0625, label="join") as budget,
        ):
            assert budget.remaining() == 0.0625
            assert "wait" in vars(event)
            assert "wait" in vars(owner._request)
            assert "wait" in vars(owner._other)
            assert module._policy_pause is not original_pause
            if exit_kind == "assertion":
                assert budget.remaining() == pytest.approx(0.0), (
                    "injected scenario failure"
                )
            if exit_kind == "interruption":
                raise KeyboardInterrupt("injected scenario interruption")

    if exit_kind == "normal":
        run()
    else:
        with pytest.raises(
            (AssertionError, KeyboardInterrupt), match="injected scenario"
        ):
            run()

    assert module.time is original_module_time
    assert module._policy_pause is original_pause
    assert "wait" not in vars(event)
    assert "wait" not in vars(owner._request)
    assert "wait" not in vars(owner._other)
    assert clock.journal() == () and clock.elapsed() == 0.0


def test_callable_clock_reads_are_pure_and_only_advance_moves_time() -> None:
    clock = CallableClock(origin=250.0)
    for _ in range(50):
        assert clock() == 250.0
    assert clock.journal() == ()
    assert clock.elapsed() == 0.0
    assert clock.advance(0.25, label="stage") == 250.25
    assert clock() == 250.25
    assert clock.journal() == (Advancement(0.25, "stage"),)


def test_callable_clock_advance_to_charges_one_delta_per_deadline() -> None:
    clock = CallableClock(origin=100.0)
    assert clock.advance_to(103.0, label="scheduled-deadline") == 103.0
    # The same deadline observed again is not a second expenditure, and an
    # already-passed deadline never rewinds the timeline.
    assert clock.advance_to(103.0, label="scheduled-deadline") == 103.0
    assert clock.advance_to(102.5, label="late-observation") == 103.0
    assert clock.journal() == (Advancement(3.0, "scheduled-deadline"),)
    assert clock.elapsed() == 3.0


@pytest.mark.parametrize("target", [math.nan, math.inf, -math.inf])
def test_callable_clock_advance_to_rejects_a_non_finite_deadline(
    target: float,
) -> None:
    clock = CallableClock(origin=5.0)
    with pytest.raises(ValueError, match="absolute time") as raised:
        clock.advance_to(target, label="scheduled-deadline")
    assert "scheduled-deadline" in str(raised.value)
    assert clock() == 5.0 and clock.journal() == () and clock.elapsed() == 0.0


def test_callable_clock_injected_seam_keeps_core_validation() -> None:
    """A component that takes a monotonic callable still gets the shared core."""

    def component_reads(clock: Callable[[], float], times: int) -> list[float]:
        return [clock() for _ in range(times)]

    clock = CallableClock(origin=7.0)
    assert component_reads(clock, 400) == [7.0] * 400
    assert clock.journal() == ()
    for seconds, _expected in ((-1.0, "negative"), ("2", "non-real")):
        with pytest.raises((ValueError, TypeError)):
            clock.advance(seconds, label="defect")
    assert clock() == 7.0 and clock.journal() == ()


def test_callable_clock_elapsed_is_the_journal_sum_at_a_large_epoch() -> None:
    clock = CallableClock(origin=1.0e12)
    for _ in range(100):
        clock.advance(1e-6, label="tiny")
    assert clock.elapsed() == sum(r.seconds for r in clock.journal())
    assert len(clock.journal()) == 100


def test_callable_clock_concurrent_advances_lose_no_journal_entries() -> None:
    clock = CallableClock()
    barrier = threading.Barrier(8)

    def worker() -> None:
        barrier.wait()
        for _ in range(25):
            clock.advance(0.001, label="contended")

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert len(clock.journal()) == 200
    assert clock.elapsed() == pytest.approx(0.2, abs=1e-9)


def test_await_condition_returns_once_the_named_condition_holds() -> None:
    ready = threading.Event()

    def publish() -> None:
        time.sleep(0.01)
        ready.set()

    thread = threading.Thread(target=publish)
    thread.start()
    try:
        await_condition(ready.is_set, 5.0, name="publication barrier")
    finally:
        thread.join(5)
        assert not thread.is_alive()
    assert ready.is_set()


def test_await_condition_expiry_names_the_condition_and_fabricates_nothing() -> None:
    polls = 0

    def never() -> bool:
        nonlocal polls
        polls += 1
        return False

    with pytest.raises(WatchdogTimeout, match="worker never settles"):
        await_condition(never, 0.05, name="worker never settles")
    assert polls > 0, "the ceiling expired without ever observing the condition"


def test_await_condition_charges_no_logical_time_and_rejects_a_zero_ceiling() -> None:
    clock = CallableClock(origin=3.0)
    before = clock()
    await_condition(lambda: clock() == before, 0.5, name="pure read gate")
    assert clock() == before
    assert clock.journal() == () and clock.elapsed() == 0.0
    for ceiling in (0, -1.0, math.nan, math.inf):
        with pytest.raises(ValueError, match="zero_ceiling|readiness wait"):
            await_condition(lambda: False, ceiling, name="zero_ceiling")
