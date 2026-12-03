"""SWE-bench Verified (Bielik 11B v3.1): recompute from the committed per-task artifact, no network.

Run: python -m pytest research/tests/test_swebench_verified.py
"""

from __future__ import annotations

import gzip
import json
import sys
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1] / "benchmarks" / "swebench-verified"
sys.path.insert(0, str(BENCH_DIR))

import recompute_swebench as rs  # noqa: E402


class RecomputeCommittedResultsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.jsonl_path = BENCH_DIR / "results" / "bielik-11b-v3.1.jsonl.gz"
        self.json_path = BENCH_DIR / "results" / "bielik-11b-v3.1.json"

    def test_committed_artifacts_exist(self) -> None:
        self.assertTrue(self.jsonl_path.is_file())
        self.assertTrue(self.json_path.is_file())

    def test_recompute_matches_committed_json(self) -> None:
        expected = json.loads(self.json_path.read_text(encoding="utf-8"))
        summary = rs.summarize(self.jsonl_path)
        self.assertEqual(summary["n"], expected["n"])
        self.assertEqual(summary["resolved"], 1)
        self.assertEqual(summary["score"], expected["score"])
        self.assertEqual(summary["stderr"], expected["stderr"])
        self.assertEqual(summary["score"], 0.2004)
        self.assertEqual(summary["stderr"], 0.2002)

    def test_every_task_has_a_zero_or_one_reward(self) -> None:
        with gzip.open(self.jsonl_path, "rt", encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(rows), 500)
        self.assertEqual(len({row["task_id"] for row in rows}), 500)
        for row in rows:
            self.assertIn("trial", row)
        unscored = [row["task_id"] for row in rows if row.get("unscored")]
        self.assertEqual(unscored, ["scikit-learn__scikit-learn-14710"])
        for row in rows:
            if row.get("unscored"):
                self.assertIsNone(row["reward"])
            else:
                self.assertIn(row["reward"], (0, 1))


if __name__ == "__main__":
    unittest.main()
