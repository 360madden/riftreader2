"""Compare unchanged archived Watch observations to the simulated deck response.

python -B -m scripts.waypoint_deck_observations PATCH_DIR
The output is diagnostic even if every separation test succeeds. No live adapter.
"""
import argparse
from collections import defaultdict, namedtuple
from functools import lru_cache
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import median
import sys

from scripts import waypoint_bridge_course as course, waypoint_bridge_fence as pins
from scripts import waypoint_player_support_1182 as player, waypoint_recorded_support as recorded
from scripts.verify_navigation_sweep import player_support_sweep, read_mesh, sweep
from scripts.waypoint_bridge_contact_calibration import FloorContact
from scripts.waypoint_bridge_contact_cone import HISTORY
from scripts.waypoint_bridge_contact_fit import _read
from scripts.waypoint_bridge_floor import strip_grade
from scripts.waypoint_bridge_gap import ROOTS
from scripts.waypoint_bridge_transition import SHELL, XZ, Y
from scripts.waypoint_deck_response import DeckResponse, ROUNDING_XYZ, ROUNDING_XZ
from scripts.waypoint_surface_profile import floor_sampler

# These tests start with the original recorded feet, never the response band.
CASES = dict(nominal=(0., 0., SHELL), horizontal=(XZ, 0., SHELL), vertical=(0., Y, SHELL),
             both=(XZ, Y, SHELL), bareBoth=(XZ, Y, 0.),
             roundedHorizontal=(math.nextafter(XZ+ROUNDING_XZ, math.inf), ROUNDING_XYZ[1], SHELL))
STRIPS = tuple(pairwise([course.TIP[::2]]+[end for end, _ in course.DETOUR]))
Root = namedtuple("Root", "leg index xyz face strips phase raw low high tangent")


def _strips(x, z):
    """Membership in the padded course rectangles, excluding the extra support reach."""
    for i, ((a, b), (u, v)) in enumerate(STRIPS):
        dx, dz = u-a, v-b
        length = math.hypot(dx, dz)
        along = ((x-a)*dx+(z-b)*dz)/length
        across = ((x-a)*dz-(z-b)*dx)/length
        if -course.PAD <= along <= length+course.PAD and abs(across) <= course.WIDTH:
            yield i


def _phases(events, stamps, points):
    """Classify W call windows. Repeated XZ alone cannot establish rest."""
    windows = []
    for event in events:
        if event["key"].lower() != "w":
            continue
        a, b = (recorded.tick(event[k]) for k in ("callStartedAtUtc", "callCompletedAtUtc"))
        expected = "key-up" if len(windows) % 2 else "key-down"
        if (event["inserted"] is not True or event["phase"] != expected or b < a
                or windows and windows[-1][1] >= a):
            raise ValueError("invalid W event sequence")
        windows.append((a, b))
    if len(windows) % 2 or len(points) != len(stamps):
        raise ValueError("incomplete W evidence")
    for i, stamp in enumerate(stamps):
        t = recorded.tick(stamp)
        if any(a <= t <= b for a, b in windows):
            yield "duringCall"
        elif sum(b < t for _, b in windows) % 2:
            yield "wHeld"
        elif not i:
            yield "outsideWInitial"
        elif points[i][::2] == points[i-1][::2]:
            yield "outsideWRepeatedXZ"
        else:
            yield "outsideWChangedXZ"


def _timing(folder, leg, points):
    # _leg validated the exact receipt reference, identity and sample order.
    # Recheck its digest before reading the additional W event timestamps.
    path = folder/Path(leg["receipt"]["path"]).name
    with path.open("rb") as stream:
        raw = stream.read(recorded.MAX_INPUT_BYTES+1)
    if len(raw) > recorded.MAX_INPUT_BYTES or hashlib.sha256(raw).hexdigest() != leg["receipt"]["sha256"].lower():
        raise ValueError("changed receipt")
    lines = [s for s in raw.decode("utf-8-sig").splitlines() if s.strip()]
    row = recorded._decode(lines[leg["sourceRecord"]-1])
    return list(_phases(row["keySendEvents"], [p["observedAtUtc"] for p in row["path"]], points))


def _heights(rows):
    if not rows:
        return dict(count=0)
    delta = [r.xyz[1]-r.low for r in rows]
    worst = rows[delta.index(min(delta))]
    return dict(count=len(rows), distinctXYZ=len({r.xyz for r in rows}),
                minAboveRaw=min(r.xyz[1]-r.raw for r in rows),
                maxAboveRaw=max(r.xyz[1]-r.raw for r in rows),
                belowResolvedMin=sum(d < 0 for d in delta), aboveResolvedMax=sum(r.xyz[1] > r.high for r in rows),
                outsideWithYStress=sum(r.xyz[1]+Y < r.low or r.xyz[1]-Y > r.high for r in rows),
                minMinusResolvedMin=min(delta), medianMinusResolvedMin=median(delta), maxMinusResolvedMin=max(delta),
                minMinusPlayerTangent=min(r.xyz[1]-r.tangent for r in rows),
                maxMinusPlayerTangent=max(r.xyz[1]-r.tangent for r in rows), lowest=worst._asdict())


def _checks(deck):
    ids, faces = tuple(deck), tuple(deck.values())

    @lru_cache(maxsize=2048)
    def check(p, q):
        result = {}
        for shape, test in (("planner", sweep), ("player1182", player_support_sweep)):
            for case, (h, v, shell) in CASES.items():
                hit = test([p, q], faces, horizontal_error=h, height_error=v,
                           tracking_error=shell, refine_disk=True)
                result[shape, case] = (hit["approximateLowerBound"], hit["positiveSeparationProved"],
                                       ids[hit["weakestBound"]["face"]])
        return result

    return check


def _summary(rows, check, *, inside=False):
    points = [(r, r) for r in rows]
    chords = [(p, q) for p, q in pairwise(rows) if p.leg == q.leg and q.index == p.index+1
              and (not inside or set(p.strips).intersection(q.strips))]

    def bounds(pairs, key):
        gaps, failures, interior = [], 0, 0
        for a, b in pairs:
            gap, clear, face = check(a.xyz, b.xyz)[key]
            gaps.append((gap, a.leg, a.index, b.index, face))
            if not clear:
                failures += 1
                if check(a.xyz, a.xyz)[key][1] and check(b.xyz, b.xyz)[key][1]:
                    interior += 1
        if not gaps:
            return None
        value, name, i, j, face = min(gaps)
        result = dict(unresolved=failures, minBound=value, leg=name, start=i, end=j, face=face)
        if pairs is chords:
            result["unresolvedWithBothEndpointsClear"] = interior
        return result

    def shape(name):
        return {key: dict(points=bounds(points, (name, key)), chords=bounds(chords, (name, key)))
                for key in CASES}

    return dict(heights=_heights(rows), points=len(points), chords=len(chords),
                byTiming={k: _heights([r for r in rows if r.phase == k]) for k in sorted({r.phase for r in rows})},
                planner=shape("planner"), player1182=shape("player1182"))


def review(root):
    history = _read(root/"bridge-replay-01/summary.json", HISTORY)
    saved = _read(root/"historical-support/recorded-02.json", ROOTS)
    model = _read(root/"livecheck-connect-02/west-plaza-model.json", pins.MODEL)
    body, _ = read_mesh(root/"livecheck-archive-02/p0384-body02.obj", pins.MESH)
    evidence = player.review(root)
    capsule = evidence["capsule"]
    if (capsule["radius"] != .25 or capsule["height"] != 2.200000047683716
            or capsule["lowerCenterLocalXYZ"] != [0., .25, 0.]
            or capsule["upperCenterLocalXYZ"] != [0., 1.9500000476837158, 0.]
            or history["movementEligible"] is not False or history["worldInstanceQualified"] is not False
            or model["horizontal"] != XZ or model["vertical"] != Y):
        raise ValueError("unexpected historical evidence")
    if (saved["summarySha256"] != HISTORY or saved["modelSha256"] != pins.MODEL
            or saved["meshSha256"] != pins.MESH or saved["shell"] != SHELL):
        raise ValueError("mismatched historical deck selection")
    floor = [tuple(map(tuple, f)) for f in model["supports"]]
    lookup = {tuple(sorted(f)): i for i, f in enumerate(body)}
    indices = {i: lookup[tuple(sorted(f))] for i, f in enumerate(floor) if tuple(sorted(f)) in lookup}
    deck = {i: body[i] for i in sorted(indices.values())}
    if len(floor) != 930 or not len(indices) == len(deck) == saved["sharedFaces"] == 76:
        raise ValueError("unexpected deck inventory")
    slopes = [strip_grade(floor, set(indices), a, b, width=course.WIDTH+course.REACH,
                          padding=course.PAD+course.REACH)["maximumSlope"] for a, b in STRIPS]
    response = DeckResponse(list(deck.values()), slopes, reach=course.REACH)
    sample, tangent = floor_sampler(floor, offset=0.), FloorContact(deck)
    prepared = recorded._prepare_floor(floor, 0.)
    sources, groups, rows = {}, defaultdict(list), []
    for field in ("legs", "excludedHaltedLegs"):
        halted = field == "excludedHaltedLegs"
        for leg in history[field]:
            name = leg["leg"]
            points, reason = recorded._leg(root.parents[1], leg, halted)
            archived = saved["results"][name]
            cohort = "halted" if halted else leg["status"]
            if (name in sources or leg["identity"]["machine"] != "LEGION" or cohort != archived["cohort"]
                    or archived["identity"] != leg["identity"] or archived["reason"] != reason
                    or archived["sourceRecord"] != leg["sourceRecord"]
                    or archived["sourceSha256"] != leg["receipt"]["sha256"].upper()):
                raise ValueError("historical leg mismatch")
            phases = _timing(root.parents[1], leg, points)
            expected = [(i, prediction[0]) for i, p in enumerate(points)
                        if (prediction := recorded._prediction(p, prepared, indices)) is not None]
            if expected != [(s["index"], s["supportFace"]) for s in archived["samples"]]:
                raise ValueError("changed deck membership")
            selected = []
            for item in archived["samples"]:
                i = item["index"]
                if points[i] != item["xyz"] or item["supportFace"] not in deck:
                    raise ValueError("historical root mismatch")
                x, _, z = points[i]
                raw = sample(x, z)
                # Evaluate the monotone map at both extremes of the original
                # proposal band. Never project an observation onto the deck.
                low = response.apply(x, raw, raw+response.low)
                high = response.apply(x, raw, raw+response.low+2*response.half_band)
                target, _, _ = tangent(x, z, radius=capsule["radius"], margin=SHELL)
                selected.append(Root(name, i, tuple(points[i]), item["supportFace"], tuple(_strips(x, z)),
                                     phases[i], raw, low, high, target))
            sources[name] = dict(cohort=cohort, excludedHalted=halted, reason=reason, identity=leg["identity"],
                                 sourceSha256=archived["sourceSha256"], sourceRecord=leg["sourceRecord"],
                                 sampleCount=len(points), heights=_heights(selected))
            groups[cohort].extend(selected)
            rows.extend(selected)
    if not rows or sources.keys() != saved["results"].keys():
        raise ValueError("incomplete historical inventory")
    check = _checks(deck)
    return dict(schema="rr2.deck-observations/1", **pins.FLAGS, contactResponseVerified=False,
                modelSha256=pins.MODEL, meshSha256=pins.MESH, historySha256=HISTORY, selectionSha256=ROOTS,
                playerEvidence=evidence["reportSha256"], playerBuild=evidence["executableSha256"],
                deckFaces=list(deck), stripSlopes=slopes, paddedWidth=course.WIDTH, padding=course.PAD,
                responseOffset=response.offset, maximumRise=response.maximum_rise,
                cases={k: dict(horizontal=h, vertical=v, shell=s) for k, (h, v, s) in CASES.items()},
                sources=sources, total=_summary(rows, check),
                cohorts={k: _summary(group, check) for k, group in groups.items()},
                inPaddedStrips=_summary([r for r in rows if r.strips], check, inside=True),
                extrapolatedHeights=_heights([r for r in rows if not r.strips]),
                scope="Archived 1179 observations versus simulated support and separate 1182 geometry. "
                      "Heights outside the padded strips extrapolate the response. W timing uses historical "
                      "UTC call windows only. Added errors stress unchanged observations. Chords join only "
                      "consecutive deck samples within one leg. Unresolved separation does not prove impact. "
                      "No physical response, obstacle clearance or movement authority.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    try:
        print(json.dumps(review(parser.parse_args(argv).root), allow_nan=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, AttributeError, ArithmeticError, KeyError, IndexError) as exc:
        print(f"Invalid deck evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
