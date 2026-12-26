import unittest
from collections import Counter

from report_audit import EXPECTED_SHARDS, REPO, REVISION, HEADS, summary
from aggregate_audit import add


def fixture(shards):
    total=Counter()
    for _ in shards:
        add(total,{h:(True,) for h in HEADS})
    return {"schema_version":1,"sources":[{"repo":REPO,"revision":REVISION,"shard":s} for s in shards],
            "total":dict(total)}


class ScopeTests(unittest.TestCase):
    def test_partial_shards_defer_card_comparison(self):
        result=summary(fixture(["data/train-00000-of-00039.parquet"]))
        self.assertEqual(len(result["missing_shards"]),38)
        self.assertIn("deferred",result["card_reconciliation"]["status"])

    def test_full_shard_set_shows_explicit_candidate_denominators(self):
        result=summary(fixture(sorted(EXPECTED_SHARDS)))
        self.assertEqual(result["missing_shards"],[])
        rec=result["card_reconciliation"]
        self.assertEqual(rec["groups"]["computed_minus_card"],39-516499)
        self.assertIn("common_complete_pass",rec["heads"]["llama_verification"])
        self.assertIn("all_known_pass",rec["heads"]["llama_verification"])

    def test_duplicate_and_unpinned_sources_rejected(self):
        s="data/train-00000-of-00039.parquet"
        with self.assertRaisesRegex(ValueError,"duplicate"):
            summary(fixture([s,s]))
        data=fixture([s]);data["sources"][0]["revision"]="main"
        with self.assertRaisesRegex(ValueError,"revision"):
            summary(data)
        with self.assertRaisesRegex(ValueError,"unexpected"):
            summary(fixture(["data/other.parquet"]))


    def test_missing_or_corrupt_count_fails_closed(self):
        data=fixture(["data/train-00000-of-00039.parquet"])
        del data["total"][HEADS[0]+"__"+HEADS[1]+":retained_roster_mixed_disagreement_max"]
        with self.assertRaisesRegex(ValueError,"missing or invalid count"):
            summary(data)
        data=fixture(["data/train-00000-of-00039.parquet"])
        data["total"][HEADS[0]+":pass"]+=1
        with self.assertRaisesRegex(ValueError,"slot counts"):
            summary(data)
        data=fixture(["data/train-00000-of-00039.parquet"])
        del data["schema_version"]
        with self.assertRaisesRegex(ValueError,"schema"):
            summary(data)


    def test_all_unknown_group_not_a_known_zero(self):
        data=fixture(["data/train-00000-of-00039.parquet"])
        total=Counter()
        add(total,{h:(None,None) for h in HEADS})
        data["total"]=dict(total)
        result=summary(data)
        self.assertEqual(result["common_complete_groups"],0)
        self.assertEqual(result["heads"][HEADS[0]]["full_roster"]["unknown"],2)
        self.assertEqual(result["heads"][HEADS[0]]["full_roster"]["pass"],0)
        self.assertEqual(result["heads"][HEADS[0]]["full_roster"]["unconstrained_mixed_group_bounds"],[0,1])
        pair=HEADS[0]+"__"+HEADS[1]
        self.assertEqual(result["pairs_retained_roster_disagreement_bounds"][pair]["slot_disagreement"],[0,2])
        self.assertEqual(result["pairs_retained_roster_disagreement_bounds"][pair]["mixed_group_disagreement"],[0,1])


if __name__ == "__main__":
    unittest.main()
