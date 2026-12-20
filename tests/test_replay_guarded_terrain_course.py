"""Offline course checks with synthetic joins and optional retained LEGION captures."""
import json
from itertools import product
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from scripts import replay_guarded_terrain_course as audit

NAV = audit.wp.ROOT/"artifacts/patch-recovery/patch-20261219-01/navigation-live-02"


def stage(i, x, goal, bearing, yaw, *, owner="observer"):
    start = audit.wp.Snapshot(audit.Position(x, 0., 0.), bearing, i*10., f"s{i}")
    end = audit.wp.Snapshot(audit.Position(goal, 0., 0.), yaw, i*10.+1, f"e{i}")
    row = dict(pulses=1, handoffsRecorded=False, laneTurnDamping=None, turnRequests=[],
               turnTravelDegrees=abs(audit.wp.heading_error(yaw, bearing)),
               maxHeightBound=.01, maxLateral=.1, arrivalErrorXZ=.01, minimumObstacleXZ=.7,
               floorLower=.3, traces=[] if x == goal else [dict(
                   pathXZ=abs(goal-x), heldIntermediate=2, sampleCount=8, maxSlopeDegrees=3.,
                   captureAttempts=[1, 1, 2, 3, 1, 1, 1, 1],
                   maxCrossTrack=.01, maxHeightBound=.02, maxLateral=.2)])
    return row, (owner,), [start, end], i*10, i*10+2


class DispatchPoseTests(unittest.TestCase):
    def test_stationary_watch_keeps_the_stage_kind_and_original_request(self):
        for goal, field, other in ((None, "postTurnWatch", "postArrivalWatch"),
                                  ({}, "postArrivalWatch", "postTurnWatch")):
            start = dict(goal=goal)
            self.assertEqual(audit._stage_watch(start, dict(movement={})), (field, None))
            marker = dict(seconds=1, nativeChecks=2)
            request = field+"Seconds"
            start[request] = 24
            review = dict(movement={request: 24}, motionFinish={field: marker})
            self.assertEqual(audit._stage_watch(start, review), (field, dict(marker, requestedSeconds=24)))
            self.assertNotIn("requestedSeconds", marker)
            for altered in (dict(motionFinish={other: marker}), dict(motionFinish={field: marker, other: marker}),
                            dict(movement={request: 23}), dict(movement={}), dict(motionFinish={})):
                with self.subTest(field=field, altered=altered), self.assertRaisesRegex(ValueError, "stage watch"):
                    audit._stage_watch(start, dict(review, **altered))
            with self.assertRaisesRegex(ValueError, "stage watch"):
                audit._stage_watch(dict(start, goal=None if goal is not None else {}), review)

    def test_extra_watch_checks_cannot_replace_the_post_settle_idle(self):
        def stamp(second):
            return f"2026-12-20T00:00:{second:02d}+00:00"

        doc = dict(inputs=[dict(receipt=dict(sampledAtUtc=stamp(i))) for i in (1, 3, 4, 6, 7, 8, 9)])
        windows = [(0, audit.ticks(stamp(i))) for i in (1, 2, 5)]
        args = doc, 1, audit.ticks(stamp(2)), windows
        watch = dict(seconds=1, nativeChecks=2)
        self.assertEqual(len(audit._stage_idle_checks(*args, watch)), 7)
        for absent in (None, dict(seconds=0, nativeChecks=0)):
            with self.assertRaisesRegex(ValueError, "stage time bracket"):
                audit._stage_idle_checks(*args, absent)
        windows[-1] = (0, audit.ticks(stamp(6)))
        with self.assertRaisesRegex(ValueError, "stage time bracket"):
            audit._stage_idle_checks(*args, watch)

    def test_dispatch_reconstructs_each_planned_pose_and_selection_window(self):
        poses = [audit.wp.Snapshot(audit.Position(float(i), 0., 0.), 0., i+.1, str(i))
                 for i in range(6)]
        for goal, first in ((None, 1), ({}, 2)):
            start = dict(goal=goal, positionInterlock=True)
            rows = [dict(expectedPosition=dict(x=float(i), y=0., z=0.), luaSelectedAt=i+.2)
                    for i in (first, first+1)]
            motion = dict(positionInterlock=True, posesSha256="A"*64, deliveries=rows)
            audit._dispatch_poses(start, motion, poses, "A"*64)
            with self.assertRaisesRegex(ValueError, "changed dispatch pose sources"):
                audit._dispatch_poses(start, motion, poses, "B"*64)
            with self.assertRaisesRegex(ValueError, "unexpected position handoffs"):
                audit._dispatch_poses(dict(goal=goal), motion, poses, "A"*64)
            for change in (dict(expectedPosition=rows[0]["expectedPosition"]),
                           dict(luaSelectedAt=first+1.), dict(luaSelectedAt=first+2.1)):
                mixed = dict(motion, deliveries=[rows[0], dict(rows[1], **change)])
                with self.subTest(goal=goal, change=change), self.assertRaises(ValueError):
                    audit._dispatch_poses(start, mixed, poses, "A"*64)


class SteeringTests(unittest.TestCase):
    def setUp(self):
        # The fresh run_leg start shifted 4 cm from the saved anchor, making
        # the actual target zero degrees instead of the reviewed 1.146 degrees.
        self.start = dict(goal=dict(x=.04, y=0., z=2.), heading=1.14576,
                          laneTurnDamping=True, terrain=dict(bearing=3.))

    def audit(self, bearings, holds):
        poses = [audit.wp.Snapshot(audit.Position(.04, 0., 0.), b, i, str(i))
                 for i, b in enumerate([7., 7., *bearings, *([bearings[-1]]*4)])]
        actions = [dict(keys=["d"], holdMilliseconds=h) for h in holds] + [dict(keys=["w"])]
        return audit._steering(self.start, poses, actions, dict(a=.17, d=-.17))

    def test_fresh_origin_and_only_first_turn_shortened(self):
        result = self.audit([7., 5., 1.], [27, 24])
        self.assertEqual([r["nominalHoldMs"] for r in result], [35, 24])
        self.assertEqual([r["shortenedMs"] for r in result], [8, 0])
        self.assertEqual(result[0]["targetDegrees"], 0)
        for holds in ([35, 24], [27, 20], [26, 24], [27., 24]):
            with self.subTest(holds=holds), self.assertRaisesRegex(ValueError, "request mismatch"):
                self.audit([7., 5., 1.], holds)

    def test_legacy_and_disabled_require_original_request(self):
        del self.start["laneTurnDamping"]
        for _ in range(2):
            self.assertEqual(self.audit([7., 1.], [35])[0]["shortenedMs"], 0)
            with self.assertRaisesRegex(ValueError, "request mismatch"):
                self.audit([7., 1.], [27])
            self.start["laneTurnDamping"] = False

    def test_enabled_does_not_weaken_progress_or_alignment(self):
        self.assertFalse(self.audit([4.], []))
        for bearings, holds in (([4.01], []), ([7., 4.01], [27]), ([7., 6.5], [27]), ([4.], [20])):
            with self.subTest(bearings=bearings), self.assertRaises(ValueError):
                self.audit(bearings, holds)
        for flag in (None, 1, "true"):
            self.start["laneTurnDamping"] = flag
            with self.assertRaisesRegex(ValueError, "invalid lane damping"):
                self.audit([7., 1.], [27])
        self.start.update(goal=None, laneTurnDamping=True)
        with self.assertRaisesRegex(ValueError, "invalid lane damping"):
            self.audit([7., 1.], [27])


class WideSourceTests(unittest.TestCase):
    def setUp(self):
        bounds = {key: dict(referenceSha256=audit.REFS[0][1]) for key in audit.CATEGORIES}
        bounds.update({key: dict(referenceSha256=audit.seam.INDEX) for key in audit.seam.DIRECT})
        self.model = dict(meshSha256=audit.seam.WIDE_FLOOR, wideSeamSha256=audit.seam.WIDE_FLOOR,
                          directSeamSha256=audit.seam.INDEX, obstacleXZ=bounds)
        self.start = dict(terrain=self.model, approach={}, watchCheckpoint=dict(mode="seam", westBypass=True))

    def test_wide_mesh_requires_both_pins_and_the_complete_separate_inventory(self):
        self.assertEqual(audit._stage_source(self.start), "seam-wide")
        for key in ("wideSeamSha256", "meshSha256", "directSeamSha256"):
            with self.subTest(missing=key), patch.dict(self.model), self.assertRaisesRegex(ValueError, "signature"):
                del self.model[key]
                audit._lane_source(self.model)
        for edit in (dict(meshSha256=audit.seam.FLOOR), dict(wideSeamSha256=None),
                     dict(directWatchSha256=audit.watch.INDEX), dict(directWestSha256=audit.PROJECTION)):
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, "signature"):
                audit._lane_source(dict(self.model, **edit))
        bounds = self.model["obstacleXZ"]
        for name in bounds.copy():
            with self.subTest(missing=name), patch.dict(bounds), self.assertRaisesRegex(ValueError, "signature"):
                del bounds[name]
                audit._lane_source(self.model)
            wrong = audit.REFS[1][1] if name in audit.seam.DIRECT else audit.seam.INDEX
            with self.subTest(changed=name), patch.dict(bounds[name], referenceSha256=wrong), self.assertRaises(ValueError):
                audit._lane_source(self.model)

    def test_no_manual_wide_lane_or_wrong_mode_or_narrow_fallback(self):
        for missing in ("watchCheckpoint", "approach"):
            with patch.dict(self.start), self.assertRaisesRegex(ValueError, "bypass checkpoint"):
                del self.start[missing]
                audit._stage_source(self.start)
        for selection in (dict(mode="seam"), dict(mode="seam", seamDetour=True),
                          dict(mode="watch", westBypass=True), dict(mode="west", westBypass=True)):
            with self.subTest(selection=selection), self.assertRaisesRegex(ValueError, "bypass checkpoint"):
                audit._stage_source(dict(self.start, watchCheckpoint=selection))
        del self.model["wideSeamSha256"]
        self.model["meshSha256"] = audit.seam.FLOOR
        self.assertEqual(audit._lane_source(self.model), "seam")
        with self.assertRaisesRegex(ValueError, "bypass checkpoint"):
            audit._stage_source(self.start)
        with self.assertRaisesRegex(ValueError, "bypass checkpoint"):
            audit._stage_source(dict(self.start, terrain=dict(obstacleXZ={})))

    def test_reader_separates_the_two_seam_packages_even_at_the_same_origin(self):
        with patch.object(audit, "TerrainFeedback") as build:
            lane = audit._lane_reader(NAV.parent)
            for source in ("seam", "seam-wide", "seam"):
                lane((7164., 871., 3074.), 90., 2., source)
        narrow, wide = build.call_args_list
        self.assertIs(narrow.kwargs["wide_seam"], False)
        self.assertEqual(wide.args[0], NAV.parent/"seam-wide-01/terrain.obj")
        self.assertIs(wide.kwargs["wide_seam"], True)
        self.assertEqual(wide.kwargs["seam_root"], NAV.parent)
        self.assertIsNone(wide.kwargs["watch_root"])
        self.assertIsNone(wide.kwargs["west_root"])


class CourseJoinTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(audit.wp, "read_waypoints_basis", return_value=({}, audit.BASIS)))

    def test_reversal_and_return_independent_of_leg_count(self):
        rows = [stage(1, 0, 2, 90, 90), stage(2, 2, 2, 90, 180),
                stage(3, 2, 2, -180, -90), stage(4, 2, 0, -90, -90)]
        with patch.object(audit, "_stage", side_effect=rows):
            r = audit.replay(NAV, ["stage-leg01", "stage-turn01", "stage-turn02", "stage-leg02a"])
        self.assertEqual((r["sampledPathXZ"], r["displacementXZ"], r["turnTravelDegrees"]), (4, 0, 180))
        self.assertEqual((r["legs"], r["heldIntermediate"], r["sampledPoints"]), (2, 4, 16))
        self.assertEqual((r["maxLateral"], r["maxHeightBound"]), (.2, .02))
        self.assertEqual(r["captureAttempts"], dict(pointsReporting=16, maximum=3, reacquiredPoints=4, extraReads=6))
        self.assertTrue(r["STOP"])
        self.assertFalse(r["executionEligible"] or r["automaticResume"] or r["gameResponseVerified"])

    def test_discontinuity_owner_heading_order_or_position_rejected(self):
        first = stage(1, 0, 2, 90, 90)
        for second in (stage(2, 2, 4, 90, 90, owner="other"), stage(2, 2, 4, -90, -90),
                       stage(1, 2, 4, 90, 90), stage(2, 2.06, 4, 90, 90)):
            with patch.object(audit, "_stage", side_effect=[first, second]), self.assertRaises(ValueError):
                audit.replay(NAV, ["stage-leg01", "stage-leg02"])

    def test_shared_watch_lanes_cannot_hide_a_change_of_seam(self):
        names = ["stage-approach01", "stage-approach02"]
        for first, second in product((None, "seamDetour", "westBypass"), repeat=2):
            rows = [stage(1, 0, 2, 90, 90), stage(2, 2, 4, 90, 90)]
            for index, (entry, alternate) in enumerate(zip(rows, (first, second)), 1):
                selection = dict(mode="west", index=index)
                if alternate:
                    selection[alternate] = True
                entry[0]["watchCheckpoint"] = selection
            with self.subTest(first=first, second=second), patch.object(audit, "_stage", side_effect=rows):
                if first != second:
                    with self.assertRaisesRegex(ValueError, "changed Watch course variant"):
                        audit.replay(NAV, names)
                else:
                    report = audit.replay(NAV, names)
                    self.assertTrue(report["STOP"])
                    self.assertEqual([r["watchCheckpoint"] for r in report["stages"]],
                                     [entry[0]["watchCheckpoint"] for entry in rows])

    def test_west_bypass_rejects_manual_stages_before_or_after_a_shared_watch_guide(self):
        for missing in (0, 1):
            rows = [stage(1, 0, 2, 90, 90), stage(2, 2, 4, 90, 90)]
            rows[1-missing][0]["watchCheckpoint"] = dict(mode="watch", index=12, westBypass=True)
            with patch.object(audit, "_stage", side_effect=rows), self.assertRaises(ValueError):
                audit.replay(NAV, ["stage-approach01", "stage-approach02"])

    def test_no_empty_or_path_directed_stages(self):
        for names in ([], ["../stage-leg01"], ["stage-leg01/../other"], ["stage-dry01"]):
            with self.assertRaises(ValueError):
                audit.replay(NAV, names)

    def test_attempt_counts_legacy_partial_and_type_checks(self):
        self.assertIsNone(audit._attempts([{}, {}]))
        self.assertEqual(audit._attempts([{"captureAttempts": i} for i in range(1, 4)]), [1, 2, 3])
        for bad in ({}, *({"captureAttempts": v} for v in (None, False, True, 0, 4, 1.0))):
            with self.assertRaises(ValueError):
                audit._attempts([{"captureAttempts": 1}, bad])


@unittest.skipUnless((NAV/"stage-leg01/receipts.json").is_file()
                     and (audit.wp.ROOT/".local/waypoints-calibration/legion").is_dir(),
                     "Ignored guarded stages and calibration unavailable")
class RetainedCourseTests(unittest.TestCase):
    def test_reused_seed_with_synthetic_ring_preserves_epoch_and_player_binding(self):
        source = NAV/"stage-leg20"
        if not (source/"receipts.json").is_file():
            self.skipTest("Damping-enabled retained leg unavailable")
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))/source.name
        shutil.copytree(source, folder)
        # Only the acquisition metadata is simulated. Keep every original
        # frame, native sample, action and measured response from this leg.
        path = folder/"observations.jsonl"
        rows = list(map(json.loads, path.read_bytes().splitlines()))
        slots = [f"{i:064X}" for i in range(8)]
        for row in rows:
            slot = (row["sequence"]-1) % 8
            slots[slot] = row["wireSha256"]
            info = row["acquisition"]
            del info["matchingBands"]
            info.update(matchingGenerations=8, slotFrameSha256=list(slots), selectedSlot=slot,
                        scope=dict(mode="publisher-ring", slotCount=8, slotBytes=8, frameByteLimit=8192,
                                   frameSearchExhausted=False, ringSearchExhausted=True))
        path.write_text("".join(json.dumps(row)+"\n" for row in rows), encoding="utf-8")
        basis, _ = audit.wp.read_waypoints_basis(audit.wp.ROOT/".local/waypoints-calibration/legion")
        lane = audit._lane_reader(NAV.parent)
        start = json.loads((folder/"start.json").read_bytes())
        result = json.loads((folder/"result.json").read_bytes())
        binding = start["binding"]
        old, new = binding["calibrationIdentity"], binding["runtimeIdentity"]
        self.assertEqual(old["unitKey"], new["unitKey"])
        self.assertNotEqual(old["processStartUtcTicks"], new["processStartUtcTicks"])
        self.assertEqual(audit._stage(folder, basis, lane)[0]["pulses"], 3)
        for change, error in ((dict(mode="measured-epoch"), "calibration mode"),
                              (dict(runtimeIdentity=old), "runtime identity"),
                              (dict(calibrationIdentity=dict(old, unitKey="0")), "calibration identity")):
            changed = dict(binding, **change)
            (folder/"start.json").write_text(json.dumps(dict(start, binding=changed)))
            (folder/"result.json").write_text(json.dumps(dict(result, calibrationBinding=changed)))
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                audit._stage(folder, basis, lane)

    def test_first_recorded_shortening_matches_fresh_pose_and_hold(self):
        if not (NAV/"stage-leg20/receipts.json").is_file():
            self.skipTest("First shortened turn unavailable")
        report = audit.replay(NAV, ["stage-leg20"])
        self.assertEqual((report["shortenedTurns"], report["shortenedHoldMs"]), (1, 6))
        turn, = report["stages"][0]["turnRequests"]
        self.assertEqual((turn["key"], turn["nominalHoldMs"], turn["requestedHoldMs"]), ("d", 26, 20))
        self.assertAlmostEqual(turn["remainingDegrees"], 2.117377972)

    def test_enabled_leg_outside_damping_range_keeps_nominal_turn(self):
        if not (NAV/"stage-leg18a/receipts.json").is_file():
            self.skipTest("First damping-enabled leg unavailable")
        report = audit.replay(NAV, ["stage-leg18a"])
        self.assertEqual((report["dampingEnabledLegs"], report["shortenedTurns"], report["shortenedHoldMs"]),
                         (1, 0, 0))
        turn, = report["stages"][0]["turnRequests"]
        self.assertEqual((turn["key"], turn["nominalHoldMs"], turn["requestedHoldMs"]), ("d", 51, 51))
        self.assertAlmostEqual(turn["holdMidpointMs"], 58.1723)

    def test_turns_and_first_leg_with_native_pose_and_disk_replay(self):
        stages = ["stage-turn01", "stage-turn02", "stage-turn03", "stage-leg01"]
        with patch.object(audit.wp.physical_rift, "read_native", side_effect=AssertionError):
            result = audit.replay(NAV, stages)
        self.assertEqual((result["pulses"], result["sampledPoints"], result["heldIntermediate"]), (10, 58, 12))
        self.assertAlmostEqual(result["maxHeightBound"], .009658357)
        self.assertAlmostEqual(result["sampledPathXZ"], 2.434765484)
        self.assertAlmostEqual(result["maxArrivalXZ"], .111204296)
        self.assertAlmostEqual(result["turnTravelDegrees"], 171.78426731)
        self.assertEqual(result["captureAttempts"]["pointsReporting"], 0)

    def test_reobserved_leg_and_next_leg(self):
        if not (NAV/"stage-leg03/receipts.json").is_file():
            self.skipTest("Next guarded leg unavailable")
        result = audit.replay(NAV, ["stage-leg02a", "stage-leg03"])
        self.assertEqual(result["legs"], 2)
        self.assertEqual(result["recordedHandoffs"], 4)
        self.assertEqual(result["captureAttempts"]["pointsReporting"], 98)
        self.assertAlmostEqual(result["sampledPathXZ"], 3.876464791)

    def test_broken_trace_and_resurvey_cannot_be_stitched(self):
        if not (NAV/"stage-leg02a/receipts.json").is_file():
            self.skipTest("Second survey unavailable")
        with self.assertRaises(ValueError):
            audit.replay(NAV, ["stage-leg02"])
        with self.assertRaisesRegex(ValueError, "discontinuous poses"):
            audit.replay(NAV, ["stage-leg01", "stage-leg02a"])

    def test_copied_stage_rejects_rewritten_measurements_and_summaries(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))/"stage-leg01"
        shutil.copytree(NAV/folder.name, folder)
        basis, _ = audit.wp.read_waypoints_basis(audit.wp.ROOT/".local/waypoints-calibration/legion")
        floor = NAV.parent/"livecheck-position-01/terrain-6912-3072.obj"
        refs = [(NAV.parent/"livecheck-archive-02"/name, pin) for name, pin in audit.REFS]
        model = audit.load(folder/"start.json")[0]["terrain"]
        guard = audit.TerrainFeedback(floor, refs, audit.Position(*model["origin"]), model["bearing"],
                                      model["distanceXZ"], lateral=1., padding=1.75)
        for name, field in (("poses.jsonl", "sha256"), ("poses.jsonl", "bearing"),
                            ("start.json", "terrain.bearing"), ("settled.json", "xyzDrift"),
                            ("terrain-1.json", "trace.maxHeightBound"), ("measured-1.json", "xyzTrace.status")):
            path = folder/name
            original = path.read_bytes()
            rows = (list(map(json.loads, original.splitlines())) if name.endswith("jsonl")
                    else [json.loads(original)])
            keys = field.split(".")
            value = rows[0]
            for k in keys[:-1]:
                value = value[k]
            value[keys[-1]] = "changed"
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            with self.subTest(name=name, field=field), self.assertRaises(ValueError):
                audit._stage(folder, basis, lambda *args: guard)
            path.write_bytes(original)
