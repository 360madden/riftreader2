"""Offline west approach proof and conservative truncation. No live sources."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import waypoint_bridge_fence as fence
from scripts.waypoint_corridor import join_approach, substitute


def corridor():
    def read(name):
        return json.loads((Path(__file__).parent/"fixtures"/name).read_bytes())
    return join_approach(substitute(read("watch_bridge_plaza.json"), read("watch_east_detour.json")),
                         read("watch_west_approach.json"), 92)


class BridgeFenceTests(unittest.TestCase):
    def setUp(self):
        self.route = corridor()

    def test_full_reach_stops_before_the_endpoint_and_tube_only_limits(self):
        result = fence.audit_corridor(self.route)
        self.assertEqual(result["arrivalOnly"]["lastGoal"], 129)
        self.assertEqual(result["tubeOnly"]["lastGoal"], 128)
        stop = result["checkpoint"]
        self.assertEqual(stop["lastGoal"], 116)
        self.assertEqual(stop["goalXYZ"], self.route["pointsXYZ"][116])
        self.assertEqual(stop["firstBlockedGoal"], 117)
        self.assertGreater(stop["minimumReservedSlackX"], .97)
        self.assertGreater(stop["blockedCenterUpperX"], result["centerXStrictUpper"])
        self.assertAlmostEqual(result["centerXStrictUpper"], 7224.147912163451-.5-.050001-.01-.30-1e-7)
        self.assertTrue(result["requestedGoalFenced"])
        self.assertTrue(result["simulationOnly"] and result["STOP"])
        self.assertFalse(result["executionEligible"] or result["worldCollisionVerified"]
                         or result["archivedReplayChecked"] or result["navigationQualified"])
        self.assertNotIn("pointsXYZ", result)

    def test_requested_goal_respects_previous_legs_and_stays_stopped(self):
        for index in (0, 116, 117, 128, 129, 279):
            result = fence.audit_corridor(self.route, requested_goal=index)
            self.assertEqual(result["requestedGoalFenced"], index > 116)
            self.assertTrue(result["STOP"])
        for index in (True, -1, 280, 116.0):
            with self.assertRaises(ValueError):
                fence.audit_corridor(self.route, requested_goal=index)

    def test_no_scope_substitution_skip_reverse_or_coordinate_edit(self):
        for action in ("skip", "reverse", "height", "authority"):
            route = deepcopy(self.route)
            points = route["pointsXYZ"]
            if action == "skip":
                points.pop(121)  # Repeated observation.
                route["pointCount"] -= 1
            elif action == "reverse":
                points.reverse()
            elif action == "height":
                points[120][1] += .000001
            else:
                route["STOP"] = False
            with self.subTest(action=action), self.assertRaises(ValueError):
                fence.audit_corridor(route)

    def test_leg_returning_to_west_does_not_undo_veto(self):
        west = [fence.CENTER_LIMIT-10, 0, 0]
        east = [fence.CENTER_LIMIT+1, 5000, -1000]
        result = fence._fence([west, east, west], 2)
        self.assertEqual(result["checkpoint"]["lastGoal"], 0)
        self.assertTrue(result["requestedGoalFenced"])
        self.assertIsNone(fence._fence([east, west], 0)["checkpoint"]["lastGoal"])

    def test_touching_limit_is_blocked_including_start_observation_error(self):
        x = fence.CENTER_LIMIT
        result = fence._prefix([[0, 0, 0], [1, 0, 0]], [x-1, x])
        self.assertEqual(result["firstBlockedGoal"], 1)
        start = [x-6-.305, 0, 0]
        result = fence._fence([start, [start[0]+.2, 0, 0]], 1)
        self.assertIsNone(result["tubeOnly"]["firstBlockedGoal"])
        self.assertTrue(result["requestedGoalFenced"])

    def test_arrival_assignment_is_latest_chronological_including_repeats(self):
        a, b, c = ([x, 0, 0] for x in (0, 1, 2))
        self.assertEqual(fence._latest_arrivals([a, b, b, c], [a, b, a, c, b]), [0, 1, 1, 3])
        with self.assertRaisesRegex(ValueError, "chronological"):
            fence._latest_arrivals([a, b, c], [a, c, b])

    def test_intermediate_excursion_before_latest_arrival_is_not_ignored(self):
        a, b, c = ([x, 0, 0] for x in (7200, 7201, 7300))
        risk = [fence.CENTER_LIMIT-.5, 50, 0]
        track = dict(jump=0, goals=3, trace=[a, b, c], continuousXYZ=[a, b, risk, b, c])
        with self.assertRaisesRegex(ValueError, "reaches deck"):
            fence._check_arc([a, b, c], track, 1)
        track["continuousXYZ"] = [a, b, risk, c]
        self.assertEqual(fence._check_arc([a, b, c], track, 1)["lastPossibleArrivalVertex"], 1)
        track["continuousXYZ"] = [a, risk, c]
        with self.assertRaisesRegex(ValueError, "omitted pulse"):
            fence._check_arc([a, b, c], track, 1)

    def test_digest_and_offline_flags_are_independently_required(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"model.json"
            path.write_text(json.dumps(dict(fence.FLAGS)), encoding="ascii")
            with self.assertRaisesRegex(ValueError, "changed"):
                fence._load(path, fence.MODEL)
            path.write_text(json.dumps(dict(fence.FLAGS, STOP=False)), encoding="ascii")
            with self.assertRaisesRegex(ValueError, "authority"):
                fence._load(path, fence.hashlib.sha256(path.read_bytes()).hexdigest().upper())

    def test_cli_returns_veto_for_any_requested_goal_beyond_cut(self):
        for goal in (116, 117):
            result = fence.audit_corridor(self.route, requested_goal=goal)
            with patch.object(fence, "review", return_value=result), redirect_stdout(io.StringIO()) as output:
                code = fence.main(["offline", "--goal-index", str(goal)])
            self.assertEqual(code, int(goal == 117))
            self.assertTrue(json.loads(output.getvalue())["STOP"])
