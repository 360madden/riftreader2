"""Offline survival-owner tests using only synthetic ordered RR2SURV1 frames."""
import unittest

from scripts.physical_survival_stream import StreamError
from tests import test_physical_defense_encounter as encounter
from tests import test_physical_survival_stream as feed
from tests import test_waypoint_defense as policy


class HazardPriorityTests(unittest.TestCase):
    def owner(self):
        case = encounter.EncounterTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def test_missing_detail_id_revokes_motion_before_the_owner_drains(self):
        case = self.owner()
        case.push(combat=False, edit=lambda f: f["player"].pop("id"), fatal=True)
        self.assertTrue(case.w.stop.is_set())
        with self.assertRaisesRegex(StreamError, "player-unavailable"):
            case.w.stream.require_current(case.w.last)
        with self.assertRaisesRegex(StreamError, "player-unavailable"):
            case.stream_context.close()
        self.assertTrue(case.w.stop.stop_file.is_file())
        self.assertTrue(case.w.stop.movement_file.is_file())
        self.assertFalse(case.commands)

    def test_complete_flags_cannot_mask_contradictory_self_detail(self):
        for change in (dict(player=False), dict(relation="hostile")):
            with self.subTest(change=change):
                case = feed.StreamTests()
                self.addCleanup(case.doCleanups)
                case.setUp()
                case.enable_sparse()
                # These two optional identity hints may both be absent.
                first, second = feed.sample(), feed.sample(2, 10.02)
                for frame in (first, second):
                    frame["combatLatch"].update(failureSequence=0, sparseSequence=0)
                second["player"].update(change)
                with self.assertRaisesRegex(StreamError, "player-unavailable"), case.s:
                    self.assertFalse(case.read(first).report["uncertain"])
                    case.read(second)
                self.assertEqual(len(case.s.records()), 2)
                self.assertTrue(case.fatal.is_set())
                self.assertFalse(case.alerts)

    def test_identity_gap_during_ready_cannot_be_healed_by_a_later_frame(self):
        case = policy.DefenseTests()
        case.sparse_setup()
        case.onset()
        self.assertEqual(case.read(pending=True, edit=lambda f: f["player"].pop("id")), "halt")
        self.assertEqual(case.read(pending=True), "halt")
        self.assertEqual(case.release()["action"], "halt")
        self.assertEqual(case.p.attempts, 0)

    def test_death_preempts_a_queued_post_release_hit(self):
        case = self.owner()
        case.push(incoming=True)
        case.check_strike()
        for _ in range(2):  # In-flight read and first entirely later read.
            case.push()
            self.assertEqual(case.w.observe()["action"], "wait-hit")
        case.push(hit=True)

        def died(frame):
            # A simultaneous loss of player detail must not obscure the death.
            frame["player"].pop("id")
            frame["combatLatch"].update(deathSequence=1, lastDeathClock=frame["frameTime"])

        case.push(edit=died, fatal=True)
        with self.assertRaisesRegex(StreamError, "survival-stream-dead"):
            case.w.stream.next()
        with self.assertRaisesRegex(StreamError, "survival-stream-dead"):
            case.stream_context.close()
        self.assertIsNone(case.w.hit)
        self.assertEqual(len(case.commands), 2)
        self.assertEqual(case.w.stream.records()[-1].report["counters"]["deathSequence"], 1)
