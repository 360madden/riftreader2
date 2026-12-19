"""Pinned response extraction uses saved artifacts only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

from scripts import waypoint_west_responses as west


def action(key, request, **feedback):
    mid = request+5.
    seed = dict(beforeSource="p", afterSource="q", holdMilliseconds=mid,
                holdSource="sendinput-window-midpoint", **feedback)
    window = dict(key=key, status="candidate-sendinput-hold-bounds", exactKeyDownUpTimesKnown=False,
                  gameResponseVerified=False, minimumMillisecondsCandidate=mid-.5,
                  midpointMillisecondsCandidate=mid, maximumMillisecondsCandidate=mid+.5)
    return dict(keys=[key], holdMilliseconds=request, observedMilliseconds=mid, seedFeedback=seed,
                inputCallTiming=dict(utcOrderValid=True, wallClockConsistentWithMonotonic=True),
                keyHoldWindows=[window])


class ResponseTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(source="p", position=dict(x=1., z=0.), bearing=90.)
        self.q = dict(source="q", position=dict(x=1.63, z=.01), bearing=91.)
        self.w = action("w", 100, alongDistance=.63, crossDistance=.01)

    def test_group_key_normalizes_valid_requests_only(self):
        for key, boundary in (("A", 40), ("D", 40), ("W", 100)):
            for hold in (20, boundary, boundary+1, 150):
                self.assertEqual(west.group_key(key, hold), (key.lower(), hold > boundary))
        for args in (("S", 50), ("ad", 40), ("w", 100.), ("a", 19), ("W", 151), (None, 50)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                west.group_key(*args)

    def test_forward_projects_from_initial_bearing_and_groups_by_requested_hold(self):
        for request in (100, 101):
            row = action("w", request, alongDistance=.63, crossDistance=.01)
            for sign in (1, -1):
                end = dict(self.q, position=dict(x=1.63, z=sign*.01))
                group, values = west._response(row, self.p, end)
                self.assertEqual(group, ("w", request > 100))
                self.assertEqual(values[:3], (request, 5., 630/(request+5)))
                self.assertAlmostEqual(values[3], -sign*.01)

    def test_signed_turn_wrap_and_long_boundary(self):
        for key, sign in (("a", 1), ("d", -1)):
            for request in (40, 41):
                row = action(key, request, observedDegrees=sign*8.)
                start, end = dict(self.p, bearing=176*sign), dict(self.q, bearing=-176*sign)
                group, values = west._response(row, start, end)
                self.assertEqual(group, (key, request > 40))
                self.assertEqual(values, (request, 5., sign*8/(request+5), 0.))
                with self.assertRaisesRegex(ValueError, "turn"):
                    west._response(row, start, dict(end, bearing=175*sign))

    def test_mixed_sources_hold_and_observed_translation_are_rejected(self):
        for change in (dict(keys=["s"]), dict(holdMilliseconds=True), dict(keyHoldWindows=None),
                       dict(observedMilliseconds=float("nan"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                west._response(dict(self.w, **change), self.p, self.q)
        for change in (dict(beforeSource="other"), dict(afterSource="p"), dict(holdMilliseconds=100.),
                       dict(alongDistance=-.63), dict(crossDistance=.02)):
            row = dict(self.w, seedFeedback=dict(self.w["seedFeedback"], **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                west._response(row, self.p, self.q)

    def test_recheck_both_sources_after_replay(self):
        folder = Path(self.enterContext(TemporaryDirectory()))/"stage-leg01"
        folder.mkdir()
        sources = {folder/"result.json": json.dumps(dict(actions=[self.w])).encode(),
                   folder/"poses.jsonl": b"{}\n{}\n"+json.dumps(self.p).encode()+b"\n"+json.dumps(self.q).encode()}
        for path, raw in sources.items():
            path.write_bytes(raw)
        stage = dict(name=folder.name, poses=4, pulses=1, turnRequests=[], traces=[{}],
                     resultSha256=west.digest(sources[folder/"result.json"]),
                     posesSha256=west.digest(sources[folder/"poses.jsonl"]))
        self.assertEqual(list(west._stage(folder.parent, stage)), [west._response(self.w, self.p, self.q)])
        for path, raw in sources.items():
            path.write_bytes(raw+b" ")
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                list(west._stage(folder.parent, stage))
            path.write_bytes(raw)

    def test_changed_audit_and_changed_independent_replay(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root/"navigation-live-02"/"audit-fence01.json"
        path.parent.mkdir()
        path.write_bytes(b'{"stages":[{"name":"stage-leg01"}]}')
        with patch.object(west.course, "replay", return_value={}) as replay:
            with self.assertRaisesRegex(ValueError, "sha-mismatch"):
                west.response_groups(root)
            replay.assert_not_called()
            with patch.object(west, "AUDIT", west.digest(path.read_bytes())), \
                    self.assertRaisesRegex(ValueError, "changed West replay"):
                west.response_groups(root)
            replay.assert_called_once_with(path.parent, ["stage-leg01"])

    def test_held_out_audit_pins_three_independent_results_before_loading_pulses(self):
        directory = Path("archive")/"navigation-live-02"
        names = ("stage-leg01", "stage-leg02a", "stage-leg03")
        audits = [dict(stages=[dict(name=name)], status="consistent") for name in names]
        pin = west.digest(json.dumps(audits, sort_keys=True, separators=(",", ":")).encode())
        changed = [audits[0], dict(audits[1], status="changed"), audits[2]]
        for replies in (changed, audits[::-1]):
            with patch.object(west, "HELD_OUT_AUDIT", pin), \
                    patch.object(west.course, "replay", side_effect=replies) as replay, \
                    patch.object(west, "_stage", side_effect=AssertionError), \
                    self.assertRaisesRegex(ValueError, "changed held-out West replay"):
                west.held_out_groups(directory.parent)
            self.assertEqual(replay.call_args_list, [call(directory, [name]) for name in names])

    def test_held_out_responses_never_fill_or_substitute_a_missing_group(self):
        audits = [dict(stages=[dict(name=name)]) for name in west.HELD_OUT_STAGES]
        pin = west.digest(json.dumps(audits, sort_keys=True, separators=(",", ":")).encode())
        long_w = (("w", True), (150, 5., 6., .001))
        short_w = [(("w", False), (ms, 4., 5., -.001)) for ms in (86, 82, 51)]
        for wrong in ([], [(("d", False), (20, 6., -.16, 0.))]):
            pulses = [[long_w, long_w, short_w[0]], [long_w, short_w[1]], [*wrong, long_w, long_w, short_w[2]]]
            with patch.object(west, "HELD_OUT_AUDIT", pin), patch.object(west.course, "replay", side_effect=audits), \
                    patch.object(west, "response_groups", side_effect=AssertionError), \
                    patch.object(west, "_stage", side_effect=pulses), \
                    self.assertRaisesRegex(ValueError, "incomplete held-out"):
                west.held_out_groups(Path("archive"))


ROOT = Path(__file__).resolve().parents[1]/"artifacts/patch-recovery/patch-20261219-01"


@unittest.skipUnless((ROOT/"navigation-live-02/audit-fence01.json").is_file(), "LEGION archive unavailable")
class RetainedResponseTests(unittest.TestCase):
    @unittest.skipUnless(all((ROOT/"navigation-live-02"/name/"result.json").is_file()
                             for name in west.HELD_OUT_STAGES), "LEGION held-out stages unavailable")
    def test_nine_held_out_responses_are_distinct_from_the_original_course(self):
        audit, _ = west.load(ROOT/"navigation-live-02/audit-fence01.json", west.AUDIT)
        self.assertTrue(set(west.HELD_OUT_STAGES).isdisjoint(row["name"] for row in audit["stages"]))
        groups = west.held_out_groups(ROOT)
        self.assertEqual({k: [row[0] for row in v] for k, v in groups.items()},
                         {("w", True): [150]*5, ("w", False): [86, 82, 51], ("a", False): [20]})
        self.assertTrue(all(isinstance(v, tuple) for v in groups.values()))
        self.assertAlmostEqual(groups["w", True][0][3], -.00124722334258448)
        self.assertAlmostEqual(groups["w", False][1][2], 6.70406429580061)
        self.assertAlmostEqual(groups["a", False][0][1], 6.2926)
        self.assertAlmostEqual(groups["a", False][0][2], .12730537323184235)

    def test_full_replay_retains_paired_pulses_in_recorded_order(self):
        groups = west.response_groups(ROOT)
        expected = {("d", True): 3, ("d", False): 6, ("w", True): 35, ("w", False): 16,
                    ("a", True): 3, ("a", False): 5}
        self.assertEqual({k: len(v) for k, v in groups.items()}, expected)
        self.assertTrue(all(isinstance(v, tuple) for v in groups.values()))
        for row, values in ((groups["w", True][0], (150, 11.8948, 5.59652489316, -.00092688612)),
                            (groups["w", False][-1], (99, 17.88465, 6.09909182054, .00076665582)),
                            (groups["d", True][0], (75, 16.91785, -.14375626979, 0.)),
                            (groups["a", False][-1], (29, 8.8545, .15198314755, 0.))):
            for observed, expected_value in zip(row, values, strict=True):
                self.assertAlmostEqual(observed, expected_value, places=10)


if __name__ == "__main__":
    unittest.main()
