"""Replay released build 1182 W/S/Q/E pulses along independently supplied headings.

Example: python scripts/physical_pulse_response.py --pulse before.json -38.5
Repeat --pulse PATH FORWARD_DEGREES for separate historical receipts. Bearing
runs from +Z toward +X. Rates describe total endpoint displacement divided by
the measured key hold, not instantaneous movement speed or a control policy.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.compare_physical_player_context_pair import load
from scripts.physical_motion_terrain import _trace_rows
from scripts.physical_move_key_calibration import from_helper_receipt
from scripts.physical_move_basis_waypoint import TRANSLATION_OFFSETS
from scripts.physical_position_terrain import RADIUS
from scripts.physical_rift import _utc_tick_order_key as tick
from scripts.summarize_native_vitals_burst import BUILD_1182


def _milliseconds(later, earlier):
    t, a = tick(later)
    u, b = tick(earlier)
    dt = t-u
    return ((dt.days*86400+dt.seconds)*10_000_000 + dt.microseconds*10 + a-b)/10000


def _trace(doc, verified, project):
    samples = _trace_rows(doc, verified)
    before = doc["xyzFeedback"]["beforeXYZ"]
    after = doc["xyzFeedback"]["afterXYZ"]
    previous = tick(before["completedAtUtc"])
    up = doc["keySendEvents"][1]["callCompletedAtUtc"]
    rows = []
    for row in samples:
        start, end = tick(row["startedAtUtc"]), tick(row["completedAtUtc"])
        if not previous < start < end < tick(after["startedAtUtc"]):
            raise ValueError("overlapping or reordered trace")
        previous = end
        along, cross = project(row)
        window = [_milliseconds(row[field], up) for field in ("startedAtUtc", "completedAtUtc")]
        rows.append(dict(phase=row["phase"], along=along, lateral=cross, msFromUpCompletion=window))
    held = [row for row in rows if row["phase"] == "held"]
    released = [row for row in rows if row["phase"] == "settling"]
    # Neither side of this gap determines where within it the change occurred.
    gap = None
    if held and released:
        h, r = held[-1], released[0]
        gap = dict(windowMsFromUpCompletion=[h["msFromUpCompletion"][0], r["msFromUpCompletion"][1]],
                   alongChange=r["along"]-h["along"])
    post = None
    if released:
        points = [(row["along"], row["lateral"]) for row in released] + [project(after)]
        post = max(math.dist(points[0], p) for p in points)
    return dict(samples=rows, heldCount=len(held), settlingCount=len(released),
                lastHeldToFirstSettling=gap, maxObservedXZFromFirstSettling=post,
                maxAbsoluteLateral=max([abs(project(after)[1])] + [abs(row["lateral"]) for row in rows]))


def measure(path, bearing):
    if type(bearing) not in (int, float) or not -360 <= bearing <= 360:
        raise ValueError("invalid forward bearing")
    verified = from_helper_receipt(Path(path))
    doc, digest = load(path, verified["sourceReceiptSha256"])
    key = verified["key"]
    bounds = verified["holdBoundsCandidate"]
    if (key not in TRANSLATION_OFFSETS or verified["gameBuildSha256"] != BUILD_1182 or not bounds
            or doc.get("xyzSettleApplied") is not True or doc.get("focusAttempt") is not None
            or type(doc.get("xyzSettleMilliseconds")) is not int or not 1 <= doc["xyzSettleMilliseconds"] <= 2000
            or not 20 <= doc["holdMilliseconds"] <= 300):
        raise ValueError("expected timed, settled 1182 W or S receipt")
    before, after = (doc["xyzFeedback"][name] for name in ("beforeXYZ", "afterXYZ"))
    down, up = doc["keySendEvents"]
    # Include both monotonic and UTC call windows in the uncertainty envelope.
    low = min(bounds["minimumMillisecondsCandidate"],
              _milliseconds(up["callStartedAtUtc"], down["callCompletedAtUtc"]))
    high = max(bounds["maximumMillisecondsCandidate"],
               _milliseconds(up["callCompletedAtUtc"], down["callStartedAtUtc"]))
    if not 0 < low <= high:
        raise ValueError("invalid hold envelope")
    s, c = math.sin(math.radians(bearing)), math.cos(math.radians(bearing))

    # Retain the existing signed lateral convention for W/S. For strafes,
    # use the same quarter-turns as the live controller and project off-axis
    # error onto the forward line.
    if key in ("q", "e"):
        s, c = (c, -s) if TRANSLATION_OFFSETS[key] == 90 else (-c, s)

    def project(row):
        x, z = row["x"]-before["x"], row["z"]-before["z"]
        return (-1 if key == "s" else 1)*(s*x + c*z), c*x - s*z

    along, lateral = project(after)
    error = 2*float(RADIUS)
    if along <= error:
        raise ValueError("insufficient displacement in supplied direction")
    identity = {k: verified[k] for k in ("machine", "processId", "processStartUtcTicks",
                                         "gameBuildSha256", "unitKey")}
    return dict(identity=identity, sourceSha256=digest, key=key, forwardDegrees=bearing,
                downStartUtc=down["callStartedAtUtc"], requestedMs=doc["holdMilliseconds"],
                holdMs=[low, high], along=along, lateral=lateral,
                observedRate=along*1000/verified["observedHoldMilliseconds"],
                rateRange=[(along-error)*1000/high, (along+error)*1000/low],
                trace=_trace(doc, verified, project) if "xyzTrace" in doc else None)


def review(pulses):
    rows = [measure(path, bearing) for path, bearing in pulses]
    if not rows:
        raise ValueError("no receipts")
    ids = [row["identity"] for row in rows]
    if len({(i["machine"].casefold(), i["unitKey"]) for i in ids}) != 1:
        raise ValueError("cannot compare different hosts or players")
    if len({tick(row["downStartUtc"]) for row in rows}) != len(rows):
        raise ValueError("duplicate key event")
    ranges = {}
    for key in TRANSLATION_OFFSETS:
        group = [row for row in rows if row["key"] == key]
        if group:
            ranges[key] = dict(count=len(group), minimum=min(row["rateRange"][0] for row in group),
                               maximum=max(row["rateRange"][1] for row in group))
    return dict(schema="rr2.pulse-response/1", pulses=rows, observedRateEnvelopes=ranges,
                radialErrorPerRead=float(RADIUS), STOP=True, executionEligible=False,
                navigationQualified=False, inputSent=False, gameResponseVerified=False,
                scope="Historical receipts, separate epochs. Conditional on supplied bearing and XZ error. "
                      "No guaranteed future rate, continuous path or attribution of movement to key release.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pulse", nargs=2, metavar=("PATH", "FORWARD_DEGREES"), required=True, action="append")
    args = parser.parse_args(argv)
    try:
        result = review([(Path(path), float(bearing)) for path, bearing in args.pulse])
        print(json.dumps(result, indent=2, allow_nan=False))
    except (AttributeError, TypeError, ValueError, OverflowError, KeyError, OSError) as exc:
        print(f"Invalid response evidence: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
