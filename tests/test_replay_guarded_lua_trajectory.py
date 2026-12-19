"""Synthetic timing, geometry and an optional LEGION artifact replay. No live acquisition."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from scripts import replay_guarded_lua_trajectory as audit
from scripts.waypoint_terrain_feedback import TerrainFeedback
from tests.test_waypoint_motion_interlock import at

NAV = audit.course.wp.ROOT/"artifacts/patch-recovery/patch-20261219-01/navigation-live-02"


def sample(seq, start, end, x):
    return audit.Sample(seq, audit.ticks(at(start)), audit.ticks(at(end)), audit.Position(x, 0., 0.))


class Flat:
    trace = TerrainFeedback.trace

    def check(self, p):
        return dict(lateral=p.z, heightBound=abs(p.y))


class PulseTests(unittest.TestCase):
    def setUp(self):
        self.rows = [sample(1, 0, 40, 0.), sample(2, 70, 180, .15), sample(3, 190, 310, .6),
                     sample(4, 320, 510, .9), sample(5, 520, 760, 1.), sample(6, 770, 950, 1.)]
        self.action = dict(keySendEvents=[dict(callStartedAtUtc=at(100)),
                           dict(callStartedAtUtc=at(300), callCompletedAtUtc=at(301))],
                           xyzFeedback=dict(beforeXYZ=dict(x=0., y=0., z=0.),
                                            afterXYZ=dict(x=1., y=0., z=0., completedAtUtc=at(700))),
                           xyzTrace=dict(samples=[dict(x=0., y=0., z=0.), dict(x=.5, y=0., z=0.)]))

    def audit(self):
        origin = audit.Position(0., 0., 0.)
        return audit._pulse(self.rows, self.action, Flat(), origin, audit.Position(3., 0., 0.),
                            origin, audit.Position(1., 0., 0.), 1.2)

    def test_chords_and_host_window_categories_include_settling(self):
        left, right, result = self.audit()
        self.assertEqual((left, right), (0, 5))
        self.assertEqual([r["hostRead"] for r in result["interior"]],
                         ["completedBeforeUp", "overlapsUp", "beganAfterUp"])
        self.assertEqual([r["sequence"] for r in result["interior"]], [2, 3, 4])
        self.assertEqual(result["interior"][0]["nativeSegment"], 1)
        self.assertAlmostEqual(result["interior"][0]["fraction"], .3)
        self.assertLess(result["maxChordDeltaXYZ"], 1e-9)

    def test_endpoints_only_do_not_count_as_interior(self):
        self.rows = [self.rows[0], self.rows[-1]]
        self.assertFalse(self.audit()[2]["interior"])
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "missing Lua pulse bracket"):
            self.audit()

    def test_geometry_and_time_reversals_cannot_hide_inside_the_envelope(self):
        for index, point, reason in [(2, audit.Position(.6, .03, 0.), "outside native chords"),
                                     (2, audit.Position(.6, 0., .03), "outside native chords"),
                                     (2, audit.Position(.1, 0., 0.), "observed reversal"),
                                     (-1, audit.Position(.9, 0., 0.), "endpoint disagreement")]:
            original = self.rows[index]
            self.rows[index] = replace(original, point=point)
            with self.subTest(point=point), self.assertRaisesRegex(ValueError, reason):
                self.audit()
            self.rows[index] = original

    def test_repeated_position_does_not_multiply_evidence(self):
        self.rows[2] = replace(self.rows[2], point=self.rows[1].point)
        self.assertEqual(len(self.audit()[2]["interior"]), 2)

    def test_changed_log_sequence_gap_and_overlapping_reads_are_rejected(self):
        raw = b"first\nsecond\n"
        with self.assertRaisesRegex(ValueError, "changed survival"):
            audit._samples(raw, "0"*64)
        first, second = self.rows[:2]
        for later in (replace(second, sequence=3), replace(second, begin=first.end-1)):
            with patch.object(audit, "_sample", side_effect=[first, later]), \
                    self.assertRaisesRegex(ValueError, "unordered Lua observations"):
                audit._samples(raw, audit.digest(raw))


@unittest.skipUnless((NAV/"stage-leg02a/receipts.json").is_file()
                     and (audit.course.wp.ROOT/".local/waypoints-calibration/legion").is_dir(),
                     "Ignored LEGION leg archives and calibration unavailable")
class RetainedTests(unittest.TestCase):
    def test_completed_nonjoining_stages_are_compared_separately(self):
        with patch.object(audit.course.wp.physical_rift, "read_native", side_effect=AssertionError):
            result = audit.replay(NAV, ["stage-leg01", "stage-leg02a"])
        self.assertEqual((result["luaFrames"], result["forwardPulses"], result["distinctInterior"]),
                         (96, 5, 3))
        self.assertEqual(result["hostWindows"], dict(completedBeforeUp=3, overlapsUp=0, beganAfterUp=0))
        self.assertEqual(result["legs"][1]["pulses"][1]["interior"][0]["sequence"], 8926)
        self.assertLess(result["maxChordDeltaXYZ"], .008)
        self.assertTrue(result["STOP"])
        self.assertFalse(result["executionEligible"] or result["exactTimingVerified"]
                         or result["worldCollisionVerified"] or result["navigationQualified"])
