import json
from pathlib import Path
import unittest

from audit import inventory, cell
from replay_scope import run

HERE=Path(__file__).parent

class AuditTests(unittest.TestCase):
    def fixture(self):
        return {
            "task_id":1,
            "eval":[{"evaluator":"AgentResponseEvaluator","expected":{"task_type":"mutate","status":"SUCCESS"}},
                    {"evaluator":"NetworkEventEvaluator","expected":{"url":"example"}},
                    {"evaluator":"NetworkEventEvaluator","should_not_exist":True,
                     "last_event_only":False,"expected":{"url":"example","http_method":"POST",
                                                        "response_status":409,"response_content":{"ok":False}}}]
        }

    def test_defaults_and_negative_exclusion(self):
        r=cell(inventory([self.fixture()]))
        self.assertEqual(r["rules_network"],2)
        self.assertEqual(r["rules_positive"],1)
        self.assertEqual(r["rules_negative"],1)
        self.assertEqual(r["rules_default_status"],1)
        self.assertEqual(r["rules_effective_http_200"],1)
        self.assertEqual(r["rules_any_event"],1)
        self.assertEqual(r["tasks_positive_write_method"],0)
        self.assertEqual(r["tasks_positive_content_or_cookies"],0)

    def test_duplicate_id_rejected(self):
        with self.assertRaises(ValueError):
            inventory([self.fixture(),self.fixture()])

    def test_unknown_evaluator_rejected(self):
        f=self.fixture()
        f["eval"].append({"evaluator":"Other"})
        with self.assertRaises(ValueError):
            inventory([f])

    def test_no_response_rejected(self):
        f=self.fixture()
        f["eval"].pop(0)
        with self.assertRaises(ValueError):
            inventory([f])

    def test_real_local_replay(self):
        actual=run()
        self.assertEqual(actual,json.loads((HERE/"replay-results.json").read_text()))
        expected={
            "intended_change":(1,True),"wrong_value":(0,False),"rejected":(0,False),
            "changed_then_restored":(1,False),"collateral_change":(1,False),
            "alternate_valid_route":(0,True),"capture_missing":(0,True),
        }
        self.assertEqual({k:(v["trace_score"],v["final_state_pass"]) for k,v in actual.items()},expected)


if __name__=="__main__":
    unittest.main()
