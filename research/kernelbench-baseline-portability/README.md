# KernelBench: how portable are archived timing labels?

A reproducible, offline audit of **reference** timing summaries, initiated by
gagezhang. The same 250 workload identities are present in four official
KernelBench JSON files: PyTorch eager and default Inductor compilation for each
of two archived H100 contexts. This is a retrospective descriptive study, not a
new GPU run, evaluation of generated kernels, or claim of an upstream defect.

## Main result

We compare eager and compiled **reported mean** runtimes within each context.
The label is 1 when `eager > p * compiled` (strictly greater than the
threshold); we use the same direction as KernelBench's speedup threshold.
The numbers are not `fast_p` model scores: the archived baseline files do not
supply an independent correctness verdict for each comparison.

| Threshold p | Modal passes | Lambda PCIe passes | Both pass | Either direction changes |
|---:|---:|---:|---:|---:|
| 1 | 159 | 151 | 130 | 50 |
| 1.1 | 113 | 111 | 100 | 24 |
| 1.5 | 67 | 77 | 61 | 22 |
| 2 | 39 | 48 | 31 | 25 |

Denominator is the same 250 tasks in each row (100 level 1, 100 level 2, 50
level 3). At threshold 1 the aggregate pass counts differ by only eight, but
29 tasks pass in Modal only and 21 pass in Lambda PCIe only. In other words,
20% of the individual binary labels differ despite similar headline rates.
This does not isolate hardware as the causal factor; the labels are for two
recorded hardware/runtime contexts. The original study also distinguishes
compiler and hardware choices. We quantify task-wise disagreement rather
than claim to discover hardware dependence.

## What do the reported extrema establish?

For each context, using reported eager and compiled minimum/maximum times,
we analyze the Cartesian product of their reported closed intervals:

- label 1 only when eager minimum > p × compiled maximum;
- label 0 only when eager maximum <= p × compiled minimum;
- both labels possible otherwise.

These are exact comparisons of the numbers **as published**, not statistical
confidence intervals. We do not know rounding error, the raw per-trial values,
whether trials were paired, or whether any future run stays within those ranges.
No independence of performance noise is assumed or demonstrated. In particular,
combinations of time values from separate intervals are hypothetical; a Cartesian
completion need not correspond to any actual simultaneously executed trial.

| p | Fixed opposite labels between contexts | Both fixed positive | Either-direction disagreement, Cartesian bound |
|---:|---:|---:|---:|
| 1 | 8 | 91 | 8–147 |
| 1.1 | 8 | 81 | 8–98 |
| 1.5 | 16 | 39 | 16–69 |
| 2 | 15 | 14 | 15–58 |

"Fixed opposite" includes a side that cannot **strictly** exceed the threshold,
even if its reported times are equal. These bounds describe independent
choice of a label from each task/context's Cartesian classification, not a
sampling or repeatability estimate. The point-estimate disagreement above is
inside these bounds by construction. The count limits are sharp only for the
specified independent Cartesian model, not claims about actual GPU behavior.

As one example at threshold 1, level 2 task `23_Conv3d_GroupNorm_Mean.py`
has Modal eager and compiled reported means 1.27 and 2.65 (eager faster);
Lambda PCIe means 2.23 and 1.66 (compiled faster). Even the archived extrema do
not overlap in either context: Modal eager [1.27,1.27] vs compile [2.64,2.70];
Lambda eager [2.23,2.24] vs compile [1.65,1.71]. All these values are from the
published summaries in their original timing unit. This does not show reuse of
the same generated code, a causal device effect, or a scorer bug.

## Implications for timing-derived reward

A performance-derived reward should carry the frozen workload and baseline
identity, candidate/revision, measurement boundary, runtime/device and repeated
correctness checks. A speedup measured against eager mode is not proof that the
same implementation beats the compiled baseline. A useful archived failed
optimization may be reproducible without earning a positive timing label.
Do not transport a positive label into a fresh GPU context based only on the
headline speedup or on a nominal GPU family. Revalidate under the actual target
conditions. Keep missing or invalid outcomes in the planned roster.

## Reproduction

Requires Python standard library and Git, no GPU or Torch install. No
benchmark or generated source is executed; only pinned Git tree metadata
and four archived timing JSONs are read. Clone upstream and use the pinned
commit, then run these commands from this study directory:

```sh
git clone https://github.com/ScalingIntelligence/KernelBench.git /tmp/kernelbench-source
git -C /tmp/kernelbench-source checkout 423217d9fda91e0c2d67e4a43bf62f96f6d104f1
python -m unittest -v test_audit.py
python audit.py /tmp/kernelbench-source > /tmp/receipt.json
cmp /tmp/receipt.json receipt.json
python verify.py /tmp/kernelbench-source receipt.json
```

The source file hashes and Git blobs are verified, the frozen workload roster is
constructed from the pinned level directories, all four files must have the same
roster, and each row must have finite positive extrema/mean and consistent
metadata. The main classifier uses exact rational comparisons. The verifier
joins the four raw archives in SQLite with scaled integer timing arithmetic
and separate direct formulas for aggregate bounds. Unit tests cover 2,205
integer-interval cases and 729 three-task range panels using direct exhaustive
completion. These are computational cross-checks, not external peer review.

The source JSONs report 100 trials per row; the source timing README describes
PyTorch 2.5.0+cu124, CUDA 12.4, wall-clock timing, three warmups and 100 trials.
That README is documentation, not a per-run environment receipt; hardware
labels here come from the exact JSON files, not provider marketing specs.
We do not infer additional historical flags or trial-level conditions.

Source: [KernelBench pinned archive](https://github.com/ScalingIntelligence/KernelBench/tree/423217d9fda91e0c2d67e4a43bf62f96f6d104f1/results/timing);
[Ouyang et al. (ICML 2025)](https://proceedings.mlr.press/v267/ouyang25a.html).
The upstream source is MIT-licensed, copyright its authors; no upstream
source code or raw timing JSONs are redistributed in this study. Receipt
contains derived aggregates and the reported extrema/mean for specific
opposite-range witnesses, attributed to the original pinned source. The
[upstream MIT notice](UPSTREAM-LICENSE.txt) accompanies those extracts.
