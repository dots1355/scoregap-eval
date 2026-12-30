from collections import defaultdict
from fractions import Fraction as F
from itertools import product
import unittest

from gate import margin_bounds, screening, witness


class GateTests(unittest.TestCase):
    def test_all_small_set_panels(self):
        count = 0
        for n in range(1, 5):
            outcomes = defaultdict(set)
            sets = [
                set(i for i, bit in enumerate(bits) if bit) for bits in product((0, 1), repeat=n)
            ]
            for a, b, c in product(sets, repeat=3):
                outcomes[len(a), len(b), len(c)].add(len(a & (b | c)))
                count += 1
            for (a, b, c), values in outcomes.items():
                lo, hi = margin_bounds(n, a, [b, c])
                self.assertEqual((lo, hi), (min(values), max(values)))
                self.assertEqual(values, set(range(lo, hi + 1)))
                for upper, expected in ((False, lo), (True, hi)):
                    x, groups = witness(n, a, [b, c], upper)
                    self.assertEqual((len(x), *map(len, groups)), (a, b, c))
                    self.assertEqual(len(x & set.union(*groups)), expected)
        self.assertEqual(count, 4680)

    def test_independent_probability_by_direct_outcome_enumeration(self):
        # Individual bit-level oracle, no binomial CDF or products of gate marginals.
        cases = 0
        for n in (1, 2, 3):
            for p, q, r in product((F(1, 4), F(1, 2), F(3, 4)), repeat=3):
                for a, b in product(range(n + 1), repeat=2):
                    expected = F(0)
                    for bits in product((0, 1), repeat=3 * n):
                        if sum(bits[:n]) > a or max(sum(bits[n : 2 * n]), sum(bits[2 * n :])) < b:
                            continue
                        w = F(1)
                        for x, prob in zip(bits, [p] * n + [q] * n + [r] * n):
                            w *= prob if x else 1 - prob
                        expected += w
                    result = screening(n, a, b, p, [q, r])
                    self.assertEqual(result["independent_gate_probability"], expected)
                    self.assertLessEqual(result["arbitrary_cross_model_dependence_lower"], expected)
                    self.assertGreaterEqual(
                        result["arbitrary_cross_model_dependence_upper"], expected
                    )
                    cases += 1
        self.assertEqual(cases, 783)

    def test_equal_half_not_evidence_of_difficulty(self):
        r = screening(5, 2, 3, "1/2", ["1/2"] * 2)
        self.assertEqual(r["independent_gate_probability"], F(3, 8))
        self.assertEqual(r["independent_two_batch_joint_probability"], F(9, 64))
        self.assertEqual(r["arbitrary_cross_model_dependence_lower"], 0)
        self.assertEqual(r["arbitrary_cross_model_dependence_upper"], F(1, 2))

    def test_reject_invalid_inputs(self):
        for args in [(0, 0, [0]), (8, 9, [0]), (8, 0, []), (8, 0, [True])]:
            with self.assertRaises(ValueError):
                margin_bounds(*args)
        for args in [
            (5, 2, 3, "-1/2", ["1/2"]),
            (5, 2, 6, 0, [1]),
            (5, 2, 3, 0.5, [1]),
            (5, 2, 3, 1, []),
        ]:
            with self.assertRaises(ValueError):
                screening(*args)


if __name__ == "__main__":
    unittest.main()
