import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from validate_receipts import check, EXPECTED_SHARDS, REPO, REVISION, COLUMNS


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.dir = TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name)/"shard0.json"
        self.path.write_text("[]\n")
        self.manifest = {"id":REPO,"sha":REVISION,"siblings":[{"rfilename":s} for s in EXPECTED_SHARDS]}
        self.receipt = {"repo":REPO,"revision":REVISION,"shard":"data/train-00000-of-00039.parquet",
                        "projected_columns":COLUMNS,"source_etag":'"x"',"source_bytes":70000,"rows":0,
                        "projected_sha256":hashlib.sha256(self.path.read_bytes()).hexdigest(),
                        "range_reads":[{"start":4464,"end":69999,"length":65536,"sha256":"0"*64,
                                        "source":"network"}]}

    def run_check(self):
        self.path.with_suffix(".receipt.json").write_text(json.dumps(self.receipt))
        return check(self.manifest,[self.path])

    def test_valid_receipt_and_scope(self):
        r=self.run_check()
        self.assertEqual(len(r["missing_shards"]),38)

    def test_wrong_length_fails(self):
        self.receipt["range_reads"][0]["length"]-=1
        with self.assertRaises(AssertionError):
            self.run_check()

    def test_wrong_projection_hash_fails(self):
        self.receipt["projected_sha256"]="0"*64
        with self.assertRaises(AssertionError):
            self.run_check()

    def test_wrong_shard_identity_fails(self):
        self.receipt["shard"]="data/train-00001-of-00039.parquet"
        with self.assertRaises(AssertionError):
            self.run_check()


if __name__=="__main__":
    unittest.main()
