from pathlib import Path
import json
import subprocess
import sys
import unittest

from scoregap.audit import audit, audit_run


class AuditTests(unittest.TestCase):
    def test_reconciled_counts_do_not_hide_extra_row(self):
        path = Path("examples/audit")
        cmd = [sys.executable, "-m", "scoregap.audit", str(path / "roster.csv"),
               str(path / "results.csv"), "--claims", str(path / "claims.csv")]
        result = subprocess.run(cmd, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, (path / "expected.json").read_text())
        report = json.loads(result.stdout)
        run = report["runs"]["demo"]
        self.assertTrue(all(x["matches"] for x in run["count_checks"].values()))
        self.assertEqual(run["missing_ids"], ["d"])
        self.assertEqual(run["error_ids"], ["c"])
        self.assertEqual(run["fixed_roster_bounds"], {
            "low_passes": 1, "high_passes": 3, "denominator": 4,
        })

    def test_duplicates_do_not_become_outcomes(self):
        run = audit_run({"a", "b"}, {"a": ["pass", "fail"], "b": ["pass"]}, None)
        self.assertEqual(run["duplicate_ids"], ["a"])
        self.assertEqual((run["matched_ids"], run["scored_ids"], run["roster_passed"]), (2, 1, 1))
        self.assertEqual(run["fixed_roster_bounds"]["high_passes"], 2)

    def test_require_complete_does_not_relabel_unscored(self):
        roster = {"a", "b", "c", "d"}
        runs = {"demo": {"a": ["pass"], "b": ["unknown"], "c": ["excluded"]}}
        normal = audit(roster, runs, {})
        strict = audit(roster, runs, {}, require_complete=True)
        self.assertTrue(normal["ok"])
        self.assertFalse(strict["ok"])
        self.assertEqual(normal["runs"], strict["runs"])
        self.assertEqual(strict["failed_runs"], [{"run": "demo", "reasons": ["incomplete_roster"]}])
        self.assertEqual(normal["runs"]["demo"]["roster_failed"], 0)

    def test_mismatching_and_orphan_claims_are_detected(self):
        claim = {"export_rows": 1, "export_passed": 1, "roster_passed": 1}
        report = audit({"a"}, {"demo": {"a": ["fail"]}}, {"demo": claim, "orphan": claim})
        self.assertFalse(report["ok"])
        self.assertEqual(report["claims_without_export"], ["orphan"])
        self.assertEqual(report["failed_runs"], [{"run": "demo", "reasons": ["count_mismatch"]}])

    def test_snapshot_not_counted_as_a_ranking(self):
        report = json.loads(Path("examples/audit/minimax_report.json").read_text())
        run = report["runs"]["MiniMax M2.5"]
        self.assertEqual((report["roster_size"], run["export_rows"], run["matched_ids"]), (300, 297, 296))
        self.assertEqual(len(run["missing_ids"]), 4)
        self.assertEqual(run["fixed_roster_bounds"], {"low_passes": 203, "high_passes": 207, "denominator": 300})
        self.assertFalse(report["ok"])
