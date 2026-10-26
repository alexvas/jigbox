"""Cleanup observations must never displace scenario failures or skip releases."""

from __future__ import annotations

import unittest
from unittest import mock

from tests.dispatcher_finalization_support import GuaranteedFinalization, cleanup_notes


class TestObservationFailures(unittest.TestCase):
    def test_barrier_observation_failures_do_not_skip_independent_cleanup(self):
        for observation in (0, 1):
            for fault_type in (RuntimeError, KeyboardInterrupt):
                for scenario_type in (AssertionError, KeyboardInterrupt):
                    with self.subTest(
                        observation=observation,
                        fault=fault_type,
                        scenario=scenario_type,
                    ):
                        fault = fault_type("observation failed")
                        scenario = scenario_type("scenario failed")
                        first = mock.Mock()
                        first.is_set.side_effect = (
                            [fault, True] if observation == 0 else [False, fault]
                        )
                        second = mock.Mock()
                        second.is_set.side_effect = [False, True]
                        dispatcher = mock.Mock()
                        dispatcher.finish.return_value = None
                        dispatcher.is_alive.return_value = False
                        guard = GuaranteedFinalization(
                            dispatcher, barriers=(first, second)
                        )
                        with self.assertRaises(scenario_type) as caught:
                            with guard:
                                raise scenario
                        self.assertIs(caught.exception, scenario)
                        self.assertEqual(guard.cleanup_failures, (fault,))
                        self.assertEqual(len(cleanup_notes(scenario)), 1)
                        expected = (None, True) if observation == 0 else (False, None)
                        self.assertEqual(
                            guard.barrier_states, (expected, (False, True))
                        )
                        self.assertTrue(guard.settled)
                        guard.cleanup()
                        first.set.assert_called_once_with()
                        second.set.assert_called_once_with()
                        self.assertEqual(first.is_set.call_count, 2)
                        self.assertEqual(second.is_set.call_count, 2)
                        dispatcher.finish.assert_called_once_with()
                        self.assertEqual(guard.cleanup_failures, (fault,))

    def test_settlement_failures_preserve_scenario_and_allow_explicit_reobservation(
        self,
    ):
        for boundary in ("clock", "liveness", "wait"):
            for fault_type in (RuntimeError, KeyboardInterrupt):
                for scenario_type in (AssertionError, KeyboardInterrupt):
                    with self.subTest(
                        boundary=boundary, fault=fault_type, scenario=scenario_type
                    ):
                        fault = fault_type("settlement failed")
                        scenario = scenario_type("scenario failed")
                        barrier = mock.Mock()
                        barrier.is_set.side_effect = [False, True]
                        dispatcher = mock.Mock()
                        dispatcher.finish.return_value = None
                        dispatcher.is_alive.return_value = True
                        guard = GuaranteedFinalization(dispatcher, barriers=(barrier,))
                        guard._tick = mock.Mock()
                        target = {
                            "clock": mock.patch(
                                "tests.dispatcher_finalization_support.time",
                                mock.Mock(monotonic=mock.Mock(side_effect=fault)),
                            ),
                            "liveness": mock.patch.object(
                                dispatcher, "is_alive", side_effect=fault
                            ),
                            "wait": mock.patch.object(
                                guard._tick, "wait", side_effect=fault
                            ),
                        }[boundary]
                        with target:
                            with self.assertRaises(scenario_type) as caught:
                                with guard:
                                    raise scenario
                        self.assertIs(caught.exception, scenario)
                        self.assertEqual(guard.cleanup_failures, (fault,))
                        self.assertEqual(len(cleanup_notes(scenario)), 1)
                        self.assertFalse(guard.settled)
                        self.assertFalse(guard.settlement_expired)
                        dispatcher.is_alive.return_value = False
                        guard.cleanup()
                        self.assertTrue(guard.settled)
                        self.assertEqual(guard.cleanup_failures, (fault,))
                        barrier.set.assert_called_once_with()
                        dispatcher.finish.assert_called_once_with()

    def test_observation_failure_without_scenario_error_is_raised(self):
        fault = KeyboardInterrupt("observation interrupted")
        barrier = mock.Mock()
        barrier.is_set.side_effect = [fault, True]
        dispatcher = mock.Mock()
        dispatcher.is_alive.return_value = False
        guard = GuaranteedFinalization(dispatcher, barriers=(barrier,))
        with self.assertRaises(KeyboardInterrupt) as caught:
            with guard:
                pass
        self.assertIs(caught.exception, fault)
        barrier.set.assert_called_once_with()
        dispatcher.finish.assert_called_once_with()
        self.assertTrue(guard.settled)
