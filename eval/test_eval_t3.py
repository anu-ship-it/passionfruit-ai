import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from eval.eval_t3 import score_predictions
from src import llm
from src.llm import _cost


class Task3EvaluationTests(unittest.TestCase):
    def test_deadlines_are_scored_and_missing_rows_count_as_errors(self):
        labels = pd.DataFrame([
            {
                "msg_id": "m1", "ask_no": "1", "ask_type": "report_request",
                "in_sow": "in", "commitment_due": "2026-12-20",
                "duplicate_of_task": "", "urgent": False,
            },
            {
                "msg_id": "m2", "ask_no": "1", "ask_type": "status_question",
                "in_sow": "n/a", "commitment_due": None,
                "duplicate_of_task": "", "urgent": False,
            },
        ])
        predictions = pd.DataFrame([{
            "msg_id": "m1", "ask_no": "1", "ask_type": "report_request",
            "in_sow": "in", "due_date": "2026-12-20",
            "duplicate_of_task": "", "urgent": False, "reason": "",
        }])

        result = score_predictions(labels, predictions)

        self.assertEqual(result["aligned"], 1)
        self.assertEqual(result["missing"], 1)
        self.assertEqual(result["metrics"]["due_date"], 0.5)
        self.assertEqual(result["metrics"]["urgent"], 0.5)
        self.assertEqual(int(result["errors"].sum()), 1)

    def test_predictions_outside_the_labelled_sample_are_not_scored_as_gold(self):
        labels = pd.DataFrame([{
            "msg_id": "m1", "ask_no": "1", "ask_type": "report_request",
            "in_sow": "in", "commitment_due": "",
            "duplicate_of_task": "", "urgent": False,
        }])
        predictions = pd.DataFrame([
            {
                "msg_id": "m1", "ask_no": "1", "ask_type": "report_request",
                "in_sow": "in", "due_date": "", "duplicate_of_task": "",
                "urgent": False, "reason": "",
            },
            {
                "msg_id": "unlabelled", "ask_no": "1", "ask_type": "fyi_thanks",
                "in_sow": "n/a", "due_date": "", "duplicate_of_task": "",
                "urgent": False, "reason": "",
            },
        ])

        result = score_predictions(labels, predictions)

        self.assertEqual(result["aligned"], 1)
        self.assertEqual(result["outside_labelled_sample"], 1)
        self.assertEqual(result["metrics"]["due_date"], 1.0)

    def test_duplicate_prediction_keys_are_excluded_and_count_as_missing(self):
        labels = pd.DataFrame([{
            "msg_id": "m1", "ask_no": "1", "ask_type": "report_request",
            "in_sow": "in", "commitment_due": "",
            "duplicate_of_task": "", "urgent": False,
        }])
        row = {
            "msg_id": "m1", "ask_no": "1", "ask_type": "report_request",
            "in_sow": "in", "due_date": "", "duplicate_of_task": "",
            "urgent": False, "reason": "",
        }

        result = score_predictions(labels, pd.DataFrame([row, row]))

        self.assertEqual(result["duplicate_predictions"], 1)
        self.assertEqual(result["aligned"], 0)
        self.assertEqual(result["missing"], 1)
        self.assertEqual(result["metrics"]["ask_type"], 0.0)

    def test_paid_gemini_cost_uses_configured_official_rates(self):
        self.assertAlmostEqual(
            _cost("gemini-3.5-flash-lite", 59_779, 33_632),
            0.1020137,
        )

    def test_unknown_model_cost_is_not_silently_reported_as_zero(self):
        with self.assertRaises(KeyError):
            _cost("unpriced-model", 100, 100)

    def test_usage_log_records_run_id_and_thought_tokens(self):
        usage = SimpleNamespace(
            prompt_tokens=10,
            tool_prompt_tokens=2,
            completion_tokens=3,
            thinking_tokens=4,
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(llm.config, "LOGS", Path(temp_dir)), \
                    patch.object(llm, "RUN_ID", "test-run"):
                llm._log("gemini-3.5-flash-lite", "test", usage)
            rows = [
                json.loads(line)
                for line in (Path(temp_dir) / "llm_usage.jsonl").read_text(
                    encoding="utf-8"
                ).splitlines()
            ]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["run_id"], "test-run")
        self.assertEqual(rows[0]["input_tokens"], 12)
        self.assertEqual(rows[0]["output_tokens"], 7)
        self.assertEqual(rows[0]["thinking_tokens"], 4)


if __name__ == "__main__":
    unittest.main()
