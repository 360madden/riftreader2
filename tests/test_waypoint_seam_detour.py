"""Offline candidate only. No native access or elapsed game time."""
from dataclasses import replace
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import waypoint_bridge_course as bridge, waypoint_seam_detour as detour
from scripts.movement_controller import Position

ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"


class PrefixTests(unittest.TestCase):
    def test_partial_and_unverified_legs_are_refused_before_rebuild(self):
        start = detour.WEST_OBSERVED
        for prefix in (None, [], [None]*31, [None]*32, [(start, start, object())]*32):
            with self.subTest(prefix=type(prefix)), self.assertRaises(ValueError):
                detour.replace_seam(ROOT, prefix)

    def test_station_pattern_crosses_the_shared_vertex_and_keeps_handoff(self):
        a, b, *rest = detour.TARGETS
        self.assertEqual(len(rest), 6)
        self.assertEqual(((a[0]+b[0])/2, (a[1]+b[1])/2), (7172., 3068.))
        self.assertEqual(rest[-1], detour.route.HANDOFF[::2])
        self.assertEqual([p[1]-q[1] for p, q in zip(rest, rest[1:])], [2.875]*5)


@unittest.skipUnless((ROOT/"navigation-live-02/stage-leg22/settled.json").is_file(),
                     "LEGION archive unavailable")
class RetainedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prefix, cls.heading, _ = bridge._west(ROOT)
        cls.legs, cls.report = detour.replace_seam(ROOT, cls.prefix)

    def test_changing_guard_or_pin_or_reapplying_the_detour_stops(self):
        for key, value in (("lateral", .99), ("forward_limit", 150), ("faces", ())):
            with self.subTest(key=key), patch.object(self.prefix[5][2], key, value), self.assertRaises(ValueError):
                detour.replace_seam(ROOT, self.prefix)
        with patch.dict(self.prefix[6][2].model, scope="changed"), self.assertRaisesRegex(ValueError, "original"):
            detour.replace_seam(ROOT, self.prefix)
        with self.assertRaisesRegex(ValueError, "original"):
            detour.replace_seam(ROOT, self.legs)
        for i in (0, 5, 13):
            altered = self.prefix.copy()
            p, q, guard = altered[i]
            altered[i] = Position(p.x, p.y+.00001, p.z), q, guard
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "join"):
                detour.replace_seam(ROOT, altered)

    def test_eight_replacements_rejoin_exactly_without_changing_the_original(self):
        r = json.loads(json.dumps(self.report, allow_nan=False))
        self.assertEqual(len(self.legs), 32)
        self.assertTrue(all(r[k] is v for k, v in detour.LIMITS.items()))
        self.assertFalse(r["automaticResume"])
        self.assertEqual((r["lateral"], r["padding"]), (1., 1.75))
        self.assertEqual(r["modelsSha256"], detour.MODELS)
        self.assertEqual(r["previousModelsSha256"], detour.route.SEAM_MODELS)
        self.assertAlmostEqual(r["distanceXZ"], 29.179585804573566)
        self.assertAlmostEqual(r["minimumObstacleXZ"], .65502975912536)
        self.assertLess(r["maxDiskHeightChange"], .020327)
        self.assertEqual([g["maximumForwardMs"] for g in r["guides"]],
                         [150, 150, 150, 110, 110, 120, 150, 150, 120, 150, 150])
        self.assertEqual(self.prefix[5][2].forward_limit, 100)
        for i, (leg, original) in enumerate(zip(self.legs, self.prefix, strict=True)):
            self.assertEqual(leg is original, i < 5 or i >= 13)
            if i:
                self.assertEqual(self.legs[i-1][1], leg[0])
        self.assertEqual(self.legs[13][0], Position(*detour.route.HANDOFF))

    def test_two_true_contact_failures_clear_the_seam_without_relaxing_full_pressure(self):
        height = bridge._tangent_feedback(0.)
        for case in bridge.replay.CASES[-2:]:
            moderate = replace(case, phase=case.phase*.45)
            with self.subTest(profile=case.name):
                original = bridge.replay.approach_trial(self.prefix[:13], self.heading, moderate, foot_height=height)
                self.assertEqual(original["stoppedLeg"], 6)
                self.assertIn("terrain height unresolved", original["stopReason"])
                revised = bridge.replay.approach_trial(self.legs[:13], self.heading, moderate, foot_height=height)
                self.assertEqual(revised["completed"], 13)
                self.assertIsNone(revised["stopReason"])
                self.assertLessEqual(revised["maximumPulses"], 5)
                self.assertLess(revised["maxima"]["observedStepY"], .15)
                self.assertLess(revised["maxima"]["heightBound"], .020327)
                pressure = bridge.replay.approach_trial(self.legs[:13], self.heading, case, foot_height=height)
                self.assertEqual(pressure["stoppedLeg"], 1)
                self.assertIn("terrain height unresolved", pressure["stopReason"])
