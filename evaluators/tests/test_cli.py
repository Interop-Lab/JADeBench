"""Regression tests for released inputs, resuming, and empty score files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
PREDICTIONS = "results/runs/jsimplifier/jsob-full/predictions.jsonl"


class ScoringCliTests(unittest.TestCase):
    def call(self, output, predictions=PREDICTIONS, *extra):
        return subprocess.run(
            [sys.executable, "evaluators/score.py", "--no-execution", "--no-similarity",
             "--predictions", str(predictions), "--out", str(output), *extra],
            cwd=ROOT, capture_output=True, encoding="utf-8", timeout=120,
            env={**os.environ, "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8"},
        )

    def test_missing_or_empty_input_never_reports_success(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            pred, dest = folder / "predictions.jsonl", folder / "scores.jsonl"
            for step, message in enumerate(("existing file", "no records")):
                if step:
                    pred.write_text("\n", encoding="utf-8")
                result = self.call(dest, pred)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertFalse(dest.exists())

    def test_paper_mode_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "scores.jsonl"
            fresh = self.call(dest)
            self.assertEqual(fresh.returncode, 0, fresh.stderr)
            before = dest.read_bytes()
            rows = [json.loads(line) for line in before.splitlines()]
            self.assertEqual(len(rows), 93)
            self.assertEqual(len({r["prediction_id"] for r in rows}), 93)
            self.assertTrue(all(r["syntax"]["rule"] == "v7" for r in rows))
            self.assertEqual(sum(row["syntax"]["score"] for row in rows), 65)
            uniform = Path(directory) / "v4.jsonl"
            scored = self.call(uniform, PREDICTIONS, "--syntax-policy", "v4", "--limit", "1")
            self.assertEqual(scored.returncode, 0, scored.stderr)
            self.assertEqual(json.loads(uniform.read_bytes())["status"], "ok")
            again = self.call(dest)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertIn("already", again.stdout)
            self.assertNotIn("wrote 0", again.stdout)
            mixed = self.call(dest, PREDICTIONS, "--syntax-policy", "v4")
            self.assertNotEqual(mixed.returncode, 0)
            self.assertIn("different Syntax policy", mixed.stderr)
            self.assertEqual(dest.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
