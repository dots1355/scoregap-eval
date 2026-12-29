from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import combinations, product
from math import comb, sqrt
import unittest

from audit import invert_moments, recover


def panels(task_count, extra):
    configurations = set()
    for efforts in product(range(5, 5 + extra + 1), repeat=task_count):
        if sum(efforts) != 5 * task_count + extra:
            continue
        for successes in product(*(range(n + 1) for n in efforts)):
            tally = Counter(zip(efforts, (n - c for n, c in zip(efforts, successes))))
            configurations.add(tuple(sorted((n, f, h) for (n, f), h in tally.items())))
    return configurations


def direct_metrics(groups):
    trials = []
    for n, f, h in groups:
        trials.extend([(0,) * f + (1,) * (n - f)] * h)
    N = len(trials)
    total = sum(map(len, trials))
    rates = [F(sum(row), len(row)) for row in trials]
    mean = F(100 * sum(map(sum, trials)), total)
    s2 = (
        sum(
            sum((F(x) - p) ** 2 for x in row) / (len(row) * (len(row) - 1))
            for row, p in zip(trials, rates)
        )
        / N**2
    )
    values = []
    for k in range(2, 6):
        values.append(
            sum(
                F(sum(any(selection) for selection in combinations(row, k)), comb(len(row), k))
                for row in trials
            )
            / N
        )
    return mean, s2 * 10000, values


def metric_case(groups):
    acc, var, passes = direct_metrics(groups)
    out = {
        "n_trials": sum(n * h for n, f, h in groups),
        "accuracy": str(round(float(acc), 2)),
        "accuracy_stderr": str(round(sqrt(var), 2)),
    }
    out.update({f"pass_at_{k}": str(round(float(v), 4)) for k, v in enumerate(passes, 2)})
    return out


class ReconstructionTests(unittest.TestCase):
    def test_binomial_inversion(self):
        for h in product(range(3), repeat=6):
            moments = [sum(h[f] * comb(f, k) for f in range(6)) for k in range(6)]
            self.assertEqual(invert_moments(moments), list(h))

    def test_exact_balanced_and_unbalanced_rosters(self):
        count = 0
        for n, e in product((1, 2, 3), (0, 1, 2)):
            truth = panels(n, e)
            direct = {groups: direct_metrics(groups) for groups in truth}
            by_cell = defaultdict(set)
            for groups in truth:
                case = metric_case(groups)
                by_cell[tuple(case.items())].add(groups)
            for key, expected in by_cell.items():
                case = dict(key)
                result = {g for g, _, ok in recover(case, tasks=n) if ok}
                self.assertTrue(expected <= result)
                self.assertTrue(result <= truth)
                feasible = set()
                se = F(case["accuracy_stderr"])
                for groups, (a, variance, passk) in direct.items():
                    if (
                        abs(a - F(case["accuracy"])) <= F(1, 200)
                        and max(0, se - F(1, 200)) ** 2 <= variance <= (se + F(1, 200)) ** 2
                        and all(
                            abs(p - F(case[f"pass_at_{k}"])) <= F(1, 20000)
                            for k, p in enumerate(passk, 2)
                        )
                    ):
                        feasible.add(groups)
                self.assertEqual(result, feasible)
                count += 1
        self.assertEqual(count, 685)
        print(f"Verified {count} distinct rounded cells against enumerated panels.")

    def test_incompatible_and_unsupported(self):
        case = metric_case(((5, 0, 1), (5, 5, 1)))
        case["pass_at_5"] = "0"
        self.assertEqual(recover(case, tasks=2), [])
        case["n_trials"] = 13
        with self.assertRaises(ValueError):
            recover(case, tasks=2)


if __name__ == "__main__":
    unittest.main()
