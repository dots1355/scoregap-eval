# Reproducing the retained-label audit

Work in this directory in an isolated Python environment. The scripts are run from the directory containing them. This case study reports an audit of published label arrays, not a training run.

**Source:** `open-r1/OpenR1-Math-Raw`, revision `8d393c2b3e26e522ba5a9f57ded43211a55e65c7`. The official [dataset card](https://huggingface.co/datasets/open-r1/OpenR1-Math-Raw/blob/8d393c2b3e26e522ba5a9f57ded43211a55e65c7/README.md) is licensed Apache-2.0. The manifest records names and revision. It is not an independent source signature. We do not distribute original prompts, generations, labels or range-cache bytes.

## Environment

The checked run used Python 3.12.16 and PyArrow 25.0.1. The rest of the research scripts use the standard library. Install PyArrow from your normal package index and clone the exact verified Scoregap release in a separate directory:

```sh
python -m pip install 'pyarrow==25.0.1'
git clone https://github.com/dots1355/scoregap-eval.git ../scoregap-v04
git -C ../scoregap-v04 checkout 9367f8127d7c26362fe6036fd588b53286dac8de
git -C ../scoregap-v04 rev-parse HEAD
python -m unittest -v test_project_shard.py test_aggregate_audit.py test_report_audit.py test_validate_receipts.py
```

Do not use Python's optimized mode (`-O`), which disables the internal invariant assertions. The pinned Scoregap CLI and the independently implemented enumerated bounds are compared for each shard.

## Retrieve and verify

The retrieval projects three non-text columns only, using bounded byte-range requests. The source is public; network access is needed. Each request validates source range and object identity and saves a local cache record. Parquet footers may contain statistics from other columns; **do not publish cache bytes**. Existing complete projections are verified by hash before they are reused; partial retrievals are never added to aggregates. Use small batches of at most two concurrent workers to avoid excessive requests. Failure logs stay in the local directory. If a host times out, pause and retry the failed shards later; the cache is reused only after a fresh remote suffix verifies the ETag and size. A changed identity/corrupt cache is a failure, not a reason to silently mix source versions.

```sh
# One bounded batch, then later batches with the remaining IDs.
python run_batch.py 0 1 --scoregap "$(realpath ../scoregap-v04)"
# Repeat for 2–38 in small batches. Check every batch's exit status.
# Bash: only canonical numbered projections (not replay files).
files=(shard{0..38}.json)
python validate_receipts.py "${files[@]}" --manifest repo_manifest.json -o receipts.json
python aggregate_audit.py "${files[@]}" -o aggregate.json
python report_audit.py aggregate.json -o report.json
python independent_check.py aggregate.json "${files[@]}"
```

For a partial run, supply the actual set of distinct completed canonical shard filenames to all four commands, and retain the partial-scope warning. A missing shard must never be treated as zero rows. The report with 39 unique pinned source names can compare candidate denominators against the card, but matching counts do not prove the publisher's generating procedure.

## What can be compared

The exact JSON projection hashes may depend on Python/PyArrow serialization and the pinned object; compare the per-shard receipt identity, projection hashes, and aggregate data. Network versus cache receipts can vary by retry history. The independently implemented checker validates counts from the same projected bytes; it is not third-party review. No prompt text, solution correctness, original rollout plans, or actual trainer reward use has been independently established.
