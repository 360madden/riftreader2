"""Find one surveyed lane from an observed LEGION position, stopping before the bridge.

python -B -m scripts.waypoint_watch_checkpoint PATCH_DIR --at X Y Z
    [--interior | --reacquire] [--seam-detour | --west-bypass]

The first West connector starts at the last surveyed leg 22 station. The
western bypass continues south before turning west. Matching a lane is spatial
evidence only. Never infer prior progress or resume a run.
Use --interior only for a new review from strictly inside a single lane.
Use --reacquire to distinguish a full anchor disk from a strict interior.
"""
import argparse
import json
import math
from pathlib import Path

from scripts import waypoint_watch_approach as route, waypoint_west_reference as west
from scripts.movement_controller import Position, planar_distance
from scripts.physical_position_terrain import OFFSET
from scripts.verify_navigation_sweep import read_mesh
from scripts.waypoint_bridge_fence import CENTER_LIMIT
from scripts.waypoint_grade_pulse import grade_pulse_limit
from scripts.waypoint_local_course import ARRIVAL, LATERAL, LIMITS, PADDING, RADIAL
from scripts.waypoint_surface_profile import floor_sampler
from scripts.waypoint_terrain_feedback import TerrainFeedback


ZONE = "z0000000CB7B53FD7"
WEST = ((7164.19189453125, 871.7759542061906, 3076.02041015625),
        (7164.19189453125, 871.7919442825569, 3074.45), route.START)
WEST_MODELS = ("2497D3A603E11B93239F1D80695AB2678557CFF9A45488E780000D922CF05B7C",
               "7352D886AD26DF6E9F24B873010900533F77139B19BE1259949B0110394677DB")
# Projection of the 29 independently rebuilt static guides. Only these six
# geometric fields are used. No report or cached clearance is read at runtime.
GEOMETRY = "ED6BEFCE50014F0C76CE00571E4E6F89ACAEA44FEFD08AB5DB8BD97AAE0B2E11"
DETOUR_GEOMETRY = "57AB24151166798C96143182BA775D50CBB7CC06BBA3B859E6C45526D1CFA916"
# In order from replace_seam(_west(...)), excluding West and the final flat
# which already have individual pins. Rebuild only the selected model.
DETOUR_MODELS = (
    "86D0068E0A127EF3F931B26182340F421E564DAA30301E9126085BFC7624C4C6",
    "DFED88F8B3AC351520EFED74B73C941786AE4B1A233C2B8DCE8697501EF1F1B6",
    "7CF820DF27C87AA96FEDDE9B4A8A26BAB768E92A471B6BE0B06C73B95EDB39B3",
    "F7319792EC8FF6316DEA99C121A5FB997FB1CE7379C7FCCB2B3E54004F4C48D7",
    "B20E577BFB053A1AE14F02AB0AF52D8EDF8B3BB3B40636411EAE0037065A8908",
    "D386E89751B16A5F2AB08CBA4EB3C00B4F1D2700BD3928774EA90C6EC9969A63",
    "262C9A9F7170E80A76A61515D7F7CF9808F3BF26FE3D03DC5D4CF81B8BAA5DC6",
    "9E00B329A70735D6F309ED1F3FF6459CB975372B5D82ABF0DBDE236F48167477",
    "8D23BC79DC7238478B62A6E38E776BB8F5EB531C5525CFFAA44BED5043480191",
    "5A0795E1864E815D2EF1E155D7B278ECA2A936DDC88C2EE0C31FDD56F012B3B6",
    "4DDC74212AC67E703F93427DE2835886DB8F851A2D1B37ABA73A1CDC6D494F7F",
    "606BB02EF0D490BEB92E920D0EB32A831C7F8D2AE3627E9D85B795AA45EC4E8E",
    "C97FD57349228F59EDA17D29EEF29DEE89D84077DC8B67B746DC87EBE218089A",
    "5E72106B3A1A5E728A4C8A1B5A92E140B7E67FAD8F8BA1C5D92D17168203517D",
    "5919BFFD2CAB20B8C71695AA442A0F2D8C27FBC88258A9CCD2E653E8F1E513A2",
    "1B93D4877CE9DB938682B68CF05DC6608F1E22B0004AE882EF06F0A5FC125550",
    "D2442A047264C77E4D02BB9BF3FB7256179D09B4B0649A9B4A3CFF3CCC742EC5",
    "48EED35C547F9007038CB6C7A41121CA488B59D50D3F86279B530C37A909F59C",
    "F785C1BADF376817FFEA55915D0593E40129F0E18BA308110B9A7BDC9FB31472",
    "772BA07735C6376E9C8E6599D46F532F11ED51C7C92115DE51E905E959AC4334",
    "1E2C4817C2BE6CD4B03079F54F7DA8D66AE215E1B5C43418A0D4FCB04780332F",
    "04F7E382140DEDB2D3A7B1A1C7461626A0148DD2937B58AF2E2734313A2D6FDA",
    "C23C6621B0C1BE4EE879B7EBF623B263B182CA8EF996CFA3E948D7E462CE6679",
    "6D4AF08B60A60D39C58BD3C61F02B08667A398B47E66A2F487384D9BFAC3CEFD",
    "F27625ADCF0DBC5A992D7A59612FF871DCE7516523B38730F2752839FF465832",
    "B20C664E25B740C791875E21C8874207FE59E9F02AEAA509C4BC9E07DBB31599",
    "B964A3DBBAD03C4E0F669214C67D3EDA3D2D6CF78BAA162FD4B1642605D9C9AB",
    "368B6D477246BB5E7460B4695B516617EC2EC8BAB935895D74C22BA6FDAEC25A",
    "E8DCA5B9FCF1E4A4CE1ED819DB79751108A4D12AD0566A9E1EB0A24B99878F42",
)
# The bypass replaces West 2 and the seam. Indices are scoped to their mode so
# Watch 12..30 retain their original identities, including the final fence.
BYPASS_GEOMETRY = "4B8ECBCAF7F04E2D60DB7FF3EE48F415BB131872AFE2217890A2EB4D51A64A33"
BYPASS_MODELS = (
    "352D2247FC78CC4BECA86B276825481251ECAB0C4A5488D521E5604C24AFA9AD",
    "177C84E6BF1344F1A50F8B67DE5A24DD192C9AD292BB107BBC2D26771CB13270",
    "2DCB4CAB4598FDA8DF63E49F4622D6C99F60FDA2A06F090AC85F30199FF3E6CE",
    "B8AE50B30E3C77E30E9A5D8A87B71712B2057E17DE01ABF1B8F380F84D02F956",
    "D64760B12D2D2161799C98BAD5EA8A105B78FD2DF7BBCABCB8F83DFD9DB34D4D",
    "921A6382823F8628F2DA453F477B1199B92A845A2A7938708DB17FB462BC7A37",
    "6D24A866B71A6D120B49459F43ADF64CE33FC577F60A211DF4E259CBD9DD4B9B",
    "C954304917EE24D9084D8BB45F17788088FA9B7D96A58E5DEB2E74E1DBD664CE",
    "383CDD56C602B0329420A3A8557B0EFCF77A6E44ED744A0D2B37FCC64525F51C",
    "E9D3BE67DA0814534E937E2B9A56252833C1C7FF681F3FEE66AD8A4890C4B2C8",
    "077C3E4DF6204C02BA325FEC618E98F1122CCB488A96FC322F3AB9049D4D2A94",
    "033551A40943418C6AC62D9FE6DEC85636CF4E5FF9DF77298050E212FC6131FE",
    "ABB9ED3400A3184D0C1B0857E81E1AD7B8B5AC27650F190E7165F3A7787C96BF",
    "267F030F1BC4FE7162FA235B10EB728929E1080194C32CCDBE0633F73CE73D7B",
    "B7614D24FD40E2E0619075F24FE9E7A60D02F1A4E82F3694DE8E9BE8DA7C1857",
    "9A46B51EEE3E8437959194D8D76B4A654760450DE946C93CDB11A97DAE94E879",
)
TIP = (route.END[0]+2., route.END[1], route.END[2])
FOOT_MODEL = "6AA8A54E21F2257119CC0EFE2B984234F1514D26D5498B0C53CABB12528F6962"
FIELDS = ("index", "origin", "goalXYZ", "bearing", "distanceXZ", "mode")


def _last_flat():
    return dict(mode="watch", index=30, origin=list(route.END), goalXYZ=list(TIP),
                bearing=90., distanceXZ=2.)


def _direction(origin, x, z, count):
    dx, dz = x-origin[0], z-origin[2]
    return math.degrees(math.atan2(dx, dz)), math.hypot(dx, dz)/count


def _variant(seam_detour, west_bypass):
    if type(seam_detour) is not bool or type(west_bypass) is not bool:
        raise ValueError("expected boolean seam options")
    if seam_detour and west_bypass:
        raise ValueError("choose one Watch seam variant")
    if west_bypass:
        from scripts import waypoint_wide_seam as wide
        if (route._digest(BYPASS_MODELS) != wide.MODELS
                or route._digest(DETOUR_MODELS[11:]) != route.WATCH_MODELS):
            raise ValueError("changed West bypass pins")


def _bypass(root):
    """Reproduce wide_seam._legs endpoint arithmetic without building 16 guards."""
    from scripts import waypoint_wide_seam as wide
    mesh, _ = read_mesh(root/wide.FLOOR, route.seam.WIDE_FLOOR)
    sample = floor_sampler(mesh, offset=OFFSET, slope_adjusted=True)
    guides = []
    origin = list(WEST[1])
    for u, v in wide.targets():
        angle, length = _direction(origin, u, v, 1)
        goal = [u, sample(u, v), v]
        guides.append(dict(mode="seam", index=len(guides)+1, origin=origin, goalXYZ=goal,
                           bearing=angle, distanceXZ=length))
        origin = goal
    if len(guides) != 16 or tuple(origin) != route.HANDOFF or route._digest(guides) != BYPASS_GEOMETRY:
        raise ValueError("changed West bypass geometry")
    return guides


def checkpoints(root, *, seam_detour=False, west_bypass=False):
    """Reconstruct geometry cheaply. This alone does not check any obstacles."""
    _variant(seam_detour, west_bypass)
    seam_legs = route.SEAM_LEGS
    if seam_detour:
        from scripts import waypoint_seam_detour as detour
        seam_legs = seam_legs[:2] + tuple((x, z, 1) for x, z in detour.TARGETS)
        if (route._digest(DETOUR_MODELS[:11]) != detour.MODELS
                or route._digest(DETOUR_MODELS[11:]) != route.WATCH_MODELS):
            raise ValueError("changed alternate Watch pins")
    root = Path(root)
    guides = []
    origin = list(route.START)
    for mode, pin, legs in (("seam", route.seam.FLOOR, seam_legs),
                            ("watch", route.watch.FLOOR, route.WATCH_LEGS)):
        mesh, _ = read_mesh(root/f"{mode}-01/terrain.obj", pin)
        sample = floor_sampler(mesh, offset=OFFSET, slope_adjusted=True)
        for x, z, count in legs:
            angle, length = _direction(origin, x, z, count)
            radians = math.radians(angle)
            for _ in range(count):
                a, b = origin[0]+length*math.sin(radians), origin[2]+length*math.cos(radians)
                goal = [a, sample(a, b), b]
                guides.append(dict(mode=mode, index=len(guides)+1, origin=origin, goalXYZ=goal,
                                   bearing=angle, distanceXZ=length))
                origin = goal
    if route._digest(guides) != (DETOUR_GEOMETRY if seam_detour else GEOMETRY) or tuple(origin) != route.END:
        raise ValueError("changed Watch course geometry")
    west_points = WEST[:2] if west_bypass else WEST
    if west_bypass:
        bypass = _bypass(root)
        if bypass[0]["origin"] != list(west_points[-1]) or bypass[-1]["goalXYZ"] != guides[11]["origin"]:
            raise ValueError("changed West bypass joins")
        guides[:11] = bypass
    # Only this additional flat guide refines the coarse approach box.
    guides.append(_last_flat())
    connectors = []
    for index, (p, q) in enumerate(zip(west_points, west_points[1:]), 1):
        angle, length = _direction(p, q[0], q[2], 1)
        connectors.append(dict(mode="west", index=index, origin=list(p), goalXYZ=list(q),
                               bearing=angle, distanceXZ=length))
    return connectors+guides


def _check_position(position):
    if not isinstance(position, Position) or any(type(v) not in (int, float) or not math.isfinite(v)
                                                for v in (position.x, position.y, position.z)):
        raise ValueError("invalid checkpoint position")


def _project(row, position):
    start, end = Position(*row["origin"]), Position(*row["goalXYZ"])
    _check_position(start)
    _check_position(end)
    length, bearing = row["distanceXZ"], row["bearing"]
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in (length, bearing)) or length <= 0:
        raise ValueError("invalid Watch lane")
    angle = math.radians(bearing)
    s, c = math.sin(angle), math.cos(angle)
    if not math.hypot(end.x-start.x-length*s, end.z-start.z-length*c) <= 1e-8:
        raise ValueError("inconsistent Watch lane")
    dx, dz = position.x-start.x, position.z-start.z
    along, lateral = s*dx+c*dz, c*dx-s*dz
    return dict(along=along, lateral=lateral, remaining=length-along)


def interior_projection(row, position):
    """Project onto one original guide. Only locate checks the other lanes."""
    _check_position(position)
    point = _project(row, position)
    radius = ARRIVAL+RADIAL
    if planar_distance(Position(*TIP), position) <= radius:
        raise ValueError("end of Watch approach, bridge stopped")
    if not (radius < point["along"] < row["distanceXZ"]-radius and point["remaining"] > radius
            and abs(point["lateral"])+RADIAL <= ARRIVAL):
        raise ValueError("outside strict Watch lane interior")
    return point


def locate(rows, position, *, interior=False):
    """Require one anchor or, by explicit request, one unambiguous interior."""
    if type(interior) is not bool:
        raise ValueError("expected boolean interior")
    _check_position(position)
    if planar_distance(Position(*TIP), position) <= ARRIVAL+(RADIAL if interior else 0.):
        raise ValueError("end of Watch approach, bridge stopped")
    if interior:
        # Count even a partial disk overlap with another guide as ambiguous.
        matches = []
        for row in rows:
            if any(planar_distance(Position(*row[k]), position) <= ARRIVAL+RADIAL
                   for k in ("origin", "goalXYZ")):
                raise ValueError("too close to a Watch anchor")
            p = _project(row, position)
            if min(p["along"], p["remaining"]) >= 0 and abs(p["lateral"]) <= ARRIVAL+RADIAL:
                matches.append(row)
        if len(matches) != 1:
            raise ValueError("expected one Watch lane interior")
        interior_projection(matches[0], position)
        return matches[0]
    matches = [row for row in rows if planar_distance(Position(*row["origin"]), position) <= ARRIVAL]
    if len(matches) != 1:
        raise ValueError("expected one Watch checkpoint")
    if planar_distance(Position(*route.END), position) <= ARRIVAL and matches[0] != _last_flat():
        raise ValueError("unrecognized flat guide, bridge stopped")
    return matches[0]


def reacquire(rows, position):
    """Classify a fresh position only. Never retry a rejected anchor as a lane."""
    _check_position(position)
    radius = ARRIVAL+RADIAL
    if planar_distance(Position(*TIP), position) <= radius:
        raise ValueError("end of Watch approach, bridge stopped")
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("invalid Watch guides")
    anchor, touching = None, []
    for i, row in enumerate(rows):
        if (not isinstance(row, dict) or not row.keys() >= set(FIELDS)
                or row["mode"] not in ("west", "seam", "watch")
                or type(row["index"]) is not int or row["index"] < 1):
            raise ValueError("invalid Watch guide")
        p = _project(row, position)
        distance = planar_distance(Position(*row["origin"]), position)
        if distance <= radius:
            if anchor is not None or distance+RADIAL > ARRIVAL:
                raise ValueError("ambiguous Watch anchor disk")
            anchor = i
        if (planar_distance(Position(*row["goalXYZ"]), position) <= radius
                or (min(p["along"], p["remaining"]) >= 0 and abs(p["lateral"]) <= radius)):
            touching.append(i)
    if anchor is None:
        return locate(rows, position, interior=True), True
    row = locate(rows, position)
    # Only the incoming and outgoing guides may meet at this station.
    if any(i != anchor and (i != anchor-1 or rows[i]["goalXYZ"] != row["origin"]) for i in touching):
        raise ValueError("ambiguous Watch anchor crossing")
    return row, False


def confirm(row, terrain, *, seam_detour=False, west_bypass=False):
    """Cross-check the fresh terrain reconstruction against the selected lane."""
    _variant(seam_detour, west_bypass)
    model = terrain.model
    expected = {k: row[k] for k in FIELDS if k not in ("index", "mode")}
    source = {"west": "directWestSha256", "seam": "directSeamSha256", "watch": "directWatchSha256"}
    pin = {"west": west.PROJECTION, "seam": route.seam.INDEX, "watch": route.watch.INDEX}
    mode, index = row["mode"], row["index"]
    digest = route.model_digest(model)
    wide = west_bypass and mode == "seam"
    if wide:
        if model.get("wideSeamSha256") != route.seam.WIDE_FLOOR or model.get("meshSha256") != route.seam.WIDE_FLOOR:
            raise ValueError("invalid West bypass floor")
    elif "wideSeamSha256" in model or model.get("meshSha256") == route.seam.WIDE_FLOOR:
        raise ValueError("unexpected West bypass floor")
    if seam_detour or west_bypass:
        indices = {"west": range(1, 2 if west_bypass else 3), "seam": range(1, 17 if wide else 12),
                   "watch": range(12, 31)}
        models = WEST_MODELS if mode == "west" else DETOUR_MODELS + (FOOT_MODEL,)
        if wide:
            models = BYPASS_MODELS
        if (type(index) is not int or index not in indices.get(mode, ())
                or digest != models[index-1]):
            raise ValueError("alternate Watch model mismatch")
    if (model.get(source[mode]) != pin[mode] or any(model.get(k) != v for k, v in expected.items())
            or terrain.goal(terrain.length) != Position(*row["goalXYZ"])
            or (mode == "west" and digest != WEST_MODELS[index-1])):
        raise ValueError("checkpoint terrain mismatch")
    if mode == "watch" and (index == 30 or "facetCheck" in model["obstacleXZ"]["watch-mesh"]):
        if (row != _last_flat() or digest != FOOT_MODEL
                or not max(x for x, _ in model["envelopeXZ"]) < CENTER_LIMIT):
            raise ValueError("invalid final flat guide, bridge stopped")
    details = dict(mode=mode, index=index, modelSha256=digest, maximumForwardMs=grade_pulse_limit(model))
    if seam_detour:
        details["seamDetour"] = True
    if west_bypass:
        details["westBypass"] = True
    return details


def select(root, position, *, interior=False, seam_detour=False, west_bypass=False):
    """Check one complete new static envelope, including the observed height."""
    root = Path(root)
    _variant(seam_detour, west_bypass)
    variant = dict(seam_detour=seam_detour)
    if west_bypass:
        variant["west_bypass"] = True
    row = locate(checkpoints(root, **variant), position, interior=interior)
    mode = row["mode"]
    floor = (root/"livecheck-position-01/terrain-6912-3072.obj" if mode == "west"
             else root/f"{mode}-01/terrain.obj")
    refs = [(root/"livecheck-archive-02"/name, pin) for name, pin in west.REFS]
    options = {mode+"_root": root}
    if west_bypass and mode == "seam":
        from scripts import waypoint_wide_seam as wide
        floor = root/wide.FLOOR
        options["wide_seam"] = True
    if row == _last_flat():
        options["watch_facets"] = True
    terrain = TerrainFeedback(floor, refs, Position(*row["origin"]), row["bearing"], row["distanceXZ"],
                              lateral=LATERAL, padding=PADDING, **options)
    terrain.check(position)
    return terrain, confirm(row, terrain, **variant)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--at", nargs=3, type=float, required=True, metavar=("X", "Y", "Z"))
    entry = parser.add_mutually_exclusive_group()
    entry.add_argument("--interior", action="store_true", help="review a new start strictly inside one guide")
    entry.add_argument("--reacquire", action="store_true",
                       help="classify a full anchor disk or unique interior for a new review only")
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--seam-detour", action="store_true", help="use the pinned alternate seam before the bridge")
    variant.add_argument("--west-bypass", action="store_true", help="use the 16-guide western seam before the bridge")
    args = parser.parse_args(argv)
    result = dict(schema="rr2.stopped-watch-checkpoint/1", host="LEGION", automaticResume=False, **LIMITS)
    if args.interior:
        result["interior"] = True
    if args.reacquire:
        result["reacquire"] = True
    if args.seam_detour:
        result["seamDetour"] = True
    if args.west_bypass:
        result["westBypass"] = True
    try:
        position = Position(*args.at)
        options = dict(seam_detour=args.seam_detour, west_bypass=args.west_bypass)
        interior = args.interior
        if args.reacquire:
            matched, interior = reacquire(checkpoints(args.root, **options), position)
            result["interior"] = interior
        terrain, checkpoint = select(args.root, position, interior=interior, **options)
        if args.reacquire and confirm(matched, terrain, **options) != checkpoint:
            raise ValueError("changed Watch checkpoint")
        row = terrain.model
        if interior:
            result["projection"] = interior_projection(row, position)
        result.update(status="matched", checkpoint=checkpoint, observation=terrain.check(position),
                      **{k: row[k] for k in ("origin", "goalXYZ", "bearing", "distanceXZ",
                                            "minimumObstacleXZ", "modeledFloorLowerBound")})
    except (ValueError, KeyError, TypeError, OSError, IndexError, ArithmeticError) as exc:
        result.update(status="blocked", reason=str(exc))
    print(json.dumps(result, allow_nan=False))
    return 0 if result["status"] == "matched" else 1


if __name__ == "__main__":
    raise SystemExit(main())
