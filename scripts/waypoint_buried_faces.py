"""Offline vertical burial diagnostics for explicitly partitioned, triangulated OBJ.

Face numbers are zero-based in the supplied file. Terrain is the entire suffix
starting at --terrain-start. Results apply to the exact decimal coordinates in
that file alone. No collision, support, route or execution decision follows.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys


def _coordinate(token):
    try:
        value = Decimal(token)
    except InvalidOperation:
        raise ValueError("invalid OBJ coordinate") from None
    if not value.is_finite() or abs(value.as_tuple().exponent) > 64 or value.copy_abs() > 10**7:
        raise ValueError("expected bounded finite OBJ coordinate")
    return Fraction(value)


def _read_mesh(path, expected):
    with Path(path).open("rb") as stream:
        data = stream.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("oversized mesh")
    digest = hashlib.sha256(data).hexdigest().upper()
    if digest != expected.upper():
        raise ValueError("mesh SHA256 mismatch")
    vertices, triangles = [], []
    for line in data.decode("utf-8-sig").splitlines():
        fields = line.partition("#")[0].split()
        if not fields:
            continue
        if len(fields) != 4 or any(len(v) > 64 for v in fields):
            raise ValueError("expected XYZ vertices and triangular OBJ faces")
        if fields[0] == "v":
            vertices.append(tuple(map(_coordinate, fields[1:])))
        elif fields[0] == "f":
            indices = list(map(int, fields[1:]))
            if not all(1 <= n <= len(vertices) for n in indices):
                raise ValueError("invalid face index")
            triangles.append(tuple(vertices[n-1] for n in indices))
        else:
            raise ValueError("unsupported OBJ record")
    return triangles, digest


def _dot(weights, values):
    return sum(w * v for w, v in zip(weights, values))


def _orient(a, b, p):
    return (b[0]-a[0]) * (p[2]-a[2]) - (b[2]-a[2]) * (p[0]-a[0])


def _clip(poly, planes):
    """Intersect a convex polygon with closed affine half-planes in barycentric space."""
    for plane in planes:
        if not poly:
            break
        out = []
        a = poly[-1]
        u = _dot(a, plane)
        for b in poly:
            v = _dot(b, plane)
            if (u < 0 < v) or (v < 0 < u):
                t = u / (u-v)
                out.append(tuple(x + t*(y-x) for x, y in zip(a, b)))
            if v >= 0:
                out.append(b)
            a, u = b, v
        poly = out
    return poly


def _area(poly):
    # Twice the area in the first two barycentric coordinates. The unit
    # simplex measures one, including when the body face projects to a line.
    return abs(sum(a[0]*b[1] - a[1]*b[0] for a, b in zip(poly, poly[1:] + poly[:1])))


def _face(body, terrain, first):
    simplex = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
    box = [(min(col), max(col)) for col in zip(*body)]
    pieces, area, minimum = [], 0, None
    for index, face in enumerate(terrain, first):
        if any(max(p[k] for p in face) < box[k][0] or min(p[k] for p in face) > box[k][1]
               for k in (0, 2)):
            continue
        a, b, c = face
        det = _orient(a, b, c)
        if not det:
            return {"reason": "degenerate-terrain-projection"}
        # Each terrain barycentric coordinate is affine over the body face.
        # Its three values at the body vertices define an exact clipping plane.
        planes = [tuple(_orient(u, v, p) / det for p in body)
                  for u, v in ((b, c), (c, a), (a, b))]
        poly = _clip(simplex, planes)
        if not poly:
            continue
        if len(pieces) >= 128:
            raise ValueError("too many terrain contacts for one face")
        heights = [v[1] for v in face]
        delta = [_dot(w, heights) - p[1] for w, p in zip(zip(*planes), body)]
        for previous, other in pieces:
            shared = _clip(previous, planes)
            if _area(shared):
                return {"reason": "overlapping-terrain"}
            if any(_dot(w, delta) != _dot(w, other) for w in shared):
                return {"reason": "discontinuous-terrain"}
        pieces.append((poly, delta))
        area += _area(poly)
        # Height difference is affine on each clipped polygon. Its minimum
        # occurs at a vertex, including contacts along an edge or single point.
        local = min((_dot(w, delta), index, w) for w in poly)
        if minimum is None or local < minimum:
            minimum = local

    # A finite union of closed pieces is closed. After ruling out overlap,
    # full area excludes every gap, even a missing boundary point.
    if area != 1:
        return {"reason": "terrain-gap"}
    gap, index, weights = minimum
    return {"reason": "strictly-below" if gap > 0 else "contact-or-above",
            "minimumVerticalGapExact": str(gap), "minimumVerticalGap": float(gap),
            "terrainFace": index, "terrainContacts": len(pieces),
            "bodyXYZ": [float(_dot(weights, col)) for col in zip(*body)]}


def verify(path, mesh_sha256, terrain_start, faces):
    triangles, digest = _read_mesh(path, mesh_sha256)
    if (type(terrain_start) is not int or not 0 < terrain_start < len(triangles)
            or not 1 <= len(faces) <= 64 or len(set(faces)) != len(faces)
            or any(type(i) is not int or not 0 <= i < terrain_start for i in faces)
            or len(faces) * (len(triangles)-terrain_start) > 100_000):
        raise ValueError("invalid terrain partition, body face list or pair count")
    terrain = triangles[terrain_start:]
    results = [dict(face=i, **_face(triangles[i], terrain, terrain_start)) for i in faces]
    return dict(schema="rr2.buried-faces/1", meshSha256=digest, terrainStart=terrain_start,
                terrainCount=len(terrain), results=results,
                allStrictlyBelow=all(row["reason"] == "strictly-below" for row in results),
                scope="Vertical ordering in supplied decimal triangles only. No clearance or support proof.",
                navigationQualified=False, executionEligible=False, inputSent=False, STOP=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", type=Path)
    parser.add_argument("--mesh-sha256", required=True)
    parser.add_argument("--terrain-start", required=True, type=int)
    parser.add_argument("--faces", required=True, nargs="+", type=int)
    args = parser.parse_args(argv)
    try:
        report = verify(args.mesh, args.mesh_sha256, args.terrain_start, args.faces)
    except (ValueError, OSError) as error:
        print(f"Invalid burial input: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["allStrictlyBelow"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
