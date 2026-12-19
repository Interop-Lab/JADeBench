# Checking individual observations

## Subject selection

The original [GitHub discovery step](../corpus/scripts/01_discover.py) searched [four application domains](../corpus/config/domains.json) and deduplicated repositories by full name. Among 1,126 distinct repositories, 549 were excluded and 577 advanced. These are historical counts. The search index changes over time. The [thresholds](../corpus/config/thresholds.json) and [final module manifest](../benchmark/realworld93/manifest.jsonl) document the selection rules and the 93 retained modules from [33 projects](../README.md#benchmark-projects).

## Source retrieval

Run `python3 scripts/audit_retrieval.py` to check the [npm and GitHub search](../results/audits/retrieval/README.md). The script displays the three incomplete `npx` previews and the failed OpenHands fetch. To inspect any other [matched line](../results/audits/retrieval/reviewed-hits.csv), append `--show` and its CSV row number, counting the header as row 1.

## Model identifiers

[Browse the 930 runs](../results/audits/model-identifiers.md) by module and protection. Select a cell to open the original `system` and `model` fields in that sample's released log. For example, in JSO/full, `adb-001` records [`gpt-5.6-sol` for OpenHands](../results/runs/openhands/jsob-full/logs/0xranx__OpenContext_src_core_config.js__javascript__full__377df28cf2.json#L8-L10) and [`gpt-sol-latest` for Claude Code](../results/runs/claude-code/jsob-full/logs/0xranx__OpenContext_src_core_config.js__javascript__full__377df28cf2.json#L8-L10).

The [CSV](../results/audits/model-identifiers.csv) has one row per `sample_id`, `protection` and `agent`. Filter `is_latest = 1` for all 154 alias records. The `identifier` column is derived from the part of `system` before `@`, removing the provider prefix and any leading `~`. The raw `system` value and the client-side `model` value (shown as `client_model`) are preserved separately. For instance, Claude Code records `opus[1m]` in the client field for both routes.

| Recorded prefix before `@` | CSV identifier | Runs |
|---|---|---:|
| `openai/gpt-5.6-sol` | `gpt-5.6-sol` | 589 |
| `gpt-5.6-sol` | `gpt-5.6-sol` | 175 |
| `openai-responses/gpt-5.6-sol` | `gpt-5.6-sol` | 12 |
| `~openai/gpt-sol-latest` | `gpt-sol-latest` | 125 |
| `gpt-sol-latest` | `gpt-sol-latest` | 29 |

The [audit](../scripts/audit_paper_evidence.py) checks the raw fields across scores, predictions and sample logs by `prediction_id`. Under `results/runs/<agent>/<protection>/`, `source_line` is the one-based row of `scores.jsonl` and `prediction_line` is the one-based row of `predictions.jsonl`. The `log_file` path starts at the repository root and `log_lines` locates the two model fields in that file. The `execution` column uses the [final paper verdict](../results/paper/ja93.jsonl).

Run `python3 scripts/audit_paper_evidence.py` from the repository root to verify both tables offline. To regenerate them and the diagnostic CSVs from the source records alone, use a new directory.

```bash
audit_dir=$(mktemp -d) &&
python3 scripts/audit_paper_evidence.py --out "$audit_dir"
```

| Agent | JSO/full latest | VM latest | Total latest / runs |
|---|---:|---:|---:|
| OpenHands | 10 | 10 | 20 / 186 |
| Claude Code | 19 | 10 | 29 / 186 |
| OpenCode | 65 | 10 | 75 / 186 |
| Kimi Code | 10 | 10 | 20 / 186 |
| Codex | 0 | 10 | 10 / 186 |
| Total | 104 | 50 | 154 / 930 |

The 154 runs recorded `gpt-sol-latest`. The other 776 recorded `gpt-5.6-sol`. In `paired-jsob.csv`, select `both_named = 1` for modules on which both OpenHands and Kimi Code recorded `gpt-5.6-sol`.

| JSO/full subset | OpenHands | Kimi Code | Difference |
|---|---:|---:|---:|
| All modules | 78 / 93 | 47 / 93 | 33.3 percentage points |
| Both recorded the named identifier | 72 / 83 | 44 / 83 | 33.7 percentage points |

These identifiers cannot establish the provider's underlying snapshot. The retrospective comparison cannot isolate the causal contribution of the agent scaffold.

## Test counts

Historical [score files](../results/runs/) contain partial test diagnostics from an earlier scoring policy. `test-counts.csv` includes all 465 agent outputs under JSO/full and the reason for each exclusion. We require a successful, nonempty reference run with no failures, a reported candidate count with the same total and a candidate outcome consistent with the final verdict. Equal totals alone cannot establish that individual test IDs match.

| Agent | Modules with comparable counts / 93 |
|---|---:|
| OpenHands | 61 |
| Claude Code | 60 |
| OpenCode | 60 |
| Kimi Code | 57 |
| Codex | 51 |

The common subset contains 45 modules. The script averages the within-module fractions with equal weight on this subset. Selection depends on record availability, so the means do not describe all 93 modules.

`openhands-failures.csv` lists all 15 JSO/full failures and links them by line number to [the historical score file](../results/runs/openhands/jsob-full/scores.jsonl). Six have comparable counts.

| Sample | Passed / total |
|---|---:|
| adb-005 | 10 / 11 |
| adb-038 | 16 / 17 |
| adb-048 | 8 / 11 |
| adb-068 | 27 / 28 |
| adb-080 | 9 / 18 |
| adb-085 | 0 / 13 |

Three missed a single test, two passed some tests and missed several, and one passed none. The other nine remain unclassified. Missing or incompatible counts do not indicate zero passes.

## GLM-5.2 outputs

`glm-jsob.csv` uses the paper labels. Under JSO/full, five outputs passed Execution, 20 failed Syntax, and 68 passed Syntax but failed Execution. For examples of the last group, inspect `execution.first_divergence` in the historical diagnostics for [adb-005](../results/runs/l0-glm/jsob-full/scores.jsonl#L5) and [adb-087](../results/runs/l0-glm/jsob-full/scores.jsonl#L87). These examples do not classify the entire group.

## CodeBLEU-R

[The comparison table](../results/audits/codebleu-comparison.csv) pairs each published score with an archived independent recomputation from the original release. Use the [summary script](../scripts/check_codebleu_comparison.py) to check the system, protection, subject, candidate SHA-256, status and published score against [the paper records](../results/paper/ja93.jsonl). It reads the saved values without re-running the evaluator.

```bash
python3 scripts/check_codebleu_comparison.py
```

Of 1,946 eligible scores, 74 VM scores differ by 0.000001. All 100 invalid or empty candidates contribute zero. Including those zeros gives 93 observations per group. All 22 group means agree with [the manuscript table](../results/paper/manuscript_table.json) at three decimal places.

For fresh scoring, see the [default audit and scoring example](../README.md#verify). The optional [strict audit](REPRODUCING.md#strict-per-output-audit) stops at the first individual mismatch.
