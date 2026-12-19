"""Candidate LEGION forward-pulse cap from a checked stopped terrain model.

The historical speed and offset envelope is a stress case, not a physical
bound. It covers the modeled centerline only. Keep the independent full-width
sweep, live height, calibration, release, timing and action-budget checks.
"""
import math


# 51 W observations requested for 80..150 ms on settled navigation-live-02
# legs 01..22. This rounded upper envelope uses the paired speed and delay
# in leg02a pulse 2, including enough rounding to cover observed lateral drift.
# The residual allowance covers the range of all 1,153 sampled center offsets
# on those legs, with .0001 extra. Test the whole candidate duration range.
SPEED_PER_MS = .006705
EXCESS_MS = 10.49
OFFSET_SPAN = .01051
MAX_HEIGHT_DELTA = .15


def grade_pulse_limit(model):
    """Return the longest passing 5 ms step from 100 through 150 as a W cap.

    The caller must establish source identity and regenerate the model.
    A smaller final pulse remains permissible. If the screen needs a cap
    below 100 ms, stop and review the guide and its five-pulse budget.
    """
    if (type(model) is not dict or model.get("schema") != "rr2.local-corridor/1"
            or model.get("host") != "LEGION"
            or any(model.get(k) is not True for k in ("STOP", "simulationOnly", "modelPassed"))
            or any(model.get(k) is not False for k in
                   ("executionEligible", "navigationQualified", "worldCollisionVerified", "inputSent"))):
        raise ValueError("expected a checked stopped LEGION corridor")

    def number(name):
        value = model.get(name)
        if type(value) not in (float, int) or not 0 <= value <= 1e7:
            raise ValueError(f"invalid corridor {name}")
        return value

    degrees = number("centerlineMaxSlopeDegrees")
    if (degrees >= 90 or number("minimumObstacleXZ") <= .30 or number("marginRequired") != .30
            or number("modeledFloorLowerBound") <= 0 or number("maxDiskHeightChange") > .020327
            or number("radial") != .010 or number("yError") != .020327):
        raise ValueError("insufficient corridor margins")
    slope = math.tan(math.radians(degrees))
    if slope > number("terrainLipschitz"):
        raise ValueError("centerline grade exceeds terrain bound")
    return slope_pulse_limit(slope)


def slope_pulse_limit(slope):
    """Height budget alone. The caller must independently qualify the whole lane."""
    if type(slope) not in (int, float) or not 0 <= slope <= 1e7:
        raise ValueError("invalid forward grade")
    # A .50-radius sphere can change modeled foot lift when support changes.
    lift = .50 * (math.hypot(1, slope) - 1)
    for ms in range(150, 99, -5):
        travel = SPEED_PER_MS * (ms + EXCESS_MS)
        if slope * travel + lift + OFFSET_SPAN < MAX_HEIGHT_DELTA:
            return ms
    raise ValueError("no supported forward cap at this grade")
