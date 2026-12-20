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

    def test_finite_profile_flags_interior_misses_without_adjusting_original_points(self):
        for sign, height, field in ((1, .04, "interiorOnlyBelow"), (-1, .09, "interiorOnlyAbove")):
            faces = {i: [(x, y*sign, z) for x, y, z in f] for i, f in ridge().items()}
            floor = list(faces.values())
            prepared = obs.recorded._prepare_floor(floor, 0.)
            model = obs.DeckResponse(floor, [.100001], reach=.551, finite=True)
            rows = [obs.Root("one", i, (x, height, 0.), 10+2*i, (0,), "wHeld", -.02*sign, 0., 1., 0.)
                    for i, x in enumerate((-.2, .2))]
            results = obs._finite_review(rows, {"one": {"cohort": "halted"}}, model,
                                         floor, prepared, obs._checks(faces))
            self.assertEqual((results["belowLower"], results["aboveUpper"]), (0, 0))
            self.assertEqual(results["rawInteriorKnots"], 1)
            self.assertEqual(results[field], 1)
            self.assertEqual([r.xyz[1] for r in rows], [height, height])
            self.assertEqual([r.low for r in rows], [0., 0.])

    def test_repeated_horizontal_position_still_checks_both_heights(self):
        deck = list(ridge().values())
        model = obs.DeckResponse(deck, [.100001], reach=.551, finite=True)
        a = obs.Root("one", 1, (0., .06, 0.), 10, (0,), "wHeld", 0., .055, .08, .051)
        b = a._replace(index=2, xyz=(0., .1, 0.))
        result = obs._finite_line(a, b, model, deck, obs.recorded._prepare_floor(deck, 0.))
        self.assertEqual(result["rawInterior"]+result["addedInterior"], 0)
        self.assertGreater(result["high"][0], 0)
        self.assertEqual(result["high"][1], 1.)

    def test_exit_witness_rejects_a_clear_chord_and_unrelated_samples(self):
        a = obs.Root("one", 1, (-1., 1., 0.), 10, (), "wHeld", 0., .05, .08, .05)
        b = a._replace(index=2, xyz=(1., 1., 0.), face=11)
        with self.assertRaisesRegex(ValueError, "exit chord witness"):
            obs._exit_witness(a, b, ridge())
        with self.assertRaises(ValueError):
            obs._exit_witness(a, b._replace(leg="two"), ridge())

    def test_downward_witness_requires_an_admissible_shift_and_finite_feature(self):
        face = [(0., 0., 0.), (.001, 0., 0.), (0., 0., .001)]
        p = (0., .05, 0.)

        def witness(shift=(0., 0.), uv=(0., 0.), t=0., point=p, component=True):
            return obs._bias_witness(point, point, face, .25, 1000, t, shift, uv, component=component)

        self.assertTrue(witness()["modeledOverlapProved"])
        # Inside the enclosing disk, outside the X half-ULP plus .01 disk.
        shift = (.01026, 0.)
        self.assertFalse(witness(shift, component=False)["withinComponentRounding"])
        for invalid in (dict(shift=shift), dict(shift=(.011, 0.), component=False),
                        dict(uv=(.6, .6)), dict(uv=(-.1, .8)), dict(t=1.1), dict(point=(0., .06, 0.))):
            with self.assertRaisesRegex(ValueError, "downward bias witness"):
                witness(**invalid)

    def test_missing_or_replaced_archive_fails_closed(self):
        with TemporaryDirectory() as folder, redirect_stderr(StringIO()):
            root = Path(folder)
            self.assertEqual(obs.main([str(root)]), 2)
            (root/"bridge-replay-01").mkdir()
            (root/"bridge-replay-01/summary.json").write_text("{}", encoding="utf-8")
            self.assertEqual(obs.main([str(root)]), 2)


ROOT = Path(__file__).resolve().parents[1]/"artifacts"/"patch-recovery"/"patch-20261219-01"


@unittest.skipUnless(all((ROOT/p).is_file() for p in ("historical-support/recorded-02.json",
                                                       "livecheck-archive-02/p0384-body02.obj",
                                                       "livecheck-connect-02/west-plaza-model.json")),
                     "optional LEGION deck observations and geometry")
class ArchivedHeldDrift(unittest.TestCase):
    def test_unchanged_in_strip_heights_fit_the_held_drift_bank_trial(self):
        saved = obs._read(ROOT/"historical-support/recorded-02.json", obs.ROOTS)
        model = obs._read(ROOT/"livecheck-connect-02/west-plaza-model.json", obs.pins.MODEL)
        body, _ = obs.read_mesh(ROOT/"livecheck-archive-02/p0384-body02.obj", obs.pins.MESH)
        floor = [tuple(map(tuple, f)) for f in model["supports"]]
        keys = {tuple(sorted(f)) for f in body}
        indices = {i for i, f in enumerate(floor) if tuple(sorted(f)) in keys}
        course = obs.course
        grades = [obs.strip_grade(floor, indices, a, b, width=course.WIDTH+course.REACH,
                                  padding=course.PAD+course.REACH) for a, b in obs.STRIPS]
        banks = {i for g in grades for i in g["terrainFaces"] if i not in g["hidden"]}
        response = obs.DeckResponse([floor[i] for i in sorted(indices)], [g["maximumSlope"] for g in grades],
                                    reach=course.REACH, finite=True, terrain=[floor[i] for i in sorted(banks)],
                                    held_drift=True)
        proof = obs.certify(response, floor, [dict(originXZ=a, endXZ=b) for a, b in obs.STRIPS],
                            width=course.WIDTH, padding=course.PAD)
        self.assertEqual((proof["deckFaces"], proof["terrainFaces"], proof["localPlanes"]), (76, 44, 1073))
        self.assertTrue(proof["STOP"] and proof["simulationOnly"])
        self.assertFalse(proof["terrainShellVerified"])
        self.assertEqual(response.held_drift_y, 2**-12)

        # Only resolve the two limits. Preserve every original XYZ, including
        # halted legs, and join consecutive indices sharing a padded strip.
        sample = obs.floor_sampler(floor, offset=0.)
        prepared = obs.recorded._prepare_floor(floor, 0.)
        rows = []
        for name, leg in saved["results"].items():
            for point in leg["samples"]:
                x, y, z = point["xyz"]
                strips = tuple(obs._strips(x, z))
                if strips:
                    row = obs.Root(name, point["index"], (x, y, z), point["supportFace"], strips, "",
                                   sample(x, z), None, None, None)
                    rows.append(obs._resolved(row, response))
                    self.assertEqual(rows[-1].xyz, tuple(point["xyz"]))
        lines = [(obs._finite_line(a, b, response, floor, prepared), a, b) for a, b in obs._chords(rows, True)]
        self.assertEqual((len(rows), len(lines)), (283, 268))
        self.assertEqual([sum(line[k] for line, _, _ in lines) for k in ("rawInterior", "addedInterior")], [55, 140])
        self.assertTrue(all(p.low <= p.xyz[1] <= p.high for p in rows))
        self.assertTrue(all(line["low"][0] >= 0 >= line["high"][0] for line, _, _ in lines))
        slack, name, index = min((p.xyz[1]-p.low, p.leg, p.index) for p in rows)
        self.assertEqual((name, index), ("3d92909c-1", 55))
        self.assertAlmostEqual(slack, .000565566915725, places=10)
        self.assertAlmostEqual(min(p.high-p.xyz[1] for p in rows), .012411162376338, places=10)
        low, a, b = min(lines, key=lambda item: item[0]["low"][0])
        self.assertEqual((a.leg, a.index, b.index), ("219f21dc-3", 12, 13))
        self.assertAlmostEqual(low["low"][1], .120233540376)
        self.assertAlmostEqual(low["low"][0], .000064228324277, places=10)
        self.assertAlmostEqual(min(-line["high"][0] for line, _, _ in lines), .012411162376338, places=10)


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

        bias = result["additionalDownwardBias"]
        self.assertEqual((bias["baseXZ"], bias["shell"], bias["fullDisturbanceY"]), (.01, .050001, .020327))
        self.assertEqual(bias["roundingXYZ"], (2**-12, 2**-15, 2**-13))
        west = bias["westScale"]
        self.assertEqual((west["stage"], west["pulse"], west["sample"], west["phase"], west["face"]),
                         ("stage-leg09", 3, 3, "held", 10443))
        self.assertAlmostEqual(west["shortfallY"], .00021313343040674226, places=12)
        for shape, key, low, box, leg, start, face in (
                ("planner", "points", 867, 870, "3d92909c-1", 55, 283),
                ("planner", "chords", 867, 870, "3d92909c-1", 55, 283),
                ("player1182", "points", 3506, 3508, "3d92909c-1", 55, 283),
                ("player1182", "chords", 1582, 1583, "219f21dc-3", 12, 136)):
            bound = bias[shape][key]
            self.assertEqual((bound["count"], bound["clearMicrometers"]), (inside[key], low))
            self.assertEqual((bound["leg"], bound["start"], bound["end"], bound["face"]),
                             (leg, start, start+int(key == "chords"), face))
            self.assertGreater(bound["minBoundAtClear"], 0.)
            self.assertTrue(bound["westScaleCovered"] and bound["fullDisturbanceCounterexample"])
            for name, drop, component in (("diskWitness", low+1, False), ("componentWitness", box, True)):
                hit = bound[name]
                self.assertTrue(hit["modeledOverlapProved"])
                self.assertLess(hit["gap"], 0.)
                self.assertEqual((hit["dropMicrometers"], hit["withinComponentRounding"]), (drop, component))
                self.assertEqual(0 < hit["fraction"] < 1, face == 136)
                self.assertEqual(hit["triangleUV"][1] == 0, face == 136)

        local = result["finiteInPaddedStrips"]
        self.assertEqual((local["planeCount"], local["points"], local["chords"], local["repeatedXZ"]),
                         (759, 283, 268, 69))
        self.assertEqual((len(local["legs"]), len(local["supportFaces"]), local["distinctXYZ"]), (13, 20, 207))
        self.assertEqual(local["xRange"], [7224.68310546875, 7327.4609375])
        self.assertAlmostEqual(local["nearestTipXZ"]["distance"], 3.7114030794)
        self.assertAlmostEqual(local["nearestExitXZ"]["distance"], 19.0114689432)
        self.assertEqual([(s["points"], s["chords"]) for s in local["byStrip"]], [(49, 45), (33, 29), (201, 194)])
        self.assertEqual({k: (v["points"], v["chords"]) for k, v in local["byCohort"].items()},
                         {"offline-historical-export": (51, 49), "halted": (106, 100),
                          "withheld-without-zone-context": (126, 119)})
        self.assertEqual((local["rawInteriorKnots"], local["additionalSupportKnots"]), (55, 140))
        for key in ("belowLower", "aboveUpper", "chordsBelowLower", "chordsAboveUpper",
                    "interiorOnlyBelow", "interiorOnlyAbove"):
            self.assertEqual(local[key], 0)
        self.assertAlmostEqual(local["minMinusLower"], .00080970754)
        self.assertAlmostEqual(local["maxMinusUpper"], -.01241116238)
        low = local["lowestChord"]
        self.assertEqual((low["leg"], low["start"], low["end"]), ("219f21dc-3", 12, 13))
        self.assertAlmostEqual(low["fraction"], .12023354)
        self.assertAlmostEqual(low["difference"], .000308368949)
        self.assertTrue(all(r["clear"] for r in low["roundedHorizontal"].values()))

        exit_case = result["exitHistoryControl"]
        self.assertTrue(exit_case["STOP"] and exit_case["floorProof"]["STOP"])
        self.assertFalse(exit_case["navigationQualified"] or exit_case["executionEligible"])
        self.assertAlmostEqual(exit_case["courseHalfWidth"], 1.011)
        self.assertAlmostEqual(exit_case["diagnosticHalfWidth"], 1.562)
        self.assertGreater(exit_case["absLateralRange"][0], exit_case["courseHalfWidth"])
        self.assertLess(exit_case["absLateralRange"][1], exit_case["diagnosticHalfWidth"])
        self.assertGreater(exit_case["floorProof"]["plannerGap"], 0)
        self.assertEqual(exit_case["floorProof"]["localPlanes"], 759)
        self.assertEqual(set(exit_case["legs"]), {"ff467d29-1", "40ffe18b-4"})
        east, west = (exit_case["legs"][name] for name in ("ff467d29-1", "40ffe18b-4"))
        self.assertEqual((east["cohort"], west["cohort"]), ("offline-historical-export", "halted"))
        for leg in (east, west):
            self.assertEqual((leg["points"], leg["chords"]), (24, 23))
            self.assertEqual(leg["heights"]["belowResolvedMin"], 0)
            self.assertLess(leg["maxMinusUpper"], 0)
            self.assertEqual(leg["player1182"]["roundedHorizontal"]["chords"]["unresolved"], 0)
            self.assertEqual(leg["planner"]["nominal"]["chords"]["unresolved"], 0)
            self.assertEqual(leg["planner"]["both"]["chords"]["unresolved"], 23)
        self.assertEqual(east["chordsBelow"], [])
        self.assertEqual([r["start"] for r in west["chordsBelow"]], [23, 39])
        self.assertEqual(west["planner"]["horizontal"]["chords"]["unresolved"], 1)
        witness = exit_case["plannerWitness"]
        self.assertEqual((witness["start"], witness["end"], witness["faces"]), (23, 24, [147, 144]))
        self.assertTrue(witness["modeledOverlapProved"])
        self.assertAlmostEqual(witness["gap"], -.000553922485)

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
