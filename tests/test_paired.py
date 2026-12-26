import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path

from scoregap.paired import PairAudit, STATUSES


SYMBOLS = ("fail", "pass", "unknown")


def completions(labels):
    return product(*[(0, 1) if s == "unknown" else (int(s == "pass"),)
                     for s in labels])


def truth_metrics(a, b):
    return (sum(x != y for x, y in zip(a, b)), sum(x > y for x, y in zip(a, b)),
            sum(x < y for x, y in zip(a, b)), sum(b) - sum(a))


def expected(rows):
    return {name: {"min": min(values), "max": max(values)}
            for name, values in zip(("disagreements", "a_only_positive", "b_only_positive", "b_minus_a"), zip(*rows))}


class PairedTests(unittest.TestCase):
    def test_exhaustive_single_group(self):
        for size in range(1, 5):
            for pattern in product(SYMBOLS, repeat=2 * size):
                a, b = pattern[:size], pattern[size:]
                audit = PairAudit()
                audit.add(a, b)
                report = audit.report()
                slots, groups, any_wrong = [], [], []
                for x, y in product(completions(a), completions(b)):
                    slots.append(truth_metrics(x, y))
                    groups.append(truth_metrics((int(len(set(x)) == 2),),
                                                (int(len(set(y)) == 2),)))
                    any_wrong.append(int(x != y))
                self.assertEqual(report["slot_completion_bounds"], expected(slots), pattern)
                self.assertEqual(report["mixed_status_completion_bounds"], expected(groups), pattern)
                self.assertEqual(report["groups_with_any_slot_disagreement_bounds"],
                                 {"min": min(any_wrong), "max": max(any_wrong)}, pattern)

    def test_multigroup_aggregation(self):
        for pattern in product(SYMBOLS, repeat=6):
            a, b = pattern[:3], pattern[3:]
            audit = PairAudit()
            audit.add(a[:2], b[:2])
            audit.add(a[2:], b[2:])
            report = audit.report()
            slots, groups, any_wrong = [], [], []
            for x, y in product(completions(a), completions(b)):
                slots.append(truth_metrics(x, y))
                groups.append(truth_metrics((int(x[0] != x[1]), 0),
                                            (int(y[0] != y[1]), 0)))
                any_wrong.append(int(x[:2] != y[:2]) + int(x[2:] != y[2:]))
            self.assertEqual(report["slot_completion_bounds"], expected(slots))
            self.assertEqual(report["mixed_status_completion_bounds"], expected(groups))
            self.assertEqual(report["groups_with_any_slot_disagreement_bounds"],
                             {"min": min(any_wrong), "max": max(any_wrong)})

    def test_complete_subset_and_offsets(self):
        audit = PairAudit()
        audit.add(["pass", "fail"], ["fail", "pass"])
        audit.add(["pass", "pass", "error"], ["fail", "fail", "absent"])
        audit.add(["fail", "unknown", "fail"], ["pass", "invalid", "pass"])
        audit.add(["fail"], ["pass"])
        report = audit.report()
        self.assertEqual(report["both_known_slots"], 7)
        self.assertEqual(report["both_complete_groups"], 2)
        self.assertEqual(report["both_known_slot_offset"], {
            "disagreements": 7, "b_minus_a_passes": 1, "pooled": 6,
            "within_groups": 2, "between_groups": 4})
        self.assertEqual(report["slot_status_pairs"]["error"]["absent"], 1)
        self.assertEqual(report["slot_status_pairs"]["unknown"]["invalid"], 1)
        self.assertEqual(report["both_complete_group_mixed_pairs"]["mixed"]["mixed"], 1)
        self.assertEqual(report["both_complete_group_mixed_pairs"]["nonmixed"]["nonmixed"], 1)
        self.assertEqual(report["both_complete_groups_with_any_slot_disagreement"], 2)
        self.assertEqual(report["both_complete_group_slot_pairs"]["fail"]["pass"], 2)

    def test_unresolved_not_always_incomplete(self):
        audit = PairAudit()
        audit.add(["unknown"], ["not_run"])
        audit.add(["pass", "fail", "excluded"], ["pass", "fail", "required_scorer_missing"])
        r = audit.report()
        self.assertEqual(r["both_complete_groups"], 0)
        self.assertEqual(r["mixed_status_pairs"]["nonmixed"]["nonmixed"], 1)
        self.assertEqual(r["mixed_status_pairs"]["mixed"]["mixed"], 1)

    def test_swap_symmetry(self):
        forward, reverse = PairAudit(), PairAudit()
        rows = [
            (["pass", "fail", "invalid"], ["pass", "pass", "fail"]),
            (["absent"], ["unknown"]),
            (["fail", "pass"], ["pass", "fail"]),
        ]
        for a, b in rows:
            forward.add(a, b)
            reverse.add(b, a)
        x, y = forward.report(), reverse.report()
        for key in ("slot_status_pairs", "mixed_status_pairs",
                    "both_complete_group_mixed_pairs", "both_known_slot_pairs"):
            for a in x[key]:
                for b in x[key][a]:
                    self.assertEqual(x[key][a][b], y[key][b][a])
        for key in ("slot_completion_bounds", "mixed_status_completion_bounds"):
            self.assertEqual(x[key]["disagreements"], y[key]["disagreements"])
            self.assertEqual(x[key]["a_only_positive"], y[key]["b_only_positive"])
            self.assertEqual(x[key]["b_only_positive"], y[key]["a_only_positive"])
            self.assertEqual(x[key]["b_minus_a"]["min"], -y[key]["b_minus_a"]["max"])
            self.assertEqual(x[key]["b_minus_a"]["max"], -y[key]["b_minus_a"]["min"])
        self.assertEqual(x["groups_with_any_slot_disagreement_bounds"],
                         y["groups_with_any_slot_disagreement_bounds"])

    def test_all_status_pairs_are_retained(self):
        audit = PairAudit()
        for a, b in product(STATUSES, repeat=2):
            audit.add([a], [b])
        r = audit.report()
        self.assertEqual(r["slots"], len(STATUSES)**2)
        self.assertEqual(r["both_known_slots"], 4)
        self.assertTrue(all(count == 1 for row in r["slot_status_pairs"].values()
                            for count in row.values()))
        self.assertEqual(r["mixed_status_pairs"]["nonmixed"]["nonmixed"],
                         len(STATUSES)**2)
        self.assertEqual(r["slot_completion_bounds"]["disagreements"],
                         {"min": 2, "max": len(STATUSES)**2 - 2})

    def test_invalid_does_not_mutate(self):
        audit = PairAudit()
        for a, b in [([], []), (["pass"], []), (["bogus"], ["pass"])]:
            with self.assertRaises(ValueError):
                audit.add(a, b)
        self.assertEqual(audit.report()["groups"], 0)


class PairedCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        samples = Path(__file__).resolve().parents[1] / "examples" / "paired"
        for p in samples.iterdir():
            if p.is_file():
                (self.path / p.name).write_bytes(p.read_bytes())

    def call(self, by_family=False):
        cmd = [sys.executable, "-m", "scoregap.paired",
               str(self.path / "roster.csv"), str(self.path / "a.csv"),
               str(self.path / "b.csv"), "--metadata-a", str(self.path / "metadata-a.json"),
               "--metadata-b", str(self.path / "metadata-b.json")]
        if by_family:
            cmd.append("--by-family")
        return subprocess.run(cmd, capture_output=True, text=True)

    def rebind(self, key, text):
        path = self.path / f"{key}.csv"
        path.write_text(text)
        mpath = self.path / f"metadata-{key}.json"
        m = json.loads(mpath.read_text())
        m["results_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        mpath.write_text(json.dumps(m))

    def test_cli_aligned_order_and_family(self):
        result = self.call(True)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        r = report["overall"]
        self.assertEqual(r["slots"], 8)
        self.assertEqual(r["groups"], 4)
        self.assertEqual(r["both_known_slots"], 4)
        self.assertEqual(r["both_complete_groups"], 1)
        self.assertEqual(r["both_known_slot_pairs"]["pass"]["fail"], 1)
        self.assertEqual(r["both_known_slot_pairs"]["fail"]["pass"], 1)
        self.assertEqual(r["mixed_status_pairs"]["mixed"]["mixed"], 2)
        self.assertEqual(r["mixed_status_pairs"]["nonmixed"]["nonmixed"], 1)
        self.assertEqual(r["mixed_status_pairs"]["unresolved"]["nonmixed"], 0)
        self.assertEqual(r["mixed_status_pairs"]["unresolved"]["unresolved"], 1)
        self.assertEqual(sum(x["slots"] for x in report["families"]), 8)
        self.assertEqual(json.loads(self.call().stdout)["overall"], r)

    def test_cli_family_additivity_and_context_receipts(self):
        result = self.call(True)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        overall, families = report["overall"], report["families"]
        # Every count/bound is additive except pooled and between-group offsets,
        # where opposite differences can additionally cancel across families.
        def compare(node, path=()):
            if isinstance(node, dict):
                for key, val in node.items():
                    compare(val, (*path, key))
            elif path not in (("both_known_slot_offset", "pooled"),
                              ("both_known_slot_offset", "between_groups")):
                def access(family):
                    for key in path:
                        family = family[key]
                    return family
                self.assertEqual(node, sum(map(access, families)), path)
        compare(overall)
        self.assertNotEqual(report["contexts"]["a"]["metric_id"],
                            report["contexts"]["b"]["metric_id"])
        names = {"roster":"roster.csv", "a":"a.csv", "b":"b.csv",
                 "metadata_a":"metadata-a.json", "metadata_b":"metadata-b.json"}
        for key, name in names.items():
            self.assertEqual(report["sha256"][key],
                             hashlib.sha256((self.path / name).read_bytes()).hexdigest())

    def test_cli_offset_can_cancel_only_across_families(self):
        # g1 A-only in math, g2 B-only in code; all other slots absent both.
        header = "group_id,slot_id,outcome\n"
        self.rebind("a", header + "g1,1,pass\ng2,1,fail\n")
        self.rebind("b", header + "g1,1,fail\ng2,1,pass\n")
        result = self.call(True)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        overall = report["overall"]["both_known_slot_offset"]
        self.assertEqual(overall, {"disagreements": 2, "b_minus_a_passes": 0,
                                   "pooled": 2, "within_groups": 0, "between_groups": 2})
        self.assertEqual(sum(x["both_known_slot_offset"]["pooled"]
                             for x in report["families"]), 0)

    def test_cli_rejects_nonmatching_hash_and_context(self):
        p = self.path / "metadata-b.json"
        doc = json.loads(p.read_text())
        for key in ("run_id", "stage", "roster_sha256", "denominator", "metric_kind"):
            bad = {**doc, "context": {**doc["context"], key: "different"}}
            p.write_text(json.dumps(bad))
            result = self.call()
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, "")
        p.write_text(json.dumps(doc))
        (self.path / "b.csv").write_text("group_id,slot_id,outcome\n")
        self.assertEqual(self.call().returncode, 2)

    def test_cli_invalid_and_absent(self):
        header = "group_id,slot_id,outcome\n"
        for side in ("a", "b"):
            for row in ("g1,1,pass\ng1,1,fail", "g1,9,fail", "g1,1,0",
                        "g1,1,absent", "g1,1,pass "):
                with self.subTest(side=side, row=row):
                    self.rebind(side, header + row + "\n")
                    result = self.call()
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
            self.rebind(side, header)
        self.rebind("b", header)
        result = self.call()
        self.assertEqual(result.returncode, 0, result.stderr)
        r = json.loads(result.stdout)["overall"]
        self.assertEqual(r["both_known_slots"], 0)
        self.assertEqual(r["groups_with_any_slot_disagreement_bounds"], {"min": 0, "max": 4})


if __name__ == "__main__":
    unittest.main()
