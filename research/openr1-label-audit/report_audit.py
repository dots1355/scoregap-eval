"""Compact scope-aware summary of OpenR1-Math-Raw retained label audit."""
import argparse
import json
from pathlib import Path

REPO = "open-r1/OpenR1-Math-Raw"
REVISION = "8d393c2b3e26e522ba5a9f57ded43211a55e65c7"
HEADS = ("math_verify_answer", "math_verify_reparsed_answer", "llama_verification")
EXPECTED_SHARDS = {f"data/train-{i:05d}-of-00039.parquet" for i in range(39)}
# Counts transcribed from the pinned dataset card, not a computed result.
CARD = {
    "groups": 516499, "retained_slots": 1209403,
    "scored_groups": 376956, "scored_slots": 944106,
    "heads": {
        "math_verify_answer": {"pass":613535, "any_pass_groups":238951},
        "math_verify_reparsed_answer": {"pass":679358, "any_pass_groups":266654},
        "llama_verification": {"pass":602766, "any_pass_groups":308391},
    },
}


def compare(observed, stated):
    return {"computed": observed, "card": stated, "computed_minus_card": observed-stated}


def summary(audit):
    sources = audit["sources"]
    shards = [source["shard"] for source in sources]
    if len(shards) != len(set(shards)):
        raise ValueError("duplicate source")
    if not set(shards) <= EXPECTED_SHARDS:
        raise ValueError("unexpected source shard")
    if any((source["repo"],source["revision"]) != (REPO,REVISION) for source in sources):
        raise ValueError("source repo or revision differs")
    if not shards:
        raise ValueError("empty source inventory")
    if audit.get("schema_version") != 1:
        raise ValueError("unsupported aggregate schema")
    full = set(shards) == EXPECTED_SHARDS
    v = audit["total"]
    def count(key, empty_cohort=False):
        if empty_cohort and key not in v:
            return 0
        if key not in v or type(v[key]) is not int or v[key] < 0:
            raise ValueError(f"missing or invalid count: {key}")
        return v[key]
    groups, slots = count("groups"), count("slots")
    if not 0 < groups <= slots <= 8*groups:
        raise ValueError("invalid retained-roster size")
    common_groups = count("complete_heads:111:groups", True)
    common_slots = count("complete_heads:111:slots", True)
    if not 0 <= common_groups <= common_slots <= slots or common_groups > groups or common_slots > 8*common_groups:
        raise ValueError("invalid common-complete cohort")
    if not common_slots <= count("common_known_slots") <= slots:
        raise ValueError("invalid common-known slots")
    out = {
        "schema_version": 1,
        "scope": "all 39 published shards" if full else "non-probability partial shard inventory; no corpus-wide inference",
        "source_repo": REPO, "source_revision": REVISION, "source_shards": sorted(shards),
        "missing_shards": sorted(EXPECTED_SHARDS-set(shards)),
        "groups": v["groups"], "declared_retained_slots": v["slots"],
        "common_complete_groups": common_groups, "common_complete_slots": common_slots,
        "common_known_slots_not_necessarily_complete_groups": v["common_known_slots"],
        "heads": {}, "pairs_common_complete": {}, "pairs_retained_roster_disagreement_bounds": {},
        "caveat": "published label arrays paired by row and index; not original attempts, human correctness, consumed training rewards, or learning effects",
    }
    for h in HEADS:
        def value(k): return count(h+":"+k, common_groups == 0 and k.startswith("common_complete_"))
        out["heads"][h] = {
            "full_roster": {"pass":value("pass"), "fail":value("fail"), "unknown":value("unknown"),
                            "any_known_groups":value("any_known"),"complete_groups":value("complete"),
                            "any_known_pass_groups":value("any_pass"),
                            "unconstrained_mixed_group_bounds":[value("mixed_min"),value("mixed_max")]},
            "common_complete": {"pass":value("common_complete_pass"),"any_pass_groups":value("common_complete_any_pass"),
                                "mixed_groups":value("common_complete_mixed")},
        }
        full_head = out["heads"][h]["full_roster"]
        common = out["heads"][h]["common_complete"]
        if full_head["pass"]+full_head["fail"]+full_head["unknown"] != slots:
            raise ValueError(f"head slot counts do not reconcile: {h}")
        if not 0 <= full_head["complete_groups"] <= full_head["any_known_groups"] <= groups:
            raise ValueError(f"head group counts do not reconcile: {h}")
        lo,hi=full_head["unconstrained_mixed_group_bounds"]
        if not 0 <= lo <= hi <= groups or not 0 <= common["pass"] <= common_slots or not 0 <= common["mixed_groups"] <= common_groups:
            raise ValueError(f"head mixed/common counts do not reconcile: {h}")
    for i,a in enumerate(HEADS):
        for b in HEADS[i+1:]:
            p="common_complete:"+a+"__"+b+":"
            def value(k): return count(p+k, common_groups == 0)
            A,B=value("slot_10"),value("slot_01")
            D=value("discordant_slots"); net=A-B; W=value("within_group_cancelled_slots"); L1=value("sum_absolute_group_net")
            assert D==A+B==W+L1 and L1>=abs(net)
            raw = a+"__"+b+":"
            out["pairs_retained_roster_disagreement_bounds"][a+"__"+b] = {
                "slot_disagreement": [count(raw+"retained_roster_slot_disagreement_min"),
                                      count(raw+"retained_roster_slot_disagreement_max")],
                "mixed_group_disagreement": [count(raw+"retained_roster_mixed_disagreement_min"),
                                             count(raw+"retained_roster_mixed_disagreement_max")],
                "assumption": "unknown binary labels may be completed independently; not bounds on correctness",
            }
            out["pairs_common_complete"][a+"__"+b] = {
                "slot_table":{"both_pass":value("slot_11"),"only_first_pass":A,"only_second_pass":B,"neither_pass":value("slot_00")},
                "mixed_group_table":{"both_mixed":value("group_11"),"only_first_mixed":value("group_10"),
                                     "only_second_mixed":value("group_01"),"neither_mixed":value("group_00")},
                "discordant_slots":D, "signed_pass_count_net_first_minus_second":net,
                "pooled_cancelled_discordant_slots": D-abs(net),
                "within_group_cancelled_discordant_slots":W,
                "between_group_cancelled_discordant_slots":L1-abs(net),
                "equal_pass_count_disagreement_groups":value("equal_pass_count_disagreement_groups"),
            }
            pair = out["pairs_common_complete"][a+"__"+b]
            if sum(pair["slot_table"].values()) != common_slots or sum(pair["mixed_group_table"].values()) != common_groups:
                raise ValueError("pair contingency denominator mismatch")
            bound = out["pairs_retained_roster_disagreement_bounds"][a+"__"+b]
            if not D <= bound["slot_disagreement"][0] <= bound["slot_disagreement"][1] <= slots:
                raise ValueError("invalid slot disagreement bounds")
            observed_mixed_disagreement=pair["mixed_group_table"]["only_first_mixed"]+pair["mixed_group_table"]["only_second_mixed"]
            if not observed_mixed_disagreement <= bound["mixed_group_disagreement"][0] <= bound["mixed_group_disagreement"][1] <= groups:
                raise ValueError("invalid mixed-group disagreement bounds")
    # A partial inventory cannot validate or refute corpus headline totals.
    if full:
        rec = {
            "groups":compare(v["groups"],CARD["groups"]),
            "declared_retained_slots":compare(v["slots"],CARD["retained_slots"]),
            "common_complete_groups":compare(common_groups,CARD["scored_groups"]),
            "common_complete_slots":compare(common_slots,CARD["scored_slots"]),
            "common_known_slots":compare(v["common_known_slots"],CARD["scored_slots"]),
            "heads": {},
            "interpretation":"Candidate denominator definitions compared separately; exact numerical match alone does not prove the card's procedure.",
        }
        for h,y in out["heads"].items():
            own=y["full_roster"]; common=y["common_complete"]
            rec["heads"][h]={
                "any_known_groups":compare(own["any_known_groups"],CARD["scored_groups"]),
                "complete_groups":compare(own["complete_groups"],CARD["scored_groups"]),
                "known_slots":compare(own["pass"]+own["fail"],CARD["scored_slots"]),
                "all_known_pass":compare(own["pass"],CARD["heads"][h]["pass"]),
                "all_known_any_pass_groups":compare(own["any_known_pass_groups"],CARD["heads"][h]["any_pass_groups"]),
                "common_complete_pass":compare(common["pass"],CARD["heads"][h]["pass"]),
                "common_complete_any_pass_groups":compare(common["any_pass_groups"],CARD["heads"][h]["any_pass_groups"]),
                "common_known_pass":compare(count(h+":common_known_pass"),CARD["heads"][h]["pass"]),
            }
        out["card_reconciliation"]=rec
    else:
        out["card_reconciliation"]={"status":"deferred until all 39 pinned shards are validated"}
    return out


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aggregate",type=Path)
    parser.add_argument("-o","--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.write_text(json.dumps(summary(json.loads(args.aggregate.read_text())),indent=2,sort_keys=True)+"\n")
