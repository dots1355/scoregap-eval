import itertools
import random
import unittest

from scoregap.group_bounds import GroupCounts, mixed_group_bounds


def panels(rows):
    return [GroupCounts(len(row), row.count(1), row.count(0)) for row in rows]


def oracle(rows):
    data = [v for row in rows for v in row]
    holes = [i for i, v in enumerate(data) if v is None]
    answers = {}
    for bits in itertools.product((0, 1), repeat=len(holes)):
        filled = data[:]
        for i, v in zip(holes, bits):
            filled[i] = v
        start = mixed = 0
        for row in rows:
            values = filled[start:start+len(row)]
            mixed += 0 in values and 1 in values
            start += len(row)
        answers.setdefault(sum(filled), set()).add(mixed)
    return answers


class GroupBoundsTests(unittest.TestCase):
    def check_panel(self, rows):
        groups = panels(rows)
        expected = oracle(rows)
        possible = set().union(*expected.values())
        self.assertEqual(mixed_group_bounds(groups), (min(possible), max(possible)))
        for total, outcomes in expected.items():
            self.assertEqual(mixed_group_bounds(groups, total), (min(outcomes), max(outcomes)))
        for total in set(range(-1, sum(map(len, rows))+2)) - expected.keys():
            with self.assertRaises(ValueError):
                mixed_group_bounds(groups, total)

    def test_exhaustive_three_by_three(self):
        for bits in itertools.product((0, 1, None), repeat=9):
            self.check_panel([bits[i:i+3] for i in (0, 3, 6)])

    def test_unequal_groups_and_singletons(self):
        rng = random.Random(20261224)
        for _ in range(300):
            groups = [[rng.choice((0, 1, None)) for _ in range(n)] for n in (1, 2, 4, 5)]
            self.check_panel(groups)

    def test_same_exact_mean_different_identification(self):
        a = panels([[0, None, None, None], [0, None, None, None]])
        b = panels([[1, 1, None, None], [0, 0, None, None]])
        self.assertEqual(mixed_group_bounds(a), (0, 2))
        self.assertEqual(mixed_group_bounds(a, 4), (2, 2))
        self.assertEqual(mixed_group_bounds(b, 4), (0, 2))
        self.assertEqual(oracle([[1, 1, None, None], [0, 0, None, None]])[4], {0, 2})

    def test_invalid_and_constant(self):
        for bad in ((0, 0, 0), (3, 2, 2), (2, -1, 0), (3, 1.5, 0)):
            with self.assertRaises(ValueError):
                GroupCounts(*bad)
        with self.assertRaises(ValueError):
            mixed_group_bounds([])
        self.assertEqual(mixed_group_bounds([GroupCounts(8, 4, 4)] * 10_000, 40_000), (10_000, 10_000))
        self.assertEqual(mixed_group_bounds([GroupCounts(1, 0, 0)] * 10_000, 5_000), (0, 0))

    def test_large_mixed_count_with_zero_budget(self):
        # Lower bound can exceed the number of DP states.
        self.assertEqual(mixed_group_bounds([GroupCounts(2, 1, 0)] * 100, 100), (100, 100))
        self.assertEqual(mixed_group_bounds([GroupCounts(2, 0, 1)] * 100, 100), (100, 100))

    def test_work_and_memory_limits(self):
        for groups, total in [([GroupCounts(1_000_000, 0, 0)], 500_000),
                              ([GroupCounts(8, 0, 0)] * 5000, 20000)]:
            with self.assertRaisesRegex(ValueError, "work limit"):
                mixed_group_bounds(groups, total)
            self.assertEqual(mixed_group_bounds(groups), (0, len(groups)))

    def test_against_direct_dynamic_program(self):
        rng = random.Random(241224)
        for _ in range(60):
            groups = []
            for _ in range(rng.randint(4, 30)):
                n = rng.randint(1, 12)
                p = rng.randrange(n + 1)
                f = rng.randrange(n - p + 1)
                groups.append(GroupCounts(n,p,f))
            states = {0: (0,0)}
            for g in groups:
                following = {}
                for used, (lo,hi) in states.items():
                    for x in range(g.unknown + 1):
                        key, gain = used + x, int(0 < g.passed + x < g.slots)
                        a,b = following.get(key,(float("inf"),-1))
                        following[key] = (min(a,lo+gain),max(b,hi+gain))
                states = following
            known = sum(g.passed for g in groups)
            for x in (0, max(states)//2, max(states)):
                self.assertEqual(mixed_group_bounds(groups,known+x),states[x])
