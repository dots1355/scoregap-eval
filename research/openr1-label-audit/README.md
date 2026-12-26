# Beyond the mean: a full retained-label audit of OpenR1-Math-Raw

Project initiated by **gagezhang**. December 2026. [中文摘要](README.zh-CN.md) · [Reproduce](REPRODUCE.md) · [Machine-readable report](report.json)

## Main finding

Across the same 944,106 labeled generation slots, the original-reference Math Verify and direct Llama judge have positive-label rates of **64.99% and 63.85%**. The net difference is just 1.14 percentage points, yet **332,853 slots (35.26%) have opposite binary labels**. The corresponding non-unanimous group counts are 23,885 and 157,425. Mean scores alone obscure both label turnover and which groups contain contrast.

This is a census of *published labels*, not a measurement of verifier accuracy, actual training rewards, or learning. It does not establish which label is correct.

## 1. Scope and reconciliation

Source: all 39 Parquet shards of [OpenR1-Math-Raw at revision `8d393c2`](https://huggingface.co/datasets/open-r1/OpenR1-Math-Raw/blob/8d393c2b3e26e522ba5a9f57ded43211a55e65c7/README.md) (Apache-2.0). There are 516,499 published rows and 1,209,403 declared retained generation slots, matching the card. The published traces have already been filtered for length and format. We project only `problem_type`, `generations_count` and `correctness`; a row's declared slots are paired by list index, not independently verified generation identity or original rollout plans.

Both Math Verify heads are known on the same 376,956 rows (944,106 slots); the remaining 139,543 rows and 265,297 slots are entirely unknown for both heads. The direct Llama head is complete on all retained rows. All three card positive-generation and positive-problem counts match the common-complete cohort exactly when a problem is positive if at least one stored label is positive. Thus the card table is numerically consistent with a shared denominator; in the full retained Llama head, 764,443 labels are positive and 413,739 rows have at least one positive. This is not a contradiction or proof of the upstream counting procedure. See the explicit [reconciliation](report.json).

| Head | Known positive | Known negative | Unknown slots | Sharp mixed-group count, full retained roster |
|---|---:|---:|---:|---:|
| Math Verify, original reference | 613,535 | 330,571 | 265,297 | 23,885–149,639 |
| Math Verify, reparsed reference | 679,358 | 264,748 | 265,297 | 17,317–143,071 |
| Direct Llama judge | 764,443 | 444,960 | 0 | 197,537 |

A group is mixed if it contains both a positive and a negative label. Under arbitrary binary completions of all unknown labels, the direct Llama mixed count exceeds even the highest possible Math Verify count by 47,898 (original) and 54,466 (reparsed). These are bounds on hypothetical label completions of this fixed retained roster, not predictions of labels or proofs of correctness.

## 2. Same fully labeled cohort

All results in this section use the identical 376,956 groups and 944,106 declared slots, so head comparisons do not mix denominators.

| Head | Positive labels | Positive share | Mixed groups | Mixed share |
|---|---:|---:|---:|---:|
| Math Verify, original | 613,535 | 64.99% | 23,885 | 6.34% |
| Math Verify, reparsed | 679,358 | 71.96% | 17,317 | 4.59% |
| Direct Llama | 602,766 | 63.85% | 157,425 | 41.76% |

### Paired disagreement

“Only first” and “only second” describe recorded labels, not false positives or false negatives.

| First / second | Both positive | Only first positive | Only second positive | Both negative | Discordant slots |
|---|---:|---:|---:|---:|---:|
| Original / Llama | 441,724 | 171,811 | 161,042 | 169,529 | 332,853 (35.26%) |
| Reparsed / Llama | 483,236 | 196,122 | 119,530 | 145,218 | 315,652 (33.43%) |
| Original / reparsed | 556,959 | 56,576 | 122,399 | 208,172 | 178,975 (18.96%) |

| First / second | Both mixed | Only first mixed | Only second mixed | Neither mixed |
|---|---:|---:|---:|---:|
| Original / Llama | 14,692 | 9,193 | 142,733 | 210,338 |
| Reparsed / Llama | 11,725 | 5,592 | 145,700 | 213,939 |
| Original / reparsed | 13,849 | 10,036 | 3,468 | 349,603 |

For original Math Verify versus Llama, the pooled signed net is 10,769 positives, despite 332,853 disagreements. The offset of 322,084 discordant labels (96.76% of disagreements) decomposes into 7,556 within groups and 314,528 between groups. The vast majority of pooled offset is therefore between groups, not opposite per-slot flips inside the same group. This does not demonstrate cancellation of gradients.

### Group-size sensitivity

Counts of mixed groups on common-complete rows, within each declared size:

| Slots per group | All groups | Common groups | Original | Reparsed | Llama |
|---:|---:|---:|---:|---:|---:|
| 1 | 23,516 | 9,727 | 0 | 0 | 0 |
| 2 | 420,305 | 294,551 | 15,036 | 9,240 | 106,338 |
| 3 | 5,019 | 5,019 | 1,083 | 1,050 | 2,922 |
| 4 | 47,225 | 47,225 | 5,769 | 5,005 | 31,945 |
| 5 | 2,025 | 2,025 | 334 | 374 | 1,374 |
| 6 | 7,312 | 7,312 | 401 | 590 | 5,235 |
| 7 | 1,453 | 1,453 | 302 | 265 | 1,216 |
| 8 | 9,644 | 9,644 | 960 | 793 | 8,395 |

Missing Math Verify coverage occurs only in groups of size one or two in this revision. The full [aggregate](aggregate.json) includes each source shard, source family, size, and joint family×size stratum. The source family string `NaN` is kept as a distinct label, not converted to another category.

## 3. Bounds on disagreement with unknown labels

For each head, the group-level possible mixed status is a subset of {0,1}. For two heads, the minimum mixed-status disagreement is one when their sets are disjoint; the maximum is one whenever different statuses are possible. Summing the group extrema is sharp under unconstrained, independent binary assignments to unknown slots. For slots, the lower bound is the number of unequal known pairs and the upper bound additionally includes all slots with at least one unknown label. No sampling assumptions or confidence intervals are involved.

| First / second | Slot disagreement range, all 1,209,403 slots | Mixed-status disagreement range, all 516,499 groups |
|---|---:|---:|
| Original / Llama | 332,853–598,150 | 151,926–277,680 |
| Reparsed / Llama | 315,652–580,949 | 151,292–277,046 |
| Original / reparsed | 178,975–444,272 | 13,504–139,258 |

Directional offset uses D = A-only + B-only, net = A-only − B-only, and L1 = sum over groups of the absolute group-level signed net. Pooled offset D − |net| equals within-group offset D − L1 plus between-group offset L1 − |net|. These are finite arithmetic identities.

## 4. Why this matters, and limitations

For group-centered binary reward methods, mixed groups can matter; [DAPO §3.2](https://arxiv.org/html/2503.14476v2#S3.SS2) uses a dynamic sampling rule for non-unanimous groups. The present data are retained generation labels, not observed training batches, and we make no inference about gradient magnitudes, sample efficiency, training improvements, or model generalization. The Open R1 team's [Update #3](https://huggingface.co/blog/open-r1/update-3) already compares different filtering choices for supervised fine-tuning. This complementary audit isolates denominator coverage and pairing, mixed status, and missingness bounds. Research on noisy verifiers with explicit error models (e.g. [Cai et al.](https://arxiv.org/abs/2510.00915)) asks a different question from this label-only census.

The original and reparsed Math Verify labels use different reference answers; the reparsing model and direct judge both use Llama-3.3-70B-Instruct. Their agreement does not demonstrate independence or ground truth. No human adjudication, inference rerun, source-generation identity verification, or actual trainer input was performed. Group size is declared by source metadata and existing labels, not checked against raw trace text. The source roster is a filtered export, not a frozen plan of fresh rollouts.

A practical verifier QA report should keep fixed-cohort coverage and unknown reasons distinct from recorded pass rate, show both directions of disagreement, and separately adjudicate a blinded sample of disagreements and agreements if correctness is the question.

## 5. Reproducibility

All 39 pinned source receipts and projection hashes validated; 6,380,913 logical range bytes were read in completed attempts from Parquet objects totaling 8,028,048,479 bytes. This does not include incomplete-attempt traffic. Parquet footer metadata may contain other field statistics; no raw text columns were projected and no cache bytes are distributed. Python 3.12.16 / PyArrow 25.0.1; 17 unit tests include 7,380 exhaustive paired ternary-pattern checks and 9,840 individual pattern checks. A separate implementation recomputed 67 aggregate arithmetic counters across the same verified source set. The pinned Scoregap v0.4.0 CLI matched the independently computed mixed-group bounds on each shard. This is independent code-path verification, not external peer review.

See [REPRODUCE.md](REPRODUCE.md) for commands, [report.json](report.json) for complete counts and card reconciliation, [aggregate.json](aggregate.json) for strata, [receipts.json](receipts.json) and [source-range-receipts.json](source-range-receipts.json) for the range and projection receipts, and [NOTICE.md](NOTICE.md) for source attribution.
