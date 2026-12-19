"""Offline candidate pause signals on retained LEGION build 1182 WGC frames.

python -B -m scripts.waypoint_visual_risk VIEW_DIR
Exit 1 flags a connecting screen, Loot panel or red nameplate cluster, 2 rejects the
capture and 3 is inconclusive. A result cannot clear travel or authorize input.
The pixel geometry is specific to the observed UI scale. Occlusion, camera,
UI changes and hidden nameplates can all hide the cues.
"""
import argparse
from collections import defaultdict
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re

from PIL import ImageChops

from scripts.physical_turn_visual_pair import verified_frame, client_frame_mapping
from scripts.summarize_native_vitals_burst import BUILD_1182


# Exact RGB bytes for the server connection text and upper progress dial.
# These two small regions match on both retained Silverwood loading backgrounds.
CONNECTING = ("B4E753BDBB84D4A8BC7A622CD6C15AA05970FBAF701693F5EB187574AE5391B7",
              "DE288D181340654AD9A41CBA89FE89D50A36479926284A8E77C337AC03B227E5")


def _connecting(image, left, top):
    def digest(x, y, width, height):
        pixels = image.crop((left+x, top+y, left+x+width, top+y+height))
        return hashlib.sha256(pixels.tobytes()).hexdigest().upper()

    return digest(0, 0, 180, 20) == CONNECTING[0] and digest(180, 171, 170, 50) == CONNECTING[1]


def _loot(image, right, top):
    """Test the fixed upper-right title, dark item list and Take All button together."""
    x, y = right-157, top+102

    def fraction(left, upper, width, height, predicate):
        pixels = image.load()
        return sum(predicate(*pixels[i, j])
                   for j in range(y+upper, y+upper+height)
                   for i in range(x+left, x+left+width)) / (width*height)

    def teal(r, g, b):
        return b-r >= 30 and g-r >= 25 and 90 <= g <= 205

    def cream(r, g, b):
        return r >= 180 and g >= 155 and b >= 100 and r-b >= 18

    def dark(r, g, b):
        return max(r, g, b) <= 48

    # Two cyan shoulders bracket a high-contrast, cream-colored title.
    # Neither the minimap nor a single cyan widget qualifies on its own.
    return (all(fraction(a, -6, 28, 12, teal) >= .65 for a in (-50, 22))
            and fraction(-20, -7, 40, 14, cream) >= .24
            and fraction(-20, -7, 40, 14, dark) >= .08
            and fraction(-32, 24, 112, 256, dark) >= .60
            and fraction(-34, 291, 77, 2, teal) >= .65
            and .12 <= fraction(-41, 294, 72, 10, cream) <= .48)


def _bars(image, left, top, width, height):
    """Find repeated horizontal red runs with a pale label and adjacent level badge."""
    r, g, b = image.split()
    red = ImageChops.darker(r.point([255*(v >= 65) for v in range(256)]),
                            ImageChops.lighter(g, b).point([255*(v <= 14) for v in range(256)]))
    columns = defaultdict(list)
    for run in re.finditer(rb"\xff{72,}", red.tobytes()):
        y, x = divmod(run.start(), image.width)
        length = run.end()-run.start()
        if (length <= 124 and left <= x <= left+width-140 and top+18 <= y < top+height-16):
            columns[x].append((y, length))

    def bright(box):
        return sum(image.crop(box).convert("L").histogram()[150:])

    boxes = []
    for x, rows in columns.items():
        # A full strip here is 120 by 9 pixels. Permit partial clipping,
        # but require adjacent rows and collapse each strip to one witness.
        for _, group in groupby(enumerate(rows), key=lambda row: row[1][0]-row[0]):
            band = [row for _, row in group]
            y = band[0][0]
            if (4 <= len(band) <= 12
                    and bright((x, y-18, x+120, y-1)) >= 40
                    and bright((x+120, y-5, x+140, y+15)) >= 8):
                # A partially occluded 120 x 9 strip can produce two runs.
                if any(abs(x-u) < 60 and abs(y-v) < 9 for u, v, _, _ in boxes):
                    continue
                if len(boxes) >= 256:
                    raise ValueError("ambiguous-red-bar-density")
                boxes.append([x, y, max(w for _, w in band), len(band)])
    return sorted(boxes, key=lambda rect: (rect[1], rect[0]))


def _classify(image, mapping):
    left, top, width, height = (mapping["client"+key] for key in ("Left", "Top", "Width", "Height"))
    if (width, height) not in ((2560, 1511), (1631, 789)):
        raise ValueError("unsupported-client-layout")
    boxes = _bars(image, left, top, width, height)
    # Measure screen density only. No actor identification or world projection.
    cluster = max((sum(abs(x-u) <= 420 and abs(y-v) <= 180 for u, v, _, _ in boxes)
                   for x, y, _, _ in boxes), default=0)
    signals = []
    # Only the large layout has retained connecting and Loot references.
    connecting = _connecting(image, left, top) if width == 2560 else None
    loot = _loot(image, left+width, top) if width == 2560 else None
    if connecting:
        signals.append("connecting-screen")
    if loot:
        signals.append("loot-panel")
    if cluster >= 3:
        signals.append("red-nameplate-cluster")
    return dict(status="candidate-pause" if signals else "inconclusive", signals=signals,
                connectingScreenCandidate=connecting,
                lootPanelCandidate=loot, redBarCount=len(boxes), largestLocalCount=cluster,
                redBarsFrameXYWH=boxes, STOP=True, executionEligible=False, inputSent=False,
                navigationQualified=False, visualReviewRequired=True,
                qualification="Archived pixels only. No proof of UI state, hostility, distance, "
                              "health, intent or safety. Missing cues cannot clear movement.")


def analyze(directory):
    """Validate a single retained image and its matching receipt, with no live access."""
    directory = Path(directory)
    proof, image, digest, receipt = verified_frame(directory/"image.png", directory/"image.png.json")
    if (proof["machine"] != "LEGION" or proof["requestedBackend"] != "wgc"
            or proof["targetBefore"]["sha256"].upper() != BUILD_1182
            or proof["targetBefore"]["processName"].lower() != "rift_x64"
            or any(proof[key].get("foreground") is not True or proof[key].get("isCloaked") is not False
                   for key in ("targetBefore", "targetAfter"))):
        raise ValueError("unqualified-visual-source")
    mapping = client_frame_mapping(proof)
    if mapping["status"] != "available-candidate":
        raise ValueError("missing-client-layout")
    return dict(schema="rr2.visual-risk/1", imageSha256=digest, receiptSha256=receipt,
                capturedAtUtc=proof["capturedStartedAtUtc"], frameSize=list(image.size),
                **_classify(image, mapping))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    try:
        result = analyze(parser.parse_args(argv).directory)
    except (ValueError, OSError, TypeError, AttributeError, KeyError, OverflowError, RecursionError):
        print(json.dumps(dict(status="unqualified", STOP=True, executionEligible=False, inputSent=False)))
        return 2
    print(json.dumps(result, allow_nan=False))
    return 1 if result["signals"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
