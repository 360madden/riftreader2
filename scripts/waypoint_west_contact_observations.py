"""Compare replayed West roots with a trial support shell, offline only.

python -B -m scripts.waypoint_west_contact_observations PATCH_DIR

The measured capsule is stationary. Moving XYZ candidates are cached positions,
not simultaneous contacts. The shell and all existing clearance gates are unchanged.
"""
import argparse
from fractions import Fraction as F
from itertools import product
import json
import math
from pathlib import Path
from statistics import median
import struct

from scripts import replay_guarded_terrain_course as course, waypoint_player_support_1182 as support
from scripts.compare_physical_player_context_pair import load
from scripts.physical_position_terrain import OFFSET, REFERENCE
from scripts.replay_physical_defense import check
from scripts.verify_navigation_sweep import _cross, _dot, _sub, read_mesh
from scripts.waypoint_bridge_contact_calibration import FloorContact
from scripts.waypoint_bridge_contact_fit import MARGIN
from scripts.waypoint_bridge_transition import SHELL
from scripts.waypoint_surface_profile import _point, _prepare_floor, _span

AUDIT = "5D09BAAE96190DDB7F5C96521E26305FA9D63D18BAD75D49125BBA120F746489"
FLAGS = dict(support.FLAGS, movementAuthorized=False, contactResponseVerified=False, liveBridgeObserved=False)


def _xyz(row):
    # Move-key emits shortest round-tripping singles. Restore the original XYZ.
    return struct.unpack("<3f", struct.pack("<3f", *(row[k] for k in "xyz")))


def _bind(target, owner):
    ident = owner["identity"]
    check(target["hostName"] == owner["computerName"] == "LEGION"
          and target["processId"] == ident["processId"]
          and target["processStartUtcTicks"] == str(ident["processStartUtcTicks"])
          and target["executablePath"] == ident["executablePath"]
          and target["executableSha256"].upper() == ident["executableSha256"], "different support owner")


def _trace(pulse, owner):
    check(pulse["machine"] == owner["computerName"] and pulse["keys"] == ["w"]
          and all(pulse[k] == owner["identity"][k] for k in
                  ("processId", "processStartUtcTicks", "executableSha256")), "different pulse owner")
    rows = pulse["xyzTrace"]["samples"]
    check(rows and all(row["unitKey"] == str(owner["playerUnitKey"])
                       and row["phase"] in ("other", "held", "settling") for row in rows),
          "different player or phase")
    return rows


def _points(directory, stages, owner):
    for stage in stages:
        if not stage["traces"]:
            continue
        folder = directory/stage["name"]
        for i, trace in enumerate(stage["traces"], 1+len(stage["turnRequests"])):
            pulse, _ = load(folder/f"measured-{i}.json", trace["measuredSha256"])
            for j, sample in enumerate(_trace(pulse, owner)):
                yield dict(stage=stage["name"], pulse=i, sample=j, phase=sample["phase"],
                           startedAtUtc=sample["startedAtUtc"], xyz=_xyz(sample))
        settled, _ = load(folder/"settled.json", stage["settledSha256"])
        for j, sample in enumerate(settled["samples"]):
            yield dict(stage=stage["name"], pulse=None, sample=j, phase="settled",
                       xyz=_xyz(sample["position"]))


def _rounding_cell(xyz, radius, triangle):
    """Can nearest binary32 rounding alone explain a shortfall on this face?"""
    if tuple(xyz) != struct.unpack("<3f", struct.pack("<3f", *xyz)):
        return None
    # Symmetric half-ULPs enclose the cell even at a power-of-two boundary.
    half = [F(2)**max(-150, math.frexp(v)[1]-25) if v else F(2)**-150 for v in xyz]
    a, b, c = face = tuple(map(_point, triangle))
    normal = _cross(_sub(b, a), _sub(c, a))
    if normal[1] < 0:
        normal = tuple(-v for v in normal)
    norm2 = _dot(normal, normal)
    x, y, z = _point(xyz)
    center = (x, y+F(radius), z)
    # Projection and signed separation are affine. If all eight projections
    # lie on the finite triangle, convexity covers the entire rounding cell.
    for signs in product((-1, 1), repeat=3):
        p = tuple(v+s*h for v, s, h in zip(center, signs, half))
        d = _dot(_sub(p, a), normal)
        if d <= 0:
            return None
        q = tuple(v-n*d/norm2 for v, n in zip(p, normal))
        if _span(q, q, face, 0) is None:
            return None
    gain = sum(abs(n)*h for n, h in zip(normal, half))
    best = _dot(_sub(center, a), normal)+gain
    return dict(maximumImprovementY=math.nextafter(float(gain/normal[1]), math.inf),
                insideGuardedShell=best**2 < norm2*(F(radius)+F(SHELL))**2,
                insideSerializedTrial=best**2 < norm2*(F(radius)+F(MARGIN))**2)


def _secants(mesh, radius, points, groups):
    """Compare root Y errors at recorded XZ, independently of sphere tangency."""
    faces = _prepare_floor(mesh, OFFSET)
    tolerance = 1e-9
    errors, steep = {}, []
    for x, y, z in points:
        p = _point((x, 0, z))
        # Match floor_sampler: highest finite face, steeper on an exact tie.
        base, gradient2 = max((span[2], span[5]) for left, right, near, far, i, face in faces
                              if left <= x <= right and near <= z <= far
                              and (span := _span(p, p, face, i)) is not None)
        secant = math.sqrt(1+gradient2)-1
        errors[x, y, z] = tuple(abs(y-(float(base+F(OFFSET))+r*secant)) for r in (.50, radius))
        if math.degrees(math.atan(math.sqrt(gradient2))) >= 8:
            steep.append((x, y, z))

    def stats(r, values):
        return dict(radius=r, medianAbsoluteY=median(values), maximumAbsoluteY=max(values),
                    rmsY=math.sqrt(math.fsum(v*v for v in values)/len(values)),
                    outsideReference=sum(v > REFERENCE for v in values))

    def compare(keys):
        if not keys:
            return None
        pairs = [errors[key] for key in keys]
        prior, measured = zip(*pairs)
        return dict(distinctXYZ=len(pairs), prior=stats(.50, prior), measured=stats(radius, measured),
                    better=sum(a-b > tolerance for a, b in pairs), worse=sum(b-a > tolerance for a, b in pairs))

    return dict(offset=OFFSET, reference=REFERENCE, tolerance=tolerance, all=compare(errors),
                held=compare(groups.get("held")), settled=compare(groups.get("settled")),
                atLeast8Degrees=compare(steep))


def _summarize(mesh, radius, points):
    floor = FloorContact(mesh)
    groups, unique, observed = {}, {}, []
    for point in points:
        x, y, z = xyz = point["xyz"]
        if xyz not in unique:
            tangent, face, feature = floor(x, z, radius=radius, margin=SHELL)
            a, b, c = mesh[face]
            nx, ny, nz = _cross(_sub(b, a), _sub(c, a))
            unique[xyz] = dict(minusTangentY=y-tangent, face=face, feature=feature,
                               gradeDegrees=math.degrees(math.atan2(math.hypot(nx, nz), abs(ny))))
            if y <= tangent:
                unique[xyz]["roundingCell"] = _rounding_cell(xyz, radius, mesh[face])
        groups.setdefault(point["phase"], {})[xyz] = unique[xyz]["minusTangentY"]
        observed.append(dict(point, **unique[xyz]))
    check(observed, "no observations")
    index = min(range(len(observed)), key=lambda j: observed[j]["minusTangentY"])
    minimum = observed[index]
    nearby = [row for row in observed[max(index-1, 0):index+2] if row is not minimum
              and row["stage"] == minimum["stage"] and row["pulse"] == minimum["pulse"]]
    cells = [row["roundingCell"] for row in unique.values() if row.get("roundingCell")]
    return dict(distinctXYZ=len(unique), nonpositiveXYZ=sum(v["minusTangentY"] <= 0 for v in unique.values()),
                secantComparison=_secants(mesh, radius, unique, groups),
                float32Rounding=dict(finiteFaceXYZ=len(cells), serializedTrialMargin=MARGIN,
                                     insideGuardedShellXYZ=sum(c["insideGuardedShell"] for c in cells),
                                     insideSerializedTrialXYZ=sum(c["insideSerializedTrial"] for c in cells)),
                phases={phase: dict(distinctXYZ=len(values), nonpositiveXYZ=sum(v <= 0 for v in values.values()),
                                    minMinusTangentY=min(values.values()), maxMinusTangentY=max(values.values()))
                        for phase, values in groups.items()},
                maximumShortfallY=max(0., -minimum["minusTangentY"]), lowest=minimum, adjacentSamples=nearby)


def review(patch):
    patch = Path(patch)
    directory = patch/"navigation-live-02"
    audit, pin = load(directory/"audit-fence01.json", AUDIT)
    verified = support.review(patch)
    owner, _ = load(patch/support.OWNER/"report.json", verified["reportSha256"])
    _bind(audit["target"], owner)
    same = tuple(verified["comparison"]["rootXYZ"])
    check(same == _xyz(audit["end"]["position"]), "different final pose")
    current = course.replay(directory, [row["name"] for row in audit["stages"]])
    course._same(current, audit, "changed West replay")
    mesh, digest = read_mesh(patch/"livecheck-position-01/terrain-6912-3072.obj", verified["westSha256"])
    radius = verified["capsule"]["radius"]
    return dict(schema="rr2.west-contact-observations/1", auditSha256=pin, meshSha256=digest,
                supportSha256=verified["reportSha256"], radius=radius, trialShell=SHELL,
                pulses=sum(len(row["traces"]) for row in audit["stages"]),
                **_summarize(mesh, radius, _points(directory, audit["stages"], owner)), **FLAGS,
                scope="West native W trace phases and settled walking-stage poses. XYZ deduplicated "
                      "independently per phase and overall. Rounding checks only nonpositive XYZ on fixed "
                      "faces. Secant errors compare two radii at recorded XZ only, without disk stress. "
                      "The serialized Watch margin is a trial on West. Differences to tangency "
                      "are diagnostic only. No synchronous contacts, deck measurements or travel inference.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(review(args.patch), allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, IndexError, AttributeError,
            RuntimeError, struct.error):
        print(json.dumps(dict(status="unqualified", **FLAGS)))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
