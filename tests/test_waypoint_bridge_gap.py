"""Finite-gap contraindications, including independent archived controls."""
import math
from itertools import pairwise
from pathlib import Path
import unittest

from scripts import waypoint_bridge_gap as gap
from scripts.waypoint_bridge_support_cut import _key, _prepare_floor


def ramp(slope=.14):
    a, b, c, d = [(-1., slope, -1.), (-1., slope, 1.), (1., -slope, -1.), (1., -slope, 1.)]
    return [[a, b, c], [b, d, c]]


def check(deck, extra=()):
    keys = {_key(t): i for i, t in enumerate(deck)}
    return gap.section(_prepare_floor(deck+list(extra), 0), keys, 0)


class GapTests(unittest.TestCase):
    def test_full_width_thresholds_follow_the_two_radii(self):
        result = check(ramp())
        self.assertEqual(result["zRange"], [-1., 1.])
        trial = (.25+gap.MARGIN)*math.hypot(1., .14)-.25
        for field, radius, dx in (("trialRequired", .25, .053), ("plannerRequired", .50, .088)):
            expected = .14*dx+gap.Y+math.sqrt((radius+gap.SHELL)**2-(dx-gap.XZ)**2)-radius-trial
            self.assertAlmostEqual(result[field], expected-gap.PAD)
        self.assertGreater(result["plannerRequired"], result["trialRequired"])

    def test_disconnected_higher_edge_cannot_be_treated_as_the_ramp(self):
        near = [(.16, .2, .2), (.21, .2, .4), (.2, .2, .25)]
        with self.assertRaisesRegex(ValueError, "competing"):
            check(ramp(), [near])
        low = [(x, -3., z) for x, _, z in near]
        self.assertEqual(check(ramp(), [low]), check(ramp()))
        other = [(x, y, z+4.) for x, y, z in ramp()[0]]
        with self.assertRaisesRegex(ValueError, "other crossing"):
            check(ramp(), [other])

    def test_invalid_or_changing_strip_refused(self):
        short = [[(x*.22, y, z) for x, y, z in face] for face in ramp()]
        with self.assertRaises(ValueError):
            check(short)
        left = [[(min(x, .1), -.14*min(x, .1), z) for x, _, z in face] for face in ramp()]
        right = [[(max(x, .1), -.14*max(x, .1), z) for x, _, z in face] for face in ramp()]
        with self.assertRaisesRegex(ValueError, "strip changes"):
            check(left+right)

    def test_measurement_uses_both_error_budgets_and_requires_finite_projection(self):
        triangle = ramp()[0]
        sec = math.hypot(1., .14)
        y = .14*.4+(.25+gap.MARGIN)*sec-.25+.003
        for face in (triangle, triangle[::-1]):
            obs = gap.observation([-.4, y, -.4], face)
            self.assertAlmostEqual(obs["normalGap"], .003/sec)
            self.assertAlmostEqual(obs["allowedGapUpper"], .003+gap.Y+.14*gap.XZ+gap.PAD)
        for z in (-1., -.999, 2.):
            with self.assertRaisesRegex(ValueError, "edge"):
                gap.observation([-.4, y, z], triangle)


ROOT = Path(__file__).resolve().parents[1]/"artifacts"/"patch-recovery"/"patch-20261219-01"


def controller_replay(cases):
    """Fresh simulations against archived goals. No dependency on a saved simulation result."""
    from functools import lru_cache
    from scripts.waypoint_bridge_corridor import assemble
    from scripts.waypoint_surface_profile import floor_sampler
    from tests.test_waypoint_corridor import app, joint_replay

    guide = gap._read(ROOT/"bridge-variant/west-plaza-static-guide-01.json",
                      "5D0055FB3BBA1DE45152D0CCFAA7A45B7F7FD23A57D1044CED8C8847E0D58D94")
    model = gap._read(ROOT/"livecheck-connect-02/west-plaza-model.json", gap.pins.MODEL)
    path = assemble(guide)["pointsXYZ"]
    floor = model["supports"]
    old = floor_sampler(floor, offset=.06, slope_adjusted=True)
    contact = lru_cache(maxsize=50000)(gap.FloorContact(floor))
    bounds = app.ArrivalBounds.independent_reads(horizontal_error=gap.XZ, height_error=gap.Y)
    review = gap.review(ROOT)
    # Min/median/max from calibration's 663 unique positions. The much
    # lower held-out face 409 observation was excluded from those positions.
    gaps = (None, .002356459541033473, .00993652269244194, .02226991143777468)
    result = {}
    for name, i in cases:
        xz = None
        for separation in gaps:
            height = old if separation is None else lambda x, z: contact(x, z, radius=.25)[0]+separation
            legs, calls, trace = joint_replay(path, name, i, bounds, floor_y=height)
            if len(legs) != 406 or any(leg["status"] != "arrived" for leg in legs):
                raise ValueError("controller failed to complete")
            current = [p[::2] for p in trace]
            if xz is not None and xz != current:
                raise ValueError("controller changed horizontal path")
            xz = current
        # Each actual controller trace crosses the ruled-out strip.
        x = review["section"]["x"]
        left, right = review["section"]["zRange"]
        crossings = [z+(v-z)*(x-u)/(w-u) for (u, z), (w, v) in pairwise(xz) if min(u, w) < x <= max(u, w)]
        if len(crossings) != 1 or not left <= crossings[0] <= right:
            raise ValueError("missing ramp crossing")
        result[f"{name}-{i}"] = dict(z=crossings[0], finalXZ=legs[-1]["distance"], pulses=len(calls))
    return dict(review, simulated=result, trialGaps=gaps, sameXZ=True)


@unittest.skipUnless((ROOT/"historical-support/recorded-02.json").is_file(), "optional LEGION receipts unavailable")
class ArchivedGapTests(unittest.TestCase):
    @unittest.skipUnless((ROOT/"bridge-variant/west-plaza-static-guide-01.json").is_file(), "optional 406-goal guide")
    def test_controller_completion_in_both_directions_does_not_resolve_contact(self):
        report = controller_replay([("combined", 0), ("fast", 6)])
        self.assertTrue(report["fixedGapExcluded"] and report["STOP"] and report["sameXZ"])
        self.assertEqual(len(report["simulated"]), 2)

    def test_held_out_gap_and_opposite_travel_on_both_ramps(self):
        result = gap.review(ROOT)
        self.assertTrue(result["fixedGapExcluded"])
        self.assertTrue(result["STOP"])
        for flag in ("inputSent", "navigationQualified", "executionEligible", "contactResponseVerified",
                     "worldCollisionVerified"):
            self.assertFalse(result[flag])
        self.assertEqual((result["radial"], result["vertical"], result["shell"]), (.01, .020327, .050001))
        self.assertAlmostEqual(result["section"]["plannerRequired"], .02413791987)
        self.assertAlmostEqual(result["section"]["trialRequired"], .02161093336)
        self.assertAlmostEqual(result["heldOut"]["allowedGapUpper"], .02159572919)
        cohorts = result["directional"]
        for face, count in ((147, 5), (283, 11)):
            up, down = cohorts[f"{face}-up"], cohorts[f"{face}-down"]
            self.assertEqual((up["count"], down["count"]), (count, count))
            self.assertGreater(up["minNormalGap"], .00496)
            self.assertLess(up["maxNormalGap"], .00504)
            self.assertGreater(down["minNormalGap"], .017)
            self.assertLess(down["maxNormalGap"], .0215)
        # This is not a universal rule for slopes or a measured contact set.
        self.assertLess(cohorts["409-up"]["minNormalGap"], .0008)
        self.assertLess(cohorts["409-down"]["minNormalGap"], .011)


if __name__ == "__main__":
    # Optional extended local replay: python -B -m tests.test_waypoint_bridge_gap
    import json
    from tests.test_waypoint_corridor import PROFILES

    print(json.dumps(controller_replay((name, i) for name in PROFILES for i in range(8)), allow_nan=False))
