# Checking individual observations

## Subject selection

The original [GitHub discovery step](../corpus/scripts/01_discover.py) searched [four application domains](../corpus/config/domains.json) and deduplicated repositories by full name. Among 1,126 distinct repositories, 549 were excluded and 577 advanced. These are historical counts. The search index changes over time. The [thresholds](../corpus/config/thresholds.json) and [final module manifest](../benchmark/realworld93/manifest.jsonl) document the selection rules and the 93 retained modules from [33 projects](../README.md#benchmark-projects).

## Source retrieval

Run `python3 scripts/audit_retrieval.py` to check the [npm and GitHub search](../results/audits/retrieval/README.md). The script displays the three incomplete `npx` previews and the failed OpenHands fetch. To inspect any other [matched line](../results/audits/retrieval/reviewed-hits.csv), append `--show` and its CSV row number, counting the header as row 1.

## Model identifiers

Run [the audit](../scripts/audit_paper_evidence.py) from the repository root. To save the source line, sample ID and outcome for each observation, choose a new directory.

```bash
audit_dir=$(mktemp -d) &&
python3 scripts/audit_paper_evidence.py --out "$audit_dir"
```

Use `model-identifiers.csv` to find the row in `results/runs/<agent>/<protection>/scores.jsonl`. The script joins the prediction ID to `predictions.jsonl` and takes the model route before `@` in the recorded `system` field, stripping the provider prefix and any leading `~`. The client-side `model` field can contain a different alias. The script uses [final Execution verdicts](../results/paper/ja93.jsonl) for comparisons.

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
