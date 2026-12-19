"""Offline height comparison on terrain legs before the Watch ramp.

Only the slope correction in the observation check uses the measured .25
lower sphere. Keep the .060 offset, planner XYZ, full observation disk,
height limit, obstacle model, pulse budget and all bridge checks unchanged.
"""
from functools import lru_cache
import math

from scripts.physical_position_terrain import OFFSET, REFERENCE, _disk_support, _plane_disk_bound
from scripts.waypoint_surface_profile import profile
from scripts.waypoint_terrain_feedback import TerrainFeedback, _point


class PlayerTerrainTrial(TerrainFeedback):
    """Separate offline comparison. A planner guard is never modified."""

    def __init__(self, source):
        if type(source) is not TerrainFeedback:
            raise ValueError("expected original terrain before the bridge")
        self.origin, self.length = source.origin, source.length
        self.s, self.c = source.s, source.c
        self.low, self.high, self.lateral = source.low, source.high, source.lateral
        self.faces, self.sample, self.floor = source.faces, source.sample, source.floor
        self.model = source.model
        self.forward_limit = source.forward_limit
        self.split_long_turns = getattr(source, "split_long_turns", False)
        self.check = lru_cache(maxsize=4096)(self.check)

    def check(self, position):
        x, y, z = xyz = _point(position)
        along, lateral = self._project(x, z)
        support = profile([xyz, xyz], self.faces, offset=OFFSET)
        faces = _disk_support(self.faces, support["sections"][0]["face"], x, z)
        if not faces:
            raise ValueError("unresolved terrain for measured radius")
        # Include the entire disk on every incident plane. The displayed
        # center height is informational. Only the outward bounds decide.
        bound = max(_plane_disk_bound(xyz, self.faces[i], lift_radius=.25) for i in faces)
        if bound > REFERENCE:
            raise ValueError(f"measured-radius terrain height unresolved at {(x, z)}: {bound}")
        angle = math.radians(support["maxSlopeDegrees"])
        nominal = y-support["minFootDelta"]+OFFSET+.25*(1/math.cos(angle)-1)
        return dict(along=along, lateral=lateral, predictedY=nominal, heightBound=bound)


def terrain_trial(legs):
    if len(legs) not in (80, 84):
        raise ValueError("expected complete stopped terrain and bridge course")
    return [(p, q, PlayerTerrainTrial(guard)) for p, q, guard in legs[:-48]] + legs[-48:]
