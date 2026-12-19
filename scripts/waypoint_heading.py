"""Bounded heading decisions for the physical waypoint prototype; no input."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class TurnAction:
    key: str
    hold_ms: int
    error_degrees: float


def heading_error(target, current):
    if not math.isfinite(target) or not math.isfinite(current):
        raise ValueError("Facing must be finite")
    return (target - current + 180) % 360 - 180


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
