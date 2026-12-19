"""Archived contact-fit controls; no live reader, desktop or agent."""
import base64
import hashlib
from pathlib import Path
import tempfile
import unittest

from scripts import waypoint_bridge_contact_fit as fit


def shelf(y):
    return [(-3., y, -3.), (3., y, -3.), (0., y, 3.)]


class ContactFitTests(unittest.TestCase):
    def test_wall_and_floor_measurements_do_not_conflate_radius_with_margin(self):
        wall = [(0., -3., -3.), (0., 3., -3.), (0., 0., 3.)]
        point = [fit.MARGIN, .25, 0.]
        root = [fit.MARGIN+.25+.005, 0., 0.]
        for face in (wall, wall[::-1]):
            result = fit.fit(root, point, (1., 0., 0.), .005, face)
            self.assertAlmostEqual(result["inferredRadius"], .25)
            self.assertAlmostEqual(result["centerResidual025"], 0.)
            self.assertAlmostEqual(result["centerResidual050"], .25*2**.5)
            self.assertAlmostEqual(result["minusSerializedMargin"], 0.)
        flat = fit.fit([0., .055, 0.], [0., .05, 0.], [0., 1., 0.], .005, shelf(0.))
        self.assertIsNone(flat["inferredRadius"])
        self.assertEqual(flat["centerResidual050"], flat["centerResidual025"])

    def test_rejects_wrong_finite_triangle_and_invalid_normal(self):
        for point, normal in (([0., .05, 4.], [0., 1., 0.]), ([0., .05, 0.], [0., 0., 0.])):
            with self.assertRaises(ValueError):
                fit.fit([0., 0., 0.], point, normal, .005, shelf(0.))

    def test_upper_feature_chosen_independently_of_root_y(self):
        deck = {7: shelf(0.), 6: shelf(1.)}
        for radius in (.25, .50):
            for y in (0., 1.1):
                gap, face, feature = fit.residual([0., y, 0.], deck, radius)
                self.assertEqual((face, feature), (6, "face"))
                self.assertAlmostEqual(gap, y-1.-fit.MARGIN)

    def test_full_height_exposes_overhang_and_still_checks_lower_cap(self):
        path = [(0., 0., 0.), (.1, 0., 0.)]
        short = fit.sweep_track(path, [shelf(2.45)], horizontal_error=fit.XZ,
                                height_error=fit.Y, tracking_error=fit.OBSTACLE_SHELL)
        self.assertTrue(short["suppliedSurfaceMarginProved"])
        for y in (2.45, -.4):
            result = fit._height_check({"test": path}, [shelf(y)])
            self.assertFalse(result["representedMarginProved"])

    def test_archive_and_defined_slot_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            document = Path(tmp)/"test.json"
            document.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                fit._read(document, "0"*64)
        raw = bytes(range(64))
        ref = dict(primaryRawBase64=base64.b64encode(raw), primaryCount=1,
                   primarySha256=hashlib.sha256(raw).hexdigest().upper())
        self.assertEqual(fit._slots(ref, "primary"), [raw[:44]+raw[48:60]])
        for invalid in (dict(primaryCount=2), dict(primaryCount=True), dict(primarySha256="0"*64),
                        dict(primaryRawBase64=base64.b64encode(raw[::-1]))):
            with self.assertRaises(ValueError):
                fit._slots({**ref, **invalid}, "primary")


ART = Path(__file__).resolve().parents[1]/"artifacts"
ROOT = ART/"patch-recovery"/"patch-20261219-01"
WORLD = ART.parents[1]/"RiftWorld"/"artifacts"


@unittest.skipUnless((WORLD/"p0-legion-watch-guarded-step-20261122-live-r1-capture.json").is_file()
                     and (ROOT/"bridge-replay-01/summary.json").is_file(), "optional LEGION archives unavailable")
class LocalContactFitTests(unittest.TestCase):
    def test_archived_1179_refreshes_and_bridge_samples(self):
        result = fit.review(ROOT, WORLD)
        self.assertTrue(result["STOP"])
        for field in ("contactResponseVerified", "navigationQualified", "inputSent",
                      "executionEligible", "worldCollisionVerified", "measuredHeight"):
            self.assertFalse(result[field])
        contacts = [c for entry in result["placement223"] for c in entry["contacts"]]
        self.assertEqual([c["face"] for c in contacts], [193, 90, 202])
        for contact in contacts:
            self.assertLess(abs(contact["minusSerializedMargin"]), .00015)
            self.assertLess(contact["centerResidual025"], .00018)
            self.assertLess(contact["normalErrorDegrees"], .0025)
        self.assertGreater(contacts[1]["centerResidual050"], .34)
        self.assertGreater(contacts[2]["centerResidual050"], .07)
        self.assertEqual(result["processCounts"], dict(sameProcess=335, differentProcess=331))
        trial = result["bridgeObservedMinusTrialTangentY"]
        self.assertEqual(trial["count"], 666)
        self.assertEqual(trial["features"], dict(face=642, edge=24))
        self.assertAlmostEqual(trial["minimum"], .0007766412)
        self.assertAlmostEqual(result["bridgeObservedMinusPlannerTangentY"]["minimum"], .0004742589)
        self.assertEqual(result["repeatedXYZ"]["count"], 12)
        self.assertEqual(result["trialNonpositiveIfLoweredByY"], 582)
        envelope = result["tallerObstacleEnvelope"]
        self.assertEqual(envelope["obstacleFaces"], 714)
        self.assertEqual(envelope["historical"]["tracks"], 17)
        self.assertTrue(envelope["historical"]["representedMarginProved"])
        self.assertNotIn("simulated", envelope)
