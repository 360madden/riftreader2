"""Alternate stopped seam for the archived LEGION bridge simulation only.

Retain the first three seam guides. The next two centerlines approach and
cross the terrain vertex at (7172, 3068), avoiding the steeper adjacent
planes. The same full-width checks still cover both sides of that vertex.
No changes to live checkpoint selection, pose errors or controller limits.
"""
from functools import lru_cache
import math
from pathlib import Path

from scripts import waypoint_seam_reference as seam, waypoint_watch_approach as route
from scripts import waypoint_watch_checkpoint as checkpoints
from scripts.movement_controller import Position
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_grade_pulse import grade_pulse_limit
from scripts.waypoint_local_course import LATERAL, LIMITS, PADDING
from scripts.waypoint_terrain_feedback import TerrainFeedback


MODELS = "E1CA2DF92F395117C5205CC383964F5379D60D75B35834F69AD3928A24DBEF29"
WEST_OBSERVED = Position(7164.19189453125, 871.771484375, 3075.890625)
TARGETS = ((7172.3, 3069.2), (7171.7, 3066.8), (7171.45, 3064.375),
           *((7171.45, 3064.375 - i*2.875) for i in range(1, 6)))


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _original(root, prefix):
    """Only accept the original _west result, including the observed start."""
    _require(type(prefix) is list and len(prefix) == 32, "expected full stopped Watch prefix")
    previous = WEST_OBSERVED
    hashes = []
    floors = {}
    for i, leg in enumerate(prefix):
        _require(type(leg) is tuple and len(leg) == 3, "invalid Watch leg")
        p, q, guard = leg
        _require(type(guard) is TerrainFeedback and type(p) is type(q) is Position and p == previous,
                 "invalid Watch guard or broken join")
        model = guard.model
        origin = Position(*model["origin"])
        angle = math.radians(model["bearing"])
        _require(guard.origin == origin and (not i or p == origin)
                 and guard.length == model["distanceXZ"]
                 and (guard.s, guard.c) == (math.sin(angle), math.cos(angle))
                 and (guard.lateral, guard.low, guard.high) == (LATERAL, -PADDING, guard.length+PADDING)
                 and type(guard.forward_limit) is int and guard.forward_limit == grade_pulse_limit(model)
                 and q == Position(*model["goalXYZ"]) == guard.goal(guard.length), "changed Watch geometry")
        path = root/("livecheck-position-01/terrain-6912-3072.obj" if i < 2 else
                     "seam-01/terrain.obj" if i < 13 else "watch-01/terrain.obj")
        _require(guard.floor.absolute() == path.absolute(), "changed Watch floor")
        if path not in floors:
            floors[path], _ = read_mesh(path, model["meshSha256"])
        _require(guard.faces == tuple(floors[path][j] for j in model["terrainFaces"]), "changed Watch faces")
        guard.check(p)
        guard.check(q)
        hashes.append(route.model_digest(model))
        previous = q
    _require(tuple(hashes[:2]) == checkpoints.WEST_MODELS and route._digest(hashes[2:13]) == route.SEAM_MODELS
             and route._digest(hashes[13:31]) == route.WATCH_MODELS and hashes[31] == checkpoints.FOOT_MODEL
             and previous == Position(*checkpoints.TIP), "changed original Watch models")


def replace_seam(root, prefix):
    """Return a new list of 32 offline legs and the stopped seam diagnostics."""
    root = Path(root)
    _original(root, prefix)
    legs = prefix[:5]
    refs = [(root/"livecheck-archive-02"/name, pin) for name, pin in seam.west.REFS]
    for x, z in TARGETS:
        p = legs[-1][1]
        dx, dz = x-p.x, z-p.z
        guard = TerrainFeedback(root/"seam-01/terrain.obj", refs, p, math.degrees(math.atan2(dx, dz)),
                                math.hypot(dx, dz), lateral=LATERAL, padding=PADDING, seam_root=root)
        guard.forward_limit = grade_pulse_limit(guard.model)
        guard.check = lru_cache(maxsize=4096)(guard.check)
        guard.sample = lru_cache(maxsize=4096)(guard.sample)
        q = guard.goal(guard.length)
        _require(q == Position(*guard.model["goalXYZ"]) and (q.x, q.z) == (x, z), "changed seam station")
        guard.check(p)
        guard.check(q)
        legs.append((p, q, guard))
    _require(len(legs) == 13 and legs[-1][1] == prefix[13][0] == Position(*route.HANDOFF),
             "changed seam handoff")
    guides = [dict(route._summary(g.model, "seam", i, False), maximumForwardMs=g.forward_limit)
              for i, (_, _, g) in enumerate(legs[2:], 1)]
    digest = route._digest([g["modelSha256"] for g in guides])
    _require(digest == MODELS, "changed alternate seam models")
    return legs + prefix[13:], dict(
        schema="rr2.stopped-seam-detour/1", host="LEGION", **LIMITS, automaticResume=False,
        modelsSha256=digest, previousModelsSha256=route.SEAM_MODELS, indexSha256=seam.INDEX,
        floorSha256=seam.FLOOR, lateral=LATERAL, padding=PADDING, guides=guides,
        distanceXZ=math.fsum(g["distanceXZ"] for g in guides),
        minimumObstacleXZ=min(g["minimumObstacleXZ"] for g in guides),
        maxDiskHeightChange=max(g["maxDiskHeightChange"] for g in guides))
