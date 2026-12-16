# Reproducing JADeBench results

## Verify the final paper archive

```bash
python3 scripts/reproduce_results.py --check
python3 scripts/audit_rq4_cost.py
python3 scripts/check_repository.py
python3 scripts/check_release_safety.py
```

The first command validates 2,046 JADeBench result records (93 modules × 11 systems × two protections), checks every released candidate's SHA-256, validates the separate 651-cell RQ1 comparison, and verifies the generated leaderboards. Remove `--check` to regenerate `results/leaderboard.{json,md}` and the RQ1 table. All released per-output means must round to the final manuscript's Table RQ2 values in `results/paper/manuscript_table.json`.

Run the evaluator from the repository root with 64-bit CPython and Node.js 22. The default CodeBLEU-R audit was tested on Debian 13 with Python 3.10.22 and 3.13.5. Keep the pinned dependencies and set `PYTHONHASHSEED=0`. Follow [the installation steps](INSTALL.md), then run `PYTHONHASHSEED=0 python3 scripts/audit_codebleu_r.py`. The default audit recomputes 70 scores (69 parser-valid outputs with a failing archived Syntax label and one JSX case). It also verifies the 100 zero scores for invalid or empty programs. The optional `--all` check uses strict six-decimal equality and stops at the first difference among 1,946 eligible outputs.

Run `python3 scripts/audit_rq4_cost.py` to recompute all 18 RQ4 rows from 1,674 released attempt records; pass `--check-workspace /path/to/FSE` to verify the original source archive hashes. Agent token means use 76 JSO/full and 74 VM subjects with complete usage across all five agents, while runtime denominators are recorded separately. The final-paper scores are frozen observations. The 24 older `results/runs` directories contain candidate outputs and historical diagnostic `scores.jsonl` records, but their earlier execution and CodeBLEU metrics are not the final paper results. The separate 100-program CodeNet archive can be checked with `python3 scripts/reproduce_codenet_results.py --check`; its leaderboard is not the paper's 93-program RQ1 comparison.

### Data-flow ordering

CodeBLEU 0.7.0 merges parent variables using Python sets. With a fixed seed, CPython 3.10 and 3.13 can still visit the parents in different orders. That changes variable numbering and the resulting data-flow score. The evaluator uses the 64-bit little-endian CPython 3.10 seed-zero ordering for JavaScript symbols during data-flow extraction. This ordering is local to the evaluator. It is shared by CodeBLEU-R and the legacy CodeBLEU diagnostic. The numerical equality test in the audit is unchanged.

## Strict per-output audit

The optional `PYTHONHASHSEED=0 python3 scripts/audit_codebleu_r.py --all` performs direct comparisons to the six-decimal archive. The evaluator computes CodeBLEU-R from unrounded components. In the tested environment, some VM scores differ from the archived values by 0.000001. This check remains strict and will report the first such difference. The default audit and the frozen-record check above answer different questions.

## Syntax and export checks

### Recompute the archived comparison

After installing the evaluator dependencies, run this from the repository root. The command checks Syntax only. It uses a separate Node process for syntax checking and never runs a candidate or the developer workload.

```bash
python3 scripts/reproduce_syntax.py --jobs 3 --out syntax-replay.jsonl
```

The output path is optional and must be new. The command computes verdicts from the candidate and reference files before checking any archived labels. It checks SHA-256 digests, all 2,046 JADeBench verdicts, all 22 Syntax percentages in Table 2, and the separate 651 JsDeObsBench verdicts in RQ1. A mismatch returns a nonzero exit status. Each output records the rule, batch, parser and Node verdicts, missing exports and candidate hash. The separate `scripts/reproduce_results.py --check` command validates frozen tables and hashes without running the evaluator.

### Which rules are being reconstructed?

**This is a retrospective reconstruction using mixed rules.** The assignments were investigated after comparing the archive with both rules. Agreement with the archive cannot establish that a single scoring policy produced the paper or that the original jobs ran these exact software versions. Use the uniform default for new comparisons.

Both rules require a nonempty, parser-accepted candidate. The reconstruction requires a Node verdict and rejects programs that fail it. The v4 rule records missing exports as diagnostics. The v7 rule also rejects a program when the statically resolved export check reports missing names. Section 3.5 describes the export requirement. The current JSX handling is retained.

| Cohort | Outputs | Syntax rule | Basis |
|---|---:|---|---|
| Five agents and webcrack | 1,116 | v4 | Consistent with the archived verdicts |
| Static models, initial batch excluding the Kimi rerun | 455 | v7 | Consistent with the initial scoring logs |
| Static models, later batch | 224 | v4 | Consistent with the additional scoring logs |
| Kimi-K2.5 JSO/full, rescored first batch | 65 | v4 | Consistent with the rescore log |
| JSimplifier, both protections | 186 | v7 | Reconstruction assumption for the entire system |

The same 28 of the 93 released subjects occur in the later batch in all eight static runs. Their IDs in [syntax_batches.json](../evaluators/config/syntax_batches.json) were identified by matching prediction IDs to `score_pending40.log`. Of the 65 remaining subjects per run, the initial Kimi-K2.5 JSO/full group was rescored in `score_full69.log`. The other initial groups correspond to `score.log`. The config stores cohort membership only. RQ1 uses the released 93-program subset of the 100-program archive with CommonJS Node checks and the v4 rule.

For JSimplifier, earlier logs record passes on 19 candidates with missing exports that the paper archive marks as failures (15 JSO/full, 4 VM). The v7 rule matches the archive across both groups. We do not have the final processing record that explains these 19 labels.

### Score one released Table 2 run

The default auto policy selects reconstruction only for the 22 Table 2 predictions files at their original repository paths. An explicit paper policy rejects custom paths. Reconstructed runs print the selected system and protection. To reproduce the JSimplifier example, run these commands from the repository root.

```bash
score_dir=$(mktemp -d) &&
python3 evaluators/score.py --syntax-policy paper \
  --predictions results/runs/jsimplifier/jsob-full/predictions.jsonl \
  --builds benchmark/realworld93/builds-jsob.jsonl \
  --out "$score_dir/scores.jsonl" --no-execution --no-similarity
```

### Uniform scoring for new predictions

New predictions use schema 8 and the uniform v4 rule. To apply the same rule to archived Table 2 runs, pass `--syntax-policy v4`. Uniform v4 agrees with 1,987 of the 2,046 JADeBench archive verdicts, including all 930 agent outputs. Uniform v4 gives 59 additional passes (40 static model and 19 JSimplifier outputs), affecting nine of the 22 groups. Use a fresh output file when changing policies. Both policies leave eligibility for similarity and execution dependent on parser acceptance. The reconstruction changes no archived results.

## Score the released predictions

Use the activated environment above and run this example from the repository root.

```bash
score_dir=$(mktemp -d) &&
ADB_CORPUS="$PWD/benchmark/realworld93" PYTHONHASHSEED=0 \
python3 evaluators/score.py \
  --manifest benchmark/realworld93/manifest.jsonl \
  --builds benchmark/realworld93/builds-jsob.jsonl \
  --predictions results/runs/openhands/jsob-full/predictions.jsonl \
  --out "$score_dir/scores.jsonl" \
  --no-execution
```

The first run writes 93 static scores. The scorer resumes by prediction ID, so using the same output file twice adds zero rows on the second run. Use a fresh output path for each independent run. To evaluate your own predictions, pass the path to a nonempty predictions JSONL file. An absent or empty predictions file produces an error.

Use `builds-vm.jsonl` for VM candidates. Static scoring uses the bundled benchmark and installed evaluator tools. Full execution scoring additionally needs the original project test environments and generated oracle sandboxes. The system view receives the protected module and a public harness; the original and test assertions remain in the oracle view. See `sandbox/README.md` for setup and isolation checks.

## Bundled integration fixture

```bash
ADB_CORPUS="$PWD/samples/diverse6/corpus" PYTHONHASHSEED=0 \
python3 evaluators/score.py \
  --manifest samples/diverse6/corpus/manifest.jsonl \
  --builds samples/diverse6/builds.jsonl \
  --predictions samples/diverse6/predictions/identity.jsonl \
  --out /tmp/jadebench-smoke.jsonl \
  --no-execution
```

The six subjects are a smoke fixture and are not included in paper percentages.
