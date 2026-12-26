import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from project_shard import RangeFile


class FakeResponse:
    status = 206

    def __init__(self, start, end, total, etag, data):
        self.headers = {"Content-Range": f"bytes {start}-{end}/{total}", "ETag": etag}
        self.data = data

    def read(self, length):
        return self.data[:length]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def source(request, timeout, etag='"stable"'):
    spec = request.get_header("Range")
    size = 100000
    if spec.startswith("bytes=-"):
        start, end = size-int(spec[7:]), size-1
    else:
        start,end = map(int,spec[6:].split("-"))
    return FakeResponse(start,end,size,etag, b"a"*(end-start+1))


class CacheTests(unittest.TestCase):
    def test_resume_fetches_footer_and_reuses_checked_range(self):
        with TemporaryDirectory() as d, patch("project_shard.urlopen", side_effect=source) as mock:
            f = RangeFile("https://example.test/pinned.parquet", cache_dir=d)
            self.assertEqual(f.fetch("bytes=0-7",8)[1], b"a"*8)
            self.assertEqual(mock.call_count,2)
            g = RangeFile(f.url, cache_dir=d)
            self.assertEqual(g.fetch("bytes=0-7",8)[1], b"a"*8)
            self.assertEqual(mock.call_count,3)
            self.assertEqual(g.receipt[-1]["source"],"cache")

    def test_corrupt_range_rejected(self):
        with TemporaryDirectory() as d, patch("project_shard.urlopen", side_effect=source):
            f = RangeFile("https://example.test/pinned.parquet", cache_dir=d)
            f.fetch("bytes=0-7",8)
            path = next(Path(d).glob("*.json"))
            cached = json.loads(path.read_text())
            cached["sha256"] = "bad"
            path.write_text(json.dumps(cached))
            g = RangeFile(f.url,cache_dir=d)
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                g.fetch("bytes=0-7",8)

    def test_changed_object_identity_rejected(self):
        with TemporaryDirectory() as d:
            with patch("project_shard.urlopen", side_effect=source):
                f = RangeFile("https://example.test/pinned.parquet", cache_dir=d)
                f.fetch("bytes=0-7",8)
            with patch("project_shard.urlopen", side_effect=lambda req,timeout: source(req,timeout,'"changed"')):
                g = RangeFile(f.url, cache_dir=d)
                with self.assertRaisesRegex(ValueError,"identity mismatch"):
                    g.fetch("bytes=0-7",8)


if __name__ == "__main__":
    unittest.main()
