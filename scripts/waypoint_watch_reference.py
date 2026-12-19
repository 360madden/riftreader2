"""Stopped 1182 Watch approach model for the retained LEGION archive.

From the RR2 checkout, run python -B on each retained derivation in
artifacts/patch-recovery/patch-20261219-01/long-corridor/, in order:
build-seam-01.py then build-watch-01.py. They verify or restore the two
pinned packages from local archived inputs. Neither uses a live client.
"""
from collections import Counter
import math
from pathlib import Path

from scripts import waypoint_local_corridor as corridor
from scripts import waypoint_seam_reference as seam
from scripts.compare_physical_player_context_pair import load
from scripts.verify_navigation_sweep import _box
from scripts.waypoint_local_course import LATERAL, PADDING

INDEX = "8725330F5A72885451B45109A8C3070EA998E635574BDD56A669BBB9E7AB13C7"
FLOOR = "D0400826405C399C7A76579A1DB07B01E9710986767853EA1413421EE6A2485D"
LIMITS = (7168, 3046, 7224, 3054)
DIRECT = {"watch-empty-7318": 184, "watch-cylinder": 98}
GATE = (384, 7728, "hkpMoppBvTreeShape")
GATE_BATCH = "watch-full-portable-replay-20261127-r1/six-batch-14"
GATE_REPORT = "C1021F8D300B23FE389ACA8708904EAA60F0FF6EA3B65702ADBB5D0E5B324CC2"
GATE_MESH = "558403D732DD9B58B3D008051E4155F677FAABBEC1337F9E8FA30E0D17E54D0C"


def _require(ok, reason):
    if not ok:
        raise ValueError("watch-reference-" + reason)


def _envelope(corners):
    _require(len(corners) == 4 and all(len(p) == 2 and all(type(v) in (int, float)
             and math.isfinite(v) for v in p) for p in corners), "invalid-corners")
    x, z = zip(*corners)
    left, near, right, far = LIMITS
    pad = .56 + corridor.GUARD
    _require(left+pad < min(x) < max(x) < right-pad
             and near+pad < min(z) < max(z) < far-pad, "outside-padded-interval")
    return min(x), min(z), max(x), max(z)


def _additional(root):
    # All underlying bytes (including raw Watch terrain, body index and
    # placement census) are independently rechecked by seam._rows below.
    doc, _ = load(root/"watch-01/index.json", INDEX)
    _require(doc["schema"] == "rr2.static-watch/1" and doc["host"] == "LEGION"
             and doc["STOP"] is True and all(doc[k] is False for k in
             ("executionEligible", "inputSent", "navigationQualified", "worldCollisionVerified"))
             and tuple(doc["limits"]) == LIMITS and doc["terrain"] == FLOOR
             and doc["seam"] == seam.INDEX and doc["seamFloor"] == seam.FLOOR, "identity")
    seam._verify(root/"watch-01/terrain.obj", FLOOR)
    rows = doc["rows"]
    _require(Counter(r[0] for r in rows) == DIRECT, "coverage")
    return rows


def _bounds(rows, corners, envelope):
    bounds = {}
    for name, key, box, margin in rows:
        gap = seam._gap(box, margin, envelope, corners)
        if name not in bounds or gap < bounds[name]["gap"]:
            bounds[name] = dict(id=key, gap=gap, margin=margin, count=DIRECT[name],
                                referenceSha256=INDEX)
    _require(set(bounds) == set(DIRECT), "incomplete-bounds")
    return bounds


def _bounds_xyz(vertices):
    x, u, y, v, z, w = _box(vertices)
    return [[x, y, z], [u, v, w]]


def _gate_faces(box, margin):
    batch = seam.ARCHIVE/GATE_BATCH
    report, _ = load(batch/"report.json", GATE_REPORT)
    entry, = [r for r in report["results"] if r["placement"]["ordinal"] == GATE[0]]
    body = entry["bodies"][1]
    _require((body["bodyOffset"], body["shapeClass"]) == GATE[1:]
             and body["obj"] == "p0384-body01.obj" and body["objSha256"] == GATE_MESH
             and body["marginInflated"] is False and body["faceIndices"] == "original triangle order"
             and body["serializedMargin"] <= margin == .050001, "gate-identity")
    faces, _ = corridor.read_mesh(batch/"p0384-body01.obj", GATE_MESH)
    _require(len(faces) == body["triangleCount"] == 652
             and _bounds_xyz(p for tri in faces for p in tri) == box == body["boundsXYZ"], "gate-bounds")
    return faces


def _mesh_bounds(rows, corners, envelope):
    """Refine one long box into all its triangle boxes, without dropping any other body."""
    bodies = [(key, box, m) for name, key, box, m in rows if name == "watch-mesh"]
    gates = [(box, m) for key, box, m in bodies if tuple(key) == GATE]
    _require(len(bodies) == seam.DIRECT["watch-mesh"] and len(gates) == 1, "gate-inventory")
    box, margin = gates[0]
    faces = _gate_faces(box, margin)
    # A positive XZ gap separates the whole padded lane at every height.
    gap, face = min((seam._gap(_bounds_xyz(tri), margin, envelope, corners), i)
                    for i, tri in enumerate(faces))
    best, key, m = min(((gap if tuple(key) == GATE else seam._gap(b, m, envelope, corners), key, m)
                        for key, b, m in bodies), key=lambda r: r[0])
    return dict(id=key, gap=best, margin=m, count=len(bodies), referenceSha256=seam.INDEX,
                facetCheck=dict(id=list(GATE), meshSha256=GATE_MESH, reportSha256=GATE_REPORT,
                                margin=margin, broadGap=seam._gap(box, margin, envelope, corners),
                                faceCount=len(faces), faceIndex=face, faceGap=gap))


class WatchReference:
    """A separate interval using the original seam objects and two extra groups."""

    def __init__(self, root, *, facets=False):
        self.root = Path(root)
        self.facets = facets

    def obstacles(self, references, corners):
        envelope = _envelope(corners)
        host, floor, evidence, bounds = corridor._obstacles(references, corners)
        _require(host == "LEGION" and floor == seam.west.FLOOR and set(bounds) == corridor.CATEGORIES
                 and [r["sha256"] for r in evidence] == [pin for _, pin in seam.west.REFS], "reference-set")
        extra = _additional(self.root)
        # The retained anchor and cylinder projections must reproduce both
        # historical witnesses, including margin, position and transform.
        for name, pin in seam.west.REFS:
            ref, _ = load(self.root/"livecheck-archive-02"/name, pin)
            old = corridor._corners(ref["origin"], ref["bearing"], ref["rangeAlong"], ref["lateral"])
            x, z = zip(*old)
            historical = _bounds(extra, old, (min(x), min(z), max(x), max(z)))
            for kind, row in historical.items():
                original = ref["obstacleXZ"][kind]
                _require(original["id"] == row["id"] and original["margin"] == row["margin"]
                         and abs(original["gap"]-row["gap"]) < 1e-8, "reference-alignment")
        rows = seam._rows(self.root)
        direct = seam._direct(rows, corners, envelope)
        if self.facets:
            direct["watch-mesh"] = _mesh_bounds(rows, corners, envelope)
        direct.update(_bounds(extra, corners, envelope))
        for name in set(direct) & set(bounds):
            direct[name]["transferredGap"] = bounds[name]["gap"]
        bounds.update(direct)
        return host, FLOOR, evidence, bounds


def review(root, origin, bearing, distance):
    root = Path(root)
    refs = [(root/"livecheck-archive-02"/name, pin) for name, pin in seam.west.REFS]
    return corridor.review(root/"watch-01/terrain.obj", refs, origin, bearing, distance,
                           lateral=LATERAL, padding=PADDING, watch_root=root)
