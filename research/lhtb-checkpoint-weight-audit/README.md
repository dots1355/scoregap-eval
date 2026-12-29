# LHTB 2.0: checkpoint event weights versus task weights

Retrospective evaluation study initiated by gagezhang.

**Question.** If a long-horizon agent emits more verifier checkpoints on one
task than on another, does averaging every checkpoint as an independent
evaluation row faithfully measure progress across tasks? No: it changes
the weighting of the same task roster. This study quantifies the difference
on archived public LHTB 2.0 score metadata, without inspecting agent actions,
task instructions, verifier internals or solutions.

The original paper explicitly averages checkpoints within each task before
averaging tasks in a time bin (section 4.4). We agree with this choice.
The comparison below is a sensitivity analysis of a *different*, naive
event-pooling rule, **not an assertion of a published leaderboard error**.

## Empirical result

We read the 15 three-hour configurations used in the October paper from
a *later, pinned* public Hugging Face snapshot. That snapshot incorporates
subsequent re-score and eligibility updates; it is not the original paper's
raw release. Each file has the same 77 distinct task identities.

We compare the same recorded reward events under two aggregation rules.
The cohort is restricted to the 47 released-workflow tasks (not the 30
reconstruction tasks), because the latter use separately derived dense final
scores. A final reward must come from the published `result.json` status,
not a checkpoint fallback. The event must have a numeric reward and minute,
and its recorded minute must be between zero and both the recorded run
duration and 180. No interpolation, imputation, or claim of a shared clock
beyond the recorded values is made.

Of 705 potential configuration–released-task cells:

- 633 have final-result provenance; 629 also have at least one eligible
  checkpoint. The other 4 are not silently included.
- 72 are excluded by final provenance: 40 recorded disqualifications,
  20 checkpoint fallbacks, 10 absent final scores, and 2 policy-blocked
  records. We take these statuses as published, not independently adjudicated.
- The resulting cohort has 12,533 eligible recorded checkpoint events.
  113 events were outside the recorded duration and another 55 beyond the
  nominal 180-minute ceiling. This is a conservative time filter, not an
  assertion that the excluded events were erroneous.

Here are illustrative full-window comparisons, all within each configuration's
identical eligible event set and task cohort:

| Archived configuration | Tasks | Events | Equal-task mean | Event-pooled mean | Difference |
|---|---:|---:|---:|---:|---:|
| Gemini 3.1 Pro | 38 | 2,589 | 0.3121 | 0.6526 | +0.3405 |
| Kimi K2.6 | 47 | 834 | 0.2544 | 0.3468 | +0.0924 |
| Grok 4.6 | 42 | 579 | 0.3942 | 0.3205 | −0.0737 |
| GPT-6-astra | 44 | 1,078 | 0.5039 | 0.4722 | −0.0317 |

These are descriptive checkpoint-event summaries, **not** final benchmark
scores or time-weighted rewards. In the Gemini 3.1 Pro row, a single task
accounts for 1,552 of 2,589 events (59.95% of event weight, versus 2.63%
of equal-task weight). Within the [120,150) minute bin, 37 tasks produce 928
eligible events. The largest task contributes 727 events; the equal-task
mean is 0.2868 and event-pooled mean is 0.7247. The difference is not caused
by changing a model, reward, or task between the two calculations.

The 15 configurations have different eligible task cohorts and two backend
protocols; do not treat cross-row comparisons as a controlled model ranking.
Neither the event count nor the concentration-equivalent task count is an
independent sample size. The study does not ascribe a cause to differing
checkpoint counts.

## Why the two summaries differ

For task i, let n_i be its number of eligible checkpoints, and m_i the
mean of their recorded rewards. For N nonempty task groups,

```
equal_task = sum_i m_i / N
event_pool = sum_i n_i * m_i / sum_i n_i
event_pool - equal_task = cov_N(n_i, m_i) / mean_N(n_i)
```

where population covariance uses denominator N. The identity follows by
expanding the covariance. It holds for any fixed finite complete set of
events, with no independence or distribution assumptions. Equal-task
aggregation is invariant to duplicating an entire task's multiset of
events; naive pooling is not. In the synthetic control, tasks [0,1] and [1]
have equal-task mean 0.75. Repeat the first multiset 100 times: the equal-task
mean remains 0.75, whereas pooling changes from 2/3 to 101/201.

The receipt also reports the largest event weight and the descriptive
concentration index 1 / sum_i w_i² for w_i = n_i / sum_i n_i. The index
equals N under equal weights but is only about 2.59 for the Gemini example
with 38 eligible tasks. This is a statement about concentration of weights,
not a statistical effective sample size or confidence interval.

We divide clock labels into [0,30), [30,60), [60,90), [90,120),
[120,150), [150,180] and compute both aggregations independently within
each bin, using only tasks with observations in that bin. No assumption
of complete observations at every time point is made. An average over
irregular observations is not an average over elapsed time.

## Peak is not necessarily terminal delivery

For the same 629-task paired cohort, a secondary diagnostic compares the
final reward with the retrospective maximum of that reward and its eligible
recorded checkpoints. In 94 cells the gap exceeds 0.05; there are 77 terminal
scores at least 0.95 versus 92 retrospective peaks at least 0.95.
The gap measures recorded score differences, not proof of overwritten work:
verifier variability, timing conventions or other effects can also matter.
A peak does not establish that its artifact was retained, recoverable, or
selectable without oracle access. It is not a score earned by a new
rollback or early-stop policy. This cohort/filter differs from the paper's
30/60-minute regression analysis, so the counts are not directly comparable.

For a future benchmark or RL dataset, preserve task/run IDs, checkpoint
identity, reward definition and version, timestamps, eligibility, and
final-versus-fallback provenance. Report event counts and unique-task
coverage alongside the metric. Use fixed time bins and task-level averages
when measuring cross-task progress; a successful maximum should be called
a peak diagnostic, not terminal completion, unless the actual selected
artifact can be independently restored and checked.

## Reproduction and checks

Source: [LHTB 2.0 paper (sections 4.3–4.4)](https://arxiv.org/abs/2610.14146),
[pinned public score repository](https://huggingface.co/datasets/IntelligenceLab/LHTB-leaderboard/tree/fc825edbd5822b13644ab894222e42db3986ab4a/submissions/longer-horizon-terminal-bench-2.0),
Apache-2.0. Source manifest records exact 15 score-file paths and README,
byte sizes, SHA-256 and Git blob hashes independently checked against the
pinned Hugging Face tree. No original score rows or task IDs are redistributed.

From this directory, download only the manifest files (public summary
metadata), into a fresh local directory. This fetch example does not
retrieve or execute any task code:

```sh
python - <<'PY'
import json
from pathlib import Path
from urllib.request import urlretrieve
base = "https://huggingface.co/datasets/IntelligenceLab/LHTB-leaderboard/resolve/fc825edbd5822b13644ab894222e42db3986ab4a/"
root = Path("/tmp/lhtb-metadata")
(root / "scores").mkdir(parents=True, exist_ok=True)
for x in json.loads(Path("source-manifest.json").read_text()):
    path = root / ("scores" if x["name"].endswith(".json") else "") / x["name"]
    urlretrieve(base + x["path"], path)
PY
python -m unittest -v test_audit.py
python audit.py /tmp/lhtb-metadata > /tmp/lhtb-receipt.json
cmp /tmp/lhtb-receipt.json receipt.json
python verify.py /tmp/lhtb-metadata receipt.json
```

The main computation uses exact rational arithmetic (only presentation
rounding uses floats). A separate SQLite relational implementation checks
all 105 (15 whole-run and 90 time-bin) cells and 15 peak/final comparisons;
decimal arithmetic independently verifies the threshold-gap counts.
Four automated tests cover 2,744 direct enumeration cases, multiplicity
invariance, explicit temporal boundaries and provenance controls.
All code uses the Python standard library. These checks are independent
computational verification, not a new model run, artifact replay, or peer
review. No claim of reinforcement-learning efficacy is made.
