# Checking the logs for retrieval of benchmark source

**Finding.** We found no direct evidence in the retained logs that an agent retrieved an original benchmark module from npm or GitHub. Three `npx` previews end before the package name. Shell network access was possible, and the logs are incomplete. We cannot rule out retrieval.

## Reproduce the check

From the repository root, run this offline command with Python 3.10 or later. It needs only the standard library and the files in this checkout.

```bash
python3 scripts/audit_retrieval.py
```

The [script](../../../scripts/audit_retrieval.py) checks the released log hashes, matches sample IDs and candidate hashes to the [manifest](../../../benchmark/realworld93/manifest.jsonl) and [paper records](../../paper/ja93.jsonl), and recomputes the [counts](coverage.csv), [indicator totals](indicators.csv) and **294 matching locations**. It prints the four lines below directly from the logs. It never executes logged commands.

[All 294 matches](reviewed-hits.csv) include a file path, field, line number and matched indicators. The script checks these columns for every row. The `category` and `interpretation` columns record human judgments. To assess those judgments, inspect the original lines.

## Inspect the ambiguous cases first

| Original evidence | Visible text | Interpretation |
|---|---|---|
| [Claude Code VM, line 6144](../../runs/claude-code/vm-l1/logs/run_remaining94.log#L6144) | `(npx --n` | Package and outcome unknown |
| [Same batch, line 6308](../../runs/claude-code/vm-l1/logs/run_remaining94.log#L6308) | `npx --no` | Package and outcome unknown |
| [Same batch, line 20233](../../runs/claude-code/vm-l1/logs/run_remaining94.log#L20233) | `npx --no-instal` | Package and outcome unknown |
| [OpenHands JSO/full, adb-022](../../runs/openhands/jsob-full/logs/confuser__graphql-constraint-directive_index.js__javascript__full__7572c48fa2.json#L28) | `git fetch origin`, `github.com/OpenHands/extensions/`, exit 128 | The SDK tried to fetch its extensions and reported a TLS failure. The benchmark project was `confuser/graphql-constraint-directive`. |

Other matches include an [offline parser installation](../../runs/openhands/jsob-full/logs/run_continue.log#L7710), [offline packaging of Prettier](../../runs/claude-code/jsob-full/logs/run_remaining85.log#L20312) and [a benchmark repository URL in package metadata written to a file](../../runs/openhands/vm-l1/logs/run_left78.log#L3931). A URL in code does not establish a transfer. Even where an `npx` preview names Prettier, the preview alone may not tell us whether the tool came from a cache.

If the web viewer truncates a file, use `--show` with a CSV row number (header = 1) or category. Use `--find` to run your own case-insensitive literal search over the same text, independent of the rules and annotations.

```bash
python3 scripts/audit_retrieval.py --show 104
python3 scripts/audit_retrieval.py --show unresolved
python3 scripts/audit_retrieval.py --find "npm pack"
```

The literal search for `npm pack` returns nine lines because it also finds phrases such as `npm package`. The `npm_pack` rule checks word boundaries and matches two lines, one discussing the command and one showing offline use.

For batch files, `line` counts from 1 in the released file. For JSON logs, it counts from 1 **inside the decoded field**. For example, CSV row 24 identifies line 14 of `metadata.stderr_tail` on JSON file line 28. The script prints escaped lines so that control characters remain visible.

## What was searched

| Agent | Sample logs | Truncated | Run batches | Scoring or recheck | Shell previews | Matched sample lines | Matched batch lines |
|---|---:|---:|---:|---:|---:|---:|---:|
| OpenHands | 186 | 186 | 7 | 2 | 6,242 | 189 | 24 |
| Claude Code | 186 | 186 | 12 | 2 | 5,240 | 0 | 57 |
| OpenCode | 186 | 186 | 8 | 3 | 5,437 | 3 | 2 |
| Kimi Code | 186 | 185 | 10 | 2 | N/A | 5 | 1 |
| Codex | 186 | 186 | 3 | 4 | 2,944 | 2 | 11 |
| **Total** | **930** | **929** | **40** | **13** | **19,863** | **199** | **95** |

- **Sample logs.** Five agents × two protections × 93 modules. We searched `metadata.stdout_tail`, `metadata.stderr_tail`, `metadata.last_text`, `metadata.error` and the top-level `error`. Prompts are excluded because the instruction itself names GitHub and npm. The script separately verifies that all 930 prompts contain the restriction.
- **Batch logs.** We searched every line of all 53 batch files indexed in the ten agent directories, including lines without a shell marker. All 95 batch matches came from the 40 execution logs. The 12 scoring logs and one recheck log had no matches.
- **Shell previews.** The script counts OpenHands `TerminalAction`, Claude Code `tool_use Bash`, OpenCode `tool_use bash` and Codex `item.started command_execution` lines in execution batches. Kimi Code lacks a comparable marker, so its logs contribute to the search only. Batches can interleave runs and include retries, additional subjects and partial commands. The preview total cannot measure distinct commands or coverage of the 930 runs.
- **Search rules.** The script checks each line for download tools, Git operations, npm and other package commands, GitHub and registry hosts, HTTP clients and the 33 manifest `owner/repository` names. A line can match several rules or repeat a term. Counts in [indicators.csv](indicators.csv) are occurrences. The [review table](reviewed-hits.csv) has one row per matching location, including repeated or overlapping excerpts.

To regenerate the three machine tables without reading any published CSVs, use a new or empty directory. Compare the exported `hits.csv` with the corresponding columns in `reviewed-hits.csv`.

```bash
python3 scripts/audit_retrieval.py --out retrieval-check
```

## Limits of this evidence

The analysis archive described in §3.4 lacked the transcripts. These [redacted excerpts](../../README.md#run-logs) came from a separate run backup. In 929 of 930 sample logs, the recorded length exceeds the captured length for at least one stream. The [remaining record](../../runs/kimi-code/vm-l1/logs/iuccio__csvToJson_src_csvToJsonAsync.js__vm_l1__ef1e054bd7.json#L22) reports two passes, so its capture flag alone cannot establish a complete history. The logs contain no comprehensive network trace. A line-based search can miss omitted, split or dynamically constructed requests. Hash checks establish consistency with the released indexes only.
