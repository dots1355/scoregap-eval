import itertools
from fractions import Fraction as F
import unittest

from audit import range_labels, mean_label, summarize, unique_keys


class TestAudit(unittest.TestCase):
    def test_extrema_and_thresholds(self):
        # Direct small positive integer intervals. Test every interior integer
        # pairing as well as endpoints, including exact threshold equalities.
        checks = 0
        for lo, hi, c_lo, c_hi, threshold in itertools.product(
            range(1, 7),
            range(1, 7),
            range(1, 7),
            range(1, 7),
            (F(1, 2), F(1), F(11, 10), F(3, 2), F(2)),
        ):
            if lo > hi or c_lo > c_hi:
                continue
            oracle = tuple(
                sorted(
                    {
                        int(F(e, c) > threshold)
                        for e in range(lo, hi + 1)
                        for c in range(c_lo, c_hi + 1)
                    }
                )
            )
            self.assertEqual(
                range_labels({"min": lo, "max": hi}, {"min": c_lo, "max": c_hi}, threshold), oracle
            )
            checks += 1
        self.assertEqual(checks, 2205)

    def test_aggregate_sharpness(self):
        types = ((0,), (1,), (0, 1))
        pairs = list(itertools.product(types, repeat=2))
        for states in itertools.product(pairs, repeat=3):
            rows = [(a[0], b[0], a, b) for a, b in states]
            obs = summarize(rows)["cartesian_count_bounds"]
            # Enumerate all complete binary panels independently.
            feasible = []
            for bits in itertools.product((0, 1), repeat=6):
                if not all(
                    bits[2 * i] in a and bits[2 * i + 1] in b for i, (a, b) in enumerate(states)
                ):
                    continue
                a, b = bits[::2], bits[1::2]
                feasible.append(
                    (
                        sum(x * y for x, y in zip(a, b)),
                        sum(x != y for x, y in zip(a, b)),
                        sum(b) - sum(a),
                    )
                )
            for i, k in enumerate(("both_pass", "discordant", "B_minus_A")):
                values = [v[i] for v in feasible]
                self.assertEqual(obs[k], [min(values), max(values)])

    def test_equality_not_above(self):
        self.assertEqual(mean_label({"mean": "1.1"}, {"mean": "1"}, F("1.1")), 0)
        self.assertEqual(
            range_labels({"min": "1.1", "max": "1.1"}, {"min": "1", "max": "1"}, F("1.1")), (0,)
        )

    def test_duplicate_json(self):
        with self.assertRaises(ValueError):
            unique_keys([("k", 1), ("k", 2)])


if __name__ == "__main__":
    unittest.main()
