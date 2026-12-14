"""SWE-bench Verified (Bielik 11B v3.1): recompute and truncation count, offline, no network.

Run: python -m pytest research/tests/test_swebench_verified.py
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1] / "benchmarks" / "swebench-verified"


def _load(module_name: str, file_name: str):
    spec = importlib.util.spec_from_file_location(module_name, BENCH_DIR / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rs = _load("recompute_swebench_verified", "recompute_swebench.py")
ct = _load("count_truncated_swebench_verified", "count_truncated.py")


class RecomputeCommittedResultsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.jsonl_path = BENCH_DIR / "results" / "bielik-11b-v3.1.jsonl.gz"
        self.json_path = BENCH_DIR / "results" / "bielik-11b-v3.1.json"

    def test_committed_artifacts_exist(self) -> None:
        self.assertTrue(self.jsonl_path.is_file())
        self.assertTrue(self.json_path.is_file())

    def test_raw_recompute_of_committed_file(self) -> None:
        # The raw per-task artifact is unchanged: it recomputes to 1/499.
        # That raw summary is history of the invalid run, not a published score
        # (see test_published_result_is_not_run).
        summary = rs.summarize(self.jsonl_path)
        self.assertEqual(summary["n"], 499)
        self.assertEqual(summary["resolved"], 1)
        self.assertEqual(summary["score"], 0.2004)
        self.assertEqual(summary["stderr"], 0.2002)

    def test_published_result_is_not_run(self) -> None:
        published = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.assertEqual(published["status"], "not run")
        self.assertIsNone(published["score"])
        self.assertIsNone(published["stderr"])
        self.assertIsNone(published["n"])
        self.assertNotEqual(published["score"], 0.2004)
        self.assertIn("agent-setup failure", published["reason"])
        self.assertIn("DIAGNOZA_377.md", published["reason"])

    def test_readme_protocol_json_agree_on_status_and_cause(self) -> None:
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
        self.assertIn(published["status"], readme)
        self.assertIn(published["status"], protocol)
        # One cause, in both files: our agent-integration setup, not established
        # as model behaviour (gate E10; reviewer note of 14 Dec 2026).
        for text in (readme, protocol):
            self.assertIn("attributed to our agent-integration setup", text)
            self.assertIn("not established as model behaviour", text)

    def test_missing_reward_is_an_error_not_a_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for rows in (
                [{"task_id": "t1", "reward": 1}, {"task_id": "t2"}],
                [{"task_id": "t1", "reward": 1}, {"task_id": "t2", "reward": ""}],
                [{"task_id": "t1", "reward": 1}, {"task_id": "t2", "reward": None}],
            ):
                path = Path(tmp) / "rows.jsonl"
                path.write_text(
                    "\n".join(json.dumps(row) for row in rows) + "\n",
                    encoding="utf-8",
                )
                with self.assertRaises(SystemExit):
                    rs.summarize(path)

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


class CountTruncatedTest(unittest.TestCase):
    def _trial(self, job: Path, name: str, opencode_events=None, trajectory=None) -> None:
        agent = job / name / "agent"
        agent.mkdir(parents=True)
        if opencode_events is not None:
            lines = [json.dumps(event) for event in opencode_events]
            (agent / "opencode.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if trajectory is not None:
            (agent / "trajectory.json").write_text(json.dumps(trajectory), encoding="utf-8")

    def test_counts_length_steps_without_double_counting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp) / "job"
            # step_finish events win; the trajectory of the same trial is not counted again.
            self._trial(
                job,
                "a__1",
                opencode_events=[
                    {"type": "text", "part": {}},
                    {"type": "step_finish", "part": {"reason": "tool-calls"}},
                    {"type": "step_finish", "part": {"reason": "length"}},
                ],
                trajectory={"steps": [{"finish_reason": "length"}]},
            )
            # No step_finish events: fall back to the trajectory.
            self._trial(job, "b__1", trajectory={"steps": [{"finish_reason": "length"}, {"finish_reason": "stop"}]})
            self._trial(job, "c__1", opencode_events=[{"type": "step_finish", "part": {"reason": "stop"}}])
            # No events at all.
            self._trial(job, "d__1")

            summary = ct.summarize([job])

        self.assertEqual(summary["trials"], 4)
        self.assertEqual(summary["trials_with_events"], 3)
        self.assertEqual(summary["trials_missing_events"], 1)
        self.assertEqual(summary["total_steps"], 5)
        self.assertEqual(summary["truncated_steps"], 2)
        self.assertEqual(summary["truncated_trials"], 2)
        self.assertEqual(summary["step_finish_reasons"], {"tool-calls": 1, "length": 2, "stop": 2})


if __name__ == "__main__":
    unittest.main()
