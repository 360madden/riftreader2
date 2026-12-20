"""Watch bridge observations remain unchanged through all geometric stress checks."""
from contextlib import redirect_stderr
from fractions import Fraction
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import waypoint_deck_observations as obs


def ridge():
    faces = {}
    for x, y, u, v in ((-2., -.2, 0., 0.), (0., 0., 2., -.2)):
        a, b, c, d = (x, y, -3.), (x, y, 3.), (u, v, -3.), (u, v, 3.)
        faces[10+len(faces)] = [a, b, c]
        faces[10+len(faces)] = [b, d, c]
    return faces


class ObservationTests(unittest.TestCase):
    def test_hold_windows_are_distinct_from_repeated_xz_and_ambiguous_calls(self):
        stamps = [f"2026-11-23T06:14:0{i}.0000000+00:00" for i in range(9)]
        points = [[0., i, 1.] for i in range(8)]+[[1., 0., 1.]]
        events = [dict(key="w", phase=phase, callStartedAtUtc=stamps[i], callCompletedAtUtc=stamps[i+1],
                       inserted=True) for i, phase in ((2, "key-down"), (5, "key-up"))]
        self.assertEqual(list(obs._phases(events, stamps, points)),
                         ["outsideWInitial", "outsideWRepeatedXZ", "duringCall", "duringCall", "wHeld",
                          "duringCall", "duringCall", "outsideWRepeatedXZ", "outsideWChangedXZ"])
        for bad in (events[:1], events[::-1], [dict(events[0], inserted=False), events[1]],
                    [events[0], dict(events[1], callStartedAtUtc=stamps[3])]):
            with self.assertRaises(ValueError):
                list(obs._phases(bad, stamps, points))

    def test_ridge_chord_cannot_borrow_clearance_from_endpoints_or_resolved_feet(self):
        a = obs.Root("one", 2, (-.2, .036, 0.), 10, (0,), "wHeld", -.02, .038, .067, .032)
        b = a._replace(index=3, xyz=(.2, .036, 0.))
        check = obs._checks(ridge())
        report = obs._summary([a, b], check, inside=True)
        self.assertEqual(report["heights"]["belowResolvedMin"], 2)
        for shape in ("player1182", "planner"):
            result = report[shape]
            self.assertEqual(result["nominal"]["points"]["unresolved"], 0)
            self.assertEqual(result["nominal"]["chords"]["unresolvedWithBothEndpointsClear"], 1)
            self.assertAlmostEqual(result["nominal"]["chords"]["minBound"], .036-obs.SHELL-1e-8)
            self.assertEqual(result["bareBoth"]["chords"]["unresolved"], 0)
            self.assertEqual(result["vertical"]["points"]["unresolved"], 2)
        for separate in (b._replace(index=4), b._replace(leg="two"), b._replace(strips=(1,))):
            self.assertEqual(obs._summary([a, separate], check, inside=True)["chords"], 0)

    def test_missing_or_replaced_archive_fails_closed(self):
        with TemporaryDirectory() as folder, redirect_stderr(StringIO()):
            root = Path(folder)
            self.assertEqual(obs.main([str(root)]), 2)
            (root/"bridge-replay-01").mkdir()
            (root/"bridge-replay-01/summary.json").write_text("{}", encoding="utf-8")
            self.assertEqual(obs.main([str(root)]), 2)


ROOT = Path(__file__).resolve().parents[1]/"artifacts"/"patch-recovery"/"patch-20261219-01"


@unittest.skipUnless((ROOT/"historical-support/recorded-02.json").is_file()
                     and (ROOT/obs.player.OWNER/"report.json").is_file(), "optional LEGION archive")
class ArchivedObservations(unittest.TestCase):
    def test_recorded_deck_roots_and_straight_chords_are_separate_controls(self):
        result = obs.review(ROOT)
        self.assertTrue(result["STOP"] and result["simulationOnly"])
        for flag in ("executionEligible", "inputSent", "navigationQualified", "worldCollisionVerified",
                     "contactResponseVerified"):
            self.assertFalse(result[flag])
        self.assertEqual(len(result["sources"]), 34)
        self.assertEqual(sum(s["sampleCount"] for s in result["sources"].values()), 1557)
        self.assertEqual(sum(s["excludedHalted"] for s in result["sources"].values()), 10)
        expected = {"offline-historical-export": (93, 0), "withheld-without-zone-context": (307, 109),
                    "halted": (266, 138)}
        self.assertEqual({k: (v["points"], v["heights"]["belowResolvedMin"])
                          for k, v in result["cohorts"].items()}, expected)
        total, inside = result["total"], result["inPaddedStrips"]
        self.assertEqual((total["points"], total["chords"], total["heights"]["distinctXYZ"]), (666, 649, 541))
        self.assertEqual((inside["points"], inside["chords"], inside["heights"]["belowResolvedMin"]),
                         (283, 268, 76))
        self.assertEqual(total["heights"]["outsideWithYStress"], 0)
        self.assertAlmostEqual(total["heights"]["minMinusResolvedMin"], -.00619491118)
        self.assertAlmostEqual(inside["heights"]["minMinusResolvedMin"], -.00204396817)
        self.assertGreater(total["heights"]["minMinusPlayerTangent"], 0.)
        self.assertEqual(total["byTiming"]["wHeld"]["belowResolvedMin"], 215)
        self.assertEqual(inside["byTiming"]["outsideWRepeatedXZ"]["count"], 69)
        for shape in ("player1182", "planner"):
            for key in ("points", "chords"):
                self.assertEqual(total[shape]["bareBoth"][key]["unresolved"], 0)
                self.assertEqual(inside[shape]["roundedHorizontal"][key]["unresolved"], 0)
            self.assertEqual(total[shape]["both"]["chords"]["unresolved"], 649)
        player = total["player1182"]
        self.assertEqual(player["nominal"]["chords"]["unresolved"], 0)
        self.assertEqual(player["horizontal"]["points"]["unresolved"], 0)
        unresolved = player["horizontal"]["chords"]
        self.assertEqual((unresolved["leg"], unresolved["start"], unresolved["end"], unresolved["face"]),
                         ("d455158e-1", 60, 61, 409))
        self.assertEqual(unresolved["unresolved"], 1)
        self.assertEqual(unresolved["unresolvedWithBothEndpointsClear"], 1)
        self.assertEqual(player["both"]["points"]["unresolved"], 629)
        self.assertEqual(total["planner"]["both"]["points"]["unresolved"], 665)
        rounded = inside["player1182"]["roundedHorizontal"]
        self.assertAlmostEqual(rounded["points"]["minBound"], .00346972201)
        self.assertAlmostEqual(rounded["chords"]["minBound"], .00158011989)

    def test_halted_chord_has_a_finite_edge_witness_under_the_allowed_horizontal_shift(self):
        # This specific interpolant and perturbation can overlap the trial shell.
        # The historical path between the original readings was not observed.
        history = obs._read(ROOT/"bridge-replay-01/summary.json", obs.HISTORY)
        leg, = [s for s in history["excludedHaltedLegs"] if s["leg"] == "d455158e-1"]
        points, _ = obs.recorded._leg(ROOT.parents[1], leg, True)
        body, _ = obs.read_mesh(ROOT/"livecheck-archive-02/p0384-body02.obj", obs.pins.MESH)
        t, u = Fraction(".71955544"), Fraction(".89363307")
        dx, dz = Fraction(".005369219"), Fraction("-.008436319")
        self.assertLess(dx*dx+dz*dz, Fraction(obs.XZ)**2)
        self.assertTrue(0 < t < 1 and 0 < u < 1)

        def lerp(a, b, weight):
            return [Fraction(p)*(1-weight)+Fraction(q)*weight for p, q in zip(a, b)]

        x, y, z = lerp(points[60], points[61], t)
        foot_center = x+dx, y+Fraction(1, 4), z+dz
        edge = lerp(body[409][1], body[409][2], u)
        d2 = sum((a-b)**2 for a, b in zip(foot_center, edge))
        self.assertLess(d2, (Fraction(1, 4)+Fraction(obs.SHELL)-Fraction(".00036"))**2)
