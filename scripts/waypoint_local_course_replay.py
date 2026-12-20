"""Stopped replay of the retained LEGION courses and bounded one-way approaches.

Use only in a standalone simulator. Synthetic poses, time and key receipts feed
the ordinary controller. No game process or input adapter is instantiated.
Pose perturbations, midpoint delay and repeated speed are stress scenarios.
They give neither absolute motion bounds nor permission to follow a course.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import nullcontext
from copy import copy
from dataclasses import astuple, dataclass, replace
from functools import lru_cache
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_turn_sweep as sim
from scripts.movement_controller import MovementError, MovementHalted, Position, planar_distance
from scripts.waypoint_grade_pulse import EXCESS_MS, SPEED_PER_MS
from scripts.waypoint_heading import approach_plan, heading_error
from scripts.waypoint_local_course import ARRIVAL, LIMITS, LATERAL, PADDING, RADIAL, _heading
from scripts.waypoint_navigation_candidate import _read_document, MAX_CANDIDATE_BYTES
from scripts.waypoint_terrain_feedback import TerrainFeedback

wp = sim.wp
PINS = {
    "straight": "EC847D98313FA1AFEDDB0B5C22150D9A7830236CDD496CD1CD03A6FAFF96E3D1",
    "turn": "72278009F449E98375295DCC1992DCC16C644546275117D60DDF498354550CDE",
}
# Project lane-02 pulse 1 (fast) and 2 (low delay) onto -38.08023773 degrees.
# The requested 150 ms plus observed midpoint delay is not an engine clock.
FAST = (6.50278828, 16.62805, -.000208152)
LOW_DELAY = (5.81635285, 3.6977, -.000501895)
# navigation-live-02/turn-{03,04}/result.json. Signed displacement, requested
# duration and midpoint duration. Cycle these D responses in observed order.
RIGHT = ((-27.25045010770043, 150, 159.1894), (-26.64787262163668, 150, 156.70855),
         (-26.903539748336357, 150, 163.11075), (-6.181346956940558, 34, 40.66055),
         (-27.118315415224913, 150, 165.4796), (-28.36472954274393, 150, 163.8305),
         (-21.650989301375603, 123, 130.35795))


@dataclass(frozen=True)
class Stress:
    name: str
    profile: tuple = sim.W_PROFILES[1]
    phase: int = 0
    y_bias: float = .010
    yaw: float = 0.
    z_axis: bool = False
    cycle_d: bool = False


CASES = (Stress("nominal"), Stress("low-delay", LOW_DELAY), Stress("fast", FAST),
         Stress("slow", sim.W_PROFILES[3]), Stress("fast-positive", FAST, 1),
         Stress("fast-negative", FAST, -1), Stress("drift", LOW_DELAY, 1, yaw=.08),
         Stress("fast-z-positive", FAST, 1, z_axis=True),
         Stress("fast-z-negative", FAST, -1, z_axis=True),
         Stress("recent-d", cycle_d=True),
         Stress("recent-d-fast", FAST, 1, y_bias=.01176, cycle_d=True),
         Stress("recent-d-low-delay", LOW_DELAY, -1, y_bias=.01176, z_axis=True, cycle_d=True))
CHALLENGES = (Stress("extra-travel", (sim.W_SEED*1200, 30., 0.)),
              Stress("prediction-extreme", (sim.W_SEED*1300, 50., 0.)),
              Stress("full-independent-y", FAST, 1, y_bias=.020327))


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def prepare(root, course, subdivisions):
    _require(course in PINS and type(subdivisions) is int and 3 <= subdivisions <= 5,
             "unknown course or segment count")
    data, digest = _read_document(root/"long-corridor"/f"course-{course}-01.json", MAX_CANDIDATE_BYTES)
    _require(digest == PINS[course] and data["modelPassed"] and all(data[k] is v for k, v in LIMITS.items()),
             "changed or unstopped course")
    floor = root/"livecheck-position-01/terrain-6912-3072.obj"
    refs = [(root/"livecheck-archive-02"/name, pin)
            for name, pin in zip(("local-square.json", "local-out.json"), data["referenceSha256"])]
    legs = []
    origin = Position(*data["origin"])
    for end in (data["via"], data["terminalXYZ"]):
        dx, dz = end[0]-origin.x, end[2]-origin.z
        length = math.hypot(dx, dz)/subdivisions
        angle = _heading(dx, dz)
        for _ in range(subdivisions):
            guard = TerrainFeedback(floor, refs, origin, angle, length, lateral=LATERAL, padding=PADDING)
            _require(guard.model["meshSha256"] == data["meshSha256"], "terrain changed")
            # The same rectangle and fixed faces serve the opposite direction.
            guard.check = lru_cache(maxsize=4096)(guard.check)
            guard.sample = lru_cache(maxsize=4096)(guard.sample)
            goal = guard.goal(length)
            guard.check(origin)
            guard.check(goal)
            legs.append((origin, goal, guard))
            origin = goal
        _require(math.dist((origin.x, origin.z), end[::2]) < 1e-7, "missed junction")
    return data, legs


class CourseModel(sim.LaneModel):
    def __init__(self, origin, heading, stress):
        super().__init__(heading, stress.profile, None, stress.yaw, 0.)
        self.x, self.z = origin.x, origin.z
        self.stress = stress
        self.phase = stress.phase
        self.maxima = dict(startDistance=0., lateral=0., heightBound=0., observedStepY=0.,
                           predictedTravel=0., peakDrift=0., pulseOvershoot=0., arrivalXZ=0.,
                           heldEndpointXZ=0., legSeconds=0., actualTravel=0.)
        self.latest = self.step = None
        self.stage = "initial"
        self.turn_index = 0

    def peak(self, key, value):
        self.maxima[key] = max(self.maxima[key], value)

    def point(self, x, z):
        return Position(x, self.guard.sample(x, z), z)

    def read(self):
        self.clock.sleep(self.read_seconds)
        point = self.point(self.x, self.z)
        self.ideal = point
        # Alternate bounded independent read errors, including at rest.
        phase = self.phase
        self.phase = -phase
        dx, dz = (0., .010) if self.stress.z_axis else (.010, 0.)
        obs = Position(point.x+dx*phase, point.y+self.stress.y_bias*phase, point.z+dz*phase)
        check = self.guard.check(obs)
        self.peak("heightBound", check["heightBound"])
        self.peak("lateral", abs(check["lateral"]))
        self.latest = wp.Snapshot(obs, heading_error(self.bearing+.1*phase, 0),
                                  self.clock.monotonic(), "offline")
        if self.step is not None:
            self.peak("observedStepY", abs(obs.y-self.step.y))
            self.step = None
            _require(wp.spatial_distance(point, obs) < .020, "helper vs facing")
        return self.latest

    def begin(self, stage, target):
        self.stage, self.target = stage, target
        self.started, self.initial = self.clock.monotonic(), len(self.keys)
        return wp.TripBudget(self.started)

    def pulse(self, action, *, focus):
        before = self.latest
        used = len(self.keys)-self.initial
        angle = abs(heading_error(self.target, before.bearing))
        _require(used < 5 and self.clock.monotonic()-self.started < (16 if self.stage == "turn" else 15),
                 "local pulse or time limit")
        if action.key != "w":
            _require(angle <= 100 if self.stage == "turn" else angle <= 35 and used < 2, "turn limit")
            if self.stress.cycle_d and action.key == "d":
                degrees, requested, midpoint = RIGHT[self.turn_index % len(RIGHT)]
                self.turn_index += 1
                start, self.delay = self.bearing, midpoint-requested
                receipt = super().pulse(action, focus=focus)
                self.delay = None
                self.bearing = heading_error(start+degrees*receipt["observedMilliseconds"]/midpoint, 0)
                return receipt
            return super().pulse(action, focus=focus)
        _require(self.stage == "leg" and angle <= 4, "translation heading")
        estimate = self.guard.predict(before.position, self.goal, action, self.calibrations(before)["w"])
        self.peak("predictedTravel", estimate["maxTravel"])
        x, z = self.x, self.z
        self.step = before.position
        receipt = super().pulse(action, focus=focus)
        pts = [self.point(x, z), self.point((x+self.x)/2, (z+self.z)/2), self.point(self.x, self.z)]
        self.peak("actualTravel", planar_distance(pts[0], pts[-1]))
        checked = self.guard.trace(before.position, self.goal, pts, leg_start=self.anchor,
                                   max_travel=estimate["maxTravel"])
        self.peak("pulseOvershoot", checked["overshoot"])
        self.peak("heightBound", checked["maxHeightBound"])
        self.peak("lateral", checked["maxLateral"])
        return receipt

    def settle(self):
        check = wp.verify_stopped_pose(self)
        _require(check["status"] == "pass", check.get("reason", "unsettled"))
        self.peak("peakDrift", check["xyzDrift"])
        if self.stage == "leg":
            for pose in check["samples"]:
                distance = planar_distance(Position(**pose["position"]), self.goal)
                self.peak("heldEndpointXZ", distance)
                _require(distance+sim.BOUNDS.horizontal_error <= .30, "endpoint left arrival disk")

    def turn(self, goal):
        # Split a reversal at a stationary midpoint, recomputing from current
        # observations. No 180-degree dispatch under a 100-degree stage cap.
        stages = []
        for parts in (2, 1):
            current = wp.read_stationary(self, self.clock)
            desired = _heading(goal.x-current.position.x, goal.z-current.position.z)
            angle = heading_error(desired, current.bearing)/parts
            _require(abs(angle) <= 100, "standalone heading limit")
            target = heading_error(current.bearing+angle, 0)
            budget = self.begin("turn", target)
            wp.align_heading(self, target, current, self.clock, self.clock, budget,
                             lambda _: None, focus=False)
            self.settle()
            stages.append(dict(target=target, pulses=budget.pulses))
        return stages

    def leg(self, goal):
        self.stage = "preflight"
        current = wp.read_stationary(self, self.clock)
        return self.walk(current, goal)

    def walk(self, current, goal, *, forward_limit=150, lane_bearing=None, reacquire=False):
        self.anchor, self.goal = current.position, goal
        distance = planar_distance(self.anchor, goal)
        self.peak("startDistance", distance)
        _require(.30 < distance <= 3.25, "local distance limit")
        target = _heading(goal.x-self.anchor.x, goal.z-self.anchor.z)
        _require(abs(heading_error(target, current.bearing)) <= 35, "heading scope")
        trim = lane_bearing is not None and forward_limit > 100
        row = wp.run_leg(self, goal.x, goal.z, self.clock, focus=False, reservation=self.clock,
                         budget=self.begin("leg", target), face_waypoints=True, goal_y=goal.y,
                         arrival_bounds=sim.BOUNDS, maximum_pulse_ms=forward_limit, lane_bearing=lane_bearing,
                         entry_trim=trim, reviewed_heading=target if reacquire and trim else None)
        self.peak("legSeconds", row["elapsedSeconds"])
        self.settle()
        error = math.hypot(goal.x-self.x, goal.z-self.z)
        self.peak("arrivalXZ", error)
        _require(error <= .30 and row["allPulsesReleased"], "missed true arrival")
        return dict(actualError=error, reportedError=row["distance"], pulses=row["pulses"],
                    turnPulses=row["turnPulses"], endpointXYZ=astuple(self.point(self.x, self.z)))


def _simulated_bridge(guard):
    model = guard.model
    if model.get("schema") != "rr2.simulated-bridge-strip/1":
        return False
    _require(all(model.get(k) is v for k, v in LIMITS.items())
             and type(guard.forward_limit) is int and guard.forward_limit in (125, 140),
             "invalid stopped bridge strip")
    return True


def bridge_interruption_check(legs):
    """Observe releases on the simulated bridge suffix. Never select a live checkpoint."""
    bridge = legs[-48:]
    _require(len(bridge) == 48 and all(_simulated_bridge(g) for _, _, g in bridge)
             and not any(_simulated_bridge(g) for _, _, g in legs[:-48])
             and all(a[1] == b[0] for a, b in zip(legs, legs[1:])), "incomplete simulated bridge")
    indices = {g: i for i, (_, _, g) in enumerate(bridge)}
    _require(len(indices) == 48, "duplicate simulated bridge guide")
    stations = [a for a, _, _ in bridge] + [bridge[-1][1]]
    for a, b, g in bridge:
        _require(g.origin == a and g.length > 0 and abs(g.length-planar_distance(a, b)) < 1e-8
                 and math.hypot(b.x-a.x-g.s*g.length, b.z-a.z-g.c*g.length) < 1e-8,
                 "mismatched simulated bridge guide")
    report = dict(bridgeReleases=0, anchor=0, interior=0, withheld=0, endStops=0,
                  face=0, walk=0, beforeArrival=0, **LIMITS, automaticResume=False,
                  scope="Hypothetical fresh reviews on the bridge simulation only. "
                        "Withheld includes matches before approach arrival. No physical restart.")
    outer = ARRIVAL + RADIAL
    approach = ARRIVAL - sim.BOUNDS.horizontal_error - sim.BOUNDS.approach_reserve

    @lru_cache(maxsize=32768)
    def locate(x, z):
        near = [k for k, p in enumerate(stations) if math.hypot(p.x-x, p.z-z) <= outer]
        if len(near) > 1 or near == [0]:
            return None  # The Watch fence is never a bridge restart.
        touched = []
        for k, (a, _, g) in enumerate(bridge):
            dx, dz = x-a.x, z-a.z
            along, side = g.s*dx+g.c*dz, g.c*dx-g.s*dz
            if 0 <= along <= g.length and abs(side) <= outer:
                touched.append((k, min(along, g.length-along), abs(side)))
        if near:
            k = near[0]
            p = stations[k]
            if any(j not in (k-1, k) for j, _, _ in touched):
                return None
            if k == len(bridge):
                return "endStops", k
            if math.hypot(p.x-x, p.z-z)+RADIAL <= ARRIVAL:
                return "anchor", k
        elif len(touched) == 1:
            k, clearance, side = touched[0]
            if clearance > outer and side+RADIAL <= ARRIVAL:
                return "interior", k
        return None

    def observe(guard, actual, pose):
        if guard not in indices:
            return
        report["bridgeReleases"] += 1
        i = indices[guard]
        obs = pose.position
        other = Position(2*actual.x-obs.x, 2*actual.y-obs.y, 2*actual.z-obs.z)
        points = obs, actual, other
        found = [locate(p.x, p.z) for p in points]
        next_kind = "endStops" if i+1 == len(bridge) else "anchor"
        _require(all(v in (None, ("interior", i), (next_kind, i+1)) for v in found),
                 "bridge reentry would skip or repeat a guide")
        if None in found or len(set(found)) != 1:
            report["withheld"] += 1
            return
        kind, j = found[0]
        # The same observation goes to record_feedback. A .29 anchor match
        # alone must not advance a stage still outside the .27 approach disk.
        if j != i and planar_distance(obs, bridge[i][1]) > approach:
            report["beforeArrival"] += 1
            report["withheld"] += 1
            return
        _, target, selected = bridge[min(j, len(bridge)-1)]
        try:
            for p in points:
                _require(wp.spatial_distance(obs, p) <= .02, "inconsistent bridge readings")
                selected.check(p)
            if kind != "endStops":
                plan = approach_plan(obs, pose.bearing, target, sim.TURN_SEEDS,
                                     forward_limit=selected.forward_limit, split_long_turns=True)
                report[plan["action"]] += 1
        except ValueError:
            report["withheld"] += 1
            return
        report[kind] += 1

    return report, observe


class _TurnPreview:
    """Preview a correction along three aligned Watch lanes in the standalone simulator."""

    @staticmethod
    def _responses(groups, key):
        rows = groups.get((key, True))
        _require(isinstance(rows, tuple) and len(rows) == 3, "missing long turn preview group")
        pairs = [(abs(sim.TURN_RATES[key]), sim.TURN_DELAYS[key])]
        for row in rows:
            _require(isinstance(row, tuple) and len(row) == 4
                     and all(type(v) in (int, float) and math.isfinite(v) for v in row)
                     and type(row[0]) is int and 40 < row[0] <= 150 and 0 <= row[1] <= 50
                     and .05 <= row[2]*(1 if key == "a" else -1) <= .5 and row[3] == 0,
                     "invalid long turn preview response")
            pairs.append((abs(row[2]), row[1]))
        return pairs

    def __init__(self, legs, groups):
        self.pairs = {} if groups is None else {k: self._responses(groups, k) for k in ("a", "d")}
        self.lanes, self.future = {}, {}
        self.report = dict(changes=[], reversalLegs=[], adjacentReversalLegs=[], fourTurnLegs=[])
        self.previous = ""
        for i, (origin, goal, guard) in enumerate(legs, 1):
            if _simulated_bridge(guard):
                continue
            model = guard.model
            _require(model.get("schema") == "rr2.local-corridor/1" and model.get("modelPassed") is True
                     and all(model.get(k) is v for k, v in LIMITS.items() if k != "hostileClearanceVerified")
                     and model.get("hostileClearanceVerified", False) is False
                     and getattr(guard, "split_long_turns", False) is True,
                     "turn preview requires stopped approach lanes")
            lane = model.get("bearing")
            _require(type(lane) in (int, float) and -180 <= lane <= 180 and guard.length > 0
                     and (i == 1 or planar_distance(origin, guard.origin) < 1e-8)
                     and math.hypot(goal.x-guard.origin.x-guard.length*math.sin(math.radians(lane)),
                                    goal.z-guard.origin.z-guard.length*math.cos(math.radians(lane))) < 1e-8,
                     "mismatched turn preview lane")
            self.lanes[i] = lane
            if all(j in self.lanes and abs(heading_error(self.lanes[j], lane)) <= 1e-6 for j in (i-2, i-1)):
                self.future[i-2] = goal
        _require(self.lanes, "no approach for turn preview")

    def record(self, index, keys):
        if index not in self.lanes:
            return
        turns = "".join(k for k in keys if k != "w")
        if len(set(turns)) > 1:
            self.report["reversalLegs"].append(index)
        if len(turns) >= 4:
            self.report["fourTurnLegs"].append(index)
        if (turns and self.previous and turns[0] != self.previous and index-1 in self.lanes
                and abs(heading_error(self.lanes[index], self.lanes[index-1])) <= 1e-6):
            self.report["adjacentReversalLegs"].append(index)
        self.previous = turns[-1:]

    def correction(self, model, index):
        if index not in self.future:
            return nullcontext()
        endpoint = self.future[index]
        ray = _heading(endpoint.x-model.anchor.x, endpoint.z-model.anchor.z)
        ordinary = wp.choose_turn

        def choose(current, target, rates, *, trim=False):
            _require(wp.time is model.clock and model.stage == "turn" and model.reacquire
                     and target == model.target and current == model.latest.bearing,
                     "unexpected turn preview context")
            action = ordinary(current, target, rates, trim=trim)
            if (action is None or trim or len(model.keys) == model.initial or action.hold_ms < 80
                    or abs(heading_error(self.lanes[index], target)) > 4):
                return action
            # Keep the original first waypoint and heading gates. Predict
            # only the duration, using paired rate and delay observations.
            key, original = action.key, action.hold_ms
            pairs = self.pairs[key]
            goal = abs(action.error_degrees)
            span = math.floor(4 / abs(rates[key]))
            low = max(80, original-span, math.ceil(max((goal-3.5)/r-d for r, d in pairs)))
            high = min(150, original+span, math.floor(min((goal+3.5)/r-d for r, d in pairs)))
            if low > high:
                return action  # No request keeps every modeled response within the trim threshold.
            desired = heading_error(ray, current)*(1 if key == "a" else -1)
            # Nearest midpoint of the highest and lowest predicted yaw.
            # Solve max_i v_i(t) + min_j v_j(t) = 2*desired for increasing
            # v_i(t) = rate_i * (t + delay_i), then clamp to the modeled interval.
            duration = max(min((2*desired-r*d-s*e)/(r+s) for s, e in pairs) for r, d in pairs)
            proposed = min(high, max(low, round(duration)))
            if proposed == original:
                return action
            self.report["changes"].append(dict(leg=index, key=key, originalMs=original, requestedMs=proposed))
            return replace(action, hold_ms=proposed)

        return patch.object(wp, "choose_turn", choose)


class _ApproachModel(CourseModel):
    def __init__(self, origin, heading, stress, *, foot_height=None, responses=None, on_release=None, reacquire=False):
        super().__init__(origin, heading, stress)
        self.foot_height = foot_height
        self.responses = responses
        self.on_release = on_release
        self.reacquire = reacquire
        self.maximum_pulses = 0
        self.reserve_holds = Counter()
        self.reserve_ms = None

    def bridge_limit(self, controller, position, lane, maximum):
        """Test a shorter penultimate W while two stage slots remain."""
        _require(wp.time is self.clock and self.stage == "leg" and self.reacquire
                 and position is self.latest.position and lane == self.guard.model["bearing"]
                 and maximum == self.forward_limit and _simulated_bridge(self.guard),
                 "unexpected bridge simulation context")
        self.reserve_ms = None
        if len(self.keys)-self.initial >= 4 or controller.action_count >= 3:
            return maximum
        remaining = ((controller.goal.x-position.x)*self.guard.s
                     + (controller.goal.z-position.z)*self.guard.c)
        # Use the historical W envelope only to shorten the proposal. Leave
        # room for the .31 lane boundary plus two opposing .01 read errors.
        cap = math.ceil((remaining - (ARRIVAL+3*RADIAL)) / SPEED_PER_MS - EXCESS_MS) - 1
        if not 80 <= cap < maximum:  # The historical W stress envelope starts at 80 ms.
            return maximum
        # Ask the ordinary controller without consuming its action or budget.
        # The actual decision still checks elapsed time and all other limits.
        preview = copy(controller)
        preview.maximum_pulse_ms = maximum
        action = preview.decide(position, 0.)
        if (action is None or action.hold_ms != maximum
                or action.predicted_distance_after <= controller.approach_tolerance):
            return maximum
        self.reserve_ms = cap
        return cap

    def response(self, key, hold):
        if self.responses is None:
            return super().response(key, hold)
        rate, delay, lateral = self.responses(key, hold)
        _require(all(type(v) in (int, float) and math.isfinite(v) for v in (rate, delay, lateral))
                 and 0 <= delay <= 50 and (rate < 0 if key == "d" else rate > 0)
                 and (key == "w" or lateral == 0), "invalid simulated response")
        return rate, delay, lateral

    def point(self, x, z):
        if self.foot_height is None:
            return super().point(x, z)
        y = self.foot_height(self.guard, x, z)
        _require(type(y) in (int, float) and -sys.float_info.max <= y <= sys.float_info.max,
                 "invalid simulated foot height")
        return Position(x, y, z)

    def read(self):
        after_walk = self.step is not None
        pose = super().read()
        if after_walk and self.on_release is not None:
            self.on_release(self.guard, self.ideal, pose)
        if self.stage == "turn":
            _require(wp.spatial_distance(pose.position, self.anchor) < wp.TURN_DRIFT_LIMIT,
                     "turn displacement")
        return pose

    def pulse(self, action, *, focus):
        if action.key == "w":
            _require(action.hold_ms <= self.forward_limit, "forward grade cap")
        elif self.stage == "leg":
            _require(self.forward_limit > 100, "separate turn required at grade")
        before = len(self.keys)
        try:
            return super().pulse(action, focus=focus)
        finally:
            if len(self.keys) > before and action.key == "w" and self.reserve_ms == action.hold_ms:
                self.reserve_holds[str(action.hold_ms)] += 1
            self.reserve_ms = None
            # Count the pulse even when its subsequent feedback fails.
            self.maximum_pulses = max(self.maximum_pulses, len(self.keys)-self.initial)

    def approach(self, origin, goal, index, turns, preview=None):
        self.stage = "preflight"
        self.forward_limit = getattr(self.guard, "forward_limit", None)
        lane = self.guard.model.get("bearing")
        _require(type(lane) in (float, int) and -180 <= lane <= 180, "invalid lane bearing")
        # Allow a reversal in two bounded stages. Each release requires a new
        # stationary pair and decision before another turn or translation.
        for attempt in range(3):
            self.stage = "preflight"
            first, current = wp.read_stationary_pair(self, self.clock)
            self.anchor = current.position
            _require(planar_distance(self.anchor, origin) <= .30, "unexpected start")
            plan = approach_plan(self.anchor, current.bearing, goal, self.turn_rates(),
                                 forward_limit=self.forward_limit,
                                 split_long_turns=getattr(self.guard, "split_long_turns", False))
            if plan["action"] == "walk":
                return self.walk(current, goal, forward_limit=self.forward_limit, lane_bearing=lane,
                                 reacquire=self.reacquire)
            _require(plan["action"] == "face" and attempt < 2, "standalone turn budget")
            target = plan["heading"]
            _require(abs(heading_error(target, current.bearing)) <= 100, "standalone heading limit")
            _require(wp.spatial_distance(first.position, current.position) < wp.TURN_DRIFT_LIMIT,
                     "turn-preflight-displacement")
            budget = self.begin("turn", target)
            with preview.correction(self, index) if preview and preview.pairs else nullcontext():
                wp.align_heading(self, target, current, self.clock, self.clock, budget,
                                 lambda _: None, focus=False)
            self.settle()
            turns.append(dict(leg=index, target=target, pulses=budget.pulses))


def approach_trial(legs, heading, stress, *, foot_height=None, responses=None, on_release=None,
                   reacquire=False, bridge_reserve=False, turn_preview=None, turn_audit=False):
    """Simulate supplied guarded legs once, with no return or automatic recovery.

    The caller supplies a checked guard and explicit grade-derived forward_limit
    for each leg. No course or physical timing qualification is inferred here.
    Optional foot_height(guard, x, z) supplies simulated Y before read errors.
    Optional responses(key, hold) varies each pulse without changing the controller's
    seed or bypassing its feedback checks. Do not mix it with the separate D cycle.
    on_release(guard, true_position, observation) sees the first feedback after
    each simulated W release. Its return value never directs the controller.
    reacquire uses the two entry headings from a fresh review. The caller
    must verify the starting checkpoint or interior before simulating.
    bridge_reserve tests shorter full-cap requests only on simulated bridge strips.
    turn_preview takes archived West response groups to preview standalone turn
    corrections on straight approach runs. Unmeasured holds are extrapolations.
    turn_audit reports the same approach metrics with the original turn choices.
    The original goal and guard still evaluate all observed positions and traces.
    """
    _require(bool(legs) and all(a[1] == b[0] for a, b in zip(legs, legs[1:])), "broken course")
    _require(type(heading) in (float, int) and -180 <= heading <= 180, "invalid heading")
    _require(foot_height is None or callable(foot_height), "invalid foot height function")
    _require(responses is None or (callable(responses) and not stress.cycle_d), "invalid pulse responses")
    _require(on_release is None or callable(on_release), "invalid release observer")
    _require(type(reacquire) is bool, "invalid reentry choice")
    _require(type(bridge_reserve) is bool and (not bridge_reserve or reacquire), "invalid bridge reserve choice")
    _require(turn_preview is None or (reacquire and type(turn_preview) is dict), "invalid turn preview")
    _require(type(turn_audit) is bool and (not turn_audit or (reacquire and turn_preview is None)),
             "invalid turn audit")
    preview = _TurnPreview(legs, turn_preview) if turn_preview is not None or turn_audit else None
    eligible = {g for _, _, g in legs if _simulated_bridge(g)} if bridge_reserve else set()
    _require(not bridge_reserve or eligible, "no simulated bridge for reserve")
    stops, turns = [], []
    reason = None
    with patch.object(wp, "time", sim.Clock()):
        model = _ApproachModel(legs[0][0], heading, stress, foot_height=foot_height, responses=responses,
                               on_release=on_release, reacquire=reacquire)
        for index, (origin, goal, guard) in enumerate(legs, 1):
            model.guard = guard
            first = len(model.keys)
            try:
                choice = (patch.object(wp, "_watch_forward_limit", model.bridge_limit)
                          if bridge_reserve and guard in eligible else nullcontext())
                with choice:
                    stops.append(model.approach(origin, goal, index, turns, preview))
            except (wp.WaypointError, MovementHalted, MovementError, ValueError) as exc:
                reason = str(exc) or type(exc).__name__
                break
            finally:
                if preview:
                    preview.record(index, model.keys[first:])
        keys = "".join(model.keys)
        extra = {}
        if preview:
            extra["turnPreview"] = preview.report
        if bridge_reserve:
            extra["bridgeReserve"] = dict(pulses=sum(model.reserve_holds.values()), holdsMs=dict(model.reserve_holds))
        return dict(name=stress.name, completed=len(stops), legs=stops, turns=turns, **extra,
                    stopReason=reason, stoppedLeg=index if reason else None,
                    stoppedStage=model.stage if reason else None, keys=keys,
                    maximumPulses=model.maximum_pulses, turnPulses=keys.count("a")+keys.count("d"),
                    finalXYZ=None if reason else stops[-1]["endpointXYZ"],
                    maxima=model.maxima, **LIMITS)


def trial(legs, heading, stress):
    _require(bool(legs) and all(a[1] == b[0] for a, b in zip(legs, legs[1:])), "broken course")
    stops, turns = [], []
    route = legs + [(b, a, g) for a, b, g in reversed(legs)]
    with patch.object(wp, "time", sim.Clock()):
        model = CourseModel(legs[0][0], heading, stress)
        reason = None
        for idx, (_, goal, guard) in enumerate(route):
            model.guard = guard
            try:
                if idx in (0, len(legs)):
                    turns.append(model.turn(goal))
                stops.append(model.leg(goal))
            except (wp.WaypointError, MovementHalted, MovementError, ValueError) as exc:
                reason = str(exc)
                break
        return dict(name=stress.name, completed=len(stops), legs=stops, reversals=turns,
                    stopReason=reason, stoppedStage=model.stage if reason else None,
                    stoppedLeg=idx+1 if reason else None, keys="".join(model.keys),
                    stopGoalXYZ=astuple(goal) if reason else None,
                    finalXYZ=astuple(model.point(model.x, model.z)), maxima=model.maxima)


def review(root, course, subdivisions):
    data, legs = prepare(Path(root), course, subdivisions)
    cases = CASES+CHALLENGES
    results = [trial(legs, data["suppliedHeading"], case) for case in cases]
    return dict(schema="rr2.local-course-replay/1", courseSha256=PINS[course], course=course,
                subdivisionsPerSection=subdivisions, legsEachWay=len(legs),
                guideXYZ=[astuple(p) for _, p, _ in legs], oneWayXZ=data["oneWayXZ"],
                minimumGrade=data["minimumGrade"]["grade"], maximumGrade=data["maximumGrade"]["grade"],
                suppliedOriginXYZ=data["origin"], suppliedHeading=data["suppliedHeading"],
                bendDegrees=data["bendDegrees"],
                stressProfiles=[vars(case) for case in cases],
                measuredResponseTrials=len(CASES),
                measuredResponseCompleted=sum(r["stopReason"] is None for r in results[:len(CASES)]),
                independentChallenges=[case.name for case in CHALLENGES],
                obstacleLower=min(g.model["minimumObstacleXZ"] for _, _, g in legs),
                floorLower=min(g.model["modeledFloorLowerBound"] for _, _, g in legs),
                completed=sum(r["stopReason"] is None for r in results), results=results,
                scope="Simulated bidirectional feedback only. Nonzero phase alternates .010 X or Z, "
                      "signed Y and .1 degree heading read errors. Movement samples include midpoint "
                      "and settled endpoint without a release-tail model. No hostile review, physical "
                      "timing bound, terrain contact or input authority.",
                **LIMITS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("course", choices=PINS)
    parser.add_argument("--subdivisions", type=int, choices=(3, 4, 5), default=4)
    try:
        args = parser.parse_args(argv)
        result = review(args.root, args.course, args.subdivisions)
        print(json.dumps(result, allow_nan=False, indent=2))
        return int(result["completed"] != len(result["results"]))
    except (ValueError, OSError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        print("Invalid local replay:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
