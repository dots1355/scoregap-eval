from fractions import Fraction as F
from itertools import product
import unittest

from audit import aggregate, audit_run, classify


def row(task, source="result.json", reward=0, minutes=180, checkpoints=None):
    return {
        "task": task,
        "reward_source": source,
        "reward": reward,
        "minutes": minutes,
        "checkpoints": checkpoints or [],
    }


class AuditTests(unittest.TestCase):
    def test_replicating_whole_task_is_not_extra_task_evidence(self):
        original = aggregate([[F(0), F(1)], [F(1)]])
        repeated = aggregate([[F(0), F(1)] * 100, [F(1)]])
        self.assertEqual(original["equal_task_mean"], "0.75000000")
        self.assertEqual(original["equal_task_mean"], repeated["equal_task_mean"])
        self.assertNotEqual(original["event_pooled_mean"], repeated["event_pooled_mean"])

    def test_enumerated_weighting(self):
        cases = 0
        for lengths in product(range(1, 4), repeat=3):
            for bits in product((0, 1), repeat=sum(lengths)):
                pos, groups = 0, []
                for n in lengths:
                    groups.append([F(x) for x in bits[pos : pos + n]])
                    pos += n
                got = aggregate(groups)
                # Direct sum over all equally likely (task, event) selections.
                equal = sum(F(x, len(groups) * len(group)) for group in groups for x in group)
                pooled = F(sum(bits), len(bits))
                self.assertEqual(got["equal_task_mean"], f"{float(equal):.8f}")
                self.assertEqual(got["event_pooled_mean"], f"{float(pooled):.8f}")
                cases += 1
        self.assertEqual(cases, 2744)

    def test_explicit_temporal_boundary_and_reward_source(self):
        cp = [
            {"minutes": -1, "reward": 1},
            {"minutes": 0, "reward": F(1, 2)},
            {"minutes": 30, "reward": F(3, 4)},
            {"minutes": 180, "reward": 1},
            {"minutes": 181, "reward": 1},
            {"minutes": 12, "reward": None},
        ]
        rows = [row("valid", checkpoints=cp, reward=F(3, 4), minutes=182)]
        rows += [row("disq", source="disqualified: test", checkpoints=cp)]
        rows += [row("fallback", source="last checkpoint", checkpoints=cp)]
        rows += [row("blocked", source="policy_blocked: test", checkpoints=cp)]
        rows += [row(f"missing-{i}", source=None, reward=None) for i in range(43)]
        rows += [row(f"reconstruction__{i:02}", checkpoints=cp) for i in range(30)]
        out = audit_run(rows)
        self.assertEqual(out["all_checkpoint_events"]["events"], 3)
        self.assertEqual(out["all_checkpoint_events"]["tasks"], 1)
        self.assertEqual([x["events"] for x in out["time_bins"]], [1, 1, 0, 0, 0, 1])
        self.assertEqual(out["peak_vs_final"]["peak_eq_1"], 1)
        self.assertEqual(out["peak_vs_final"]["final_eq_1"], 0)
        self.assertEqual(out["cohort_counts"]["outside_recorded_duration_excluded"], 1)
        self.assertEqual(out["cohort_counts"]["beyond_180_excluded"], 1)
        self.assertEqual(out["cohort_counts"]["null_events_excluded"], 1)

    def test_invalid_provenance_and_duplicate_roster(self):
        with self.assertRaises(ValueError):
            classify(row("unknown", source="not established"))
        with self.assertRaises(ValueError):
            audit_run([row("duplicate")] * 77)


if __name__ == "__main__":
    unittest.main()
