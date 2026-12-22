import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scoregap.topk import Run, rank_report


def ranks(totals, tie):
    return [
        1 + sum(s > t or s == t and (tie == "conservative" or tie == "fixed" and j < i)
                for j, s in enumerate(totals) if i != j)
        for i, t in enumerate(totals)
    ]


class TopKTests(unittest.TestCase):
    def test_all_partial_panels(self):
        # 3 runs x 2 tasks, including entirely unobserved rivals.
        tasks = ("t1", "t2")
        names = ("A", "B", "C")
        for partial in itertools.product((0, 1, None), repeat=6):
            runs = [
                Run(name, partial[2*i:2*i+2].count(1),
                    tuple(t for t, x in zip(tasks, partial[2*i:2*i+2]) if x is None))
                for i, name in enumerate(names)
            ]
            holes = [i for i, x in enumerate(partial) if x is None]
            completions = []
            for bits in itertools.product((0, 1), repeat=len(holes)):
                filled = list(partial)
                for j, bit in zip(holes, bits):
                    filled[j] = bit
                completions.append(([sum(filled[2*i:2*i+2]) for i in range(3)], sum(bits)))
            for tie in ("shared", "conservative", "fixed"):
                outcomes = [(ranks(scores, tie), cost) for scores, cost in completions]
                for k in (1, 2, 3):
                    for i, row in enumerate(rank_report(runs, k, tie)):
                        observed = [rank[i] for rank, _ in outcomes]
                        self.assertEqual((row["best_rank"], row["worst_rank"]),
                                         (min(observed), max(observed)))
                        self.assertEqual(row["possible_top_k"], min(observed) <= k)
                        self.assertEqual(row["guaranteed_top_k"], max(observed) <= k)
                        costs = [cost for rank, cost in outcomes if rank[i] > k]
                        witness = row["exclusion_witness"]
                        if not costs:
                            self.assertIsNone(witness)
                            continue
                        scores = [r.passed for r in runs]
                        charged = 0
                        for rival in witness["rivals_ahead"]:
                            j = names.index(rival["run"])
                            self.assertNotEqual(i, j)
                            self.assertEqual(len(set(rival["pass_task_ids"])),
                                             len(rival["pass_task_ids"]))
                            self.assertTrue(set(rival["pass_task_ids"]) <= set(runs[j].unknown))
                            charged += len(rival["pass_task_ids"])
                            scores[j] += len(rival["pass_task_ids"])
                        self.assertEqual(charged, min(costs))
                        self.assertEqual(witness["minimum_unknown_passes"], min(costs))
                        self.assertGreater(ranks(scores, tie)[i], k)

    def test_cli_explicit_unobserved_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/"roster.csv").write_text("task_id\nt1\nt2\n")
            (p/"results.csv").write_text("run,task_id,outcome\nA,t1,pass\n")
            (p/"runs.csv").write_text("run\nB\nA\n")
            cmd = [sys.executable, "-m", "scoregap.topk", str(p/"roster.csv"),
                   str(p/"results.csv")]
            call = lambda *a: subprocess.run([*cmd, *a], capture_output=True, text=True)
            first = call()
            self.assertEqual(first.returncode, 0)
            self.assertEqual(json.loads(first.stdout)["scope"], "observed_runs_only")
            self.assertEqual(call("--tie", "fixed").returncode, 2)
            result = call("--runs", str(p/"runs.csv"), "--tie", "fixed")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["priority"], ["B", "A"])
            self.assertEqual(report["scope"], "planned_runs")
            self.assertEqual(report["runs"][0]["unknown"], 2)
            self.assertEqual(report["runs"][1]["worst_rank"], 2)
            (p/"results.csv").write_text("run,task_id,outcome\n")
            self.assertEqual(call("--runs", str(p/"runs.csv")).returncode, 0)
            for row in ("C,t1,pass", "A,t9,pass", "A,t1,error", "A,t1,pass\nA,t1,pass"):
                (p/"results.csv").write_text("run,task_id,outcome\n"+row+"\n")
                self.assertEqual(call("--runs", str(p/"runs.csv")).returncode, 2)
            (p/"runs.csv").write_text("run\nA\nA\n")
            self.assertEqual(call("--runs", str(p/"runs.csv")).returncode, 2)


if __name__ == "__main__":
    unittest.main()
