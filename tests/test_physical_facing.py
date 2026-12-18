"""Direct-facing projection, raw float32 checks and the public physical command."""
from copy import deepcopy
from contextlib import redirect_stdout
from datetime import datetime, timedelta
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import physical_rift as physical
from tests.test_physical_only_selection import IDENTITY, REPORT_IDENTITY
from tests.test_analyze_physical_turn_pair import matrix, sample


def report():
    # Shortest decimal float32 JSON can change an aim-vector subtraction unless
    # projection derives the angle from the preserved bits.
    values = [-.10222641, 7425.006, 861.5069, 2955.1047, 7426.1885, 863.58655, 2946.8757]
    bits = [struct.unpack('<I', struct.pack('<f', value))[0] for value in values]
    exact = [struct.unpack('<f', struct.pack('<I', value))[0] for value in bits]
    rows = []
    for i in range(3):
        orientation = sample('orientation', 1, 5.857142014, identity=REPORT_IDENTITY)
        body = -orientation['secondary']['planarAngleDegreesCandidate']
        system = (math.degrees(exact[0]) + 180) % 360 - 180
        rows.append({
            'identity': REPORT_IDENTITY, 'playerKeyDecimal': '239816685251645959',
            'playerEntityDecimal': '2098705793040', 'playerSystemDecimal': '2096880748192',
            'startedAtUtc': f'2026-11-12T03:13:22.{i}000000Z',
            'completedAtUtc': f'2026-11-12T03:13:22.{i}100000Z',
            'rawBits': bits, 'playerSystemYawRadiansCandidate': values[0],
            'playerSystemBearingDegreesCandidate': system,
            'bodyBearingDegreesCandidate': body,
            'primaryBearingDegreesCandidate': body,
            'playerSystemMinusPrimaryDegreesCandidate': (system - body + 180) % 360 - 180,
            'playerSystemMinusBodyDegreesCandidate': (system - body + 180) % 360 - 180,
            'positionOrientationCandidate': orientation,
            'positionCandidate': dict(zip(('x', 'y', 'z'), values[4:])),
            'cameraAimPointCandidate': dict(zip(('x', 'y', 'z'), values[1:4])),
            'cameraAimBearingDegreesCandidate': math.degrees(math.atan2(exact[1]-exact[4], exact[3]-exact[6])),
            'bearingConvention': 'degrees-from-positive-z-toward-positive-x',
            'headingQualified': False, 'cameraYawQualified': False,
        })
    return {'schemaVersion': 1, 'status': 'complete', 'identity': REPORT_IDENTITY,
            'contractVersion': 'native-current-facing-candidate-samples/1',
            'requestedSamples': 3, 'completedSamples': 3,
            'observation': rows[-1], 'observations': rows}


def optical_camera():
    transform = [0, 0, -1, 0, 1, 0, 1, 0, 0, 3, 39, -8, 7424, 832, 2944]
    projection = [-1, 0, 0, 3, 0, 1, 0, -39, 0, 0, 1, 8, 0, 0, 1, 8]
    viewport = [0, 1, 1, 0]
    return {
        'status': 'available-candidate', 'unavailableReason': None,
        'cameraAddressDecimal': '2096815868160',
        'sourceRootRva': '0x3362848', 'selectedModeCameraGetterRva': '0xF88580',
        'cameraYawQualified': False, 'rotationRowMajor': transform[:9],
        'rendererEyeXYZ': transform[9:12], 'renderOriginXYZ': transform[12:],
        'rawBits': [struct.unpack('<I', struct.pack('<f', v))[0] for v in transform],
        'bearingDegreesCandidate': 0, 'pitchDegreesCandidate': 0,
        'worldEyeXYZ': [7427, 871, 2936],
        'projectionRowMajor': projection, 'viewportLeftRightTopBottom': viewport,
        'projectionRawBits': [struct.unpack('<I', struct.pack('<f', v))[0]
                              for v in projection + viewport],
    }


def report_with_target():
    source = report()
    for row in source['observations']:
        row['opticalCameraCandidate'] = optical_camera()
        row['opticalCameraAfterTargetCandidate'] = optical_camera()
        row['targetProjectionCameraStableCandidate'] = True
        started = datetime.fromisoformat(row['startedAtUtc'].replace('Z', '+00:00'))
        begin = (started + timedelta(milliseconds=1)).isoformat()
        end = (started + timedelta(milliseconds=5)).isoformat()
        target = {'status': 'candidate', 'unitKey': '99', 'unitIdCandidate': 'u0000000000000063',
                  'position': {'x': 7427, 'y': 871, 'z': 2946},
                  'startedAtUtc': begin, 'completedAtUtc': end}
        row['targetPositionPairCandidate'] = {
            'identity': row['identity'], 'startedAtUtc': begin, 'completedAtUtc': end,
            'self': {'unitKey': row['playerKeyDecimal'], 'position': row['positionCandidate']},
            'target': target, 'beforeGuardStatus': 'fallback-key-candidate',
            'afterGuardStatus': 'fallback-key-candidate', 'targetStatus': 'candidate',
            'acquisitionSpanMilliseconds': 4}
    return source


class PhysicalFacingTests(unittest.TestCase):
    def setUp(self):
        # Use the synthetic reader rather than this machine's registered bundle.
        self.enterContext(patch.dict("os.environ", {
            "RR2_PHYSICAL_TOOLS_ROOT": "debug", "RR2_NATIVE_READER": "",
        }))
    def test_1182_self_facing_requires_entity_xyz_and_refuses_target_pair(self):
        source = report()
        identity = dict(source["identity"], executableSha256=physical.summarize_native_vitals_burst.BUILD_1182)
        source["identity"] = identity
        for row in source["observations"]:
            row["identity"] = row["positionOrientationCandidate"]["identity"] = identity
            row["entityPositionCandidate"] = row["positionCandidate"]
            row["entityPositionRawBits"] = row["rawBits"][4:]
        result = physical._native_values("facing", source)
        self.assertFalse(result["headingQualified"])
        self.assertFalse(result["cameraYawQualified"])
        self.assertIsNone(result["selectedTargetProjectionCandidate"])
        for change in ({"entityPositionCandidate": None, "entityPositionRawBits": None},
                       {"targetPositionPairCandidate": {}}, {"opticalCameraCandidate": optical_camera()}):
            altered = deepcopy(source)
            altered["observations"][0].update(change)
            with self.subTest(fields=list(change)), self.assertRaisesRegex(ValueError, "1182-self-facing"):
                physical._native_values("facing", altered)

    def test_1182_orientation_binds_single_sample_identity_and_hash(self):
        build = physical.summarize_native_vitals_burst.BUILD_1182
        identity = dict(REPORT_IDENTITY, executableSha256=build)
        selected = {"ownerHost": "AMD-DESKTOP", "target": dict(IDENTITY, executableSha256=build), "status": "ready"}
        source = {"schemaVersion": 1, "status": "complete",
                  "contractVersion": "native-current-orientation-candidate/1",
                  "observation": sample("orientation", 1, 5, identity=identity)}
        with tempfile.TemporaryDirectory() as directory:
            reader = Path(directory) / "reader.exe"
            reader.write_bytes(b"MZ")
            def run(command, **kwargs):
                path = Path(command[command.index("--output")+1])
                path.write_text(json.dumps(source), encoding="utf-8")
                receipt = {"recordType": "native-current-orientation-summary/1",
                           "status": "complete", "output": str(path)}
                return subprocess.CompletedProcess(command, 0, json.dumps(receipt), "")
            with patch.object(physical.socket, "gethostname", return_value="AMD-DESKTOP"), \
                 patch.object(physical, "NATIVE_EXE", reader), \
                 patch.object(physical.subprocess, "run", side_effect=run):
                path = Path(directory) / "single.json"
                result = physical.read_native(selected, "orientation", path)
                self.assertEqual(result["status"], "complete")
                self.assertEqual(result["nativeSourceSha256"], hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertFalse(result["nativeValues"]["headingQualified"])
                source["identity"] = identity
                source["observation"]["identity"]["processStartUtcTicks"] += 1
                invalid = physical.read_native(selected, "orientation", Path(directory) / "wrong.json")
                self.assertEqual(invalid["reason"], "invalid-native-reader-report")


    def test_entity_position_drives_geometry_while_snapshot_is_retained(self):
        source = report_with_target()
        for row in source['observations']:
            exact = [struct.unpack('<f', struct.pack('<I', bit))[0] for bit in row['rawBits'][4:]]
            exact[0] += 1
            row['entityPositionCandidate'] = dict(zip(('x', 'y', 'z'), exact))
            row['entityPositionRawBits'] = [struct.unpack('<I', struct.pack('<f', v))[0] for v in exact]
            row['targetPositionPairCandidate']['self']['position'] = row['entityPositionCandidate']
        value = physical._native_values('facing', source)
        self.assertEqual('entity-owned-position-component+0x48', value['positionSource'])
        self.assertAlmostEqual(1, value['positionXYZCandidate']['x'] - value['playerSystemPositionXYZCandidate']['x'])
        relative = value['selectedTargetProjectionCandidate']['relativeToPlayerCandidate']
        self.assertEqual(-.1884765625, relative['deltaXYZCandidate']['x'])
        source['observation']['entityPositionRawBits'] = [0, 0, 0]
        with self.assertRaisesRegex(ValueError, 'entity-position-bits'):
            physical._native_values('facing', source)

    def test_relative_geometry_cardinals_distance_and_wrapped_heading(self):
        origin = {'x': 10, 'y': 20, 'z': 30}
        for dx, dz, bearing, turn in ((0, 5, 0, 0), (5, 0, 90, 90),
                                       (0, -5, 180, None), (-5, 0, -90, -90)):
            with self.subTest(bearing=bearing):
                target = {'x': 10 + dx, 'y': 32, 'z': 30 + dz}
                value = physical._target_relative_arithmetic(origin, target, 0, 10)
                self.assertEqual(5, value['horizontalDistanceCandidate'])
                self.assertEqual(13, value['distance3DCandidate'])
                self.assertEqual(bearing, value['worldBearingDegreesCandidate'])
                self.assertEqual(turn, value['primarySignedAngleToTargetDegreesCandidate'])
                self.assertFalse(value['movementEligible'])
        radians = math.radians(-179)
        target = {'x': 10 + math.sin(radians), 'y': 20, 'z': 30 + math.cos(radians)}
        value = physical._target_relative_arithmetic(origin, target, 179, None)
        self.assertAlmostEqual(2, value['primarySignedAngleToTargetDegreesCandidate'])
        self.assertIsNone(value['bodySignedAngleToTargetDegreesCandidate'])
        coincident = physical._target_relative_arithmetic(origin, {'x': 10, 'y': 32, 'z': 30}, 90, 90)
        self.assertEqual(0, coincident['horizontalDistanceCandidate'])
        self.assertEqual(12, coincident['distance3DCandidate'])
        self.assertIsNone(coincident['worldBearingDegreesCandidate'])
        self.assertIsNone(coincident['primarySignedAngleToTargetDegreesCandidate'])

    def test_selected_target_projection_requires_stable_camera_and_matching_self(self):
        source = report_with_target()
        value = physical._native_values('facing', source)['selectedTargetProjectionCandidate']
        self.assertEqual('99', value['targetKey'])
        self.assertAlmostEqual(.5, value['screenPointCandidate']['normalizedX'])
        self.assertAlmostEqual(.5, value['screenPointCandidate']['normalizedY'])
        row = source['observations'][-1]
        row['opticalCameraAfterTargetCandidate']['cameraAddressDecimal'] = '2096815868168'
        with self.assertRaisesRegex(ValueError, 'camera-bracket'):
            physical._native_values('facing', source)
        row['targetProjectionCameraStableCandidate'] = False
        value = physical._native_values('facing', source)['selectedTargetProjectionCandidate']
        self.assertEqual('camera-not-stable-across-target-read', value['screenPointCandidate']['reason'])
        row['targetPositionPairCandidate']['target'] = None
        value = physical._native_values('facing', source)['selectedTargetProjectionCandidate']
        self.assertEqual('target-position-unavailable', value['reason'])
        row['targetPositionPairCandidate']['self']['unitKey'] = '100'
        with self.assertRaisesRegex(ValueError, 'target-owner'):
            physical._native_values('facing', source)

    def test_1179_projection_agrees_with_native_selection_state(self):
        source = deepcopy(report_with_target())
        identity = dict(source['identity'], executableSha256='DF954B798331E18359BE62A31CC74B49FC3F50B87385EBB080A5448256322C01')
        source['identity'] = identity
        for row in source['observations']:
            row['identity'] = row['positionOrientationCandidate']['identity'] = row['targetPositionPairCandidate']['identity'] = identity
            for camera in ('opticalCameraCandidate', 'opticalCameraAfterTargetCandidate'):
                row[camera].update(sourceRootRva='0x3374008', selectedModeCameraGetterRva='0xF88550')
        def project(report):
            return physical._native_values('facing', report)['selectedTargetProjectionCandidate']

        self.assertEqual('99', project(source)['targetKey'])
        for status, guard in [('no-target', 'raw-getter-zero-candidate'),
                              ('position-unavailable', 'fallback-key-candidate'),
                              ('selection-override-unresolved', 'override-unavailable')]:
            with self.subTest(status=status):
                copy = deepcopy(source)
                pair = copy['observation']['targetPositionPairCandidate']
                pair.update(targetStatus=status, beforeGuardStatus=guard, afterGuardStatus=guard)
                with self.assertRaisesRegex(ValueError, 'target-selection'):
                    project(copy)  # coordinates left over from a previous target
                pair['target'] = None
                self.assertEqual('unavailable', project(copy)['status'])
        for mode in ('missing-guards', 'empty-candidate', 'wrong-candidate-guard'):
            with self.subTest(mode=mode):
                copy = deepcopy(source)
                pair = copy['observation']['targetPositionPairCandidate']
                if mode == 'missing-guards':
                    del pair['beforeGuardStatus'], pair['afterGuardStatus']
                elif mode == 'empty-candidate':
                    pair['target'] = None
                else:
                    pair.update(beforeGuardStatus='raw-getter-zero-candidate', afterGuardStatus='raw-getter-zero-candidate')
                with self.assertRaisesRegex(ValueError, 'target-selection'):
                    project(copy)

    def test_world_projection_subtracts_origin_and_flips_screen_y(self):
        camera = optical_camera()
        center = physical._project_world_point(camera, {'x': 7427, 'y': 871, 'z': 2946})
        self.assertAlmostEqual(.5, center['normalizedX'])
        self.assertAlmostEqual(.5, center['normalizedY'])
        self.assertEqual(10, center['clipW'])
        above = physical._project_world_point(camera, {'x': 7429, 'y': 873, 'z': 2946})
        self.assertAlmostEqual(.4, above['normalizedX'])
        self.assertAlmostEqual(.4, above['normalizedY'])
        self.assertTrue(above['insideViewportCandidate'])
        for z in (2936, 2935):
            self.assertEqual('nonpositive-or-small-clip-w', physical._project_world_point(
                camera, {'x': 7427, 'y': 871, 'z': z})['status'])
        outside = physical._project_world_point(camera, {'x': 7450, 'y': 871, 'z': 2946})
        self.assertFalse(outside['insideViewportCandidate'])
        self.assertLess(outside['normalizedX'], 0)

    def test_projection_checks_float32_geometry_and_supports_old_reports(self):
        camera = optical_camera()
        for field, value in (('projectionRawBits', [0] * 20),
                             ('viewportLeftRightTopBottom', [0, 0, 0, 0]),
                             ('projectionRowMajor', [math.nan] * 16)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                physical._optical_camera_values(dict(camera, **{field: value}))
        camera['projectionRowMajor'][-1] = 7
        camera['projectionRawBits'][-5] = struct.unpack('<I', struct.pack('<f', 7))[0]
        with self.assertRaisesRegex(ValueError, 'geometry'):
            physical._optical_camera_values(camera)
        old = optical_camera()
        for field in ('projectionRawBits', 'projectionRowMajor', 'viewportLeftRightTopBottom'):
            old.pop(field)
        self.assertEqual('projection-not-recorded', physical._project_world_point(
            old, {'x': 7427, 'y': 871, 'z': 2946})['reason'])

    def test_projection_uses_offset_viewport(self):
        camera = optical_camera()
        camera['viewportLeftRightTopBottom'] = [.25, .75, .75, .25]
        camera['projectionRawBits'][16:] = [struct.unpack('<I', struct.pack('<f', v))[0]
                                            for v in camera['viewportLeftRightTopBottom']]
        screen = physical._project_world_point(camera, {'x': 7429, 'y': 873, 'z': 2946})
        self.assertAlmostEqual(.45, screen['normalizedX'])
        self.assertAlmostEqual(.45, screen['normalizedY'])

    def test_optical_camera_origin_and_angles_are_validated(self):
        values = [0, 0, -1, 0, 1, 0, 1, 0, 0, 3, 39, -8, 7424, 832, 2944]
        camera = {
            'status': 'available-candidate', 'unavailableReason': None,
            'sourceRootRva': '0x3362848', 'selectedModeCameraGetterRva': '0xF88580',
            'cameraYawQualified': False, 'rotationRowMajor': values[:9],
            'rendererEyeXYZ': values[9:12], 'renderOriginXYZ': values[12:],
            'rawBits': [struct.unpack('<I', struct.pack('<f', v))[0] for v in values],
            'bearingDegreesCandidate': 0, 'pitchDegreesCandidate': 0,
            'worldEyeXYZ': [7427, 871, 2936],
        }
        source = report()
        for row in source['observations']:
            row['opticalCameraCandidate'] = camera
        parsed = physical._native_values('facing', source)['opticalCamera']
        self.assertEqual([7427, 871, 2936], parsed['worldEyeXYZ'])
        self.assertFalse(parsed['cameraYawQualified'])
        updated = dict(camera, sourceRootRva='0x3374008',
                       selectedModeCameraGetterRva='0xF88550')
        self.assertEqual('available-candidate',
                         physical._optical_camera_values(updated)['status'])
        with self.assertRaisesRegex(ValueError, 'source'):
            physical._optical_camera_values(
                dict(camera, sourceRootRva='0x3374008'))
        with self.assertRaisesRegex(ValueError, 'source'):
            physical._optical_camera_values(
                dict(camera, selectedModeCameraGetterRva='0xF88550'))
        for field, value in (('rawBits', [0] * 15), ('bearingDegreesCandidate', 10),
                             ('worldEyeXYZ', [7424, 832, 2944])):
            with self.subTest(field=field), self.assertRaises(ValueError):
                physical._optical_camera_values(dict(camera, **{field: value}))
        missing = physical._optical_camera_values({
            'status': 'unavailable', 'unavailableReason': 'unsupported mode',
            'sourceRootRva': '0x3362848', 'selectedModeCameraGetterRva': '0xF88580',
            'cameraYawQualified': False})
        self.assertEqual('unavailable', missing['status'])

    def test_float32_rounded_camera_coordinates_keep_exact_angle(self):
        values = physical._native_values('facing', report())
        self.assertAlmostEqual(values['playerSystemBearingDegreesCandidate'], -5.857141638, places=7)
        self.assertAlmostEqual(values['bodyBearingDegreesCandidate'], -5.857142090, places=7)
        self.assertAlmostEqual(values['cameraAimBearingDegreesCandidate'], -8.178168873, places=7)
        self.assertEqual(3, values['sampleCount'])
        self.assertFalse(values['headingQualified'])
        self.assertFalse(values['cameraYawQualified'])
        self.assertEqual('legacy-player-system-snapshot+0x320', values['positionSource'])

    def test_divergent_scalar_is_exposed_beside_matrix_bearing(self):
        source = report()
        for row in source['observations']:
            row['playerSystemYawRadiansCandidate'] = .5
            row['rawBits'][0] = 0x3F000000
            row['playerSystemBearingDegreesCandidate'] = math.degrees(.5)
            row['playerSystemMinusBodyDegreesCandidate'] = (
                math.degrees(.5) - row['bodyBearingDegreesCandidate'] + 180) % 360 - 180
            row['playerSystemMinusPrimaryDegreesCandidate'] = row['playerSystemMinusBodyDegreesCandidate']
        values = physical._native_values('facing', source)
        self.assertAlmostEqual(-5.857142090, values['bodyBearingDegreesCandidate'], places=7)
        self.assertGreater(values['playerSystemMinusBodyDegreesCandidate'], 34)

    def test_primary_yaw_remains_distinct_from_smoothed_body(self):
        source = report()
        for row in source['observations']:
            row['positionOrientationCandidate']['primary'] = matrix(30, 0x60)
            row['primaryBearingDegreesCandidate'] = -30
            row['playerSystemMinusPrimaryDegreesCandidate'] = (
                row['playerSystemBearingDegreesCandidate'] + 30 + 180) % 360 - 180
        values = physical._native_values('facing', source)
        self.assertAlmostEqual(-30, values['primaryBearingDegreesCandidate'])
        self.assertAlmostEqual(-5.857142090, values['bodyBearingDegreesCandidate'], places=7)

    def test_changed_owner_replay_forged_angle_and_bits_fail(self):
        for field, value in (('playerSystemDecimal', '123'),
                             ('bodyBearingDegreesCandidate', 90),
                             ('cameraAimBearingDegreesCandidate', 90),
                             ('rawBits', [0] * 7),
                             ('startedAtUtc', '2026-11-12T03:13:22.0000000Z')):
            with self.subTest(field=field):
                source = deepcopy(report())
                source['observations'][1][field] = value
                with self.assertRaises(ValueError):
                    physical._native_values('facing', source)

    def test_main_routes_facing_burst_to_selected_native_pid(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / 'RiftReader2.Live.exe'
            executable.write_bytes(b'MZ')
            destination = Path(directory) / 'facing.json'
            def run(command, **kwargs):
                self.assertEqual(['sample-current-facing', '--pid', '123', '--start-ticks',
                                  IDENTITY['processStartUtcTicks']], command[1:6])
                self.assertEqual(['--samples', '3', '--interval-ms', '60'], command[-4:])
                source = report()
                for row in source['observations']:
                    row['opticalCameraCandidate'] = optical_camera()
                destination.write_text(json.dumps(source), encoding='utf-8')
                receipt = {'recordType': 'native-current-facing-summary/1',
                           'status': 'complete', 'output': str(destination), 'completedSamples': 3}
                return subprocess.CompletedProcess(command, 0, json.dumps(receipt), '')
            with patch.object(physical.socket, 'gethostname', return_value='AMD-DESKTOP'), \
                 patch.object(physical.observe_physical, '_identity', return_value=IDENTITY), \
                 patch.object(physical, 'NATIVE_EXE', executable), \
                 patch.object(physical.subprocess, 'run', side_effect=run), \
                 redirect_stdout(io.StringIO()) as output:
                code = physical.main(['--expected-host', 'AMD-DESKTOP', '--physical-pid', '123',
                                      '--read-native', 'facing', '--samples', '3', '--interval-ms', '60',
                                      '--project-world', '7427', '871', '2946',
                                      '--output', str(destination)])
            self.assertEqual(0, code)
            result = json.loads(output.getvalue())
            self.assertEqual('complete', result['status'])
            self.assertEqual(hashlib.sha256(destination.read_bytes()).hexdigest(), result['nativeSourceSha256'])
            self.assertAlmostEqual(.5, result['projectedWorldPointCandidate']['normalizedX'])
            self.assertAlmostEqual(.5, result['projectedWorldPointCandidate']['normalizedY'])
            self.assertEqual('available-candidate', result['nativeValues']['playerScreenPointCandidate']['status'])
