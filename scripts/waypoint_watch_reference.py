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
from scripts.waypoint_local_course import LATERAL, PADDING

INDEX = "8725330F5A72885451B45109A8C3070EA998E635574BDD56A669BBB9E7AB13C7"
FLOOR = "D0400826405C399C7A76579A1DB07B01E9710986767853EA1413421EE6A2485D"
LIMITS = (7168, 3046, 7224, 3054)
DIRECT = {"watch-empty-7318": 184, "watch-cylinder": 98}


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


class WatchReference:
    """A separate interval using the original seam objects and two extra groups."""

    def __init__(self, root):
        self.root = Path(root)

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
        direct = seam._direct(seam._rows(self.root), corners, envelope)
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
