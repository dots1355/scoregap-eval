import copy
import hashlib
import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "groups"


class GroupsCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        for source in EXAMPLES.glob("*"):
            if source.is_file():
                (self.path / source.name).write_bytes(source.read_bytes())
        self.meta = json.loads((self.path / "metadata.json").read_text())
        self.total = json.loads((self.path / "exact-total.json").read_text())

    def write(self, name, doc):
        (self.path / name).write_text(json.dumps(doc), encoding="utf-8")

    def digest(self, name):
        return hashlib.sha256((self.path / name).read_bytes()).hexdigest()

    def replace_csv(self, name, contents):
        (self.path / name).write_text(contents, encoding="utf-8")
        if name == "roster.csv":
            self.meta["context"]["roster_sha256"] = self.digest(name)
        else:
            self.meta["results_sha256"] = self.digest(name)
        self.write("metadata.json", self.meta)

    def call(self, exact=False, summary_only=False):
        cmd = [sys.executable, "-m", "scoregap.groups",
               str(self.path / "roster.csv"), str(self.path / "results.csv"),
               "--metadata", str(self.path / "metadata.json")]
        if exact:
            cmd += ["--exact-total", str(self.path / "exact-total.json")]
        if summary_only:
            cmd.append("--summary-only")
        return subprocess.run(cmd, capture_output=True, text=True)

    def valid(self, exact=False):
        result = self.call(exact)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def invalid(self, exact=False):
        result = self.call(exact)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("scoregap.groups:", result.stderr)

    def test_example_and_receipts(self):
        report = self.valid(True)
        overall = report["overall"]
        self.assertEqual(overall["unconstrained_mixed_group_bounds"], {"min": 0, "max": 2})
        self.assertEqual(overall["conditional_on_exact_total"]["mixed_group_bounds"],
                         {"min": 2, "max": 2})
        self.assertEqual(overall["status_counts"]["required_scorer_missing"], 1)
        self.assertEqual(overall["status_counts"]["absent"], 3)
        self.assertEqual(overall["known_slots"], 2)
        self.assertEqual(overall["unknown_slots"], 6)
        for row in report["families_unconstrained"]:
            self.assertEqual(row["unconstrained_mixed_group_bounds"], {"min": 0, "max": 1})
        for name, fingerprint in report["sha256"].items():
            file = {"roster": "roster.csv", "results": "results.csv", "metadata": "metadata.json",
                    "exact_total": "exact-total.json"}[name]
            self.assertEqual(fingerprint, self.digest(file))
        self.assertIsNone(self.valid()["overall"]["conditional_on_exact_total"])

    def test_summary_only(self):
        full = self.valid(True)
        summary = self.call(True, summary_only=True)
        self.assertEqual(summary.returncode, 0, summary.stderr)
        expected = {**full, "groups_unconstrained": None}
        self.assertEqual(json.loads(summary.stdout), expected)

    def test_bad_rows(self):
        header = "group_id,slot_id,outcome\n"
        for row in ("a,1,0.5", "a,1,1", "a,1,0", "a,1,N/A", "a,1,absent",
                    "x,1,pass", "a,9,pass", "a,1,pass\na,1,fail",
                    "a,1,", "a,1,pass,1", " a,1,pass", "a,1,pass "):
            with self.subTest(row=row):
                self.replace_csv("results.csv", header + row + "\n")
                self.invalid()
        self.replace_csv("results.csv", "group_id,slot_id,outcome,raw_fallback\na,1,required_scorer_missing,1\n")
        self.invalid()

    def test_statuses_and_all_absent(self):
        self.replace_csv("results.csv", "group_id,slot_id,outcome\na,1,pass\na,2,fail\na,3,invalid\na,4,excluded\nb,1,unknown\nb,2,required_scorer_missing\nb,3,error\nb,4,not_run\n")
        overall = self.valid()["overall"]
        self.assertEqual(overall["known_slots"], 2)
        self.assertEqual(overall["observed_mixed_groups"], 1)
        self.assertEqual(overall["unconstrained_mixed_group_bounds"], {"min":1, "max":2})
        self.assertEqual(sum(overall["status_counts"].values()), 8)
        self.replace_csv("results.csv", "group_id,slot_id,outcome\n")
        overall = self.valid()["overall"]
        self.assertEqual(overall["status_counts"]["absent"], 8)
        self.assertEqual(overall["unconstrained_mixed_group_bounds"], {"min":0, "max":2})

    def test_bad_roster(self):
        for rows in ("", "a,1,math\na,1,math\n", "a,1,math\na,2,code\n", "a,1,math "):
            self.replace_csv("roster.csv", "group_id,slot_id,family\n" + rows)
            self.invalid()

    def test_exact_context_mismatches(self):
        for field in self.total["context"]:
            with self.subTest(field=field):
                receipt = copy.deepcopy(self.total)
                receipt["context"][field] = "wrong"
                self.write("exact-total.json", receipt)
                self.invalid(True)
        for field, value in (("schema_version", True), ("planned_slots", 8.0),
                             ("planned_slots", 7), ("total_passes", 4.0),
                             ("total_passes", True), ("total_passes", -1),
                             ("total_passes", 7), ("rounded_mean", 0.5)):
            receipt = copy.deepcopy(self.total)
            receipt[field] = value
            self.write("exact-total.json", receipt)
            self.invalid(True)
        self.write("exact-total.json", self.total)
        self.valid(True)

    def test_metadata_hash_and_json(self):
        (self.path / "results.csv").write_text("group_id,slot_id,outcome\n")
        self.invalid()
        self.replace_csv("results.csv", "group_id,slot_id,outcome\n")
        self.meta["context"]["metric_kind"] = "composite_reward"
        self.write("metadata.json", self.meta)
        self.invalid()
        self.meta["context"]["metric_kind"] = "final_scalar_binary"
        self.meta["context"]["run_id"] = " "
        self.write("metadata.json", self.meta)
        self.invalid()
        (self.path / "metadata.json").write_text('{"schema_version":1,"schema_version":1}')
        self.invalid()

    def test_complete_and_singleton(self):
        self.replace_csv("roster.csv", "group_id,slot_id,family\na,1,math\na,2,math\nb,1,code\n")
        self.replace_csv("results.csv", "group_id,slot_id,outcome\na,1,pass\na,2,fail\nb,1,pass\n")
        overall = self.valid()["overall"]
        self.assertEqual(overall["singleton_groups"], 1)
        self.assertEqual(overall["complete_groups"], 2)
        self.assertEqual(overall["unconstrained_mixed_group_bounds"], {"min":1, "max":1})

    def test_end_to_end_oracle(self):
        # Compare a full CLI report (including family assignment) with direct
        # enumeration, independently of the GroupCounts/DP implementation.
        rng = random.Random(317)
        outcomes = ("pass", "fail", "unknown", "required_scorer_missing", "absent")
        for trial in range(24):
            groups = [[rng.choice(outcomes) for _ in range(rng.randint(1, 4))]
                      for _ in range(3)]
            families = ("数学", "code", "数学")
            ids = [(g, s) for g, row in enumerate(groups) for s in range(len(row))]
            holes = [(g, s) for g, s in ids if groups[g][s] not in ("pass", "fail")]
            known = sum(groups[g][s] == "pass" for g, s in ids)
            total = rng.randint(known, known + len(holes))

            roster = "family,slot_id,group_id\n"
            results = "outcome,slot_id,group_id\n"
            for g, s in reversed(ids):
                roster += f"{families[g]},{s},g{g}\n"
                if groups[g][s] != "absent":
                    results += f"{groups[g][s]},{s},g{g}\n"
            self.replace_csv("roster.csv", roster)
            self.replace_csv("results.csv", results)
            self.total["context"] = copy.deepcopy(self.meta["context"])
            self.total["planned_slots"] = len(ids)
            self.total["total_passes"] = total
            self.write("exact-total.json", self.total)

            all_mix, constrained = [], []
            per_family = {name: [] for name in families}
            for bits in itertools.product((0, 1), repeat=len(holes)):
                filled = [[int(v == "pass") for v in row] for row in groups]
                for (g, s), val in zip(holes, bits):
                    filled[g][s] = val
                mixed = [0 < sum(row) < len(row) for row in filled]
                all_mix.append(sum(mixed))
                if sum(map(sum, filled)) == total:
                    constrained.append(sum(mixed))
                for family in per_family:
                    per_family[family].append(sum(m for m, f in zip(mixed, families) if f == family))
            report = self.valid(True)
            bounds = lambda xs: {"min": min(xs), "max": max(xs)}
            self.assertEqual(report["overall"]["unconstrained_mixed_group_bounds"], bounds(all_mix))
            self.assertEqual(report["overall"]["conditional_on_exact_total"]["mixed_group_bounds"],
                             bounds(constrained))
            for row in report["families_unconstrained"]:
                self.assertEqual(row["unconstrained_mixed_group_bounds"], bounds(per_family[row["family"]]))
            self.assertEqual(report, self.valid(True))

    def test_equal_component_marginals_not_equal_scalar_mix(self):
        counts = [0, 0, 0]
        for bits in itertools.product((0, 1), repeat=8):
            heads = list(zip(bits[::2], bits[1::2]))
            if sum(bits[::2]) == sum(bits[1::2]) == 2:
                scalar = [sum(pair) / 2 for pair in heads]
                counts[int(scalar[0] != scalar[1]) + int(scalar[2] != scalar[3])] += 1
        self.assertEqual(counts, [8, 8, 20])


if __name__ == "__main__":
    unittest.main()
