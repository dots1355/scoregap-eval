# Sliding-window perplexity: a GPT-2 reproduction

**Project initiator: gagezhang.** This note is a reproducible measurement, not a paper submission or an upstream fix.

In the [Transformers fixed-window perplexity guide](https://huggingface.co/docs/transformers/en/perplexity), the loss is averaged over valid next-token targets. In the checked example, the outer loop also subtracts one from each window's number of unmasked labels. The subtraction is needed only if that window's position zero is unmasked: the model's causal shift discards position zero, but later overlapping windows already mask it. The affected operation is the tutorial's *weighting across windows*, not GPT-2's per-window loss.

## Check on pretrained weights

- Model: [openai-community/gpt2 at 607a30d](https://huggingface.co/openai-community/gpt2/tree/607a30d783dfa663caf39e06633721c8d4cfcd7e), the 124M model.
- Data: [Salesforce/wikitext at b08601e](https://huggingface.co/datasets/Salesforce/wikitext/tree/b08601e04326c79dfdd32d625aee71d232d685c3), WikiText-2 raw test rows joined with two newlines, then the first 1,537 tokenizer IDs.
- Window length 1,024; stride 512. CPU PyTorch 2.9.1+cpu, Transformers 5.27.1 and a separately pinned main revision `bf24d72bac06bfc853f12117e27c45e99627cec6`; both gave the same reported measurements.

| Aggregation | Window weights | Total weight | Mean NLL (nat/token) | PPL |
| --- | --- | ---: | ---: | ---: |
| Actual shifted target count; checked against per-token NLL | 1023 / 512 / 1 | 1536 | 3.042554085 | 20.958705256 |
| Tutorial weighting | 1023 / 511 / 0 | 1534 | 3.043669682 | 20.982099766 |

The last window contributes one valid target but is given zero weight by the tutorial. The mean NLL difference in this slice is +0.001115597 nat/token. Its sign is not guaranteed: it depends on the losses of the windows that are underweighted.

## How to verify

The exact per-window weight is `(labels[..., 1:] != -100).sum()`. For an independent check, score shifted logits against the shifted labels with reduction set to sum and ignore index set to -100; sum the losses and divide by the total number of valid targets before exponentiating. Confirm that the selected target indices cover every input position after the first exactly once. The [pinned tiny GPT-2 oracle](https://github.com/dots1355/scoregap-eval/blob/ad58258b68034767d4e77c1d856fcfd5b514ec06/research/perplexity_window_oracle.py) provides a small runnable control: true weights 4/3/1, tutorial weights 4/2/0.

This measurement covers a fixed prefix, not the full test split or the larger GPT-2 model used in the guide. No upstream issue or pull request is implied.

## Run the full prefix check

Use Python 3.12 on Linux x86-64. The download is approximately 525 MiB. The public data and model weights are fetched by revision and verified against pinned SHA-256 hashes; they are not redistributed here.

```sh
bash fetch-public-inputs.sh
python3.12 -m venv .venv
.venv/bin/pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.lock.txt
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 .venv/bin/python measure.py
```

Compare the result with [release.json](release.json). For the [pinned main revision](https://github.com/huggingface/transformers/tree/bf24d72bac06bfc853f12117e27c45e99627cec6), set `PYTHONPATH` to that checkout's `src` directory and compare with [main.json](main.json).
