"""No client, live input, elapsed game time or bridge permission."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import waypoint_bridge_course as course
from scripts.movement_controller import Position
from scripts.waypoint_grade_pulse import grade_pulse_limit, slope_pulse_limit


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
TRACK_ROOT = course.seam.ARCHIVE/"post-update-20261219-legion/bridge-assets-01"


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.file = Path(self.enterContext(TemporaryDirectory()))/"motion.json"
        self.box = [[1., 1., 5.], [1.1, 1.1, 5.1]]
        self.doc = dict(schema="riftworld.watch-motion-367/1", host="LEGION", ordinal=367,
                        STOP=True, navigationQualified=False, worldCollisionVerified=False,
                        placementKey="world_7168_2816.cdr|367", skinAllowance=.26,
                        inputSent=False, physicsExtentVerified=False, boxesXYZ=[self.box]*296)

    def save(self, doc):
        raw = json.dumps(doc).encode()
        self.file.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest().upper()

    def test_motion_file_requires_fixed_bytes_identity_and_complete_finite_boxes(self):
        digest = self.save(self.doc)
        with patch.object(course, "MOTION_367", digest):
            self.assertEqual(course._motion_boxes(self.file), self.doc["boxesXYZ"])
            self.file.write_bytes(self.file.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                course._motion_boxes(self.file)
        for edit in (dict(host="other"), dict(ordinal=368), dict(STOP=1), dict(inputSent=True),
                     dict(navigationQualified=True), dict(executionEligible=True), dict(skinAllowance=0.),
                     dict(physicsExtentVerified=True), dict(placementKey="other"),
                     dict(worldCollisionVerified=True), dict(boxesXYZ=[self.box]*295),
                     dict(boxesXYZ=[self.box[::-1]]*296), dict(boxesXYZ=[[[0., 0., 0.], [1., True, 1.]]]*296),
                     dict(boxesXYZ=[[[0., 0., 0.], [1., math.inf, 1.]]]*296)):
            with patch.object(course, "MOTION_367", self.save(dict(self.doc, **edit))), self.assertRaises(ValueError):
                course._motion_boxes(self.file)

    def test_second_motion_requires_its_own_source_identity_and_all_intervals(self):
        doc = dict(self.doc, schema="riftworld.watch-motion-368/1", ordinal=368,
                   placementKey="world_7168_2816.cdr|368", boxesXYZ=[self.box]*332)
        with patch.object(course, "MOTION_368", self.save(doc)):
            self.assertEqual(course._motion_boxes(self.file, 368), doc["boxesXYZ"])
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                course._motion_boxes(self.file)
            self.file.write_bytes(self.file.read_bytes()+b" ")
            with patch.object(course.player, "review", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
                self.assertEqual(course.main([".", "--motion-368", str(self.file)]), 2)
            result = json.loads(out.getvalue())
            self.assertTrue(result["STOP"])
            self.assertIn("sha-mismatch", result["reason"])
        for edit in (dict(schema=self.doc["schema"]), dict(ordinal=367), dict(placementKey=self.doc["placementKey"]),
                     dict(boxesXYZ=self.doc["boxesXYZ"]), dict(boxesXYZ=[self.box]*331+[self.box[::-1]]),
                     dict(skinAllowance=.25), dict(executionEligible=True)):
            with patch.object(course, "MOTION_368", self.save(dict(doc, **edit))), self.assertRaises(ValueError):
                course._motion_boxes(self.file, 368)

    def test_whole_padded_width_and_motion_interval_include_shell_and_strict_margin(self):
        line = [[0., 0., 0.], [10., 0., 0.]]
        limit = course.WIDTH+.50+course.OBSTACLE_SHELL+course.MARGIN
        for offset, clear in ((0., False), (.01, True)):
            # Endpoints are distant, only a middle box beside the lane can block.
            box = [[4.04, 1., limit+offset], [4.06, 1.2, limit+offset+.5]]
            row = course._motion_gap(line, 0., [self.box]*295+[box])
            self.assertEqual(row["boxIndex"], 295)
            self.assertEqual(row["marginProved"], clear)
            self.assertAlmostEqual(row["minimumGap"], .30+offset-course.GUARD)
            self.assertEqual(row["comparisons"], 296*row["pieces"])

    def test_whole_directory_binds_distinct_placements_and_requires_the_reset_box(self):
        paths = course._motion_paths(self.file.parent, None, None)
        self.assertEqual(list(paths), [337, 338, 339, 340, 341, 367, 368])
        self.assertEqual(sum(course._motion_spec(i)[1] for i in paths), 1770)
        self.assertEqual(paths[338].parent, paths[339].parent)
        self.assertEqual(paths[340].parent, paths[341].parent)
        self.assertEqual(len(set(paths.values())), 7)
        with patch.object(course.player, "review", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "source-unavailable"):
                course.prepare(ROOT, motion_root=self.file.parent, detour=True)
            with self.assertRaisesRegex(ValueError, "cannot mix"):
                course.prepare(ROOT, motion_root=self.file.parent, motion_367=self.file)
        for n in (338, 339):
            doc = dict(self.doc, ordinal=n, schema=f"riftworld.watch-motion-{n}/1",
                       placementKey=f"world_7168_2816.cdr|{n}", boxesXYZ=[self.box]*301,
                       keyIntervals=300, resetBoxIndex=300)
            with patch.dict(course.EXIT_TRACKS, {n: (self.save(doc), 301, 339)}):
                self.assertEqual(course._motion_boxes(self.file, n), doc["boxesXYZ"])
                with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                    course._motion_boxes(self.file, 677-n)
            for edit in (dict(resetBoxIndex=299), dict(keyIntervals=301), dict(ordinal=677-n)):
                pin = self.save(dict(doc, **edit))
                with patch.dict(course.EXIT_TRACKS, {n: (pin, 301, 339)}), self.assertRaises(ValueError):
                    course._motion_boxes(self.file, n)

    def test_exit_track_veto_stops_before_steering_despite_clear_ramp_tracks(self):
        def bounds(i, n):
            gap = .30 if i == 2 and n == 338 else .60
            return dict(minimumGap=gap, marginProved=gap > .30)
        strips = [dict(distanceXZ=4., obstacles={f"motion{n}": bounds(i, n) for n in course.TRACKS})
                  for i in range(3)]
        with patch.object(course, "prepare", return_value=([], strips)), \
                patch.object(course, "_west", side_effect=AssertionError), \
                patch.object(course, "_results", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--motion-root", "assets", "--detour", "--from-west"]), 2)
        result = json.loads(out.getvalue())
        self.assertEqual(result["reason"], "unresolved motion 338")
        self.assertTrue(result["STOP"] and result["motion367"]["marginProved"] and result["motion368"]["marginProved"])
        self.assertFalse(result["motion338"]["marginProved"] or result["executionEligible"])
        self.assertNotIn("results", result)

    def test_local_floor_height_protects_upper_body_and_lift_at_grade(self):
        line = [[0., 0., 0.], [10., 1., 0.], [30., 3., 0.]]
        # A global min/max would lose separation near x=0. Conversely an
        # obstacle over the tall capsule near the high end must still block.
        def ceiling(x, y):
            return [[x, y, 0.], [x+.01, y+.3, .5]]
        early = course._motion_gap(line, .1, [ceiling(.3, 3.)])
        self.assertGreater(early["minimumGap"], .30)
        self.assertGreaterEqual(early["pieces"], 600)
        self.assertFalse(course._motion_gap(line, .1, [ceiling(29., 5.60)])["marginProved"])

    def test_perpendicular_grade_uses_all_visible_faces_and_full_radial_error(self):
        # y=.12*x+.16*z rises along (3,4). Its transverse slope is zero.
        def plane(a, b):
            return [(0., 0., 0.), (1., a, 0.), (0., b, 1.)]
        faces = [plane(.12, .16), plane(.1, 0.), plane(0., .4)]
        grade = dict(terrainFaces=[0, 2], deckFaces=[1], hidden=[2], maximumSlope=.21)
        for a, b in (((0., 0.), (3., 4.)), ((30., 40.), (0., 0.))):
            cross = course._transverse(faces, grade, a, b)
            self.assertAlmostEqual(cross, .08+course.GUARD)
        with self.assertRaisesRegex(ValueError, "transverse"):
            course._transverse(faces, dict(grade, hidden=[]), (0., 0.), (3., 4.))
        line = [[0., 0., 0.], [3., 1., 4.]]
        _, full = course._tall_arc(line, .21)
        _, tight = course._tall_arc(line, .21, cross)
        self.assertAlmostEqual(full-tight, (.21-cross)*(course.WIDTH-course.RADIAL))

    def test_motion_veto_reports_both_strips_before_controller_or_west_replay(self):
        strips = [dict(distanceXZ=2., obstacles=dict(motion367=dict(minimumGap=gap, marginProved=gap > .3)))
                  for gap in (.45, .29)]
        with patch.object(course, "prepare", return_value=([], strips)) as prepare, \
                patch.object(course, "_west", side_effect=AssertionError), \
                patch.object(course, "_results", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--from-west", "--motion-367", str(self.file)]), 2)
        prepare.assert_called_once_with(Path("."), motion_367=self.file, motion_368=None, detour=False, motion_root=None)
        result = json.loads(out.getvalue())
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(result["STOP"])
        self.assertEqual(result["motion367"]["minimumGap"], .29)
        self.assertFalse(result["motion367"]["marginProved"] or result["motion367"]["physicsExtentVerified"])
        self.assertNotIn("results", result)

    def test_either_motion_veto_keeps_both_strip_reports_and_prevents_controller(self):
        other = self.file.with_name("other.json")
        for failed in ((367,), (368,), (367, 368)):
            strips = []
            for index in range(2):
                obstacles = {}
                for n in (367, 368):
                    gap = .30 if n in failed and n-367 == index else .31
                    obstacles[f"motion{n}"] = dict(minimumGap=gap, marginProved=gap > .30)
                strips.append(dict(distanceXZ=2., obstacles=obstacles))
            with self.subTest(failed=failed), patch.object(course, "prepare", return_value=([], strips)) as prepare, \
                    patch.object(course, "_west", side_effect=AssertionError), \
                    patch.object(course, "_results", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
                self.assertEqual(course.main([".", "--from-west", "--motion-368", str(other),
                                              "--motion-367", str(self.file)]), 2)
                prepare.assert_called_once_with(Path("."), motion_367=self.file, motion_368=other,
                                                detour=False, motion_root=None)
                result = json.loads(out.getvalue())
                self.assertTrue(result["STOP"])
                self.assertEqual(result["strips"], strips)
                self.assertEqual(result["reason"], "unresolved motion " + ", ".join(map(str, failed)))
                for n in (367, 368):
                    self.assertEqual(result[f"motion{n}"]["marginProved"], n not in failed)
                self.assertNotIn("results", result)


    def test_detour_requires_both_reports_before_loading_geometry(self):
        for args in ([], ["--motion-367", "a"], ["--motion-368", "b"]):
            with self.subTest(args=args), patch.object(course, "_motion_boxes", side_effect=AssertionError), \
                    patch.object(course, "_results", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
                self.assertEqual(course.main([".", "--detour", *args]), 2)
                report = json.loads(out.getvalue())
                self.assertEqual(report["reason"], "detour requires both motion 367 and 368")
                self.assertTrue(report["STOP"])
                self.assertFalse(report["inputSent"] or report["executionEligible"])

    def test_detour_never_skips_a_blocked_middle_strip(self):
        strips = [dict(distanceXZ=4, obstacles={
            "motion367": dict(minimumGap=.56, marginProved=True),
            "motion368": dict(minimumGap=gap, marginProved=gap > .30)})
            for gap in (.6, .30, .7)]
        with patch.object(course, "prepare", return_value=([], strips)) as prepare, \
                patch.object(course, "_west", side_effect=AssertionError), \
                patch.object(course, "_results", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--detour", "--from-west", "--motion-367", "a",
                                          "--motion-368", "b"]), 2)
        prepare.assert_called_once_with(Path("."), motion_367=Path("a"), motion_368=Path("b"),
                                        detour=True, motion_root=None)
        report = json.loads(out.getvalue())
        self.assertTrue(report["STOP"] and report["detour"])
        self.assertEqual(report["reason"], "unresolved motion 368")
        self.assertEqual(report["motion368"]["minimumGap"], .30)
        self.assertNotIn("results", report)

    def test_west_bypass_requires_the_full_paired_route(self):
        for opts in ([], ["--detour"], ["--from-west"], ["--from-west", "--detour", "--motion-367", "a"]):
            with self.subTest(args=opts), patch.object(course, "_west", side_effect=AssertionError), \
                    patch.object(course, "_motion_boxes", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
                self.assertEqual(course.main([".", "--west-bypass", *opts]), 2)
            report = json.loads(out.getvalue())
            self.assertTrue(report["STOP"] and report["simulationOnly"])
            self.assertFalse(report["executionEligible"] or report["inputSent"])
            self.assertIn("requires", report["reason"])
        for option in (1, "true", None):
            with self.assertRaisesRegex(ValueError, "western bypass"):
                course.review(ROOT, west_bypass=option, detour=True, from_west=True)

    def test_west_bypass_refuses_a_short_or_disconnected_approach(self):
        tip = Position(*course.TIP)
        bridge = [(tip, tip, None)]*48
        from types import SimpleNamespace
        for length, finish, message in ((32, tip, "stage count"), (37, tip, "stage count"),
                                        (36, Position(0., 1., 2.), "handoff")):
            prefix = [(tip, finish, SimpleNamespace()) for _ in range(length)]
            with patch.object(course, "prepare", return_value=(bridge, [])), \
                    patch.object(course, "_west", return_value=([], 77., {})), \
                    patch("scripts.waypoint_wide_seam.replace_seam", return_value=(prefix, {})), \
                    patch.object(course, "_results", side_effect=AssertionError), \
                    self.assertRaisesRegex(ValueError, message):
                course.review(ROOT, from_west=True, west_bypass=True, detour=True)


class ResponseTests(unittest.TestCase):
    def test_turn_preview_compares_approach_only_and_saves_changed_requests(self):
        case = course.replay.CASES[0]
        evidence = {("w", True): ((150, 8., 6., 0.),)}
        seen = []

        def simulate(legs, heading, trial, *, foot_height, **options):
            seen.append((options.get("turn_preview"), options.get("turn_audit")))
            preview = dict(changes=[{"leg": 3}] if options.get("turn_preview") else [], reversalLegs=[])
            return dict(name=trial.name, completed=1, turns=[], maximumPulses=4, stopReason=None,
                        stoppedLeg=None, stoppedStage=None, maxima={}, turnPulses=0, turnPreview=preview)

        with patch.object(course, "_interruption_check", return_value=({}, object())), \
                patch.object(course.replay, "approach_trial", side_effect=simulate):
            for groups in (None, evidence):
                baseline = course._results([None], 90., [case], west_bypass=True, turn_groups=groups)
                cycles = course._west_responses(ROOT, [None], 90., None, groups=evidence,
                                                west_bypass=True, turn_groups=groups)
                for row in baseline+cycles["results"]:
                    self.assertEqual(row["turnPreview"]["changes"], [{"leg": 3}] if groups else [])
        self.assertEqual(seen, [(None, True)]*4 + [(evidence, None)]*4)
        for bad in (True, 1):
            with patch.object(course, "prepare", side_effect=AssertionError), self.assertRaises(ValueError):
                course.review(ROOT, turn_preview=bad)

    def test_stopped_bridge_reserve_keeps_both_observers_and_compares_the_same_trials(self):
        from unittest.mock import Mock
        west, deck = Mock(), Mock()
        groups = {("w", True): ((125, 8., 6., 0.),)}
        shortened = dict(pulses=1, holdsMs={"92": 1})

        def simulate(legs, heading, trial, *, foot_height, reacquire, on_release=None,
                     bridge_reserve=False, **kwargs):
            self.assertIs(reacquire, True)
            if on_release:
                on_release(1, 2, 3)
            result = dict(name=trial.name, completed=1, turns=[], maximumPulses=4, stopReason=None,
                          stoppedLeg=None, stoppedStage=None, maxima={}, turnPulses=0)
            if bridge_reserve:
                result["bridgeReserve"] = shortened
            return result

        with patch.object(course, "_interruption_check", return_value=({"approachReleases": 3}, west)), \
                patch.object(course.replay, "bridge_interruption_check", return_value=({"bridgeReleases": 3}, deck)), \
                patch.object(course.replay, "approach_trial", side_effect=simulate):
            for use in (False, True):
                rows = course._results([None], 90., [course.replay.CASES[0]], west_bypass=True, bridge_reserve=use)
                report = course._west_responses(ROOT, [None], 90., None, groups=groups, west_bypass=True,
                                                bridge_checks=True, bridge_reserve=use)
                self.assertEqual(report["interruptions"], {"approachReleases": 3})
                self.assertEqual(report["bridgeInterruptions"], {"bridgeReleases": 3})
                for row in rows+report["results"]:
                    self.assertEqual(row.get("bridgeReserve"), shortened if use else None)
            course._west_responses(ROOT, [None], 90., None, groups=groups, bridge_checks=True, bridge_reserve=True)
        self.assertEqual((west.call_count, deck.call_count), (6, 9))
        west.assert_called_with(1, 2, 3)
        deck.assert_called_with(1, 2, 3)

    def test_bridge_reserve_does_not_run_without_resolved_support(self):
        with patch.object(course, "prepare", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--bridge-reserve"]), 2)
        blocked = json.loads(out.getvalue())
        self.assertIn("--resolve-deck", blocked["reason"])
        self.assertTrue(blocked["STOP"])
        with self.assertRaises(ValueError):
            course.review(ROOT, bridge_reserve=1, resolve_deck=True, detour=True, motion_root=TRACK_ROOT)

    def test_western_bypass_uses_both_headings_in_controls_and_paired_trials(self):
        case = course.replay.CASES[0]
        groups = {("w", True): ((150, 8., 6., 0.),)}
        seen = []

        def simulate(legs, heading, trial, *, foot_height, **options):
            seen.append((options.get("reacquire"), "on_release" in options))
            return dict(name=trial.name, completed=1, turns=[], maximumPulses=4, stopReason=None,
                        stoppedLeg=None, stoppedStage=None, maxima={}, turnPulses=0)

        with patch.object(course, "_interruption_check", return_value=({}, object())), \
                patch.object(course.replay, "approach_trial", side_effect=simulate):
            for west in (False, True):
                course._results([None], 90., [case], west_bypass=west)
                course._west_responses(ROOT, [None], 90., None, groups=groups, west_bypass=west)
        self.assertEqual(seen, [(None, False)]*4 + [(True, False)] + [(True, True)]*3)

    def test_release_diagnostic_cannot_select_a_wrong_guide_or_cross_the_bridge(self):
        from unittest.mock import Mock
        end = Position(*course.TIP)
        points = [Position(end.x-2*(36-i), end.y, end.z) for i in range(37)]
        rows = [dict(index=i+1, mode="watch", bearing=90., distanceXZ=2.,
                     origin=[a.x, a.y, a.z], goalXYZ=[b.x, b.y, b.z])
                for i, (a, b) in enumerate(zip(points, points[1:]))]
        legs = [(a, b, Mock(forward_limit=150)) for a, b in zip(points, points[1:])]
        with patch.object(course.checkpoints, "checkpoints", return_value=rows), \
                patch.object(course.checkpoints, "confirm", return_value=dict(maximumForwardMs=150)):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                course._interruption_check(ROOT, legs)
            report, observe = course._interruption_check(ROOT, legs+[None]*48)

        def release(i, step, heading, offset=0.):
            p = Position(points[i].x+step, end.y, end.z)
            seen = Position(p.x+offset, end.y, end.z)
            observe(legs[i][2], p, course.replay.wp.Snapshot(seen, heading, 1., "offline"))

        release(0, 1., 90.)
        release(1, 2., -90.)
        release(2, 1.7, 90.)
        release(2, 1.712, 90., .005)  # Opposite read leaves the .29 anchor.
        release(2, 1.72, 90.)  # All three reads fit .29 but arrival needs .27.
        release(35, 1.72, 90.)  # The terminal stop must not count as a completed approach.
        release(35, 2., 90.)
        observe(object(), end, None)  # No bridge lane supplies reentry.
        self.assertEqual(report["approachReleases"], 7)
        self.assertEqual(report["beforeArrival"], 2)
        self.assertEqual((report["interior"], report["anchor"], report["withheld"], report["bridgeStops"]),
                         (1, 1, 4, 1))
        self.assertEqual((report["walk"], report["face"]), (1, 1))
        self.assertTrue(report["STOP"])
        self.assertFalse(report["automaticResume"] or report["inputSent"])
        with self.assertRaisesRegex(ValueError, "skip or repeat"):
            release(0, 4., 90.)

    def test_each_cycle_pairs_delay_rate_and_signed_lateral_and_restarts_per_phase(self):
        from scripts import waypoint_west_responses as archived
        groups = {("w", True): ((110, 12., 5., -.003), (150, 6., 6., .002)),
                  ("w", False): ((60, 4., 4., -.001),), ("d", False): ((35, 9., -.15, 0.),)}
        observed = []
        height = object()

        def simulate(legs, heading, case, *, foot_height, responses):
            self.assertIs(foot_height, height)
            a = responses("w", 145)
            self.assertEqual(responses("d", 35), (-.15, 9., 0.))
            self.assertEqual(responses("w", 20), (4., 4., -.001))
            self.assertEqual(responses("w", 95), (4., 4., -.001))
            b = responses("w", 110)
            self.assertEqual(responses("w", 145), a)
            observed.append((a, b))
            return dict(name=case.name, completed=1, turns=[], maximumPulses=5, stopReason=None,
                        stoppedLeg=None, stoppedStage=None, maxima={}, turnPulses=1)

        with patch.object(archived, "response_groups", return_value=groups) as load, \
                patch.object(course.replay, "approach_trial", side_effect=simulate):
            result = course._west_responses(ROOT, [None], 90., height)
        load.assert_called_once_with(ROOT)
        a, b = (5., 12., -.003), (6., 6., .002)
        self.assertEqual(observed, [(a, b)]*3+[(b, a)]*3)
        self.assertEqual(result["offsets"], 2)
        self.assertEqual(result["completeCases"], 6)
        self.assertEqual([x["phase"] for x in result["results"]], [0., .45, -.45]*2)
        self.assertEqual(result["keyDurations"]["w"], [60, 110, 150])
        self.assertTrue(all(x["outsideHoldRange"] == 2 and x["pulses"] == 6 and x["outsideKeyRange"] == 1
                            and x["matchedKeyDuration"] == 2 for x in result["results"]))

    def test_response_halt_affects_cli_status_and_motion_veto_precedes_loading(self):
        with patch.object(course, "review", return_value=dict(
                westResponses=dict(stoppedCases=1), results=[dict(finished=True)])) as build, \
                redirect_stdout(StringIO()):
            self.assertEqual(course.main([".", "--west-responses"]), 1)
            self.assertIs(build.call_args.kwargs["west_responses"], True)
        with patch.object(course, "_west_responses", side_effect=AssertionError), redirect_stdout(StringIO()):
            self.assertEqual(course.main([".", "--detour", "--west-responses"]), 2)

    def test_held_out_responses_replace_complete_groups_and_keep_all_control_turns(self):
        from scripts import waypoint_west_responses as archived
        base = {("w", True): ((150, 1., 6., 0.),), ("w", False): ((76, 2., 5., 0.),),
                ("a", False): ((30, 8., .18, 0.),), ("a", True): ((150, 9., .17, 0.),)*3,
                ("d", False): ((20, 7., -.16, 0.),)*6, ("d", True): ((150, 4., -.15, 0.),)*3}
        old = dict(base)
        other = {("w", True): tuple((150, i, 6., -.001) for i in range(5)),
                 ("w", False): tuple((hold, j, 5., .002) for j, hold in enumerate((86, 82, 51))),
                 ("a", False): ((20, 6., .127, 0.),)}
        phases = set()

        def simulate(legs, heading, case, *, foot_height, responses):
            self.assertEqual(responses("a", 20), (.127, 6., 0.))
            self.assertEqual(responses("a", 80), (.17, 9., 0.))
            self.assertEqual(responses("d", 25), (-.16, 7., 0.))
            self.assertEqual(responses("d", 140), (-.15, 4., 0.))
            long, short = responses("w", 125), responses("w", 75)
            phases.add((long[1], short[1], case.phase))
            self.assertEqual((long[2], short[2]), (-.001, .002))
            return dict(name=case.name, completed=1, turns=[], maximumPulses=4, stopReason=None,
                        stoppedLeg=None, stoppedStage=None, maxima={}, turnPulses=4)

        with patch.object(archived, "held_out_groups", return_value=other) as load, \
                patch.object(course.replay, "approach_trial", side_effect=simulate):
            trial = course._west_responses(ROOT, [None], 90., None, groups=base, held_out=True)
        load.assert_called_once_with(ROOT)
        self.assertEqual(base, old)
        self.assertEqual((trial["offsets"], trial["completeCases"], len(phases)), (30, 90, 45))
        self.assertEqual(trial["keyDurations"]["w"], [51, 82, 86, 150])
        self.assertEqual(trial["heldOutGroups"], ["a-short", "w-long", "w-short"])
        self.assertEqual(trial["heldOutAuditSha256"], archived.HELD_OUT_AUDIT)
        self.assertEqual(trial["auditSha256"], archived.AUDIT)

    def test_independent_response_stop_survives_a_passing_control(self):
        result = dict(westResponses=dict(stoppedCases=0), heldOutResponses=dict(stoppedCases=1),
                      results=[dict(finished=True)])
        with patch.object(course, "review", return_value=result) as build, redirect_stdout(StringIO()):
            self.assertEqual(course.main([".", "--west-responses", "--held-out-responses"]), 1)
            self.assertIs(build.call_args.kwargs["held_out_responses"], True)
        with patch.object(course, "prepare", side_effect=AssertionError), \
                self.assertRaisesRegex(ValueError, "invalid held-out"):
            course.review(ROOT, held_out_responses=1)

    def test_missing_response_group_emits_only_a_blocked_report(self):
        with patch.object(course, "review", return_value=dict(results=[dict(finished=True)])), \
                redirect_stdout(StringIO()) as output:
            self.assertEqual(course.main([".", "--held-out-responses"]), 2)
        report = json.loads(output.getvalue())
        self.assertEqual(report["status"], "blocked")
        self.assertTrue(report["STOP"])
        self.assertNotIn("results", report)


class GeometryTests(unittest.TestCase):
    def test_rounding_must_also_clear_every_static_and_moving_obstacle(self):
        bounds = dict(triangleGap=1., minimumBoxGap=.8,
                      **{f"motion{n}": dict(minimumGap=.65) for n in course.TRACKS})
        row = dict(originXZ=(7222., 3050.), endXZ=(7234., 3051.), obstacles=bounds)
        self.assertAlmostEqual(course._rounded_obstacles([row]), .65-.000274658203125)
        with patch.dict(bounds["motion368"], {"minimumGap": .3004}):
            self.assertGreater(course._rounded_obstacles([row]), .30)
            with self.assertRaisesRegex(ValueError, "rounded bridge obstacle"):
                course._rounded_obstacles([row], held_drift_y=2**-12)
        for target, key in [(bounds, "triangleGap"), (bounds, "minimumBoxGap"),
                            (bounds["motion367"], "minimumGap")]:
            with self.subTest(key=key), patch.dict(target, {key: .30027}), self.assertRaisesRegex(
                    ValueError, "rounded bridge obstacle"):
                course._rounded_obstacles([row])
        with self.assertRaisesRegex(ValueError, "rounding range"):
            course._rounded_obstacles([dict(row, endXZ=(8191., 3050.))])

    def test_possible_shell_contact_never_erases_raw_overlap(self):
        for radius in (.25, .5):
            bounds = course.contact_bounds(.146, radius)
            self.assertGreater(bounds["coreGap"], .03)
            self.assertLess(bounds["stressedShellBound"], 0)
            self.assertGreater(bounds["nominalShellBound"], 0)
            self.assertGreater(bounds["outsideConeSlack"], 0)
            self.assertLess(bounds["sufficientFootHeight"], course.OFFSET)
        for slope, radius in ((-.01, .25), (.30, .25), (math.nan, .5),
                              (True, .25), (.1, .1), (1., .25)):
            with self.subTest(slope=slope), self.assertRaises(ValueError):
                course.contact_bounds(slope, radius)

    def test_held_drift_can_veto_a_height_even_after_floor_resolution(self):
        start = Position(0., 10., 0.)
        lane = course._Lane(start, Position(2., 10., 0.), lambda x, z: 10., 0.,
                            faces=[], disk=lambda x, z: (10.-course.OFFSET, 0., 0., 0.))
        edge = Position(1., 10.-course.REFERENCE+.0001, 0.)
        self.assertLess(lane.check(edge)["heightBound"], course.REFERENCE)
        lane.held_drift_y = 2**-12
        with self.assertRaisesRegex(ValueError, "height outside reference"):
            lane.check(edge)

    def test_lane_checks_height_edge_and_pulse_scope(self):
        start = Position(0., 10., 0.)
        def mixed(x, z):
            return 10.-course.OFFSET, 0., .5*(math.hypot(1., .146)-1), .146
        lane = course._Lane(start, Position(2., 10., 0.), lambda x, z: 10., .146,
                            faces=[], disk=mixed)
        self.assertEqual(lane.forward_limit, 125)
        self.assertEqual(lane.goal(2.), Position(2., 10., 0.))
        self.assertTrue(lane.model["STOP"])
        self.assertFalse(lane.model["executionEligible"])
        self.assertLess(lane.check(Position(0., 10.01, .98))["heightBound"], .020327)
        with self.assertRaisesRegex(ValueError, "height"):
            lane.check(Position(0., 10.02, 0.))
        with self.assertRaisesRegex(ValueError, "outside"):
            lane.check(Position(0., 10., .99))
        with self.assertRaises(ValueError):
            grade_pulse_limit(lane.model)
        for slope in (False, math.inf, -1., "0"):
            with self.assertRaises(ValueError):
                slope_pulse_limit(slope)

    def test_local_height_keeps_the_full_disk_without_charging_slope_lift_twice(self):
        x, z = 0., 0.
        start, end = Position(x, 10., z), Position(2., 10., z)
        lift = .5*(math.hypot(1., .146)-1)
        lane = course._Lane(start, end, lambda x, z: 10., .146, faces=[],
                            disk=lambda x, z: (10.-course.OFFSET-lift, lift, lift, .146))
        point = Position(x, 9.982, z)
        self.assertGreater(.018+lane.variation, course.REFERENCE)
        self.assertAlmostEqual(lane.check(point)["heightBound"], .018+.146*course.RADIAL+course.GUARD)
        with self.assertRaisesRegex(ValueError, "height"):
            lane.check(Position(x, 9.981, z))
        # A crossing of two slopes must include both possible lifts.
        lane.disk = lambda x, z: (10.-course.OFFSET-lift, 0., lift, .146)
        with self.assertRaisesRegex(ValueError, "height"):
            lane.check(Position(x, 10.018, z))
        lane.disk = lambda x, z: (12., 0., lift, .146)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            lane.check(start)

    def test_finite_sphere_feedback_uses_admitted_centers_and_leaves_planner_intact(self):
        for gap in (False, None, math.nan, math.inf, .06, -.06):
            with self.subTest(gap=gap), self.assertRaisesRegex(ValueError, "invalid tangent gap"):
                course._tangent_feedback(gap)
        face = ((-3., 10., -3.), (5., 10., -3.), (-3., 10., 5.))
        lane = course._Lane(Position(0., 10.06, 0.), Position(2., 10.06, 0.),
                            lambda x, z: 10.06, .146, faces=[face], disk=lambda x, z: (10., 0., 0., 0.))
        y = course._tangent_feedback(.003)
        self.assertAlmostEqual(y(lane, 0., 0.), 10.+course.CONTACT_MARGIN+.003)
        self.assertEqual(lane.sample(0., 0.), 10.06)
        with self.assertRaisesRegex(ValueError, "outside"):
            y(lane, 0., -.99)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            y(lane, 2.25, 0.)

    def test_bounds_check_height_over_entire_width(self):
        line = [(0., 0., 0.), (4., 0., 0.)]
        patch = [(x, z) for x in (0., 4.) for z in (-course.WIDTH, course.WIDTH)]
        anchor = [(2., 16., 0.)]*2
        far = [[(2., 0., 10.), (2., 3., 10.), (3., 0., 10.)]]

        def check(box, triangles):
            return course._obstacles(line, patch, .0, [("anchor", 1, box, 0.)], {}, triangles, {})

        self.assertGreater(check(anchor, far)["minimumBoxGap"], 10.)
        with self.assertRaisesRegex(ValueError, "anchor"):
            check([(2., 2., .95)]*2, far)
        # Low overhang beside the centerline only touches the taller envelope.
        ceiling = [(1., 2.5, .9), (2., 2.5, .9), (1., 2.5, 2.)]
        with self.assertRaisesRegex(ValueError, "non-support"):
            check(anchor, far+[ceiling])

    def test_missing_inputs_never_return_a_course(self):
        with TemporaryDirectory() as root, redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([root]), 2)
        result = json.loads(out.getvalue())
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(result["STOP"])
        self.assertFalse(result["inputSent"] or result["executionEligible"])
        self.assertNotIn("results", result)

    def test_invalid_tangent_gap_cli_never_enters_replay(self):
        with patch.object(course, "prepare", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--tangent-gap-y", "nan"]), 2)
        self.assertEqual(json.loads(out.getvalue())["reason"], "invalid tangent gap")

    def test_resolved_deck_needs_the_motion_evidence_and_a_valid_free_height(self):
        for opts in ([], ["--detour"], ["--motion-root", "assets"],
                     ["--detour", "--motion-root", "assets", "--tangent-gap-y", "-.02"]):
            with self.subTest(opts=opts), patch.object(course, "prepare", side_effect=AssertionError), \
                    redirect_stdout(StringIO()) as out:
                self.assertEqual(course.main([".", "--resolve-deck", *opts]), 2)
                row = json.loads(out.getvalue())
                self.assertEqual(row["status"], "blocked")
                self.assertTrue(row["STOP"])
                self.assertFalse(row["inputSent"] or row["executionEligible"])
        with self.assertRaises(ValueError):
            course.review(ROOT, resolve_deck=1, detour=True, motion_root=TRACK_ROOT)
        with self.assertRaises(ValueError):
            course.review(ROOT, finite_deck=1, detour=True, motion_root=TRACK_ROOT)
        with self.assertRaises(ValueError):
            course.review(ROOT, held_drift=1, detour=True, motion_root=TRACK_ROOT)
        with self.assertRaisesRegex(ValueError, "unbiased"):
            course.review(ROOT, held_drift=True, detour=True, motion_root=TRACK_ROOT, tangent_gap_y=.01)
        with self.assertRaisesRegex(ValueError, "unbiased"):
            course.review(ROOT, finite_deck=True, detour=True, motion_root=TRACK_ROOT, tangent_gap_y=.01)

    def test_west_requires_exact_settled_bytes_pass_and_station(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            report = root/"navigation-live-02/stage-leg22/settled.json"
            report.parent.mkdir(parents=True)
            report.write_text('{"status":"pass"}')
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                course._west(root)
        sample = dict(position=dict(x=11., y=0., z=2.), bearing=90.)
        for status, message in (("blocked", "unverified"), ("pass", "wrong western")):
            stop = dict(status=status, samples=[sample, sample])
            rows = [dict(origin=[10.+i, 0., 2.]) for i in range(32)]
            with patch.object(course, "load", return_value=(stop, course.WEST_STOP)), \
                    patch.object(course.checkpoints, "checkpoints", return_value=rows), \
                    self.assertRaisesRegex(ValueError, message):
                course._west(ROOT)

    def test_only_nonzero_phases_are_scaled_and_stress_stops_are_separate(self):
        tip = Position(*course.TIP)
        leg = (tip, tip, None)
        held = course.replay.CASES[0]

        def trial(legs, heading, case, *, foot_height):
            self.assertIsNone(foot_height)
            self.assertEqual((len(legs), heading), (80, 179.))
            halted = abs(case.phase) == 1 or case in course.replay.CHALLENGES
            # A stop flag takes precedence even if a result counted the last leg.
            return dict(name=case.name, completed=80, turns=[], maximumPulses=1,
                        stopReason="height" if halted else None,
                        stoppedLeg=80 if halted else None, stoppedStage="leg" if halted else None,
                        maxima={}, turnPulses=0)

        with patch.object(course, "prepare", return_value=([leg]*48, [])), \
                patch.object(course, "_west", return_value=([leg]*32, 179., {})), \
                patch.object(course.replay, "approach_trial", side_effect=trial) as run, \
                redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([".", "--from-west"]), 1)
        r = json.loads(out.getvalue())
        self.assertEqual((r["completeCases"], r["stoppedCases"]), (12, 0))
        self.assertEqual((r["stressCompleteCases"], r["stressStoppedCases"]), (0, 10))
        self.assertEqual([row["phase"] for row in r["results"]], [s.phase*.45 for s in course.replay.CASES])
        original = [c for c in course.replay.CASES if c.phase]+list(course.replay.CHALLENGES)
        self.assertEqual([t.args[2] for t in run.call_args_list if t.args[2] in original], original)
        self.assertEqual(run.call_count, 22)
        self.assertEqual(r["results"][0]["name"], held.name)
        for row in r["stressResults"]:
            self.assertFalse(row["finished"])
            self.assertEqual((row["stoppedLeg"], row["stoppedStage"], row["stopReason"]), (80, "leg", "height"))

    def test_default_cli_remains_the_48_leg_bridge_only_trial(self):
        trial = dict(name="sample", completed=48, turns=[], maximumPulses=3, stopReason=None,
                     stoppedLeg=None, stoppedStage=None, maxima={}, turnPulses=1)
        with patch.object(course, "prepare", return_value=([None]*48, [])), \
                patch.object(course, "_west") as west, \
                patch.object(course.replay, "approach_trial", return_value=trial) as run, \
                redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main(["."]), 0)
        west.assert_not_called()
        self.assertEqual([t.args[1:] for t in run.call_args_list],
                         [(90., c) for c in course.replay.CASES+course.replay.CHALLENGES])
        result = json.loads(out.getvalue())
        self.assertFalse(result["fromWest"])
        self.assertNotIn("stressResults", result)


@unittest.skipUnless((ROOT/course.player.OWNER/"report.json").is_file(), "LEGION archive unavailable")
class RetainedTests(unittest.TestCase):
    @unittest.skipUnless(all(p.is_file() for p in course._motion_paths(TRACK_ROOT, None, None).values()),
                         "pinned motion archive unavailable")
    def test_finite_deck_continuous_replay_with_reentry_reserve(self):
        r = course.review(ROOT, motion_root=TRACK_ROOT, detour=True, finite_deck=True, bridge_reserve=True)
        self.assertTrue(r["STOP"] and r["finiteDeck"] and r["bridgeReserveEnabled"])
        self.assertFalse(r["inputSent"] or r["executionEligible"] or r["contactResponseVerified"])
        self.assertEqual(r["liveStopXYZ"], course.TIP)
        self.assertTrue(all(not strip["stressedCenterlineShellClear"] for strip in r["strips"]))
        self.assertTrue(r["results"][0]["finished"])
        self.assertGreater(r["results"][0]["bridgeReserve"]["pulses"], 0)
        response = r["deckResponse"]
        self.assertEqual(response["stripProof"]["localPlanes"], 759)
        self.assertGreater(response["stripProof"]["playerGap"], 9e-7)
        self.assertGreater(response["roundedObstacleGap"], .53)
        self.assertGreater(response["evaluated"], response["adjusted"])
        self.assertGreater(response["adjusted"], 0)
        self.assertEqual(sum(p["segments"] for p in response["paths"]), 734)
        step = response["stepSweeps"]
        self.assertGreater(step["verifiedSteps"], 800)
        self.assertEqual(step["segments"], 2*step["verifiedSteps"]+step["addedKnots"])
        self.assertGreater(step["unresolvedStraightSteps"], 0)
        self.assertGreater(step["plannerGap"], 0.)
        # An exact horizontal edge tangent charges the same construction
        # reserve for both lower caps, independent of radius.
        self.assertGreater(step["playerGap"], 9e-7)

    @unittest.skipUnless(all(p.is_file() for p in course._motion_paths(TRACK_ROOT, None, None).values()),
                         "pinned motion archive unavailable")
    def test_response_rechecks_nine_full_paths_and_feeds_the_stopped_model(self):
        r = course.review(ROOT, motion_root=TRACK_ROOT, detour=True, resolve_deck=True)
        self.assertTrue(r["STOP"] and r["simulationOnly"])
        self.assertFalse(r["contactResponseVerified"] or r["worldCollisionVerified"] or
                         r["navigationQualified"] or r["executionEligible"] or r["inputSent"])
        self.assertEqual(r["liveStopXYZ"], course.TIP)
        self.assertTrue(all(not strip["stressedCenterlineShellClear"] for strip in r["strips"]))
        response = r["deckResponse"]
        self.assertEqual(response["deckFaces"], 76)
        proof = response["stripProof"]
        self.assertEqual((proof["width"], proof["padding"]), (course.WIDTH, course.PAD))
        self.assertEqual([s["visibleFaces"] for s in proof["strips"]], [29, 9, 81])
        self.assertGreater(proof["plannerGap"], 9e-7)
        self.assertGreater(proof["playerGap"], 0.)
        self.assertTrue(proof["STOP"])
        self.assertGreater(response["adjusted"], 0)
        self.assertGreater(response["evaluated"], response["adjusted"])
        self.assertLessEqual(response["largestRise"], response["maximumRise"])
        self.assertLess(response["maximumRise"], course.REFERENCE)
        self.assertGreater(response["sweptHalfBand"], course.REFERENCE)
        self.assertTrue(r["results"][0]["finished"])
        paths = response["paths"]
        self.assertEqual(len(paths), 9)
        self.assertEqual({p["lateral"] for p in paths}, {-.99, 0., .99})
        self.assertEqual(sum(p["segments"] for p in paths), 293)
        self.assertGreater(min(p["playerGap"] for p in paths), .0022)
        self.assertGreater(min(p["plannerGap"] for p in paths), 9e-7)
        step = response["stepSweeps"]
        self.assertGreater(step["verifiedSteps"], 150)
        self.assertEqual(step["segments"], 2*step["verifiedSteps"]+step["addedKnots"])
        self.assertGreater(step["unresolvedStraightSteps"], 0)
        self.assertLess(step["worstStraightGap"], 0.)
        self.assertGreater(step["maximumInteriorRise"], 0.)
        self.assertLess(step["maximumInteriorRise"], course.REFERENCE)
        self.assertGreater(step["plannerGap"], 0.)
        self.assertGreater(step["playerGap"], 0.)
        self.assertEqual(r["motionOrdinals"], list(course.TRACKS))
        self.assertTrue(all(r[f"motion{n}"]["marginProved"] for n in course.TRACKS))

    @unittest.skipUnless(all(p.is_file() for p in course._motion_paths(TRACK_ROOT, None, None).values())
                         and (ROOT/"navigation-live-02/stage-leg22/settled.json").is_file()
                         and (ROOT/"seam-wide-01/terrain.obj").is_file(), "western bypass archive unavailable")
    def test_west_bypass_preserves_the_bridge_vetoes_and_turn_budget(self):
        r = course.review(ROOT, motion_root=TRACK_ROOT, from_west=True, detour=True, west_bypass=True, tangent_gap_y=0.)
        self.assertTrue(r["westBypass"] and r["detour"] and r["STOP"] and r["simulationOnly"])
        self.assertFalse(r["inputSent"] or r["executionEligible"] or r["contactResponseVerified"]
                         or r["anchorExtentsVerified"] or r["worldCollisionVerified"])
        self.assertEqual((r["start"]["approachStages"], r["stages"]), (36, 84))
        closest = r["approachAnchorRadii"]
        self.assertEqual((closest["legs"], closest["remainingPlacements"]), (36, 311))
        self.assertEqual(closest["closestId"].split()[0], "world_6912_3072.cdr|183")
        self.assertAlmostEqual(closest["radiusExclusive"], 1.28903571)
        self.assertFalse(closest["anchorExtentsVerified"])
        self.assertEqual(len(r["seamDetour"]["guides"]), 16)
        self.assertEqual(r["liveStopXYZ"], course.TIP)
        self.assertEqual([s["stages"] for s in r["strips"]], [4, 4, 40])
        self.assertTrue(all(not s["stressedCenterlineShellClear"] for s in r["strips"]))
        self.assertEqual(r["motionOrdinals"], [337, 338, 339, 340, 341, 367, 368])
        for strip, ordinal, limit in zip(r["strips"], (365, 360, 307),
                                         (3.60303752, 11.47956180, 5.90582631), strict=True):
            anchors = strip["obstacles"]["anchorRadii"]
            self.assertEqual((anchors["pointPlacements"], anchors["motionPlacements"],
                              anchors["remainingPlacements"]), (311, 7, 304))
            self.assertEqual(anchors["closestId"].split()[0], f"world_7168_2816.cdr|{ordinal}")
            self.assertAlmostEqual(anchors["radiusExclusive"], limit)
            self.assertFalse(anchors["anchorExtentsVerified"])
        for n in r["motionOrdinals"]:
            name = f"motion{n}"
            self.assertTrue(r[name]["marginProved"])
            self.assertFalse(r[name]["physicsExtentVerified"])
            for strip, count in zip(r["strips"], (297, 273, 2226), strict=True):
                obs = strip["obstacles"][name]
                for bound in (obs, obs["fullSlopeBound"]):
                    self.assertEqual(bound["comparisons"], count*r[name]["boxes"])
                    self.assertGreater(bound["minimumGap"], .30)
        self.assertEqual((r["completeCases"], r["stressStoppedCases"]), (12, 10))
        self.assertTrue(all(t["completed"] == 84 and t["maximumPulses"] <= 5 for t in r["results"]))

    @unittest.skipUnless(all((ROOT/f"bridge-variant/motion-{n}-01.json").is_file() for n in (367, 368))
                         and (ROOT/"navigation-live-02/stage-leg22/settled.json").is_file(),
                         "paired motion and West archives unavailable")
    def test_two_bend_detour_keeps_motion_clear_and_support_unverified(self):
        a, b = (ROOT/f"bridge-variant/motion-{n}-01.json" for n in (367, 368))
        report = course.review(ROOT, motion_367=a, motion_368=b, from_west=True, detour=True, tangent_gap_y=0.)
        self.assertTrue(report["detour"] and report["simulationOnly"] and report["STOP"])
        self.assertFalse(report["inputSent"] or report["executionEligible"] or report["navigationQualified"]
                         or report["anchorExtentsVerified"] or report["worldCollisionVerified"]
                         or report["contactResponseVerified"])
        self.assertEqual(report["liveStopXYZ"], course.TIP)
        self.assertEqual([s["stages"] for s in report["strips"]], [4, 4, 40])
        self.assertEqual(report["strips"][0]["originXZ"], course.TIP[::2])
        self.assertEqual(report["strips"][-1]["endXZ"], course.EXIT)
        self.assertTrue(report["seamDetour"]["STOP"])
        self.assertEqual(len(report["seamDetour"]["guides"]), 11)
        self.assertEqual(report["tangentModel"]["gapY"], 0.)
        self.assertAlmostEqual(report["distanceXZ"], 208.085034, places=5)
        for strip in report["strips"]:
            anchors = strip["obstacles"]["anchorRadii"]
            self.assertEqual((anchors["remainingPlacements"], anchors["motionPlacements"]), (311, 0))
        for n, gap, size in ((367, .53358949578, 296), (368, .77611788937, 332)):
            name = f"motion{n}"
            self.assertAlmostEqual(report[name]["minimumGap"], gap)
            self.assertFalse(report[name]["physicsExtentVerified"])
            for strip, pieces in zip(report["strips"], (297, 273, 2226), strict=True):
                obstacles = strip["obstacles"]
                self.assertGreater(min(obstacles["triangleGap"], obstacles["minimumBoxGap"]), .30)
                for bound in (obstacles[name], obstacles[name]["fullSlopeBound"]):
                    self.assertTrue(bound["marginProved"])
                    self.assertEqual(bound["comparisons"], pieces*size)
                self.assertFalse(strip["stressedCenterlineShellClear"])
        self.assertEqual((report["stages"], report["completeCases"], report["stressStoppedCases"]), (80, 12, 10))
        self.assertEqual([len(row["turns"]) for row in report["results"]],
                         [7, 7, 7, 6, 6, 7, 6, 6, 6, 6, 6, 5])
        self.assertEqual([turn["leg"] for turn in report["results"][0]["turns"]], [2, 5, 7, 14, 33, 37, 41])
        for row in report["results"]:
            self.assertEqual(row["completed"], 80)
            self.assertLessEqual(row["maximumPulses"], 5)
            self.assertLess(row["maxima"]["observedStepY"], .15)
        self.assertFalse(any(row["finished"] for row in report["stressResults"]))

    @unittest.skipUnless(all((ROOT/f"bridge-variant/motion-{n}-01.json").is_file() for n in (367, 368)),
                         "paired motion archives unavailable")
    def test_both_pinned_ramps_check_every_strip_and_keep_eastern_veto(self):
        a, b = (ROOT/f"bridge-variant/motion-{n}-01.json" for n in (367, 368))
        with patch.object(course, "_west", side_effect=AssertionError), \
                patch.object(course, "_results", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(course.main([str(ROOT), "--from-west", "--motion-367", str(a),
                                          "--motion-368", str(b)]), 2)
        result = json.loads(out.getvalue())
        self.assertEqual(result["reason"], "unresolved motion 368")
        self.assertTrue(result["STOP"] and result["motion367"]["marginProved"])
        self.assertFalse(result["motion368"]["marginProved"] or result["motion368"]["physicsExtentVerified"]
                         or result["executionEligible"] or result["worldCollisionVerified"] or result["inputSent"])
        self.assertNotIn("results", result)
        for n, size, witnesses, gaps in (
                (367, 296, (210, 195), (.98928142252, .38699537019)),
                (368, 332, (64, 229), (3.21250214698, -.47454488654))):
            name = f"motion{n}"
            self.assertEqual(result[name]["boxes"], size)
            self.assertAlmostEqual(result[name]["minimumGap"], min(gaps))
            for strip, index, gap, count in zip(result["strips"], witnesses, gaps, (174, 2543), strict=True):
                row = strip["obstacles"][name]
                self.assertEqual(row["boxIndex"], index)
                self.assertAlmostEqual(row["minimumGap"], gap)
                for bound in (row, row["fullSlopeBound"]):
                    self.assertEqual(bound["comparisons"], count*size)
        east = result["strips"][1]["obstacles"]["motion368"]
        self.assertAlmostEqual(east["fullSlopeBound"]["minimumGap"], -.56082612028)
        self.assertAlmostEqual(east["pieceXZ"][0][0], 7242.665619347)
        self.assertAlmostEqual(east["pieceXZ"][1][1], 3052.321714702)
        with self.assertRaisesRegex(ValueError, "sha-mismatch"):
            course.prepare(ROOT, motion_367=a, motion_368=a)

    @unittest.skipUnless((ROOT/"bridge-variant/motion-367-01.json").is_file(), "motion archive unavailable")
    def test_pinned_render_motion_retains_original_full_grade_veto(self):
        report = course.review(ROOT, motion_367=ROOT/"bridge-variant/motion-367-01.json")
        proof = report["motion367"]
        self.assertTrue(report["STOP"] and proof["marginProved"])
        self.assertFalse(report["anchorExtentsVerified"] or report["worldCollisionVerified"]
                         or report["executionEligible"] or proof["physicsExtentVerified"])
        self.assertAlmostEqual(proof["minimumGap"], .38699537019)
        west, east = [s["obstacles"]["motion367"] for s in report["strips"]]
        self.assertEqual((west["boxIndex"], east["boxIndex"]), (210, 195))
        self.assertAlmostEqual(west["minimumGap"], .98928142252)
        self.assertAlmostEqual(east["fullSlopeBound"]["minimumGap"], .28318166549)
        self.assertFalse(east["fullSlopeBound"]["marginProved"])
        self.assertEqual(west["comparisons"]+east["comparisons"], 804232)
        self.assertFalse(any(s["stressedCenterlineShellClear"] for s in report["strips"]))

    @unittest.skipUnless((ROOT/"navigation-live-02/stage-leg22/settled.json").is_file(),
                         "LEGION stopped approach sample unavailable")
    def test_recorded_west_start_to_far_flat_preserves_full_stress_stops(self):
        report = course.review(ROOT, from_west=True)
        self.assertEqual((report["start"]["approachStages"], report["stages"]), (32, 80))
        self.assertAlmostEqual(report["distanceXZ"], 207.350388142832)
        self.assertEqual(report["start"]["settledSha256"], course.WEST_STOP)
        self.assertEqual(report["start"]["bearing"], 179.9383830429258)
        self.assertAlmostEqual(report["start"]["simulatedStartY"], 871.7767675233903)
        self.assertNotEqual(report["start"]["recordedXYZ"]["y"], report["start"]["simulatedStartY"])
        self.assertFalse(report["start"]["automaticResume"])
        self.assertTrue(report["STOP"] and report["simulationOnly"])
        self.assertFalse(report["executionEligible"] or report["navigationQualified"] or report["inputSent"])
        self.assertEqual(report["liveStopXYZ"], course.TIP)
        self.assertEqual((report["completeCases"], report["stressStoppedCases"]), (12, 10))
        for r in report["results"]:
            self.assertTrue(r["finished"])
            self.assertEqual(r["completed"], 80)
            self.assertIsNone(r["stopReason"])
            self.assertIn(len(r["turns"]), (6, 7))
            self.assertLessEqual(r["maximumPulses"], 5)
            self.assertLess(r["maxima"]["observedStepY"], .15)
        stress = report["stressResults"]
        self.assertFalse(any(r["finished"] for r in stress))
        self.assertEqual([(r["stoppedLeg"], r["stoppedStage"], r["stopReason"], r["turnPulses"])
                          for r in stress[:7]], [(2, "preflight", "turn-preflight-displacement", 0)]*7)
        self.assertEqual([r["stoppedLeg"] for r in stress[7:]], [4, 2, 1])
        self.assertIn("overshoot", stress[7]["stopReason"])
        self.assertIn("overshoot", stress[8]["stopReason"])
        self.assertIn("terrain height unresolved", stress[9]["stopReason"])

    @unittest.skipUnless((ROOT/"navigation-live-02/stage-leg22/settled.json").is_file(),
                         "LEGION stopped approach sample unavailable")
    def test_finite_tangency_removes_spurious_bridge_halts_but_preserves_seam_vetoes(self):
        r = course.review(ROOT, from_west=True, tangent_gap_y=0.)
        self.assertTrue(r["STOP"] and r["simulationOnly"])
        self.assertFalse(r["contactResponseVerified"] or r["inputSent"] or r["executionEligible"])
        self.assertEqual((r["completeCases"], r["stoppedCases"], r["stressStoppedCases"]), (10, 2, 10))
        self.assertEqual((r["tangentModel"]["radius"], r["tangentModel"]["gapY"]), (.25, 0.))
        self.assertAlmostEqual(r["start"]["recordedXYZ"]["y"]-r["start"]["simulatedStartY"], .00471960607)
        failures = [case for case in r["results"] if not case["finished"]]
        self.assertEqual([f["name"] for f in failures], ["recent-d-fast", "recent-d-low-delay"])
        for f in failures:
            self.assertEqual(f["stoppedLeg"], 6)
            self.assertIn("terrain height unresolved", f["stopReason"])
        for strip in r["strips"]:
            self.assertFalse(strip["stressedCenterlineShellClear"])

    def test_both_ramps_and_all_stations_replay_under_original_limits(self):
        legs, strips = course.prepare(ROOT)
        self.assertEqual(len(legs), 48)
        self.assertEqual(legs[0][0], Position(*course.TIP))
        self.assertEqual((legs[-1][1].x, legs[-1][1].z), course.EXIT)
        # A flat point just before the first ramp already admits a -.014348
        # witness. Interpolating the next face's slope lift hides this.
        self.assertLessEqual(strips[0]["stressedCenterlineShellGap"], -.014348)
        for strip in strips:
            self.assertEqual(strip["maximumForwardMs"], 125)
            self.assertFalse(strip["stressedCenterlineShellClear"])
            self.assertLess(strip["stressedCenterlineShellGap"], 0.)
            self.assertGreater(strip["obstacles"]["minimumBoxGap"], .30)
            self.assertGreater(strip["obstacles"]["triangleGap"], 1.4)
            self.assertLess(strip["maxDiskHeightChange"], .007)
            self.assertTrue(strip["grade"]["hidden"])
        for p, q, lane in legs:
            self.assertLess(lane.check(p)["heightBound"], .020327)
            self.assertLess(lane.check(q)["heightBound"], .020327)
        result = course.replay.approach_trial(legs, 90., course.replay.CASES[0])
        self.assertEqual(result["completed"], 48)
        self.assertLessEqual(result["maximumPulses"], 5)
        self.assertLess(result["maxima"]["observedStepY"], .15)
        self.assertFalse(result["navigationQualified"] or result["inputSent"])
        blocked = course.replay.approach_trial(legs, 90., course.replay.CHALLENGES[-1])
        self.assertEqual(blocked["completed"], 0)
        self.assertIn("height", blocked["stopReason"])
