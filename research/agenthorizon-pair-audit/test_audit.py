from collections import defaultdict
from itertools import product
import unittest
from audit import audit_pairs, bounds, feasible_counts


class BoundTests(unittest.TestCase):
    def test_exhaustive_small_designs(self):
        # All four links and two singleton pools, each absent or one recording.
        # Enumerate all complete correctness panels, summarize their marginals,
        # and compare direct oracle extrema with the analytic bounds.
        designs = checks = 0
        for shape in product((0, 1), repeat=6):
            matrix = [list(shape[:2]), list(shape[2:4])]
            unmatched = list(shape[4:])
            pairs = [(i, j) for i, j in product((0, 1), repeat=2) if matrix[i][j]]
            single = [j for j in (0, 1) if unmatched[j]]
            oracle = defaultdict(list)
            for bits in product((0, 1), repeat=2 * len(pairs) + len(single)):
                pc = [0, 0]
                nc = [0, 0]
                joint = 0
                for k, (i, j) in enumerate(pairs):
                    a, b = bits[2 * k : 2 * k + 2]
                    pc[i] += a
                    nc[j] += b
                    joint += a * b
                for j, b in zip(single, bits[2 * len(pairs) :]):
                    nc[j] += b
                oracle[tuple(pc + nc)].append(joint)
            for key, vals in oracle.items():
                self.assertEqual(
                    bounds(matrix, unmatched, key[:2], key[2:]), [min(vals), max(vals)]
                )
                checks += 1
            designs += 1
        self.assertEqual(designs, 64)
        self.assertGreater(checks, 1000)
        print("Verified", checks, "distinct margin configurations.")

    def test_rounding(self):
        self.assertEqual(feasible_counts("75.6", 287), [217])
        self.assertEqual(feasible_counts("90.6", 318), [288])
        self.assertEqual(feasible_counts("83.5", 236), [197])
        self.assertEqual(feasible_counts("98.7", 532), [525])

    def test_pair_integrity(self):
        def row(uid, instr, step, label):
            return {
                "trajectory_id": uid,
                "instruction_id": instr,
                "steps_id": step,
                "label": label,
                "instruction_source": "" if label == "positive" else "parent",
                "steps_source": "" if label == "positive" else "child",
                "mistake_type": "",
            }

        p = row("1", "a", "a", "positive")
        n1 = row("2", "a", "b", "negative")
        n2 = row("3", "b", "a", "negative")
        self.assertEqual(audit_pairs([[p, n1], [n2]])["matched_pair_matrix"], [[0, 1], [0, 0]])
        with self.assertRaises(ValueError):
            audit_pairs([[p, n1], [n1]])
        with self.assertRaises(ValueError):
            audit_pairs([[p, n1], []])

    def test_infeasible(self):
        with self.assertRaises(ValueError):
            bounds([[1, 0], [0, 0]], [0, 0], [2, 0], [1, 0])


if __name__ == "__main__":
    unittest.main()
