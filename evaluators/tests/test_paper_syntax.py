"""Tests for the explicit archive reconstruction and the uniform default."""
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evallib import corpus, paper_syntax as replay  # noqa: E402
from metrics import syntax  # noqa: E402


class PaperSyntaxTests(unittest.TestCase):
    def test_same_code_only_export_gate_changes(self):
        ref = "export const expected = 1;"
        candidate = "export const other = 1;"
        standard = syntax.evaluate(candidate, ref)
        strict = syntax.evaluate(candidate, ref, rule="v7")
        self.assertEqual(standard["score"], 1)
        self.assertEqual(strict, dict(standard, score=0))
        self.assertEqual(strict["exports_missing"], ["expected"])
        self.assertEqual(syntax.evaluate(ref, ref, rule="v7")["score"], 1)
        for rule in ("v4", "v7"):
            for invalid in ("", "const = ;", "return;"):
                self.assertEqual(syntax.evaluate(invalid, ref, rule=rule)["score"], 0)

    def test_commonjs_context(self):
        self.assertEqual(syntax.evaluate("return;", module_format="cjs")["score"], 1)
        self.assertEqual(syntax.evaluate("return;")["score"], 0)

    def test_assignment_counts_and_entire_jsimplifier_run(self):
        subjects = corpus.load_manifest(root=corpus.ARTIFACTS / "benchmark/realworld93")
        counts = Counter()
        for system in replay.SYSTEMS:
            for protection in replay.PROTECTIONS:
                for subject in subjects:
                    rule, batch = replay.policy(system, protection, subject.id)
                    counts[rule, batch] += 1
                    if system == "jsimplifier":
                        self.assertEqual(rule, "v7")
        self.assertEqual(counts, {
            ("v7", "jsimplifier-reconstruction"): 186,
            ("v7", "static-first"): 455,
            ("v4", "static-pending"): 224,
            ("v4", "kimi-rescore"): 65,
            ("v4", "agent-or-webcrack"): 1116,
        })

    def test_auto_policy_is_scoped_to_bundled_inputs(self):
        path = Path("results/runs/jsimplifier/jsob-full/predictions.jsonl")
        self.assertEqual(replay.bundled_run(corpus.ARTIFACTS / path),
                         ("jsimplifier", "jsob-full"))
        self.assertIsNone(replay.bundled_run(corpus.ARTIFACTS / "custom" / path))
        self.assertIsNone(replay.bundled_run(None))

    def test_guardrails(self):
        with self.assertRaises(ValueError):
            syntax.evaluate("let ok;", rule="v7")
        with self.assertRaises(ValueError):
            syntax.evaluate("let ok;", "let ok;", rule="unknown")
        with self.assertRaises(ValueError):
            replay.released_run("custom/predictions.jsonl")
        with self.assertRaises(RuntimeError):
            replay.annotate({"node_check": None}, "v4", "test")


if __name__ == "__main__":
    unittest.main()
