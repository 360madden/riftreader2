"""Compare recorded continuous-movement samples to a pinned deck model offline.

Historical export, withheld and halted legs remain separate. A recorded Y
already includes its residual from the model. Extra XZ/Y budgets applied to
these observations are stress tests, not inferred measurement uncertainties.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.export_continuous_route import MAX_INPUT_BYTES, _decode, _identity
from scripts.physical_rift import _utc_tick_order_key as tick
from scripts.waypoint_navigation_candidate import MAX_CANDIDATE_BYTES, _read_document
from scripts.waypoint_support_margin import _key, _offline, endpoint_example, read_mesh, sweep_track
from scripts.waypoint_surface_profile import _foot_height, _point, _prepare_floor, _span


def _leg(folder, record, halted):
    source = record["receipt"]
    match = re.fullmatch(r"artifacts/(waypoint-input-[0-9a-f]{32}\.jsonl)", source["path"])
    if not match:
        raise ValueError("invalid receipt reference")
    path = folder / match[1]
    if not path.is_file() or path.is_symlink() or path.resolve().parent != folder.resolve():
        raise ValueError("invalid receipt path")
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES+1)
    if len(raw) > MAX_INPUT_BYTES or hashlib.sha256(raw).hexdigest() != source["sha256"].lower():
        raise ValueError("oversized or mismatched receipt")
    lines = [line for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
    n = record["sourceRecord"]
    if type(n) is not int or not 1 <= n <= len(lines):
        raise ValueError("invalid receipt record")
    row = _decode(lines[n-1])
    if _identity(row) != record["identity"] or row["kind"] != "native-continuous-move":
        raise ValueError("receipt identity mismatch")
    if (row["status"] != ("halted" if halted else "arrived") or row["inputSent"] is not True
            or row["releaseSucceeded"] is not True or row["desktopInputsDown"] != []
            or row["pathTruncated"] is not False or not isinstance(row["path"], list)
            or type(row["readCount"]) is not int or type(record["sampleCount"]) is not int
            or not 2 <= len(row["path"]) == row["readCount"] == record["sampleCount"]):
        raise ValueError("incomplete or unreleased leg")
    samples = row["path"]
    points = [[s[k] for k in "xyz"] for s in samples]
    times = [tick(s["observedAtUtc"]) for s in samples]
    if (any(a > b for a, b in zip(times, times[1:]))
            or samples[0]["observedAtUtc"] != record["startedAtUtc"]
            or samples[-1]["observedAtUtc"] != record["endedAtUtc"]
            or points[0] != record["startXYZ"] or points[-1] != record["endXYZ"]):
        raise ValueError("leg time or endpoint mismatch")
    return points, row.get("reason")


def _prediction(point, floor, indices):
    """Select by upper surface at XZ without using observed Y to pick a face."""
    p = _point(point)
    hits = []
    for left, right, near, far, i, face in floor:
        if left <= p[0] <= right and near <= p[2] <= far:
            hit = _span(p, p, face, i)
            if hit:
                hits.append(hit)
    if not hits:
        return None
    top = max(h[2] for h in hits)
    upper = [h for h in hits if h[2] == top]
    if any(h[4] not in indices or 3*h[5] > 1 for h in upper):
        return None
    chosen = max(upper, key=lambda h: h[5])
    return indices[chosen[4]], _foot_height(top, .06, chosen[5], True)


def _evaluate(points, floor, indices, deck, shell, budgets):
    observations = []
    faces = list(deck.values())
    ids = list(deck)

    def gap(path, h, v):
        result = sweep_track(path, faces, horizontal_error=h, height_error=v,
                             tracking_error=shell)
        bound = result["weakestBound"]
        return dict(lower=result["approximateLowerBound"], positive=result["positiveSeparationProved"],
                    face=ids[bound["face"]], segment=bound["segment"])

    for i, point in enumerate(points):
        prediction = _prediction(point, floor, indices)
        if prediction is None:
            continue
        face, y = prediction
        model = [point[0], y, point[2]]
        cases = {}
        for label, (h, v) in budgets.items():
            test = gap([point, point], h, v)
            if not test["positive"]:
                test["example"] = endpoint_example(point, deck[test["face"]], h, v, shell)
            cases[label] = test
        # Grade uses only neighboring modeled elevations. A gap in support or
        # repeated XZ cannot establish uphill/downhill motion.
        grade = None
        if observations and observations[-1]["index"] == i-1:
            previous = observations[-1]
            dx = math.dist(point[::2], previous["xyz"][::2])
            if dx:
                grade = (y-previous["predictedY"]) / dx
        observations.append(dict(index=i, xyz=point, supportFace=face, predictedY=y,
                                 incomingModeledGrade=grade,
                                 observedMinusPredictedY=point[1]-y,
                                 modelAtSameXZ=gap([model, model], 0, 0), stress=cases))
    return dict(samples=observations, omittedSamples=len(points)-len(observations),
                withinLegChords={label: gap(points, h, v) for label, (h, v) in budgets.items()}
                if observations else None)


def review(summary, model, mesh, receipt_dir, *, summary_sha256, model_sha256, mesh_sha256, shell):
    history, digest = _read_document(summary, MAX_CANDIDATE_BYTES)
    guide, model_hash = _read_document(model, MAX_CANDIDATE_BYTES)
    if digest != summary_sha256.upper() or model_hash != model_sha256.upper():
        raise ValueError("summary or model hash mismatch")
    if (not _offline(guide) or guide["offset"] != .06 or guide["slopeAdjusted"] is not True
            or history["movementEligible"] is not False or history["worldInstanceQualified"] is not False
            or type(shell) not in (float, int) or not 0 <= shell <= 1):
        raise ValueError("invalid historical review")
    triangles, mesh_hash = read_mesh(mesh, mesh_sha256)
    lookup = {_key(f): i for i, f in enumerate(triangles)}
    floor = _prepare_floor(guide["supports"], .06)
    indices = {}
    for i, face in enumerate(guide["supports"]):
        key = _key(map(tuple, face))
        if key in lookup:
            indices[i] = lookup[key]
    if not indices:
        raise ValueError("no shared support triangles")
    deck = {i: triangles[i] for i in sorted(set(indices.values()))}
    xz, y = guide["horizontal"], guide["vertical"]
    if any(type(e) not in (int, float) or not 0 < e <= 1 for e in (xz, y)):
        raise ValueError("invalid stress budgets")
    cases = dict(nominal=(0, 0), horizontal=(xz, 0), vertical=(0, y), both=(xz, y))
    seen, results = set(), {}
    for field in ("legs", "excludedHaltedLegs"):
        halted = field == "excludedHaltedLegs"
        for entry in history[field]:
            points, reason = _leg(Path(receipt_dir), entry, halted)
            key = entry["receipt"]["sha256"].upper(), entry["sourceRecord"]
            name = entry["leg"]
            if key in seen or name in results:
                raise ValueError("duplicate leg")
            seen.add(key)
            cohort = "halted" if halted else entry["status"]
            if not halted:
                expected = "offline-historical-export" if entry["zoneEvidence"] else "withheld-without-zone-context"
                if cohort != expected:
                    raise ValueError("inconsistent historical cohort")
            results[name] = dict(identity=entry["identity"], cohort=cohort, reason=reason,
                                 sourceSha256=key[0], sourceRecord=key[1], sampleCount=len(points),
                                 **_evaluate(points, floor, indices, deck, shell, cases))
    if not results:
        raise ValueError("empty history")
    return dict(schema="rr2.recorded-support/1", summarySha256=digest, modelSha256=model_hash,
                meshSha256=mesh_hash, shell=shell, stressXZandY=cases, sharedFaces=len(deck),
                results=results, STOP=True, inputSent=False, executionEligible=False,
                navigationQualified=False, worldCollisionVerified=False,
                scope="Shallow shared upper surfaces only. Cohorts from the pinned summary, no new zone proof. "
                      "Chords are modeled between observations. Stress cases add error to measured points. "
                      "No measured contact, physical margin estimate or movement qualification.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("summary", "model", "mesh"):
        parser.add_argument(name, type=Path)
        parser.add_argument("--"+name+"-sha256", required=True)
    parser.add_argument("--receipt-dir", type=Path, required=True)
    parser.add_argument("--shell", type=float, required=True)
    try:
        report = review(**vars(parser.parse_args(argv)))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError, OverflowError) as exc:
        print(f"Invalid recorded support evidence: {exc}", file=sys.stderr)
        return 2
    return 0 if any(leg["samples"] for leg in report["results"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
