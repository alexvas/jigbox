"""One shared logical timeline for the npm fake-child deadline scenarios.

A fake npm client under ``DockerRunExecutor.run_streaming`` and a bare
``OwnedProcess`` lifecycle scenario are supervised by the same generic owner, so
their total deadline, their grace and their cleanup-stage caps are *policy*
time.  Left on wall time those budgets are decided by how fast xdist happens to
interleave the supervisor, the reader doubles and the sink dispatcher.

This support installs the shared controlled clock on the module time references
such a scenario actually reads — :mod:`docker.process` and, for a fake-child
scenario, :mod:`docker.npm_environment.execution` — plus the two advancement owners the
scenario needs:

* ``docker.process._policy_pause`` becomes one charged stage interval, so a
  pending cleanup stage consumes exactly the policy budget it asked for; and
* the owner's selected supervisor poll wait becomes a modelled timeout that
  charges its own interval, so a total deadline expires after the requested
  logical seconds rather than after real ones.

Both modules share one timeline, which is what the design requires: the
deadline and the cleanup stages are one policy sequence.  Real synchronization
(reader readiness, joins, completion observation) stays real, and nothing here
touches the standard-library ``time`` module.
"""

from __future__ import annotations

import contextlib
import functools
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from unittest import mock

import docker.npm_environment.execution as npm_execution
import docker.process as npm_process
from docker.process import OwnedProcess
from tests.clock_support import (
    ManualClock,
    StagePause,
    await_condition,
    module_clock,
    owner_waits,
    settlement_guard,
    stage_pause,
)

#: The owner event whose bounded poll carries the total-deadline expiry check.
SUPERVISOR_POLL = "_request"

#: Worker names a policy scenario publishes and must settle.
POLICY_SCENARIO_WORKERS = (
    "npm-stdout-reader",
    "npm-stderr-reader",
    "npm-sink-dispatcher",
    "npm-deadline-supervisor",
    "npm-removal-action",
)


@dataclass
class ProcessPolicyTimeline:
    """Handles for one policy timeline: its clock, stage pause and waits."""

    clock: ManualClock
    pause: StagePause
    attachment: object
    owner_attachments: list = field(default_factory=list)

    @property
    def charged_stages(self) -> tuple[float, ...]:
        """Every stage interval the policy consumed, in order."""
        return self.pause.charged

    @property
    def charged_polls(self) -> tuple[float, ...]:
        """Every supervisor poll interval charged, across the scenario's owners.

        Empty when the timeline runs with ``model_poll=False``: then the poll is
        real synchronization and charges nothing by construction.
        """
        if self.attachment is None:
            return ()
        return tuple(
            interval
            for attachment in self.owner_attachments
            for wait in attachment.modelled_waits
            for interval in wait.charged
        )

    def elapsed(self) -> float:
        """Return the logical time the scenario actually charged."""
        return self.clock.elapsed()


@contextlib.contextmanager
def policy_timeline(
    *,
    stage_label: str = "npm-policy-stage",
    poll_label: str = "supervisor-poll",
    origin: float = 0.0,
    settle: Callable[[], None] | None = None,
    model_poll: bool = True,
) -> Iterator[ProcessPolicyTimeline]:
    """Run one owner-policy scenario on the shared policy timeline.

    The context must be entered before the scenario starts its worker and left
    only after that worker has settled: the module references stay patched while
    any participant of this clock is live, so an unsettled worker would
    otherwise mix logical and wall time.  *settle* is the settlement guard's own
    settlement step, so it runs before anything is restored and a failed
    settlement retains the timeline instead of handing real time to a live
    worker.  Every restoration happens on normal exit, assertion failure and
    interruption.

    ``model_poll=False`` leaves the supervisor's bounded poll on the real clock
    and installs no poll or startup interception.  Select it when the end of
    supervision is not a total deadline - an interruption, a reader fault or an
    external client decides it: charging a poll that no deadline bounds would
    spin the supervisor and charge intervals the scenario never asked for.  The
    *settle* step is then the only guard that the workers left before the time
    reference is restored, so it is required in that mode.
    """
    clock = ManualClock(origin=origin)
    with contextlib.ExitStack() as stack:
        stack.enter_context(module_clock(npm_process, clock))
        stack.enter_context(module_clock(npm_execution, clock))
        # One guard retains both clocks, the pause, hook and per-owner waits
        # through failed settlement, including scenarios without modelled polls.
        attachment = stack.enter_context(settlement_guard(clock, settle=settle))
        pause = attachment.enter_context(
            stage_pause(npm_process, clock, label=stage_label)
        )
        timeline = ProcessPolicyTimeline(
            clock=clock, pause=pause, attachment=attachment
        )
        if model_poll:
            start_supervisor = OwnedProcess._start_supervisor

            def supervise(owner):
                # The continuation is already live. Its pre-supervision waits
                # are readiness synchronization, not deadline expenditure.
                start_supervisor(owner)
                timeline.owner_attachments.append(
                    attachment.enter_context(
                        owner_waits(
                            owner,
                            clock,
                            modelled=((SUPERVISOR_POLL, poll_label),),
                            settle=settle,
                        )
                    )
                )

            attachment.enter_context(
                mock.patch.object(OwnedProcess, "_start_supervisor", supervise)
            )
        yield timeline


def live_policy_workers() -> set[str]:
    """Return the scenario workers of a patched policy timeline still live."""
    live = {thread.name for thread in threading.enumerate()}
    workers = {name for name in POLICY_SCENARIO_WORKERS if name in live}
    return workers | {name for name in live if name.startswith("owned-process-")}


def settle_policy_workers(ceiling: float = 10.0) -> None:
    """Wait for real settlement of a policy scenario's own workers.

    This is the attachment settlement step: it runs before any time reference is
    restored, so a worker that never settles keeps the timeline armed (and the
    scenario reports that) instead of continuing on a mixed timeline.  It charges
    no logical time.
    """
    await_condition(
        lambda: not live_policy_workers(), ceiling, name="owner policy workers settled"
    )


def policy_scenario(
    test: Callable | None = None,
    *,
    stage_label: str = "npm-policy-stage",
    poll_label: str = "npm-policy-deadline",
    ceiling: float = 10.0,
    model_poll: bool = True,
) -> Callable:
    """Run one whole scenario body on the shared policy timeline.

    The timeline covers the method body and the final settlement check. Required
    worker release and cleanup must run in the body's try/finally or settlement
    callback. Unittest addCleanup callbacks run after this wrapper exits: never
    rely on them to settle participants before restoration. Apply it
    to a scenario whose deadline or cleanup budget is policy time; never to a
    real-pipe or real-process integration scenario, whose wall-clock bounds are
    the behaviour under test.
    """

    def decorate(case: Callable) -> Callable:
        @functools.wraps(case)
        def run(*args: object, **kwargs: object) -> object:
            with policy_timeline(
                stage_label=stage_label,
                poll_label=poll_label,
                settle=lambda: settle_policy_workers(ceiling),
                model_poll=model_poll,
            ) as timeline:
                # A unittest scenario can name its own timeline through the case
                # it is already running on, so an assertion can prove which
                # boundaries charged policy time instead of measuring a watch.
                if args and hasattr(args[0], "addCleanup"):
                    args[0].policy_timeline = timeline
                return case(*args, **kwargs)

        return run

    return decorate(test) if test is not None else decorate
