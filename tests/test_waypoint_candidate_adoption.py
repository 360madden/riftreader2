import copy
import unittest
import json
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from scripts.waypoint_candidate_adoption import (_compare_candidate, _adoption_digest, validate_adopted_route,
    _full_native_route, _settled_stops, adopt_receipt_candidate, corroborate_reverse)
from tests.test_waypoint_navigation_candidate import sample, sign

CTX = {"version": 1, "zoneIdCandidate": "z1234567800000000", "rawZoneKey": 0x12345678,
       "source": "native-zone-receipt", "observedAtUtc": "2026-11-14T00:00:00Z",
       "playerKey": "player", "target": {"hostName": "AMD-DESKTOP", "executableSha256": "a" * 64}}


def native():
    return {"waypoints": [["start", 0, 2], ["stop", 1, 2], ["end", 2, 2]],
            "heights": [1, 1, 1], "pointKinds": ["pass", "pass", "pass"],
            "routeContext": copy.deepcopy(CTX), "recording": {"version": 1, "complete": True,
             "identity": {"runtimeIdentity": {"machine": "AMD-DESKTOP", "gameBuildSha256": "a"*64,
                                               "unitKey": "player"}}, "sources": ["physical-native-report"]}}


def run(c=None, n=None, context=None, direction="forward"):
    return _compare_candidate(c or sample(), n or native(), context or CTX, candidate_start=0,
                           candidate_end=1, native_start=0, native_end=2, direction=direction)


class AdoptionTests(unittest.TestCase):
    def test_control_pause_requires_released_stationary_samples_from_the_native_trace(self):
        stamps = ("2026-11-14T00:00:00.200Z", "2026-11-14T00:00:00.351Z")
        pos = {"x": 1.0, "y": 7.0, "z": 2.0}
        pair = [{"position": pos, "bearingDegrees": 90, "observedAtUtc": stamp} for stamp in stamps]
        samples = [{**pos, "bearing": 90, "observedAtUtc": stamp,
                    "observed": datetime.fromisoformat(stamp)} for stamp in stamps]
        record = {"position": pos, "releaseSucceeded": True, "desktopInputsDown": [],
                  "stationaryBefore": pair[0], "stationaryAfter": pair[1], "observedAtUtc": stamps[1]}
        receipt = {"controlPauseVersion": 1, "controlPauseReceipts": [record]}
        self.assertEqual({stamps[1]}, _settled_stops(receipt, samples))
        samples[1]["x"] += .1
        with self.assertRaisesRegex(ValueError, "did-not-match-walked-samples"):
            _settled_stops(receipt, samples)

    def test_watch_coordinate_scope_refuses_a_different_native_owner(self):
        c = sample()
        c["coordinates"]["transformToRr2Native"].update(
            scope="watch-pillar-corridor",
            owner={"machine": "LEGION", "gameBuildSha256": "a" * 64, "unitKey": "player"})
        sign(c)
        with self.assertRaisesRegex(ValueError, "watch-coordinate-scope-owner-mismatch"):
            run(c)

    def test_native_scope_checks_non_watch_owner_and_bounds_at_adoption_and_replay(self):
        c = sample()
        frame = c["coordinates"]["transformToRr2Native"]
        owner = {"machine": "amd-desktop", "gameBuildSha256": "A"*64, "unitKey": "player"}
        frame.update(scope="local-map", owner=owner, boundsXYZ=[0, 0, 1, 2, 2, 3])
        route = run(sign(c))
        meta = route["candidateAdoption"]
        meta["integritySha256"] = _adoption_digest(route)
        validate_adopted_route(route, meta["owner"], CTX, "forward")
        cases = [
            ({"owner": None}, "owner-mismatch"),
            ({"owner": dict(owner, machine="LEGION")}, "owner-mismatch"),
            ({"owner": dict(owner, gameBuildSha256="b"*64)}, "owner-mismatch"),
            ({"owner": dict(owner, unitKey="PLAYER")}, "owner-mismatch"),
            ({"boundsXYZ": None}, "invalid-coordinate-scope"),
            ({"boundsXYZ": [0, 0, 1, True, 2, 3]}, "invalid-coordinate-scope"),
            ({"boundsXYZ": [0, 0, 1, 0, 2, 3]}, "invalid-coordinate-scope"),
            ({"boundsXYZ": [0, 0, 1, 1.99, 2, 3]}, "outside-coordinate-scope"),
        ]
        for changes, reason in cases:
            with self.subTest(changes=changes):
                other = copy.deepcopy(c)
                other["coordinates"]["transformToRr2Native"].update(changes)
                with self.assertRaisesRegex(ValueError, reason):
                    run(sign(other))
                # Model a previously admitted route with a valid older digest.
                saved = copy.deepcopy(route)
                metadata = saved["candidateAdoption"]
                metadata["frame"] = other["coordinates"]
                metadata["integritySha256"] = _adoption_digest(saved)
                with self.assertRaisesRegex(ValueError, reason):
                    validate_adopted_route(saved, meta["owner"], CTX, "forward")

    def test_native_observations_must_stay_in_frame_even_inside_centerline_tolerance(self):
        c = sample()
        c["coordinates"]["transformToRr2Native"]["boundsXYZ"] = [0, 0, 1, 2, 1, 3]
        n = native()
        n["heights"][1] = 1.01
        with self.assertRaisesRegex(ValueError, "outside-coordinate-scope"):
            run(sign(c), n)

    def test_scoped_endpoints_cannot_snap_outside_the_box(self):
        for field in ("snappedGoalXYZ", "requestedGoalXYZ"):
            c = sample()
            c["coordinates"]["transformToRr2Native"]["boundsXYZ"] = [0, 0, 1, 2, 2, 3]
            c["query"][field] = [2.01, 1, 2]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "outside-coordinate-scope"):
                run(sign(c))

    def test_different_vertex_densities_and_reverse_preserve_stops(self):
        result = run()
        self.assertEqual(["pass", "pass"], result["pointKinds"])
        self.assertEqual("scoped correspondence only; no global transform, clearance or live authority",
                         result["candidateAdoption"]["qualification"])
        with self.assertRaisesRegex(ValueError, "independent-evidence"):
            run(direction="reverse")

    def test_stop_inserted_and_preserved(self):
        n = native()
        n["pointKinds"][1] = "stop"
        result = run(n=n)
        self.assertEqual(["pass", "stop", "pass"], result["pointKinds"])
        self.assertEqual(["stop", 1, 2], result["waypoints"][1])

    def test_execution_gate_context_owner_direction_and_integrity(self):
        result = run()
        result["candidateAdoption"]["integritySha256"] = _adoption_digest(result)
        identity = result["candidateAdoption"]["owner"]
        validate_adopted_route(result, identity, CTX, "forward")
        gui_roundtrip = copy.deepcopy(result)
        gui_roundtrip.pop("pointKinds")
        gui_roundtrip["waypoints"] = [[name, round(x, 6), round(z, 6)] for name, x, z in gui_roundtrip["waypoints"]]
        validate_adopted_route(gui_roundtrip, identity, CTX, "forward")
        with self.assertRaisesRegex(ValueError, "direction"):
            validate_adopted_route(result, identity, CTX, "reverse")
        with self.assertRaisesRegex(ValueError, "owner"):
            validate_adopted_route(result, {**identity, "unitKey": "other"}, CTX, "forward")
        with self.assertRaisesRegex(ValueError, "context"):
            validate_adopted_route(result, identity, None, "forward")
        result["waypoints"][0][1] += 1
        with self.assertRaisesRegex(ValueError, "integrity"):
            validate_adopted_route(result, identity, CTX, "forward")
        validate_adopted_route(native(), identity, None, "forward")

    def test_reverse_requires_corresponding_return_and_refuses_reseal(self):
        route = run()
        route["candidateAdoption"]["integritySha256"] = _adoption_digest(route)
        c = sample()
        c["points"].reverse()
        c["query"] = {"requestedStartXYZ": [2, 1, 2], "snappedStartXYZ": [2, 1, 2],
                      "requestedGoalXYZ": [0, 1, 2], "snappedGoalXYZ": [0, 1, 2]}
        sign(c)
        n = native()
        for key in ("waypoints", "heights", "pointKinds"):
            n[key].reverse()
        with tempfile.TemporaryDirectory() as folder:
            receipt = Path(folder) / "receipt.json"
            receipt.write_text("{}")
            with patch("scripts.waypoint_candidate_adoption._full_native_route", return_value=n):
                bidirectional = corroborate_reverse(route, c, [receipt], receipt, candidate_start=0,
                                                   candidate_end=1, native_start=0, native_end=2)
                validate_adopted_route(bidirectional, route["candidateAdoption"]["owner"], CTX, "reverse")
                route["waypoints"][0][1] += 1
                with self.assertRaisesRegex(ValueError, "integrity"):
                    corroborate_reverse(route, c, [receipt], receipt, candidate_start=0,
                                        candidate_end=1, native_start=0, native_end=2)

    def test_sparse_receipt_cannot_bridge_unknown_distance(self):
        with tempfile.TemporaryDirectory() as folder:
            receipt, zone = Path(folder) / "receipt.json", Path(folder) / "zone.json"
            receipt.write_text(json.dumps({"status": "arrived", "inputSent": True,
                "releaseSucceeded": True, "desktopInputsDown": [], "path": [
                    {"x": 0, "y": 1, "z": 2, "bearing": 0, "observedAtUtc": "2026-11-14T00:00:00Z"},
                    {"x": 10, "y": 1, "z": 2, "bearing": 0, "observedAtUtc": "2026-11-14T00:00:01Z"}]}))
            zone.write_text("{}")
            with patch("scripts.export_continuous_route.export_route", return_value=native()):
                with self.assertRaisesRegex(ValueError, "discontinuity"):
                    _full_native_route([receipt], zone)

    def test_bend_and_other_floor_rejected(self):
        for axis, value in (("heights", 3), ("waypoints", 3)):
            n = native()
            if axis == "heights": n[axis][1] = value
            else: n[axis][1][2] = value
            with self.subTest(axis=axis), self.assertRaisesRegex(ValueError, "outside-bound"):
                run(n=n)

    def test_context_owner_and_partial_fail_closed(self):
        n = native()
        n["routeContext"]["playerKey"] = "someone-else"
        with self.assertRaisesRegex(ValueError, "owner-mismatch"): run(n=n)
        n = native()
        del n["routeContext"]
        with self.assertRaisesRegex(ValueError, "matching-zone"): run(n=n)
        c = sample(); c["status"] = "partial"; sign(c)
        with self.assertRaisesRegex(ValueError, "complete-candidate"): run(c=c)

    def test_unbounded_snap_and_unknown_transform_fail(self):
        c = sample(); c["query"]["snappedGoalXYZ"] = [3, 1, 2]; sign(c)
        with self.assertRaisesRegex(ValueError, "snap-outside"): run(c=c)
        c = sample(); c["coordinates"]["transformToRr2Native"]["kind"] = "unknown"; sign(c)
        with self.assertRaisesRegex(ValueError, "identity-frame"): run(c=c)


    def test_receipt_or_zone_change_after_native_read_is_not_resealed(self):
        # A later receipt hash must never describe bytes different from the
        # ones accepted by the native-route reader.
        for changed_source in ("receipt", "zone"):
            with self.subTest(changed_source=changed_source), tempfile.TemporaryDirectory() as folder:
                receipt = Path(folder) / "receipt.json"
                zone = Path(folder) / "zone.json"
                receipt.write_text("original receipt")
                zone.write_text("original zone")

                def replace_after_read(receipts, zone_path):
                    path = receipt if changed_source == "receipt" else zone
                    path.write_text("changed after native read")
                    return native()

                with patch("scripts.waypoint_candidate_adoption._full_native_route", side_effect=replace_after_read):
                    with self.assertRaisesRegex(ValueError, "native-evidence-changed"):
                        adopt_receipt_candidate(sample(), [receipt], zone,
                            candidate_start=0, candidate_end=1,
                            native_start=0, native_end=2, direction="forward")


    def test_reverse_evidence_change_after_native_read_is_not_resealed(self):
        route = run()
        route["candidateAdoption"]["integritySha256"] = _adoption_digest(route)
        reverse = sample()
        reverse["points"].reverse()
        reverse["query"] = {"requestedStartXYZ": [2, 1, 2], "snappedStartXYZ": [2, 1, 2],
                            "requestedGoalXYZ": [0, 1, 2], "snappedGoalXYZ": [0, 1, 2]}
        sign(reverse)
        replay = native()
        for key in ("waypoints", "heights", "pointKinds"):
            replay[key].reverse()
        for changed_source in ("receipt", "zone"):
            with self.subTest(changed_source=changed_source), tempfile.TemporaryDirectory() as folder:
                receipt = Path(folder) / "receipt.json"
                zone = Path(folder) / "zone.json"
                receipt.write_text("original receipt")
                zone.write_text("original zone")

                def replace_after_read(receipts, zone_path):
                    path = receipt if changed_source == "receipt" else zone
                    path.write_text("changed after reverse native read")
                    return replay

                with patch("scripts.waypoint_candidate_adoption._full_native_route", side_effect=replace_after_read):
                    with self.assertRaisesRegex(ValueError, "native-evidence-changed"):
                        corroborate_reverse(route, reverse, [receipt], zone,
                            candidate_start=0, candidate_end=1,
                            native_start=0, native_end=2)


if __name__ == "__main__": unittest.main()
