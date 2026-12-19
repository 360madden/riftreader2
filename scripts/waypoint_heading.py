"""Bounded heading decisions for the physical waypoint prototype; no input."""
from dataclasses import asdict, dataclass
import math

from scripts.movement_controller import Position, planar_distance


@dataclass(frozen=True)
class TurnAction:
    key: str
    hold_ms: int
    error_degrees: float


def heading_error(target, current):
    if not math.isfinite(target) or not math.isfinite(current):
        raise ValueError("Facing must be finite")
    return (target - current + 180) % 360 - 180


def entry_target(current, refreshed, reviewed):
    """Pick a correction for two nearby bearings without relaxing either W gate."""
    if reviewed is None:
        return refreshed
    if (not all(type(v) in (float, int) and -180 <= v <= 180 for v in (current, refreshed, reviewed))
            or abs(heading_error(reviewed, refreshed)) > 4):
        raise ValueError("inconsistent reviewed and refreshed headings")
    # Near a waypoint a few millimeters can change the aim noticeably.
    # If only the earlier aim vetoes W, correct that residual before walking.
    if abs(heading_error(refreshed, current)) <= 4 < abs(heading_error(reviewed, current)):
        return reviewed
    return refreshed


def choose_turn(current, target, rates, *, trim=False):
    """A increases +Z-to-+X bearing; D decreases it. Leave 1 degree for timing."""
    error = heading_error(target, current)
    # After yaw variation during walking, reserve half a degree inside the
    # unchanged 4-degree stop limit for the next segment's feedback.
    if abs(error) <= (3.5 if trim else 4):
        return None
    key = "a" if error > 0 else "d"
    rate = rates[key]
    if not math.isfinite(rate) or not .05 <= abs(rate) <= .5 or rate * error <= 0:
        raise ValueError("Measured turn direction/rate unavailable")
    hold = max(20, min(150, round((abs(error) - 1) / abs(rate))))
    if abs(error) <= 4 and abs(error - rate * hold) >= abs(error) - .5:
        return None  # The minimum pulse would not usefully improve this alignment.
    return TurnAction(key, hold, error)


def approach_plan(position, current, station, rates, *, forward_limit=150, split_long_turns=False):
    """Choose one turn-only or walking stage for a checked lane endpoint.

    On the detour, turns of at least 100 ms use a separate stage. A slower
    than expected turn may need a second pulse, leaving only three of five
    slots for walking. Every subsequent decision needs a new observation.
    """
    if type(forward_limit) is not int or forward_limit not in range(100, 151, 5):
        raise ValueError("invalid forward pulse limit")
    if type(split_long_turns) is not bool:
        raise ValueError("invalid turn separation policy")
    if (not all(isinstance(p, Position) for p in (position, station))
            or not all(type(v) in (float, int) and math.isfinite(v)
                       for v in (current, *asdict(position).values(), *asdict(station).values()))
            or not -180 <= current <= 180
            or not .30 < planar_distance(position, station) <= 3.25
            or abs(station.y-position.y) > 1.5):
        raise ValueError("invalid local approach")
    if (not isinstance(rates, dict) or any(type(rates.get(k)) not in (float, int) for k in ("a", "d"))
            or not (.05 <= rates["a"] <= .5 and -.5 <= rates["d"] <= -.05)):
        raise ValueError("invalid approach turning calibration")
    aim = math.degrees(math.atan2(station.x-position.x, station.z-position.z))
    error = heading_error(aim, current)
    turn = choose_turn(current, aim, rates)
    # The steepest modeled guides needed all five forward pulses in replay.
    # Preserve those slots by separating any necessary turn at this cap.
    threshold = 100 if split_long_turns else 150
    separate = abs(error) > 35 or (turn is not None and (forward_limit == 100 or turn.hold_ms >= threshold))
    heading = heading_error(current + math.copysign(90., error), 0) if abs(error) > 90 else aim
    result = dict(action="face" if separate else "walk", heading=heading,
                  aimDegrees=aim, station=asdict(station), maximumForwardMs=forward_limit)
    if split_long_turns:
        result["separateTurnMs"] = threshold
    return result


def damp_lane_turn(action, current, target, lane):
    """Shorten only a small first turn crossing a reviewed lane bearing.

    The caller still owns the original target and must verify the actual
    response before walking. Never use this on a retry or standalone turn.
    """
    if not all(type(v) in (float, int) and math.isfinite(v) for v in (current, target, lane)):
        raise ValueError("Invalid lane heading")
    error = heading_error(target, current)
    if action is None and abs(error) <= 4:
        return None
    if (type(action) is not TurnAction or type(action.hold_ms) is not int
            or not 20 <= action.hold_ms <= 150 or type(action.error_degrees) not in (float, int)
            or action.error_degrees != error or abs(error) <= 3.5
            or type(action.key) is not str or action.key != ("a" if error > 0 else "d")):
        raise ValueError("Turn does not match the current heading and target")
    # Measure both bearings from current so an antipodal lane cannot
    # masquerade as a crossing of the short arc at the wrap boundary.
    offset = heading_error(lane, current)
    # Reconstructing the lane from world coordinates can shift the endpoint
    # by a few trillionths of a degree. Only trim a strict interior crossing.
    if 4 < abs(error) <= 8 and offset*error > 0 and 1e-9 < abs(offset) < abs(error)-1e-9:
        return TurnAction(action.key, max(20, action.hold_ms - 8), action.error_degrees)
    return action
