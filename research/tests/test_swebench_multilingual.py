"""SWE-bench Multilingual (Bielik 11B v3.1): recompute from the committed per-task artifact, no network.

Run: python -m pytest research/tests/test_swebench_multilingual.py
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1] / "benchmarks" / "swebench-multilingual"


def _load_recompute():
    spec = importlib.util.spec_from_file_location(
        "recompute_swebench_multilingual", BENCH_DIR / "recompute_swebench.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rs = _load_recompute()


class RecomputeCommittedResultsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.jsonl_path = BENCH_DIR / "results" / "bielik-11b-v3.1.jsonl.gz"
        self.json_path = BENCH_DIR / "results" / "bielik-11b-v3.1.json"

    def test_committed_artifacts_exist(self) -> None:
        self.assertTrue(self.jsonl_path.is_file())
        self.assertTrue(self.json_path.is_file())

    def test_raw_recompute_of_committed_file(self) -> None:
        # The raw per-task artifact is unchanged: it recomputes to 0/299.
        # That raw summary is history of the invalid run, not a published score
        # (see test_published_result_is_not_run).
        summary = rs.summarize(self.jsonl_path)
        self.assertEqual(summary["n"], 299)
        self.assertEqual(summary["resolved"], 0)
        self.assertEqual(summary["score"], 0.0)
        self.assertEqual(summary["stderr"], 0.0)
        self.assertEqual(summary["wilson95_upper_pct"], 1.2685)

    def test_published_result_is_not_run(self) -> None:
        published = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.assertEqual(published["status"], "not run")
        self.assertIsNone(published["score"])
        self.assertIsNone(published["stderr"])
        self.assertIsNone(published["n"])
        self.assertNotEqual(published["score"], 0.0)
        self.assertIn("agent-setup failure", published["reason"])
        self.assertIn("DIAGNOZA_377.md", published["reason"])

    def test_readme_protocol_json_agree_on_status_and_reason(self) -> None:
        published = json.loads(self.json_path.read_text(encoding="utf-8"))
        readme = (BENCH_DIR / "README.md").read_text(encoding="utf-8")
        protocol = (BENCH_DIR / "PROTOCOL.md").read_text(encoding="utf-8")
        bielik_rows = [
            line for line in readme.splitlines()
            if line.startswith("| Bielik 11B v3.1 (`bielik-11b-v3.1`) |")
        ]
        self.assertEqual(len(bielik_rows), 1)
        row = bielik_rows[0]
        self.assertIn("| not run | null | null |", row)
        self.assertTrue(row.endswith("| not run |"))
        self.assertNotIn("| final |", row)
        self.assertIn("not run", protocol)
        self.assertIn("agent-setup failure", protocol)
        self.assertIn(published["status"], readme)
        self.assertIn(published["status"], protocol)

    def test_missing_reward_is_an_error_not_a_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.jsonl"
            path.write_text(
                json.dumps({"task_id": "t1", "reward": 1}) + "\n"
                + json.dumps({"task_id": "t2"}) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit):
                rs.summarize(path)

    def test_every_task_has_a_zero_or_one_reward(self) -> None:
        with gzip.open(self.jsonl_path, "rt", encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(rows), 300)
        self.assertEqual(len({row["task_id"] for row in rows}), 300)
        for row in rows:
            self.assertIn("trial", row)
            self.assertIn("output", row)
            self.assertLessEqual(len(row["output"]), 4000)
            self.assertIsInstance(row["tool_calls"], list)
        unscored = [row["task_id"] for row in rows if row.get("unscored")]
        self.assertEqual(unscored, ["fastlane__fastlane-19207"])
        for row in rows:
            if row.get("unscored"):
                self.assertIsNone(row["reward"])
                self.assertIn("exception", row)
            else:
                self.assertIn(row["reward"], (0, 1))
        retried = [row for row in rows if row.get("retried")]
        self.assertEqual(len(retried), 1)
        self.assertEqual(retried[0]["task_id"], "fastlane__fastlane-19207")
        self.assertEqual(retried[0]["attempts"], 2)


if __name__ == "__main__":
    unittest.main()
