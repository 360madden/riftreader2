"""Compare bounded, same-goal detours using the existing source-map planner.

The direct plan stays intact. The review references original, independently
checked candidates and cannot be used as a Waypoints route.
"""
from __future__ import annotations

import math
from pathlib import Path

from scripts import waypoint_destination_plan as shared
from scripts.waypoint_exclusions import detour_probes, first_intersection, normalize_zones
from scripts.waypoint_local_plan import plan_local
from scripts.waypoint_progress import write_json_atomic


def _pinned(ref):
    doc, digest = shared._read(ref["path"], 32 * 1024 * 1024)
    if digest != ref["sha256"]:
        raise ValueError("detour-source-changed")
    return doc


def _geometry(row):
    """Extract comparable context and endpoints only after plan_local validation."""
    doc = _pinned(row["candidate"])
    if doc["schema"] == "riftworld.candidate-path/1":
        query = doc["query"]
        context = [doc["world"], doc["coordinates"], doc["patchId"],
                   doc["planner"]["buildId"], doc["planner"]["profile"]]
        start, end = doc["points"][0]["xyz"], doc["points"][-1]["xyz"]
        snapped = query["snappedStartXYZ"], query["snappedGoalXYZ"]
    else:
        context = [doc["area"], doc["obstacles"]["obstacleLayerId"], doc["physicalAgentProfile"]]
        start, end = doc["points"][0], doc["points"][-1]
        connectors = doc["endpointConnectors"]
        snapped = connectors["start"]["snappedXYZ"], connectors["goal"]["snappedXYZ"]
    return shared._identity(context), (start, end), snapped


def _check_build(build):
    # A relocated descriptor can stay intact even if a copied asset changes.
    doc = _pinned(build)
    if doc.get("schema") != "riftworld.navigation-build/1":
        return
    files = doc.get("files")
    if not isinstance(files, dict) or not {"navmesh", "preparedObj"} <= files.keys():
        raise ValueError("navigation-build-files-unavailable")
    for entry in files.values():
        if not isinstance(entry, dict) or not isinstance(entry.get("sha256"), str):
            raise ValueError("invalid-navigation-build-file-reference")
        asset = shared.bundle_asset(Path(build["path"]).parent, entry.get("path"))
        if shared._hash(asset) != entry["sha256"].upper():
            raise ValueError("detour-build-asset-changed")


def plan_detour(*, start=None, goals, avoid_zones=(), output_directory, **options):
    """Keep one destination and compare at most two alternate two-leg paths."""
    zones = normalize_zones(avoid_zones)
    if (start is None or options.get("from_current", False) is not False
            or options.get("session") is not None or len(goals) != 1 or not zones):
        raise ValueError("detour-requires-explicit-start-one-goal-and-avoid-zone")
    start, goal = shared._xyz(start), shared._xyz(goals[0])
    root = Path(output_directory).resolve()
    direct = plan_local(start=start, goals=[goal], avoid_zones=zones, output_directory=root, **options)
    original = direct["alternatives"][0]
    inputs = direct["inputs"]
    # A relocated mesh belongs to this run. Use that exact copy across all
    # calls and keep both the original and relocated descriptor pins.
    expected = {key: ref for key, ref in inputs.items() if key != "originalBuild"}
    if "build" in inputs:
        options["build"] = inputs["build"]["path"]
    pins = list(inputs.values())

    def retain(plan):
        for row in plan["alternatives"]:
            if "candidate" in row:
                pins.append(row["candidate"])
        return plan["alternatives"]

    def query(origin, targets, folder):
        plan = plan_local(start=origin, goals=targets, avoid_zones=zones,
                          output_directory=root / folder, **options)
        if plan["inputs"] != expected or plan["host"] != direct["host"]:
            raise ValueError("detour-planning-context-changed")
        return retain(plan)

    retain(direct)
    attempts = []
    selected = None
    hit = original.get("exclusionHit")
    if direct["selected"] is not None:
        selected = {"viaXYZ": None, "legs": [original["candidate"]], "score": original["score"]}
    elif not hit:
        reason = "direct-path-unavailable"
    elif first_intersection([start], zones):
        reason = "start-inside-avoid-zone"
    elif first_intersection([goal], zones):
        reason = "goal-inside-avoid-zone"
    else:
        # Only a validated geometric rejection triggers extra work. A peer
        # failure or an unqualified route never supplies a steering point.
        context, _, _ = _geometry(original)
        probes = detour_probes(start, goal, zones[hit["zoneIndex"]], hit["positionXYZ"])
        reason = "no-qualified-detour" if probes else "no-usable-detour-direction"
        outbound = query(start, probes, "outbound") if probes else []
        for first in outbound:
            probe = first["goalXYZ"]
            attempt = {"probeXYZ": probe, "status": "unavailable", "first": first}
            attempts.append(attempt)
            if first["status"] != "complete-candidate":
                attempt["reason"] = "first-leg-unavailable"
                continue
            first_context, first_points, first_snap = _geometry(first)
            if first_context != context:
                attempt["reason"] = "first-leg-context-mismatch"
                continue
            second, = query(probe, [goal], f"onward-{first['index']:02d}")
            attempt["second"] = second
            if second["status"] != "complete-candidate":
                attempt["reason"] = "second-leg-unavailable"
                continue
            second_context, second_points, second_snap = _geometry(second)
            if second_context != context:
                attempt["reason"] = "second-leg-context-mismatch"
                continue
            if first_points[1] != second_points[0] or first_snap[1] != second_snap[0]:
                attempt["reason"] = "disconnected-detour-legs"
                continue
            # The probe requests a surface point. There is no trip from that
            # shared point out to the requested coordinate and back again.
            try:
                score = math.fsum((first["pathLength3d"], second["pathLength3d"],
                                   math.dist(start, first_snap[0]), math.dist(goal, second_snap[1])))
            except OverflowError:
                attempt["reason"] = "detour-cost-out-of-range"
                continue
            choice = {"viaXYZ": first_points[1], "legs": [first["candidate"], second["candidate"]],
                      "score": score}
            attempt.update(status="complete-candidate", **choice)
            if selected is None or score < selected["score"]:
                selected = choice

    if "build" in inputs:
        _check_build(inputs["build"])
    if any(shared._hash(ref["path"]) != ref["sha256"] for ref in pins):
        raise ValueError("detour-source-changed-before-publication")
    result = {"schema": "rr2.local-detour-review/1", "host": direct["host"], "backend": direct["backend"],
              "status": "planned-candidate" if selected else "unavailable", "inputs": inputs,
              "startXYZ": start, "goalXYZ": goal, "avoidZones": zones,
              "direct": original, "alternatives": attempts, "selected": selected,
              "movementEligible": False, "inputSent": False, "currentRouteChanged": False,
              "qualification": direct["qualification"]}
    if selected is None:
        result["reason"] = reason
    write_json_atomic(root / "detour.json", result)
    return result
