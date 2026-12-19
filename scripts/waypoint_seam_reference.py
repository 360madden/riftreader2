"""Offline review of the narrow 1182 LEGION seam, with STOP preserved.

Restore or verify the ignored package using python -B
artifacts/patch-recovery/patch-20261219-01/long-corridor/build-seam-01.py.
The package is a pinned projection of retained assets, never a caller-defined
map. Terrain continuity and obstacle separation are separate requirements.
"""
from collections import Counter
import hashlib
import math
from pathlib import Path

from scripts import waypoint_local_corridor as corridor
from scripts import waypoint_west_reference as west
from scripts.compare_physical_player_context_pair import load
from scripts.waypoint_local_course import LATERAL, PADDING

INDEX = "AFB3D20CD1C0F385E1117D317674059388A7310E5A70CB06E3843BA602D8FF29"
FLOOR = "26FCE232DFEEAE9AB9CD007E0355D0C84B5E79033B13346E74D6CABB4C08E351"
ARCHIVE = Path("C:/work/RiftWorld/artifacts")
LIMITS = (7160, 3046, 7176, 3082)
# Only the independently reconstructed western extension uses these bounds.
WIDE_LIMITS = (7152, 3046, 7176, 3082)
WIDE_FLOOR = "F30DAB34B1D7B4F80873E629DD10D2B1CA695FB0686C00AA6DD3D883380F1DD3"
DIRECT = {**west.DIRECT, "watch-mesh": 498, "east-mesh": 126, "east-cylinder": 24,
          "east-no-7318": 8, "east-empty-7318": 38}


def _require(ok, reason):
    if not ok:
        raise ValueError("seam-reference-" + reason)


def _verify(path, expected):
    _require(path.is_file() and not path.is_symlink()
             and 0 < path.stat().st_size <= 80*1024*1024, "source-unavailable")
    with path.open("rb") as stream:
        _require(hashlib.file_digest(stream, "sha256").hexdigest().upper() == expected,
                 "source-hash")


def _rows(root):
    # Verify the fixed package before using any paths. The 568 source pins
    # include the manifest, database, extracted east HKX, Watch mesh exports,
    # extraction reports, census, CDR and original adjacent terrain NIFs.
    doc, _ = load(root/"seam-01/index.json", INDEX)
    _require(doc["schema"] == "rr2.static-seam/1" and doc["host"] == "LEGION"
             and doc["STOP"] is True and all(doc[k] is False for k in
             ("inputSent", "executionEligible", "navigationQualified", "worldCollisionVerified"))
             and doc["terrain"] == FLOOR and doc["floor"] == west.FLOOR
             and doc["west"] == west.PROJECTION and tuple(doc["limits"]) == LIMITS
             and len(doc["sources"]) == 568, "identity")
    for name, expected in doc["sources"].items():
        _verify(ARCHIVE/name, expected)
    _verify(root/"livecheck-position-01/terrain-6912-3072.obj", west.FLOOR)
    _verify(root/"seam-01/terrain.obj", FLOOR)
    rows = west.WestReference(root)._rows + doc["rows"]
    _require(Counter(row[0] for row in rows) == DIRECT, "coverage")
    return rows


def _envelope(corners, *, wide_seam=False):
    _require(type(wide_seam) is bool, "invalid-wide-option")
    _require(len(corners) == 4 and all(len(p) == 2 and all(type(t) in (int, float)
             and math.isfinite(t) for t in p) for p in corners), "invalid-corners")
    x, z = zip(*corners)
    pad = .56 + corridor.GUARD
    left, near, right, far = WIDE_LIMITS if wide_seam else LIMITS
    _require(left+pad < min(x) < max(x) < right-pad
             and near+pad < min(z) < max(z) < far-pad, "outside-padded-interval")
    return min(x), min(z), max(x), max(z)


def _gap(box, margin, envelope, corners):
    # The distance between XZ AABBs is a lower bound. Tighten it at a
    # diagonal turn using projections onto both corridor axes. Each positive
    # projected gap independently separates the complete convex footprints.
    (a, _, b), (d, _, e) = box
    l, n, r, f = envelope
    distance = math.hypot(max(a-r, l-d, 0), max(b-f, n-e, 0))
    if distance < 5:
        x, z = corners[0]
        for x1, z1 in corners[1:3]:
            u, v = x1-x, z1-z
            norm = math.hypot(u, v)
            _require(norm > 0, "degenerate-envelope")
            p = [u*(i-x)+v*(j-z) for i, j in corners]
            q = [u*(i-x)+v*(j-z) for i in (a, d) for j in (b, e)]
            distance = max(distance, (min(p)-max(q))/norm, (min(q)-max(p))/norm)
    return distance - .50 - corridor.RADIAL - margin - corridor.GUARD


def _direct(rows, corners, envelope):
    bounds = {}
    for kind, key, box, margin in rows:
        gap = _gap(box, margin, envelope, corners)
        if kind not in bounds or gap < bounds[kind]["gap"]:
            bounds[kind] = dict(id=key, margin=margin, gap=gap,
                                count=DIRECT[kind], referenceSha256=INDEX)
    _require(set(bounds) == set(DIRECT), "incomplete-bounds")
    return bounds


class SeamReference:
    """Use only the exact pinned LEGION sources and existing reference pair."""

    def __init__(self, root, *, wide_seam=False):
        _require(type(wide_seam) is bool, "invalid-wide-option")
        self.root = Path(root)
        self.wide_seam = wide_seam

    def obstacles(self, references, corners):
        envelope = _envelope(corners, wide_seam=self.wide_seam)
        if self.wide_seam:
            _verify(self.root/"seam-wide-01/terrain.obj", WIDE_FLOOR)
        host, floor, evidence, bounds = corridor._obstacles(references, corners)
        _require(host == "LEGION" and floor == west.FLOOR and set(bounds) == corridor.CATEGORIES
                 and [e["sha256"] for e in evidence] == [pin for _, pin in west.REFS], "reference-set")
        direct = _direct(_rows(self.root), corners, envelope)
        for name in set(direct) & set(bounds):
            direct[name]["transferredGap"] = bounds[name]["gap"]
        bounds.update(direct)
        return host, WIDE_FLOOR if self.wide_seam else FLOOR, evidence, bounds


def review(root, origin, bearing, distance):
    """One fixed-width offline guide only. No live measurements are implied."""
    root = Path(root)
    refs = [(root/"livecheck-archive-02"/name, pin) for name, pin in west.REFS]
    return corridor.review(root/"seam-01/terrain.obj", refs, origin, bearing, distance,
                           lateral=LATERAL, padding=PADDING, seam_root=root)
