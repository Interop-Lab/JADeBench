#!/usr/bin/env python3
"""Check the final-paper CodeBLEU-R implementation against a frozen output."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from metrics.codebleu_recovery import evaluate  # noqa: E402
from metrics import similarity, syntax  # noqa: E402


def main():
    if os.environ.get('PYTHONHASHSEED') != '0':
        raise SystemExit('run with PYTHONHASHSEED=0')
    root = Path(__file__).resolve().parents[2]
    index = {row['subject_id']: row for row in map(json.loads,
             (root / 'benchmark/realworld93/sample_ids.jsonl').open(encoding="utf-8"))}
    # Reference values measured with 64-bit CPython 3.10.22, PYTHONHASHSEED=0.
    from evallib.dataflow_order import _hash310
    for text, expected in (("", 0), ("main", -4446563835320219647),
                           ("π", 538260960754821384), ("变量", 5923338666297455694),
                           ("\U0001f602", -7903148885466235680),
                           ("abcdefgh", -1847705707669741165)):
        assert _hash310(text) == expected, text

    # Parent variable order in this input diverges under native SipHash-1-3.
    subject_id = "agent-sh__agentsys::lib/drift-detect/collectors.js"
    reference = (root / "benchmark/realworld93/original" /
                 index[subject_id]["original_file"]).read_text(encoding="utf-8")
    run = root / "results/runs/jsimplifier/jsob-full"
    predictions = (run / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
    prediction = next(row for row in map(json.loads, predictions)
                      if row["subject_id"] == subject_id)
    candidate = (run / prediction["path"]).read_text(encoding="utf-8")
    actual = evaluate(candidate, reference)
    assert actual["dataflow_f1"] == 0.035856, actual
    assert actual["codebleu_r"] == 0.046047, actual

    subject_id = '0xranx__OpenContext::src/core/config.js'
    reference = (root / 'benchmark/realworld93/original' /
                 index[subject_id]['original_file']).read_text(encoding="utf-8")
    run = root / 'results/runs/webcrack/jsob-full'
    prediction = next(row for row in map(json.loads, (run / 'predictions.jsonl').open(encoding="utf-8"))
                      if row['subject_id'] == subject_id)
    candidate = (run / prediction['path']).read_text(encoding="utf-8")
    actual = evaluate(candidate, reference)
    assert actual['codebleu_r'] == 0.738448, actual
    assert actual['weighted_precision'] == 0.708853, actual
    assert actual['dataflow_f1'] == 0.715953, actual
    assert evaluate(reference, reference)['codebleu_r'] == 1.0

    # This candidate parses but fails the broader Syntax axis at Node check.
    # The paper still scores its source resemblance, so it must not be zeroed.
    subject_id = 'eslint__markdown::src/language/markdown-source-code.js'
    reference = (root / 'benchmark/realworld93/original' /
                 index[subject_id]['original_file']).read_text(encoding="utf-8")
    run = root / 'results/runs/l0-kimi/jsob-full'
    prediction = next(row for row in map(json.loads, (run / 'predictions.jsonl').open(encoding="utf-8"))
                      if row['subject_id'] == subject_id)
    candidate = (run / prediction['path']).read_text(encoding="utf-8")
    parsed = syntax.evaluate(candidate, reference)
    assert parsed['parses'] is True and parsed['score'] == 0
    resemblance = similarity.evaluate(candidate, reference, parse_status=parsed['parses'])
    assert resemblance['codebleu_r'] == 0.613152, resemblance
    assert resemblance['rouge_l'] == 0.834932, resemblance
    print('CodeBLEU-R frozen-output parity passed')


if __name__ == '__main__':
    main()
