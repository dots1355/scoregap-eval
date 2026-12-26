import itertools
import unittest
from collections import Counter

from aggregate_audit import HEADS, add, bounds, paired_invariants, possible_disagreement


class AuditTests(unittest.TestCase):
    def test_bounds_all_ternary_patterns(self):
        for n in range(1, 9):
            for values in itertools.product((False, True, None), repeat=n):
                lo = int(False in values and True in values)
                hi = int(n > 1 and
                         (False in values or None in values) and
                         (True in values or None in values))
                self.assertEqual(bounds(values), (lo, hi), values)

    def test_group_and_slot_contingencies(self):
        a, b, c = HEADS
        counter = Counter()
        add(counter, {a: (False, True), b: (True, True), c: (False, False)})
        add(counter, {a: (None, None), b: (None, None), c: (False, True)})
        add(counter, {a: (True,), b: (True,), c: (True,)})
        self.assertEqual(counter["groups"], 3)
        self.assertEqual(counter["slots"], 5)
        self.assertEqual(counter[a + ":pass"], 2)
        self.assertEqual(counter[a + ":unknown"], 2)
        self.assertEqual(counter[a + ":mixed_min"], 1)
        self.assertEqual(counter[a + ":mixed_max"], 2)
        self.assertEqual(counter[c + ":mixed_min"], 1)
        self.assertEqual(counter[c + ":mixed_max"], 1)
        self.assertEqual(counter[a + "__" + c + ":group_10"], 1)
        self.assertEqual(counter[a + "__" + c + ":group_00"], 1)
        self.assertEqual(counter[a + "__" + c + ":slot_10"], 1)
        self.assertEqual(counter["complete_heads:001:groups"], 1)
        self.assertEqual(counter["complete_heads:111:groups"], 2)
        self.assertEqual(counter["common_known_slots"], 3)
        self.assertEqual(counter[c + ":common_known_pass"], 1)


    def test_pooled_and_within_group_cancellation(self):
        a, b, c = HEADS
        p = f"common_complete:{a}__{c}:"
        # Same pooled marginals/discordance; no within-group cancellation.
        between = Counter()
        add(between, {a: (True, True), b: (True, True), c: (False, False)})
        add(between, {a: (False, False), b: (False, False), c: (True, True)})
        # All four opposite-direction changes occur in one group.
        within = Counter()
        add(within, {a: (False, False, True, True), b: (False, False, True, True),
                     c: (True, True, False, False)})
        for counts in (between, within):
            paired_invariants(counts)
            self.assertEqual(counts[p + "slot_01"], 2)
            self.assertEqual(counts[p + "slot_10"], 2)
            self.assertEqual(counts[p + "discordant_slots"], 4)
        self.assertEqual(between[p + "within_group_cancelled_slots"], 0)
        self.assertEqual(within[p + "within_group_cancelled_slots"], 4)
        self.assertEqual(within[p + "equal_pass_count_disagreement_groups"], 1)
        self.assertEqual(between[p + "equal_pass_count_disagreement_groups"], 0)

    def test_partial_third_head_not_in_common_complete(self):
        a,b,c = HEADS
        counts = Counter()
        add(counts, {a: (True, False), b: (None, False), c: (False, True)})
        paired_invariants(counts)
        self.assertEqual(counts[a+"__"+c+":slot_10"], 1)
        self.assertEqual(counts["common_complete:"+a+"__"+c+":slot_10"], 0)


    def test_sharp_pairwise_mixed_disagreement_bounds(self):
        # Independent truth-table oracle; each completion of each head is tried.
        def completions(values):
            missing = [i for i,v in enumerate(values) if v is None]
            for bits in itertools.product((False,True),repeat=len(missing)):
                out = list(values)
                for i,bit in zip(missing,bits):
                    out[i]=bit
                yield len(set(out))==2
        cases=0
        for n in range(1,5):
            patterns=list(itertools.product((False,True,None),repeat=n))
            for x,y in itertools.product(patterns,repeat=2):
                actual=[int(a!=b) for a,b in itertools.product(completions(x),completions(y))]
                self.assertEqual(possible_disagreement(x,y),(min(actual),max(actual)))
                cases+=1
        self.assertEqual(cases,7380)


if __name__ == "__main__":
    unittest.main()
