"""Finite floor tangency as an offline root-height predictor, never a movement gate.

Compare against archived 1179 root observations. No vertical residual is an
independent instrument error. The historical stress budget stays unchanged.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import waypoint_bridge_contact_cone as cone, waypoint_bridge_fence as pins
from scripts import waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import _cross, _sub, read_mesh
from scripts.waypoint_bridge_contact_fit import MARGIN, _read
from scripts.waypoint_bridge_transition import XZ, Y
from scripts.waypoint_buried_faces import _read_mesh
from scripts.waypoint_surface_profile import _point, _prepare_floor, _span

ALIGNMENT = "A06E62E63C966F580E9DA71DA8137A27CDA20D59DE18E4813561ACE65604A291"


class FloorContact:
    """Prepare *selected floor triangles only*. Supply obstacles separately.

    Return (minimumRootY, face index, feature) for tangency from above.
    Maximize qY + sqrt((r+margin)^2 - |qXZ-XZ|^2) - r over finite triangles.
    This is a floating-point diagnostic for one upright lower hemisphere.
    It does not prove strict separation, response, grade or swept coverage.
    """
    def __init__(self, deck):
        keys = list(deck) if isinstance(deck, dict) else list(range(len(deck)))
        if not keys or len(keys) > 100_000 or any(type(i) is not int or i < 0 for i in keys):
            raise ValueError("invalid floor or face IDs")
        faces = [tuple(tuple(p) for p in deck[i]) for i in keys]
        self._faces = []
        for left, right, near, far, i, exact in _prepare_floor(faces, 0):
            a, b, c = exact
            if not _cross(_sub(b, a), _sub(c, a))[1]:
                raise ValueError("vertical or degenerate floor triangle")
            self._faces.append((left, right, near, far, keys[i], exact, faces[i]))

    def __call__(self, x, z, *, radius, margin=MARGIN):
        if (type(radius) not in (int, float) or not 0 < radius <= 1
                or type(margin) not in (int, float) or not 0 <= margin <= 1):
            raise ValueError("invalid radius or contact margin")
        point = (x, 0, z)
        exact = _point(point)
        reach = radius+margin
        supported, best = False, None
        for left, right, near, far, key, face, triangle in self._faces:
            if x < left-reach or x > right+reach or z < near-reach or z > far+reach:
                continue
            if not supported and left <= x <= right and near <= z <= far:
                supported = _span(exact, exact, face, key) is not None
            value = cone.tangent(point, triangle, reach)
            if value is not None:
                # tangent() reports a foot relative to the planner's .50 cap.
                row = value[0]+.50-radius, key, value[1]
                if best is None or row > best:
                    best = row
        if not supported or best is None:
            raise ValueError("unsupported XZ position")
        return best


def _floor(world, sources):
    # Reproduce the retained comparison's input subset. Its upward-normal
    # filter is historical sampling policy, not a walkability classifier.
    scene = (world/"watch-west-two-tile-terrain-20261127-r1/scenes"/
             "07c69beb23c580b8f50a1cfd760695c26b81dd23f1b2046164721b4e31443f40/scene.obj")
    raw, _ = _read_mesh(scene, sources["terrain"]["sha256"], terrain_only=True)
    meshes = {"terrain": [[tuple(map(float, p)) for p in f] for f in raw]}
    for entry in sources["checkedMembers"]:
        spec = entry["mesh"]
        mesh, _ = read_mesh(world/"watch-full-portable-replay-20261127-r1"/spec["path"], spec["sha256"])
        meshes[f"{entry['ordinal']}/{entry['bodyOffset']}"] = mesh
    selected, labels = [], []
    for source, faces in meshes.items():
        for key, (a, b, c) in enumerate(faces):
            if min(a[1], b[1], c[1]) > 878 or max(a[1], b[1], c[1]) < 870:
                continue
            axis = _cross(_sub(b, a), _sub(c, a))
            if axis[1] >= .65*math.hypot(*axis) > 0:
                selected.append((a, b, c))
                labels.append((source, key))
    return FloorContact(selected), labels


def _stats(rows):
    errors = [r[0] for r in rows]
    gap, label, key, feature = min(rows)
    return dict(count=len(errors), minimum=gap, maximum=max(errors), minimumAt=label,
                minimumFace=key, minimumFeature=feature,
                rms=math.sqrt(math.fsum(x*x for x in errors)/len(errors)),
                nonpositive=sum(x <= 0 for x in errors), features=Counter(r[3] for r in rows),
                nonpositiveByContactSurface=Counter(r[2][0] for r in rows if r[0] <= 0))


def review(root, world):
    alignment = _read(root/"connect-alignment-01/alignment.json", ALIGNMENT)
    history = _read(root/"bridge-replay-01/summary.json", cone.HISTORY)
    paths = {leg["leg"]: recorded._leg(root.parents[1], leg, False)[0] for leg in history["legs"]}
    predictor, labels = _floor(world, alignment["sources"])
    cases = {"finiteOffset050": (.50, 0., .060), "tangent025": (.25, MARGIN, 0.),
             "tangent050": (.50, MARGIN, 0.)}
    rows = {case: [] for case in ["priorSecant", *cases]}
    seen = set()
    for sample in alignment["held"]:
        label = sample["label"]
        leg, i = label.split("#")
        x, y, z = point = paths[leg][int(i)]
        if sample["xyz"] != point or (x, z) in seen:
            raise ValueError("held position mismatch or duplicate")
        seen.add((x, z))
        key = sample["source"], sample["face"]
        prior = y-sample["floorY"]-.060-.50*(1/sample["normal"][1]-1)
        if abs(prior-sample["signedPrior060"]) > 1e-9:
            raise ValueError("historical secant mismatch")
        rows["priorSecant"].append((prior, label, key, "plane"))
        for case, (radius, margin, offset) in cases.items():
            height, index, feature = predictor(x, z, radius=radius, margin=margin)
            rows[case].append((y-height-offset, label, labels[index], feature))
    worst = max(range(len(seen)), key=lambda i: abs(rows["priorSecant"][i][0]))
    return dict(schema="rr2.finite-contact-calibration/1", **pins.FLAGS, contactResponseVerified=False,
                alignmentHash=ALIGNMENT, summaryHash=cone.HISTORY, heldXZ=len(seen), legs=len(paths),
                comparisonFaces=len(labels), horizontalStress=XZ, verticalStress=Y, trialMargin=MARGIN,
                observedMinusPredictedY={name: _stats(samples) for name, samples in rows.items()},
                worstPriorSample={name: samples[worst] for name, samples in rows.items()},
                scope="Historical 1179 roots only. The prior plane and finite offset cases both use .060 "
                      "vertical offset and radius .50. Tangency cases use a trial radial margin on every "
                      "surface. No support identity, instrument accuracy, current build or clearance proof.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="RR2 artifacts/patch-recovery/patch-20261219-01")
    parser.add_argument("world", type=Path, help="local RiftWorld artifacts directory")
    try:
        print(json.dumps(review(**vars(parser.parse_args(argv))), indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, AttributeError, ArithmeticError, KeyError, IndexError) as exc:
        print(f"Invalid contact evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
