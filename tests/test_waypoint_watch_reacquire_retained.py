"""Offline LEGION terrain replay. Opt in from the repository root in PowerShell.

$env:RR2_TEST_WATCH_REACQUIRE = "1"
python -B -m unittest tests.test_waypoint_watch_reacquire_retained
"""
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from itertools import count
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import waypoint_bridge_course as course, waypoint_watch_checkpoint as cp, waypoint_wide_seam as wide
from scripts.movement_controller import Position
from scripts.waypoint_heading import heading_error


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
TRACKS = course.seam.ARCHIVE/"post-update-20261219-legion/bridge-assets-01"


def aim(start, goal, dx=0., dz=0.):
    return math.degrees(math.atan2(goal.x-(start.x+dx), goal.z-(start.z+dz)))


@unittest.skipUnless(os.environ.get("RR2_TEST_WATCH_REACQUIRE") == "1", "opt in with RR2_TEST_WATCH_REACQUIRE=1")
@unittest.skipUnless((ROOT/"watch-01/index.json").is_file() and (ROOT/wide.FLOOR).is_file(),
                     "LEGION western bypass archive unavailable")
class RetainedTests(unittest.TestCase):
    def _guide(self, row):
        origin, goal = Position(*row["origin"]), Position(*row["goalXYZ"])
        guard, details = cp.select(ROOT, origin, west_bypass=True)
        self.assertEqual(details, cp.confirm(row, guard, west_bypass=True))
        guard.forward_limit = details["maximumForwardMs"]
        guard.split_long_turns = True
        guard.check = lru_cache(maxsize=4096)(guard.check)
        guard.sample = lru_cache(maxsize=4096)(guard.sample)
        return origin, goal, guard

    def _walk(self, start, goal, guard, height, bearing, case, *, bridge_review=None):
        # Turns leave XZ fixed. The alternating preflight and run_leg reads use
        # opposite offsets, so we can check both aims without the controller's choice.
        dx, dz = (0., .01) if case.z_axis else (.01, 0.)
        targets = [aim(start, goal, dx*p, dz*p) for p in (case.phase, -case.phase)]
        releases = []

        def check_release(lane, actual, observed):
            self.assertIs(lane, guard)
            # Recover the signed read phase from Y. Undo the W yaw and the
            # sign flip between the pre-W and post-W bearing errors (+/- .1*p).
            phase = (observed.position.y-actual.y)/case.y_bias
            self.assertAlmostEqual(abs(phase), abs(case.phase))
            before = observed.bearing-case.yaw-.2*phase
            for target in targets:
                self.assertLessEqual(abs(heading_error(target, before)), 4.)
            if bridge_review is not None:
                bridge_review(lane, actual, observed)
            releases.append(observed.acquired)

        result = course.replay.approach_trial([(start, goal, guard)], bearing, case, foot_height=height,
                                              on_release=check_release, reacquire=True,
                                              bridge_reserve=bridge_review is not None)
        self.assertTrue(result["STOP"] and result["simulationOnly"])
        self.assertFalse(result["inputSent"] or result["executionEligible"] or result["worldCollisionVerified"])
        self.assertIsNone(result["stopReason"])
        self.assertEqual(result["completed"], 1)
        self.assertLessEqual(len(result["turns"]), 2)
        self.assertLessEqual(result["maximumPulses"], 5)
        self.assertTrue(releases)
        self.assertEqual(len(releases), result["keys"].count("w"))
        self.assertTrue(all(a < b for a, b in zip(releases, releases[1:])))
        return Position(*result["finalXYZ"])

    def test_interrupted_west_bypass_reaches_only_the_next_anchor_or_bridge_stop(self):
        rows = cp.checkpoints(ROOT, west_bypass=True)
        self.assertEqual(len(rows), 36)
        height = course._tangent_feedback(0)
        cases = [replace(case, phase=case.phase*.45) for case in course.replay.CASES]
        poses = anchors = stops = 0
        for i, row in enumerate(rows, 1):
            origin, goal, guard = self._guide(row)
            for along in (.32, guard.length/2, guard.length-.32):
                for side in (-.28, 0., .28):
                    x = origin.x+guard.s*along+guard.c*side
                    z = origin.z+guard.c*along-guard.s*side
                    start = Position(x, height(guard, x, z), z)
                    self.assertEqual(cp.reacquire(rows, start), (row, True))
                    guard.check(start)
                    poses += 1
                    for offset in (0, 90, 180, -90):
                        bearing = heading_error(aim(start, goal)+offset, 0)
                        for case in cases:
                            with self.subTest(leg=i, along=along, side=side, offset=offset, case=case.name):
                                end = self._walk(start, goal, guard, height, bearing, case)
                                if i < len(rows):
                                    self.assertEqual(cp.reacquire(rows, end), (rows[i], False))
                                    anchors += 1
                                else:
                                    with self.assertRaisesRegex(ValueError, "end of Watch approach, bridge stopped"):
                                        cp.reacquire(rows, end)
                                    stops += 1
        self.assertEqual((poses, anchors, stops), (324, 15120, 432))

    @unittest.skipUnless((ROOT/course.player.OWNER/"report.json").is_file() and
                         all(p.is_file() for p in course._motion_paths(TRACKS, None, None).values()),
                         "retained LEGION capsule or bridge tracks unavailable")
    def test_simulated_bridge_interiors_keep_both_headings_and_stop_at_the_far_end(self):
        # Separate from the physical checkpoint inventory, which still ends at TIP.
        legs, strips = course.prepare(ROOT, detour=True, motion_root=TRACKS)
        height, model = course._resolve_deck(ROOT, legs, strips, course._tangent_feedback(0.),
                                             finite=True, stress_banks=True, held_drift=True)
        initial, admit = course.replay.bridge_interruption_check(legs)
        releases, review = course.replay.bridge_interruption_check(legs)
        cases = [replace(case, phase=case.phase*.45) for case in course.replay.CASES]
        for i, (origin, goal, guard) in enumerate(legs, 1):
            for along in (.32, guard.length/2, guard.length-.32):
                for side in (-.28, 0., .28):
                    x = origin.x+guard.s*along+guard.c*side
                    z = origin.z+guard.c*along-guard.s*side
                    start = Position(x, height(guard, x, z), z)
                    for offset in (0, 90, -90, 180):
                        bearing = heading_error(aim(start, goal)+offset, 0)
                        for case in cases:
                            with self.subTest(leg=i, along=along, side=side, offset=offset, case=case.name):
                                dx, dz = (0., .01) if case.z_axis else (.01, 0.)
                                phase = case.phase
                                point = Position(x+phase*dx, start.y+case.y_bias*phase, z+phase*dz)
                                pose = course.replay.wp.Snapshot(point, heading_error(bearing+.1*phase, 0),
                                                                 0., "offline")
                                prior = initial["interior"]
                                admit(guard, start, pose)
                                self.assertEqual(initial["interior"], prior+1)
                                kind = "endStops" if i == len(legs) else "anchor"
                                prior = releases[kind]
                                end = self._walk(start, goal, guard, height, bearing, case, bridge_review=review)
                                self.assertLessEqual(course.planar_distance(end, goal), .30)
                                self.assertEqual(releases[kind], prior+1)
        self.assertEqual(initial["interior"], 20736)
        self.assertEqual((releases["anchor"], releases["endStops"], releases["withheld"]), (20304, 432, 0))
        self.assertEqual(releases["bridgeReleases"], model["stepSweeps"]["verifiedSteps"])
        self.assertTrue(releases["STOP"] and not releases["automaticResume"] and not releases["inputSent"])

    def test_bypass_bends_from_the_edge_of_the_previous_arrival(self):
        rows = cp.checkpoints(ROOT, west_bypass=True)
        height = course._tangent_feedback(0)
        cases = [replace(case, phase=case.phase*.45) for case in course.replay.CASES]
        completed = 0
        for i, row in enumerate(rows[1:8], 1):
            self.assertEqual((row["mode"], row["index"]), ("seam", i))
            origin, goal, guard = self._guide(row)
            for angle in range(0, 360, 15):
                # .285 leaves room for both .0045 read offsets inside the .29 anchor.
                x = origin.x+.285*math.sin(math.radians(angle))
                z = origin.z+.285*math.cos(math.radians(angle))
                start = Position(x, height(guard, x, z), z)
                self.assertEqual(cp.reacquire(rows, start), (row, False))
                for dx, dz in ((.0045, 0.), (-.0045, 0.), (0., .0045), (0., -.0045)):
                    self.assertEqual(cp.reacquire(rows, Position(x+dx, start.y, z+dz)), (row, False))
                for offset in (-3.5, 0., 3.5):
                    bearing = heading_error(rows[i-1]["bearing"]+offset, 0.)
                    for case in cases:
                        with self.subTest(seam=i, angle=angle, offset=offset, case=case.name):
                            end = self._walk(start, goal, guard, height, bearing, case)
                            self.assertEqual(cp.reacquire(rows, end), (rows[i+1], False))
                            completed += 1
        self.assertEqual(completed, 6048)

    @unittest.skipUnless((ROOT/"navigation-live-02/audit-fence01.json").is_file(), "West timing archive unavailable")
    def test_shortened_watch_release_restarts_with_a_fresh_heading_after_preview(self):
        from scripts import waypoint_west_responses as west

        rows = cp.checkpoints(ROOT, west_bypass=True)
        # Leg 13's preview needs its two aligned successors. A new one-leg
        # review after a release has neither successor and cannot reuse it.
        legs = [self._guide(row) for row in rows[:15]]
        stop, _ = course.load(ROOT/"navigation-live-02/stage-leg22/settled.json", course.WEST_STOP)
        last = stop["samples"][-1]
        legs[0] = (Position(**last["position"]), *legs[0][1:])
        _, goal, guard = legs[12]
        height = course._tangent_feedback(0)
        original = west.response_groups(ROOT)
        groups = original | west.held_out_groups(ROOT)
        case = course.replay.Stress("held-out-5-0.45", phase=.45, y_bias=.01176)

        def response(key, ms):
            group = west.group_key(key, ms)
            pool = groups[group]
            _, delay, rate, side = pool[(5+cursor[group]) % len(pool)]
            cursor[group] += 1
            requests.append((key, ms))
            return rate, delay, side

        def capture(lane, actual, pose):
            if lane is guard and 100 < requests[-1][1] < guard.forward_limit:
                releases.append((actual, pose, requests[-1], cursor.copy()))

        for preview, hold, correction in ((False, 148, ("d", 20)), (True, 145, ("a", 101))):
            with self.subTest(preview=preview):
                requests, releases, cursor = [], [], Counter()
                options = dict(turn_preview=original) if preview else dict(turn_audit=True)
                prefix = course.replay.approach_trial(
                    legs, last["bearing"], case, foot_height=height, responses=response,
                    on_release=capture, reacquire=True, **options)
                self.assertIsNone(prefix["stopReason"])
                self.assertEqual([c["requestedMs"] for c in prefix["turnPreview"]["changes"]
                                  if c["leg"] == 13], [149] if preview else [])
                (start, pose, released, saved), = releases
                self.assertEqual(released, ("w", hold))
                self.assertEqual(guard.forward_limit, 150)
                # Undo the release reading's yaw error. Continue its alternating
                # read phase and the per-key response cursors at the interruption.
                phase = math.copysign(case.phase, start.y-pose.position.y)
                bearing = heading_error(pose.bearing+.1*phase, 0.)
                other = Position(start.x+.01*phase, start.y+case.y_bias*phase, start.z)
                for point in (start, pose.position, other):
                    self.assertEqual(cp.reacquire(rows, point), (rows[12], True))
                    guard.check(point)
                reviewed, refreshed = aim(pose.position, goal), aim(other, goal)
                if not preview:
                    self.assertLess(abs(heading_error(reviewed, pose.bearing)), 3.5)
                    self.assertGreater(abs(heading_error(refreshed, bearing+.1*phase)), 3.5)

                def verify_w(lane, actual, observed):
                    self.assertIs(lane, guard)
                    signed_phase = (observed.position.y-actual.y)/case.y_bias
                    for target in (reviewed, refreshed):
                        self.assertLessEqual(abs(heading_error(target, observed.bearing-.2*signed_phase)), 4.)

                requests, cursor = [], saved
                fresh = course.replay.approach_trial(
                    [(start, goal, guard)], bearing, replace(case, phase=phase), foot_height=height,
                    responses=response, on_release=verify_w, reacquire=True, **options)
                self.assertIsNone(fresh["stopReason"])
                self.assertEqual(fresh["turnPreview"]["changes"], [])
                self.assertEqual(requests, [correction, ("w", 80)])
                self.assertEqual(len(fresh["turns"]), int(preview))
                self.assertLessEqual(fresh["maximumPulses"], 5)
                self.assertEqual(cp.reacquire(rows, Position(*fresh["finalXYZ"])), (rows[13], False))
                self.assertTrue(all(fresh[k] is v for k, v in course.replay.LIMITS.items()))

    @unittest.skipUnless((ROOT/"navigation-live-02/stage-leg22/settled.json").is_file(), "West stop unavailable")
    def test_guarded_stages_follow_settled_feedback_until_the_bridge_stop(self):
        from scripts import guarded_terrain_waypoint as stage

        clock = course.replay.sim.Clock()
        self.enterContext(patch.object(stage.wp, "time", clock))
        self.enterContext(patch.object(stage, "time", clock))
        self.enterContext(patch.object(stage, "native_zone", return_value=dict(zoneIdCandidate=cp.ZONE)))
        sequence = count(1)

        def frame(point):
            player = dict(id="u0000000000000001", player=True, coordX=point.x, coordY=point.y, coordZ=point.z)
            return dict(sequence=next(sequence), player=player)

        class Adapter(course.replay._ApproachModel):
            host, selection, binding = "LEGION", None, {}
            gate = None

            def attach(self, gate, terrain):
                self.gate, self.guard = gate, terrain

            def read(self):
                previous = self.latest
                pose = super().read()
                current = frame(pose.position)
                self.gate.window.last.frame = current
                self.latest = replace(pose, source=f"simulated-{current['sequence']}")
                stage._new_pose(previous, self.latest)
                if not self.keys:
                    self.gate.watch_entry(pose.position)
                return self.latest

            def pulse(self, action, *, focus):
                if not self.keys:
                    self.begin("turn" if self.goal is None else "leg", self.desired)
                receipt = super().pulse(action, focus=focus)
                self.gate.pulses += 1
                return receipt

        stop, _ = course.load(ROOT/"navigation-live-02/stage-leg22/settled.json", course.WEST_STOP)
        self.assertEqual(stop["status"], "pass")
        last = stop["samples"][-1]
        point, bearing = Position(**last["position"]), last["bearing"]
        height = course._tangent_feedback(0)
        rows = cp.checkpoints(ROOT, west_bypass=True)
        self.assertEqual(len(rows), 36)
        turns = set()
        index = 0
        options = dict(approach=True, damp_lane=True, next_watch_root=ROOT, west_bypass=True, watch_reacquire=True)
        # Each fresh stage may only face or walk. Never feed a planned goal back as a pose.
        for _ in range(3*len(rows)+1):
            model = Adapter(point, bearing, course.replay.CASES[0], foot_height=height)
            with TemporaryDirectory() as folder:
                window = Mock(root=Path(folder), key=1, review={"imageSha256": "simulated"}, defend=True)
                window.last.frame = frame(point)
                gate = Mock(window=window, pulses=0, is_set=clock.is_set, wait=clock.wait)
                gate.observe_during.side_effect = lambda fn, *a, **kw: fn(*a, **kw)
                with patch.object(stage, "MotionGate", return_value=gate):
                    if index == len(rows):
                        with self.assertRaisesRegex(ValueError, "end of Watch approach, bridge stopped"):
                            stage.run_stage(model, window, None, cp.ZONE, **options)
                        self.assertIsNone(model.gate)
                        self.assertFalse(model.keys)
                        break
                    result = stage.run_stage(model, window, None, cp.ZONE, **options)
                window.finish_motion.assert_called_once_with()
                self.assertEqual(result["watchCheckpoint"], cp.confirm(rows[index], model.guard, west_bypass=True))
                self.assertIn("watchAnchor", result)
                self.assertTrue(result["allPulsesReleased"])
                self.assertTrue(model.keys)
                actions = json.loads((window.root/"result.json").read_bytes())["actions"]
                self.assertEqual(len(actions), len(model.keys))
                for action in actions:
                    feedback = action["seedFeedback"]
                    self.assertNotEqual(feedback["beforeSource"], feedback["afterSource"])
                settled = json.loads((window.root/"settled.json").read_bytes())
                self.assertEqual(settled["status"], "pass")
                first, last = settled["samples"]
                self.assertLess(first["acquired"], last["acquired"])
                self.assertEqual(last["source"], model.latest.source)
                point, bearing = Position(**last["position"]), last["bearing"]
                if result["status"] == "facing":
                    self.assertNotIn("w", model.keys)
                    turns.update(model.keys)
                else:
                    self.assertEqual(result["status"], "arrived")
                    self.assertIn("w", model.keys)
                    index += 1
        else:
            self.fail("did not reach the terminal Watch stop")
        self.assertEqual(turns, {"a", "d"})
