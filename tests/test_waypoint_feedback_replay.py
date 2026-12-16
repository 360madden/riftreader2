"""Synthetic historical replay only; no native adapters or input."""
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from scripts.waypoint_progress import RouteProgress
from scripts.waypoint_feedback_replay import assess_retained_leg, read_pinned, replay, main


def fixture(moving=False):
    route = {"waypoints": [["start", 0, 0], ["end", 4, 0]], "heights": [10, 10]}
    identity = {"machine": "fixture", "gameBuildSha256": "a"*64, "unitKey": "7",
                "processId": 20, "processStartUtcTicks": "123"}
    cursor = RouteProgress(route, identity=identity)
    cursor.begin({"x": 0, "y": 10, "z": 0})
    cursor.confirm_arrival(0, cursor.ordered_points[0])
    checkpoint = {"version": 1, "route": route, "routeHash": cursor.route_hash,
                  "direction": "forward", "identity": cursor.identity,
                  "nextIndex": 1, "start": cursor.start}
    run = {"externalRouteSha256": "b"*64, "operation": "go", "movementEngine": "continuous",
           "inputReleaseFault": False, "requestId": "fixture-request",
           "status": "halted", "failure": {"status": "halted"},
           "calibrationBinding": {"runtimeIdentity": identity}}
    stamp = lambda seconds: "2026-11-27T10:00:%06.3f+00:00" % seconds
    path = [{"x": i*.2 if moving else 0, "y": 10, "z": 0, "bearing": 90,
             "observedAtUtc": stamp(.2+i*.5)} for i in range(4)]
    native = {"version": 1, "kind": "native-continuous-move", "status": "halted",
              "reason": "progress-stalled", "releaseSucceeded": True, "desktopInputsDown": [],
              "inputSent": True, "pathTruncated": False, "passedWaypoints": [],
              "survivalInterrupt": False, "survivalMode": "disabled",
              "target": {"machineName": "fixture", "executableSha256": "a"*64,
                         "processId": 20, "processStartUtcTicks": "123"},
              "playerKey": "7", "goal": {"x": 4, "y": 10, "z": 0},
              "path": path, "readCount": 4,
              "position": {a: path[-1][a] for a in "xyz"},
              "keySendEvents": [
                  {"key": "W", "phase": "key-down", "inserted": True,
                   "callStartedAtUtc": stamp(0), "callCompletedAtUtc": stamp(.1)},
                  {"key": "W", "phase": "key-up", "inserted": True,
                   "callStartedAtUtc": stamp(1.8), "callCompletedAtUtc": stamp(1.9)}]}
    return route, checkpoint, run, native


class ReplayTests(unittest.TestCase):
    def assess(self, data):
        return assess_retained_leg(*data, route_sha256="b"*64)

    @staticmethod
    def append_pose(data, stamp, **axes):
        native = data[3]
        last = dict(native["path"][-1], observedAtUtc="2026-11-27T10:00:" + stamp + "Z", **axes)
        native["path"].append(last)
        native.update(readCount=len(native["path"]), position={a: last[a] for a in "xyz"})

    def test_stall_and_forward_are_candidates_without_mutation(self):
        for moving, status in [(False, "stalled-candidate"), (True, "forward-progress-candidate")]:
            data = fixture(moving)
            before = copy.deepcopy(data)
            result = self.assess(data)
            self.assertEqual(status, result["status"])
            self.assertEqual(not moving, result["replanSuggested"])
            self.assertFalse(result["inputSent"])
            self.assertTrue(result["candidateOnly"])
            self.assertFalse(result["automaticRetry"])
            self.assertTrue(result["requiresExplicitNewRun"])
            self.assertFalse(result["currentFreshnessVerified"])
            self.assertEqual(before, data)

    def test_halted_near_goal_after_release_keeps_hold_history_without_detour_or_arrival(self):
        data = fixture()
        data[3]["reason"] = "post-release-arrival-not-settled"
        self.append_pose(data, "02.000", x=3.6)
        self.append_pose(data, "02.075", x=3.7, y=10.5)
        before = copy.deepcopy(data)
        result = self.assess(data)
        self.assertFalse(result["replanSuggested"])
        self.assertEqual("stalled-candidate", result["status"])
        self.assertEqual("halted", result["nativeOutcome"])
        self.assertIsNone(result["historicalStall"])
        self.assertEqual("terminal-near-goal", result["replanSuppressedReason"])
        self.assertEqual({"phase": "after-release", "position": data[3]["position"], "nearGoal": True},
                         result["terminalObservation"])
        self.assertFalse(result["inputSent"] or result["automaticRetry"])
        self.assertEqual(before, data)

    def test_release_drift_and_return_cannot_preserve_a_stall_location(self):
        for change in ({"x": .051}, {"y": 10.101}, {"z": -.051}, {"x": 2.5}):
            with self.subTest(change=change):
                data = fixture()
                self.append_pose(data, "01.950", **change)
                self.append_pose(data, "02.025", x=0, y=10, z=0)
                result = self.assess(data)
                self.assertFalse(result["replanSuggested"])
                self.assertEqual("movement-after-hold", result["replanSuppressedReason"])
                self.assertIsNone(result["historicalStall"])
                self.assertEqual(4, result["stationaryTailCandidate"]["sampleCount"])

        # Each later observation alone would be close enough to the anchor.
        data = fixture()
        self.append_pose(data, "01.850", x=.04)
        self.append_pose(data, "01.950", x=-.04)
        self.assertEqual("movement-after-hold", self.assess(data)["replanSuppressedReason"])

    def test_post_halt_samples_can_only_veto_the_held_stall(self):
        for status, xs, reason in (
                ("movement-detected", (0, 0), "movement-after-hold"),  # yaw alone
                ("pass", (3.9, 3.91), "terminal-near-goal"),
                ("pass", (.20, .24), "movement-after-hold"),
                ("unavailable", (.20,), "movement-after-hold"),
                ("pass", (.01, .02), None)):
            with self.subTest(status=status, xs=xs):
                data = fixture()
                samples = [{"position": {"x": x, "y": 10, "z": 0}, "source": "fixture",
                            "bearing": 90 + (i if status == "movement-detected" else 0),
                            "acquired": 250.0 + i*.25} for i, x in enumerate(xs)]
                data[2]["stopVerification"] = {"status": status, "samples": samples,
                                               "qualification": "Two native candidate poses after halt"}
                before = copy.deepcopy(data)
                result = self.assess(data)
                self.assertEqual("stalled-candidate", result["status"])
                self.assertEqual("halted", result["nativeOutcome"])
                self.assertEqual({"phase": "post-halt-check", "position": samples[-1]["position"],
                                  "nearGoal": reason == "terminal-near-goal"}, result["terminalObservation"])
                self.assertEqual(reason, result["replanSuppressedReason"])
                self.assertEqual(reason is None, result["replanSuggested"])
                if reason:
                    self.assertIsNone(result["historicalStall"])
                else:
                    self.assertEqual(data[3]["position"], result["historicalStall"]["position"])
                self.assertFalse(result["inputSent"] or result["automaticRetry"])
                self.assertEqual(before, data)

    def test_post_halt_samples_cannot_erase_prior_excursions_or_hide_invalid_positions(self):
        data = fixture()
        self.append_pose(data, "01.950", x=3.9)
        sample = {"position": {"x": 0, "y": 10, "z": 0}}
        data[2]["stopVerification"] = {"status": "pass", "samples": [sample, sample]}
        self.assertEqual("terminal-near-goal", self.assess(data)["replanSuppressedReason"])
        for bad in (None, {}, [None], [{"position": {"x": True, "y": 10, "z": 0}}], [sample]*3):
            with self.subTest(samples=bad), self.assertRaises(ValueError):
                data[2]["stopVerification"]["samples"] = bad
                self.assess(data)

    def test_event_history_rejects_explicit_stop_and_release_faults_only(self):
        data = fixture()
        history = data[2]["events"] = [
            {"status": "moving", "reason": "STOP remains available"},
            {"status": "route-progress", "desktopInputsDown": ["W"], "trusted": False},
            {"status": "halted", "releaseSucceeded": True, "desktopInputsDown": []},
            {"status": "halted", "originalReason": "progress-stalled", "inputReleaseFault": False}]
        self.assertTrue(self.assess(data)["replanSuggested"])
        for event in ({"status": "stopping"}, {"status": "stopped"},
                      {"status": "halted", "originalReason": "operator STOP; native movement release verified"},
                      {"status": "halted", "reason": "STOP requested; stationary check unavailable"},
                      {"status": "halted", "inputReleaseFault": True},
                      {"status": "halted", "releaseSucceeded": False},
                      {"status": "halted", "desktopInputsDown": ["W"]}):
            with self.subTest(event=event), self.assertRaises(ValueError):
                data[2]["events"] = [event, *history]
                self.assess(data)

    def test_stall_is_historical_and_distinguishes_release_call_boundaries(self):
        for stamp, phase in ((None, "held"), ("01.8000000", "held"),
                             ("01.8000001", "release-call"), ("01.8999999", "release-call"),
                             ("01.9000000", "after-release")):
            with self.subTest(stamp=stamp):
                data = fixture()
                if stamp is not None:
                    self.append_pose(data, stamp, x=.05, y=10.10)
                result = self.assess(data)
                self.assertEqual(phase, result["terminalObservation"]["phase"])
                self.assertTrue(result["replanSuggested"])
                self.assertIsNone(result["replanSuppressedReason"])
                self.assertFalse(result["currentIdentityVerified"] or result["currentFreshnessVerified"])
                self.assertFalse(result["inputSent"] or result["automaticRetry"])
                stall = result["historicalStall"]
                self.assertTrue(stall["reviewOnly"])
                self.assertEqual("rr2-native-xyz", stall["coordinateFrame"])
                self.assertEqual(data[3]["goal"], stall["goal"])
                # A later sample may support the diagnosis but is outside the hold.
                expected = data[3]["position"] if phase == "held" else {"x": 0, "y": 10, "z": 0}
                self.assertEqual(expected, stall["position"])
        self.assertIsNone(self.assess(fixture(moving=True))["historicalStall"])

    def test_qualification_and_provenance_refusals(self):
        cases = [
            (1, "nextIndex", 0), (1, "nextIndex", 2),
            (2, "externalRouteSha256", "c"*64), (2, "inputReleaseFault", True),
            (2, "status", "stopped"), (2, "movementEngine", "survival"),
            (3, "pathTruncated", True), (3, "readCount", 5),
            (3, "survivalInterrupt", True), (3, "survivalMode", "retreat"),
            (3, "controlPauseVersion", 1),
            (3, "releaseSucceeded", False), (3, "desktopInputsDown", ["W"]),
            (3, "passedWaypoints", [{"index": 0}]),
            (3, "controlPauseReceipts", [{}]), (3, "reason", "survival-combat"),
            (3, "playerKey", "8"), (3, "inputSent", False),
        ]
        for index, key, value in cases:
            with self.subTest(key=key, value=value):
                data = fixture()
                data[index][key] = value
                with self.assertRaises(ValueError):
                    self.assess(data)

    def test_process_goal_and_route_scope_refusals(self):
        for key, value in [("processId", 21), ("processStartUtcTicks", "124"),
                           ("machineName", "other"), ("executableSha256", "c"*64)]:
            data = fixture()
            data[3]["target"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.assess(data)
        data = fixture()
        data[3]["goal"]["x"] = 3
        with self.assertRaises(ValueError):
            self.assess(data)
        data = fixture()
        data[0]["waypoints"].append(["extra", 5, 0])
        data[0]["heights"].append(10)
        with self.assertRaises(ValueError):
            self.assess(data)

    def test_path_and_input_boundaries_refuse(self):
        mutators = [
            lambda n: n["path"][1].update(observedAtUtc=n["path"][0]["observedAtUtc"]),
            lambda n: n["path"][1].update(observedAtUtc="2026-11-27T10:00:00.700"),
            lambda n: n["path"][1].update(y=None),
            lambda n: n["path"][1].update(x=float("nan")),
            lambda n: n["position"].update(x=9),
            lambda n: n["keySendEvents"][0].update(key="A"),
            lambda n: n["keySendEvents"][0].update(inserted=False),
            lambda n: n["keySendEvents"].append(dict(n["keySendEvents"][0])),
            lambda n: n["keySendEvents"][1].update(callStartedAtUtc="2026-11-27T10:00:00.100Z"),
            lambda n: n["keySendEvents"][1].update(callStartedAtUtc="2026-11-27T10:00:00.600Z"),
        ]
        for mutate in mutators:
            data = fixture()
            mutate(data[3])
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                self.assess(data)

    def test_playback_and_malformed_external_hash_refuse_cleanly(self):
        for operation in ("play", "resume"):
            data = fixture()
            data[2].update(operation=operation, externalRouteSha256=None, direction="forward")
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, "go-receipt-required"):
                self.assess(data)
        for value in (None, True, 42, [], {}, "", "x"*64):
            data = fixture()
            data[2]["externalRouteSha256"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.assess(data)

    def test_identity_types_reject_even_when_both_sources_match(self):
        for key, values in (
                ("processId", (True, False, 0, -1, "20", 20.0)),
                ("processStartUtcTicks", (True, False, 0, -1, "-1", "abc", "1.0", 1.0, "")),
                ("gameBuildSha256", ("x"*64, "", None, True))):
            for value in values:
                data = fixture()
                data[2]["calibrationBinding"]["runtimeIdentity"][key] = value
                target_key = "executableSha256" if key == "gameBuildSha256" else key
                data[3]["target"][target_key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.assess(data)
        data = fixture()
        data[2]["calibrationBinding"]["runtimeIdentity"]["processStartUtcTicks"] = 123
        self.assertEqual("stalled-candidate", self.assess(data)["status"])

    def test_malformed_documents_and_keys_raise_value_error(self):
        for index in range(4):
            for value in (None, [], 1, "bad"):
                data = list(fixture())
                data[index] = value
                with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                    self.assess(data)
        data = fixture()
        data[2]["calibrationBinding"] = []
        with self.assertRaises(ValueError):
            self.assess(data)
        for value in (None, True, [], 1):
            data = fixture()
            data[3]["keySendEvents"][0]["key"] = value
            with self.subTest(key=value), self.assertRaises(ValueError):
                self.assess(data)

    def test_halt_cannot_disguise_stop_or_contradict_release_and_receipt(self):
        for section, key, value in (
                ("failure", "originalReason", "operator STOP; native movement release verified"),
                ("failure", "reason", "STOP requested; stationary check unavailable: timeout"),
                ("failure", "originalReason", "Stopped after native arrival; native release verified"),
                ("failure", "inputReleaseFault", True),
                ("failure", "inputReceiptPath", "other"),
                ("run", "inputReceiptPresent", False),
                ("run", "inputReceiptPresent", 1),
                ("run", "stopVerification", {"qualification": "Two native candidate poses after STOP; drift"}),
                ("native", "reason", "operator-stop"),
                ("native", "status", [])):
            with self.subTest(section=section, key=key):
                data = fixture()
                run, native = data[2:]
                run.update(inputReceiptPath="receipt", inputReceiptPresent=True)
                run["failure"].update(inputReleaseFault=False, inputReceiptPath="receipt")
                self.assertEqual("stalled-candidate", self.assess(data)["status"])
                {"run": run, "native": native, "failure": run["failure"]}[section][key] = value
                with self.assertRaises(ValueError):
                    self.assess(data)

    def test_halt_rejects_recovery_in_any_retained_copy_even_after_successful_release(self):
        data = fixture()
        run = data[2]
        run["inputRecovery"] = run["failure"]["inputRecovery"] = None
        run["events"] = [{"status": "moving"}, dict(run["failure"])]
        self.assertEqual("stalled-candidate", self.assess(data)["status"])
        for section, source in (("run", run), ("failure", run["failure"]), ("event", run["events"][-1])):
            for value in ({"kind": "native-continuous-move-recovery", "releaseSucceeded": True},
                          {"kind": "native-continuous-move-recovery", "releaseSucceeded": False},
                          False, {}):
                with self.subTest(section=section, value=value):
                    source["inputRecovery"] = value
                    with self.assertRaisesRegex(ValueError, "input-recovery"):
                        self.assess(data)
                source["inputRecovery"] = None

    def test_retained_event_history_must_be_an_array_of_objects_if_present(self):
        for events in (None, {}, [None], ["halted"]):
            with self.subTest(events=events):
                data = fixture()
                data[2]["events"] = events
                with self.assertRaisesRegex(ValueError, "event-history"):
                    self.assess(data)

    def test_endpoint_limits_are_separate_and_arrival_requires_final_geometry(self):
        data = fixture()
        run, native = data[2:]
        native["path"][0].update(x=.29, y=10.49)
        self.assess(data)
        native["path"][0].update(y=10.51)
        with self.assertRaisesRegex(ValueError, "start"):
            self.assess(data)
        native["path"][0].update(x=0, y=10)
        run.update(status="completed", failure=None)
        native.update(status="arrived", reason="arrived")
        with self.assertRaisesRegex(ValueError, "arrival"):
            self.assess(data)
        # Arrival after release can coexist with a stationary in-hold segment.
        final = dict(native["path"][-1], x=3.71, y=10.49, observedAtUtc="2026-11-27T10:00:02Z")
        native["path"].append(final)
        native.update(readCount=5, position={a: final[a] for a in "xyz"})
        result = self.assess(data)
        self.assertFalse(result["replanSuggested"])
        self.assertFalse(result["inputSent"])
        self.assertEqual("arrived", result["nativeOutcome"])
        self.assertIsNone(result["historicalStall"])
        self.assertEqual("native-arrival", result["replanSuppressedReason"])
        run["inputRecovery"] = {"kind": "native-continuous-move-recovery", "releaseSucceeded": True}
        with self.assertRaisesRegex(ValueError, "input-recovery"):
            self.assess(data)

    def test_dotnet_tick_order_and_exact_hold_boundaries(self):
        data = fixture()
        native = data[3]
        down = native["keySendEvents"][0]
        down.update(callStartedAtUtc="2026-11-27T10:00:00.1000002Z",
                    callCompletedAtUtc="2026-11-27T10:00:00.1000001Z")
        with self.assertRaisesRegex(ValueError, "call-window"):
            self.assess(data)
        down.update(callStartedAtUtc="2026-11-27T10:00:00Z",
                    callCompletedAtUtc="2026-11-27T10:00:00.2000001Z")
        self.assertEqual("insufficient-feedback", self.assess(data)["status"])
        down.update(callCompletedAtUtc="2026-11-27T10:00:00.2000000Z")
        native["path"][0]["observedAtUtc"] = "2026-11-27T11:00:00.2000001+01:00"
        self.assertEqual("insufficient-feedback", self.assess(data)["status"])
        native["path"][0]["observedAtUtc"] = "2026-11-27T11:00:00.2000000+01:00"
        self.assertEqual("stalled-candidate", self.assess(data)["status"])
        native["path"][0]["observedAtUtc"] = "2026-11-27T10:00:00.20000001Z"
        with self.assertRaises(ValueError):
            self.assess(data)

    def test_stationary_tail_and_gaps_at_seventh_digit_precision(self):
        data = fixture()
        native = data[3]
        native["keySendEvents"][1].update(callStartedAtUtc="2026-11-27T10:00:03Z",
                                          callCompletedAtUtc="2026-11-27T10:00:04Z")
        for stamps, expected in (
                (["00.2", "00.6", "01.0", "01.5", "02.0", "02.5"], "stalled-candidate"),
                (["00.2", "00.6", "01.05", "01.8", "02.55"], "stalled-candidate"),
                (["00.2", "00.6", "01.05", "01.8000001", "02.55"], "insufficient-feedback"),
                (["00.2", "00.6", "01.0", "01.5", "02.0", "02.4999999"], "forward-progress-candidate")):
            with self.subTest(stamps=stamps):
                native["path"] = [dict(native["path"][0], x=x, observedAtUtc="2026-11-27T10:00:" + t + "Z")
                                  for t, x in zip(stamps, [0, .4, 2, 2, 2, 2])]
                native.update(readCount=len(stamps), position={"x": 2, "y": 10, "z": 0})
                before = copy.deepcopy(data)
                result = self.assess(data)
                self.assertEqual(expected, result["status"])
                if expected == "stalled-candidate":
                    self.assertEqual(2, result["stationaryTailCandidate"]["distanceAlong"])
                    self.assertEqual(1.5, result["stationaryTailCandidate"]["durationSeconds"])
                self.assertEqual(before, data)

    def test_initial_guide_requires_an_ordered_matching_observation(self):
        data = fixture()
        native = data[3]
        first = native["path"][0]
        guide = {"index": 0, "name": "start", "position": {a: first[a] for a in "xyz"},
                 "observedAtUtc": first["observedAtUtc"]}
        self.assertFalse(self.assess(data)["initialGuideVerified"])
        native["passedWaypoints"] = [guide]
        self.assertTrue(self.assess(data)["initialGuideVerified"])
        for invalid in ([guide, guide], [dict(guide, index=False)], [dict(guide, name="end")],
                        [dict(guide, observedAtUtc=native["path"][1]["observedAtUtc"])],
                        [dict(guide, position=dict(guide["position"], z=.01))],
                        [dict(guide, observedAtUtc="2026-11-27T10:00:00.1000000Z")]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                native["passedWaypoints"] = invalid
                self.assess(data)
        native["passedWaypoints"] = [guide]
        data[0]["pointKinds"] = ["stop", "pass"]
        data[1]["routeHash"] = RouteProgress(data[0], identity=data[1]["identity"]).route_hash
        with self.assertRaisesRegex(ValueError, "ambiguous-guide"):
            self.assess(data)

    def test_pinned_inputs_are_bounded_and_reject_nonfinite_and_deep_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.json"
            def read(raw):
                path.write_bytes(raw)
                return read_pinned(path, hashlib.sha256(raw).hexdigest())
            for raw in (b'{"x":1e999}', b'{"x":NaN}', b'{"x":0,"x":1}'):
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    read(raw)
            with patch("scripts.waypoint_feedback_replay.MAX_SOURCE_BYTES", 2):
                self.assertEqual({}, read(b'{}'))
                with self.assertRaisesRegex(ValueError, "size-limit"):
                    read(b'{} ')
            with patch.object(json, "loads", side_effect=RecursionError):
                with self.assertRaisesRegex(ValueError, "nesting"):
                    read(b'{}')

    def test_sparse_window_is_insufficient_not_stall(self):
        data = fixture()
        data[3]["path"][2]["observedAtUtc"] = "2026-11-27T10:00:01.500Z"
        data[3]["path"][3]["observedAtUtc"] = "2026-11-27T10:00:01.700Z"
        self.assertEqual("insufficient-feedback", self.assess(data)["status"])

    def test_pinned_replay_and_cli_refuse_changed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = {key: Path(tmp)/ (key+".json") for key in
                     ("route", "checkpoint", "run_receipt", "native_receipt")}
            data = fixture()
            data[2]["inputReceiptPath"] = str(paths["native_receipt"])
            args = {}
            for key, doc in zip(paths, data):
                paths[key].write_text(json.dumps(doc)+"\n", encoding="utf-8")
                args[key] = paths[key]
                args[key+"_sha256"] = hashlib.sha256(paths[key].read_bytes()).hexdigest()
            # Bind the run to the actual route bytes, then update its own pin.
            data[2]["externalRouteSha256"] = args["route_sha256"]
            paths["run_receipt"].write_text(json.dumps(data[2]), encoding="utf-8")
            args["run_receipt_sha256"] = hashlib.sha256(paths["run_receipt"].read_bytes()).hexdigest()
            original = {p: p.read_bytes() for p in paths.values()}
            result = replay(**args)
            self.assertEqual("stalled-candidate", result["status"])
            self.assertEqual({"recordedPath": str(paths["native_receipt"]),
                              "mode": "original-path"}, result["nativeReceiptReference"])
            cli = [item for key, value in args.items() for item in ("--"+key.replace("_", "-"), str(value))]
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(0, main(cli))
            cli_result = json.loads(output.getvalue())
            self.assertEqual("stalled-candidate", cli_result["status"])
            self.assertEqual(data[3]["position"], cli_result["historicalStall"]["position"])
            self.assertEqual(data[3]["goal"], cli_result["historicalStall"]["goal"])
            self.assertEqual("held", cli_result["terminalObservation"]["phase"])
            self.assertEqual(original, {p: p.read_bytes() for p in paths.values()})
            paths["native_receipt"].write_text("{}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "hash-mismatch"):
                replay(**args)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, main(cli))


    def test_relocated_receipt_requires_exact_original_path_and_unchanged_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = {key: Path(tmp) / (key + ".json") for key in
                     ("route", "checkpoint", "run_receipt", "native_receipt")}
            data = fixture()
            args = {}
            for key, doc in zip(paths, data):
                paths[key].write_text(json.dumps(doc), encoding="utf-8")
                args[key] = paths[key]
                args[key + "_sha256"] = hashlib.sha256(paths[key].read_bytes()).hexdigest()
            data[2]["externalRouteSha256"] = args["route_sha256"]

            def pin_run(recorded):
                data[2]["inputReceiptPath"] = recorded
                paths["run_receipt"].write_text(json.dumps(data[2]), encoding="utf-8")
                args["run_receipt_sha256"] = hashlib.sha256(paths["run_receipt"].read_bytes()).hexdigest()

            # Original paths from either operating system need no old filesystem.
            for recorded in (r"C:\RR2\retained\input.jsonl", "/rr2-archive/input.jsonl"):
                with self.subTest(recorded=recorded):
                    pin_run(recorded)
                    before = {p: p.read_bytes() for p in paths.values()}
                    with self.assertRaisesRegex(ValueError, "native-receipt-reference-mismatch"):
                        replay(**args)
                    with self.assertRaisesRegex(ValueError, "relocation-reference-mismatch"):
                        replay(**args, recorded_native_receipt_path=recorded + ".other")
                    result = replay(**args, recorded_native_receipt_path=recorded)
                    self.assertEqual("stalled-candidate", result["status"])
                    self.assertEqual({"recordedPath": recorded, "mode": "explicit-relocation"},
                                     result["nativeReceiptReference"])
                    self.assertEqual(str(paths["native_receipt"].resolve()),
                                     result["sources"]["nativeReceipt"]["path"])
                    self.assertFalse(result["currentFreshnessVerified"])
                    self.assertFalse(result["inputSent"])
                    cli = [item for key, value in args.items()
                           for item in ("--" + key.replace("_", "-"), str(value))]
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(0, main(cli + ["--recorded-native-receipt-path", recorded]))
                    self.assertEqual(result["nativeReceiptReference"],
                                     json.loads(output.getvalue())["nativeReceiptReference"])
                    self.assertEqual(before, {p: p.read_bytes() for p in paths.values()})

            pin_run("relative/input.jsonl")
            with self.assertRaisesRegex(ValueError, "relocation-reference-mismatch"):
                replay(**args, recorded_native_receipt_path="relative/input.jsonl")
            recorded = r"C:\RR2\retained\input.jsonl"
            pin_run(recorded)
            paths["native_receipt"].write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "source-hash-mismatch"):
                replay(**args, recorded_native_receipt_path=recorded)


if __name__ == "__main__":
    unittest.main()
