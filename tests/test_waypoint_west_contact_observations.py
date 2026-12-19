"""Synthetic checks for offline West tangent observations."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import waypoint_west_contact_observations as west


class WestContactTests(unittest.TestCase):
    def setUp(self):
        self.ident = dict(processId=7, processStartUtcTicks=123, executableSha256="AB"*32)
        self.owner = dict(identity=dict(self.ident, executablePath="mock"), computerName="LEGION",
                          playerUnitKey=99)

    def test_exact_owner_and_per_trace_player(self):
        target = dict(self.ident, executablePath="mock", processStartUtcTicks="123", hostName="LEGION")
        west._bind(target, self.owner)
        for key, value in dict(executablePath="other", hostName="other", processId=8,
                               processStartUtcTicks="124", executableSha256="BA"*32).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                west._bind({**target, key: value}, self.owner)
        rows = [dict(unitKey="99", phase=p) for p in ("held", "settling")]
        pulse = dict(self.ident, machine="LEGION", keys=["w"], xyzTrace=dict(samples=rows))
        self.assertEqual(west._trace(pulse, self.owner), rows)
        for key, value in dict(machine="other", keys=["s"], processId=9,
                               processStartUtcTicks=125, executableSha256="CD"*32).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                west._trace({**pulse, key: value}, self.owner)
        rows[-1]["unitKey"] = "98"
        with self.assertRaises(ValueError):
            west._trace(pulse, self.owner)

    def test_held_shortfall_distinct_from_settled_and_adjacent_pulses(self):
        mesh = [[(-2., 0., -2.), (-2., 0., 4.), (4., 0., -2.)]]

        def row(y, phase, pulse):
            return dict(xyz=(0., y, 0.), phase=phase, pulse=pulse, stage="first")

        held = row(.05, "held", 2)
        result = west._summarize(mesh, .25, [row(.055, "held", 1), held, held,
                                            row(.055, "settling", 2), row(.055, "settled", None)])
        self.assertEqual(result["distinctXYZ"], 2)
        self.assertEqual(result["nonpositiveXYZ"], 1)
        self.assertEqual(result["phases"]["held"]["nonpositiveXYZ"], 1)
        self.assertEqual(result["phases"]["settled"]["nonpositiveXYZ"], 0)
        self.assertAlmostEqual(result["maximumShortfallY"], .000001)
        self.assertEqual([r["pulse"] for r in result["adjacentSamples"]], [2])

    def test_slope_and_single_precision_restore(self):
        xyz = west._xyz(dict(x=7135.8145, y=871.057, z=3081.3064))
        self.assertEqual(xyz, (7135.814453125, 871.0570068359375, 3081.306396484375))
        mesh = [[(7136., 871.0531616210938, 3080.), (7134., 870.9531860351562, 3082.),
                 (7136., 870.9873657226562, 3082.)]]
        point = dict(xyz=xyz, phase="held", stage="stage-leg09", pulse=3)
        result = west._summarize(mesh, .25, [point])
        self.assertAlmostEqual(result["maximumShortfallY"], .00021313343040674226, places=10)
        self.assertAlmostEqual(result["lowest"]["gradeDegrees"], 2.1231004594485383)
        self.assertEqual(result["lowest"]["feature"], "face")
        cell = result["lowest"]["roundingCell"]
        self.assertAlmostEqual(cell["maximumImprovementY"], 3.870576620101929e-5, places=14)
        self.assertTrue(cell["insideGuardedShell"] and cell["insideSerializedTrial"])
        self.assertEqual(cell, west._rounding_cell(xyz, .25, mesh[0][::-1]))
        with self.assertRaises(ValueError):
            west._summarize(mesh, .25, [dict(point, xyz=(0., 0., 0.))])

    def test_rounding_cell_strict_margin_and_distinct_xyz(self):
        # The upper Y cell boundary reaches the serialized margin exactly.
        xyz = west._xyz(dict(x=0., y=.05, z=0.))
        h = xyz[1]+2**-29-west.MARGIN
        face = [(-2., h, -2.), (-2., h, 4.), (4., h, -2.)]
        row = dict(xyz=xyz, phase="held", stage="first", pulse=1)
        r = west._summarize([face], .25, [row, row])
        self.assertEqual(r["float32Rounding"], dict(finiteFaceXYZ=1, serializedTrialMargin=west.MARGIN,
                                                    insideGuardedShellXYZ=1, insideSerializedTrialXYZ=0))
        self.assertGreaterEqual(r["lowest"]["roundingCell"]["maximumImprovementY"], 2**-29)

    def test_rounding_can_cross_a_face_boundary_or_remove_the_shortfall(self):
        face = [(0., 0., -3.), (0., 0., 3.), (4., 0., 0.)]
        self.assertIsNone(west._rounding_cell((0., .03125, 0.), .25, face))
        self.assertIsNone(west._rounding_cell((1., .05, 0.), .25, face))  # not binary32
        # At 870 the half-ULP in Y alone is larger than this shortfall.
        raised = [(x, 870.-west.SHELL+1e-5, z) for x, _, z in face]
        cell = west._rounding_cell((1., 870., 0.), .25, raised)
        self.assertFalse(cell["insideGuardedShell"] or cell["insideSerializedTrial"])

    def test_missing_pin_stops(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()) as output:
            self.assertEqual(west.main([folder]), 2)
            result = json.loads(output.getvalue())
        self.assertTrue(result["STOP"])
        self.assertFalse(result["movementAuthorized"] or result["contactResponseVerified"]
                         or result["liveBridgeObserved"] or result["executionEligible"])


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"


@unittest.skipUnless((ROOT/"navigation-live-02/audit-fence01.json").is_file()
                     and (ROOT/west.support.OWNER/"report.json").is_file(), "LEGION West archive unavailable")
class RetainedWestTests(unittest.TestCase):
    def test_four_shortfalls_remain_after_rounding_without_a_contact_claim(self):
        report = west.review(ROOT)
        self.assertEqual(report["nonpositiveXYZ"], 5)
        self.assertEqual(report["float32Rounding"], dict(finiteFaceXYZ=5, serializedTrialMargin=west.MARGIN,
                                                         insideGuardedShellXYZ=4, insideSerializedTrialXYZ=4))
        self.assertEqual(report["lowest"]["face"], 10443)
        self.assertTrue(report["STOP"])
        self.assertFalse(report["contactResponseVerified"] or report["movementAuthorized"])


if __name__ == "__main__":
    unittest.main()
