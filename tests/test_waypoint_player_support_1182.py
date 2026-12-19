"""Pure geometry controls and optional local stationary record replay."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import waypoint_player_support_1182 as support, waypoint_watch_checkpoint as checkpoint

ARCHIVE = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
JOINT = ARCHIVE/"bridge-variant/player-1182-03"
JOINT_PIN = "DCB764F60E9C832F1E36731BE801A50D3ADB87FC9CE535340033A9685A4FB92A"
ROOT = [7164.19189453125, 871.771484375, 3075.890625]
POINT = dict(pointXYZ=[7164.19189453125, 871.7664794921875, 3075.88916015625],
             normalXYZ=[-0., 0.9999861717224121, 0.005279467906802893],
             shapeKeyB=65789, storedDistanceOrCastFraction=.005021333694458008)
FACE = [(7166., 871.7266845703125, 3074.), (7164., 871.7161865234375, 3076.),
        (7166., 871.7161865234375, 3076.)]


class PlayerSupportTests(unittest.TestCase):
    def test_bypass_requires_an_exclusive_joint_sample(self):
        for choice in (True, 1, 0, "yes", None):
            with self.subTest(choice=choice), self.assertRaisesRegex(ValueError, "west-bypass-requires-joint"):
                support.review(ARCHIVE, west_bypass=choice)
        with patch.object(support, "load", side_effect=AssertionError):
            for extra in ([], ["--sample-dir", "missing", "--sample-sha256", "AA"*32, "--seam"]):
                with redirect_stdout(StringIO()) as out:
                    self.assertEqual(support.main(["unused", "--west-bypass", *extra]), 2)
                self.assertTrue(json.loads(out.getvalue())["STOP"])

    def test_bypass_anchor_requires_one_wide_station_within_the_arrival_window(self):
        row = dict(mode="seam", index=4, origin=[0., 2., 0.])
        with patch.object(checkpoint, "checkpoints", return_value=[row]) as stations:
            anchor = support._bypass_anchor(ARCHIVE, [.30, 2., 0.])
            stations.assert_called_once_with(ARCHIVE, west_bypass=True)
            self.assertEqual((anchor["seamGoal"], anchor["distanceXZ"]), (3, .30))
            for pos in ([.30001, 2., 0.], [.05, 2.51, 0.]):
                with self.assertRaises(ValueError):
                    support._bypass_anchor(ARCHIVE, pos)
            for bad in ([row, row], [dict(row, index=1)], [dict(row, mode="watch", index=12)]):
                stations.return_value = bad
                with self.assertRaises(ValueError):
                    support._bypass_anchor(ARCHIVE, row["origin"])

    @unittest.skipUnless((ARCHIVE/"seam-wide-01/terrain.obj").exists() and (ARCHIVE/support.DIAGNOSTIC).exists(),
                         "local wide diagnostic terrain absent")
    def test_bypass_station_geometry_without_claiming_a_capture(self):
        mesh, _ = support.read_mesh(ARCHIVE/"seam-wide-01/terrain.obj", support.seam_reference.WIDE_FLOOR)
        reference, count = support._seam_projection(ARCHIVE, mesh, west_bypass=True)
        self.assertEqual(count, 392)
        self.assertEqual(reference[846], mesh[335])
        for wrong, wide in ((mesh, False), (mesh+[mesh[335]], True)):
            with self.assertRaisesRegex(ValueError, "seam-overlap"):
                support._seam_projection(ARCHIVE, wrong, west_bypass=wide)
        rows = checkpoint.checkpoints(ARCHIVE, west_bypass=True)
        for index, face, angle in ((3, 333, 4.526853468), (6, 315, 2.666609210)):
            # Offset the nominal checkpoint to exercise the .30 disk. A synthetic
            # vertical normal deliberately disagrees with the actual slope.
            x, y, z = rows[index]["goalXYZ"]
            xyz = [x+.10, y, z]
            point = dict(pointXYZ=xyz, normalXYZ=[0., 1., 0.], storedDistanceOrCastFraction=.01, shapeKeyB=0)
            capsule = dict(radius=.25, height=2.2, shapeSha256="A"*64, lowerCenterLocalXYZ=[0., .25, 0.],
                           upperCenterLocalXYZ=[0., 1.95, 0.], lowerCenterWorldXYZ=[xyz[0], y+.25, z])
            report = dict(jointSupportCandidate={}, reader=dict(sha256="B"*64), retainedAcquisitionFiles=[],
                          storedManifoldRootCandidates=dict(pointsSha256="C"*64))
            with patch.object(support, "load", return_value=(report, "D"*64)), \
                    patch.object(support, "_capture", return_value=(xyz, point, capsule, [], {})) as capture:
                result = support.review(ARCHIVE, sample_dir=ARCHIVE, sample_sha256="D"*64, west_bypass=True)
            capture.assert_called_once_with(ARCHIVE, report, joint=True)
            self.assertTrue(result["westBypass"] and result["STOP"] and result["sameSourceTerrain"])
            self.assertFalse(result["executionEligible"] or result["currentFrameContactQualified"])
            self.assertEqual(result["seamSha256"], support.seam_reference.WIDE_FLOOR)
            self.assertEqual(result["bypassCheckpoint"]["seamGoal"], index)
            self.assertAlmostEqual(result["bypassCheckpoint"]["distanceXZ"], .1)
            values = result["comparison"]
            self.assertEqual((values["seamFaceIndex"], values["tangentSeamFaceIndex"]), (face, face))
            self.assertAlmostEqual(values["gradeDegrees"], angle)
            self.assertAlmostEqual(values["normalErrorDegrees"], angle)
            self.assertGreater(values["rootMinusMeasuredRadiusY"], values["rootMinusPlannerY"])
        with self.assertRaisesRegex(ValueError, "unsupported-or-ambiguous-face"):
            support._measure(rows[2]["goalXYZ"], point, .25, reference, mesh, diagnostic=True)
        if (JOINT/"report.json").exists():
            with self.assertRaisesRegex(ValueError, "west-bypass-anchor"):
                support.review(ARCHIVE, sample_dir=JOINT, sample_sha256=JOINT_PIN, west_bypass=True)

    def test_seam_explicit_joint_only_and_no_default_fallback(self):
        with self.assertRaisesRegex(ValueError, "seam-requires-joint"):
            support.review(ARCHIVE, seam=True)
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(support.main([str(ARCHIVE), "--seam"]), 2)
        self.assertTrue(json.loads(output.getvalue())["STOP"])
        if (JOINT/"report.json").exists() and (ARCHIVE/support.DIAGNOSTIC).exists():
            # The retained stationary West root lies outside the alternate export.
            with self.assertRaisesRegex(ValueError, "unsupported-or-ambiguous-face"):
                support.review(ARCHIVE, sample_dir=JOINT, sample_sha256=JOINT_PIN, seam=True)

    def test_seam_projection_requires_pinned_bytes(self):
        with TemporaryDirectory() as root:
            path = Path(root)/support.DIAGNOSTIC
            path.parent.mkdir()
            path.write_text("# unrelated source\n")
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                support._seam_projection(Path(root), [])

    def test_seam_shared_edge_or_competing_tangent_cannot_resolve_a_single_face(self):
        first = [(0., 0., 0.), (1., 0., 0.), (0., 0., 1.)]
        second = [(0., 0., 1.), (1., 0., 0.), (1., 1., 1.)]
        mesh = [first, second]
        for coord, reason in ((.5, "ambiguous-face"), (.49, "seam-tangent")):
            with self.subTest(coord=coord), self.assertRaisesRegex(ValueError, reason):
                support._measure([coord, .06, coord], dict(POINT, pointXYZ=[coord, .05, coord]),
                                 .25, mesh, mesh, diagnostic=True)

    @unittest.skipUnless((ARCHIVE/support.DIAGNOSTIC).exists() and (ARCHIVE/"seam-01/terrain.obj").exists(),
                         "local paired terrain absent")
    def test_seam_geometry_at_fourth_goal_without_a_contact_capture(self):
        seam, _ = support.read_mesh(ARCHIVE/"seam-01/terrain.obj", support.seam_reference.FLOOR)
        reference, n = support._seam_projection(ARCHIVE, seam)
        self.assertEqual(n, 280)
        self.assertEqual(reference[3001], seam[255])
        with self.assertRaisesRegex(ValueError, "seam-overlap"):
            support._seam_projection(ARCHIVE, seam+[seam[255]])
        # Geometry only. The synthetic vertical normal should disagree with the grade.
        xyz = [7171.45, 871., 3068.8125]
        point = dict(pointXYZ=xyz, normalXYZ=[0., 1., 0.], storedDistanceOrCastFraction=0., shapeKeyB=0)
        result = support._measure(xyz, point, .25, reference, seam, diagnostic=True)
        self.assertNotIn("westFaceIndex", result)
        self.assertEqual((result["diagnosticFaceIndex"], result["seamFaceIndex"]), (3001, 255))
        self.assertAlmostEqual(result["gradeDegrees"], 10.06827, places=5)
        self.assertAlmostEqual(result["normalErrorDegrees"], result["gradeDegrees"])

    def test_explicit_sample_requires_both_arguments_and_no_old_style_downgrade(self):
        for args in (["--sample-dir", "unused"], ["--sample-sha256", support.REPORT]):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(support.main(["unused", *args]), 2)
            self.assertTrue(json.loads(output.getvalue())["STOP"])
        with self.assertRaisesRegex(ValueError, "sample-pair"):
            support.review(ARCHIVE, sample_dir=ARCHIVE/support.OWNER)
        if (ARCHIVE/support.OWNER/"report.json").exists():
            with self.assertRaisesRegex(ValueError, "missing-joint-support"):
                support.review(ARCHIVE, sample_dir=ARCHIVE/support.OWNER, sample_sha256=support.REPORT)

    def test_joint_loop_bound_and_utc_request_agreement(self):
        start = "2026-12-19T00:00:00.0000001Z"
        end = "2026-12-19T00:00:00.1020001Z"
        doc = dict(startedAtUtc=start, completedAtUtc=end, source=dict(requestSha256="AB"*32))
        summary = dict(status="complete", chunkCount=7, successfulChunkCount=7,
                       startedAtUtc=start, completedAtUtc=end, requestSha256="AB"*32,
                       readElapsedMilliseconds=100, readCompletedAtUtc=end)

        def loop(**kwargs):
            return support._loop(doc, dict(stdout=json.dumps({**summary, **kwargs})))

        self.assertEqual(loop()["readElapsedMilliseconds"], 100)
        for changes in (dict(readElapsedMilliseconds=100.01), dict(readElapsedMilliseconds=0),
                        dict(readElapsedMilliseconds=99.99), dict(readElapsedMilliseconds=True),
                        dict(readCompletedAtUtc=start), dict(readCompletedAtUtc="2026-12-19T00:00:00.1020002Z"),
                        dict(startedAtUtc=end), dict(completedAtUtc=start), dict(requestSha256="BA"*32),
                        dict(status="partial"), dict(chunkCount=8), dict(successfulChunkCount=6)):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "joint-read-window"):
                loop(**changes)

    def test_joint_semantics_recheck_every_range_in_both_brackets(self):
        addresses = dict(proxy=1024, component=2048, phantom=3072, shape=4096, cached=5120, points=6144)
        original = {1024: bytes(152), 2048+224: bytes(8), 3072+32: bytes(8), 3072+240: bytes(64),
                    4096: bytes(80), 5120: bytes(272), 6144: bytes(64)}

        def changed(index, address, offset):
            samples = [dict(original) for _ in range(4)]
            row = samples[index]
            if offset is None:
                del row[address]
            else:
                data = bytearray(row[address])
                data[offset] = 1
                row[address] = bytes(data)
            support._verify_joint(samples, **addresses)

        # Do not require unrelated proxy and position state to be static.
        changed(1, 1024, 8)
        changed(2, 5120, 84)
        for index in range(4):
            for address, offset in ((1024, 0), (1024, 64), (1024, 151), (2048+224, 0),
                                    (3072+32, 7), (3072+240, 63), (4096, 24), (5120, 0),
                                    (5120, 16), (5120, 83), (6144, 63), (6144, None)):
                with self.subTest(index=index, address=address, offset=offset), self.assertRaises(ValueError):
                    changed(index, address, offset)

    def test_observed_point_matches_only_after_final_rounding(self):
        value = support._measure(ROOT, POINT, .25, [FACE], [FACE])
        self.assertNotEqual(value["predictedPointXYZ"], POINT["pointXYZ"])
        self.assertAlmostEqual(value["residual"], .00011916972322)
        self.assertEqual(value["predictedPointFloat32XYZ"], POINT["pointXYZ"])
        self.assertTrue(value["float32MatchesStoredPoint"])
        self.assertAlmostEqual(value["storedPointSignedPlaneOffset"], .049710483)
        self.assertAlmostEqual(value["normalErrorDegrees"], .001748474)
        self.assertAlmostEqual(value["rootAboveTrialTangentY"], .0047196068)
        self.assertAlmostEqual(value["rootMinusPlannerY"], -.0052831484)

    def test_telemetry_and_planner_radii_yield_visible_mismatch(self):
        for radius, steps in ((.474999994, -4), (.50, -5)):
            result = support._measure(ROOT, POINT, radius, [FACE], [FACE])
            self.assertFalse(result["float32MatchesStoredPoint"])
            self.assertEqual(result["float32MinusStoredXYZ"][2], steps/4096)

    def test_signed_offset_survives_winding_and_point_below_plane(self):
        reversed_face = list(reversed(FACE))
        point = dict(POINT, pointXYZ=[ROOT[0], 871.70, ROOT[2]])
        result = support._measure(ROOT, point, .25, [reversed_face], [reversed_face])
        self.assertFalse(result["float32MatchesStoredPoint"])
        self.assertAlmostEqual(result["storedPointSignedPlaneOffset"], -.0167604)
        self.assertGreater(result["terrainNormalXYZ"][1], 0)

    def test_different_ambiguous_or_missing_support_and_bad_normal_rejected(self):
        lifted = [(x, y+.01, z) for x, y, z in FACE]
        for mesh in ([], [FACE, FACE], [lifted]):
            with self.assertRaises(ValueError):
                support._measure(ROOT, POINT, .25, mesh, [FACE])
        for normal in ([0., 0., 0.], [0., -1., 0.], [0., 1., float("nan")]):
            with self.assertRaisesRegex(ValueError, "invalid-support"):
                support._measure(ROOT, dict(POINT, normalXYZ=normal), .25, [FACE], [FACE])

    def test_unpinned_report_rejected_even_with_complete_status(self):
        with TemporaryDirectory() as root:
            owner = Path(root)/support.OWNER
            owner.mkdir(parents=True)
            (owner/"report.json").write_text('{"status":"complete","STOP":true}', encoding="utf8")
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                support.review(root)
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(support.main([root]), 2)
            result = json.loads(output.getvalue())
            self.assertTrue(result["STOP"])
            self.assertFalse(result["executionEligible"])

    @unittest.skipUnless((ARCHIVE/support.OWNER/"report.json").exists(), "local 1182 archive absent")
    def test_pinned_report_raw_snapshots_and_both_meshes(self):
        result = support.review(ARCHIVE)
        self.assertEqual(result["retainedFileCount"], 76)
        self.assertEqual(result["capsule"]["radius"], .25)
        self.assertAlmostEqual(result["capsule"]["height"], 2.20000004768)
        self.assertEqual(result["comparison"]["westFaceIndex"], 10927)
        self.assertEqual(result["comparison"]["seamFaceIndex"], 23)
        self.assertTrue(result["comparison"]["float32MatchesStoredPoint"])
        self.assertTrue(result["STOP"])
        for key in ("navigationQualified", "executionEligible", "currentFrameContactQualified",
                    "manifoldFreshnessVerified", "storedScalarMeaningVerified", "sourceObjectJoined",
                    "worldCollisionVerified", "physicalBlockingQualified", "sampledSimultaneously"):
            self.assertIs(result[key], False)

    @unittest.skipUnless((JOINT/"report.json").exists() and (ARCHIVE/support.OWNER/"report.json").exists(),
                         "local stationary comparisons absent")
    def test_joint_projection_uses_outer_and_nested_reads(self):
        actual = support.review(ARCHIVE, sample_dir=JOINT, sample_sha256=JOINT_PIN)
        baseline = support.review(ARCHIVE)
        self.assertNotIn("jointRead", baseline)
        self.assertEqual(actual["comparison"], baseline["comparison"])
        self.assertEqual(actual["pointsSha256"], baseline["pointsSha256"])
        self.assertEqual(actual["reportSha256"], JOINT_PIN)
        self.assertTrue(actual["STOP"])
        self.assertFalse(actual["sampledSimultaneously"] or actual["currentFrameContactQualified"])
        reads = actual["jointRead"]
        self.assertFalse(reads["sampledSimultaneously"])
        self.assertEqual(reads["rangesPerSnapshot"], 7)
        self.assertEqual(reads["maxReadLoopMilliseconds"], max(w["readElapsedMilliseconds"]
                                                             for w in reads["windows"]))
        with self.assertRaisesRegex(ValueError, "sha-mismatch"):
            support.review(ARCHIVE, sample_dir=JOINT, sample_sha256="AB"*32)

    @unittest.skipUnless((JOINT/"report.json").exists(), "local joint 1182 archive absent")
    def test_joint_checks_summary_and_player_against_retained_inputs(self):
        report, _ = support.load(JOINT/"report.json", JOINT_PIN)
        joint = report["jointSupportCandidate"]
        with self.assertRaisesRegex(ValueError, "joint-player"):
            support._capture(JOINT, dict(report, playerUnitKey=report["playerUnitKey"]+1), joint=True)
        for change in (dict(sampledSimultaneously=True), dict(maxReadLoopMilliseconds=1.),
                       dict(rangesPerSnapshot=6), dict(readLoopMilliseconds=joint["readLoopMilliseconds"][::-1])):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "joint-summary"):
                support._capture(JOINT, dict(report, jointSupportCandidate=dict(joint, **change)), joint=True)

    @unittest.skipUnless((ARCHIVE/support.OWNER/"report.json").exists(), "local 1182 archive absent")
    def test_rechecks_both_raw_brackets_independently_of_summary(self):
        original = support.load

        def changed(path, pin):
            value, sha = original(path, pin)
            if path.name == "stored-manifold-points-after.snapshot.json":
                value["chunks"][0]["bytesRead"] -= 1
            return value, sha

        with patch.object(support, "load", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "chunk"):
                support.review(ARCHIVE)


if __name__ == "__main__":
    unittest.main()
