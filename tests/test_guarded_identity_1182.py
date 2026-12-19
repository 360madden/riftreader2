"""Stop before reading a client. Verify selection is fresh and never falls back."""
from pathlib import Path
import unittest
from unittest.mock import call, patch

from scripts import guarded_terrain_waypoint as stage, physical_identity_1182 as local, physical_rift
from scripts import physical_defense_window as defense
from tests.test_physical_survival_wire import NONCE, PLAYER, TARGET


class IdentityIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.old = self.enterContext(patch.object(physical_rift, "select_physical", side_effect=AssertionError))
        self.new = self.enterContext(patch.object(local, "select_physical"))
        self.enterContext(patch.object(defense.socket, "gethostname", return_value="LEGION"))
        self.enterContext(patch.object(physical_rift, "is_local_host", return_value=True))
        self.ready = dict(status="ready", ownerHost="LEGION", workflow="physical", target=TARGET)

    def test_adapter_stops_on_new_probe_failure(self):
        self.new.return_value = dict(status="blocked", reason="changed-window")
        with self.assertRaisesRegex(stage.wp.WaypointError, "changed-window"):
            stage.GuardedAdapter("LEGION", 123, local_1182=True)
        self.new.assert_called_once_with("LEGION", 123)
        self.old.assert_not_called()

    def test_defense_and_survival_verify_each_own_pin_including_window(self):
        target = dict(TARGET, executablePath=r"C:\Games\rift_x64.exe")
        valid = dict(self.ready, target=target)
        changed = dict(valid, target=dict(target, hwnd=8))
        w = defense.DefenseWindow(target, NONCE, int(PLAYER[1:], 16), 100,
                                  Path("unused"), __file__, {}, local_1182=True)
        self.new.side_effect = [valid, valid, changed, changed]
        with patch.object(defense, "selected_identity") as check:
            w._identify()
            check.assert_called_once_with(valid, "LEGION", 123)
            w.stream._reader._pin()
            with self.assertRaisesRegex(ValueError, "target-changed"):
                w.stream._reader._pin()
            with self.assertRaisesRegex(defense.DefenseError, "changed-target"):
                w._identify()
        self.assertEqual(self.new.call_args_list, 4*[call("LEGION", 123)])
        self.old.assert_not_called()

    def test_default_and_invalid_flags(self):
        self.old.side_effect = None
        self.old.return_value = self.ready
        self.assertIs(physical_rift.select_for_review("LEGION", 123, local_1182=False), self.ready)
        for value in (1, None, "true"):
            with self.assertRaises(ValueError):
                physical_rift.select_for_review("LEGION", 123, local_1182=value)
        self.old.assert_called_once_with("LEGION", 123)
        self.new.assert_not_called()
