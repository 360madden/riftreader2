"""Offline continuous clearance for an upright capsule against supplied OBJ faces.

The polyline is piecewise linear, Y-up, with XYZ at the feet. Use the same
0.50 radius, 1.80 total height and 0.30 strict separation as the western
approach checks. A result says nothing about omitted shapes, floor support,
solid containment, frame registration, or where a real controller will move.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

if __package__:
    from . import waypoint_navigation_candidate as candidate
else:
    import waypoint_navigation_candidate as candidate


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def _cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k - z*j, z*i - x*k, x*j - y*i


def _edges(poly):
    return [_sub(b, a) for a, b in zip(poly, poly[1:] + poly[:1])]


def _axes(spine, face):
    # Face normals and edge-edge axes cover interior closest features.
    # For rounded clearance also try vertex-vertex and vertex-edge axes.
    # Missing/zero axes can only leave a pair unresolved.
    left, right = _edges(spine), _edges(face)
    yield _cross(left[0], left[1])
    yield _cross(right[0], right[1])
    for edge in left[:2]:
        for other in right:
            yield _cross(edge, other)
    for a in spine:
        for b in face:
            yield _sub(a, b)
    for vertices, target, edges in ((spine, face, right), (face, spine, left)):
        for vertex in vertices:
            for base, edge in zip(target, edges):
                yield _cross(_cross(edge, _sub(vertex, base)), edge)


def _gap(a, b):
    return max(0, min(a) - max(b), min(b) - max(a))


def _box(vertices):
    x, y, z = zip(*vertices)
    return min(x), max(x), min(y), max(y), min(z), max(z)


def _bound(spine, face, scale, gap, radial=0, *, refine_at=0):
    # Every positive projection gap divided by axis length is a lower
    # bound on Euclidean separation everywhere on the two convex hulls.
    # Retain the squared ratio as integers, even at exact guard contact.
    best, denom = gap*gap, 1
    if gap > 2*scale:  # Distant faces need no tighter bound.
        return best, denom
    proposed = spine
    # With an XZ disk, the closest vertex-to-edge direction can move.
    # Shift the spine toward the face only to propose additional axes.
    # Every proof still projects the original spine and the entire disk.
    for _ in range(5 if radial and refine_at else 1):
        best, denom, direction = _project_axes(spine, face, proposed, radial, best, denom)
        if not direction or best > refine_at**2*denom:
            break
        x, _, z = direction
        length = math.isqrt(x*x + z*z)
        if not length:
            break
        shift = (x*radial//length, 0, z*radial//length)
        proposed = [_sub(p, shift) for p in spine]
    return best, denom


def _project_axes(spine, face, proposed, radial, best, denom):
    direction = None
    for axis in _axes(proposed, face):
        norm = _dot(axis, axis)
        if norm:
            left, right = [_dot(axis, p) for p in spine], [_dot(axis, p) for p in face]
            gap = _gap(left, right)
            if radial:
                # Support of an XZ disk on this (unnormalized) axis is
                # h * hypot(nx, nz). Round the product UP in projection
                # units so even oblique faces and exact tangencies fail safe.
                squared = radial**2 * (axis[0]**2 + axis[2]**2)
                if squared:
                    gap = max(0, gap - (math.isqrt(squared - 1) + 1))
            if gap*gap*denom > best*norm:
                best, denom = gap*gap, norm
                direction = axis if min(left) > max(right) else tuple(-v for v in axis)
    return best, denom, direction


def sweep(points, triangles, *, horizontal_error=0, height_error=0, tracking_error=0, refine_disk=False):
    """Check all segment/face pairs. Segment and OBJ face indices are zero-based.

    Error bounds apply everywhere along the path and may vary independently.
    Sweep a horizontal disk for radial XZ uncertainty (not per-axis error).
    Extend the vertical spine in both directions for height uncertainty.
    Enlarge the radius for additional tracking error in any direction.
    refine_disk tries additional separation axes at or near shell contact.
    """
    return _sweep(points, triangles, horizontal_error, height_error, tracking_error, player_1182=False,
                  refine_disk=refine_disk)


def player_support_sweep(points, triangles, *, horizontal_error, height_error, tracking_error, refine_disk=False):
    """Compare a supplied support surface with the observed 1182 capsule.

    This is a separate foot-contact diagnostic. The original planner capsule,
    obstacle margins and navigation eligibility are unchanged.
    """
    return _sweep(points, triangles, horizontal_error, height_error, tracking_error, player_1182=True,
                  refine_disk=refine_disk)


def _sweep(points, triangles, horizontal_error, height_error, tracking_error, *, player_1182, refine_disk):
    if type(refine_disk) is not bool:
        raise ValueError("expected a boolean disk refinement option")
    for error in (horizontal_error, height_error, tracking_error):
        if type(error) not in (int, float) or not 0 <= error <= 1e7:
            raise ValueError("expected nonnegative bounded error")
    if len(points) < 2 or not triangles or (len(points)-1)*len(triangles) > 100_000:
        raise ValueError("expected 1..100000 segment/triangle pairs")
    if any(len(face) != 3 for face in triangles):
        raise ValueError("only triangles are supported")
    vertices = list(points) + [v for face in triangles for v in face]
    # At |coordinate| <= 1e7 a binary64 ULP is at most 2^-29. Even
    # allowing a full ULP per axis on both shapes, their relative error
    # is below 1e-8. Include that guard for decimal input rounded outward.
    scale = math.lcm(100_000_000, height_error.as_integer_ratio()[1],
                     horizontal_error.as_integer_ratio()[1], tracking_error.as_integer_ratio()[1])
    if player_1182:
        # The upper center is the exact observed binary32 value.
        scale = math.lcm(scale, 1.9500000476837158.as_integer_ratio()[1])
    for v in vertices:
        if len(v) != 3 or any(type(x) not in (int, float) or abs(x) > 1e7
                              or not math.isfinite(x) for x in v):
            raise ValueError("expected bounded finite XYZ")
        for x in v:
            scale = math.lcm(scale, x.as_integer_ratio()[1])

    def integer_point(v):
        return tuple(n*(scale//d) for n, d in (x.as_integer_ratio() for x in v))

    dy, drift, radial = integer_point((height_error, tracking_error, horizontal_error))
    radius = scale//4 if player_1182 else scale//2
    upper_center = integer_point((0, 1.9500000476837158, 0))[1] if player_1182 else 13*scale//10

    def end_caps(v):
        x, y, z = integer_point(v)
        return (x, y + radius - dy, z), (x, y + upper_center + dy, z)

    mesh = [[integer_point(v) for v in face] for face in triangles]
    caps = [end_caps(v) for v in points]
    contact = radius + scale//100_000_000 + drift
    # Also refine tiny positive gaps. This only changes which axes are
    # proposed. The strict contact and navigation tests below are unchanged.
    refine_at = contact + scale//10_000_000 if refine_disk else 0
    threshold = contact + 3*scale//10
    # Axis intervals are invariant across segments for a fixed mesh. Preserve
    # the largest axis gap even for distant pairs so bounds are reproducible.
    boxes = [_box(face) for face in mesh]
    weakest = first = None
    unresolved = 0
    affected = set()
    for i, ((low, high), (next_low, next_high)) in enumerate(zip(caps, caps[1:])):
        # The entire moving spine fills this parallelogram. It may collapse
        # to a segment when standing still or moving straight up/down.
        spine = [low, high, next_high, next_low]
        x0, x1, y0, y1, z0, z1 = _box(spine)
        for j, (left, right, bottom, top, near, far) in enumerate(boxes):
            horizontal = max(x0-right, left-x1, z0-far, near-z1) - radial
            gap = max(0, horizontal, y0-top, bottom-y1)
            n, d = _bound(spine, mesh[j], scale, gap, radial, refine_at=refine_at)
            if weakest is None or n*weakest[1] < weakest[0]*d:
                weakest = n, d, i, j
            if n <= threshold**2*d:
                unresolved += 1
                affected.add(j)
                if first is None:
                    first = {"segment": i, "face": j}
    n, d, i, j = weakest
    return dict(segments=len(points)-1, triangles=len(mesh), unresolvedPairs=unresolved,
                firstUnresolved=first, weakestBound={"segment": i, "face": j},
                unresolvedFaceIndices=sorted(affected),
                positiveSeparationProved=n > contact**2*d,
                approximateLowerBound=math.sqrt(n / (d*scale**2)) - radius/scale - 1e-8 - tracking_error,
                horizontalError=horizontal_error, heightError=height_error, trackingError=tracking_error,
                radius=radius/scale, totalHeight=(upper_center+radius)/scale, strictMargin=0.30, roundingGuard=1e-8,
                suppliedSurfaceMarginProved=unresolved == 0, navigationQualified=False,
                executionEligible=False, inputSent=False, STOP=True)


def read_mesh(path, expected_hash, *, max_bytes=8*1024*1024):
    """Read only explicit, already-triangulated source OBJ exports."""
    if type(max_bytes) is not int or not 0 < max_bytes <= 8*1024*1024:
        raise ValueError("invalid mesh size limit")
    with Path(path).open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("oversized mesh")
    digest = hashlib.sha256(data).hexdigest().upper()
    if digest != expected_hash.upper():
        raise ValueError("mesh SHA256 mismatch")
    vertices, faces = [], []
    for line in data.decode("utf-8-sig").splitlines():
        fields = line.partition("#")[0].split()
        if not fields:
            continue
        if len(fields) == 4 and fields[0] == "v":
            vertices.append(tuple(map(float, fields[1:])))
        elif len(fields) == 4 and fields[0] == "f":
            indices = list(map(int, fields[1:]))
            if not all(1 <= n <= len(vertices) for n in indices):
                raise ValueError("invalid face index")
            faces.append([vertices[n-1] for n in indices])
        else:
            raise ValueError("expected only XYZ vertices and triangular OBJ faces")
    return faces, digest


def verify(path, obj, mesh_sha256, *, horizontal_error=0, height_error=0, tracking_error=0):
    """Accept complete candidates, explicitly simulated tracks or bare XYZ arrays."""
    doc, path_hash = candidate._read_document(path, candidate.MAX_CANDIDATE_BYTES)
    if isinstance(doc, list):
        points, kind = doc, "polyline"
    elif isinstance(doc, dict) and doc.get("schema") == "riftworld.candidate-path/1":
        candidate.inspect_candidate(doc)
        if doc["status"] != "complete":
            raise ValueError("expected a complete candidate")
        points, kind = [p["xyz"] for p in doc["points"]], "candidate"
    elif (isinstance(doc, dict) and doc.get("simulationOnly") is True
          and doc.get("inputSent") is False and doc.get("executionEligible") is False):
        points, kind = doc.get("pointsXYZ"), "simulation"
    else:
        raise ValueError("unsupported polyline")
    if not isinstance(points, list) or any(not isinstance(p, list) for p in points):
        raise ValueError("expected a list of XYZ points")
    triangles, mesh_hash = read_mesh(obj, mesh_sha256)
    return dict(sweep(points, triangles, horizontal_error=horizontal_error,
                      height_error=height_error, tracking_error=tracking_error),
                schema="rr2.offline-sweep/1", pathKind=kind,
                pathSha256=path_hash, geometrySha256=mesh_hash,
                scope="Supplied triangle surfaces only. No support, containment or world proof.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("obj", type=Path)
    parser.add_argument("--mesh-sha256", required=True)
    parser.add_argument("--horizontal-error", type=float, default=0, help="radial XZ uncertainty")
    parser.add_argument("--height-error", type=float, default=0, help="symmetric Y uncertainty")
    parser.add_argument("--tracking-error", type=float, default=0, help="additional 3D error radius")
    args = parser.parse_args(argv)
    try:
        report = verify(args.path, args.obj, args.mesh_sha256,
                        horizontal_error=args.horizontal_error,
                        height_error=args.height_error, tracking_error=args.tracking_error)
    except (ValueError, OSError, RecursionError, OverflowError) as error:
        print(f"Invalid sweep input: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["suppliedSurfaceMarginProved"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
