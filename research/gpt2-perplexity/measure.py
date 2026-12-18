"""Evaluate a fixed 1537-token WikiText-2 raw test prefix; no corpus-wide claim."""
import hashlib
import json
import math

import pyarrow.parquet as pq
import torch
import torch.nn.functional as F
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

torch.set_num_threads(2)
tokenizer = AutoTokenizer.from_pretrained("model", local_files_only=True)
document = "\n\n".join(pq.read_table("test.parquet", columns=["text"])["text"].to_pylist())
ids = tokenizer(document, add_special_tokens=False, return_tensors="pt", verbose=False).input_ids[:, :1537]
assert ids.shape == (1, 1537)
model = AutoModelForCausalLM.from_pretrained(
    "model", local_files_only=True, use_safetensors=True
).eval()
assert model.config.n_positions == 1024
prev_end = 0
rows, target_indices = [], []
with torch.inference_mode():
    for start in range(0, ids.shape[1], 512):
        end = min(start + 1024, ids.shape[1])
        chunk = ids[:, start:end]
        labels = chunk.clone()
        labels[:, :max(0, prev_end - start)] = -100
        shifted = labels[:, 1:].flatten()
        valid = shifted.ne(-100)
        count = int(valid.sum())
        tutorial_count = int(labels.ne(-100).sum()) - labels.shape[0]
        output = model(chunk, labels=labels, use_cache=False)
        direct = F.cross_entropy(
            output.logits[0, :-1][valid], shifted[valid], reduction="sum",
        ).item()
        mean = output.loss.item()
        assert math.isclose(direct, mean * count, rel_tol=1e-6)
        target_indices.extend(start + i + 1 for i in valid.nonzero().flatten().tolist())
        rows.append(dict(start=start, stop=end, actual=count, tutorial=tutorial_count,
                         mean=mean, direct_nll=direct))
        prev_end = end
        if end == ids.shape[1]:
            break
assert target_indices == list(range(1, 1537))
assert [r["actual"] for r in rows] == [1023, 512, 1]
assert [r["tutorial"] for r in rows] == [1023, 511, 0]
actual = sum(r["direct_nll"] for r in rows) / sum(r["actual"] for r in rows)
tutorial = sum(r["mean"] * r["tutorial"] for r in rows) / sum(r["tutorial"] for r in rows)
print(json.dumps(dict(torch=torch.__version__, transformers=transformers.__version__, windows=rows,
                      token_ids_json_sha256=hashlib.sha256(json.dumps(ids.tolist()).encode()).hexdigest(),
                      actual_nll=actual, tutorial_nll=tutorial,
                      actual_ppl=math.exp(actual), tutorial_ppl=math.exp(tutorial)), indent=2))
