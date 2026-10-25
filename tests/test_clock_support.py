"""Contract tests for the shared controlled logical clock core.

These tests fix the Phase 2 core contract only: logical time is read without
side effects and moves *only* through explicitly validated advancement.  Wall
time, thread scheduling and read frequency must never contribute elapsed
logical time, and every accepted advancement must be provable afterwards
through the progression journal rather than through a stopwatch.
"""

from __future__ import annotations

import math
import threading
from collections import Counter

import pytest

from tests.clock_support import Advancement, ManualClock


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
