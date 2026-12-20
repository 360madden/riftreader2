"""Stopped controller replay from the last flat Watch checkpoint across the bridge.

python -B -m scripts.waypoint_bridge_course PATCH_DIR [--from-west] [--motion-root DIR]
    [--detour] [--west-bypass] [--tangent-gap-y N] [--west-responses] [--held-out-responses]
    [--compare-player-height] [--resolve-deck | --finite-deck | --stress-banks | --held-drift]
    [--bridge-reserve] [--turn-preview]
The two layer proof is specific to these pinned inputs. No client or live adapter.
"""
import argparse
from dataclasses import replace
from fractions import Fraction
from functools import lru_cache
import json
import math
from pathlib import Path

from scripts import waypoint_bridge_corridor as corridor, waypoint_bridge_fence as pins
from scripts import waypoint_local_course_replay as replay, waypoint_player_support_1182 as player
from scripts import waypoint_seam_reference as seam, waypoint_watch_reference as watch
from scripts.compare_physical_player_context_pair import load
from scripts.movement_controller import Position, planar_distance
from scripts.physical_position_terrain import OFFSET, REFERENCE
from scripts.verify_navigation_sweep import _cross, _sub, read_mesh, player_support_sweep
from scripts.waypoint_bridge_anchors import anchor_radii, approach_radii
from scripts.waypoint_bridge_contact_calibration import FloorContact, MARGIN as CONTACT_MARGIN
from scripts.waypoint_bridge_floor import strip_projection
from scripts.waypoint_bridge_transition import SHELL, OBSTACLE_SHELL
from scripts.waypoint_deck_proof import certify
from scripts.waypoint_deck_response import DeckResponse, DeckStep, LIMIT_XYZ, RESERVE, ROUNDING_DISTANCE, ROUNDING_XYZ
from scripts.waypoint_grade_pulse import slope_pulse_limit
from scripts.waypoint_local_corridor import GUARD, RADIAL, MARGIN
from scripts.waypoint_local_course import LATERAL, PADDING, LIMITS
from scripts.waypoint_surface_profile import floor_sampler, profile
from scripts.waypoint_terrain_clearance import support_roles, sweep_track
from scripts.waypoint_terrain_feedback import TerrainFeedback, _point
from scripts import waypoint_watch_checkpoint as checkpoints
from scripts.waypoint_watch_checkpoint import TIP

MESH_INDEX = "83885E571460CFFB6D5708065765F65CD85693D0A80A7729E746C4631BC3D5F3"
WEST_STOP = "DFECB7A9BDABE1F2BAB80EA34D4F1EEAAD5DFBE773887D07BF10BA1D24A69518"
MOTION_367 = "49C20A736B022E5C44CA4683466FF03DA33F5FE79C993D9D137F713ECB5BD4E6"
MOTION_368 = "600FAE3A79ABDE680A28652139EBFA0558DAEA993DA738874C26619ACF4BFD86"
# The two placements in each shared asset folder have distinct world-space
# bounds. 338 and 339 include a separate last-to-first reset box.
EXIT_TRACKS = {
    337: ("4560D91EBD0A35AFF6457546CC1532696609442061EA16E5EF7EC01B4BA9A176", 180, 337),
    338: ("9B65FE4782AA7AC4833BB02E1A0614FE0D519798E7D2741E2ADF55E4045F1FAF", 301, 339),
    339: ("1F33E78DF31AA16921031A4CFD031E20634EFEA5432080511101FBC0D7059314", 301, 339),
    340: ("80F5AA4A368BC7FB9D325D38BA5D64DFECBD1AAF34163CD28A565A82A5ECE4BB", 180, 340),
    341: ("91F2F74EBCD730DF360305F40EF72ADC5A69C4191181ED7558898E0AE401CB05", 180, 340),
}
TRACKS = (*EXIT_TRACKS, 367, 368)
DECK = (384, 31472, "hkpMoppBvTreeShape")
TURN, EXIT = (7225.45, 3052.56), (7346.45, 3050.89)
# The first bend passes 367 on the high-Z side. Return across the lane before
# 368's low sweep at X 7242. Keep the original endpoints and walking budget.
DIRECT = ((TURN, 2), (EXIT, 46))
DETOUR = (((7231.45, 3053.72), 4), ((7240.45, 3050.42), 4), (EXIT, 40))
# All centers plus the horizontal observation error and .001 for rounding.
WIDTH, PAD = LATERAL+RADIAL+.001, PADDING+RADIAL+.001
REACH = .551  # beyond either bottom sphere plus the full support shell


def _require(value, reason):
    if not value:
        raise ValueError(reason)


def contact_bounds(slope, radius):
    """Worst distance and angle to any point on or below the upper surface.

    For any point within reach, its rise from the local floor is at most
    slope * horizontal displacement. A vector v from that point to any
    spine point therefore has v.y + slope*|v.xz| >= bottom. Vectors within
    the shell but >=30 degrees from up cannot exceed the cone support below.
    This uses the *unlifted* .060 foot offset, no credit for the slope lift.
    """
    _require(type(slope) in (float, int) and 0 <= slope < 1/math.sqrt(3)
             and radius in (.25, .50), "invalid support parameters")
    bottom = radius+OFFSET-slope*RADIAL-REFERENCE-GUARD
    norm = math.hypot(1., slope)
    outside = (radius+SHELL+GUARD)*(math.sqrt(3)/2+slope/2)
    core = bottom/norm-radius
    _require(core > 0 and bottom > outside, "bare support or side contact unresolved")
    return dict(radius=radius, coreGap=core, stressedShellBound=core-SHELL,
                nominalShellBound=(radius+OFFSET-GUARD)/norm-radius-SHELL,
                outsideConeSlack=bottom-outside, coneDegrees=30,
                sufficientFootHeight=(radius+SHELL+GUARD)*norm-radius+slope*RADIAL)


def _extra(archive):
    # These additional records were used in the original local-square census.
    # The points have no inferred radius. Do not claim full object clearance.
    refs, _ = load(archive/"local-square.json", seam.west.REFS[0][1])

    def pinned(file):
        pin, = [h for k, h in refs["pins"].items() if Path(k).name == file.name]
        return load(file, pin)[0]

    census = pinned(seam.ARCHIVE/"watch-typed-hkx-census-20261126-r1.json")
    chair = pinned(archive/"stationary-bounds-v2.json")["empiricalChair"]
    envelope = pinned(archive/"orientation-envelope-513.json")["envelope"]
    other = pinned(archive/"rotation-excluded-template-only.json")["rows"][1]
    _require(other["ordinal"] == 534 and other["typedJoin"]["status"] == "empty-7318",
             "changed extra Watch placement")
    rows = [("watch-no-7318", p["placementKey"], [p["sourcePositionXYZ"]]*2, 0.)
            for p in census["placements"] if p["status"] == "no-7318"]
    rows.extend(("watch-empirical", p["placementKey"], p["boundsXYZ"], 0.) for p in (chair, envelope))
    rows.append(("watch-rotation-534", 534, [other["origin"]]*2, 0.))
    _require(len(rows) == 14, "changed extra Watch inventory")
    return rows


def _placement_rows(root):
    return seam._rows(root)+watch._additional(root)+_extra(root/"livecheck-archive-02")


def _sources(root):
    archive = root/"livecheck-archive-02"
    model = pins._load(root/"livecheck-connect-02/west-plaza-model.json", pins.MODEL)
    body, _ = read_mesh(archive/"p0384-body02.obj", pins.MESH)
    floors = [tuple(map(tuple, f)) for f in model["supports"]]
    line = model["proposedXYZ"]
    surface = profile(line, floors, offset=OFFSET, slope_adjusted=True)
    repeated, ids = support_roles(floors, body, surface, points=line)
    keys = {tuple(sorted(body[i])) for i in ids}
    indices = {i for i, f in enumerate(floors) if tuple(sorted(f)) in keys}
    _require(repeated == ids and len(indices) == len(keys) == 76 and len(floors) == 930,
             "unverified bridge support partition")
    index, _ = load(seam.ARCHIVE/"watch-source-body-index-map-bound-20261128-r1.json", MESH_INDEX)
    meshes = {(r["ordinal"], r["bodyOffset"], r["shapeClass"]): r
              for r in index["bodies"] if r.get("mesh")}
    rows = _placement_rows(root)
    _require(len(meshes) == 498 and meshes[DECK]["mesh"]["sha256"] == pins.MESH,
             "changed mesh inventory")
    obstacles = [f for i, f in enumerate(body) if i not in ids]+model["distinct"]
    _require(len(obstacles) == 714, "incomplete obstacle inventory")
    return dict(floors=floors, deck_indices=indices, deck=[body[i] for i in ids],
                rows=rows, meshes=meshes, obstacles=obstacles, boxes=corridor._bodies(archive, model))


def _mesh(key, box, meshes):
    record = meshes[key]
    info = record["mesh"]
    batch = seam.ARCHIVE/"watch-full-portable-replay-20261127-r1"
    faces, _ = read_mesh(batch/info["path"], info["sha256"])
    _require(record["boundsXYZ"] == box == watch._bounds_xyz(v for f in faces for v in f)
             and len(faces) == info["triangles"], "changed obstacle bounds")
    return faces


def _motion_spec(ordinal):
    _require(type(ordinal) is int and ordinal in TRACKS, "unsupported Watch motion")
    if ordinal in EXIT_TRACKS:
        return EXIT_TRACKS[ordinal][:2]
    return (MOTION_367, 296) if ordinal == 367 else (MOTION_368, 332)


def _motion_paths(motion_root, motion_367, motion_368):
    if motion_root is None:
        return {n: path for n, path in ((367, motion_367), (368, motion_368)) if path is not None}
    _require(motion_367 is None and motion_368 is None, "cannot mix motion root and individual reports")
    folders = {n: values[2] for n, values in EXIT_TRACKS.items()}
    return {n: Path(motion_root)/f"p{folders.get(n, n)}"/f"motion-{n}.json" for n in TRACKS}


def _motion_boxes(path, ordinal=367):
    digest, count = _motion_spec(ordinal)
    doc, _ = load(path, digest)
    _require(doc["schema"] == f"riftworld.watch-motion-{ordinal}/1" and doc["host"] == "LEGION"
             and type(doc["ordinal"]) is int and doc["ordinal"] == ordinal and doc["STOP"] is True
             and doc["placementKey"] == f"world_7168_2816.cdr|{ordinal}" and doc["skinAllowance"] == .26
             and doc["physicsExtentVerified"] is False
             and all(doc[k] is False for k in ("inputSent", "worldCollisionVerified", "navigationQualified"))
             and doc.get("executionEligible", False) is False, f"invalid motion {ordinal} identity")
    boxes = doc["boxesXYZ"]
    _require(type(boxes) is list and len(boxes) == count, f"incomplete motion {ordinal} intervals")
    if ordinal in (338, 339):
        _require(doc.get("keyIntervals") == doc.get("resetBoxIndex") == count-1,
                 f"missing reset box for motion {ordinal}")
    for box in boxes:
        _require(type(box) is list and len(box) == 2
                 and all(type(p) is list and len(p) == 3 and
                         all(type(x) in (int, float) and -1e7 <= x <= 1e7 for x in p) for p in box)
                 and all(lo <= hi for lo, hi in zip(*box)), f"invalid motion {ordinal} box")
    return boxes


def _transverse(floor, grade, start, end):
    """Upper bound the height rate along a perpendicular to the strip.

    strip_grade proved continuity on the expanded rectangle. A transverse
    chord therefore follows finitely many affine pieces. Include even tied
    faces and omit only those proven strictly buried throughout their patch.
    """
    dx, dz = (Fraction(b)-Fraction(a) for a, b in zip(start, end))
    norm = dx*dx+dz*dz
    _require(norm, "empty motion strip")
    visible = set(grade["terrainFaces"]+grade["deckFaces"])-set(grade["hidden"])
    _require(visible, "missing motion floor")
    maximum = Fraction(0)
    for i in visible:
        a, b, c = (tuple(map(Fraction, v)) for v in floor[i])
        nx, ny, nz = _cross(_sub(b, a), _sub(c, a))
        _require(ny, "vertical motion floor")
        maximum = max(maximum, (nx*dz-nz*dx)**2/(ny*ny*norm))
    _require(maximum <= Fraction(grade["maximumSlope"])**2, "unexpected transverse slope")
    return min(grade["maximumSlope"], math.sqrt(maximum)+GUARD)


def _tall_arc(line, slope, transverse=None):
    # The .5 radius planner spine shifted up .20 and extended .200001
    # each way encloses the measured 2.200000048 tall capsule. Enclose every
    # off-axis floor height and any permitted slope correction as well.
    lift = .5*(math.hypot(1., slope)-1)
    variation = slope*WIDTH
    if transverse is not None:
        # The observation error may point in any direction. Only the
        # remaining, purely lateral displacement gets the tighter bound.
        _require(0 <= transverse <= slope, "invalid transverse slope")
        variation = transverse*(WIDTH-RADIAL)+slope*RADIAL
    extra = REFERENCE+variation+lift+GUARD
    return [[x, y+OFFSET+.20, z] for x, y, z in line], extra


def _motion_gap(line, slope, boxes, *, transverse=None):
    """Check every animation interval against every complete padded floor piece."""
    arc, extra = _tall_arc(line, slope, transverse)
    best, pieces = math.inf, 0
    for a, b in zip(arc, arc[1:]):
        steps = max(1, math.ceil(math.dist(a, b)/.05))
        p = a
        for i in range(1, steps+1):
            q = [u+(v-u)*i/steps for u, v in zip(a, b)]
            pieces += 1
            left, bottom, near = map(min, zip(p, q))
            right, top, far = map(max, zip(p, q))
            # The expanded spine stays inside this Y range. In XZ, the
            # centerline AABB plus a WIDTH disk contains the whole piece.
            low = bottom+.5-.200001-extra
            high = top+1.3+.200001+extra
            for j, ((x, y, z), (u, v, w)) in enumerate(boxes):
                dx, dz = max(left-u, x-right, 0.), max(near-w, z-far, 0.)
                horizontal = max(0., math.hypot(dx, dz)-WIDTH)
                vertical = max(0., low-v, y-high)
                gap = math.hypot(horizontal, vertical)-.50-OBSTACLE_SHELL-GUARD
                if gap < best:
                    best, index, segment = gap, j, [p[::2], q[::2]]
            p = q
    _require(math.isfinite(best), "missing motion comparison")
    return dict(minimumGap=best, boxIndex=index, pieceXZ=segment, pieces=pieces,
                comparisons=pieces*len(boxes), marginProved=best > MARGIN)


def _obstacles(line, corners, slope, rows, meshes, obstacles, boxes, *, motions=()):
    """Check a tall capsule anywhere over the full strip, including each ramp."""
    arc, extra = _tall_arc(line, slope)
    low = min(p[1] for p in arc)-.200001-extra
    high = max(p[1] for p in arc)+2.000001+extra
    xs, zs = zip(*corners)
    envelope = min(xs), min(zs), max(xs), max(zs)
    nearest, detail = {}, []

    def box_check(kind, key, box, margin):
        margin = max(margin, OBSTACLE_SHELL)
        horizontal = seam._gap(box, margin, envelope, corners)
        vertical = max(box[0][1]-high, low-box[1][1])-margin-GUARD
        gap = max(horizontal, vertical)
        if gap <= MARGIN and kind == "watch-mesh":
            if tuple(key) != DECK:
                _require(margin == OBSTACLE_SHELL, "unsupported mesh shell")
                detail.extend(_mesh(tuple(key), box, meshes))
            return  # the pinned deck body was already split into floor and obstacles
        _require(gap > MARGIN, f"unresolved {kind} {key}")
        if kind not in nearest or gap < nearest[kind]["gap"]:
            nearest[kind] = dict(id=key, gap=gap)

    for kind, key, box, margin in rows:
        box_check(kind, key, box, margin)
    for kind, bounds in boxes.items():
        for i, box in enumerate(bounds):
            box_check(kind, i, box, OBSTACLE_SHELL)
    faces = obstacles+detail
    sweep = sweep_track(arc, faces, horizontal_error=WIDTH, height_error=.200001+extra,
                        tracking_error=OBSTACLE_SHELL)
    _require(sweep["suppliedSurfaceMarginProved"], "unresolved non-support obstacle")
    return dict(triangles=len(faces), triangleGap=sweep["approximateLowerBound"],
                minimumBoxGap=min(r["gap"] for r in nearest.values()), nearest=nearest,
                anchorRadii=anchor_radii(rows, corners, low, high, tested=motions))


class _Lane(TerrainFeedback):
    """Reuse prediction and trace checks strictly in simulation, never a live corridor."""
    def __init__(self, start, end, sample, slope, *, faces, disk):
        self.origin, self.length = start, planar_distance(start, end)
        self.s, self.c = (end.x-start.x)/self.length, (end.z-start.z)/self.length
        self.low, self.high = -PADDING, self.length+PADDING
        self.lateral, self.sample = LATERAL, sample
        self.faces, self.disk = faces, disk
        self.support_step = None
        self.held_drift_y = 0.
        self.forward_limit = slope_pulse_limit(slope)
        self.model = dict(schema="rr2.simulated-bridge-strip/1", bearing=math.degrees(math.atan2(self.s, self.c)),
                          **LIMITS)
        # Top floor height is continuous, lifted height need not be at an edge.
        self.variation = slope*RADIAL+.50*(math.hypot(1., slope)-1)+GUARD

    def check(self, position):
        x, y, z = _point(position)
        along, lateral = self._project(x, z)
        predicted = self.sample(x, z)
        # The strip-wide estimate can charge a steep plane's slope lift
        # twice, even on a single flat. Bound the *unlifted* floor change
        # separately from the possible lifts of faces meeting this disk.
        raw, low, high, slope = self.disk(x, z)
        base = raw + OFFSET
        _require(0 <= low <= high and 0 <= slope and
                 base+low-GUARD <= predicted <= base+high+GUARD, "inconsistent bridge disk")
        local = max(abs(y-(base+low)), abs(y-(base+high)))+slope*RADIAL+GUARD
        bound = min(abs(y-predicted)+self.variation, local)+self.held_drift_y
        _require(bound <= REFERENCE, "bridge height outside reference")
        return dict(along=along, lateral=lateral, heightBound=bound, predictedY=predicted)

    def trace(self, start, goal, points, **bounds):
        original = super().trace(start, goal, points, **bounds)
        if self.support_step is None:
            return original
        step, stats = self.support_step
        resolved, proof = step.resolve([_point(p) for p in points])
        if len(resolved) != len(points):
            original = super().trace(start, goal, [Position(*p) for p in resolved], **bounds)
        stats["verifiedSteps"] += 1
        stats["segments"] += proof["segments"]
        stats["addedKnots"] += len(resolved)-len(points)
        stats["maximumInteriorRise"] = max(stats["maximumInteriorRise"], proof["rise"])
        for name in ("playerGap", "plannerGap"):
            stats[name] = min(proof[name], stats[name]) if stats[name] is not None else proof[name]
        if proof.get("straightGap", 1.) <= 0:
            stats["unresolvedStraightSteps"] += 1
            stats["worstStraightGap"] = min(stats["worstStraightGap"], proof["straightGap"])
        return original


def _strip(sources, start, end, count):
    floor = sources["floors"]
    grade, disk = strip_projection(floor, sources["deck_indices"], start, end,
                                   width=WIDTH+REACH, padding=PAD+REACH, radial=RADIAL)
    slope = grade["maximumSlope"]
    x, z = start
    dx, dz = end[0]-x, end[1]-z
    length = math.hypot(dx, dz)
    sx, sz = dx/length, dz/length

    def station(t):
        return x+sx*t, z+sz*t

    a, b = station(-PAD), station(length+PAD)
    corners = [(u+sz*v, w-sx*v) for u, w in (a, b) for v in (-WIDTH, WIDTH)]
    span = [[u, 0., w] for u, w in (a, b)]
    raw = profile(span, floor, offset=0.)
    _require(raw["maxJump"] == 0 and raw["maxSlopeDegrees"] <= grade["maximumDegrees"],
             "unexpected grade or discontinuity")
    motions = [f"motion{n}" for n in TRACKS if f"motion{n}" in sources]
    obstacles = _obstacles(raw["pointsXYZ"], corners, slope, sources["rows"], sources["meshes"],
                           sources["obstacles"], sources["boxes"], motions=motions)
    if motions:
        cross = _transverse(floor, grade, start, end)
        for name in motions:
            boxes = sources[name]
            original = _motion_gap(raw["pointsXYZ"], slope, boxes)
            refined = _motion_gap(raw["pointsXYZ"], slope, boxes, transverse=cross)
            obstacles[name] = dict(refined, transverseSlope=cross, fullSlopeBound=original)
    # A slope correction can jump at a face change. Enclose the full range
    # over the raw continuous floor instead of interpolating the larger lift
    # backward across a flat. Also cover the displaced XZ center's floor.
    half_lift = .25*(math.hypot(1., slope)-1)
    centerline = [[u, y+OFFSET+half_lift, w] for u, y, w in raw["pointsXYZ"]]
    shell = player_support_sweep(centerline, sources["deck"], horizontal_error=RADIAL,
                                 height_error=REFERENCE+half_lift+slope*RADIAL+GUARD,
                                 tracking_error=SHELL)
    selected = [floor[i] for i in grade["terrainFaces"]+grade["deckFaces"]]
    sample = lru_cache(maxsize=4096)(floor_sampler(selected, offset=OFFSET, slope_adjusted=True))

    def point(u, w):
        return Position(u, sample(u, w), w)

    positions = [point(*start)]+[point(*station(length*i/count)) for i in range(1, count)]+[point(*end)]
    legs = []
    for p, q in zip(positions, positions[1:]):
        lane = _Lane(p, q, sample, slope, faces=selected, disk=disk)
        lane.deck = sources["deck"]
        lane.check(p)
        lane.check(q)
        legs.append((p, q, lane))
    return legs, dict(originXZ=start, endXZ=end, distanceXZ=length, stages=count,
                      bearing=lane.model["bearing"], maximumForwardMs=lane.forward_limit,
                      maxDiskHeightChange=lane.variation, grade=grade, obstacles=obstacles,
                      player=contact_bounds(slope, .25), planner=contact_bounds(slope, .50),
                      stressedCenterlineShellClear=shell["positiveSeparationProved"],
                      stressedCenterlineShellGap=shell["approximateLowerBound"])


def prepare(root, *, motion_367=None, motion_368=None, detour=False, motion_root=None):
    root = Path(root)
    paths = _motion_paths(motion_root, motion_367, motion_368)
    _require(type(detour) is bool and (not detour or (367 in paths and 368 in paths)),
             "detour requires both motion 367 and 368")
    motions = {f"motion{n}": _motion_boxes(path, n) for n, path in paths.items()}
    capsule = player.review(root)["capsule"]
    _require(capsule["radius"] == .25 and capsule["height"] == 2.200000047683716
             and capsule["lowerCenterLocalXYZ"] == [0., .25, 0.]
             and capsule["upperCenterLocalXYZ"] == [0., 1.9500000476837158, 0.],
             "changed 1182 capsule")
    sources = _sources(root)
    sources.update(motions)
    legs, strips = [], []
    start, previous = TIP[::2], Position(*TIP)
    for end, count in (DETOUR if detour else DIRECT):
        part, strip = _strip(sources, start, end, count)
        _require(len(part) == count and part[0][0] == previous
                 and (part[-1][1].x, part[-1][1].z) == end, "bridge course did not join exactly")
        start, previous = end, part[-1][1]
        legs.extend(part)
        strips.append(strip)
    _require(start == EXIT and len(legs) == 48, "incomplete bridge course")
    if not all(s["obstacles"][name]["marginProved"] for s in strips for name in motions):
        return [], strips
    if detour:
        for _, _, guard in legs:
            guard.split_long_turns = True
    return legs, strips


def _west(root):
    stop, digest = load(root/"navigation-live-02/stage-leg22/settled.json", WEST_STOP)
    _require(stop["status"] == "pass" and len(stop["samples"]) == 2, "unverified western stop")
    last = stop["samples"][-1]
    observed, heading = Position(**last["position"]), last["bearing"]
    rows = checkpoints.checkpoints(root)
    _require(len(rows) == 32 and checkpoints.locate(rows, observed) == rows[0],
             "wrong western station")
    legs = []
    for row in rows:
        origin = Position(*row["origin"])
        guard, detail = checkpoints.select(root, origin)
        _require((detail["mode"], detail["index"]) == (row["mode"], row["index"]),
                 "wrong approach checkpoint")
        guard.forward_limit = detail["maximumForwardMs"]
        guard.check = lru_cache(maxsize=4096)(guard.check)
        guard.sample = lru_cache(maxsize=4096)(guard.sample)
        legs.append((origin, guard.goal(guard.length), guard))
    _, goal, first = legs[0]
    first.check(observed)
    legs[0] = observed, goal, first
    _require(legs[-1][1] == Position(*TIP), "approach did not reach the stopped bridge checkpoint")
    return legs, heading, dict(settledSha256=digest, recordedXYZ=last["position"],
                               bearing=heading, simulatedStartY=first.sample(observed.x, observed.z),
                               approachStages=len(legs), automaticResume=False)


def _tangent_feedback(gap):
    """Simulate a measured-size lower sphere on the finite floor triangles.

    Each admitted center is at least .55 inside the source coverage for
    both terrain and bridge lanes. The sphere needs only .25 + the margin.
    An added vertical residual is a sensitivity test, never a clearance.
    """
    _require(type(gap) in (int, float) and abs(gap) <= SHELL, "invalid tangent gap")

    @lru_cache(maxsize=80)
    def floor(guard):
        return FloorContact(guard.faces)

    @lru_cache(maxsize=8192)
    def height(guard, x, z):
        guard._project(x, z)
        y, _, _ = floor(guard)(x, z, radius=.25, margin=CONTACT_MARGIN)
        return y + gap

    return height


def _response_lines(legs, strips):
    """All center and outer XZ lines, split at the actual upper support seams."""
    _require(len(legs) == 48 and len(strips) == len(DETOUR), "incomplete deck response")
    start = 0
    for i, row in enumerate(strips):
        x, z = row["originXZ"]
        dx, dz = row["endXZ"][0]-x, row["endXZ"][1]-z
        length = math.hypot(dx, dz)
        guard = legs[start][2]
        start += row["stages"]
        # Recheck every chord along the center and both extremes of the
        # admitted lane. The analytic bound applies between those lines
        # using the continuous upper floor on the entire expanded rectangle.
        for lateral in (0., RADIAL-LATERAL, LATERAL-RADIAL):
            line = [[x+(dx*t+dz*lateral)/length, 0., z+(dz*t-dx*lateral)/length]
                    for t in (-PAD, length+PAD)]
            raw = profile(line, guard.faces, offset=0.)
            _require(raw["maxJump"] == 0 and raw["maxSlopeDegrees"] <= row["grade"]["maximumDegrees"],
                     "unsupported deck response path")
            yield i, lateral, raw["pointsXYZ"]
    _require(start == len(legs), "incomplete deck sweep")


def _rounded_obstacles(strips, *, held_drift_y=0.):
    """A rounded point can lose at most the 3D rounding radius in distance."""
    minimum = math.inf
    for row in strips:
        for x, z in (row["originXZ"], row["endXZ"]):
            _require(abs(x)+WIDTH+PAD+REACH < LIMIT_XYZ[0] and abs(z)+WIDTH+PAD+REACH < LIMIT_XYZ[2],
                     "strip outside Watch rounding range")
        bounds = row["obstacles"]
        gaps = (bounds["triangleGap"], bounds["minimumBoxGap"],
                *(bounds[f"motion{n}"]["minimumGap"] for n in TRACKS))
        for gap in gaps:
            bound = math.nextafter(gap-ROUNDING_DISTANCE-held_drift_y, -math.inf)
            _require(math.isfinite(bound) and bound > MARGIN, "rounded bridge obstacle margin")
            minimum = min(minimum, bound)
    _require(math.isfinite(minimum), "missing bridge obstacle bounds")
    return minimum


def _deck_model(deck, strips, floors, *, finite, stress_banks, held_drift=False):
    """Optionally charge the unmeasured deck margin on both banks as a control."""
    terrain = []
    if stress_banks:
        visible = {i for row in strips for i in row["grade"]["terrainFaces"] if i not in row["grade"]["hidden"]}
        _require(finite and visible, "missing finite bank support")
        terrain = [floors[i] for i in sorted(visible)]
    slopes = [s["grade"]["maximumSlope"] for s in strips]
    _require(not held_drift or stress_banks, "held drift requires both banks")
    response = DeckResponse(deck, slopes, reach=REACH, finite=finite, terrain=terrain, held_drift=held_drift)
    return response, certify(response, floors, strips, width=WIDTH, padding=PAD)


def _resolve_deck(root, legs, strips, free_height, *, finite=False, stress_banks=False, held_drift=False):
    """Resolve only simulated proposals. All read errors are applied later."""
    _require(legs, "missing bridge course")
    deck = legs[0][2].deck
    floors = pins._load(Path(root)/"livecheck-connect-02/west-plaza-model.json", pins.MODEL)["supports"]
    response, proof = _deck_model(deck, strips, floors, finite=finite, stress_banks=stress_banks,
                                  held_drift=held_drift)
    paths = []
    for i, lateral, raw in _response_lines(legs, strips):
        band = response.envelope(raw)
        paths.append(dict(strip=i, lateral=lateral, **response.verify(band)))
    summary = dict(deckFaces=len(deck), stripProof=proof, paths=paths, horizontalError=RADIAL, heightError=REFERENCE,
                   sweptHalfBand=response.half_band, shell=SHELL, constructionReserve=RESERVE,
                   roundingXYZ=ROUNDING_XYZ, effectiveRadial=response.radial, effectiveHeightError=response.vertical,
                   roundedObstacleGap=_rounded_obstacles(strips, held_drift_y=response.held_drift_y),
                   maximumRise=response.maximum_rise, evaluated=0, adjusted=0, largestRise=0.,
                   scope="Unilateral deck support on simulated feet before read errors. "
                         "The original unconstrained stress failures and live stop remain in force.")
    if held_drift:
        summary["heldDriftY"] = response.held_drift_y
    summary["stepSweeps"] = steps = dict(verifiedSteps=0, segments=0, addedKnots=0,
                                         maximumInteriorRise=0., playerGap=None, plannerGap=None,
                                         unresolvedStraightSteps=0, worstStraightGap=0.)
    for _, _, guard in legs:
        guard.held_drift_y = response.held_drift_y
        guard.support_step = DeckStep(response, guard.faces), steps

    def height(guard, x, z):
        free = free_height(guard, x, z)
        if not isinstance(guard, _Lane):
            return free  # No change on any West approach or reentry.
        _require(guard.deck is deck, "changed deck response source")
        y = response.apply(x, guard.disk(x, z)[0], free, z=z)
        summary["evaluated"] += 1
        if y > free:
            summary["adjusted"] += 1
            summary["largestRise"] = max(summary["largestRise"], y-free)
        return y

    return height, summary


def _trial_row(trial, phase, stages):
    row = {k: trial[k] for k in ("name", "completed", "turns", "maximumPulses", "stopReason",
                                 "stoppedLeg", "stoppedStage", "maxima", "turnPulses")}
    row.update(phase=phase, finished=trial["completed"] == stages
               and trial["stopReason"] is None and trial["stoppedLeg"] is None)
    for name in ("bridgeReserve", "turnPreview"):
        if name in trial:
            row[name] = trial[name]
    return row


def _trial_options(west_bypass, bridge_reserve, turn_groups):
    options = {"reacquire": True} if west_bypass or bridge_reserve else {}
    if bridge_reserve:
        options["bridge_reserve"] = True
    if turn_groups is not None:
        _require(west_bypass, "turn preview requires western bypass")
        options["turn_preview"] = turn_groups
    elif west_bypass:
        options["turn_audit"] = True
    return options


def _results(legs, heading, cases, *, foot_height=None, west_bypass=False, bridge_reserve=False, turn_groups=None):
    options = _trial_options(west_bypass, bridge_reserve, turn_groups)
    return [_trial_row(replay.approach_trial(legs, heading, case, foot_height=foot_height, **options),
                       case.phase, len(legs)) for case in cases]


def _interruption_check(root, legs):
    """Retest each simulated West release independently of the next planned leg."""
    rows = checkpoints.checkpoints(root, west_bypass=True)
    _require(len(rows) == 36 and len(legs) == len(rows)+48, "incomplete West bypass for reentry")
    indices = {}
    for index, row in enumerate(rows):
        _, goal, guard = legs[index]
        selected = checkpoints.confirm(row, guard, west_bypass=True)
        _require(guard not in indices and goal == Position(*row["goalXYZ"])
                 and selected["maximumForwardMs"] == guard.forward_limit, "changed West reentry guide")
        indices[guard] = index

    @lru_cache(maxsize=32768)
    def locate(point):
        return checkpoints.reacquire(rows, point)

    approach = checkpoints.ARRIVAL - replay.sim.BOUNDS.horizontal_error - replay.sim.BOUNDS.approach_reserve
    result = dict(approachReleases=0, anchor=0, interior=0, face=0, walk=0, withheld=0, beforeArrival=0, bridgeStops=0,
                  **LIMITS, automaticResume=False,
                  scope="Hypothetical new reviews after W on the approach only. Check the simulated root, "
                        "observed point and opposite read error. Withhold matches before approach arrival. "
                        "No combat, session or live recovery inferred.")

    def observe(guard, actual, pose):
        if guard not in indices:
            return  # Bridge simulation has no scoped checkpoint or reentry.
        i = indices[guard]
        result["approachReleases"] += 1
        obs = pose.position
        opposite = Position(2*actual.x-obs.x, 2*actual.y-obs.y, 2*actual.z-obs.z)
        points = obs, actual, opposite
        tip = Position(*TIP)
        at_end = planar_distance(obs, tip) <= checkpoints.ARRIVAL+RADIAL
        if at_end:
            _require(i == len(rows)-1, "reentry would skip a guide")
            if any(replay.wp.spatial_distance(obs, p) > .02 or
                   planar_distance(p, tip) > checkpoints.ARRIVAL+RADIAL for p in points):
                result["withheld"] += 1
            elif planar_distance(obs, tip) > approach:
                result["beforeArrival"] += 1
                result["withheld"] += 1
            else:
                result["bridgeStops"] += 1
            return
        try:
            row, inside = locate(obs)
        except ValueError:
            result["withheld"] += 1
            return
        # An intervention may leave us partway through this guide or at
        # the next anchor. Any other successful selection is a replay fault.
        j = i if inside else i+1
        _require(j < len(rows) and row == rows[j], "reentry would skip or repeat a guide")
        _, target, selected = legs[j]
        try:
            for point in points:
                if replay.wp.spatial_distance(obs, point) > .02 or locate(point) != (row, inside):
                    result["withheld"] += 1
                    return
                selected.check(point)
            if not inside and planar_distance(obs, legs[i][1]) > approach:
                result["beforeArrival"] += 1
                result["withheld"] += 1
                return
            plan = replay.approach_plan(obs, pose.bearing, target, replay.sim.TURN_SEEDS,
                                        forward_limit=selected.forward_limit, split_long_turns=True)
        except ValueError:
            result["withheld"] += 1
            return
        result["interior" if inside else "anchor"] += 1
        result[plan["action"]] += 1

    return result, observe


def _west_responses(root, legs, heading, height, *, groups=None, west_bypass=False, held_out=False,
                    bridge_checks=False, bridge_reserve=False, turn_groups=None):
    """Keep the timing and displacement of each archived pulse paired."""
    from scripts.waypoint_west_responses import AUDIT, group_key, response_groups
    if groups is None:
        groups = response_groups(root)
    extra, options = {}, _trial_options(west_bypass, bridge_reserve, turn_groups)
    observers = []
    if west_bypass:
        extra["interruptions"], west = _interruption_check(root, legs)
        observers.append(west)
    if bridge_checks:
        extra["bridgeInterruptions"], bridge = replay.bridge_interruption_check(legs)
        observers.append(bridge)
    if observers:
        def observe(guard, actual, pose):
            for check in observers:
                check(guard, actual, pose)
        options["on_release"] = observe
    if held_out:
        from scripts.waypoint_west_responses import HELD_OUT_AUDIT, HELD_OUT_STAGES, held_out_groups
        # Replace whole response groups. Keep the original turn groups when
        # the three earlier independent legs have no such observation.
        replacement = held_out_groups(root)
        groups = groups | replacement
        extra.update(heldOutAuditSha256=HELD_OUT_AUDIT, heldOutStages=HELD_OUT_STAGES,
                     heldOutGroups=sorted(k+("-long" if long else "-short") for k, long in replacement))
    ranges = {group: (min(r[0] for r in samples), max(r[0] for r in samples))
              for group, samples in groups.items()}
    holds = {}
    for (key, _), seq in groups.items():
        holds.setdefault(key, set()).update(r[0] for r in seq)
    # For the held-out lengths 5, 3, 1, 6, 3, 3 a common phase repeats
    # every 30 offsets. Preserve the original 35-offset control exactly.
    offsets = math.lcm(*map(len, groups.values())) if held_out else max(map(len, groups.values()))
    results = []
    for offset in range(offsets):
        for phase in (0., .45, -.45):
            cursor = dict.fromkeys(groups, 0)
            outside = outside_key = matches = 0

            def response(key, hold):
                nonlocal outside, outside_key, matches
                group = group_key(key, hold)
                samples = groups[group]
                index = (offset + cursor[group]) % len(samples)
                cursor[group] += 1
                low, high = ranges[group]
                durations = holds[group[0]]
                outside += not low <= hold <= high
                outside_key += not min(durations) <= hold <= max(durations)
                matches += hold in durations
                _, delay, rate, lateral = samples[index]
                return rate, delay, lateral

            name = "held-out" if held_out else "west"
            case = replay.Stress(f"{name}-{offset}-{phase}", phase=phase, y_bias=.01176, z_axis=phase < 0)
            trial = replay.approach_trial(legs, heading, case, foot_height=height, responses=response, **options)
            row = _trial_row(trial, phase, len(legs))
            results.append(dict(row, offset=offset, pulses=sum(cursor.values()), outsideHoldRange=outside,
                                outsideKeyRange=outside_key, matchedKeyDuration=matches))
    counts = {key+("-long" if long else "-short"): len(rows) for (key, long), rows in groups.items()}
    stopped = sum(not row["finished"] for row in results)
    return dict(auditSha256=AUDIT, groupSizes=counts, offsets=offsets, results=results, **extra,
                keyDurations={k: sorted(v) for k, v in holds.items()},
                completeCases=len(results)-stopped, stoppedCases=stopped,
                scope="Simulated speeds and signed lateral steps paired with estimated midpoint delay. "
                      "Cycle independently within key and duration groups. Durations above 100 ms for W "
                      "or 40 ms for turns are long. outsideHoldRange uses the group, outsideKeyRange "
                      "uses the full key. An observed duration need not use its original response. "
                      "Vertical errors and reuse on new terrain are hypothetical.")


def _compare_player(legs, heading, cases, controls, height, root, groups, *, west_bypass=False,
                    bridge_checks=False, bridge_reserve=False, turn_groups=None):
    from scripts.waypoint_player_terrain_trial import terrain_trial
    alternative = terrain_trial(legs)
    options = {"west_bypass": True} if west_bypass else {}
    if bridge_reserve:
        options["bridge_reserve"] = True
    if turn_groups is not None:
        options["turn_groups"] = turn_groups
    results = _results(alternative, heading, cases, foot_height=height, **options)
    stress = _results(alternative, heading, controls, foot_height=height, **options)
    comparison = dict(**LIMITS, liftRadius=.25, footOffset=OFFSET, diskRadius=RADIAL,
                      heightLimit=REFERENCE, contactResponseVerified=False,
                      completeCases=sum(t["finished"] for t in results),
                      stoppedCases=sum(not t["finished"] for t in results),
                      stressStoppedCases=sum(not t["finished"] for t in stress),
                      results=results, stressResults=stress,
                      scope="Separate terrain height comparison before the ramp. Same planned XYZ, "
                            "obstacle margins and bridge model. The original stops still apply.")
    if groups is not None:
        if bridge_checks:
            options["bridge_checks"] = True
        comparison["westResponses"] = _west_responses(root, alternative, heading, height, groups=groups, **options)
    return comparison


def review(root, *, from_west=False, motion_367=None, motion_368=None, tangent_gap_y=None, detour=False,
           west_responses=False, compare_player_height=False, west_bypass=False, motion_root=None,
           held_out_responses=False, resolve_deck=False, bridge_reserve=False, finite_deck=False, stress_banks=False,
           turn_preview=False, held_drift=False):
    _require(type(turn_preview) is bool and (not turn_preview or west_bypass is True),
             "turn preview requires --west-bypass")
    _require(all(type(v) is bool for v in (resolve_deck, finite_deck, stress_banks, held_drift)),
             "invalid deck response choice")
    stress_banks = stress_banks or held_drift
    finite_deck = finite_deck or stress_banks
    resolve_deck = resolve_deck or finite_deck
    _require(type(bridge_reserve) is bool and (not bridge_reserve or resolve_deck),
             "bridge reserve requires --resolve-deck or --finite-deck")
    if resolve_deck:
        _require(detour is True and motion_root is not None, "deck response requires --detour and --motion-root")
        _require(tangent_gap_y is None or (type(tangent_gap_y) in (float, int) and tangent_gap_y == 0),
                 "deck response uses unbiased .25 tangency")
        tangent_gap_y = 0.
    _require(type(held_out_responses) is bool, "invalid held-out response choice")
    _require(type(west_bypass) is bool and (not west_bypass or (from_west is True and detour is True)),
             "western bypass requires --from-west and --detour")
    _require(type(compare_player_height) is bool and (not compare_player_height or (from_west and detour)),
             "player height comparison requires the complete West detour")
    height = None if tangent_gap_y is None else _tangent_feedback(tangent_gap_y)
    paths = _motion_paths(motion_root, motion_367, motion_368)
    legs, strips = prepare(root, motion_367=motion_367, motion_368=motion_368, detour=detour, motion_root=motion_root)
    heading = 90.
    cases = replay.CASES + replay.CHALLENGES
    distance = sum(s["distanceXZ"] for s in strips)
    extra = dict(detour=detour, westBypass=west_bypass, motionOrdinals=list(paths))
    unresolved = []
    for ordinal in paths:
        name = f"motion{ordinal}"
        digest, count = _motion_spec(ordinal)
        bounds = [s["obstacles"][name] for s in strips]
        _require(len(bounds) == len(DETOUR if detour else DIRECT), f"missing motion {ordinal} strip")
        extra[name] = dict(sha256=digest, boxes=count, skinAllowance=.26,
                           minimumGap=min(r["minimumGap"] for r in bounds),
                           marginRequired=MARGIN, obstacleShell=OBSTACLE_SHELL,
                           marginProved=all(r["marginProved"] for r in bounds),
                           physicsExtentVerified=False,
                           scope="Conditional render motion on the modeled bridge strips only. "
                                 "No physical extent or collision response inferred.")
        if not extra[name]["marginProved"]:
            unresolved.append(str(ordinal))
    if unresolved:
        return dict(status="blocked", reason="unresolved motion " + ", ".join(unresolved), strips=strips,
                    liveStopXYZ=TIP, anchorExtentsVerified=False, **LIMITS, **extra)
    if resolve_deck:
        height, extra["deckResponse"] = _resolve_deck(root, legs, strips, height, finite=finite_deck,
                                                      stress_banks=stress_banks, held_drift=held_drift)
        extra["finiteDeck"] = finite_deck
        extra["bankSensitivity"] = stress_banks
        extra["bridgeReserveEnabled"] = bridge_reserve
    options = dict(west_bypass=west_bypass, bridge_reserve=bridge_reserve)
    groups = None
    if west_responses or held_out_responses or turn_preview:
        from scripts.waypoint_west_responses import AUDIT, response_groups
        groups = response_groups(root)
    if west_bypass:
        extra["turnPreviewEnabled"] = turn_preview
    if turn_preview:
        # Freeze the original long-turn evidence for both response sets.
        # The held-out set changes only W and short A responses.
        options["turn_groups"] = groups
        extra["turnResponseSha256"] = AUDIT
    if from_west:
        prefix, heading, start = _west(Path(root))
        if detour:
            if west_bypass:
                from scripts.waypoint_wide_seam import replace_seam
            else:
                from scripts.waypoint_seam_detour import replace_seam
            prefix, extra["seamDetour"] = replace_seam(root, prefix)
            _require(len(prefix) == (36 if west_bypass else 32), "invalid detour stage count")
            start["approachStages"] = len(prefix)
            for _, _, guard in prefix:
                guard.split_long_turns = True
        _require(len(legs) == 48 and prefix[-1][1] == legs[0][0], "invalid bridge handoff")
        if west_bypass:
            extra["approachAnchorRadii"] = approach_radii(_placement_rows(Path(root)), prefix)
        legs = prefix + legs
        distance += math.fsum(planar_distance(p, q) for p, q, _ in prefix)
        # Scale only alternating pose error. Preserve all response profiles,
        # turn rates and limits, and replay the original stress cases separately.
        cases = tuple(replace(c, phase=c.phase*.45) if c.phase else c for c in replay.CASES)
        controls = tuple(c for c in replay.CASES if c.phase) + replay.CHALLENGES
        if height is not None:
            p, _, guard = legs[0]
            start["simulatedStartY"] = height(guard, p.x, p.z)
        stress = _results(legs, heading, controls, foot_height=height, **options)
        count = sum(r["finished"] for r in stress)
        extra.update(start=start, phaseScale=.45, stressResults=stress, stressCompleteCases=count,
                     stressStoppedCases=len(stress)-count,
                     startScope="Recorded XZ and bearing only. Simulated Y follows the model. "
                                "No continuity with a live session is inferred.")
    if height is not None:
        extra["tangentModel"] = dict(radius=.25, margin=CONTACT_MARGIN, gapY=tangent_gap_y,
                                     scope="Simulated vertical gap above finite floor tangency before "
                                           "read errors. No measured response or clearance inferred.")
    results = _results(legs, heading, cases, foot_height=height, **options)
    options["bridge_checks"] = resolve_deck
    if west_responses:
        extra["westResponses"] = _west_responses(root, legs, heading, height, groups=groups, **options)
    if held_out_responses:
        extra["heldOutResponses"] = _west_responses(root, legs, heading, height, groups=groups, held_out=True, **options)
    if compare_player_height:
        extra["playerTerrainTrial"] = _compare_player(legs, heading, cases, controls, height, root,
                                                      groups if west_responses else None, **options)
    count = sum(r["finished"] for r in results)
    return dict(schema="rr2.stopped-bridge-course/1", host="LEGION", **LIMITS, **extra,
                modelSha256=pins.MODEL, playerSha256=player.REPORT, meshSha256=pins.MESH,
                seamSha256=seam.INDEX, watchSha256=watch.INDEX, meshIndexSha256=MESH_INDEX,
                fromWest=from_west, strips=strips, stages=len(legs), distanceXZ=distance,
                results=results, completeCases=count, stoppedCases=len(results)-count,
                liveStopXYZ=TIP, contactResponseVerified=False, anchorExtentsVerified=False,
                scope="Offline steering on a continuous upper floor. A cone bounds possible geometric "
                      "contacts only. Unknown anchor sizes, live deck response and control remain unverified.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--from-west", action="store_true",
                        help="prepend the stopped approach and run separate full-drift controls")
    parser.add_argument("--motion-367", type=Path, help="test the pinned Watch 367 motion envelope")
    parser.add_argument("--motion-368", type=Path, help="test the pinned Watch 368 motion envelope")
    parser.add_argument("--motion-root", type=Path,
                        help="test all seven butterfly placements from RiftWorld's bridge-assets-01 directory. "
                             "Omit individual motion paths.")
    parser.add_argument("--detour", action="store_true",
                        help="test two bends around the tracks and, with --from-west, skirt the steep seam. "
                             "Requires --motion-root or both --motion-367 and --motion-368.")
    parser.add_argument("--west-bypass", action="store_true",
                        help="take 36 approach legs west of boulder 106 instead of 32. "
                             "Requires --from-west and --detour.")
    parser.add_argument("--tangent-gap-y", type=float,
                        help="simulate .25-radius floor tangency plus a vertical gap (zero for contact)")
    parser.add_argument("--resolve-deck", action="store_true",
                        help="apply unilateral deck support in simulation before observation errors, starting "
                             "from zero-gap .25 tangency. Requires --detour and --motion-root.")
    parser.add_argument("--finite-deck", action="store_true",
                        help="use finite triangle supports within the --resolve-deck model. "
                             "Implies --resolve-deck, retaining both capsule checks.")
    parser.add_argument("--stress-banks", action="store_true",
                        help="also simulate the deck margin on the terrain at both ends. Implies --finite-deck.")
    parser.add_argument("--held-drift", action="store_true",
                        help="stress the simulated support with four extra binary32 Y steps after contact, "
                             "covering the archived West shortfall. Implies --stress-banks.")
    parser.add_argument("--bridge-reserve", action="store_true",
                        help="test shorter forward presses near simulated bridge checkpoints. "
                             "Requires --resolve-deck or --finite-deck. No change to physical controls.")
    parser.add_argument("--turn-preview", action="store_true",
                        help="preview a turn using three aligned approach guides and the original West "
                             "long-turn observations. Simulation only. Requires --west-bypass.")
    parser.add_argument("--west-responses", action="store_true",
                        help="cycle the 68 archived West responses with three pose-error profiles. With "
                             "--west-bypass also check independent reentry after each approach W.")
    parser.add_argument("--held-out-responses", action="store_true",
                        help="separately replace W and short A responses with nine pulses from three "
                             "earlier legs. Keep the original long A and both D groups.")
    parser.add_argument("--compare-player-height", action="store_true",
                        help="compare the measured .25 slope correction on terrain only, retaining original "
                             "stops. Requires --from-west and --detour.")
    try:
        args = parser.parse_args(argv)
        report = review(**vars(args))
        if report.get("status") == "blocked":
            status = 2
        else:
            # Resolve every requested result before publishing a single JSON record.
            west_stop = args.west_responses and report["westResponses"]["stoppedCases"]
            challenge_stop = args.held_out_responses and report["heldOutResponses"]["stoppedCases"]
            stopped = (report["stoppedCases"] or report["stressStoppedCases"]) if args.from_west else (
                not report["results"][0]["finished"])
            status = int(bool(west_stop or challenge_stop or stopped))
        print(json.dumps(report, allow_nan=False))
        return status
    except (ValueError, TypeError, IndexError, KeyError, OSError, ArithmeticError) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc), **LIMITS)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
