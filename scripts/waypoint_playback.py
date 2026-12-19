"""Record and explicitly replay routes through the existing bounded runner."""
from dataclasses import asdict
from pathlib import Path
import math

from scripts.waypoint_recording import RouteRecorder
from scripts.waypoint_limits import MAX_ROUTE_DISTANCE
from scripts.waypoint_progress import RouteProgress, ProgressError, _position


MAX_START_APPROACH_DISTANCE = 20.0
MAX_START_APPROACH_HEIGHT_DELTA = 1.5


def assess_start_approach(cursor, position):
    """Assess a fresh Play start without changing or saving the route cursor."""
    if cursor.start is not None or cursor.next_index != 0:
        raise ProgressError("Start approach requires a new playback cursor")
    pos = _position(position)
    points = cursor.remaining_points()
    _, x, z = points[0]
    y = cursor.heights[0 if cursor.direction == "forward" else -1] if cursor.heights else None
    distance = math.hypot(pos["x"] - x, pos["z"] - z)
    required = distance > .30 + 1e-9
    if required:
        if distance > MAX_START_APPROACH_DISTANCE:
            raise ProgressError(f"Route start is {distance:.2f}u away; approach limit is {MAX_START_APPROACH_DISTANCE:g}u")
        if y is not None and ("y" not in pos or abs(pos["y"] - y) > MAX_START_APPROACH_HEIGHT_DELTA):
            raise ProgressError("Route start approach is on a different or unknown current height")
    elif y is not None and ("y" not in pos or abs(pos["y"] - y) > 1.0):
        raise ProgressError("position is on a different height")
    remaining = distance + sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(points, points[1:]))
    if remaining > MAX_ROUTE_DISTANCE:
        raise ProgressError(f"Remaining route including approach exceeds {MAX_ROUTE_DISTANCE:g} world units")
    return {"required": required, "distance": distance, "goalHeight": y, "remainingDistance": remaining}


class RecordingAdapter:
    def __init__(self, adapter, recorder):
        self.adapter, self.recorder, self.latest = adapter, recorder, None

    def __getattr__(self, name):
        return getattr(self.adapter, name)

    def read(self, **kwargs):
        snapshot = self.adapter.read(**kwargs)
        self.recorder.observe(snapshot)
        self.latest = snapshot
        return snapshot


def teach_route(adapter, points, stop, emit, *, runner, face_waypoints=True):
    recorder = RouteRecorder(adapter.binding)
    wrapped = RecordingAdapter(adapter, recorder)

    def progress(event):
        if event["status"] in ("leg", "arrived", "segment-arrived", "turning") and wrapped.latest is not None:
            recorder.observe(wrapped.latest, boundary=True)
        emit(dict(event, recordingProgress=recorder.progress))

    legs = runner(wrapped, points, stop, progress, face_waypoints=face_waypoints)
    return legs, recorder.finish(raw_output_dir=Path(__file__).resolve().parents[1] / "artifacts" / "waypoint-recordings")


def validate_playback_document(document, identity):
    """Share saved evidence admission between read-only readiness and execution."""
    if not isinstance(document, dict):
        raise ProgressError("route document must be an object")
    from scripts.waypoint_candidate_adoption import reject_review_route
    try:
        reject_review_route(document)
    except ValueError as exc:
        raise ProgressError(str(exc)) from exc
    if not isinstance(identity, dict) or not all(isinstance(identity.get(key), str) and identity[key]
            for key in ("machine", "gameBuildSha256", "unitKey")):
        raise ProgressError("identity requires machine, build and player")
    if document.get("routeContext") is not None:
        from scripts.waypoint_route_library import normalize_context
        try:
            target = normalize_context(document["routeContext"]).get("target")
        except ValueError as exc:
            raise ProgressError(str(exc)) from exc
        if target is not None and (
                target["hostName"].casefold() != identity["machine"].casefold()
                or target["executableSha256"].casefold() != identity["gameBuildSha256"].casefold()):
            raise ProgressError("Route context belongs to another host or build")
    recording = document.get("recording")
    if recording is not None:
        if not isinstance(recording, dict) or recording.get("complete") is not True:
            raise ProgressError("Recording is incomplete")
        recorded_identity = recording.get("identity", {})
        if not isinstance(recorded_identity, dict):
            raise ProgressError("Recording identity is invalid")
        recorded_identity = recorded_identity.get("runtimeIdentity", recorded_identity)
        if not isinstance(recorded_identity, dict):
            raise ProgressError("Recording identity is invalid")
        if any(str(recorded_identity.get(k, "")).casefold() != str(identity[k]).casefold()
               for k in ("machine", "gameBuildSha256", "unitKey")):
            raise ProgressError("Recording belongs to another host, build or player")
    if "pointMeasurements" in document:
        from scripts.waypoint_measurements import document_measurements
        raw = document["pointMeasurements"]
        points = document.get("waypoints")
        if not isinstance(raw, list) or not isinstance(points, list) or len(raw) != len(points):
            raise ProgressError("Invalid waypoint measurement list")
        # A recording would cause document_measurements to synthesize receipts
        # instead of validating the independent receipts supplied with the route.
        measured = document_measurements({"waypoints": points, "heights": document.get("heights"),
                                          "pointMeasurements": raw})
        if len(measured) != len(raw):
            raise ProgressError("Invalid waypoint measurement list")
        for original, receipt in zip(raw, measured):
            if original is None:
                continue  # Existing manually entered points retain unknown height.
            if receipt is None:
                raise ProgressError("Invalid waypoint measurement")
            observed_identity = receipt["identity"]
            observed_identity = observed_identity.get("runtimeIdentity", observed_identity)
            if any(str(observed_identity.get(k, "")).casefold() != str(identity[k]).casefold()
                   for k in ("machine", "gameBuildSha256", "unitKey")):
                raise ProgressError("Measured waypoint belongs to another host, build or player")


def validate_checkpoint_scope(document, cursor):
    # The route hash covers the ordered geometry, not all the metadata.
    # A clean caller document must not override a saved review prohibition.
    validate_playback_document(cursor.document, cursor.identity)
    if document.get("candidateAdoption") != cursor.document.get("candidateAdoption"):
        raise ProgressError("Candidate route checkpoint belongs to a different adoption scope")


def play_route(adapter, document, stop, emit, *, runner, checkpoint,
               direction="forward", resume=False, face_waypoints=True,
               height_aware=False, approach_start=False, pass_through=False, arrival_bounds=None):
    # Bounded pulse replay is opt-in. Native continuous passage has its own
    # receipt protocol and cannot consume these per-pulse limits.
    radial = vertical = 0.
    if arrival_bounds is not None:
        from scripts.physical_waypoints import ArrivalBounds
        if not isinstance(arrival_bounds, ArrivalBounds) or not height_aware or pass_through:
            raise ProgressError("Arrival bounds require height-aware pulse playback")
        radial, vertical = arrival_bounds.horizontal_error, arrival_bounds.height_error
    identity = adapter.binding["runtimeIdentity"]
    validate_playback_document(document, identity)
    adopted = "candidateAdoption" in document
    if adopted and not (height_aware and pass_through):
        raise ProgressError("Candidate route requires height-aware continuous movement")
    cursor = (RouteProgress.load(checkpoint, document, identity) if resume else
              RouteProgress(document, direction, identity))
    if resume:
        validate_checkpoint_scope(document, cursor)
    if cursor.direction != direction:
        raise ProgressError("Resume direction does not match saved progress")
    if cursor.next_index >= len(cursor.ordered_points):
        raise ProgressError("route already complete")

    approach = None
    initial_index = cursor.next_index
    observed_next = initial_index

    def enter(position):
        nonlocal approach
        if adopted:
            from scripts.physical_waypoints import admit_candidate_route, check_candidate_start
            admit_candidate_route(adapter, document, direction)
            if not resume:
                first = 0 if direction == "forward" else -1
                check_candidate_start(position, cursor.remaining_points()[0], cursor.heights[first])
        actual = asdict(position)
        if approach_start and not resume and not adopted:
            assessment = assess_start_approach(cursor, actual)
            if assessment["required"]:
                approach = assessment
                emit({"status": "approaching-route", "name": cursor.remaining_points()[0][0],
                      "position": actual, "approachDistance": approach["distance"],
                      "nextWaypoint": 0, "waypointCount": len(cursor.ordered_points)})
                return
        cursor.begin(actual)
        cursor.save(checkpoint)

    def progress(event):
        nonlocal approach, observed_next
        # This is observational only: unavailable/off-leg poses do not alter
        # the cursor, admission, or the runner's release checks.
        event = dict(event)
        event.pop("routeProgress", None)
        event.pop("observedProgress", None)
        if event["status"] != "route-progress" and cursor.start is not None and isinstance(event.get("position"), dict):
            try:
                event["routeProgress"] = cursor.locate(event["position"])
            except ProgressError:
                pass
        if event["status"] == "route-progress":
            index = event.get("index")
            if type(index) is not int or not 0 <= index < len(cursor.ordered_points)-initial_index:
                raise ProgressError("Observed route progress index is invalid")
            ordered_index = initial_index + index
            observed_next = max(observed_next, cursor.next_index)
            # Only contiguous native guide reports are useful for display; they
            # are provisional until the runner verifies release and passage.
            view = cursor.route_view
            point = view[ordered_index]
            try:
                pos = _position(event.get("position"))
                valid = (ordered_index == observed_next and not point["effectiveStop"]
                         and event.get("name") == point["name"]
                         and math.hypot(pos["x"] - point["x"], pos["z"] - point["z"]) <= .50 + 1e-9
                         and (point["y"] is None or ("y" in pos and abs(pos["y"] - point["y"]) <= 1.0)))
            except ProgressError:
                valid = False
            if valid:
                event["observedProgress"] = {"waypointIndex": ordered_index,
                    "distanceAlong": point["distanceAlong"],
                    "remainingDistance": view[-1]["distanceAlong"] - point["distanceAlong"],
                    "trusted": False}
                observed_next += 1
            emit(dict(event, observedWaypoint=ordered_index+1,
                      nextWaypoint=cursor.next_index, waypointCount=len(cursor.ordered_points)))
            return
        passed = event["status"] == "passed"
        if event["status"] == "arrived" or passed:
            if passed and (not pass_through or event.get("passageVerified") is not True
                           or event.get("releaseSucceeded") is not True
                           or event.get("desktopInputsDown") != []):
                raise ProgressError("Route guide passage is unverified")
            # Guide indices refer to the current runner invocation. At
            # coincident waypoints a repeated receipt can match XYZ and label.
            if passed and "index" in event and (
                    type(event["index"]) is not int or event["index"] != cursor.next_index - initial_index):
                raise ProgressError("Passage index does not match the route cursor")
            if cursor.next_index >= len(cursor.points):
                raise ProgressError("Unexpected receipt after the final waypoint")
            expected = cursor.remaining_points()[0]
            goal = _position(event.get("goal"))
            if (event.get("name"), goal["x"], goal["z"]) != expected:
                raise ProgressError("Runner arrival does not match the route cursor")
            actual = _position(event.get("position"))
            if math.hypot(actual["x"]-expected[1], actual["z"]-expected[2]) + radial > (.50 if passed else .30) + 1e-9:
                raise ProgressError("Settled position is outside the waypoint arrival radius")
            heights = document.get("heights")
            if heights is not None:
                original_index = (cursor.next_index if direction == "forward" else
                                  len(cursor.ordered_points)-1-cursor.next_index)
                y = heights[original_index]
                limit = .50 if arrival_bounds is not None else 1.
                if y is not None and ("y" not in actual or abs(actual["y"]-y) + vertical > limit + 1e-9):
                    raise ProgressError("Settled waypoint is on a different height")
            # Pulse and continuous runners use different receipts. Every
            # supplied release claim must agree before saving any arrival.
            pulse = "allPulsesReleased" in event
            native = "releaseSucceeded" in event or "desktopInputsDown" in event
            if (not (pulse or native) or (pulse and event["allPulsesReleased"] is not True)
                    or (native and (event.get("releaseSucceeded") is not True
                                    or event.get("desktopInputsDown") != []))):
                raise ProgressError("Waypoint input release is unverified")
            if approach is not None:
                if stop.is_set() and not passed:
                    from scripts.physical_waypoints import Stopped
                    raise Stopped("Stopped before route start approach was confirmed")
                cursor.begin(actual, pass_through=passed)
            if passed:
                cursor.confirm_passage(cursor.next_index, expected, actual)
            else:
                cursor.confirm_arrival(cursor.next_index, expected)
            cursor.save(checkpoint)
            if approach is not None:
                emit(dict(event, status="route-approach-complete", approachDistance=approach["distance"],
                          nextWaypoint=cursor.next_index, waypointCount=len(cursor.ordered_points)))
                approach = None
        emit(dict(event, nextWaypoint=cursor.next_index, waypointCount=len(cursor.ordered_points)))

    options = {"face_waypoints": face_waypoints, "entry_check": enter}
    if arrival_bounds is not None:
        options.update(arrival_bounds=arrival_bounds, resumed_alignment=bool(resume and face_waypoints))
    if pass_through:
        kinds = cursor.kinds if direction == "forward" else list(reversed(cursor.kinds))
        options["point_kinds"] = kinds[cursor.next_index:]
    if height_aware:
        ordered_heights = (cursor.heights if direction == "forward" else
                           list(reversed(cursor.heights))) if cursor.heights is not None else (
                           [None] * len(cursor.ordered_points))
        options["goal_heights"] = ordered_heights[cursor.next_index:]
    legs = runner(adapter, cursor.remaining_points(), stop, progress, **options)
    return legs, cursor
