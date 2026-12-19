"""Synthetic turn logs with real receipt validation and stubbed acquisition sources."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

from scripts import replay_physical_turn_feedback as turn
from tests.test_physical_move_key_calibration import timed_receipt


def timestamp(ms):
    return f"2026-11-11T14:54:{ms // 1000:02d}.{ms % 1000:03d}Z"


def pulse(key, hold, start):
    receipt = timed_receipt()
    receipt.update(keys=[key], holdMilliseconds=hold, observedMilliseconds=hold + 8,
                   focusAttempt=None, xyzFeedback=None, keyReleaseFallbacks=[
                       dict(key=key, status="not-needed-foreground")])
    receipt["inputCallTiming"].update(
        startedAtUtc=timestamp(start), completedAtUtc=timestamp(start + hold + 10),
        monotonicElapsedMilliseconds=hold + 10, executorObservedMilliseconds=hold + 8)
    down, up = receipt["keySendEvents"]
    for event, t in [(down, start + 2), (up, start + hold + 2)]:
        event.update(key=key, callStartedAtUtc=timestamp(t), callCompletedAtUtc=timestamp(t + 1))
    receipt["keyHoldWindows"][0].update(
        key=key, minimumMillisecondsCandidate=hold - 1, maximumMillisecondsCandidate=hold + 1,
        midpointMillisecondsCandidate=hold, downCallStartedAtUtc=down["callStartedAtUtc"],
        downCallCompletedAtUtc=down["callCompletedAtUtc"], upCallStartedAtUtc=up["callStartedAtUtc"],
        upCallCompletedAtUtc=up["callCompletedAtUtc"])
    return receipt


class TurnFeedbackTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.directory = root / "turn"
        self.directory.mkdir()
        self.sources = root / "artifacts"
        self.sources.mkdir()
        p = timed_receipt()
        self.identity = dict(processId=p["processId"], processStartUtcTicks=p["processStartUtcTicks"],
                             executablePath="example.exe", executableSha256=p["executableSha256"])
        self.target = dict(self.identity, hostName=p["machine"],
                           processStartUtcTicks=str(p["processStartUtcTicks"]))
        self.runtime = dict(machine=p["machine"], unitKey="42", processId=p["processId"],
                            gameBuildSha256=p["executableSha256"],
                            processStartUtcTicks=str(p["processStartUtcTicks"]))
        self.origin = dict(x=0., y=0., z=0.)
        self.baseline = dict(completedAtUtc=timestamp(500), unitKey="42", positionCandidate=[0, 0, 0])
        self.calibration = dict(self.runtime, processId=123)
        basis = dict(identity=self.calibration, turnCalibrationCandidate=dict(rates={
            k: dict(degreesPerMillisecondCandidate=v) for k, v in (("a", .2), ("d", -.2))}))
        context = dict(target=self.target, nativeBefore=dict(startedAtUtc=timestamp(2000)),
                       nativeAfter=dict(completedAtUtc=timestamp(3000)))
        self.stub(turn, "ROOT", root)
        self.stub(turn, "read_context", lambda _: (dict(playerUnitId="u000000000000002A"),
                                                  context, [0, 0, 0]))
        self.stub(turn, "verify_preflight", lambda _: (self.target, self.baseline, "B" * 64))
        self.stub(turn, "calibration_bundle", lambda *a, **kw: dict(
            identity=self.calibration, basisSha256="C" * 64))
        self.stub(turn, "read_basis", lambda _: (basis, "C" * 64))
        self.stub(turn.physical_rift, "_native_values", lambda _, report: report["projection"])
        self.fixture()

    def stub(self, module, name, value):
        fake = patch.object(module, name, value)
        fake.start()
        self.addCleanup(fake.stop)

    def pose(self, t, bearing):
        inner = dict(identity=self.identity, startedAtUtc=timestamp(t + 1),
                     completedAtUtc=timestamp(t + 8), unitKey="42", componentAddress="0x100")
        observation = dict(identity=self.identity, startedAtUtc=timestamp(t),
                           completedAtUtc=timestamp(t + 10), positionOrientationCandidate=inner,
                           playerKeyDecimal="42", playerEntityDecimal="101", playerSystemDecimal="102")
        projection = dict(positionSource="entity-owned-position-component+0x48", playerKey="42",
                          positionXYZCandidate=self.origin, bodyBearingDegreesCandidate=bearing)
        raw = json.dumps(dict(identity=self.identity, observations=[observation],
                              projection=projection)).encode()
        source = self.sources / f"physical-native-facing-{t:032x}.json"
        source.write_bytes(raw)
        return dict(source=str(source), sha=turn.zone.digest(raw), position=self.origin,
                    acquired=t / 1000, bearing=bearing, selected_target=None)

    def fixture(self, key="d", *, wide=False, spacing=2000):
        if wide:
            # A 100° turn across +180, ending one degree short after five pulses.
            initial, goal = 175, -85
            turns = [(150, -165, 20, 80), (150, -145, 20, 60), (150, -125, 20, 40),
                     (150, -105, 20, 20), (95, -86, 19, 1)]
            key = "a"
        elif key == "d":
            initial, goal, turns = -175, 164, [(100, 165, -20, -1)]
        else:
            initial, goal, turns = 175, -164, [(100, -171, 14, 7), (30, -165, 6, 1)]
        self.baseline["bodyBearingCandidate"] = initial
        self.poses = [self.pose(t, initial) for t in (1000, 4000, 4500)]
        self.start = dict(start=turn.plain(self.poses[-1]), review="01", goal=goal, frame="D" * 64)
        binding = dict(mode="reused-seed", calibrationIdentity=self.calibration,
                       runtimeIdentity=self.runtime, basisSha256="C" * 64)
        self.events, self.receipts, actions = [], [], []
        for i, (hold, bearing, delta, error) in enumerate(turns):
            time = 5000 + spacing * i
            receipt = pulse(key, hold, time)
            self.receipts.append(receipt)
            pose = self.pose(time + 1000, bearing)
            actions.append(dict(receipt, seedFeedback=dict(
                beforeSource=self.poses[-1]["source"], afterSource=pose["source"],
                holdMilliseconds=hold, holdSource="sendinput-window-midpoint",
                expectedDegrees=hold * (.2 if key == "a" else -.2),
                observedDegrees=delta, positionDrift=0)))
            self.events.append(dict(status="turning", key=key, holdMs=hold, bearing=bearing,
                                    position=self.origin, acquired=pose["acquired"], headingError=error))
            self.poses.append(pose)
        self.result = dict(binding=binding, actions=actions, final=turn.plain(self.poses[-1]))
        self.poses.extend(self.pose(time + offset, bearing) for offset in (1500, 2000))
        self.settled = dict(samples=[turn.plain(p, settled=True) for p in self.poses[-2:]],
                            status="pass", xyzDrift=0, yawDriftDegrees=0, maxXyzDrift=.05,
                            maxYawDriftDegrees=.5)

    def replay(self, **options):
        for name, data in [("start", self.start), ("result", self.result), ("settled", self.settled),
                           *((f"pulse-{i}", p) for i, p in enumerate(self.receipts, 1))]:
            (self.directory / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")
        for name, rows in [("events", self.events), ("poses", self.poses)]:
            (self.directory / (name + ".jsonl")).write_text("\n".join(map(json.dumps, rows)),
                                                           encoding="utf-8")
        return turn.replay(self.directory, **options)

    def modify_source(self, index, change):
        row = self.poses[index]
        source = Path(row["source"])
        report = json.loads(source.read_bytes())
        change(report)
        raw = json.dumps(report).encode()
        source.write_bytes(raw)
        row["sha"] = turn.zone.digest(raw)

    def test_negative_wrap_and_no_authority(self):
        report = self.replay()
        self.assertEqual(report["pulses"][0]["observedDegreesCandidate"], -20)
        self.assertEqual(report["finalErrorDegrees"], -1)
        self.assertTrue(report["STOP"])
        for key in ("executionEligible", "navigationQualified", "inputSent", "actorHeadingQualified",
                    "worldCollisionVerified", "gameResponseVerified"):
            self.assertFalse(report[key])
        self.assertIsNone(report["visualPair"])

    def test_positive_wrap_then_corrective_pulse(self):
        self.fixture("a")
        pulses = self.replay()["pulses"]
        self.assertEqual([p["observedDegreesCandidate"] for p in pulses], [14, 6])
        self.assertEqual([p["requestedHoldMilliseconds"] for p in pulses], [100, 30])

    def test_five_pulse_review_is_explicit(self):
        self.fixture(wide=True, spacing=3000)
        with self.assertRaisesRegex(ValueError, "unexpected-stream"):
            self.replay()
        report = self.replay(wide_review=True)
        self.assertEqual(report["reviewLimits"], dict(maxDegrees=100, maxPulses=5, dispatchBeforeSeconds=16))
        self.assertEqual([p["requestedHoldMilliseconds"] for p in report["pulses"]], [150] * 4 + [95])
        self.assertEqual(report["finalErrorDegrees"], 1)
        self.assertGreater(report["elapsedThroughSettleSeconds"], 10)
        self.assertFalse(report["executionEligible"])

    def test_wide_review_still_bounds_angle(self):
        self.fixture(wide=True)
        self.start["goal"] += .01
        with self.assertRaisesRegex(ValueError, "unexpected-pulse"):
            self.replay(wide_review=True)

    def test_standard_angle_does_not_expand_implicitly(self):
        self.start["goal"] = 149
        with self.assertRaisesRegex(ValueError, "unexpected-pulse"):
            self.replay()

    def test_sixth_pulse_fails_even_inside_controller_budget(self):
        self.fixture(wide=True)
        self.poses.insert(-2, self.poses[-3])
        self.receipts.append(self.receipts[-1])
        self.events.append(self.events[-1])
        self.result["actions"].append(self.result["actions"][-1])
        with self.assertRaisesRegex(ValueError, "unexpected-stream"):
            self.replay(wide_review=True)

    def test_review_cannot_dispatch_after_16_seconds(self):
        self.fixture(wide=True, spacing=3900)
        with self.assertRaisesRegex(ValueError, "pulse-chronology"):
            self.replay(wide_review=True)

    def test_elapsed_time_including_settling_still_bounded(self):
        self.fixture(wide=True, spacing=3000)
        self.poses[-1] = self.pose(25000, -86)
        self.settled["samples"][-1] = turn.plain(self.poses[-1], settled=True)
        with self.assertRaisesRegex(ValueError, "settle-order"):
            self.replay(wide_review=True)

    def test_wide_review_rejects_wrong_final_correction(self):
        self.fixture(wide=True)
        self.receipts[-1]["holdMilliseconds"] = 94
        with self.assertRaisesRegex(ValueError, "decision"):
            self.replay(wide_review=True)

    def test_long_image_gap_cannot_qualify_view_change(self):
        from tests.test_physical_turn_visual_pair import draw_scene, make_receipt

        self.target["hwnd"] = 5678
        for parent, start in [(self.directory.parent / "view-01", 0), (self.directory / "after", 31000)]:
            parent.mkdir()
            image, receipt = parent / "image.png", parent / "image.png.json"
            draw_scene(image, shift=0 if not start else 30)
            data = make_receipt(receipt, image, 0)
            for field in ("targetBefore", "targetAfter"):
                data[field]["pid"] = self.target["processId"]
            data.update(capturedStartedAtUtc=timestamp(start), capturedCompletedAtUtc=timestamp(start + 250))
            receipt.write_text(json.dumps(data), encoding="utf-8")
            if not start:
                self.start["frame"] = data["imageSha256"]
        result = self.replay(visual=True)
        self.assertEqual(result["status"], "matching-turn-candidates")
        self.assertEqual(result["visualPair"]["status"], "unqualified")
        self.assertEqual(result["visualPair"]["captureGapSeconds"], 30.75)
        self.assertIsNone(result["visualPair"]["visibleViewChangeCandidate"])
        self.assertNotIn("changedPixelFractionCandidate", result["visualPair"])
        image.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.replay(visual=True)

    def test_wrong_calibrated_duration(self):
        self.start["goal"] = 163
        with self.assertRaisesRegex(ValueError, "decision"):
            self.replay()

    def test_mixed_process(self):
        self.receipts[0]["processStartUtcTicks"] += 1
        with self.assertRaisesRegex(ValueError, "pulse-target"):
            self.replay()

    def test_altered_calibration_digest(self):
        self.result["binding"]["basisSha256"] = "F" * 64
        with self.assertRaisesRegex(ValueError, "binding"):
            self.replay()

    def test_unverified_release(self):
        self.receipts[0]["releaseSucceeded"] = False
        with self.assertRaisesRegex(ValueError, "release"):
            self.replay()

    def test_inconsistent_utc_and_monotonic_bounds(self):
        self.receipts[0]["keyHoldWindows"][0].update(minimumMillisecondsCandidate=95,
                                                      maximumMillisecondsCandidate=105)
        with self.assertRaisesRegex(ValueError, "key-window"):
            self.replay()

    def test_short_feedback_wait(self):
        self.receipts[0] = pulse("d", 100, 5400)
        with self.assertRaisesRegex(ValueError, "pulse-chronology"):
            self.replay()

    def test_raw_source_digest(self):
        Path(self.poses[3]["source"]).write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "sha-mismatch"):
            self.replay()

    def test_wrong_player_component(self):
        self.modify_source(3, lambda r: r["observations"][0].update(playerEntityDecimal="777"))
        with self.assertRaisesRegex(ValueError, "native-owner"):
            self.replay()

    def test_invented_pose(self):
        self.modify_source(3, lambda r: r["projection"].update(bodyBearingDegreesCandidate=164))
        with self.assertRaisesRegex(ValueError, "native-values"):
            self.replay()

    def test_monotonic_clock_jumps(self):
        self.poses[1]["acquired"] += .25
        with self.assertRaisesRegex(ValueError, "pose-chronology"):
            self.replay()

    def test_reused_settle_sample(self):
        self.poses[-1] = self.poses[-2]
        with self.assertRaisesRegex(ValueError, "pose-chronology"):
            self.replay()

    def test_position_drift(self):
        self.poses[-1]["position"] = dict(self.origin, x=.025)
        self.modify_source(-1, lambda r: r["projection"].update(positionXYZCandidate=self.poses[-1]["position"]))
        with self.assertRaisesRegex(ValueError, "position-drift"):
            self.replay()

    def test_unsettled_yaw(self):
        self.poses[-1]["bearing"] += 1
        self.modify_source(-1, lambda r: r["projection"].update(bodyBearingDegreesCandidate=166))
        with self.assertRaisesRegex(ValueError, "unstable-pair"):
            self.replay()

    def test_forged_event(self):
        self.events[0]["key"] = "a"
        with self.assertRaisesRegex(ValueError, "action-log"):
            self.replay()

    def test_wrong_saved_response(self):
        self.result["actions"][0]["seedFeedback"]["expectedDegrees"] -= 1
        with self.assertRaisesRegex(ValueError, "action-log"):
            self.replay()


if __name__ == "__main__":
    unittest.main()
