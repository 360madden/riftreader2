"""Recheck archived West mesh and anchor bounds for stopped local guides.

python -m scripts.waypoint_west_reference PATCH_DIR --origin X Y Z \
    --bearing 100 --distance 22 --guides 9 --direct-west

Without --direct-west the original transferred bounds apply. This command
does not read a client, write a route, or grant movement authority.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath

from scripts import waypoint_local_corridor as corridor
from scripts.compare_physical_player_context_pair import load
from scripts.waypoint_local_course import LATERAL, LIMITS, PADDING

REFS = (
    ("local-square.json", "D4A6BB1F04B22ED54202C1501C03DDC736B297F4D90348F0CA9C2B84FC26F54F"),
    ("local-out.json", "9E3E1E320AD69467296D78248C7B2FA0464720FE4C038B6AAD821B3585530068"),
)
FLOOR = "9A65B39F40C886AF3DEEF73C63AA68504D43F88FC8275777C0D2AE731E6D19DD"
PROJECTION = "FED9FD0F645B7E8A66A2D6C66BAD47CC8FBD0788DF52CB5073C4E3EFCBCE5E1D"
DIRECT = {"west-mesh": 415, "west-empty-7318": 67, "west-no-7318": 2}
TILES = (("world_6912_2816", "livecheck-west-old-02/world_6912_2816.cdr"),
         ("world_6912_3072", "livecheck-archive-01/adjacent-6912-3072.bin"))


def _require(condition, label):
    if not condition:
        raise ValueError("west-reference-" + label)


def _verify(path, pin):
    _require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 8*1024*1024,
             "missing-asset")
    _require(hashlib.sha256(path.read_bytes()).hexdigest().upper() == pin.upper(), "asset-sha")


def _margin(body, placement):
    """Match the archive's unnormalized CDR quaternion and scaled shell."""
    m = body["sourceTransform"]
    x, y, z, w = placement["sourceRotationXYZW"]
    s = placement["sourceScale"]
    rotation = ((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
                (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
                (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)))
    _require(abs(x*x+y*y+z*z+w*w-1) < 1e-5 and s > 0 and m[12:] == [0, 0, 0, 1]
             and m[3:12:4] == placement["sourcePositionXYZ"]
             and all(abs(m[4*i+j]-s*rotation[i][j]) < 1e-12 for i in range(3) for j in range(3)),
             "placement-transform")
    margin = body["serializedMargin"]
    _require(margin == .05000000074505806, "mesh-margin")
    # Max absolute row sum of M^T M bounds the squared amplification.
    norm = math.sqrt(max(sum(abs(sum(m[4*k+i]*m[4*k+j] for k in range(3)))
                             for i in range(3)) for j in range(3)))
    return math.ceil((max(norm, 1)*margin+1e-8)*1e6)/1e6


def _mesh(archive, tile, body, placement):
    spec = body["mesh"]
    name = f"{tile}/p{placement['ordinal']:04d}-body{body['bodyIndex']:02d}.obj"
    _require(spec["path"] == name and not (archive/name).is_symlink(), "mesh-path")
    faces, _ = corridor.read_mesh(archive/name, spec["sha256"], max_bytes=256*1024)
    xyz = list(zip(*(v for face in faces for v in face)))
    bounds = [[fn(axis) for axis in xyz] for fn in (min, max)]
    _require(len(faces) == spec["triangles"] > 0 and bounds == body["boundsXYZ"], "mesh-extents")
    key = [body["placementKey"], body["bodyOffset"], body["basename"]]
    return "west-mesh", key, bounds, _margin(body, placement)


def _inventory(root, pins):
    archive, old = root/"livecheck-archive-02", root/"livecheck-west-old-02"
    index, index_sha = load(old/"hkx-index.json")
    residual, _ = load(archive/"typed-residual-bounds.json", pins["typed-residual-bounds.json"])
    _require(residual["sourceHkxIndexSha256"] == index_sha and residual["STOP"] is True
             and residual["executionEligible"] is False, "residual-identity")
    fields = ("placementKey", "bodyOffset", "bodyIndex", "shapeClass", "hkxSha256")
    unmatched = {tuple(r[k] for k in fields) for r in residual["rows"]}
    rows, assets, kinds = [], set(), Counter()
    for tile, source in TILES:
        name = tile+".cdr"
        census_dir = old if "2816" in name else archive
        census, sha = load(census_dir/(name+".json"), pins[name+".json"])
        report, _ = load(archive/(name+".bodies.json"), pins[name+".bodies.json"])
        _verify(root/source, census["sourceCdrSha256"])
        _require(census["sourceCdr"] == name == report["sourceCdr"] and residual["sourceCensusSha256"][name] == sha
                 and report["sourceCensusSha256"] == sha and report["sourceHkxIndexSha256"] == index_sha
                 and report["sourceCdrSha256"] == census["sourceCdrSha256"]
                 and report["serializedMarginApplied"] is False and report["dataset7304Field7Applied"] is False
                 and all(d["STOP"] is True and d["worldCollisionVerified"] is False
                         and d["navigationQualified"] is False for d in (census, report)), "source-identity")
        matched = {}
        for ordinal, p in enumerate(census["placements"]):
            _require(p["ordinal"] == ordinal and p["placementKey"] == f"{name}|{ordinal}", "placement-key")
            if p["status"] == "manifest-matched-hkx":
                matched[ordinal] = 0
            else:
                _require(p["status"] in ("empty-7318", "no-7318"), "unknown-placement")
                rows.append(("west-"+p["status"], p["placementKey"]+" "+p["entityName"],
                             [p["sourcePositionXYZ"]]*2, 0))
        for b in report["bodies"]:
            ordinal, asset = b["ordinal"], b["manifestEntryId"]
            p = census["placements"][ordinal]
            _require(ordinal in matched and b["bodyIndex"] == matched[ordinal]
                     and p["placementKey"] == b["placementKey"] and asset == p["manifestEntry"]["idPrefix"]
                     and index[asset]["sha256"].upper() == b["hkxSha256"]
                     and index[asset]["basename"] == p["basename"] == b["basename"], "body-link")
            if asset not in assets:
                _verify(old/"raw"/p["basename"], b["hkxSha256"])
                assets.add(asset)
            matched[ordinal] += 1
            kinds[b["kind"]] += 1
            if b["kind"] == "mesh":
                rows.append(_mesh(archive, tile, b, p))
            elif b["kind"] == "unsupported":
                key = tuple(b[k] for k in fields)
                _require(key in unmatched, "missing-residual")
                unmatched.remove(key)
        _require(all(matched.values()), "missing-body")
    _require(assets == set(index) and not unmatched and kinds == {
        "mesh": 415, "analytic-cylinder": 97, "unsupported": 15}
        and Counter(r[0] for r in rows) == DIRECT, "coverage")
    return rows


def _bounds(rows, corners):
    _require(len(corners) == 4 and all(len(p) == 2 and all(type(n) in (int, float)
             and math.isfinite(n) for n in p) for p in corners), "invalid-corners")
    xs, zs = zip(*corners)
    low, near, high, far = min(xs), min(zs), max(xs), max(zs)
    pad = .56 + corridor.GUARD
    _require(6912+pad < low < high < 7168-pad and 3072+pad < near < far < 3328-pad,
             "outside-padded-tile")
    closest = {}
    for kind, key, ((left, _, front), (right, _, back)), margin in rows:
        gap = (math.hypot(max(left-high, low-right, 0), max(front-far, near-back, 0))
               - .50 - corridor.RADIAL - margin - corridor.GUARD)
        if kind not in closest or gap < closest[kind]["gap"]:
            closest[kind] = dict(id=key, gap=gap, margin=margin)
    return closest


class WestReference:
    """Load one verified static snapshot. Only replace three West categories."""
    @property
    def sha256(self):
        data = json.dumps(self._rows, separators=(",", ":"), allow_nan=False).encode()
        return hashlib.sha256(data).hexdigest().upper()

    def __init__(self, root):
        root = Path(root)
        documents = [load(root/"livecheck-archive-02"/name, sha)[0] for name, sha in REFS]
        _require(documents[0]["pins"] == documents[1]["pins"], "mixed-references")
        pins = {PureWindowsPath(k).name: v for k, v in documents[0]["pins"].items()}
        self._rows = _inventory(root, pins)
        _require(self.sha256 == PROJECTION, "projection-signature")
        # Check the world frame and radius convention against both old receipts.
        for d in documents:
            corners = corridor._corners(d["origin"], d["bearing"], d["rangeAlong"], d["lateral"])
            for kind, found in _bounds(self._rows, corners).items():
                original = d["obstacleXZ"][kind]
                _require(found["id"] == original["id"] and found["margin"] == original["margin"]
                         and abs(found["gap"]-original["gap"]) < 1e-8, "reference-alignment")

    def obstacles(self, references, corners):
        host, floor, evidence, bounds = corridor._obstacles(references, corners)
        _require(self.sha256 == PROJECTION and host == "LEGION" and floor == FLOOR
                 and set(bounds) == corridor.CATEGORIES
                 and [e["sha256"] for e in evidence] == [pin for _, pin in REFS], "reference-set")
        direct = _bounds(self._rows, corners)
        _require(set(direct) == set(DIRECT), "incomplete-direct")
        for name, witness in direct.items():
            bounds[name] = dict(witness, referenceSha256=PROJECTION, count=DIRECT[name],
                                transferredGap=bounds[name]["gap"])
        return host, floor, evidence, bounds


def review(root, origin, bearing, distance, guides, *, direct_west=False):
    """Explicit offline subdivision. Preserve the original transfer verdict."""
    root = Path(root)
    _require(type(direct_west) is bool and type(guides) is int and 1 <= guides <= 16, "invalid-mode")
    step = corridor._number(distance, .05, 30)/guides
    _require(.30 < step <= 2.95, "guide-length")
    refs = [(root/"livecheck-archive-02"/name, pin) for name, pin in REFS]
    west = WestReference(root) if direct_west else None
    floor = root/"livecheck-position-01/terrain-6912-3072.obj"
    mesh, _ = corridor.read_mesh(floor, FLOOR)
    rows = []
    for _ in range(guides):
        r = corridor.review(floor, refs, origin, bearing, step, lateral=LATERAL, padding=PADDING)
        bounds = r["obstacleXZ"] if west is None else west.obstacles(refs, r["envelopeXZ"])[3]
        # Recompute integer separation. The displayed floating lower bound
        # alone is insufficient to infer the original sweep verdict.
        sweep = corridor.sweep_track(r["centerlineXYZ"], [mesh[i] for i in r["terrainFaces"]],
                                     horizontal_error=corridor.RADIAL, height_error=corridor.REFERENCE)
        minimum = min(v["gap"] for v in bounds.values())
        terrain_ok = (r["modeledFloorLowerBound"] > 0 and r["maxDiskHeightChange"] <= corridor.REFERENCE
                      and all(v["diskWithinReference"] is True for v in r["endpoints"])
                      and sweep["positiveSeparationProved"])
        _require(r["modelPassed"] == (terrain_ok and r["minimumObstacleXZ"] > corridor.MARGIN),
                 "corridor-check-mismatch")
        rows.append(dict(origin=origin, goalXYZ=r["goalXYZ"], terrainPassed=terrain_ok,
                         references=r["references"], envelopeXZ=r["envelopeXZ"],
                         originalModelPassed=r["modelPassed"], obstacleXZ=bounds, minimumObstacleXZ=minimum,
                         maxDiskHeightChange=r["maxDiskHeightChange"], floorLower=r["modeledFloorLowerBound"],
                         maxSlopeDegrees=r["centerlineMaxSlopeDegrees"],
                         guidePassed=terrain_ok and minimum > corridor.MARGIN))
        origin = r["goalXYZ"]
    return dict(schema="rr2.west-static-guide-review/1", host="LEGION", meshSha256=FLOOR,
                bearing=bearing, distanceXZ=distance, guideLengthXZ=step, radial=corridor.RADIAL,
                yError=corridor.REFERENCE, marginRequired=corridor.MARGIN,
                lateral=LATERAL, padding=PADDING, directWestSha256=west.sha256 if west else None,
                guides=rows, modelPassed=all(row["guidePassed"] for row in rows),
                minimumObstacleXZ=min(row["minimumObstacleXZ"] for row in rows),
                floorLower=min(row["floorLower"] for row in rows),
                maxDiskHeightChange=max(row["maxDiskHeightChange"] for row in rows),
                scope="Static source envelopes only. Empty and absent components have unknown extents. "
                      "No adjacent tile completeness, live feedback, hostile or engine clearance.", **LIMITS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--origin", nargs=3, type=float, required=True)
    parser.add_argument("--bearing", type=float, required=True)
    parser.add_argument("--distance", type=float, required=True)
    parser.add_argument("--guides", type=int, required=True)
    parser.add_argument("--direct-west", action="store_true")
    try:
        result = review(**vars(parser.parse_args()))
        print(json.dumps(result, allow_nan=False, indent=2))
        raise SystemExit(0 if result["modelPassed"] else 1)
    except (ValueError, OSError, KeyError, AttributeError, IndexError, TypeError, ArithmeticError) as exc:
        parser.error(str(exc))
