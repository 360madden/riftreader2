"""Offline checks. All physical selection and native reads are simulated."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import physical_survival_observation as observation

SHA = observation.vitals.BUILD_1182
KEY = 239816685251645959
TICKS = 639332836167806083


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.target = dict(hostName="LEGION", processId=42, processStartUtcTicks=str(TICKS),
                           executableSha256=SHA.lower(), executablePath=r"C:\Game\rift_x64.exe", hwnd=7)
        self.selection = dict(status="ready", ownerHost="LEGION", target=self.target)
        self.settings = dict(expected_host="LEGION", physical_pid=42, start_ticks=str(TICKS),
                             unit_key=str(KEY), max_health=18208, output_dir=self.root/"observation")
        self.calls = []
        self.seconds = 0.
        self.start = datetime(2026, 12, 20, tzinfo=timezone.utc)
        self.mutate = lambda index, report: None
        self.receipt = lambda index, receipt: None
        self.enterContext(patch.object(observation.physical.socket, "gethostname", return_value="LEGION"))
        self.select = self.enterContext(patch.object(observation.physical, "select_physical",
                                                     return_value=self.selection))
        self.enterContext(patch.object(observation.physical, "_native_reader_path", return_value="fake"))
        self.reader = self.enterContext(patch.object(observation.physical, "read_native", side_effect=self.read))
        self.enterContext(patch.object(observation, "_now", side_effect=self.now))
        self.enterContext(patch.object(observation.time, "monotonic", side_effect=lambda: self.seconds))

    def now(self):
        return self.start+timedelta(seconds=self.seconds)

    def read(self, selection, kind, path, *, samples, native_reader):
        self.assertEqual(selection, self.selection)
        self.assertEqual((samples, native_reader), (1, "fake"))
        index = len(self.calls)
        self.calls.append(kind)
        identity = dict(processId=42, processStartUtcTicks=TICKS, executableSha256=SHA,
                        executablePath=self.target["executablePath"], moduleBaseAddress=1000, moduleSize=63139840)
        started = self.now().isoformat()
        self.seconds += .12
        row = dict(identity=identity, unitKey=KEY, startedAtUtc=started, completedAtUtc=self.now().isoformat())
        report = dict(status="complete", observation=row, schemaVersion=1,
                      contractVersion=observation.CONTRACTS[kind])
        if kind == "player-context":
            row.update(rawLevel=45, levelStatus="numeric-getter-and-presentation-candidate",
                       rawCombat=0, combatCandidate=False, combatStatus="raw-byte-candidate",
                       rawFallbackKey=0, targetKeyCandidate=0, targetUnitIdCandidate=None,
                       targetStatus="raw-getter-zero-candidate", entity=11, owner=22, healthComponent=33,
                       qualification="candidate-only; changed-state, API correspondence and restart unverified")
        else:
            inputs = dict(maximumRaw=18208, baseRaw=18208, recordRevision=3, wrapperRevision=3,
                          gameClock=10., wrapperClock=9., capA=1, capB=1)
            row.update(source=observation.vitals.SOURCE, qualification=observation.vitals.QUALIFICATION,
                       health=dict(status="calculated-candidate", current=18208, maximum=18208,
                                   inputs=inputs, unavailableReason=None), resourceKindCandidate=1)
            for name, suffix in (("energy", "four"), ("mana", "three")):
                row[name] = dict(status="unavailable", inputs=None, maximum=None, current=None,
                                 unavailableReason=f"not-{name}-kind-{suffix}")
            report.update(sourceBuildSha256=SHA, source=row["source"])
        report["qualification"] = row["qualification"]
        self.mutate(index, report)
        path.write_text(json.dumps(report), encoding="utf-8")
        receipt = dict(selection, status="complete", nativeRead=kind, nativeOutput=str(path),
                       nativeValues=observation.physical._native_values(kind, report, current_acquisition=True))
        self.receipt(index, receipt)
        return receipt

    def observe(self, **kwargs):
        result = observation.observe(**dict(self.settings, **kwargs))
        self.assertTrue(result["STOP"])
        self.assertFalse(result["inputSent"] or result["executionEligible"] or result["navigationQualified"])
        self.assertEqual(result["veto"], result["status"] != "no-alert-observed")
        return result

    def test_released_self_only_bracket(self):
        result = self.observe()
        self.assertEqual(result["status"], "no-alert-observed", result)
        self.assertEqual(self.calls, ["player-context", "vitals", "player-context"])
        self.assertEqual(self.select.call_count, 2)
        self.assertEqual(result["combat"], [False, False])
        self.assertEqual(result["unitKey"], str(KEY))
        self.assertEqual(result["health"]["current"], 18208)
        self.assertAlmostEqual(result["elapsedSeconds"], .36)
        for label in ("before", "health", "after"):
            source = result["sources"][label]
            observation.load(source["path"], source["sha256"])
        self.assertEqual(self.observe()["status"], "blocked")

    def test_combat_before_only_after_only_and_unusual_nonzero_byte(self):
        for index, raw in ((0, 1), (2, 1), (0, 255)):
            self.calls.clear()
            self.mutate = lambda i, d: d["observation"].update(rawCombat=raw, combatCandidate=True) if i == index else None
            result = self.observe(output_dir=self.root/f"combat-{index}-{raw}")
            self.assertEqual(result["status"], "veto")
            self.assertEqual(result["reasons"], ["combat-before" if index == 0 else "combat-after"])

    def test_health_loss_death_regeneration_or_changed_maximum_veto(self):
        for current, baseline, reason in ((18207, 18207, "health-below-maximum"),
                                          (0, 0, "zero-health"), (18208, 18207, "health-baseline-not-full")):
            def change(i, d):
                if i == 1:
                    d["observation"]["health"]["current"] = current
                    d["observation"]["health"]["inputs"]["baseRaw"] = baseline
            self.calls.clear()
            self.mutate = change
            result = self.observe(output_dir=self.root/reason)
            self.assertEqual(result["status"], "veto")
            self.assertIn(reason, result["reasons"])
        self.assertIn("maximum-health-changed", self.observe(max_health=18209)["reasons"])

    def test_no_read_on_wrong_epoch_host_or_build(self):
        for args in (dict(start_ticks=TICKS+1), dict(expected_host="OTHER"),
                     dict(unit_key=False), dict(physical_pid=0), dict(max_health=-1)):
            self.assertEqual(self.observe(**args)["status"], "blocked")
        self.target["executableSha256"] = observation.vitals.UPDATED_GAME_SHA
        self.assertEqual(self.observe()["status"], "blocked")
        self.reader.assert_not_called()

    def test_malformed_stale_or_mismatched_reports_veto(self):
        cases = (
            (0, lambda d: d.update(observations=[])),
            (0, lambda d: d["observation"].update(unitKey=KEY+1)),
            (0, lambda d: d["observation"].update(rawCombat=1)),
            (0, lambda d: d["observation"].update(startedAtUtc="2026-12-19T23:59:59.9999999Z")),
            (1, lambda d: d["observation"].update(completedAtUtc="2026-12-20T00:00:00.2400001Z")),
            (1, lambda d: d.update(sourceBuildSha256="F"*64)),
            (1, lambda d: d["observation"]["identity"].update(moduleSize=10)),
            (1, lambda d: d["observation"]["identity"].update(processStartUtcTicks=TICKS+1)),
            (1, lambda d: d["observation"]["health"].update(current=True)),
            (1, lambda d: d["observation"]["health"]["inputs"].update(wrapperRevision=4)),
            (1, lambda d: d["observation"]["health"].update(status="unavailable", current=None,
                                                              maximum=None, unavailableReason="missing")),
            (2, lambda d: d["observation"].update(owner=88)),
            (2, lambda d: d["observation"].update(startedAtUtc=d["observation"]["completedAtUtc"])),
        )
        for n, (index, change) in enumerate(cases):
            with self.subTest(case=n):
                self.calls.clear()
                self.seconds = 0.
                self.mutate = lambda i, d: change(d) if i == index else None
                self.assertEqual(self.observe(output_dir=self.root/str(n))["status"], "blocked")

    def test_projection_mismatch_is_blocked(self):
        self.receipt = lambda i, r: r["nativeValues"].update(combat=False)
        self.assertEqual(self.observe()["status"], "blocked")

    def test_utc_discontinuity_or_future_epoch_is_blocked(self):
        def jump(i, r):
            self.start += timedelta(seconds=.4)
        self.receipt = jump
        result = self.observe()
        self.assertEqual(result["reasons"], ["stale-or-inconsistent-observation"])
        self.target["processStartUtcTicks"] = str(2**63-1)
        result = self.observe(start_ticks=2**63-1, output_dir=self.root/"future")
        self.assertEqual(result["reasons"], ["process-start-after-observation"])
        self.assertEqual(self.calls, ["player-context"])

    def test_stale_bracket_and_postcheck_change_are_blocked(self):
        def delay(i, r):
            self.seconds += .6
        self.receipt = delay
        self.assertEqual(self.observe()["status"], "blocked")
        self.receipt = lambda i, r: None
        self.select.side_effect = [self.selection, dict(self.selection, target=dict(self.target, hwnd=8))]
        self.assertEqual(self.observe(output_dir=self.root/"second")["status"], "blocked")

    def test_cli_status_on_unavailable_reader(self):
        self.reader.side_effect = lambda *a, **kw: {"status": "blocked"}
        with redirect_stdout(io.StringIO()) as stream:
            code = observation.main(["--expected-host", "LEGION", "--physical-pid", "42",
                                     "--start-ticks", str(TICKS), "--unit-key", str(KEY),
                                     "--max-health", "18208", "--output-dir", str(self.root/"CLI")])
        self.assertEqual(code, 2)
        self.assertTrue(json.loads(stream.getvalue())["veto"])


if __name__ == "__main__":
    unittest.main()
