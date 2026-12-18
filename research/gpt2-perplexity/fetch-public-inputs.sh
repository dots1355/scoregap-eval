#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p model
m=https://huggingface.co/openai-community/gpt2/resolve/607a30d783dfa663caf39e06633721c8d4cfcd7e
ds=https://huggingface.co/datasets/Salesforce/wikitext/resolve/b08601e04326c79dfdd32d625aee71d232d685c3
for f in config.json tokenizer.json tokenizer_config.json model.safetensors; do
  curl -fLsS --retry 1 "$m/$f" -o "model/$f"
done
curl -fLsS --retry 1 "$ds/wikitext-2-raw-v1/test-00000-of-00001.parquet" -o test.parquet
sha256sum -c pinned-files.sha256
