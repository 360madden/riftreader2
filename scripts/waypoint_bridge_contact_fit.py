"""Compare archived LEGION Watch contacts and bridge root observations offline.

RiftWorld HAVOK-COLLISION-2026-11-15.md documents a *different* capture's
r=.25, top center=1.95000004768. Test its lower endpoint against LEGION
placement 223 refreshes. No bridge manifold, measured height, current-build
shape, or movement authorization follows from agreement.
"""
import argparse
import base64
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_bridge_contact_cone as cone, waypoint_bridge_fence as pins
from scripts import waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import _cross, _dot, _sub, read_mesh
from scripts.waypoint_bridge_transition import SHELL, OBSTACLE_SHELL, XZ, Y
from scripts.waypoint_navigation_candidate import MAX_CANDIDATE_BYTES, _read_document
from scripts.waypoint_surface_profile import profile
from scripts.waypoint_terrain_clearance import support_roles, sweep_track

# Capture, supplied replay, before/after reports. Each report pins its own
# independent player acquisition. Never follow paths embedded in the reports.
GUARDS = {
    "pillar-": (
        "8C5203A53CB46AF28128CD4FC25F5DA1EDD4D90299EE23EA64CD9EB87251D4AD",
        "4FD80EA204EF6E5BBE58512DE789C49ABEC2E3B3B7F68C36B4BE9D07E85D8CAE",
        "947B83D6DAEB47856976C6C7612FE5983DB5DF94BFEBF9440DCE4E98B412A4C4",
        "67691BF0C0A69DA69916F12136387E5A659B645F4E1FDFE98C3943E256BBAEF3"),
    "": (
        "FE62DD6F1CA996926FFBA1963C0DE15869447225A84C95912DD8BC9EB9D05941",
        "2679A208F63E2A38336EBFBBE9688FBB8D306852BB87808CDF5C739B58826CC9",
        "7B1BEF55A35100547A621FC6CBC11D559C8FA666A45719C5F5F2C83C1C119F84",
        "98E181FAEA14BEBD3B5CCEE937587276C879CEA1EBA0F8B7CADAA70F3ACDEB40"),
}
TEMPLE = "255D8E6C4762B57D0F03281632894FA8B3648A4AB3190ED7FE487369D52F7222"
BUILD = "DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01"
PID, START, UNIT = 43544, 639309941054346253, 239816685251645959
MARGIN = .05000000074505806
SHAPES = (
    (8, 223, 0, TEMPLE, "DB4AD18CE83940E568516292001460CAFECE4166645885EFBF67F2FBC28A533A"),
    (14, 384, 2, pins.MESH, "C1021F8D300B23FE389ACA8708904EAA60F0FF6EA3B65702ADBB5D0E5B324CC2"),
)


def _read(path, expected):
    data, digest = _read_document(path, MAX_CANDIDATE_BYTES)
    if digest != expected:
        raise ValueError(f"archive hash mismatch: {path.name}")
    return data


def _slots(refresh, name):
    raw = base64.b64decode(refresh[name+"RawBase64"], validate=True)
    count = refresh[name+"Count"]
    if (type(count) is not int or not 0 < count <= 64 or len(raw) != 64*count
            or hashlib.sha256(raw).hexdigest().upper() != refresh[name+"Sha256"]):
        raise ValueError("invalid contact array")
    # Compare defined bytes exactly, excluding alignment padding after keys.
    return [raw[i:i+44]+raw[i+48:i+60] for i in range(0, len(raw), 64)]


def fit(root, point, normal, distance, face):
    """Check P on margin-inflated face and C = P + (r+d)n independently."""
    a, b, c = face
    axis = _cross(_sub(b, a), _sub(c, a))
    size = math.hypot(*axis)
    if not size or not .99 < math.hypot(*normal) < 1.01 or not math.isfinite(distance):
        raise ValueError("invalid face or normal")
    for u, v in ((a, b), (b, c), (c, a)):
        if not _dot(axis, _cross(_sub(v, u), _sub(point, u))) > 0:
            raise ValueError("projection outside face interior")
    unit = tuple(x/math.copysign(size, _dot(axis, normal)) for x in axis)
    offset = _dot(_sub(point, a), unit)
    angle = math.degrees(math.atan2(math.hypot(*_cross(unit, normal)), _dot(unit, normal)))
    delta = _sub(_sub(root, point), [distance*x for x in normal])
    direction = _sub(normal, (0, 1, 0))

    def error(r):
        return math.dist(delta, [r*x for x in direction])

    # A nearly level floor provides no stable independent radius estimate.
    estimate = _dot(delta, direction)/_dot(direction, direction) if math.hypot(*direction) > .1 else None
    return dict(pointXYZ=point, normalXYZ=normal, storedDistanceOrCastFraction=distance,
                surfaceOffset=offset, minusSerializedMargin=offset-MARGIN, normalErrorDegrees=angle,
                inferredRadius=estimate, centerResidual025=error(.25), centerResidual050=error(.50))


def _guard(folder, tag, mesh):
    stem = f"p0-legion-watch-{tag}guarded-step-20261122-live-r1-"
    hashes = GUARDS[tag]
    capture = _read(folder/(stem+"capture.json"), hashes[0])
    replay = _read(folder/(stem+"replay.json"), hashes[1])
    refresh = capture["observations"][-1]
    step = replay["stepBeforeWatch"]
    if (capture["host"] != "LEGION" or refresh["stage"] != "refresh"
            or not step["sameEnclosingUpdateConsistent"] or not step["suppliedSuccessfulWorldStepReturnConsistent"]
            or any((doc["processId"], doc["processStartUtcTicks"], doc["watchReportSha256"].upper())
                   != (PID, str(START), hashes[2]) for doc in (capture, replay))):
        raise ValueError("guard identity or step mismatch")
    manifold, primary = _slots(refresh, "manifold"), _slots(refresh, "primary")
    matches = [[j for j, row in enumerate(primary) if row == raw] for raw in manifold]
    if not all(matches) or matches != [r["primarySlots"] for r in replay["manifoldToPrimaryDefinedMatches"]]:
        raise ValueError("primary slot mismatch")
    roots, times = [], []
    for stage, digest in zip(("before", "after"), hashes[2:]):
        directory = folder/(stem+"watch-"+stage)
        watch = _read(directory/"report.json", digest)
        owner = _read(directory/"owned-player"/"report.json", watch["freshOwnerReportSha256"])
        pos, ident = owner["positionCandidate"], owner["target"]
        if (owner["computerName"] != "LEGION" or owner["playerUnitKey"] != UNIT
                or (ident["processId"], ident["processStartUtcTicks"], ident["executableSha256"]) != (PID, START, BUILD)
                or not pos["sameEntityAsHavokProxy"] or owner["world"] != step["world"]
                or watch["source"]["placementKey"] != "world_7168_2816.cdr|223"
                or not watch["bodyPoseAndCompleteMoppCodeToCurrentWorldMemberQualified"]
                or watch.get("storedManifoldPointsSha256", watch["storedPointSha256"]) != refresh["manifoldSha256"]):
            raise ValueError("owner or manifold mismatch")
        roots.extend([pos["first"]["xyz"], pos["last"]["xyz"]])
        times.extend([pos["startedAtUtc"], pos["completedAtUtc"]])
    times.insert(2, refresh["retainedUtc"])
    ticks = list(map(recorded.tick, times))
    if any(root != roots[0] for root in roots) or ticks != sorted(set(ticks)):
        raise ValueError("unstable or unbracketed cached position")
    contacts = []
    for i, raw in enumerate(manifold):
        data = struct.unpack("<8fQIQI", raw)
        key = data[-1]
        if key != replay["manifoldToPrimaryDefinedMatches"][i]["keyB"]:
            raise ValueError("manifold face mismatch")
        contacts.append(dict(face=key, primarySlots=matches[i],
                             **fit(roots[0], data[:3], data[4:7], data[7], mesh[key])))
    return dict(cachedXYZ=roots[0], bracketAndRefreshUtc=times, contacts=contacts, sourceHashes=hashes,
                sameStepContactQualified=False, passiveFreshnessQualified=False)


def residual(point, deck, radius):
    # tangent() subtracts the planner's .50 center offset. Replace only that
    # offset in this diagnostic; choose the upper feature without observed Y.
    height, key, kind = max((t[0]+.5-radius, key, t[1]) for key, face in deck.items()
                            if (t := cone.tangent(point, face, radius+MARGIN)))
    return point[1]-height, key, kind


def _summary(rows):
    gaps = [r[0] for r in rows]
    gap, face, _, leg, index = min(rows)
    return dict(count=len(rows), minimum=gap, minimumAt=[leg, index, face], median=median(gaps),
                maximum=max(gaps), nonpositive=sum(g <= 0 for g in gaps),
                features=Counter(r[2] for r in rows))


def _height_check(paths, obstacles):
    # Enclose both upright shapes with r=.50 and total height >=2.200000048.
    # Recenter the existing symmetric spine bound by .20 and extend both
    # ends by .200001, preserving the low cap and covering the taller one.
    bounds = []
    for name, points in paths.items():
        check = sweep_track([[x, y+.20, z] for x, y, z in points], obstacles, horizontal_error=XZ,
                            height_error=Y+.200001, tracking_error=OBSTACLE_SHELL)
        bounds.append((check["approximateLowerBound"], name, check))
    low, name, worst = min(bounds)
    return dict(tracks=len(paths), minObstacleBound=low, track=name, weakest=worst["weakestBound"],
                representedMarginProved=all(row["suppliedSurfaceMarginProved"] for _, _, row in bounds))


def review(root, world, *, include_simulated=False):
    archive = world/"watch-full-portable-replay-20261127-r1"
    for batch, ordinal, index, mesh_hash, digest in SHAPES:
        report = _read(archive/f"six-batch-{batch:02d}"/"report.json", digest)
        matches = [r for r in report["results"] if r["placement"]["ordinal"] == ordinal]
        if len(matches) != 1:
            raise ValueError("ambiguous archived placement")
        shape = matches[0]["bodies"][index]
        if (shape["objSha256"] != mesh_hash or shape["faceIndices"] != "original triangle order"
                or shape["serializedMargin"] != MARGIN or shape["marginInflated"] is not False):
            raise ValueError("mesh or serialized margin mismatch")
    temple, _ = read_mesh(archive/"six-batch-08/p0223-body00.obj", TEMPLE)
    contacts = [_guard(world, tag, temple) for tag in GUARDS]
    folder = root/"livecheck-connect-02"
    model = folder/"west-plaza-model.json"
    mesh = root/"livecheck-archive-02/p0384-body02.obj"
    history = recorded.review(root/"bridge-replay-01/summary.json", model, mesh, root.parents[1],
                              summary_sha256=cone.HISTORY, model_sha256=pins.MODEL, mesh_sha256=pins.MESH, shell=SHELL)
    guide = _read(model, pins.MODEL)
    body, _ = read_mesh(mesh, pins.MESH)
    floors = [[tuple(v) for v in face] for face in guide["supports"]]
    path = guide["proposedXYZ"]
    surface = profile(path, floors, offset=.06, slope_adjusted=True)
    repeated, ids = support_roles(floors, body, surface, points=path)
    if repeated != ids or len(ids) != history["sharedFaces"] or len(ids) != 76:
        raise ValueError("support role mismatch")
    deck = {i: body[i] for i in ids}
    obstacles = [f for i, f in enumerate(body) if i not in deck]+guide["distinct"]
    paths, legs, rows, planner, plateaus = {}, {}, [], [], {}
    counts = Counter()
    for name, leg in history["results"].items():
        samples = leg["samples"]
        if not samples:
            continue
        ident = leg["identity"]
        if (ident["machine"], ident["unitKey"], ident["gameBuildSha256"]) != ("LEGION", str(UNIT), BUILD):
            raise ValueError("different player or executable")
        same = (ident["processId"], ident["processStartUtcTicks"]) == (PID, str(START))
        counts["sameProcess" if same else "differentProcess"] += len(samples)
        points, leg_rows = [], []
        for i, sample in enumerate(samples):
            if i and sample["index"] != samples[i-1]["index"]+1:
                raise ValueError("noncontiguous deck samples")
            xyz = sample["xyz"]
            row = (*residual(xyz, deck, .25), name, sample["index"])
            planner.append((*residual(xyz, deck, .50), name, sample["index"]))
            if points and xyz == points[-1]:
                plateaus[tuple(xyz)] = row
            points.append(xyz)
            leg_rows.append(row)
        paths[name] = points
        rows.extend(leg_rows)
        legs[name] = dict(cohort=leg["cohort"], sameProcess=same, identity=ident, **_summary(leg_rows))
    envelope = dict(radius=.50, minHeight=2.200000048, horizontal=XZ, vertical=Y, obstacleShell=OBSTACLE_SHELL,
                    strictMargin=.30, guard=1e-8, obstacleFaces=len(obstacles), historical=_height_check(paths, obstacles))
    if include_simulated:
        sim = _read(folder/"west-plaza-replay.json", pins.REPLAY)
        envelope.update(replayHash=pins.REPLAY,
                        simulated=_height_check({k: v["continuousXYZ"] for k, v in sim["results"].items()}, obstacles))
    return dict(schema="rr2.bridge-contact-fit/1", **pins.FLAGS, contactResponseVerified=False,
                modelHash=pins.MODEL, summaryHash=cone.HISTORY, bridgeHash=pins.MESH, templeHash=TEMPLE,
                placement223=contacts, serializedMargin=MARGIN, trialRadius=.25,
                trialHeight=2.20000004768, measuredHeight=False, processCounts=counts,
                bridgeObservedMinusTrialTangentY=_summary(rows), repeatedXYZ=_summary(list(plateaus.values())),
                bridgeObservedMinusPlannerTangentY=_summary(planner),
                trialNonpositiveIfLoweredByY=sum(r[0] <= Y for r in rows),
                legs=legs, tallerObstacleEnvelope=envelope,
                scope="1179 contacts and roots only. Placement 223 cached XYZ brackets refresh. Stored scalar as distance is a "
                      "hypothesis. Bridge samples are root positions, not contacts. Positive vertical residuals "
                      "at recorded XZ do not certify chords, the deck shell or its error budget. Lowering "
                      "observations by Y is extra stress, not a measured error. Repeated XYZ "
                      "does not prove rest. Height assumed from a different capture. Obstacles cover only "
                      "supplied non-support triangles. No connection across legs or change to any gate.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="RR2 artifacts/patch-recovery/patch-20261219-01")
    parser.add_argument("world", type=Path, help="local RiftWorld artifacts directory")
    parser.add_argument("--include-simulated", action="store_true", help="also sweep 56 modeled obstacle tracks")
    try:
        print(json.dumps(review(**vars(parser.parse_args(argv))), allow_nan=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, AttributeError, ArithmeticError, KeyError, IndexError) as exc:
        print(f"Invalid contact evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
