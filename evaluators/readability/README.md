# Reference-guided readability judge

[Exact system prompt](config/llm_judge_v2_prompt.txt) · [Original Python driver](llm_judge_v2.py) · [Rating protocol and repeat stability, §S6](../../supplementary.pdf#page=6)

## Inspect a request offline

Run either command from the repository root with Python 3.10 or later. The second prints the JSON request for three short example files. Both use the original `invoke()` function with the HTTP transport replaced by a local fixture. They require no credentials, send no data and generate no study results.

```bash
python3 -B evaluators/readability/check_prompt.py
python3 -B evaluators/readability/check_prompt.py --show-request
```

The check compares the prompt digest and message contents, tests the line numbers, accepts a matching quotation, rejects a fabricated one and verifies the four-score sum. The SHA-256 of the supplied UTF-8 prompt with LF line endings is `5c91f0293ecf3fb45d33e941add811d9582c039aa4f71b268cc0f5d38f378b9d`.

## What the judge receives

The [request builder](llm_judge_v2.py#L389-L399) sends the text file as the system message. The user message is a JSON object containing `candidate.js`, `reference.js` and `obfuscated.js`, each with one-based line numbers. The reference is available to the judge after generation. The request omits the generating system's identity and test results. The driver requests a JSON response at temperature zero.

The prompt asks for four integer ratings from 1 to 10, each supported by an explanation and a source quotation. The four dimensions cover identifier naming, code style, AST structure and recovery of meaningful decisions. The last field, `cyclomatic_complexity`, is a qualitative judgment. See [evidence normalization](llm_judge_v2.py#L117-L163), [validation](llm_judge_v2.py#L73-L99) and [aggregation](llm_judge_v2.py#L101-L109). A single rating totals 4–40. The [empty-output branch](llm_judge_v2.py#L578-L582) assigns the minimum without an API call.

## Which results are in the paper?

The [paper records](../../results/paper/ja93.jsonl) store one readability total per rated output from the DeepSeek-V4-Pro-0813 study. Of 2,046 outputs, 2,037 have ratings. The [paired means](../../results/paper/README.md) use subjects rated under both protections for each system. Missing ratings are excluded. The separate stability check in §S6 used three fresh ratings per output for 50 agent and 20 fixed-pipeline outputs. The driver supports a configurable repeat count. Its default of five describes neither study.

## Scope of the released code

The two original files preserve the historical experiment code and instructions. The batch preparation routines refer to the original research workspace, including `analyze_latest_results`, cohort files and directory names. They require additional inputs outside this release. Model and provider settings came from a separate configuration. Live requests would transmit all three files, including the reference, to the configured service. No provider configuration, credentials or raw judge calls are bundled here.

For the archived measurements use `python3 scripts/reproduce_results.py --check`. The [source manifest](../../results/paper/manifest.json) records the hashes of the original rating archives. The separate [static and execution scorer](../score.py) does not call a judge.
