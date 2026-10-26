"""Failure-path finalization and settlement of ``SinkDispatcher`` scenarios.

The controlled-clock dispatcher scenarios release a scenario barrier so a held
sink callback can return.  A barrier release alone is not finalization: it closes
no acceptance, enqueues no stop sentinel and waits for no worker, so a scenario
that failed part-way could leave a live dispatcher thread behind.  These cases
pin the ``GuaranteedFinalization`` contract against the real dispatcher:

* a scenario assertion or interruption before ``finish()`` still finalizes and
  settles the worker, and the scenario failure stays authoritative;
* a finalization request after acceptance already closed re-observes settlement
  instead of pretending to join again;
* a cleanup step that itself fails becomes a retained secondary diagnostic; and
* the barrier is released before finalization and each release is attempted at
  most once, including when settlement has to be re-observed after recovery.

Every wait here is real: a real worker exit is real behavior, not policy time, so
these scenarios use the real thread and a finite real ceiling rather than the
controlled logical clock.
"""

from __future__ import annotations

import queue
import sys
import threading
import time
import unittest
from collections.abc import Callable
from pathlib import Path

_THIS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_THIS_DIR.parent))

from docker.npm_environment import (  # noqa: E402
    STREAM_STDOUT,
    TRUNCATION_NOTICE,
    SinkDispatcher,
    StreamChunk,
)
from docker.npm_environment.streaming import _SENTINEL  # noqa: E402
from tests.clock_support import await_event  # noqa: E402
from tests.dispatcher_finalization_support import (  # noqa: E402
    GuaranteedFinalization,
    cleanup_notes,
)

#: Real coordination ceiling for these scenarios.  A settled worker never comes
#: close to it, so breaching it is a real defect rather than a slow machine.
_CEILING = 2.0
#: Real poll spacing, matching the dispatcher's own settlement polling.
_POLL = 0.001


def _await_state(
    predicate: Callable[[], bool], name: str, ceiling: float = _CEILING
) -> None:
    """Wait for a real observable state, failing loudly instead of hanging."""
    deadline = time.monotonic() + ceiling
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(
                f"{name} did not become observable within {ceiling!r} real seconds"
            )
        threading.Event().wait(_POLL)


class _RecordingGate(threading.Event):
    """A scenario barrier that records one marker value per release.

    ``mark_with`` is set after the guard exists, so a release can record the
    guard's own step counter at the moment the barrier was released.  That is how
    a test proves the guard released the barrier *before* it requested
    finalization, rather than inferring it from a final state.
    """

    def __init__(self) -> None:
        super().__init__()
        self.release_markers: list[int] = []
        self._marker: Callable[[], int] = lambda: -1

    def mark_with(self, marker: Callable[[], int]) -> None:
        self._marker = marker

    def set(self) -> None:
        super().set()
        self.release_markers.append(self._marker())


class BlockedCallbackScenario:
    """One dispatcher whose first callback is held on an observable barrier."""

    def __init__(self, *, drain_budget: float, callback_budget: float) -> None:
        self.entered = threading.Event()
        self.released = threading.Event()
        self.delivered: list[str] = []
        self.gate = _RecordingGate()
        entered = self.entered
        released = self.released
        delivered = self.delivered
        gate = self.gate

        def sink(chunk: StreamChunk) -> None:
            entered.set()
            await_event(gate, _CEILING, name="callback barrier released")
            released.set()
            delivered.append(chunk.text)

        self.dispatcher = SinkDispatcher(
            sink,
            drain_budget=drain_budget,
            callback_budget=callback_budget,
        )

    def accept_one_blocked_callback(self) -> None:
        """Accept one chunk and wait until its callback really holds the worker."""
        if not self.dispatcher.submit(StreamChunk(STREAM_STDOUT, "first")):
            raise AssertionError("the first chunk was not accepted")
        await_event(self.entered, _CEILING, name="first callback entered")
        if self.released.is_set():
            raise AssertionError("the callback returned before its barrier was held")


class FaultyFinalizationQueue(queue.Queue):
    """A queue that refuses the finalization stop sentinel exactly once.

    Only the non-chunk write faults, so submissions, the dispatcher's own reads
    and every later finalization keep their real behavior.
    """

    def __init__(self, maxsize: int, fault: BaseException) -> None:
        super().__init__(maxsize)
        self._fault = fault
        self._faulted = False
        self.faulted_put_attempts = 0

    def put(
        self, item: object, block: bool = True, timeout: float | None = None
    ) -> None:
        if not isinstance(item, StreamChunk) and not self._faulted:
            self._faulted = True
            self.faulted_put_attempts += 1
            raise self._fault
        super().put(item, block=block, timeout=timeout)


class TestDispatcherFailurePathFinalization(unittest.TestCase):
    def test_assertion_before_finish_finalizes_and_settles_worker(self):
        scenario = BlockedCallbackScenario(drain_budget=0.5, callback_budget=0.5)
        dispatcher = scenario.dispatcher
        guard = GuaranteedFinalization(
            dispatcher,
            barriers=(scenario.gate,),
            settle_ceiling=_CEILING,
            poll_interval=_POLL,
            label="assertion-before-finish scenario",
        )
        scenario.gate.mark_with(lambda: guard.finish_calls)
        with self.assertRaises(AssertionError) as raised:
            with guard:
                scenario.accept_one_blocked_callback()
                self.assertTrue(dispatcher.submit(StreamChunk(STREAM_STDOUT, "second")))
                self.assertEqual(0, 1, "scenario failed with a callback in flight")
        self.assertIn(
            "scenario failed with a callback in flight", str(raised.exception)
        )
        # Nothing else had released the barrier when cleanup ran.
        self.assertEqual(guard.barrier_states, ((False, True),))
        self.assertEqual(scenario.gate.release_markers, [0])
        self.assertEqual(guard.release_attempts, 1)
        self.assertEqual(guard.finish_calls, 1)
        self.assertEqual(guard.cleanup_failures, ())
        self.assertTrue(guard.settled)
        self.assertGreaterEqual(guard.settlement_reads, 1)
        # Real settlement, observed through the dispatcher's own liveness seam.
        self.assertFalse(dispatcher.is_alive())
        # Acceptance really closed: a released barrier cannot do this, only the
        # finalization request can.
        self.assertFalse(dispatcher.submit(StreamChunk(STREAM_STDOUT, "third")))
        # The held callback really returned once the barrier was released, and
        # normal finalization then drained the accepted prefix too - neither is
        # something a barrier release alone could achieve.
        self.assertTrue(scenario.released.is_set())
        self.assertEqual(scenario.delivered, ["first", "second"])

    def test_interruption_before_finish_finalizes_and_settles_worker(self):
        scenario = BlockedCallbackScenario(drain_budget=0.5, callback_budget=0.5)
        dispatcher = scenario.dispatcher
        guard = GuaranteedFinalization(
            dispatcher,
            barriers=(scenario.gate,),
            settle_ceiling=_CEILING,
            poll_interval=_POLL,
            label="interrupted scenario",
        )
        scenario.gate.mark_with(lambda: guard.finish_calls)
        with self.assertRaises(KeyboardInterrupt) as raised:
            with guard:
                scenario.accept_one_blocked_callback()
                raise KeyboardInterrupt
        # An interruption is authoritative and untouched: cleanup succeeded, so
        # no note was attached and nothing was chained onto it.
        self.assertIsNone(raised.exception.__context__)
        self.assertIsNone(raised.exception.__cause__)
        self.assertEqual(cleanup_notes(raised.exception), ())
        self.assertEqual(guard.barrier_states, ((False, True),))
        self.assertEqual(scenario.gate.release_markers, [0])
        self.assertEqual(guard.cleanup_failures, ())
        self.assertTrue(guard.settled)
        self.assertFalse(dispatcher.is_alive())
        self.assertFalse(dispatcher.submit(StreamChunk(STREAM_STDOUT, "second")))
        self.assertTrue(scenario.released.is_set())
        self.assertEqual(scenario.delivered, ["first"])

    def test_finalization_after_acceptance_closed_reobserves_settlement(self):
        scenario = BlockedCallbackScenario(drain_budget=0.01, callback_budget=0.05)
        dispatcher = scenario.dispatcher
        guard = GuaranteedFinalization(
            dispatcher,
            barriers=(scenario.gate,),
            settle_ceiling=_CEILING,
            poll_interval=_POLL,
            label="already-finalized scenario",
        )
        with guard:
            scenario.accept_one_blocked_callback()
            # The scenario's own finalization: its bounded join expires while the
            # callback is still held, so it returns with a live worker.
            notice = dispatcher.finish()
            self.assertEqual(notice, TRUNCATION_NOTICE)
            self.assertTrue(dispatcher.is_alive())
            self.assertEqual(guard.finish_calls, 0)
            # A further finalization request cannot join again: acceptance is
            # closed, so it returns the retained notice and changes nothing.
            self.assertIs(guard.request_finalization(), notice)
            self.assertEqual(guard.finish_calls, 1)
            self.assertTrue(dispatcher.is_alive())
            # Settlement therefore comes from the explicit liveness observation,
            # after the barrier released the held callback.
            self.assertEqual(guard.release_barriers(), (True,))
            self.assertFalse(guard.settled)
            self.assertTrue(guard.wait_for_settlement())
            self.assertFalse(dispatcher.is_alive())
        self.assertTrue(guard.settled)
        self.assertEqual(guard.finish_calls, 1)
        self.assertEqual(guard.cleanup_failures, ())
        self.assertGreaterEqual(guard.settlement_reads, 2)
        self.assertEqual(scenario.delivered, ["first"])

    def test_cleanup_failure_keeps_scenario_failure_authoritative(self):
        fault = RuntimeError("finalization sentinel rejected")
        faulty = FaultyFinalizationQueue(64, fault)
        dispatcher = SinkDispatcher(
            lambda chunk: None,
            queue_factory=lambda capacity: faulty,
            drain_budget=0.05,
            callback_budget=0.5,
        )
        guard = GuaranteedFinalization(
            dispatcher,
            settle_ceiling=0.05,
            poll_interval=_POLL,
            label="failing-cleanup scenario",
        )
        try:
            with self.assertRaises(AssertionError) as raised:
                with guard:
                    self.assertTrue(dispatcher.submit(StreamChunk(STREAM_STDOUT, "a")))
                    _await_state(lambda: faulty.empty(), "chunk taken by the worker")
                    self.assertEqual(0, 1, "scenario failure beside a failing cleanup")
            # The scenario failure stays the raised exception...
            self.assertIn(
                "scenario failure beside a failing cleanup", str(raised.exception)
            )
            self.assertIsNone(raised.exception.__cause__)
            # ...and every cleanup failure is retained as a bounded secondary note.
            notes = cleanup_notes(raised.exception)
            self.assertEqual(len(notes), 2)
            self.assertIn("RuntimeError('finalization sentinel rejected')", notes[0])
            self.assertIn("DispatcherNotSettled", notes[1])
            self.assertIn("settled=False", notes[1])
            self.assertEqual(faulty.faulted_put_attempts, 1)
            self.assertEqual(guard.finish_calls, 1)
            self.assertEqual(guard.release_attempts, 1)
            self.assertEqual(len(guard.cleanup_failures), 2)
            self.assertFalse(guard.settled)
            self.assertTrue(guard.settlement_expired)
            self.assertTrue(dispatcher.is_alive())
        finally:
            # Acceptance is already closed, so finish() cannot supply the missing
            # sentinel. Bypass only the injected put fault for unconditional recovery.
            try:
                queue.Queue.put(faulty, _SENTINEL, timeout=_CEILING)
            finally:
                _await_state(
                    lambda: not dispatcher.is_alive(),
                    "worker settlement after recovery",
                )
        self.assertTrue(guard.wait_for_settlement())
        self.assertFalse(dispatcher.is_alive())
        self.assertEqual(guard.settlement_waits, 2)
        guard.cleanup()
        self.assertEqual(guard.finish_calls, 1)
        self.assertEqual(guard.release_attempts, 1)
        self.assertEqual(len(guard.cleanup_failures), 2)
        self.assertTrue(guard.settled)

    def test_barrier_release_precedes_finalization_and_is_at_most_once(self):
        gate = _RecordingGate()
        dispatcher = SinkDispatcher(
            lambda chunk: gate.wait(),
            drain_budget=0.5,
            callback_budget=0.5,
        )
        guard = GuaranteedFinalization(
            dispatcher,
            barriers=(gate,),
            settle_ceiling=_CEILING,
            poll_interval=_POLL,
            label="ordering scenario",
        )
        gate.mark_with(lambda: guard.finish_calls)
        self.assertTrue(dispatcher.submit(StreamChunk(STREAM_STDOUT, "a")))
        with guard:
            pass
        # The release happened while no finalization had been requested yet, so
        # a held callback could return before the queue was asked to stop.
        self.assertEqual(gate.release_markers, [0])
        self.assertEqual(guard.barrier_states, ((False, True),))
        self.assertEqual(guard.release_attempts, 1)
        self.assertEqual(guard.finish_calls, 1)
        self.assertTrue(guard.settled)
        self.assertFalse(dispatcher.is_alive())
        # A repeated cleanup re-observes settlement; it never releases twice.
        guard.cleanup()
        guard.cleanup()
        self.assertEqual(gate.release_markers, [0])
        self.assertEqual(guard.release_attempts, 1)
        self.assertEqual(guard.finish_calls, 1)
        self.assertTrue(gate.is_set())
        self.assertFalse(dispatcher.is_alive())


class TestDispatcherBarrierIsNotFinalization(unittest.TestCase):
    """A released barrier cannot finalize: that is exactly what the guard adds."""

    def test_barrier_release_alone_leaves_the_worker_and_queue_open(self):
        entered = threading.Event()
        gate = threading.Event()
        dispatcher = SinkDispatcher(
            lambda chunk: (entered.set(), gate.wait()),
            drain_budget=0.05,
            callback_budget=0.5,
        )
        try:
            self.assertTrue(dispatcher.submit(StreamChunk(STREAM_STDOUT, "a")))
            await_event(entered, _CEILING, name="first callback entered")
            # This is the event-only cleanup the migrated scenarios replaced.
            gate.set()
            self.assertTrue(gate.is_set())
            # Acceptance is still open and the worker is still live, so the
            # scenario could keep submitting: an event release finalizes nothing.
            self.assertTrue(dispatcher.is_alive())
            self.assertTrue(dispatcher.submit(StreamChunk(STREAM_STDOUT, "b")))
            self.assertEqual(dispatcher.truncation_notice(), None)
            guard = GuaranteedFinalization(
                dispatcher,
                barriers=(gate,),
                settle_ceiling=_CEILING,
                poll_interval=_POLL,
                label="barrier-only comparison",
            )
            guard.cleanup()
            self.assertEqual(guard.barrier_states, ((True, True),))
            self.assertEqual(guard.release_attempts, 1)
            self.assertEqual(guard.finish_calls, 1)
            self.assertEqual(guard.cleanup_failures, ())
            self.assertTrue(guard.settled)
            self.assertFalse(dispatcher.is_alive())
        finally:
            gate.set()
            try:
                dispatcher.finish()
            finally:
                _await_state(lambda: not dispatcher.is_alive(), "worker settlement")
