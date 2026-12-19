"""Offline checks for additive pause indications on retained WGC images."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image

from scripts import waypoint_visual_risk as risk

SMALL = dict(clientLeft=1, clientTop=38, clientWidth=1631, clientHeight=789)
LARGE = dict(clientLeft=0, clientTop=29, clientWidth=2560, clientHeight=1511)
ARCHIVE = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01/navigation-live-02"


def strip(image, x, y, *, width=120, label=True, badge=True):
    image.paste((161, 0, 0), (x, y, x+width, y+9))
    if label:
        image.paste("white", (x, y-12, x+45, y-10))
    if badge:
        image.paste("white", (x+122, y, x+125, y+6))


class RiskTests(unittest.TestCase):
    def check_review(self, result, signals):
        self.assertEqual(result["status"], "candidate-pause" if signals else "inconclusive")
        self.assertEqual(result["signals"], signals)
        self.assertTrue(result["STOP"])
        self.assertTrue(result["visualReviewRequired"])
        for key in ("executionEligible", "navigationQualified", "inputSent"):
            self.assertFalse(result[key])

    def test_cluster_requires_three_distinct_local_strips(self):
        image = Image.new("RGB", (1633, 828))
        strip(image, 120, 100)
        strip(image, 310, 160)
        strip(image, 980, 150)
        # Split one bar into two visible pieces.
        image.paste("black", (120, 104, 240, 105))
        result = risk._classify(image, SMALL)
        self.check_review(result, [])
        self.assertIsNone(result["lootPanelCandidate"])
        self.assertEqual((result["redBarCount"], result["largestLocalCount"]), (3, 2))
        strip(image, 290, 220)
        result = risk._classify(image, SMALL)
        self.check_review(result, ["red-nameplate-cluster"])
        self.assertEqual(result["largestLocalCount"], 3)
        self.assertIn([290, 220, 120, 9], result["redBarsFrameXYWH"])

    def test_scenery_fragments_or_missing_ui_features_are_inconclusive(self):
        image = Image.new("RGB", (1633, 828))
        strip(image, 550, 160, label=False)
        strip(image, 550, 220, badge=False)
        strip(image, 550, 280, width=50)
        strip(image, 550, 340, width=200, badge=False)
        strip(image, 550, 15)
        result = risk._classify(image, SMALL)
        self.check_review(result, [])
        self.assertEqual(result["redBarCount"], 0)

    def test_loot_requires_title_item_body_and_footer(self):
        image = Image.new("RGB", (2560, 1540))
        x, y = 2403, 131
        for a in (-50, 22):
            image.paste((65, 140, 145), (x+a, y-6, x+a+28, y+6))
        image.paste((218, 200, 155), (x-10, y-6, x+10, y+6))
        self.check_review(risk._classify(image, LARGE), [])
        image.paste((65, 140, 145), (x-34, y+291, x+43, y+293))
        image.paste((218, 200, 155), (x-14, y+294, x+7, y+304))
        self.check_review(risk._classify(image, LARGE), ["loot-panel"])
        image.paste("white", (x-32, y+24, x+80, y+280))
        self.check_review(risk._classify(image, LARGE), [])

    def test_refuse_unknown_layout_or_capture_identity(self):
        with self.assertRaisesRegex(ValueError, "unsupported-client-layout"):
            risk._classify(None, dict(SMALL, clientWidth=1600))
        target = dict(sha256=risk.BUILD_1182, processName="rift_x64", foreground=True, isCloaked=False)
        proof = dict(machine="LEGION", requestedBackend="wgc", targetBefore=target, targetAfter=target)
        for change in (dict(machine="other"), dict(requestedBackend="dxgi"),
                       dict(targetBefore=dict(target, sha256="0"*64)),
                       dict(targetAfter=dict(target, foreground=False)),
                       dict(targetBefore=dict(target, isCloaked=True))):
            with patch.object(risk, "verified_frame", return_value=(dict(proof, **change), None, "", "")):
                with self.assertRaisesRegex(ValueError, "unqualified-visual-source"):
                    risk.analyze("mock")
        with patch.object(risk, "verified_frame", return_value=(proof, None, "", "")):
            with self.assertRaisesRegex(ValueError, "missing-client-layout"):
                risk.analyze("mock")

    def test_cli_never_returns_success_or_grants_clearance(self):
        for output, code in ((ValueError("bad"), 2), ({"signals": []}, 3), ({"signals": ["loot-panel"]}, 1)):
            with patch.object(risk, "analyze", side_effect=[output]), redirect_stdout(StringIO()) as stream:
                self.assertEqual(risk.main(["mock"]), code)
                if code == 2:
                    self.assertTrue(json.loads(stream.getvalue())["STOP"])

    @unittest.skipUnless((ARCHIVE/"view-idle04/image.png.json").is_file(), "local WGC receipts absent")
    def test_reviewed_1182_archive(self):
        loot, cluster = "loot-panel", "red-nameplate-cluster"
        for name, signals, count in (("idle04", [loot, cluster], 4), ("idle01", [loot], 0),
                                     ("02", [cluster], 8), ("06", [cluster], 6),
                                     ("l11", [], 1), ("l22", [], 0), ("storm03", [], 0)):
            with self.subTest(name=name):
                result = risk.analyze(ARCHIVE/f"view-{name}")
                self.check_review(result, signals)
                self.assertEqual(result["redBarCount"], count)
                if name == "idle04":
                    self.assertEqual(result["imageSha256"],
                                     "F2154803D604E52994C0D7E7515A982973AF994D0D3738192FBD08483A1464C4")
        with self.assertRaisesRegex(ValueError, "unqualified-visual-source"):
            risk.analyze(ARCHIVE/"view-13")


if __name__ == "__main__":
    unittest.main()
