"""Project non-text label columns from an immutable HF Parquet shard with bounded HTTP ranges."""
import base64
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

import pyarrow.parquet as pq

REPO = "open-r1/OpenR1-Math-Raw"
REVISION = "8d393c2b3e26e522ba5a9f57ded43211a55e65c7"
COLUMNS = ["problem_type", "generations_count", "correctness"]


class RangeFile(io.RawIOBase):
    def __init__(self, url, byte_budget=16*1024*1024, cache_dir=None):
        self.url = url
        self.position = 0
        self.byte_budget = byte_budget
        self.receipt = []
        self.size = None
        self.etag = None
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.tail_start, self.tail = self.fetch("bytes=-65536", 65536)

    def fetch(self, spec, length):
        if sum(r["length"] for r in self.receipt) + length > self.byte_budget:
            raise ValueError("range read exceeds bounded byte budget")
        # First read is always a new remote suffix request; its object ETag and
        # size must agree with every cached range before any cache is reused.
        path = None
        if self.cache_dir is not None and self.size is not None and not spec.startswith("bytes=-"):
            path = self.cache_dir / (hashlib.sha256((self.url + "|" + spec).encode()).hexdigest() + ".json")
        source = "network"
        if path is not None and path.exists():
            saved = json.loads(path.read_text())
            if (saved["url"], saved["spec"], saved["etag"], saved["size"]) != (
                    self.url, spec, self.etag, self.size):
                raise ValueError("cached range object identity mismatch")
            start, end = map(int, spec[6:].split("-"))
            data = base64.b64decode(saved["data"], validate=True)
            if (saved["start"], saved["end"]) != (start, end) or len(data) != end-start+1 or len(data) > length:
                raise ValueError("invalid cached range length")
            if hashlib.sha256(data).hexdigest() != saved["sha256"]:
                raise ValueError("cached range hash mismatch")
            source = "cache"
        else:
            req = Request(self.url, headers={"Range": spec, "Accept-Encoding": "identity"})
            with urlopen(req, timeout=35) as response:
                content_range = response.headers.get("Content-Range", "")
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
                if response.status != 206 or match is None:
                    raise ValueError("server did not supply a valid byte range")
                start, end, total = map(int, match.groups())
                etag = response.headers.get("ETag")
                if not etag:
                    raise ValueError("missing remote object identity")
                if self.size is None:
                    self.size, self.etag = total, etag
                elif total != self.size or etag != self.etag:
                    raise ValueError("inconsistent remote object identity")
                if spec.startswith("bytes=-"):
                    expected = (max(0, total-length), total-1)
                else:
                    expected = tuple(map(int, spec[6:].split("-")))
                if (start, end) != expected or end-start+1 > length:
                    raise ValueError("wrong range returned")
                data = response.read(length+1)
                if len(data) != end-start+1:
                    raise ValueError("wrong range length")
            if path is not None:
                entry = {"url": self.url, "spec": spec, "etag": self.etag, "size": self.size,
                         "start": start, "end": end, "sha256": hashlib.sha256(data).hexdigest(),
                         "data": base64.b64encode(data).decode("ascii")}
                temp = path.with_suffix(f".{os.getpid()}.tmp")
                temp.write_text(json.dumps(entry, separators=(",", ":")), encoding="utf-8")
                temp.replace(path)
        self.receipt.append({"start": start, "end": end, "length": len(data),
                             "sha256": hashlib.sha256(data).hexdigest(), "source": source})
        return start, data

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[whence]
        if base + offset < 0:
            raise ValueError("negative seek")
        self.position = base + offset
        return self.position

    def read(self, n=-1):
        start = self.position
        if n < 0:
            n = self.size - start
        n = max(0, min(n, self.size-start))
        if n == 0:
            return b""
        if start >= self.tail_start:
            data = self.tail[start-self.tail_start:start-self.tail_start+n]
        else:
            _, data = self.fetch(f"bytes={start}-{start+n-1}", n)
        self.position += len(data)
        return data


def project(shard, target):
    name = f"data/train-{shard:05d}-of-00039.parquet"
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{name}"
    f = RangeFile(url, cache_dir=target.parent / "range-cache" / f"shard{shard}")
    parquet = pq.ParquetFile(f)
    print("projecting", name, parquet.metadata.num_rows, parquet.metadata.num_row_groups, flush=True)
    table = parquet.read(columns=COLUMNS, use_threads=False)
    rows = table.to_pylist()
    assert len(rows) == parquet.metadata.num_rows
    target.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":"))+"\n", encoding="utf-8")
    receipt = {"repo": REPO, "revision": REVISION, "shard": name, "source_etag": f.etag,
               "source_bytes": f.size, "projected_columns": COLUMNS, "rows": len(rows),
               "range_reads": f.receipt, "projected_sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    target.with_suffix(".receipt.json").write_text(json.dumps(receipt, indent=2)+"\n")
    print("read", sum(r["length"] for r in f.receipt), "bytes,", len(f.receipt), "ranges; network",
          sum(r["length"] for r in f.receipt if r["source"] == "network"), "bytes", flush=True)


if __name__ == "__main__":
    project(int(sys.argv[1]), Path(sys.argv[2]))
