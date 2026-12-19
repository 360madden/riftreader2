"""Offline geometry check of a pinned LEGION 1182 stationary sample.

python -B -m scripts.waypoint_player_support_1182 PATCH_DIR
    [--sample-dir DIR --sample-sha256 HASH [--seam | --west-bypass]]

The optional pin covers DIR/report.json. The two mesh projections share a
source. No fresh, simultaneous, source-joined or bridge contact is asserted.
A completed diagnostic (including a prediction mismatch) always leaves STOP.
"""
import argparse
import base64
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct

from scripts import waypoint_seam_reference as seam_reference, waypoint_west_reference as west
from scripts.compare_physical_player_context_pair import _unique_pairs, load
from scripts.physical_rift import _utc_tick_order_key as tick
from scripts.summarize_native_vitals_burst import BUILD_1182
from scripts.verify_navigation_sweep import _cross, _dot, _sub, read_mesh
from scripts.waypoint_bridge_contact_calibration import FloorContact
from scripts.waypoint_surface_profile import _foot_height, _point, _span

REPORT = "E624742D693AEBE632FEA71E7F5A0E90D55F292DF7F33A50293B4B2C4932D74D"
OWNER = Path("bridge-variant/player-1182-02")
DIAGNOSTIC = Path("offline-terrain-west-01/terrain-diagnostic.nav-input.obj")
DIAGNOSTIC_SHA = "6BAE27B1B8EFE5CAF88DB96AA8BE0776CEC76FDA415B83FCF1BE7575E7751352"
FLAGS = dict(STOP=True, inputSent=False, executionEligible=False, navigationQualified=False,
             currentFrameContactQualified=False, physicalBlockingQualified=False,
             manifoldFreshnessVerified=False, storedScalarMeaningVerified=False,
             rootCandidatesTypeOrWorldQualified=False, specificNativeBodyQualified=False,
             passiveFreshnessQualified=False, sourceFrameQualified=False,
             sourceObjectJoined=False, worldCollisionVerified=False, sampledSimultaneously=False)


def _require(ok, reason):
    if not ok:
        raise ValueError("player-support-" + reason)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest().upper()


def _loop(doc, invocation):
    """The reader starts its monotonic timer immediately after the UTC start."""
    summary = json.loads(invocation["stdout"], object_pairs_hook=_unique_pairs)
    elapsed = summary["readElapsedMilliseconds"]
    start, end, done = map(tick, (doc["startedAtUtc"], summary["readCompletedAtUtc"], doc["completedAtUtc"]))
    utc_ms = (end[0]-start[0]).total_seconds()*1000+(end[1]-start[1])/10000
    _require(summary["status"] == "complete" and summary["chunkCount"] == summary["successfulChunkCount"] == 7
             and summary["requestSha256"] == doc["source"]["requestSha256"]
             and all(summary[k] == doc[k] for k in ("startedAtUtc", "completedAtUtc"))
             and start < end <= done and type(elapsed) in (float, int) and 0 < elapsed <= 100
             and abs(utc_ms-elapsed) <= 2, "joint-read-window")
    return {k: summary[k] for k in ("requestSha256", "startedAtUtc", "readCompletedAtUtc",
                                    "completedAtUtc", "readElapsedMilliseconds")}


def _verify_joint(samples, *, proxy, component, phantom, shape, cached, points):
    """Compare both seven-range samples and both outer brackets, ignoring unrelated mutable fields."""
    sizes = {points: 64, proxy: 152, component+0xE0: 8, phantom+0x20: 8,
             shape: 80, phantom+0xF0: 64, cached: 272}

    def fields(chunks):
        _require(len(sizes) == 7 and {k: len(v) for k, v in chunks.items()} == sizes, "joint-ranges")
        data = dict(chunks)
        header, position = data[proxy], data[cached]
        data[proxy] = header[:8]+header[0x40:0x48]+header[0x88:0x98]
        data[cached] = position[:8]+position[0x10:0x18]+position[0x48:0x54]
        return data

    reference = fields(samples[0])
    _require(all(fields(sample) == reference for sample in samples[1:]), "changed-joint-support")


def _capture(directory, report, *, joint=False):
    """Only called after hashing the entire owner report against its pin."""
    files, hashes = {}, {}
    _require(len(report["retainedAcquisitionFiles"]) == 76, "incomplete")
    for row in report["retainedAcquisitionFiles"]:
        name = row["path"]
        _require(Path(name).name == name and ":" not in name and name.endswith(".json")
                 and name not in files and isinstance(row["sha256"], str), "file-name")
        files[name], hashes[name] = load(directory/name, row["sha256"])
        _require((directory/name).stat().st_size == row["byteLength"], "file-size")
    identity = dict(report["identity"])
    _require(identity.pop("processStartUtcTicksDecimal") == str(identity["processStartUtcTicks"])
             and identity["executableSha256"] == BUILD_1182, "epoch")
    stamps, loops = [], []

    def snapshot(name):
        doc = files[name+".snapshot.json"]
        request = files[name+".request.json"]
        _require(doc["identity"] == identity and doc["status"] == "complete"
                 and doc["source"]["requestSha256"] == hashes[name+".request.json"]
                 and all(identity[k] == request["target"][k] for k in
                         ("processId", "processStartUtcTicks", "executableSha256"))
                 and files[name+".invocation.json"]["exitCode"] == 0, "snapshot")
        stamps.extend([doc["startedAtUtc"], doc["completedAtUtc"]])
        if joint and name.startswith("stored-manifold-points-"):
            loops.append(_loop(doc, files[name+".invocation.json"]))
        chunks = {}
        for row in doc["chunks"]:
            raw = base64.b64decode(row["bytesBase64"], validate=True)
            address = int(row["address"], 16)
            _require(row["status"] == "success" and row["bytesRead"] == len(raw)
                     == row["requestedByteLength"] and row["bytesSha256"] == _sha(raw)
                     and address not in chunks, "chunk")
            chunks[address] = raw
        _require(all(row["addressKind"] == "absolute-session-address" for row in request["ranges"])
                 and len(chunks) == len(request["ranges"])
                 and {int(row["address"], 16): row["byteLength"] for row in request["ranges"]}
                 == {address: len(raw) for address, raw in chunks.items()}, "request")
        return chunks

    pose = report["nativePhantomPoseCandidate"]
    position = report["positionCandidate"]
    capsule = report["playerCapsuleCandidate"]
    manifold = report["storedManifoldRootCandidates"]
    point, = manifold["storedRootPoints"]
    phantom, proxy, component = (int(report[k], 16) for k in ("phantom", "proxy", "component"))
    shape_link = snapshot("phantom-headers")[phantom][0x20:0x28]
    shape, = struct.unpack("<Q", shape_link)
    center = capsule["lowerCenterWorldXYZ"]
    root = pose["first"]["xyz"]
    _require(report["computerName"] == "LEGION" and report["status"] == "complete"
             and report["STOP"] is capsule["STOP"] is manifold["STOP"] is True
             and report["ownershipFieldsRecheckedUnchanged"] is True
             and report["worldPhantomMembershipRecheck"]["selectedPhantomAddress"] == report["phantom"]
             and capsule["positionAndTransformStableAcrossReads"] is True
             and all(doc[key] is False for doc in (report, capsule, manifold)
                     for key in FLAGS.keys() & doc.keys() if key != "STOP")
             and manifold["phantomAddress"] == pose["phantom"] == report["phantom"]
             and point["rootCollidableA"] == phantom + 0x20
             and point["rootCollidableB"] != point["rootCollidableA"]
             and pose["first"] == pose["last"]
             and position["first"]["xyz"] == position["last"]["xyz"] == root, "owner")

    stages = ("player-phantom-transform", "position-component",
              "stored-manifold-header", "stored-manifold-points")
    initial = {stage: snapshot(stage+"-before") for stage in stages}
    final = {stage: snapshot(stage+"-after") for stage in (stages[3], stages[2], stages[0], stages[1])}
    owner = snapshot("ownership-recheck")
    _require(owner[phantom+0x20] == shape_link
             and all(tick(i) <= tick(j) for i, j in zip(stamps, stamps[1:])), "bracket")
    for group in (initial, final):
        transform = group[stages[0]][phantom+0xF0]
        body = group[stages[0]][shape]
        cached = group[stages[1]][int(position["positionComponent"], 16)]
        header = group[stages[2]][proxy]
        points = group[stages[3]][int(manifold["storedManifoldPointer"], 16)]
        _require(group[stages[2]][component+0xE0] == struct.pack("<Q", proxy)
                 and struct.unpack_from("<Q", header, 0x40)[0] == phantom
                 and struct.unpack_from("<QI", header, 0x88)
                 == (int(manifold["storedManifoldPointer"], 16), 1)
                 and _sha(points) == manifold["pointsSha256"]
                 and list(struct.unpack_from("<3f", points)) == point["pointXYZ"]
                 and list(struct.unpack_from("<4f", points, 16)) ==
                 point["normalXYZ"]+[point["storedDistanceOrCastFraction"]]
                 and struct.unpack_from("<QI4xQI", points, 32) == (
                     point["rootCollidableA"], point["shapeKeyA"], point["rootCollidableB"],
                     point["shapeKeyB"]), "stored-point")
        radius = struct.unpack_from("<f", body, 32)[0]
        lower, upper = sorted((list(struct.unpack_from("<3f", body, i)) for i in (48, 64)),
                              key=lambda xyz: xyz[1])
        _require(_sha(body) == capsule["shapeSha256"]
                 and struct.unpack_from("<Q", body)[0] == identity["moduleBaseAddress"] + 0x2792828
                 and radius == capsule["radius"] and lower == capsule["lowerCenterLocalXYZ"]
                 == [0, radius, 0] and upper == capsule["upperCenterLocalXYZ"]
                 and upper[1]+radius == capsule["height"]
                 and list(struct.unpack_from("<3f", cached, 72)) == root
                 == list(struct.unpack_from("<3f", transform, 48))
                 and struct.unpack_from("<3f", transform, 16) == (0, 1, 0)
                 and center == [x+y for x, y in zip(root, lower)], "shape-or-pose")
    _require(initial[stages[0]] == final[stages[0]], "changed-pose")
    extra = {}
    if joint:
        candidate = report["jointSupportCandidate"]
        elapsed = [item["readElapsedMilliseconds"] for item in loops]
        _require(candidate["STOP"] is True and candidate["sampledSimultaneously"] is False
                 and candidate["navigationQualified"] is False and candidate["currentFrameContactQualified"] is False
                 and type(candidate["rangesPerSnapshot"]) is int and candidate["rangesPerSnapshot"] == 7
                 and candidate["readLoopMilliseconds"] == elapsed
                 and all(type(v) in (float, int) for v in candidate["readLoopMilliseconds"])
                 and type(candidate["maxReadLoopMilliseconds"]) in (float, int)
                 and candidate["maxReadLoopMilliseconds"] == max(elapsed), "joint-summary")
        # The retained owner recheck includes a 24-byte bucket node with a
        # key/entity pair, plus the independently read local player key.
        key = report["playerUnitKey"]
        _require(type(key) is int and 0 < key < 2**64, "player-key")
        pair = struct.pack("<QQ", key, int(report["localPlayerEntity"], 16))
        _require(pair[:8] in owner.values() and any(data[8:] == pair for data in owner.values())
                 and manifold["localPlayerEntity"] == report["localPlayerEntity"]
                 and manifold["ownedHavokWorld"] == report["world"], "joint-player")
        _require(report["schema"] == "riftworld.local-player-havok-ownership/1"
                 and all(report["target"][k] == v for k, v in report["identity"].items() if k in
                         ("processId", "processStartUtcTicks", "processStartUtcTicksDecimal", "executableSha256"))
                 and manifold["target"] == {k: v for k, v in identity.items() if k != "executablePath"}
                 and manifold["proxyAddress"] == report["proxy"] and manifold["componentAddress"] == report["component"]
                 and manifold["storedManifoldCount"] == 1 and report["directEntityEquality"] is True
                 and all(d["playerEntity"] == report["localPlayerEntity"] and d["ownedHavokWorld"] == report["world"]
                         and d["sameEntityAsHavokProxy"] is True for d in (position, pose)), "joint-owner")
        for side, stamp in (("before", stamps[0]), ("after", stamps[-1])):
            attestation = files[f"identity-{side}.json"]
            target = dict(attestation["target"])
            target["moduleBaseAddress"] = int(target["moduleBaseAddress"], 16)
            at = tick(attestation["capturedAtUtc"])
            _require(target == identity and (at <= tick(stamp) if side == "before" else at >= tick(stamp)),
                     "joint-identity")
        pointer = int(manifold["storedManifoldPointer"], 16)
        samples = []
        for group in (initial, final):
            inside = group[stages[3]]
            outer = {**group[stages[0]], **group[stages[1]], **group[stages[2]],
                     phantom+0x20: shape_link, pointer: inside[pointer]}
            samples.extend((outer, inside))
        _verify_joint(samples, proxy=proxy, component=component, phantom=phantom, shape=shape,
                      cached=int(position["positionComponent"], 16), points=pointer)
        extra["jointRead"] = dict(rangesPerSnapshot=7, maxReadLoopMilliseconds=max(elapsed), windows=loops,
                                  sampledSimultaneously=False)
    # Drop the initial phantom list and closing ownership check from the pose window.
    return root, point, capsule, [stamps[2], stamps[-3]], extra


def _support(mesh, point):
    xyz = _point(point)
    hits = []
    for i, face in enumerate(mesh):
        if not all(min(p[k] for p in face) <= point[k] <= max(p[k] for p in face) for k in (0, 2)):
            continue
        row = _span(xyz, xyz, list(map(_point, face)), i)
        if row:
            hits.append((i, face, row[2], row[-1]))
    _require(len(hits) == 1, "unsupported-or-ambiguous-face")
    return hits[0]


def _seam_projection(patch, seam_mesh, *, west_bypass=False):
    """Restore the six-decimal export to source singles before exact face comparisons."""
    source, _ = read_mesh(patch/DIAGNOSTIC, DIAGNOSTIC_SHA)
    projected = [[struct.unpack("<3f", struct.pack("<3f", *p)) for p in face] for face in source]
    shared = [tuple(face) for face in seam_mesh if max(p[2] for p in face) <= 3072]
    counts = Counter(map(tuple, projected))
    expected = 392 if west_bypass else 280
    _require(len(shared) == len(set(shared)) == expected and all(counts[f] == 1 for f in shared),
             "seam-overlap")
    return projected, len(shared)


def _bypass_anchor(patch, root):
    """Identify a wide-only station. The shared West and Watch ends are excluded."""
    from scripts import waypoint_watch_checkpoint as checkpoint
    from scripts.movement_controller import Position, planar_distance

    position = Position(*root)
    rows = checkpoint.checkpoints(patch, west_bypass=True)
    row = checkpoint.locate(rows, position)
    # A station is the previous guide's goal. Keep the ordinary arrival
    # window, letting the diagnostic report any disagreement with the lift.
    _require(row["mode"] == "seam" and row["index"] > 1 and abs(position.y-row["origin"][1]) <= .50,
             "west-bypass-anchor")
    return dict(seamGoal=row["index"]-1, goalXYZ=row["origin"], geometrySha256=checkpoint.BYPASS_GEOMETRY,
                distanceXZ=planar_distance(position, Position(*row["origin"])))


def _measure(root, point, radius, reference_mesh, seam_mesh, *, diagnostic=False):
    """Compare one upright foot and one stored point. Round only the final XYZ."""
    p, n = point["pointXYZ"], point["normalXYZ"]
    distance = point["storedDistanceOrCastFraction"]
    _require(all(type(x) in (int, float) and math.isfinite(x)
                 for x in (*root, *p, *n, radius, distance))
             and 0 < radius < 10 and len(p) == len(n) == len(root) == 3
             and abs(math.hypot(*n)-1) <= .001 and n[1] > 0, "invalid-support")
    reference_id, face, floor, gradient2 = _support(reference_mesh, root)
    seam_id, other, _, _ = _support(seam_mesh, root)
    _require(other == face == _support(reference_mesh, p)[1] == _support(seam_mesh, p)[1], "different-faces")
    a, b, c = face
    axis = _cross(_sub(b, a), _sub(c, a))
    unit = [v/math.copysign(math.hypot(*axis), axis[1]) for v in axis]
    offset = _dot(unit, _sub(p, a))
    angle = math.degrees(math.atan2(math.hypot(*_cross(unit, n)), _dot(unit, n)))
    center = [root[0], root[1]+radius, root[2]]
    predicted = [x-(radius+distance)*v for x, v in zip(center, n)]
    rounded = list(struct.unpack("<3f", struct.pack("<3f", *predicted)))
    tangent, active, feature = FloorContact(seam_mesh)(root[0], root[2], radius=radius, margin=.05)
    if diagnostic:
        _require(active == seam_id and feature == "face", "seam-tangent")
        measured = _foot_height(floor, .06, gradient2, False)+radius*(math.sqrt(1+gradient2)-1)
        fields = dict(diagnosticFaceIndex=reference_id, gradeDegrees=math.degrees(math.acos(unit[1])),
                      rootMinusMeasuredRadiusY=root[1]-measured)
    else:
        fields = dict(westFaceIndex=reference_id)
    return dict(rootXYZ=root, **fields, seamFaceIndex=seam_id, triangleXYZ=face,
                rootFloorY=float(floor), rootAboveFloorY=root[1]-float(floor),
                rootMinusPlannerY=root[1]-_foot_height(floor, .06, gradient2, True),
                trialShell=.05, tangentSeamFaceIndex=active, tangentFeature=feature,
                rootAboveTrialTangentY=root[1]-tangent,
                terrainNormalXYZ=unit, storedNormalXYZ=n, normalErrorDegrees=angle,
                storedPointSignedPlaneOffset=offset, offsetMinusTrialShell=offset-.05,
                storedDistanceOrCastFraction=distance, storedShapeKeyB=point["shapeKeyB"],
                storedPointXYZ=p, predictedPointXYZ=predicted, residual=math.dist(predicted, p),
                predictedPointFloat32XYZ=rounded, float32MinusStoredXYZ=_sub(rounded, p),
                float32MatchesStoredPoint=rounded == p)


def review(patch, *, sample_dir=None, sample_sha256=None, seam=False, west_bypass=False):
    patch = Path(patch)
    _require((sample_dir is None) == (sample_sha256 is None), "sample-pair")
    joint = sample_dir is not None
    _require(type(seam) is bool and (not seam or joint), "seam-requires-joint")
    _require(type(west_bypass) is bool and (not west_bypass or joint), "west-bypass-requires-joint")
    _require(not (seam and west_bypass), "mixed-seam-variants")
    directory = Path(sample_dir) if joint else patch/OWNER
    report, digest = load(directory/"report.json", sample_sha256 if joint else REPORT)
    _require(not joint or isinstance(report.get("jointSupportCandidate"), dict), "missing-joint-support")
    root, point, capsule, times, extra = _capture(directory, report, joint=joint)
    if west_bypass:
        from scripts.waypoint_wide_seam import FLOOR
        extra.update(westBypass=True, bypassCheckpoint=_bypass_anchor(patch, root))
        floor, pin = FLOOR, seam_reference.WIDE_FLOOR
    else:
        floor, pin = "seam-01/terrain.obj", seam_reference.FLOOR
    seam_mesh, _ = read_mesh(patch/floor, pin)
    if seam or west_bypass:
        reference, shared = _seam_projection(patch, seam_mesh, west_bypass=west_bypass)
        source = dict(diagnosticSha256=DIAGNOSTIC_SHA, sameSourceTerrain=True, sharedFaceCount=shared)
        label = "The diagnostic export and wide Seam" if west_bypass else "The diagnostic export and Seam"
    else:
        reference, _ = read_mesh(patch/"livecheck-position-01/terrain-6912-3072.obj", west.FLOOR)
        source = dict(westSha256=west.FLOOR)
        label = "West and Seam"
    return dict(schema="rr2.player-support-1182/1", reportSha256=digest,
                executableSha256=BUILD_1182, readerSha256=report["reader"]["sha256"],
                retainedFileCount=len(report["retainedAcquisitionFiles"]), sampleWindowUtc=times,
                pointsSha256=report["storedManifoldRootCandidates"]["pointsSha256"],
                **source, seamSha256=pin,
                capsule={k: capsule[k] for k in ("shapeSha256", "radius", "height",
                         "lowerCenterLocalXYZ", "upperCenterLocalXYZ", "lowerCenterWorldXYZ")},
                comparison=_measure(root, point, capsule["radius"], reference, seam_mesh,
                                    diagnostic=seam or west_bypass),
                scope="One stationary stored point. The scalar is tested as distance. "
                      f"{label} share terrain data. No freshness, bridge or travel inference.",
                **extra, **FLAGS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("--sample-dir", type=Path, help="Directory containing the joint report and all retained reads")
    parser.add_argument("--sample-sha256", help="Exact SHA256 of that report.json")
    parser.add_argument("--seam", action="store_true", help="Joint only, use the pinned diagnostic and Seam overlap")
    parser.add_argument("--west-bypass", action="store_true",
                        help="Joint only, match a wide seam station in the diagnostic overlap. Omit --seam.")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(review(**vars(args)), allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError, IndexError, struct.error):
        print(json.dumps(dict(status="unqualified", **FLAGS)))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
