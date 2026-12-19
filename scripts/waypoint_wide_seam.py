"""Stopped 1182 LEGION route west of boulder 106. No live checkpoint or input.

python -B -m scripts.waypoint_wide_seam PATCH_DIR --restore

Restore only the independent seam-wide-01 floor. Existing data must match.
Without --restore, rebuild the 16 static guides using the archived floor.
"""
import argparse
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import sys

from scripts import waypoint_local_corridor as corridor, waypoint_seam_reference as seam
from scripts import waypoint_seam_detour as original, waypoint_watch_approach as route
from scripts.movement_controller import Position
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_grade_pulse import grade_pulse_limit
from scripts.waypoint_local_course import LATERAL, LIMITS, PADDING
from scripts.waypoint_terrain_feedback import TerrainFeedback
from scripts.waypoint_watch_checkpoint import WEST


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"
FLOOR = Path("seam-wide-01/terrain.obj")
SOUTHWEST = "8BA770CD14F871A10D611856C62ABFD2D26C85A0225E60699AAB33E77151AB08"
MODELS = "EE644C9318CEBA9A509F57DFD2D00D7E6C72A8AD9AD2919F7F454878258A57F6"
# Finish the southbound approach before turning past placement 183. Keep
# stations 8–16 and the Watch handoff unchanged.
LEGS = ((7164.1, 3072.8, 1), (7155.6, 3070.7, 3), (7155.5, 3062.25, 3),
        (7159.5, 3053., 4), (7171.45, 3050., 5))


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _southwest():
    # Only restoration needs the local retained-asset decoder. The original
    # seam inventory pins its manifest, NIF, extraction report and probe.
    sys.path.insert(0, str(seam.ARCHIVE.parent))
    try:
        from tools.audit_silverwood_hkx_payloads import read_manifest
        from tools.probe_silverwood_terrain import xz_area2
        from tools.retained_archive_asset import read_bound_nif_probe, read_retained_asset
        from tools.retained_terrain_nif import decode_terrain_nif
    finally:
        sys.path.pop(0)
    source = seam.ARCHIVE/"watch-west-terrain-6912-2816-20261127-r1"
    manifest, by_hash = read_manifest(seam.ARCHIVE/"post-update-20261219-legion/assets64.manifest")
    data, owner = read_retained_asset("world_terrain_6912_2816.nif", manifest, by_hash,
                                     source/"raw/extract-report.json")
    _require(hashlib.sha256(data).hexdigest().upper() == SOUTHWEST, "changed southwest asset")
    probe, _ = read_bound_nif_probe(source/"probe.json", owner)
    vertices, faces, _ = decode_terrain_nif(data, probe, 6912, 2816)
    world = [(6912+x, y, 2816+z) for x, y, z in vertices]
    return [[world[i] for i in face] for face in faces if xz_area2(vertices, face) != 0]


def _mesh(root):
    seam._rows(root)
    west, _ = read_mesh(root/"livecheck-position-01/terrain-6912-3072.obj", seam.west.FLOOR)
    old, _ = read_mesh(root/"seam-01/terrain.obj", seam.FLOOR)
    faces = west + _southwest() + [tri for tri in old if all(x >= 7168 for x, _, _ in tri)]
    local = [tri for tri in faces if all(7150 <= x <= 7178 and 3044 <= z <= 3084 for x, _, z in tri)]
    shared = [tri for tri in local if all(x >= 7158 for x, _, _ in tri)]
    _require(len(local) == 560 and len(old) == len(shared) == 400
             and {tuple(sorted(f)) for f in shared} == {tuple(sorted(f)) for f in old}, "changed seam join")
    corridor._grid(local, [7150, 0, 3044], [7178, 0, 3084])
    vertices = {v: i+1 for i, v in enumerate(sorted({tuple(p) for f in local for p in f}))}
    data = "".join(f"v {x} {y} {z}\n" for x, y, z in vertices)
    data += "".join("f " + " ".join(str(vertices[tuple(p)]) for p in f) + "\n" for f in local)
    raw = data.encode("ascii")
    _require(hashlib.sha256(raw).hexdigest().upper() == seam.WIDE_FLOOR, "wide seam mesh mismatch")
    return raw


def restore(root):
    """Exclusively create the pinned floor in the ignored LEGION archive."""
    path = Path(root).absolute()/FLOOR
    _require(path == ROOT/FLOOR and path.resolve() == path, "expected local wide seam archive")
    raw = _mesh(ROOT)
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        with path.open("xb") as output:
            output.write(raw)
    seam._verify(path, seam.WIDE_FLOOR)


def targets():
    """Interpolate from West 1 and each fixed bend without accumulating drift."""
    a, _, b = WEST[1]
    for x, z, count in LEGS:
        for i in range(1, count+1):
            yield a+(x-a)*i/count, b+(z-b)*i/count
        a, b = x, z


def _legs(root):
    p = Position(*WEST[1])
    refs = [(root/"livecheck-archive-02"/name, pin) for name, pin in seam.west.REFS]
    for u, v in targets():
        dx, dz = u-p.x, v-p.z
        guard = TerrainFeedback(root/FLOOR, refs, p, math.degrees(math.atan2(dx, dz)),
                                math.hypot(dx, dz), lateral=LATERAL, padding=PADDING,
                                seam_root=root, wide_seam=True)
        guard.forward_limit = grade_pulse_limit(guard.model)
        guard.check = lru_cache(maxsize=4096)(guard.check)
        guard.sample = lru_cache(maxsize=4096)(guard.sample)
        q = guard.goal(guard.length)
        _require((q.x, q.z) == (u, v) and q == Position(*guard.model["goalXYZ"])
                 and guard.model["wideSeamSha256"] == guard.model["meshSha256"] == seam.WIDE_FLOOR
                 and guard.model["directSeamSha256"] == seam.INDEX, "changed western guide")
        guard.check(p)
        guard.check(q)
        yield p, q, guard
        p = q


def build(root):
    legs = list(_legs(Path(root)))
    _require(len(legs) == 16 and legs[0][0] == Position(*WEST[1])
             and legs[-1][1] == Position(*route.HANDOFF), "changed western handoff")
    guides = [dict(route._summary(g.model, "seam", i, False), maximumForwardMs=g.forward_limit)
              for i, (_, _, g) in enumerate(legs, 1)]
    digest = route._digest([g["modelSha256"] for g in guides])
    _require(digest == MODELS, "changed western seam models")
    return legs, dict(
        schema="rr2.stopped-wide-seam/1", host="LEGION", **LIMITS, automaticResume=False,
        modelsSha256=digest, previousModelsSha256=route.SEAM_MODELS, indexSha256=seam.INDEX,
        floorSha256=seam.WIDE_FLOOR, lateral=LATERAL, padding=PADDING, guides=guides,
        distanceXZ=math.fsum(g["distanceXZ"] for g in guides),
        minimumObstacleXZ=min(g["minimumObstacleXZ"] for g in guides),
        maxDiskHeightChange=max(g["maxDiskHeightChange"] for g in guides))


def replace_seam(root, prefix):
    """Replace West 2 and the original seam with 16 surveyed offline guides."""
    original._original(Path(root), prefix)
    legs, report = build(root)
    _require(prefix[0][1] == legs[0][0] and legs[-1][1] == prefix[13][0], "changed western joins")
    return prefix[:1] + legs + prefix[13:], report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--restore", action="store_true", help="regenerate or verify the separate archive floor")
    args = parser.parse_args(argv)
    try:
        if args.restore:
            restore(args.root)
        _, report = build(args.root)
        print(json.dumps(report, allow_nan=False))
        return 0
    except (ValueError, KeyError, TypeError, IndexError, ImportError, OSError, ArithmeticError) as exc:
        print(json.dumps(dict(status="blocked", reason=str(exc), **LIMITS)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
