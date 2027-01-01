# A task ID is not a version: SWE-bench Pro V1 → V2

Project initiated by **gagezhang**. Independent descriptive data audit, not a model evaluation.

## Question

How much of the original public roster survives the V2 revision, and how many surviving task IDs have changes along multiple evaluation dimensions? The aim is to help benchmark users avoid treating a common task ID as proof of equivalent evaluation conditions, or treating a score change after a release as model progress.

## Source and method

- [SWE-bench Pro dataset card, pinned revision](https://huggingface.co/datasets/ScaleAI/SWE-bench_Pro/blob/2d52cb3df914a3fcf80c7f66738b3a88ae37fc50/README.md): V1 (731), V2 default (642), HARD-51 (51). The card documents the revisions and the release gates. The V1 configuration is byte-identical to the initial [V1.0 tag snapshot](https://huggingface.co/datasets/ScaleAI/SWE-bench_Pro/tree/7ab5114912baf22bb098818e604c02fe7ad2c11f).
- [Original paper, Deng et al.](https://arxiv.org/abs/2509.16941) and [upstream harness](https://github.com/scaleapi/SWE-bench_Pro-os). The upstream authors describe V2's corrected evaluation and stronger isolation. This study does not evaluate those guarantees.
- Join on unique instance ID, check nested rosters, unchanged repository/language/base commit, exact HARD rows and consistent HARD flags. Compare text as raw strings, after edge whitespace stripping, and after collapsing whitespace. No normalization establishes semantic equivalence. Compare test lists both as ordered sequences and membership sets, using literal parsing for legacy V1 F2P syntax; reject duplicate elements. Compare test and reference patches as exact strings only. Never execute task content.
- The dataset card distinguishes MIT harness/tooling from upstream task-content licenses. This bundle contains original analysis code and aggregate counts only, not upstream tasks, test names, patches, or prompts.

## Results

| Cohort | V1 | V2 | HARD |
|---|---:|---:|---:|
| All | 731 | 642 | 51 |
| Go | 280 | 256 | 20 |
| Python | 266 | 237 | 20 |
| JavaScript | 165 | 145 | 10 |
| TypeScript | 20 | 4 | 1 |

All 642 V2 IDs are present in V1; 89 were removed. 16 of 20 TypeScript IDs were removed (80%), leaving 4/642 (0.62%) rather than 20/731 (2.74%). This is descriptive composition, not a claim of bias or inappropriate removals.

Among the 642 surviving IDs:

- 547 problem statements differ byte-for-byte, 529 after edge stripping (matching the card's reported count), 510 after whitespace collapse. 632 IDs differ in at least one of problem statement, requirements or interface as exact strings, 628 after edge stripping. There may be editorial changes; no semantic judgment is made.
- Fail-to-pass, pass-to-pass and selected-test sets differ on 176, 47 and 83 IDs, matching the card. The union is 196, not their sum. In another 11 IDs, the pass-to-pass list changes order but not membership. Raw F2P serialization differs on 635 IDs; treating every string difference as a changed test set would overcount.
- 214 test patches and 38 reference patches differ. **256/642 (39.9%) have a changed test-list set or exact test patch**, with 253 of those also changing prompt text after edge stripping. Of the 38 reference patch changes, all lie in those 256. These are comparisons of released fields, not evidence that a particular solution's score changed.
- Joint count across prompt text (P), test set (S), exact test patch (T), exact reference patch (R):

| PSTR | All | HARD |
|---|---:|---:|
| 0000 | 11 | 0 |
| 0110 | 3 | 0 |
| 1000 | 375 | 25 |
| 1010 | 38 | 4 |
| 1011 | 22 | 2 |
| 1100 | 42 | 3 |
| 1110 | 135 | 16 |
| 1111 | 16 | 1 |

The 11 zero-flag cases are **not certified unchanged**: all 642 before-repo-set command strings changed, and upstream reports rebuilt images and changed protocol. The HARD subset is selected using model outcomes; it is not an independently sampled blind cohort. We do not label any task as newly correct, incorrect, easier, harder or contaminated.

## Selection alone can change a score

For fixed binary outcomes on a full roster of n tasks, with s successes and a retained subset of m tasks but no matched outcomes, the attainable retained success count is exactly

    max(0, s - (n-m)) <= retained successes <= min(s,m).

Necessity follows because no more than n-m successes can be outside the subset and no more than m inside. Every integer in the interval is attainable by placing that many successes inside and the rest outside. Divide by m for the retained rate. Equivalently, the absolute rate change induced by removal alone is at most (n-m)/n: the full rate is the weighted average of the retained and removed rates, each in [0,1].

For example, an old score of 365/731 (49.93%) implies 276–365 retained successes, or 42.99–56.85%, **if all outcomes are fixed**. Maximum selection-only absolute difference for this roster is 89/731 = 12.18 percentage points. This is not an interval for any model's V2 score; V2 changed inputs, tests, environments and protocol, and we have no matched run outcomes here.

Practical comparison: publish exact version/roster, separately report archived V1 outcomes on all V1 and retained V1 IDs (if recorded), and rerun both systems on the same frozen V2 tasks, image digests, verifier, budgets and scoring protocol. Share paired transitions when possible. Do not relabel V1 as V2 merely because an ID matches, and do not compare HARD-51 directly as the full roster.

## Reproduce

Python 3.12.16, PyArrow 25.0.1, SQLite via Python, curl and sha256sum. Use a fresh data directory; downloads are ~23 MB total. No model execution, containers, or input repository code execution required.

```sh
python -m pip install 'pyarrow==25.0.1'
sh fetch.sh data
python audit.py data > rerun.json
cmp results.json rerun.json
python -m unittest -v test_audit
python verify_sql.py data results.json
```

Expected: exact result JSON, five passing unit tests (including 240 exhaustive small selection-bound cases), 57 independent SQLite aggregate comparisons. The SQL verification joins the source rows and uses relational set differences and ordered tuple differences; the Python calculation uses dictionary joins and set/list comparisons. Both rely on the same released source bytes. No independent human review or runtime/model re-evaluation is claimed.
