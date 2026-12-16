"""Local, deterministic coordinate-to-route planning using RiftWorld.

No input is sent. Explicit coordinates require no game access; optional
current-position mode uses an existing read-only pose session. A calculated
route is not a Waypoints playback route.
Supply alternative approach coordinates for the same objective; choose the
shortest complete, bounded-snap path rather than the closest straight-line goal.
For negative X coordinates, use --from=-4,1,2 and --to=-1,1,2.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import waypoint_destination_plan as shared
from scripts.waypoint_exclusions import first_intersection, normalize_zones
from scripts.waypoint_navigation_candidate import inspect_candidate, _finite_number, _xyz as _map_xyz
from scripts.waypoint_progress import write_json_atomic
from scripts.observe_physical import valid_host_name
from scripts.physical_rift import _utc_tick_order_key

SCHEMA = "rr2.local-path-plan/1"
MAX_GOALS = 4
# Invoke the peer's public planner with the locally registered upstream checkout.
# No new navigation engine, geometry generation, or verification algorithm.
OBSTACLE_QUERY = r"""
import json
from pathlib import Path
import sys
from riftworld.obstacle_navigation import plan_obstacle_route
from riftworld.storage import ensure_processing_space
layer, area, start, goal, out, cache, upstream, extent = sys.argv[1:]
ensure_processing_space(Path(cache), min_free_bytes=1024**3)
options = {"out_dir": Path(out), "cache_root": Path(cache),
           "search_extent": float(extent)}
if upstream:
    options["upstream"] = Path(upstream)
result = plan_obstacle_route(Path(layer), area, json.loads(start), json.loads(goal), **options)
print(json.dumps(result, allow_nan=False))
sys.exit({"known-geometry-clear": 0, "unavailable": 2,
          "blocked": 2, "indeterminate": 3}[result["status"]])
"""


def _xyz(value):
    return shared._xyz(value)


def _diagnostic(text):
    # Invalid UTF-16 escapes in one peer response must not prevent the other
    # results from being saved as UTF-8. Keep the offending code unit visible.
    return text[:400].encode("utf-8", "backslashreplace").decode("utf-8")[:400]


def _length(points):
    return math.fsum(math.dist(a, b) for a, b in zip(points, points[1:]))


def _exceeds_limit(a, b, limit):
    # A translated step such as 10.3 - 10 can round just above 0.30.
    # Only differing axes contribute roundoff. A zero limit stays exact.
    distance = math.dist(a, b)
    if distance <= limit:
        return False
    if limit == 0:
        return True
    rounding = max(max(math.ulp(x), math.ulp(y)) for x, y in zip(a, b) if x != y)
    return distance - limit > min(1e-9, 4 * max(rounding, math.ulp(limit)))


def _snap_cost(start, goal, points, snapped_start, snapped_goal, horizontal, vertical):
    """Keep actual requested-to-snapped connectors out of the route itself."""
    if not isinstance(points, list) or not 2 <= len(points) <= 50000:
        raise ValueError("no nonzero complete path")
    points = [_xyz(point) for point in points]
    snapped = [_xyz(snapped_start), _xyz(snapped_goal)]
    for requested, projected, endpoint in zip((start, goal), snapped, (points[0], points[-1])):
        if (_exceeds_limit(requested[::2], projected[::2], horizontal)
                or _exceeds_limit(requested[1:2], projected[1:2], vertical)):
            raise ValueError("endpoint-snap-exceeds-limit")
        # Float32 source-world coordinates may differ slightly between the
        # projected point and surface-following waypoint. Never join a gap.
        if _exceeds_limit(projected, endpoint, .002):
            raise ValueError("path-endpoint-disagrees-with-projection")
    length = _length(points)
    if not math.isfinite(length) or length <= 0:
        raise ValueError("invalid-path-length")
    return length, length + math.dist(start, snapped[0]) + math.dist(goal, snapped[1])


def _saved_mesh_candidate(candidate, start, goal, patch_id, build_id, horizontal, vertical):
    inspect_candidate(candidate)
    query = candidate["query"]
    if (candidate["patchId"] != patch_id or candidate["planner"]["buildId"] != build_id
            or query["requestedStartXYZ"] != start or query["requestedGoalXYZ"] != goal):
        raise ValueError("local-query-source-mismatch")
    if candidate["status"] != "complete":
        return None
    raw = candidate.get("plannerResult")
    surface = raw.get("surfaceFollowing") if isinstance(raw, dict) else None
    if (not isinstance(surface, dict) or surface.get("status") != "complete"
            or any(point["flags"] & 4 for point in candidate["points"])):
        raise ValueError("surface-path-incomplete-or-offmesh")
    return _snap_cost(start, goal, [p["xyz"] for p in candidate["points"]],
                      query["snappedStartXYZ"], query["snappedGoalXYZ"], horizontal, vertical)


def _obstacle_record(parent, key):
    """Reject one malformed alternative without losing other valid approaches."""
    record = parent.get(key)
    if not isinstance(record, dict):
        raise ValueError(f"invalid-obstacle-record: {key}")
    return record


def _obstacle_candidate(candidate, start, goal, layer_ref, area, horizontal, vertical):
    obstacles = _obstacle_record(candidate, "obstacles")
    layer_id = obstacles.get("obstacleLayerId")
    if (candidate.get("schema") != "riftworld.obstacle-aware-route/1"
            or candidate.get("routeId") != shared._identity(
                {k: v for k, v in candidate.items() if k != "routeId"})
            or candidate.get("area") != area
            or _map_xyz(candidate.get("requestedStartXYZ"), "requested start") != start
            or _map_xyz(candidate.get("requestedGoalXYZ"), "requested goal") != goal
            or not isinstance(layer_id, str) or not layer_id.strip()
            or obstacles.get("descriptor") != layer_ref["path"]
            or obstacles.get("sha256") != layer_ref["sha256"]
            or any(candidate.get(key) is not False for key in
                   ("navigationSafetyVerified", "nativeCollisionVerified", "traversalVerified"))):
        raise ValueError("obstacle-query-source-mismatch")
    if candidate.get("status") != "known-geometry-clear":
        return None
    # Unknown coverage is never selected by this normal local planner.
    if (candidate.get("coverageStatus") != "complete"
            or _obstacle_record(candidate, "coverage").get("complete") is not True
            or candidate.get("allowUnknownCoverage") is not False
            or candidate.get("obstacleCleared") is not True
            or candidate.get("knownDecodedGeometryStatus") != "clear"):
        raise ValueError("obstacle-coverage-or-clearance-unqualified")
    verification = _obstacle_record(candidate, "verification")
    points = candidate.get("points")
    raw = _obstacle_record(candidate, "plannerResult")
    physical = _obstacle_record(candidate, "physicalAgentProfile")
    capsule = _obstacle_record(verification, "capsule")
    waypoints = raw.get("waypoints")
    if (not isinstance(waypoints, list) or not 2 <= len(waypoints) <= 50000
            or any(not isinstance(point, dict) for point in waypoints)):
        raise ValueError("invalid-obstacle-waypoints")
    raw_points = [_map_xyz(point["pos"], "obstacle waypoint") for point in waypoints]
    raw_points = [point for index, point in enumerate(raw_points)
                  if index == 0 or point != raw_points[index - 1]]
    if (raw.get("status") != "complete" or raw_points != points
            or any(type(point.get("flags")) is not int or point["flags"] < 0 or point["flags"] & 4
                   for point in waypoints)):
        raise ValueError("obstacle-path-incomplete-or-offmesh")
    verified = _obstacle_record(verification, "route").get("points")
    if (verification.get("schema") != "riftworld.obstacle-route-verification/1"
            or verification.get("knownDecodedGeometryStatus") != "clear"
            or verification.get("knownDecodedGeometryAvoidanceVerified") is not True
            or verification.get("obstacleLayerSource") != layer_ref
            or verification.get("area") != area
            or verification.get("obstacleLayerId") != layer_id
            or any(not _finite_number(physical.get(field)) or physical[field] <= 0
                   or not _finite_number(capsule.get(other))
                   or physical[field] != capsule.get(other)
                   for field, other in (("agent_radius", "agentRadius"),
                                        ("agent_height", "agentHeight")))
            or not isinstance(verified, list) or verified != points
            or candidate.get("verifiedPolylineSha256") != shared._identity(points)):
        raise ValueError("obstacle-verification-mismatch")
    for point in verified:
        _map_xyz(point, "obstacle verification point")
    connectors = _obstacle_record(candidate, "endpointConnectors")
    if set(connectors) != {"start", "goal"} or any(
            not isinstance(row, dict) or row.get("traversalVerified") is not False
            or row.get("status") != "projection-only-not-in-verified-route"
            or _map_xyz(row.get("requestedXYZ"), "connector request") != requested
            for row, requested in zip((connectors["start"], connectors["goal"]), (start, goal))):
        raise ValueError("invalid-endpoint-connector")
    # Retained planner evidence and projected connectors must describe the
    # same approach, even if the surrounding route was hashed consistently.
    if "plannerResultSha256" in candidate and candidate["plannerResultSha256"] != shared._identity(raw):
        raise ValueError("obstacle-planner-hash-mismatch")
    for name, requested in (("Start", start), ("Goal", goal)):
        snapped = _map_xyz(connectors[name.lower()]["snappedXYZ"], "connector projection")
        for prefix, expected in (("requested", requested), ("snapped", snapped)):
            key = prefix + name + "XYZ"
            if key in raw and _map_xyz(raw[key], key) != expected:
                raise ValueError("obstacle-planner-endpoint-mismatch")
    return _snap_cost(start, goal, points, connectors["start"]["snappedXYZ"],
                      connectors["goal"]["snappedXYZ"], horizontal, vertical)


def _exclusion_hit(candidate, start, goal, zones):
    """Screen a fully validated approach in its own source coordinate frame."""
    if candidate["schema"] == "riftworld.candidate-path/1":
        query = candidate["query"]
        first, last = query["snappedStartXYZ"], query["snappedGoalXYZ"]
        points = [point["xyz"] for point in candidate["points"]]
    else:
        connectors = candidate["endpointConnectors"]
        first, last = connectors["start"]["snappedXYZ"], connectors["goal"]["snappedXYZ"]
        points = candidate["points"]
    # Keep both snapped points even at tiny surface rounding gaps. These
    # connectors participate only in screening, never in verified geometry.
    chain = [start, first, *points, last, goal]
    hit = first_intersection(chain, zones)
    if hit is not None:
        i, t = hit["segmentIndex"], hit["fraction"]
        hit["section"] = {0: "start-connector", 1: "start-surface-gap",
                          len(points) + 1: "goal-surface-gap",
                          len(points) + 2: "goal-connector"}.get(i, "path")
        hit["positionXYZ"] = [a + t * (b - a) for a, b in zip(chain[i], chain[i+1])]
    return hit


def _scoped_pose(patch_document, observation):
    """Project a fresh pose only inside a map's explicitly pinned native scope.

    This does not establish current world/instance identity or traversability.
    Unbounded/global and unknown transforms are intentionally unsupported here.
    """
    frame = patch_document.get("coordinates", {}).get("transformToRr2Native")
    if (not isinstance(frame, dict) or frame.get("kind") != "identity"
            or frame.get("qualification") not in {"verified", "landmark-reprojection-candidate"}):
        raise ValueError("current-pose-requires-explicit-identity-transform")
    owner = frame.get("owner")
    identity = observation.get("runtimeIdentity")
    if (not isinstance(owner, dict) or not isinstance(identity, dict)
            or any(not isinstance(owner.get(k), str) or not owner[k]
                   or not isinstance(identity.get(k), str) or not identity[k]
                   or (owner[k] != identity[k] if k == "unitKey"
                       else owner[k].casefold() != identity[k].casefold())
                   for k in ("machine", "gameBuildSha256", "unitKey"))):
        raise ValueError("current-pose-map-owner-mismatch")
    bounds = frame.get("boundsXYZ")
    xyz = _xyz(observation.get("nativeXYZ"))
    if (not isinstance(bounds, list) or len(bounds) != 6
            or any(not _finite_number(v) for v in bounds)
            or any(bounds[i] >= bounds[i+3] for i in range(3))
            or not shared._inside_bounds(xyz, bounds)):
        raise ValueError("current-pose-outside-qualified-map-scope")
    return xyz


def plan_local(*, expected_host, start=None, goals, output_directory, patch=None, build=None,
               obstacles=None, area=None, search_extent=.55, max_horizontal_snap=.30,
               max_vertical_snap=.50, timeout_seconds=120, riftworld_root=None,
               riftworld_python=None, riftworld_upstream=None, from_current=False,
               session=None, avoid_zones=(), runner=subprocess.run):
    """Choose one local geometry candidate; never authorize movement or edit a route."""
    host = platform.node()
    if not valid_host_name(host) or not valid_host_name(expected_host) or host.casefold() != expected_host.casefold():
        raise ValueError("wrong-host")
    zones = normalize_zones(avoid_zones)
    if type(from_current) is not bool or bool(from_current) == (start is not None):
        raise ValueError("choose exactly one explicit start or from-current")
    if from_current:
        if not isinstance(session, str) or not session.strip():
            raise ValueError("from-current-requires-exact-session")
        if obstacles is not None:
            raise ValueError("current-pose-obstacle-layer-transform-not-qualified")
    elif session is not None:
        raise ValueError("session-requires-from-current")
    goals = [_xyz(goal) for goal in goals]
    if not 1 <= len(goals) <= MAX_GOALS or len({tuple(g) for g in goals}) != len(goals):
        raise ValueError("provide one to four distinct alternative approach coordinates")
    if start is not None:
        start = _xyz(start)
        if any(goal == start for goal in goals):
            raise ValueError("zero-length requested path")
    if (any(not _finite_number(v) or v < 0 for v in (max_horizontal_snap, max_vertical_snap))
            or not _finite_number(search_extent) or not 0 < search_extent <= 10
            or not _finite_number(timeout_seconds) or not 0 < timeout_seconds <= 300):
        raise ValueError("invalid local planning limits")
    if ((obstacles is None and (patch is None or build is None or area is not None))
            or (obstacles is not None and (patch is not None or build is not None
                                          or not isinstance(area, str) or not area.strip()))):
        raise ValueError("choose patch+build or obstacles+area")
    registered = shared._registered_riftworld(riftworld_root, riftworld_python, riftworld_upstream)
    root, _, python = shared._riftworld_tools(riftworld_root, riftworld_python, registered)
    upstream = shared._configured_riftworld_upstream(riftworld_upstream, registered)
    environment = shared._riftworld_environment(registered)
    output = Path(output_directory).resolve()
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError("new-output-directory-required")
    inputs, rows = {}, []
    observation = admission = None
    if obstacles is None:
        patch = Path(patch).resolve()
        build = Path(build).resolve()
        if build.is_dir():
            build /= "navigation.json"
        patch_doc, patch_sha = shared._read(patch)
        build_doc, build_sha = shared._read(build)
        if from_current:
            # Reuse the existing input-free, exact-session pose admission.
            # Do not silently use a different player or a cached location.
            admission = shared._session_state(session, runner)
            observation = shared._current_pose(session, admission, runner, allow_latched=False)
            start = _scoped_pose(patch_doc, observation)
            if any(goal == start for goal in goals):
                raise ValueError("zero-length requested path")
            if shared._hash(patch) != patch_sha or shared._hash(build) != build_sha:
                raise ValueError("local-planning-input-changed-during-pose")
        output.mkdir(exist_ok=False)
        inputs = {"patch": {"path": str(patch), "sha256": patch_sha},
                  "build": {"path": str(build), "sha256": build_sha}}
        # Reuse an already-local persisted mesh; relocate only when necessary.
        if (upstream is not None and
                Path(build_doc.get("pipelineCheckout", "")).resolve() != upstream):
            inputs["originalBuild"] = inputs["build"]
            build = shared._relocate_navigation_build(inputs["originalBuild"], output / "navigation-build", upstream)
            inputs["build"] = shared._reference(build)
    else:
        layer = Path(obstacles).resolve()
        if layer.is_dir():
            layer /= "obstacles.json"
        inputs = {"obstacles": shared._reference(layer)}
        output.mkdir(exist_ok=False)

    def unchanged():
        if any(shared._hash(ref["path"]) != ref["sha256"] for ref in inputs.values()):
            raise ValueError("local-planning-input-changed")

    def coords(point):
        return ",".join(format(v, ".17g") for v in point)

    for index, goal in enumerate(goals):
        unchanged()
        folder = output / f"goal-{index:02d}"
        if obstacles is None:
            folder.mkdir()
            candidate_path = folder / "candidate.json"
            command = [str(python), "-B", "-m", "riftworld", "query",
                       "--patch", str(patch), "--build", str(build),
                       # A negative X makes a separate XYZ token look like an option.
                       "--from=" + coords(start), "--to=" + coords(goal),
                       "--search-extent", str(search_extent),
                       "--max-horizontal-snap", str(max_horizontal_snap),
                       "--max-vertical-snap", str(max_vertical_snap),
                       "--out", str(candidate_path)]
        else:
            candidate_path = folder / "route.json"
            command = [str(python), "-B", "-c", OBSTACLE_QUERY, str(layer), area,
                       json.dumps(start), json.dumps(goal), str(folder), str(output / "cache"),
                       str(upstream or ""), str(search_extent)]
        row = {"index": index, "goalXYZ": goal, "status": "unavailable"}
        try:
            completed = runner(command, cwd=root, text=True, capture_output=True,
                               check=False, timeout=timeout_seconds, **environment)
            row["exitCode"] = completed.returncode
            if not candidate_path.is_file():
                raise ValueError("planner-did-not-publish: " + completed.stderr[-300:])
            candidate, digest = shared._read(candidate_path, 32 * 1024 * 1024)
            row["candidate"] = {"path": str(candidate_path), "sha256": digest}
            if not isinstance(candidate.get("status"), str):
                raise ValueError("invalid-planner-status")
            row["plannerStatus"] = _diagnostic(candidate["status"])
            metric = (_saved_mesh_candidate(candidate, start, goal, patch_doc["patchId"],
                                            build_doc["buildId"], max_horizontal_snap, max_vertical_snap)
                      if obstacles is None else
                      _obstacle_candidate(candidate, start, goal, inputs["obstacles"], area,
                                          max_horizontal_snap, max_vertical_snap))
            if metric is not None:
                if completed.returncode != 0:
                    raise ValueError("planner-exit-contradicts-complete-path")
                hit = _exclusion_hit(candidate, start, goal, zones) if zones else None
                if hit is not None:
                    row.update(reason="intersects-avoid-zone", exclusionHit=hit)
                else:
                    row.update(status="complete-candidate", pathLength3d=metric[0], score=metric[1])
            else:
                raw = candidate.get("plannerResult")
                reason = candidate.get("reason")
                if not reason and isinstance(raw, dict):
                    reason = raw.get("reason")
                if isinstance(reason, str):
                    row["reason"] = _diagnostic(reason)
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError,
                subprocess.SubprocessError) as error:
            row.update(status="unavailable", reason=_diagnostic(str(error)))
        unchanged()
        rows.append(row)

    # Deterministic tie-break: caller's alternative order. Recheck every
    # candidate byte pin before selecting, including the ones not selected.
    for row in rows:
        if "candidate" in row and shared._hash(row["candidate"]["path"]) != row["candidate"]["sha256"]:
            raise ValueError("local-candidate-changed-before-selection")
    unchanged()
    choices = [row for row in rows if row["status"] == "complete-candidate"]
    selected = min(choices, key=lambda row: (row["score"], row["index"])) if choices else None
    after, blocker = None, None
    if from_current:
        try:
            after = shared._current_pose(session, admission, runner, allow_latched=False)
            end = _scoped_pose(patch_doc, after)
            if (not shared._same_runtime(observation["runtimeIdentity"], after["runtimeIdentity"])
                    or shared._session_state(session, runner) != admission):
                raise ValueError("current-pose-owner-or-stop-epoch-changed")
            if _utc_tick_order_key(after["sampledAtUtc"]) <= _utc_tick_order_key(observation["sampledAtUtc"]):
                raise ValueError("post-planning-pose-did-not-advance")
            if math.hypot(end[0]-start[0], end[2]-start[2]) > .30 or abs(end[1]-start[1]) > .50:
                raise ValueError("current-pose-moved-during-local-planning")
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            selected = None
            blocker = str(error)[:400]
        unchanged()
        for row in rows:
            if "candidate" in row and shared._hash(row["candidate"]["path"]) != row["candidate"]["sha256"]:
                raise ValueError("local-candidate-changed-during-pose-recheck")
    result = {"schema": SCHEMA, "host": host,
              "status": "planned-candidate" if selected else "unavailable",
              "backend": "decoded-obstacle" if obstacles is not None else "saved-detour",
              "startXYZ": start, "inputs": inputs, "alternatives": rows, "selected": selected,
              **({"avoidZones": zones} if zones else {}),
              **({"startSource": "current-native-candidate", "startObservation": observation,
                  "postPlanningObservation": after, "observationAdmission": admission,
                  "observationBlocker": blocker} if from_current else {}),
              "movementEligible": False, "inputSent": False, "currentRouteChanged": False,
              "qualification": "Local pathfinding in source coordinates; endpoint connectors, "
                               "native frame/world, live traversal and movement authority are not established."}
    write_json_atomic(output / "plan.json", result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-host", required=True)
    starts = parser.add_mutually_exclusive_group(required=True)
    starts.add_argument("--from", dest="start", type=_xyz)
    starts.add_argument("--from-current", action="store_true",
                        help="fresh input-free pose from an exact idle Waypoints session")
    parser.add_argument("--session")
    parser.add_argument("--to", dest="goals", type=_xyz, action="append", required=True)
    parser.add_argument("--avoid-zone", dest="avoid_zones", action="append", default=[],
                        metavar="X,Y,Z,RADIUS,HALF_HEIGHT",
                        help="exclude paths touching a closed Y-up cylinder in source coordinates "
                             "(repeat up to eight times, include desired clearance in dimensions)")
    parser.add_argument("--try-detour", action="store_true",
                        help="try both sides of the first blocking zone for a single explicit start and goal")
    parser.add_argument("--out-dir", dest="output_directory", type=Path, required=True)
    parser.add_argument("--patch", type=Path)
    parser.add_argument("--build", type=Path)
    parser.add_argument("--obstacles", type=Path)
    parser.add_argument("--area")
    parser.add_argument("--search-extent", type=float, default=.55)
    parser.add_argument("--max-horizontal-snap", type=float, default=.30)
    parser.add_argument("--max-vertical-snap", type=float, default=.50)
    parser.add_argument("--timeout-seconds", type=float, default=120)
    for name in ("root", "python", "upstream"):
        parser.add_argument("--riftworld-" + name, type=Path)
    try:
        args = parser.parse_args(argv)
        args.avoid_zones = [[float(n) for n in zone.split(",")] for zone in args.avoid_zones]
        planner = plan_local
        if args.try_detour:
            from scripts.waypoint_local_detour import plan_detour
            planner = plan_detour
        del args.try_detour
        result = planner(**vars(args))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error), "inputSent": False}))
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0 if result["selected"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
