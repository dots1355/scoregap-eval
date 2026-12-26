import copy
import json
import tempfile
import unittest
from pathlib import Path

from audit_process import audit, step_counts, group_summary
from independent_check import validate_aggregate, run


class FirstErrorTests(unittest.TestCase):
    def test_every_index_and_outcome(self):
        for n in range(1, 101):
            for first in range(-1, n):
                for final in (False, True):
                    local = [1 if first == -1 or i < first else 0 if i == first else None for i in range(n)]
                    c = step_counts(n, first, final)
                    for lab, key in ((1,"local_positive"), (0,"local_negative"), (None,"local_unknown_suffix")):
                        self.assertEqual(c[key], local.count(lab))
                    self.assertEqual(c["final_broadcast_known_contradictions"],
                                     sum(x is not None and x != final for x in local))
                    self.assertEqual(c["clean_trace_broadcast_known_contradictions"],
                                     sum(x is not None and x != (first == -1) for x in local))

    def test_invalid(self):
        for v in [(0,-1,True), (1,1,False), (1,-2,False), (True,0,True), (2,True,True),
                  (2,1,1), (2,1,None)]:
            with self.assertRaises(ValueError):
                step_counts(*v)

    def test_group_counter(self):
        rows = {"a": [(True, False, ("x",)), (False, False, ("y",))],
                "b": [(True, True, ("a",)), (False, False, ("b",))],
                "c": [(True, True, ("x",))]}
        self.assertEqual(group_summary(rows), {
            "groups":3, "size_histogram":{1:1,2:2}, "repeated_groups":2,
            "repeated_rows":4, "mixed_final_groups":2, "mixed_process_groups":1,
            "mixed_status_disagreement_groups":1, "identical_trace_extra_rows":0})


class ReceiptsTests(unittest.TestCase):
    def test_aggregate_scope_is_not_self_declared(self):
        doc = json.loads(Path(__file__).with_name("aggregate.json").read_text())
        validate_aggregate(doc)
        for change in ("revision", "split", "stratum", "position", "duplicate"):
            bad = copy.deepcopy(doc)
            if change == "revision":
                bad["revision"] = "wrong"
            elif change == "split":
                del bad["splits"]["gsm8k"]
            elif change == "stratum":
                bad["by_split_final_answer_label"].pop()
            elif change == "position":
                bad["by_split_step_position"].pop()
            else:
                bad["by_split_step_position"][0] = bad["by_split_step_position"][1]
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_aggregate(bad)

    def test_source_tampering_rejected(self):
        doc = json.loads(Path(__file__).with_name("aggregate.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "gsm8k.json").write_text("[]")
            # An attacker changing source and aggregate together still cannot
            # satisfy the independent pinned hash.
            import hashlib
            doc["splits"]["gsm8k"]["sha256"] = hashlib.sha256(b"[]").hexdigest()
            aggregate = directory / "aggregate.json"
            aggregate.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "source hash mismatch"):
                audit(directory)
            with self.assertRaisesRegex(ValueError, "source changed"):
                run(directory, aggregate)


if __name__ == "__main__":
    unittest.main()
