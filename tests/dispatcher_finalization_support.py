"""Failure-path dispatcher settlement support for streaming scenarios.

A scenario barrier only makes a blocked sink callback *returnable*.  It does not
close the dispatcher's acceptance, enqueue its stop sentinel, or wait for the
dispatcher worker, so a scenario that failed before normal finalization leaves a
live worker holding a queue: in the worst case that worker blocks in a callback
whose barrier nobody releases again.

:class:`GuaranteedFinalization` runs the three independent releases such a
scenario still owes, in the one order that can settle the worker, and keeps the
scenario's own failure authoritative when one of them also fails:

1. release every scenario barrier, so a held callback can return;
2. request finalization **once** through the dispatcher's own ``finish()``; and
3. verify settlement against the dispatcher's own liveness observation under a
   real, finite ceiling.

Step 3 is deliberately not delegated to a second ``finish()``.  Once acceptance
is closed the production call returns its retained notice immediately *without
joining*, so an already-finalized or already-failed scenario settles only
through the explicit liveness wait.  The wait polls the public liveness seam the
same way the dispatcher's own startup join polls its completion events; it
charges no logical time, because a real worker exit is real behavior and not
policy time.

The barrier release and the finalization request are at-most-once: a repeated
``cleanup()`` re-observes settlement but never issues a second barrier release or
a second ``finish()``.  A settlement ceiling that expires keeps reporting the
same unsettled worker; a scenario may then release what the guard could not
reach and re-observe settlement explicitly, which is recorded as an additional
observation rather than a retried release.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Sequence
from typing import Protocol


class ScenarioBarrier(Protocol):
    """One scenario synchronization object the guard releases on cleanup."""

    def is_set(self) -> bool: ...

    def set(self) -> None: ...


class FinalizableDispatcher(Protocol):
    """The public dispatcher seams this guard needs: finalize and observe."""

    def finish(self) -> str | None: ...

    def is_alive(self) -> bool: ...


class DispatcherNotSettled(RuntimeError):
    """The dispatcher worker stayed live through the guard's real ceiling."""


def _add_note(error: BaseException, note: str) -> None:
    """Attach one diagnostic note without replacing *error*."""
    notes = getattr(error, "__notes__", None)
    if notes is None:
        notes = []
        try:
            error.__notes__ = notes
        except AttributeError, TypeError:
            return
    notes.append(note)


def cleanup_notes(error: BaseException) -> tuple[str, ...]:
    """Return the cleanup notes :class:`GuaranteedFinalization` attached to *error*."""
    notes = getattr(error, "__notes__", None) or ()
    return tuple(str(note) for note in notes if str(note).startswith(_NOTE_PREFIX))


_NOTE_PREFIX = "dispatcher failure-path cleanup"


class GuaranteedFinalization:
    """Guarantee one dispatcher's finalization and settlement on every exit path.

    Use it as a ``with`` block around the scenario body:

    ``with GuaranteedFinalization(dispatcher, barriers=(gate,)) as guard:``

    Every step is attempted exactly once even when an earlier step fails, so a
    barrier release that raised cannot hide the finalization request, and a
    failing ``finish()`` cannot skip the settlement observation.  The scenario's
    own exception (assertion failure or interruption) always propagates; any
    cleanup failure is attached to it as a note and re-raised only when the
    scenario itself succeeded.
    """

    def __init__(
        self,
        dispatcher: FinalizableDispatcher,
        *,
        barriers: Sequence[ScenarioBarrier] = (),
        settle_ceiling: float = 5.0,
        poll_interval: float = 0.001,
        label: str = "scenario",
    ) -> None:
        ceiling = float(settle_ceiling)
        if not math.isfinite(ceiling) or ceiling <= 0.0:
            raise ValueError(
                f"settle_ceiling must be a finite positive real ceiling for the "
                f"{label} dispatcher guard, got {settle_ceiling!r}"
            )
        interval = float(poll_interval)
        if not math.isfinite(interval) or interval <= 0.0 or interval > ceiling:
            raise ValueError(
                f"poll_interval must be a finite real in (0, {ceiling!r}] for the "
                f"{label} dispatcher guard, got {poll_interval!r}"
            )
        self._dispatcher = dispatcher
        self._barriers = tuple(barriers)
        self._ceiling = ceiling
        self._poll_interval = interval
        self._label = label
        # A never-set event used only as a bounded real pause, so the guard
        # never sleeps through a callable it does not own.
        self._tick = threading.Event()
        self._cleaned = False
        self._failures: list[BaseException] = []
        self._release_attempted = 0
        self._finish_attempted = 0
        self._settle_waits = 0
        self._settle_reads = 0
        self._before: tuple[bool | None, ...] = ()
        self._after: tuple[bool | None, ...] = ()
        self._notice: str | None = None
        self._settled = False
        self._expired = False

    # -- observations ---------------------------------------------------

    @property
    def barriers(self) -> tuple[ScenarioBarrier, ...]:
        return self._barriers

    @property
    def barrier_states(self) -> tuple[tuple[bool | None, bool | None], ...]:
        """Barrier states around release; ``None`` means observation failed."""
        return tuple(zip(self._before, self._after, strict=True))

    @property
    def release_attempts(self) -> int:
        """How many barrier-release steps ran; at most one."""
        return self._release_attempted

    @property
    def finish_calls(self) -> int:
        """How many ``finish()`` calls this guard issued; at most one."""
        return self._finish_attempted

    @property
    def settlement_notice(self) -> str | None:
        """The notice returned by the guard's own ``finish()`` call."""
        return self._notice

    @property
    def settled(self) -> bool:
        """Whether the dispatcher worker was observed terminated."""
        return self._settled

    @property
    def settlement_expired(self) -> bool:
        """Whether the last settlement observation ran out its ceiling."""
        return self._expired

    @property
    def settlement_waits(self) -> int:
        """How many settlement observations ran (an explicit retry adds one)."""
        return self._settle_waits

    @property
    def settlement_reads(self) -> int:
        """How many liveness observations the settlement waits performed."""
        return self._settle_reads

    @property
    def cleanup_failures(self) -> tuple[BaseException, ...]:
        return tuple(self._failures)

    # -- steps ----------------------------------------------------------

    def _observe_barrier(self, event: ScenarioBarrier) -> bool | None:
        try:
            return event.is_set()
        except BaseException as error:
            self._failures.append(error)
            return None

    def release_barriers(self) -> tuple[bool | None, ...]:
        """Release every scenario barrier, once, and report their real states.

        Release runs before anything else because a held callback keeps the
        worker live no matter what the dispatcher itself is asked to do.
        """
        if self._release_attempted:
            return tuple(self._after)
        self._release_attempted += 1
        self._before = tuple(self._observe_barrier(event) for event in self._barriers)
        released: list[bool | None] = []
        for event in self._barriers:
            try:
                event.set()
            except BaseException as error:
                self._failures.append(error)
            finally:
                released.append(self._observe_barrier(event))
        self._after = tuple(released)
        return self._after

    def request_finalization(self) -> str | None:
        """Ask the dispatcher to stop accepting and drain, exactly once.

        A second call returns the recorded notice without calling ``finish()``
        again, so cleanup never issues a duplicate finalization.
        """
        if self._finish_attempted:
            return self._notice
        self._finish_attempted += 1
        try:
            self._notice = self._dispatcher.finish()
        except BaseException as error:
            self._failures.append(error)
        return self._notice

    def wait_for_settlement(self) -> bool:
        """Verify the worker actually terminated, within the real ceiling.

        This is the only settlement authority: it reads the dispatcher's public
        liveness observation, never a second ``finish()`` and never the private
        thread object.  A settled worker stays settled, so re-observation costs
        one read and cannot re-release anything.
        """
        self._settle_waits += 1
        self._expired = False
        try:
            return self._observe_settlement()
        except BaseException as error:
            # An observation or real wait can itself be interrupted. Retain that
            # failure without claiming settlement or replacing the scenario error.
            self._failures.append(error)
            return False

    def _observe_settlement(self) -> bool:
        if self._settled:
            self._settle_reads += 1
            return True
        deadline = time.monotonic() + self._ceiling
        while True:
            self._settle_reads += 1
            if not self._dispatcher.is_alive():
                self._settled = True
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0.0:
                self._expired = True
                return False
            self._tick.wait(min(remaining, self._poll_interval))

    def cleanup(self) -> tuple[BaseException, ...]:
        """Run the ordered cleanup once and return every failure it collected."""
        if self._cleaned:
            self.wait_for_settlement()
            return self.cleanup_failures
        self._cleaned = True
        self.release_barriers()
        self.request_finalization()
        self.wait_for_settlement()
        if self._expired and not self._settled:
            self._failures.append(
                DispatcherNotSettled(
                    f"the {self._label} dispatcher worker was still live after "
                    f"{self._ceiling!r} real seconds of settlement waiting over "
                    f"{self._settle_reads} liveness observations; releasing the "
                    f"scenario barrier and requesting finalization did not "
                    f"terminate its callback, so this guard did not retry either "
                    f"release"
                )
            )
        return self.cleanup_failures

    # -- context manager ------------------------------------------------

    def __enter__(self) -> "GuaranteedFinalization":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        exc_traceback: object,
    ) -> bool:
        failures = self.cleanup()
        if exc_value is None:
            if not failures:
                return False
            primary, *rest = failures
            for error in rest:
                _add_note(
                    primary,
                    f"{_NOTE_PREFIX} of the {self._label} scenario also failed "
                    f"with no scenario error in flight: {error!r}",
                )
            raise primary
        for error in failures:
            _add_note(
                exc_value,
                f"{_NOTE_PREFIX} of the {self._label} scenario: "
                f"{error!r}; barriers released={self._after!r}, "
                f"finish calls={self._finish_attempted}, "
                f"settled={self._settled}",
            )
        return False
