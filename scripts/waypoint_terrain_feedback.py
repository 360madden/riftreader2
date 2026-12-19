"""Additional numerical vetoes for supervised motion over a surveyed strip.

This module owns no input. It recomputes static limits from pinned sources.
A matching prediction or trace says nothing about unseen obstacles or
controller ownership. In particular a stopped route stays stopped.
"""
from dataclasses import asdict
import math
from pathlib import Path

from scripts.movement_controller import (
    Calibration, DEFAULT_MAX_CROSS_TRACK, MovementAction, Position, cross_track, planar_distance,
)
from scripts.physical_position_terrain import compare_sample, OFFSET
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_local_corridor import review, RADIAL
from scripts.waypoint_surface_profile import floor_sampler


def _number(x):
    if type(x) not in (int, float) or not -1e7 <= x <= 1e7:
        raise ValueError("expected a finite bounded measurement")
    return x


def _point(p):
    if not isinstance(p, Position):
        raise ValueError("expected a measured position")
    return [_number(v) for v in (p.x, p.y, p.z)]


class TerrainFeedback:
    """Check observed heights and a prospective one-key sweep.

    The local grid and horizontal separation bounds cover the rectangle,
    including chords. Following the floor between samples is a hypothesis.
    """
    def __init__(self, floor, references, origin, bearing, distance, *,
                 lateral=.60, padding=1.10, west_root: Path | None = None, seam_root: Path | None = None,
                 watch_root: Path | None = None, watch_facets=False, wide_seam=False):
        self.model = review(floor, references, _point(origin), bearing, distance,
                            lateral=lateral, padding=padding, west_root=west_root, seam_root=seam_root,
                            watch_root=watch_root, watch_facets=watch_facets, wide_seam=wide_seam)
        if not self.model["modelPassed"] or lateral <= RADIAL:
            raise ValueError("insufficient terrain or clearance in the padded envelope")
        self.floor = Path(floor)
        mesh, _ = read_mesh(self.floor, self.model["meshSha256"])
        self.faces = tuple(mesh[i] for i in self.model["terrainFaces"])
        self.sample = floor_sampler(self.faces, offset=OFFSET, slope_adjusted=True)
        self.origin, self.length = origin, distance
        self.s, self.c = math.sin(math.radians(bearing)), math.cos(math.radians(bearing))
        self.low, self.high = self.model["rangeAlong"]
        self.lateral = lateral

    def _project(self, x, z):
        dx, dz = x - self.origin.x, z - self.origin.z
        along, cross = self.s*dx + self.c*dz, self.c*dx - self.s*dz
        if not (self.low + RADIAL < along < self.high - RADIAL
                and abs(cross) + RADIAL < self.lateral):
            raise ValueError("position disk outside reviewed terrain")
        return along, cross

    def goal(self, at):
        if not 0 <= _number(at) <= self.length:
            raise ValueError("goal outside the reviewed centerline")
        x, z = self.origin.x + at*self.s, self.origin.z + at*self.c
        self._project(x, z)
        return Position(x, self.sample(x, z), z)

    def check(self, position):
        x, _, z = _point(position)
        along, lateral = self._project(x, z)
        result = compare_sample(asdict(position), self.faces, allow_shared=True)
        if result["diskWithinReference"] is not True:
            raise ValueError(f"terrain height unresolved at {(x, z)}: {result['worstAbsoluteResidualY']}")
        return dict(along=along, lateral=lateral, heightBound=result["worstAbsoluteResidualY"],
                    predictedY=result["predictedY"])

    def predict(self, start, goal, action, calibration):
        """Reject a translation unless the whole modeled sweep stays inside.

        Test a 50 ms timing excess and 30% speed excess, in addition to
        the ordinary nominal prediction. These are stress cases, not a
        physical maximum. The controller still needs real release feedback.
        """
        self.check(start)
        self.check(goal)
        distance = planar_distance(start, goal)
        if (not isinstance(action, MovementAction) or not isinstance(calibration, Calibration)
                or action.key not in ("w", "s") or action.key != calibration.key
                or type(action.hold_ms) is not int or not 20 <= action.hold_ms <= 150
                or abs(_number(action.distance_before) - distance) > 1e-6
                or not 0 <= _number(action.predicted_distance_after) < distance):
            raise ValueError("invalid forward or reverse pulse prediction")
        vx, vz = _number(calibration.dx_per_ms), _number(calibration.dz_per_ms)
        speed = math.hypot(vx, vz)
        excess = (action.hold_ms + 50) * 1.30
        # Both endpoints inside this convex rectangle bound the entire chord.
        along, lateral = self._project(start.x + vx*excess, start.z + vz*excess)
        error = math.hypot(goal.x - start.x - vx*action.hold_ms,
                           goal.z - start.z - vz*action.hold_ms)
        if speed == 0 or error >= distance or abs(error-action.predicted_distance_after) > 1e-6:
            raise ValueError("calibrated direction does not match expected progress")
        return dict(maxTravel=speed*excess, extremeAlong=along, extremeLateral=lateral,
                    predictedDistance=error)

    def trace(self, start, goal, points, *, leg_start=None, max_travel=None):
        """Check a released translation after the adapter verifies its receipt."""
        if not 2 <= len(points) <= 32:
            raise ValueError("expected before, optional intermediates and after")
        self.check(start)
        self.check(goal)
        rows = [self.check(p) for p in points]
        if math.dist(_point(points[0]), _point(start)) > 2*RADIAL:
            raise ValueError("position changed before pulse")
        anchor = start if leg_start is None else leg_start
        self.check(anchor)
        deviation = max(cross_track(anchor, goal, point) for point in points)
        if deviation > DEFAULT_MAX_CROSS_TRACK:
            raise ValueError("intermediate cross-track violation")
        path = math.fsum(planar_distance(a, b) for a, b in zip(points, points[1:]))
        if max_travel is not None and path > _number(max_travel):
            raise ValueError("sampled path exceeds modeled travel")
        origin = points[0]
        initial = planar_distance(origin, goal)
        if initial <= 2*RADIAL:
            raise ValueError("pulse start too close to resolve direction")
        ux, uz = (goal.x-origin.x)/initial, (goal.z-origin.z)/initial
        furthest, best = 0., initial
        for point in points[1:]:
            # Range increases after crossing the goal, even in a perfectly
            # straight line. Check signed travel as well as approach error.
            travel = ux*(point.x-origin.x) + uz*(point.z-origin.z)
            if travel < furthest - 2*RADIAL:
                raise ValueError("observed reversal along approach")
            furthest = max(furthest, travel)
            distance = planar_distance(point, goal)
            if travel > initial or distance > best + 2*RADIAL:
                if distance > .30 - 3*RADIAL:
                    raise ValueError("observed overshoot or divergence outside approach radius")
            best = min(best, distance)
        if initial - distance < .03:
            raise ValueError("insufficient observed progress")
        return dict(progress=initial-distance, overshoot=max(0., furthest-initial),
                    sampleCount=len(rows), pathXZ=path, maxCrossTrack=deviation,
                    maxLateral=max(abs(r["lateral"]) for r in rows),
                    maxHeightBound=max(r["heightBound"] for r in rows))
