import itertools
import unittest

from scoregap.firsterror import FirstErrorAudit, first_positions, trajectory_bounds


def complete(labels):
    options = [(x,) if x is not None else (-1, 0, 1) for x in labels]
    return itertools.product(*options)


def index(full):
    try:
        return full.index(-1)
    except ValueError:
        return None


def oracle(r, a, b, status_a, status_b):
    triples = itertools.product(complete(r), complete(a), complete(b))
    values = []
    for x, y, z in triples:
        am = int(status_a != "failed" and index(x) == index(y))
        bm = int(status_b != "failed" and index(x) == index(z))
        values.append((am, bm, bm - am, int(am != bm), int(am > bm),
                       int(bm > am), int(am == bm == 1), int(am == bm == 0)))
    return [(min(v), max(v)) for v in zip(*values)]


class FirstErrorTests(unittest.TestCase):
    def test_positions(self):
        self.assertEqual(first_positions([None, 1, -1, None]), {0, 2})
        self.assertEqual(first_positions([1, None, 0]), {1, None})
        self.assertEqual(first_positions([-1, None, 1]), {0})
        self.assertEqual(first_positions([0, 1, 0]), {None})

    def test_bad_inputs(self):
        for value in (True, False, -2, 1.0, "0", []):
            with self.subTest(value=value), self.assertRaises(ValueError):
                first_positions([-1, value])
        with self.assertRaises(ValueError):
            first_positions([])
        with self.assertRaises(ValueError):
            trajectory_bounds([0], [0], [0, 1])
        with self.assertRaises(ValueError):
            trajectory_bounds([0], [1], [0], status_a="unresolved")
        with self.assertRaises(ValueError):
            trajectory_bounds([0], [0], [0], status_b="invalid")

    def test_failed_not_clean(self):
        x = trajectory_bounds([0, 1], [None, None], [0, 0], status_a="failed")
        self.assertEqual(x["a_matches"], {"min": 0, "max": 0})
        self.assertEqual(x["b_minus_a"], {"min": 1, "max": 1})

    def test_shared_reference_contrast(self):
        # Identical fully specified localizations; unknown reference cannot
        # favor just one of them although each individual accuracy is unknown.
        audit = FirstErrorAudit()
        audit.add([None], [-1], [-1])
        r = audit.report()
        self.assertEqual(r["match_count_bounds"]["b_minus_a"], {"min": 0, "max": 0})
        self.assertEqual(r["separate_marginal_b_minus_a_outer_bound"], {"min": -1, "max": 1})
        self.assertEqual(r["shared_reference_strictly_tighter_trajectories"], 1)

    def test_exhaustive_shared_reference(self):
        count = 0
        # Direct independent enumeration of all completed ternary sequences.
        for n in (1, 2):
            sequences = list(itertools.product((-1, 0, 1, None), repeat=n))
            for r, a, b in itertools.product(sequences, repeat=3):
                for sa, sb in itertools.product(("observed", "failed"), repeat=2):
                    got = trajectory_bounds(r, a, b, status_a=sa, status_b=sb)
                    expected = oracle(r, a, b, sa, sb)
                    self.assertEqual([(v["min"], v["max"]) for v in got.values()],
                                     expected, (r, a, b, sa, sb))
                    count += 1
        self.assertEqual(count, 16640)

    def test_three_step_exhaustive(self):
        # Neutral is equivalent to positive for the first-error index, so use
        # binary completions of unknowns for this independent longer oracle.
        def possibilities(labels):
            return itertools.product(*((x,) if x is not None else (-1, 1)
                                      for x in labels))
        vectors = list(itertools.product((-1, 1, None), repeat=3))
        count = 0
        for r, a, b in itertools.product(vectors, repeat=3):
            values = set()
            for x, y, z in itertools.product(possibilities(r), possibilities(a), possibilities(b)):
                am, bm = int(index(x) == index(y)), int(index(x) == index(z))
                values.add((am, bm, bm-am, int(am != bm), int(am > bm), int(bm > am),
                            int(am == bm == 1), int(am == bm == 0)))
            want = [(min(v), max(v)) for v in zip(*values)]
            got = trajectory_bounds(r, a, b)
            self.assertEqual([(v["min"], v["max"]) for v in got.values()], want)
            count += 1
        self.assertEqual(count, 19683)

    def test_aggregate_endpoints(self):
        audit = FirstErrorAudit()
        inputs = [
            ([None, -1], [0, -1], [-1, None], "observed", "observed"),
            ([1, 0], [None, None], [0, 0], "failed", "observed"),
            ([None], [-1], [-1], "observed", "observed"),
        ]
        for r, a, b, sa, sb in inputs:
            audit.add(r, a, b, status_a=sa, status_b=sb)
        report = audit.report()
        # Distinct trajectories have independently completable unknowns.
        values = []
        for triple in itertools.product(*(list(itertools.product(
                complete(r), complete(a), complete(b))) for r, a, b, _, _ in inputs)):
            aa = bb = 0
            for (r, a, b), (_, _, _, sa, sb) in zip(triple, inputs):
                aa += int(sa != "failed" and index(r) == index(a))
                bb += int(sb != "failed" and index(r) == index(b))
            values.append(bb-aa)
        self.assertEqual(report["match_count_bounds"]["b_minus_a"],
                         {"min": min(values), "max": max(values)})
        self.assertEqual(report["trajectories"], 3)
        self.assertEqual(report["coverage"]["a"]["failed_trajectories"], 1)
        self.assertEqual(report["coverage"]["a"]["unknown_labels"], 2)

class FirstErrorCLITests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        import shutil
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        for path in Path("examples/firsterror").glob("*.json"):
            shutil.copyfile(path, self.root/path.name)
        self.paths = [self.root/(f+".json") for f in ("roster", "reference", "a", "b")]

    def run_cli(self):
        import subprocess
        import sys
        return subprocess.run([sys.executable, "-m", "scoregap.firsterror",
                               *map(str, self.paths), "--by-family"],
                              text=True, capture_output=True)

    def change(self, index, transform):
        import json
        path = self.paths[index]
        data = json.loads(path.read_text())
        transform(data)
        path.write_text(json.dumps(data))

    def test_example_byte_for_byte_and_additivity(self):
        import json
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, (self.root/"report.json").read_text())
        r = json.loads(result.stdout)
        self.assertEqual(r["overall"]["trajectories"], 4)
        self.assertEqual(r["overall"]["reference_status"], {"observed":2,"unresolved":1,"absent":1})
        self.assertEqual(r["overall"]["status_pairs"]["observed"]["absent"], 1)
        self.assertEqual(r["overall"]["status_pairs"]["failed"]["observed"], 1)
        self.assertEqual(r["overall"]["coverage"]["reference"]["unknown_labels"], 3)
        for name, bounds in r["overall"]["match_count_bounds"].items():
            for endpoint, value in bounds.items():
                self.assertEqual(value, sum(f["match_count_bounds"][name][endpoint]
                                            for f in r["by_family"].values()))

    def test_order_is_roster_order_not_lexical_or_result_order(self):
        import hashlib
        import json
        roster = {"schema":"scoregap.firsterror.roster.v1", "roster_id":"order",
                  "label_protocol_id":"ternary", "stage":"evaluation",
                  "trajectories":[{"id":"t", "family":"f", "steps":["z","a"]}]}
        data = json.dumps(roster).encode()
        self.paths[0].write_bytes(data)
        for path, name, steps in zip(self.paths[1:], ("ref","first","second"),
                                     ({"a":-1,"z":-1}, {"a":0,"z":-1},
                                      {"z":0,"a":-1})):
            path.write_text(json.dumps({
                "schema":"scoregap.firsterror.labels.v1",
                "roster_sha256":hashlib.sha256(data).hexdigest(),
                "label_protocol_id":"ternary","stage":"evaluation",
                "source_id":name,
                "trajectories":{"t":{"status":"observed","steps":steps}}}))
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        r = json.loads(result.stdout)["overall"]["match_count_bounds"]
        self.assertEqual(r["b_minus_a"], {"min":-1,"max":-1})

    def test_rejects_context_mismatch(self):
        for field, bad in (("stage", "other"), ("label_protocol_id", "other"),
                           ("roster_sha256", "0"*64), ("source_id", "a-synthetic-v1")):
            with self.subTest(field=field):
                p = self.paths[3]; before = p.read_text()
                self.change(3, lambda x: x.update({field:bad}))
                result = self.run_cli()
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                p.write_text(before)

    def test_rejects_duplicate_keys_off_roster_and_invalid_labels(self):
        path = self.paths[2]
        before = path.read_text()
        path.write_text(before.replace('"schema":', '"schema":"duplicate","schema":'))
        self.assertEqual(self.run_cli().returncode, 2)
        path.write_text(before)
        variants = [
            lambda x: x["trajectories"].update({"extra":{"status":"observed","steps":{}}}),
            lambda x: x["trajectories"]["t3"]["steps"].update({"extra":0}),
            lambda x: x["trajectories"]["t3"]["steps"].update({"s3":True}),
            lambda x: x["trajectories"]["t3"].update({"status":"unresolved"}),
            lambda x: x["trajectories"]["t3"].update({"status":"absent"}),
        ]
        for transform in variants:
            self.change(2, transform)
            result = self.run_cli()
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, "")
            path.write_text(before)

    def test_rejects_bad_roster(self):
        import json
        for transform in (
            lambda x: x["trajectories"].append(x["trajectories"][0]),
            lambda x: x["trajectories"][0]["steps"].append("s2"),
            lambda x: x["trajectories"][0].update({"steps":[]}),
        ):
            path=self.paths[0]; before=path.read_text()
            self.change(0, transform)
            self.assertEqual(self.run_cli().returncode, 2)
            path.write_text(before)


if __name__ == "__main__":
    unittest.main()
