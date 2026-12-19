# Results

`paper/ja93.jsonl` is the per-output release for the final manuscript: 93 modules × 11 systems × JSO/full and VM = 2,046 records. `paper/jsdeobsbench93.jsonl` holds the separate 93-program, seven-system RQ1 comparison. Each record contains binary Syntax and complete-workload Execution correctness, CodeBLEU-R, ROUGE-L, and an optional Readability rating. The candidate SHA-256 joins each JADeBench record to its program in `runs/`.

Run `python3 scripts/reproduce_results.py --check` to validate the cohorts, verify all 2,046 candidate hashes, and check the generated [leaderboard](leaderboard.md). Remove `--check` to regenerate it. Readability covers 2,037/2,046 JADeBench cells and 651/651 RQ1 cells; missing ratings are null, never zero.

The `runs/*/*/scores.jsonl`, `manifest.json`, and `codenet100/` files remain historical archives from an earlier evaluator and larger 100-program reference set. Their execution score and CodeBLEU3/standard-CodeBLEU values must not be presented as final-paper measurements.

The public leaderboard follows the final manuscript table, and the per-output scores reproduce every reported RQ2 mean at its published precision. RQ4's 1,674 attempt records and exact token/runtime denominators are in `paper/rq4_attempts.jsonl` and `paper/rq4_cost.json`. See [paper/README.md](paper/README.md) for scoring provenance.

## Run logs

The analysis archive described in §3.4 of the paper lacked the referenced agent transcripts. The redacted logs now included here were recovered from a separate run backup. They preserve excerpts. Even when an excerpt shows a shell call, the rest of that run's command history may be unavailable.

Use the [model lookup table](audits/model-identifiers.md) to open any of the 930 JADeBench agent logs by sample, protection and agent. The [per-run CSV](audits/model-identifiers.csv) includes the recorded `system` route and client-side `model` field.

The [source retrieval audit](audits/retrieval/README.md) covers the five JADeBench agents. It links the 294 matching lines to their logs and explains the three unresolved `npx` previews. Run `python3 scripts/audit_retrieval.py` from the repository root to reproduce the search offline.

Each released run has a `logs/` directory beside `outputs/`, `predictions.jsonl` and `scores.jsonl`. Start with the [Codex JSO/full index](runs/codex/jsob-full/logs/index.jsonl). Match a `prediction_id` to its JSON file or replace `outputs/<stem>.js` (also `.mjs` or `.cjs`) with `logs/<stem>.json`. Each index records the original archive member, its SHA-256 and the SHA-256 of the released log. Sample entries also identify the candidate by SHA-256.

| Runs | Sample logs | Batch logs |
| --- | ---: | ---: |
| 22 JADeBench paper runs and two historical Synchrony runs | 2,232 | 99 |
| 13 CodeNet100 runs, including reruns | 1,269 | 32 |

The 2,232 sample logs cover the 2,046 paper candidates and 186 Synchrony outputs. CodeNet100 includes a larger set of historical runs than the RQ1 comparison. Batch files retain progress, retries and scoring messages. Some batches include additional subjects. Use the sample entries for denominators.

- Agent logs include the prompt, exit status, available token counts and retained stdout/stderr tails, including command fragments where available. Of the 930 JADeBench agent runs, 929 retained only part of at least one stream. All 500 CodeNet100 agent runs have at least one truncated stream. The `metadata` lengths and truncation flags refer to the capture before redaction. These logs cannot establish complete tool use or network activity.
- Static-model logs include the recorded messages, response text, timing, token counts when available and a comparison with the published input. For JADeBench, 715 inputs match in full and nine match the recorded head and tail after driver truncation. **20 JSO/full messages across ten subjects contain different input code** from the corresponding published builds. Search for `"comparison": "different"` in the JSON logs. The captured messages are preserved. Their recorded output programs match the released candidates. All 769 CodeNet100 inputs match.
- Static-tool logs contain the tool status, timing and recorded diagnostics.

We removed configuration, private workspace data and provider request identifiers from the records and redacted sensitive values in diagnostic text. Batch logs use LF line endings and escape control characters. In 15 historical score files, 17 rows had environment snapshots or key fields redacted in `execution.first_divergence`. Those redactions leave scores and verdicts unchanged. Treat logged programs, command text and outputs as untrusted data.

From the repository root, verify the indexes, candidate links, prompt hashes and input comparisons with `python3 scripts/check_run_logs.py`. With the original private ZIP, `python3 scripts/check_run_logs.py --archive /path/to/results.zip` also checks every source member hash and the original capture lengths without extracting files or executing any logged command.
