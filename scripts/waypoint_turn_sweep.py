"""Offline run_leg sensitivity sweep for the LEGION Sanctum Watch straight lane.

Run as a standalone process. No client, input, reservation or real wait.
Distances are in a local frame (+Z along the lane, +X to its right). A planar
5% grade exercises height checks but establishes no terrain or obstacle facts.
Responses assume constant speed and additive hold delay, including on short
turns that have no independent measurement. One fixed profile per trial.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import physical_waypoints as wp
from scripts.movement_controller import Calibration, MovementHalted
from scripts.waypoint_seed_feedback import SeedFeedbackError


# patch-20261219-01/navigation-live-02/turn-{01,02}/result.json (DF0DAC96,
# B91BE0A3). Seed and response in degrees/ms, midpoint minus requested ms.
TURN_SEEDS = {"a": .16334675838325802, "d": -.18207883704437264}
TURN_RATES = {"a": 28.34683555186598 / 163.48955, "d": -27.928236117966208 / 157.4517}
TURN_DELAYS = {"a": 13.48955, "d": 7.4517}
START_ERROR = .41859943389977  # turn-02 final bearing relative to the lane
# feedback-live-01/all-translations.json (46415059), W only, in file order.
# Units/s, midpoint excess ms, signed lateral displacement per pulse.
W_PROFILES = (
    (5.877313308387121, 12.7527, -.000684713694358241),
    (6.029304022211927, 3.8349, .000486398225039375),
    (6.158393912405231, 4.2137, .0008691666879185322),
    (5.679730107589441, 10.31835, .00015378688714667854),
    (6.210537623235511, 12.358, .0002606537477986559),
)
W_SEED = .00590207347162045  # LEGION basis B14DD296, units/ms
# Rounded up from the slower turn and from leg-03/events.jsonl (A88A98B4).
# These are pose-to-pose cycles, including the release wait and next read.
TURN_SECONDS, WALK_SECONDS = 2.251, 1.696
BOUNDS = wp.ArrivalBounds.independent_reads(horizontal_error=.010, height_error=.020327)


@dataclass
class Clock:
    now: float = 0.

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def wait(self, seconds):
        self.sleep(seconds)
        return False

    def is_set(self):
        return False

    def check(self):
        pass  # No physical lease. run_leg still checks the shared TripBudget.


class LaneModel:
    basis_reused = True
    read_seconds = .5

    def __init__(self, bearing, profile, delay, yaw, extra_seconds):
        if not isinstance(wp.time, Clock):
            raise RuntimeError("Standalone simulation clock required")
        self.clock = wp.time
        self.bearing, self.profile, self.delay = bearing, profile, delay
        self.yaw, self.extra_seconds = yaw, extra_seconds
        self.x = self.z = self.peak_lateral = 0.
        self.keys = []

    def turn_rates(self):
        return TURN_SEEDS

    def read(self):
        self.clock.sleep(self.read_seconds)
        return wp.Snapshot(wp.Position(self.x, -.05*self.z, self.z), self.bearing,
                           self.clock.monotonic(), "simulated")

    def calibrations(self, snapshot):
        angle = math.radians(snapshot.bearing)
        return {"w": Calibration("w", W_SEED*math.sin(angle), W_SEED*math.cos(angle),
                                 100, W_SEED*100, 0.)}

    def response(self, key, hold):
        """Speed (units/s or signed degrees/ms), added ms and lateral travel."""
        if key == "w":
            return self.profile
        return TURN_RATES[key], TURN_DELAYS[key] if self.delay is None else self.delay, 0.

    def pulse(self, action, *, focus):
        key, hold = action.key, action.hold_ms
        if focus or key not in ("a", "d", "w") or not 20 <= hold <= 150:
            raise AssertionError("Unexpected simulation action")
        rate, delay, lateral = self.response(key, hold)
        self.keys.append(key)
        if key == "w":
            along = rate*(hold+delay)/1000
            angle = math.radians(self.bearing)
            self.x += along*math.sin(angle) + lateral*math.cos(angle)
            self.z += along*math.cos(angle) - lateral*math.sin(angle)
            self.peak_lateral = max(self.peak_lateral, abs(self.x))
            change, seconds = self.yaw, WALK_SECONDS - .15
        else:
            change, seconds = rate*(hold+delay), TURN_SECONDS - .5
        self.bearing = wp.heading_error(self.bearing+change, 0)
        self.clock.sleep(seconds - self.read_seconds + self.extra_seconds)
        # Supply the modeled midpoint as the synthetic executor observation.
        # The controller still requires signed seed feedback on every pulse.
        return dict(keys=[key], holdMilliseconds=hold, observedMilliseconds=hold+delay)


def trial(distance, guides, *, bearing=START_ERROR, profile=W_PROFILES[1],
          delay=None, yaw=0., extra_seconds=0.):
    """Explicit equal guides in each direction, aiming each time from the latest pose."""
    if not (type(guides) is int and 1 <= guides <= 5 and 2 <= distance/guides <= 3.5
            and 0 <= extra_seconds <= 5 and -4 <= yaw <= 4):
        raise ValueError("Invalid sweep bounds")
    model = LaneModel(bearing, profile, delay, yaw, extra_seconds)
    clock = model.clock
    budget = wp.TripBudget(clock.monotonic())
    legs = []
    outcome = "completed"
    try:
        for index in (*range(1, guides+1), *range(guides-1, -1, -1)):
            z = distance*index/guides
            row = wp.run_leg(model, 0., z, clock, focus=False, reservation=clock,
                             budget=budget, face_waypoints=True, goal_y=-.05*z,
                             arrival_bounds=BOUNDS)
            legs.append({k: row[k] for k in ("turnPulses", "movementPulses", "distance")})
    except (wp.WaypointError, MovementHalted, SeedFeedbackError) as exc:
        outcome = str(exc)
    return dict(outcome=outcome, legs=legs, keys="".join(model.keys),
                peakLateral=model.peak_lateral, elapsed=clock.monotonic()-budget.started,
                simulatedHoldMs=budget.hold_ms)


def sweep(distance, guides, *, yaw=0., extra_seconds=0., full=False):
    bearings = [START_ERROR]
    if full:
        bearings.extend(i/4 for i in range(-16, 17))
    outcomes = Counter()
    peak = error = turns = walks = 0
    for bearing in bearings:
        for profile in W_PROFILES:
            for delay in (None, *TURN_DELAYS.values()):
                result = trial(distance, guides, bearing=bearing, profile=profile,
                               delay=delay, yaw=yaw, extra_seconds=extra_seconds)
                outcomes[result["outcome"]] += 1
                peak = max(peak, result["peakLateral"])
                for leg in result["legs"]:
                    error = max(error, leg["distance"])
                    turns = max(turns, leg["turnPulses"])
                    walks = max(walks, leg["movementPulses"])
    return dict(simulationOnly=True, STOP=True, inputSent=False, executionEligible=False,
                navigationQualified=False, distanceEachWay=distance, guidesEachWay=guides,
                yawPerWalk=yaw, extraSecondsPerPulse=extra_seconds, bearings=bearings,
                outcomes=dict(outcomes), peakLateral=peak,
                completedLegMaxima=dict(turns=turns, walks=walks, arrivalError=error))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distance", type=float, default=8.)
    parser.add_argument("--guides", type=int, default=3)
    parser.add_argument("--yaw", type=float, default=0., help="simulated degrees per W pulse")
    parser.add_argument("--extra-seconds", type=float, default=0., help="added latency per pulse")
    parser.add_argument("--full", action="store_true", help="also test −4 to +4 degrees in quarter steps")
    args = parser.parse_args()
    # Replace only this standalone process's module reference, never time itself.
    wp.time = Clock()
    print(json.dumps(sweep(args.distance, args.guides, yaw=args.yaw,
                           extra_seconds=args.extra_seconds, full=args.full), indent=2, allow_nan=False))
