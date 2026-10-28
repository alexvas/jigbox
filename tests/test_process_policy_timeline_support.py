"""Every policy replacement outlives participating workers, in either poll mode."""

import threading
import unittest
from unittest import mock

import pytest

import docker.npm_environment.execution as execution
import docker.process as process
from tests.clock_support import SettlementIncomplete, await_event
from tests.process_policy_timeline import (
    policy_scenario,
    policy_timeline,
    settle_policy_workers,
)
from tests.test_process_lifecycle import Child


@pytest.mark.parametrize("model_poll", [False, True])
@pytest.mark.parametrize("settlement_error", [None, RuntimeError, KeyboardInterrupt])
@pytest.mark.parametrize("body_error", [None, AssertionError, KeyboardInterrupt])
def test_timeline_retains_pause_and_clocks_until_worker_settles(
    model_poll, settlement_error, body_error
):
    originals = (process.time, execution.time, process._policy_pause)
    original_start = process.OwnedProcess._start_supervisor
    entered, release = threading.Event(), threading.Event()
    attempts, worker_errors = [], []
    timeline = None
    primary = body_error("scenario failure") if body_error else None

    def work():
        entered.set()
        release.wait()
        try:
            process._policy_pause(0.125)
        except BaseException as error:
            worker_errors.append(error)

    worker = threading.Thread(target=work)

    def settle():
        attempts.append(worker.is_alive())
        assert process.time is not originals[0]
        assert execution.time is not originals[1]
        assert process._policy_pause is timeline.pause
        if settlement_error and not release.is_set():
            raise settlement_error("worker still held")
        release.set()
        worker.join(5)
        assert not worker.is_alive()

    def scenario():
        nonlocal timeline
        with policy_timeline(model_poll=model_poll, settle=settle) as timeline:
            worker.start()
            await_event(entered, 5, name="timeline worker entered")
            assert worker.is_alive()
            if not model_poll:
                assert process.OwnedProcess._start_supervisor is original_start
            assert timeline.charged_polls == ()
            if primary:
                raise primary

    try:
        if primary:
            with pytest.raises(type(primary)) as caught:
                scenario()
            assert caught.value is primary
            if settlement_error:
                assert any("settlement" in note for note in primary.__notes__)
        elif settlement_error:
            with pytest.raises(SettlementIncomplete, match="settle_and_restore"):
                scenario()
        else:
            scenario()
        assert attempts == [True]
        if settlement_error:
            assert worker.is_alive()
            assert process.time is not originals[0]
            assert execution.time is not originals[1]
            assert process._policy_pause is timeline.pause
            with pytest.raises(SettlementIncomplete):
                timeline.attachment.settle_and_restore()
            assert worker.is_alive()
            # The worker reaches the pause only AFTER context exit failed.
            release.set()
            worker.join(5)
            assert not worker.is_alive()
            assert timeline.charged_stages == (0.125,)
            assert timeline.elapsed() == 0.125
            assert process._policy_pause is timeline.pause
            timeline.attachment.settle_and_restore()
        assert (process.time, execution.time, process._policy_pause) == originals
    finally:
        release.set()
        if worker.ident is not None:
            worker.join(5)
        if timeline is not None and not timeline.attachment.settled:
            timeline.attachment.settle_and_restore()
    assert not worker.is_alive()
    assert not worker_errors
    assert timeline.charged_stages == (0.125,)
    assert timeline.elapsed() == 0.125
    before = len(attempts)
    timeline.attachment.settle_and_restore()
    assert len(attempts) == before
    assert (process.time, execution.time, process._policy_pause) == originals
    assert process.OwnedProcess._start_supervisor is original_start


def test_startup_readiness_polls_do_not_charge_policy_time():
    """Hold startup while the real continuation repeatedly polls readiness."""
    owner_type = process.OwnedProcess
    start_supervisor = owner_type._start_supervisor
    entered, polled, release = (threading.Event() for _ in range(3))
    owners, results, errors = [], [], []

    def gated_start(owner):
        owners.append(owner)
        wait = owner._request.wait
        polls = 0

        def observed_wait(timeout=None):
            nonlocal polls
            result = wait(timeout)
            polls += 1
            if polls >= 3:
                polled.set()
            return result

        with mock.patch.object(owner._request, "wait", observed_wait):
            entered.set()
            release.wait()
        start_supervisor(owner)

    def launch_and_capture():
        try:
            owner = owner_type.launch(
                ["child"],
                factory=lambda *a, **k: Child(),
                deadline_seconds=0.03,
                grace_seconds=0.04,
            )
            results.append(owner.capture())
        except BaseException as error:
            errors.append(error)

    launcher = threading.Thread(target=launch_and_capture)
    with mock.patch.object(owner_type, "_start_supervisor", gated_start):
        with policy_timeline(settle=settle_policy_workers) as timeline:
            try:
                launcher.start()
                await_event(entered, 5, name="supervisor startup held")
                await_event(polled, 5, name="continuation readiness polls observed")
                assert not owners[0]._supervising
                assert timeline.charged_polls == ()
                assert timeline.clock.journal() == ()
                assert timeline.elapsed() == 0
            finally:
                release.set()
                if launcher.ident is not None:
                    launcher.join(5)
                assert not launcher.is_alive()
            assert not errors
            assert len(results) == 1
            assert results[0].timed_out
            assert timeline.charged_polls
            assert all(interval == 0.01 for interval in timeline.charged_polls)
            assert owners[0]._launched_at == 0


def test_unittest_cleanup_is_outside_policy_scenario_timeline():
    original = process.time
    observations = []

    class Case(unittest.TestCase):
        @policy_scenario(model_poll=False)
        def runTest(self):
            self.addCleanup(lambda: observations.append(process.time is original))
            assert process.time is not original

    result = unittest.TestResult()
    Case().run(result)
    assert result.wasSuccessful(), (result.errors, result.failures)
    assert observations == [True]
