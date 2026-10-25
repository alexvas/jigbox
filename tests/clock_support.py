"""Shared test-only controlled logical clock core.

Policy-time tests must decide *themselves* when their scenario's logical time
moves.  A scheduler pause, a thread-interleaving delay or simply reading a clock
more often is not elapsed policy time, so this core separates three things that
duplicated test clocks used to blend together:

* a **read** (:meth:`ManualClock.monotonic`) never advances time and never
  records anything, so read frequency and interleaving cannot change a scenario;
* an **advance** (:meth:`ManualClock.advance`) is an explicit, scenario-owned
  boundary and the only way logical time moves; and
* a **journal** (:meth:`ManualClock.journal`) records every accepted advance
  exactly once as an immutable ``delta + optional scenario label`` pair, so a
  test can prove the expenditure it intended instead of measuring wall time or
  counting calls.

Logical time is therefore distinct from wall time.  Real synchronization and
real test watchdogs stay real: this module deliberately provides no sleeping and
no automatic wait accounting.  Advancement sites belong in the scenario, and the
scoped adapters attach this core to a selected module's time reference, a
selected stage pause, a selected event timeout or an explicitly modelled
interrupted wait.

Time and the journal are updated under one lock, so concurrent scenario threads
and supervisors share a single coherent timeline. The journal is also the single
source of expenditure: charged time is never a second running total, because a
running total drifts away from the deltas that were actually accepted (a large
accumulator absorbs small deltas, while Python's compensated ``sum`` does not).
:meth:`ManualClock.elapsed` therefore sums the journal, and
:meth:`ManualClock.advance` validates that same prospective sum before appending,
so ``elapsed()`` always equals ``sum(record.seconds for record in clock.journal())``
exactly, at any epoch magnitude. That summation costs ``O(len(journal))`` per
read and per advancement, which is bounded by a scenario's advancement count.
Every rejected operation leaves time and journal unchanged, which is what makes a
charged-once assertion meaningful.
"""

from __future__ import annotations

import math
import numbers
import threading
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Advancement:
    """One accepted logical-time expenditure: a delta and an optional label.

    ``label`` names the scenario boundary that charged the delta, which lets a
    test assert *which* stage, timeout or interrupted wait paid for elapsed
    logical time.
    """

    seconds: float
    label: str | None = None


def _as_real_float(value: object, kind: str) -> float:
    """Return *value* as a float, or raise an actionable ``TypeError`` naming *kind*."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{kind} must be a real number, got {type(value).__name__} "
            f"(value={value!r})"
        )
    return float(value)


class ManualClock:
    """Thread-safe logical clock advanced only by explicit, valid deltas.

    The clock is monotonic by construction: advancement accepts only finite
    nonnegative deltas that keep both the resulting logical time and the
    resulting journal sum finite.  A rejected advancement raises an actionable
    :class:`TypeError`, :class:`ValueError` or :class:`OverflowError` and leaves
    time and journal untouched.
    """

    def __init__(self, origin: float = 0.0) -> None:
        origin_seconds = _as_real_float(origin, "ManualClock clock origin")
        if not math.isfinite(origin_seconds):
            raise ValueError(
                f"ManualClock clock origin must be a finite number, "
                f"got {origin_seconds!r}"
            )
        self._now = origin_seconds
        self._journal: list[Advancement] = []
        self._lock = threading.Lock()

    def monotonic(self) -> float:
        """Return the current logical time; never touches time or journal."""
        with self._lock:
            return self._now

    def advance(self, seconds: float, *, label: str | None = None) -> float:
        """Charge one scenario boundary and return the new logical time.

        *seconds* must be a real, finite, nonnegative number and must keep the
        resulting logical time and the resulting journal sum finite.  Each
        accepted advance is journalled exactly once; every rejection leaves time
        and journal unchanged, so a failed advancement attempt is not an
        expenditure.
        """
        delta = _as_real_float(seconds, "ManualClock.advance seconds")
        if label is not None and not isinstance(label, str):
            raise TypeError(
                f"ManualClock.advance label must be a string or None, "
                f"got {type(label).__name__}"
            )
        with self._lock:
            if not math.isfinite(delta):
                raise ValueError(
                    f"ManualClock.advance seconds must be a finite number, "
                    f"got {delta!r} (label={label!r})"
                )
            if delta < 0.0:
                raise ValueError(
                    f"ManualClock.advance logical time never moves backwards, so "
                    f"seconds must be nonnegative, got {delta!r} (label={label!r})"
                )
            now = self._now + delta
            if not math.isfinite(now):
                raise OverflowError(
                    f"ManualClock.advance would overflow the finite logical time: "
                    f"{self._now!r} + {delta!r} is not finite (label={label!r})"
                )
            charged = self._journal_charged_locked(extra=delta)
            if not math.isfinite(charged):
                raise OverflowError(
                    f"ManualClock.advance would overflow the finite charged "
                    f"journal total: summing the journal with {delta!r} is not "
                    f"finite (label={label!r})"
                )
            self._now = now
            self._journal.append(Advancement(delta, label))
            return now

    def journal(self) -> tuple[Advancement, ...]:
        """Return an immutable snapshot of the accepted advances so far.

        The snapshot is a point-in-time copy: later accepted advances do not
        change an earlier snapshot, and a snapshot consumer cannot mutate clock
        state through it.
        """
        with self._lock:
            return tuple(self._journal)

    def elapsed(self) -> float:
        """Return the charged logical time: the sum of the journalled deltas.

        The value is summed from the journal itself, so it always equals
        ``sum(record.seconds for record in self.journal())`` exactly, whatever
        the epoch's magnitude or the deltas' magnitudes.  A delta too small to
        change ``monotonic()`` is still charged, and neither the epoch's spacing
        nor a naive running total can inflate or erase a charged interval.
        """
        with self._lock:
            return self._journal_charged_locked()

    def _journal_charged_locked(self, extra: float | None = None) -> float:
        """Sum the journalled deltas, optionally including one prospective one.

        The caller must hold the lock.  Using one summation path for both
        :meth:`elapsed` and the :meth:`advance` guard keeps the reported charge
        identical to the documented journal sum, instead of drifting through a
        separate accumulator.
        """
        seconds = [record.seconds for record in self._journal]
        if extra is not None:
            seconds.append(extra)
        return sum(seconds)
