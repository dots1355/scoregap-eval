import itertools
import unittest

from audit import compare, index, parse_list, selection_interval


def row(key, **fields):
    result = dict(instance_id=key, repo="r", repo_language="go", base_commit="c",
                  problem_statement="issue", requirements="req", interface="api",
                  patch="p", test_patch="t", fail_to_pass='["x"]',
                  pass_to_pass='["a","b"]', selected_test_files_to_run='["f"]',
                  before_repo_set_cmd="old")
    result.update(fields)
    return result


class VersionAuditTests(unittest.TestCase):
    def test_normalization_and_joint_flags(self):
        old = index([row("1", fail_to_pass="['x']"), row("2"), row("3")])
        new = index([row("1", hard=True, problem_statement="issue\n", pass_to_pass='["b","a"]'),
                     row("2", hard=False, requirements="new", test_patch="new")])
        hard = {"1": new["1"].copy()}
        actual = compare(old, new, hard)
        self.assertEqual(actual["roster"], [3, 2, 1])
        self.assertEqual(actual["prompt_fields"]["problem_statement"]["raw"], 1)
        self.assertEqual(actual["prompt_fields"]["problem_statement"]["strip"], 0)
        self.assertEqual(actual["list_fields"]["fail_to_pass"]["set"], 0)
        self.assertEqual(actual["list_fields"]["pass_to_pass"]["order_only"], 1)
        self.assertEqual(actual["joint_counts"]["all"], {"0000": 1, "1010": 1})

    def test_invalid_roster(self):
        with self.assertRaises(ValueError):
            index([row("a"), row("a")])
        with self.assertRaises(ValueError):
            compare(index([row("a")]), index([row("b", hard=False)]), {})
        with self.assertRaises(ValueError):
            compare(index([row("a")]), index([row("a", hard=True)]), {})
        with self.assertRaises(ValueError):
            compare(index([row("a")]), index([row("a", hard=True)]),
                    index([row("a", hard=True, patch="changed")]))
        with self.assertRaises(ValueError):
            compare(index([row("a")]), index([row("a", hard=False, base_commit="other")]), {})

    def test_parser(self):
        self.assertEqual(parse_list("['a']", True), ["a"])
        for x in ('["a","a"]', '[1]', '"a"', '{"a": 1}'):
            with self.assertRaises(ValueError):
                parse_list(x)
        with self.assertRaises(ValueError):
            parse_list("['a']")
        with self.assertRaises(ValueError):
            parse_list("('a',)", True)

    def test_selection_bounds(self):
        # Exhaustive distinct possible retained pass counts for n <= 8.
        checked = 0
        for n in range(1, 9):
            for m in range(1, n + 1):
                observed = {s: set() for s in range(n + 1)}
                for values in itertools.product((0, 1), repeat=n):
                    observed[sum(values)].add(sum(values[:m]))
                for s, actual in observed.items():
                    lo, hi = selection_interval(n, m, s)
                    self.assertEqual(actual, set(range(lo, hi + 1)))
                    checked += 1
        self.assertEqual(checked, 240)

    def test_invalid_counts(self):
        for args in ((1, 0, 1), (1, 2, 1), (1, 1, 2), (1, 1, -1), (True, 1, 1)):
            with self.assertRaises(ValueError):
                selection_interval(*args)


if __name__ == "__main__":
    unittest.main()
