# Terminal-Bench 2.1: repeat-trial histograms from published aggregates

A retrospective, aggregate-only evaluation study initiated by gagezhang.

**Scope.** At the pinned public repository revision, the leaderboard submission
directory contains 20 model/agent/configuration rows. We recover the number of
tasks with each observed repeat success count using the published accuracy,
pass@2 through pass@5, and (where needed) standard error. This is an anonymous
histogram, not individual task outcomes, model trajectories, hidden task
contents, learning curves, or a fresh benchmark run.

## Results

The public static checker requires 89 tasks and at least five trials each.
Nineteen submission files list 445 distinct trial IDs, and one lists 447
(8,902 total within-submission entries). Assuming these submissions satisfy the
count contract and that their metrics follow the pinned aggregation definitions,
the anonymous histogram is uniquely identified for **all 20** under conservative
decimal rounding bands. No individual task or trial outcomes are inferred.

Two archived Gemini CLI configurations have identical trial-weighted accuracy
but very different repeat-trial patterns:

| Configuration | Successes / trials | All five pass | Mixed | All five fail | At least one succeeds |
|---|---:|---:|---:|---:|---:|
| Gemini 3 Pro Preview, high (May 1) | 293/445 | 43 | 30 | 16 | 73 |
| Gemini 3.1 Pro Preview, high (May 5) | 293/445 | 33 | 45 | 11 | 78 |

These are the final post-review cells ([May 1 applied metrics](https://github.com/harbor-framework/terminal-bench-2-1/pull/66#issuecomment-4919891277),
[May 5 applied metrics](https://github.com/harbor-framework/terminal-bench-2-1/pull/68#issuecomment-4919891382)).
The 65.84% average does not identify which tasks pass reliably. The later row
has 15 more mixed tasks and five fewer never-successful tasks, but ten fewer
always-successful tasks. This compares archived configurations, not a causal
model-version effect. Mixed binary outcomes can provide a within-group signal
for certain group-normalized rewards, but do not establish GRPO learning.

### Unequal repeat counts

The 447-trial Claude Opus 4.7 / Claude Code submission ([PR #44](https://github.com/harbor-framework/terminal-bench-2-1/pull/44))
passed the official [89 tasks × at least five static check](https://github.com/harbor-framework/terminal-bench-2-1/pull/44#issuecomment-4911326175).
The final aggregate fields at the pinned commit, after review, allow three
anonymous histograms if accuracy and pass@k alone are used. The reported
standard error resolves them to one under the pinned formula. The recovered
two six-trial tasks have one and zero successes respectively; the other
87 tasks each have five trials. The 89 task groups comprise 42 all-pass,
33 mixed and 14 all-fail groups. These are conditional reconstructions,
not independently downloaded per-task outcomes.

- Pooled trial accuracy: 308/447 = 68.9038%.
- Equal-task mean: 1847/2670 = 69.1760%.
- Difference: 0.2722 percentage points.

The pinned code reports trial-pooled accuracy; its standard-error expression
corresponds to the **equal-task mean** under independent Bernoulli repeats
within and across fixed tasks. If repeat counts differ, these are different
estimands. The recovered example has equal-task SE about 1.40686 percentage
points vs trial-pooled SE about 1.40602; both display as 1.41 when rounded
to two decimal places. This does not establish an erroneous displayed SE or
change the official score. We recommend labeling the estimand, matching
uncertainty weights, and standardizing repeat budgets for comparative
evaluation. The formula does not cover uncertain task sampling, adaptive
retry selection or correlated repeats.

## Exact reconstruction

Let a task have n trials, f failed outcomes (including disqualifications when
counted as zero), and c = n - f successes. For fixed n = 5, let h[f] be the
count of tasks with f failures. Pass@k is one minus the task-average
probability of selecting k failures without replacement. Thus the moments

```
M[k] = sum_f h[f] * choose(f,k), k = 0,...,5
```

are constrained by the published metrics:

- M[0] is the number of tasks;
- M[1] equals total failures when all tasks have five trials;
- M[k] for k >= 2 equals 89 * choose(5,k) * (1 - pass@k).

A rounded cell defines an interval, not an exact real number. Multiplying
by its denominator gives an integer candidate range. Binomial inversion
recovers the histogram by backwards substitution:

```
h[f] = M[f] - sum_{g>f} choose(g,f) * h[g].
```

Retain only nonnegative integer histograms. With two extra trials, there can
be one seven-trial task or two six-trial tasks. Enumerate their possible
failure counts, subtract their exact contributions to each moment, and
invert the residual five-trial histogram. The published standard-error cell
supplies a final constraint; compare the exact squared variance to the
squared rounding interval.

The equal-task estimator has estimated variance
`sum_i c_i f_i / (n_i² (n_i-1)) / 89²`.
For the trial-weighted estimator, multiply each task-rate variance by the
squared weight `(n_i / total_trials)²`, giving
`sum_i c_i f_i / (n_i-1) / total_trials²`.
These are conditional on a fixed roster and independent repeats. The
reconstruction deliberately allows both exact half-rounding ties; unique
identification even under that enlarged set is sufficient.

## Independent verification

The primary implementation uses exact rational arithmetic and triangular
inversion. The second implementation uses integer-programming variables for
the frequencies of each (trial count, success count) type, with no binomial
inversion. It scales all constraints to integer rows, optimizes every
variable in both directions, checks each integer witness against exact
rows, and confirms the extrema agree with the reported histogram.
**270** optimization endpoints pass. A direct exhaustive oracle over one-,
two-, and three-task panels verifies 685 rounded metric sets including
unequal repeats. The inversion test covers all 729 six-bin histograms with
each bin in {0,1,2}.

This is computational verification, not peer review or independent
verification of original task grading. No private data, individual trial
trajectories, or benchmark task solutions were read. No models were run.
The submission JSON filenames and aggregate fields are data references;
only anonymous counts are published. Within-submission trial identity
cardinality was checked, not cross-submission identity.

## Reproduce

```sh
git clone https://github.com/harbor-framework/terminal-bench-2-1.git /tmp/tb21
git -C /tmp/tb21 checkout 12b7565679ce5006230b820666353673a133db93
python -m unittest -v test_audit.py
python audit.py /tmp/tb21 > /tmp/tb-receipt.json
cmp /tmp/tb-receipt.json receipt.json
# Optional independent verification: NumPy / SciPy (tested SciPy 1.17.0)
python verify.py /tmp/tb21 receipt.json
```

The study code reads two metric/checker source files and twenty submission
JSONs, comparing bytes to pinned Git objects and recording SHA-256 receipts.
It does not execute upstream code. No raw trial IDs are redistributed.
A mismatch or ambiguous histogram fails closed; this implementation
supports zero, one or two extra trials, not arbitrary unbalanced designs.

Primary sources: pinned [metrics definitions](https://github.com/harbor-framework/terminal-bench-2-1/blob/12b7565679ce5006230b820666353673a133db93/leaderboard/src/leaderboard/core/metrics.py),
[static validation](https://github.com/harbor-framework/terminal-bench-2-1/blob/12b7565679ce5006230b820666353673a133db93/leaderboard/src/leaderboard/ci/static_analysis.py)
and [submission records](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/leaderboard/submissions).
