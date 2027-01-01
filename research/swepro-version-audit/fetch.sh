#!/bin/sh
set -eu
dir=${1:?usage: sh fetch.sh DATA_DIRECTORY}
mkdir -p "$dir"
base=https://huggingface.co/datasets/ScaleAI/SWE-bench_Pro/resolve
rev=2d52cb3df914a3fcf80c7f66738b3a88ae37fc50
for config in v1 default hard; do
    curl -fsSL --retry 2 "$base/$rev/data/$config/test-00000-of-00001.parquet" -o "$dir/$config.parquet"
done
curl -fsSL --retry 2 "$base/7ab5114912baf22bb098818e604c02fe7ad2c11f/data/test-00000-of-00001.parquet" -o "$dir/original.parquet"
(cd "$dir" && sha256sum -c <<'HASHES'
c8cd7115496ad4e9a8b21d088cef576a65bf821bb542b24336f13f714cef13f8  v1.parquet
1067f72c1f43bbc578276888625db3b836cebb535546c9eaf824c5d5dd104a7f  default.parquet
abe9b2280ae470ae5742698979855e40ecc5c83c7aa6c679afb4ee964e951d3c  hard.parquet
c8cd7115496ad4e9a8b21d088cef576a65bf821bb542b24336f13f714cef13f8  original.parquet
HASHES
cmp v1.parquet original.parquet)
