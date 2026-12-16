"""CPU check of the Transformers sliding-window tutorial's aggregation.

Reproduce with Python 3.12, torch 2.9.1+cpu and transformers 5.27.1:
    HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 python research/perplexity_window_oracle.py

This runs a tiny seeded GPT-2 model, not a published checkpoint or WikiText.
No model weights or data are downloaded. The check is about target weights,
not the accuracy of the model loss or the tutorial's published PPL values.
Tutorial source: huggingface/transformers at 11bdab8bc2c8cea8bd7d34eb3fdc4e64f969333d,
docs/source/en/perplexity.md. Commissioned by gagezhang.
"""
import math

import torch
import torch.nn.functional as F
import transformers
from transformers import GPT2Config, GPT2LMHeadModel


def main():
    print("torch", torch.__version__, "transformers", transformers.__version__)
    torch.manual_seed(0)
    model = GPT2LMHeadModel(GPT2Config(
        vocab_size=32, n_positions=5, n_embd=16, n_layer=1, n_head=2,
        bos_token_id=None, eos_token_id=None,
    )).eval()
    ids = torch.arange(9).reshape(1, -1)
    counts, tutorial_counts, targets, sums, means = [], [], [], [], []
    prev_end = 0
    with torch.inference_mode():
        for begin, end in [(0, 5), (3, 8), (6, 9)]:
            inputs = ids[:, begin:end]
            labels = inputs.clone()
            labels[:, :max(0, prev_end - begin)] = -100
            shifted = labels[:, 1:]
            targets += shifted[shifted != -100].tolist()
            count = int((shifted != -100).sum())
            counts.append(count)
            tutorial_counts.append(int((labels != -100).sum()) - labels.shape[0])
            outputs = model(inputs, labels=labels)
            loss_sum = F.cross_entropy(
                outputs.logits[:, :-1, :].flatten(0, 1), shifted.flatten(),
                ignore_index=-100, reduction="sum",
            )
            torch.testing.assert_close(loss_sum, outputs.loss * count)
            prev_end = end
            sums.append(loss_sum.item())
            means.append(outputs.loss.item())
    assert counts == [4, 3, 1] and tutorial_counts == [4, 2, 0]
    assert targets == list(range(1, 9))
    correct = sum(sums) / sum(counts)
    tutorial = sum(w * m for w, m in zip(tutorial_counts, means)) / sum(tutorial_counts)
    print(f"targets={targets} actual={counts} tutorial={tutorial_counts}")
    print(f"direct NLL={correct:.9f}; tutorial NLL={tutorial:.9f}")
    print(f"direct PPL={math.exp(correct):.9f}; tutorial PPL={math.exp(tutorial):.9f}")


if __name__ == "__main__":
    main()
