from fractions import Fraction
from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scoregap.core import Comparison, Run
from scoregap.inputs import load_results, load_roster
from scoregap.render import render


class BoundsTests(unittest.TestCase):
    def test_every_four_task_pattern(self):
        n = 4
        patterns = tuple(product(("pass", "fail", "unknown"), repeat=n))

        def possible(pattern):
            k, u = pattern.count("pass"), pattern.count("unknown")
            return range(k, k + u + 1)

        for a, b in product(patterns, repeat=2):
            p = Comparison(Run("A", a.count("pass"), a.count("fail"), n),
                           Run("B", b.count("pass"), b.count("fail"), n))
            gaps = [Fraction(x - y, n) for x, y in product(possible(a), possible(b))]
            self.assertEqual((p.low, p.high), (min(gaps), max(gaps)))

    def test_open_ends_are_not_flips(self):
        p = Comparison(Run("A", 4, 1, 10), Run("B", 4, 6, 10))
        self.assertEqual(p.verdict, "A wins or ties")
        self.assertFalse(p.can_reverse)
        self.assertEqual(Comparison(p.b, p.b).verdict, "Tie")

    def test_no_observations_has_no_observed_rate(self):
        r = Run("Unknown", 0, 0, 5)
        self.assertIsNone(r.observed_rate)
        self.assertEqual((r.low, r.high), (0, 1))

    def test_html_escapes_model_names(self):
        r = Run('<script>alert("x")</script>', 0, 1, 1)
        html = render((r,), ())
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)


class InputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def file(self, name, content):
        path = self.base / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_rejects_non_roster_id_and_duplicate(self):
        for contents, expected in [
            ("run,task_id,outcome\na,bad,pass\n", "outside the roster"),
            ("run,task_id,outcome\na,t1,pass\na,t1,fail\n", "duplicate task"),
        ]:
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                load_results(self.file("out.csv", contents), {"t1"})

    def test_rejects_duplicate_roster(self):
        with self.assertRaisesRegex(ValueError, "duplicate task"):
            load_roster(self.file("roster.csv", "task_id\nt1\nt1\n"))

    def test_accepts_reordered_columns_and_unknown(self):
        path = self.file("out.csv", "outcome,task_id,run\nunknown,t1,A\n")
        self.assertEqual(load_results(path, {"t1"}), {"A": {"t1": "unknown"}})

    def test_cli_exit_codes_and_output(self):
        roster = self.file("roster.csv", "task_id\n1\n2\n3\n")
        result = self.file("result.csv", "run,task_id,outcome\nA,1,pass\nB,1,pass\nB,2,pass\nB,3,fail\n")
        report = self.base / "report.html"
        cmd = [sys.executable, "-m", "scoregap", str(roster), str(result),
               "--html", str(report), "--fail-on-reversal"]
        run = subprocess.run(cmd, capture_output=True, text=True, check=False)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("1 of 1", run.stdout)
        self.assertIn("Either can win", report.read_text(encoding="utf-8"))
        again = subprocess.run(cmd, capture_output=True, text=True, check=False)
        self.assertEqual(again.returncode, 2)
        self.assertIn("File exists", again.stderr)


if __name__ == "__main__":
    unittest.main()
