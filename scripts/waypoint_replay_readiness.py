"""Read-only Replay admission summaries built from the playback cursor rules.

This module reads an optional checkpoint but never saves, replaces, or removes it.
Execution must still repeat the same checks against a fresh pose before input.
"""
from pathlib import Path
import math

from scripts.waypoint_progress import ProgressError, RouteProgress
from scripts.waypoint_playback import validate_checkpoint_scope, validate_playback_document


def _summary(cursor, *, ready=False, reason=""):
    remaining = cursor.remaining_points()
    count = len(cursor.ordered_points)
    return {
        "pointCount": count,
        "completedCount": cursor.next_index,
        "complete": cursor.next_index >= count,
        "nextPointNumber": (cursor.next_index + 1 if cursor.direction == "forward" else count - cursor.next_index) if remaining else None,
        "startPointNumber": 1 if cursor.direction == "forward" else count,
        "startName": cursor.ordered_points[0][0],
        "ready": bool(ready),
        "reason": str(reason),
        "direction": cursor.direction,
        "nextIndex": cursor.next_index,
        "nextName": remaining[0][0] if remaining else None,
        "remainingDistance": None,
        "endpointDistance": None,
    }


def _assess(cursor, position, unavailable_reason, *, approach_start=False):
    result = _summary(cursor)
    if not cursor.remaining_points():
        result["reason"] = "route already complete"
        result["remainingDistance"] = 0.0
        return result
    if unavailable_reason:
        result["reason"] = str(unavailable_reason)
        return result
    try:
        result["remainingDistance"] = cursor.begin(position)
        result["ready"] = True
        result["reason"] = "ready"
    except (ProgressError, OSError, KeyError, TypeError, ValueError) as exc:
        result["reason"] = str(exc) or "playback readiness unavailable"
        if str(exc) == "start is too far from the route endpoint":
            if approach_start:
                from scripts.waypoint_playback import assess_start_approach
                try:
                    approach = assess_start_approach(cursor, position)
                    result.update(ready=True, reason="approach-start", approachRequired=True,
                                  approachDistance=approach["distance"],
                                  remainingDistance=approach["remainingDistance"])
                    return result
                except (ProgressError, KeyError, TypeError, ValueError) as refused:
                    result["reason"] = str(refused)
                    return result
            endpoint = cursor.remaining_points()[0]
            distance = math.hypot(position["x"] - endpoint[1], position["z"] - endpoint[2])
            result["endpointDistance"] = distance
            result["reason"] = f"Move within 0.30u of endpoint ({distance:.2f}u away)"
    return result


def _blocked(direction, reason):
    return {
        "pointCount": None, "completedCount": None, "complete": False,
        "nextPointNumber": None, "startPointNumber": None, "startName": None,
        "ready": False,
        "reason": str(reason),
        "direction": direction,
        "nextIndex": None,
        "nextName": None,
        "remainingDistance": None,
        "endpointDistance": None,
    }


def replay_readiness(document, identity, position, checkpoint=None, unavailable_reason=None,
                     *, approach_start=False, current_context=None, candidate_engine=True):
    """Return forward, reverse, and resume admission without sending input.

    ``unavailable_reason`` lets a caller represent transient GUI ownership, pose,
    or zone gating while retaining checkpoint direction/cursor details when the
    checkpoint itself can still be validated.
    """
    try:
        validate_playback_document(document, identity)
        if (document.get("routeContext") is not None and "candidateAdoption" not in document
                and not unavailable_reason):
            from scripts.waypoint_route_library import compare_context
            comparison = compare_context(document["routeContext"], current_context)
            if comparison != "matching":
                unavailable_reason = ("Route zone candidate differs" if comparison == "mismatch"
                                      else "Refresh zone context before playback")
    except (ProgressError, KeyError, TypeError, ValueError) as exc:
        return {action: _blocked(direction, str(exc)) for action, direction in
                (("forward", "forward"), ("reverse", "reverse"), ("resume", None))}

    def assess(cursor, *, new_run):
        if "candidateAdoption" in document and not unavailable_reason:
            from scripts.physical_waypoints import check_candidate_start
            from scripts.movement_controller import Position
            from scripts.waypoint_candidate_adoption import validate_adopted_route
            if not candidate_engine:
                return _summary(cursor, reason="Candidate route requires height-aware continuous movement")
            try:
                validate_adopted_route(document, identity, current_context, cursor.direction)
                if new_run:
                    first = 0 if cursor.direction == "forward" else -1
                    current = Position(*(position[axis] for axis in ("x", "y", "z")))
                    check_candidate_start(current, cursor.remaining_points()[0], cursor.heights[first])
            except (ValueError, KeyError, TypeError) as exc:
                return _summary(cursor, reason=str(exc))
        return _assess(cursor, position, unavailable_reason,
                       approach_start=new_run and approach_start and "candidateAdoption" not in document)

    result = {}
    for direction in ("forward", "reverse"):
        try:
            cursor = RouteProgress(document, direction, identity)
            result[direction] = assess(cursor, new_run=True)
        except (ProgressError, OSError, KeyError, TypeError, ValueError) as exc:
            result[direction] = _blocked(direction, unavailable_reason or str(exc) or "invalid route")

    if checkpoint is None:
        result["resume"] = _blocked(None, "no saved playback progress")
        return result
    try:
        path = Path(checkpoint)
        if not path.is_file():
            result["resume"] = _blocked(None, "no saved playback progress")
        else:
            cursor = RouteProgress.load(path, document, identity)
            validate_checkpoint_scope(document, cursor)
            result["resume"] = assess(cursor, new_run=False)
    except (ProgressError, OSError, KeyError, TypeError, ValueError) as exc:
        result["resume"] = _blocked(None, str(exc) or "saved playback progress is unavailable")
    return result
