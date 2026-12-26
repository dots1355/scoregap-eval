# First-error labels are not full step-level labels

A reproducible audit of the **published, selected ProcessBench evaluation
traces**, not a new model evaluation. The central distinction is between
local step correctness, prefix validity and final-answer correctness.
Project initiated by **gagezhang**.

## Findings

The four public files contain 3,400 traces and 25,697 reformatted steps.
We reproduced the published split/error counts and then quantified the
supervision scope of the first-error index.

| Split | Traces | Steps | Label-implied correct prefix | First erroneous step | Suffix: unknown local status |
|---|---:|---:|---:|---:|---:|
| GSM8K | 400 | 2,082 | 1,361 | 207 | 514 |
| MATH | 1,000 | 6,505 | 3,772 | 594 | 2,139 |
| OlympiadBench | 1,000 | 8,819 | 5,161 | 661 | 2,997 |
| Omni-MATH | 1,000 | 8,291 | 4,033 | 759 | 3,499 |
| **Total** | **3,400** | **25,697** | **14,327** | **2,221** | **9,149** |

The suffix represents **35.60%** of exported steps. This is not a count
of incorrectly annotated steps: their local validity is not separately
specified by the first-error label. Correct earlier steps are implied by
the annotation contract, not newly reviewed in this audit.

### Three different targets

Given a trace of length n, with first error k (zero-indexed) or −1 if clean:

- **Local step correctness** derived from the first-error annotation:
  steps before k are positive, step k is negative, later steps unknown.
  A clean trace has all positives.
- **Prefix-ever-error validity**: the prefix through a step is invalid if
  it contains the annotated error. Once an error occurs, all subsequent
  prefixes are invalid by definition. This is not a local-step label,
  nor does it determine whether the model ultimately repairs a mistake.
- **Final-answer outcome**: one trace-level label. The dataset's
  final-answer field was produced by an automated checker; it is not a
  new independently adjudicated step label.

For a synthetic four-step trace whose annotated first error is at index 1
and whose final answer is accepted, the three targets are:

| Target | Step 0 | Step 1 | Step 2 | Step 3 |
|---|---|---|---|---|
| Local correctness inferred from first error | 1 | 0 | unknown | unknown |
| Prefix has no annotated error | 1 | 0 | 0 | 0 |
| Final-answer label broadcast (illustration only) | 1 | 1 | 1 | 1 |

The first row's unknowns remain unknown even if the final answer is
accepted. The third row repeats one outcome label, not four independent
measurements. The appropriate target depends on the evaluation contract.

If the prefix-ever-error label is used as a local-step target, it
assigns 9,149 suffix negatives without local supervision. The nominal
negative count grows from 2,221 to 11,370 (5.12×). Such a transformation
is legitimate for the prefix target, not evidence of local errors.

If the final-answer label is broadcast to each step and interpreted as
local correctness, it disagrees with 5,244 label-implied known step
positions (31.69% of the 16,548 known positions): 4,723 earlier positive
steps in final-negative traces and 521 first errors in final-positive
traces. The remaining 9,149 suffix positions are not adjudicable by this
comparison. Under arbitrary binary completion of those unknown suffix
positions, the total disagreement count has sharp endpoints 5,244 and
14,393 (20.41%–56.01% of all 25,697 positions); these are identification
bounds, not confidence intervals or estimated error rates. Broadcasting
the clean-trace indicator instead disagrees
with 6,192 known positive-prefix positions. Neither is a criticism of
an intentionally different target (e.g., predicting eventual success).

Among present positions, the proportion after the known first error
rises from 0/3,400 at index 0 to 1,272/2,786 (45.66%) at index 4 and
1,592/2,436 (65.35%) at indices 10 and later. This describes the selected
dataset, not a claim about how errors evolve in all model traces.

### Why retrospective cohorts are not rollout groups

Grouping by exact problem string within each split gives 2,842 groups,
430 with multiple traces (988 rows). Final-answer mixed status occurs
in 326 groups; process-clean mixed status in 241. In 100 repeated
groups only the former is mixed; in 15 only the latter is mixed.
With exact (problem string, generator name) keys, there are 3,335
groups; 65 pairs (130 rows) have multiple traces, all final-answer mixed,
but only 40 process-clean mixed. The other 25 are process-nonmixed.

These are selected, retrospective cohorts, **not** original planned
rollout groups. Model ID alone cannot establish identical inference
conditions. Exact text is not semantic deduplication. The authors
purposely balanced final outcomes, removed unresolved expert annotations
and discarded rare final-negative/process-clean cases. No rate here is
an unbiased estimate of original rollouts, verifier accuracy or
training effects.

## Practical consequence

A process-reward export should declare its target (local, prefix or
final outcome), label provenance, unit/denominator, error index, known
states and treatment of unadjudicated suffix. If the local target is
intended, keep suffix labels masked/unknown until further stepwise
adjudication. Record the original sequence and grouping; do not turn
masked positions into zero reward silently or infer a planned GRPO
roster from this evaluation corpus. Keep this benchmark held out of
training and threshold selection if it will be used to measure generalization;
apply the label-contract check to separate training data.

## Reproduce

Primary source: Qwen Team, *ProcessBench: Identifying Process Errors in
Mathematical Reasoning*, ACL 2025, [paper](https://arxiv.org/html/2412.06559v2),
sections 3.1–3.3. The paper already documents the final-answer/process
distinction and the ambiguity of steps following an error. This audit
adds counts of step-label coverage and transformation disagreements,
plus exact-text retrospective cohort counts; it does not claim discovery
of the underlying distinction.

Data: [Qwen/ProcessBench](https://huggingface.co/datasets/Qwen/ProcessBench/tree/3bdcd5371ed567559a78f559c01c13a6deee7604),
revision `3bdcd5371ed567559a78f559c01c13a6deee7604`. Dataset card lists
Apache-2.0; no source rows, questions, solutions, IDs or cache are
redistributed. The scripts verify exact four JSON hashes before auditing.
From this case-study directory, download the exact four source files into
a local `source/` directory (network access only for retrieval).
Do not include the source directory in a publication. Use Python 3.10+
(standard library only):

```sh
mkdir -p source
rev=3bdcd5371ed567559a78f559c01c13a6deee7604
for split in gsm8k math olympiadbench omnimath; do
  curl -fL "https://huggingface.co/datasets/Qwen/ProcessBench/resolve/$rev/$split.json" \
    -o "source/$split.json" || exit 1
done
sha256sum -c SHA256SUMS
python audit_process.py source > reproduced.json
# Compare with aggregate.json
cmp reproduced.json aggregate.json
python independent_check.py source aggregate.json
python -m unittest -v test_audit_process.py
```

The independent check expands the labels into per-step SQLite records and
compares 305 scalar/structure values; it independently pins all four
source hashes and rejects missing or duplicate reported strata. Five
test methods include source tampering, missing strata and 10,300
(length, first-error, final-outcome) cases for lengths 1–100. No new
human annotation, training, model inference or external peer review
was performed.
