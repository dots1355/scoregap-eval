# AgentHorizon: paired contrast coverage and joint-correctness bounds

A read-only retrospective study initiated by gagezhang. It audits the
**legacy 605/768 item difficulty partition** of AgentHorizon, not the revised
paper's held-out development protocol or its reported judge leaderboard.

## Why audit the unit of evidence?

AgentHorizon constructs a demanding judge evaluation by crossing closely
related instructions and human-recorded demonstrations. One recording may
be a retained positive under its own instruction and a negative under a
different instruction. Confirming both labels is stronger evidence of
instruction-sensitive judging than a single correct verdict on that recording.

The source documents explicitly distinguish the submitted Qwen-defined
legacy split from the revised pooled three-model paper split with held-out
development items. The latter has 162 development, 528 challenging and 683
simple items; the released legacy JSONL files have 605 and 768 items.
The legacy files are difficulty slices, not claimed independent train and
test sets. Nothing below tests whether the revised paper's development
holdout is pair-disjoint.

## Census of the legacy label release

At the pinned Hugging Face revision, all 1,373 opaque item IDs are distinct.
The two files share zero item IDs. Their original evidence identities differ:

| Quantity | Count |
|---|---:|
| Unique retained instruction-recording items | 1,373 |
| Recorded source IDs | 850 |
| Reciprocal sibling families | 425 |
| Retained positive / crossed negative items | 523 / 850 |
| Recording-matched positive/negative contrasts | 523 |
| Source recordings with only a retained negative | 327 |
| Families present in both difficulty files | 290 / 425 |
| Original instruction IDs shared across files | 330 |
| Original recording IDs shared across files | 329 |

A family is identified by the reciprocal negative links between sibling
source IDs, independently of the positive label retention. Here all links
are reciprocal and every source recording has one crossed negative.
Some families have only two negatives (105), some have one retained
positive (117), and some have both retained positives (203).
No screenshot bytes, instruction text, action logs, model verdicts, or
protected task assets were inspected. Shared source IDs are not evidence
of unauthorized disclosure or actual train/test contamination.

The 523 same-recording contrasting pairs are distributed as follows:

| Positive slice ↓ / negative slice → | Challenging | Simple |
|---|---:|---:|
| Challenging | 74 | 213 |
| Simple | 116 | 120 |

The two difficulty files therefore separate 329 of 523 contrasts (62.9%).
A researcher reusing the easier file for training or prompt development
and holding out the harder file cannot regard the latter as independent
on the basis of opaque item IDs. 488 of its 605 items have a sibling family
in the easier file. For a genuinely independent split, group by all
answer-bearing instruction/recording identities, including connected
components where more than one sibling relation exists.
There is no claim that AgentHorizon authors trained on either file.

## What can aggregate judge scores establish?

For each matched recording, define joint correctness as correctly accepting
its retained positive **and** rejecting its crossed negative. This evaluates
a specific paired contrast. A deterministic judge giving an identical
verdict for both cannot get both correct. It does not prove wider
instruction sensitivity or quantify all possible error types.

The pinned GitHub supplementary table contains class-specific accuracies
for the two legacy difficulty subsets. Treat those as rounded aggregate
correct-count constraints, not as per-item verdicts. Under the stated
one-decimal nearest-rounding convention, we uniquely recover every
positive/negative correct count for all 15 matching model/interface rows.
All 30 resulting balanced-accuracy values reproduce the published rounding.
If the rounded cells do not uniquely identify a count, this implementation
refuses to infer a count.

For example, GPT-5.5/Codex has recovered correct-count marginals
217/287 and 288/318 for the two classes in the challenging slice, and
197/236 and 525/532 in the simple slice. These permit **377–414 of 523**
matched contrasts jointly correct (72.1–79.2%). The interval is not the
actual score, a statistical confidence interval, or a new model run.
Claude Opus 4.7/Claude Code permits 346–436 (66.2–83.4%); the two
intervals overlap, so these aggregates alone do not settle their
paired-contrast ordering. Other rows may allow much wider bounds.

### Derivation and independent verification

Let `C[i,j]` be the number of matched pairs with a positive in slice
i and negative in j, and `U[j]` the unmatched negatives. The counts of
correct positives and negatives in each slice are `P[i]` and `N[j]`.
Enumerate feasible allocations of the P[i] successes across the two
columns, which have capacities C[i,j]. For a given allocation, let q[j]
be the number of correct positives whose corresponding negative lies in
column j, and T[j] the full negative count in that column.

Given only the marginal counts, the number of jointly correct pairs
in column j has sharp minimum max(0, q[j]+N[j]−T[j]) and maximum
min(q[j],N[j]). Both endpoints can be attained by choosing the overlap of
two subsets of the same T[j] negative slots, including unmatched negatives.
Sum the column endpoints, then minimize or maximize over all feasible
positive allocations. No independence or sampling assumption is used;
the bounds are sharp over hypothetical assignments consistent with
these exact recovered counts and the fixed legacy roster.

The main code uses only the standard library. An independent SQL census, exact rational verification of the published
rounding (60 class counts and 30 balanced cells), and mixed-integer
optimization check of all 30 endpoints use SQLite, Fraction, and SciPy.
Every solver endpoint has an integer witness checked against the exact
group capacities and four marginals. A direct exhaustive oracle verifies
1,928 distinct margin configurations across 64 small designs. These are
independent computational checks, not peer review.

## Reproduce

From this directory, use an authorized local copy of the **two public label
files only**, downloaded at pinned revision
`c9fcd9fd857657cb86ae2b3cc35ea2271889bec1` from
[ServiceNow/AgentHorizon](https://huggingface.co/datasets/ServiceNow/AgentHorizon/tree/c9fcd9fd857657cb86ae2b3cc35ea2271889bec1).
Do not give the gold files or this auditor to an evaluating judge.
Clone the public code repository at the pinned revision:

```sh
git clone https://github.com/ServiceNow/agenthorizon.git /tmp/agenthorizon
git -C /tmp/agenthorizon checkout ffd887315b22f919758a3b3e70953658f2dcf588
python -m unittest -v test_audit.py
python audit.py /path/to/labels /tmp/agenthorizon > /tmp/receipt.json
cmp /tmp/receipt.json receipt.json
# Optional independent verification: NumPy and SciPy (tested SciPy 1.17.0)
python verify.py /path/to/labels /tmp/agenthorizon receipt.json
```

The two source label SHA-256 and Git blob hashes and the supplementary
source SHA-256 are pinned and checked. The output is aggregate-only:
no raw label rows, individual IDs, source instructions or recordings
are redistributed. The task-definition CSVs' Apache license explicitly
does not extend to labels and recordings; this study does not claim
rights to those assets.

For future long-horizon judge datasets, report all-row balanced accuracy
and the fixed-roster paired contrast metric separately; keep missing or
invalid verdicts incorrect under the source scoring contract. Negatives
without retained positives still belong in the all-row metric. The
523 contrasts are conditioned on surviving positive QA, not a random
sample of all 850 recordings.

Source: [Lù et al., AgentHorizon](https://arxiv.org/abs/2610.11050);
[pinned supplementary results](https://github.com/ServiceNow/agenthorizon/blob/ffd887315b22f919758a3b3e70953658f2dcf588/docs/supplementary-results.md),
[pinned benchmark construction](https://github.com/ServiceNow/agenthorizon/blob/ffd887315b22f919758a3b3e70953658f2dcf588/docs/benchmark-construction.md)
and the pinned HF metadata above.
