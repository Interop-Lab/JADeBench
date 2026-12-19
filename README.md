# JADeBench

JADeBench evaluates coding agents on recovering JavaScript from protected real-world application modules. This checkout contains the fixed **93-module, 33-project** cohort used in the final FSE 2027 manuscript, its paired source-level and VM-protected inputs, candidate programs, evaluators, and per-output results.

## Paper experiment

Every module is bundled with first-party dependencies and paired with its developer test workload. The evaluated system receives the protected module and a public execution/debug harness; the original and tests stay in a private oracle view. Each system returns one complete replacement program.

The final paper compares **eleven systems**: webcrack and JSimplifier; four static LLMs (GPT-5.6-sol, GLM-5.2, DeepSeek-V4-Pro-0813, Kimi-K2.5); and five coding agents (OpenHands, Claude Code, OpenCode, Kimi Code, Codex) configured with the GPT-5.6-sol model family. Every system has one output for each of 93 modules under both **JSO/full** source-level obfuscation and **VM** protection, giving 2,046 paper cells. The older Synchrony runs are retained only as historical material.

The primary metric, **Execution correctness**, is binary per module: the candidate must pass the complete nonempty developer workload, with a successful exit and no failed, cancelled, or missing tests. Trace comparisons and partial test counts are diagnostics. **Syntax correctness** in the table uses the archived labels. Section 3.5 also specifies an export check. **CodeBLEU-R** and **ROUGE-L** measure source recovery over all 93 outputs, including failed executions. CodeBLEU-R uses JavaScript-token BLEU, candidate-precision weighted n-grams, and clipped-multiset F1 for AST subtrees and normalized data flow. The reference-guided **Readability** score is exploratory: DeepSeek-V4-Pro-0813 rates four dimensions from 1 to 10, summed to 4–40. It is available for 2,037 of the 2,046 JADeBench cells; missing ratings are excluded and shown with their denominators.

## Results

The paper's execution pass counts under JSO/full and VM, respectively, include webcrack **86/93 and 93/93**, OpenHands **78/93 and 54/93**, and static GPT-5.6-sol **17/93 and 3/93**. Under VM, webcrack's output preserves behavior while leaving the interpreter in place, with mean ROUGE-L **0.055**. See the [complete generated leaderboard](results/leaderboard.md), [per-output records](results/paper/ja93.jsonl), and [result provenance](results/paper/manifest.json).

**Metric provenance:** all 2,046 per-output JADeBench records have numeric CodeBLEU-R and ROUGE-L scores, and their aggregates reproduce the final manuscript table at its published precision. The archive includes parser-valid outputs that received similarity credit despite failing the recorded Syntax check. Invalid or empty programs score zero. Readability means use each system's paired JSO/full–VM rated subjects; original rating coverage is reported separately. See [the scoring provenance](results/paper/README.md).

RQ1 uses a **separate fixed set of 93 JsDeObsBench competitive-programming programs** and seven of the systems above. The comparison is in [results/paper/jsdeobsbench93.md](results/paper/jsdeobsbench93.md); the 100-program CodeNet material in `benchmark/codenet100` is a historical reference archive, not the paper's RQ1 denominator.

RQ4's manuscript resource summaries for the nine model-based systems are in [results/paper/rq4_cost.json](results/paper/rq4_cost.json), with the [per-attempt resource records](results/paper/rq4_attempts.jsonl). Input tokens include prompt and cache tokens. The resource summaries use the recorded token cohorts and runtime observations; their exact denominators are given with the results.

**Syntax reproduction.** After installing the evaluator dependencies, run `python3 scripts/reproduce_syntax.py` to check all 2,046 Table 2 candidates and 651 RQ1 candidates. The [reconstruction](docs/REPRODUCING.md#syntax-and-export-checks) uses mixed rules, including an inferred v7 export check for all JSimplifier outputs. The original processing of 19 JSimplifier labels remains unverified. For new evaluations, the uniform v4 default matches 1,987 of 2,046 Table 2 verdicts.

## Check the evidence

| Topic | Where to look |
|---|---|
| Subject selection | [33 projects](#benchmark-projects) · [93 modules and commits](benchmark/realworld93/manifest.jsonl) · [Search queries](corpus/config/domains.json) · [Discovery script](corpus/scripts/01_discover.py) · [Filter thresholds](corpus/config/thresholds.json) |
| Readability | [Exact system prompt](evaluators/readability/config/llm_judge_v2_prompt.txt) · [Original judge and request format](evaluators/readability/llm_judge_v2.py#L389-L399) · [Offline example and rating protocol](evaluators/readability/README.md) |
| Which model identifier did each agent record? | [Browse 930 runs and open their logs](results/audits/model-identifiers.md) · [Filterable CSV](results/audits/model-identifiers.csv) · [How the 154 aliases were counted](docs/EVIDENCE.md#model-identifiers) |
| Test counts | [Per-run files](results/runs/) · [Archived verdicts](results/paper/ja93.jsonl) · [Counting rules and results](docs/EVIDENCE.md#test-counts) |
| Runtime logs | [Coverage and truncation](results/README.md#run-logs) · [Sample index](results/runs/openhands/jsob-full/logs/index.jsonl) · [Log verifier](scripts/check_run_logs.py) |
| Did agents retrieve benchmark source from npm or GitHub? | [Findings and limits](results/audits/retrieval/README.md) · [All 294 matches](results/audits/retrieval/reviewed-hits.csv) · [Offline check](scripts/audit_retrieval.py) |
| CodeBLEU-R | [Stored comparison](results/audits/codebleu-comparison.csv) · [Rounding and denominators](docs/EVIDENCE.md#codebleu-r) · [Direct scoring](#verify) |

The following checks run offline from the repository root with Python 3.10 or later. The [evidence guide](docs/EVIDENCE.md) explains how to inspect individual rows.

```bash
python3 -B evaluators/readability/check_prompt.py
python3 scripts/audit_paper_evidence.py
python3 scripts/check_run_logs.py
python3 scripts/audit_retrieval.py
python3 scripts/check_codebleu_comparison.py
```

## Verify

Python 3.9+ validates the committed records and candidate hashes. These checks use the stored scores.

```bash
python3 scripts/reproduce_results.py --check
python3 scripts/audit_rq4_cost.py
python3 scripts/check_repository.py
python3 scripts/check_release_safety.py
```

Run the evaluator from the repository root with 64-bit CPython and Node.js 22. The default CodeBLEU-R audit was tested on Debian 13 with Python 3.10.22 and 3.13.5. Keep the pinned dependencies and set `PYTHONHASHSEED=0`.

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 --version
python3 -m pip install -r evaluators/requirements.txt
npm ci --prefix corpus/tools
PYTHONHASHSEED=0 python3 scripts/audit_codebleu_r.py
python3 scripts/reproduce_syntax.py --jobs 3
```

The default audit recomputes 70 scores (69 parser-valid outputs with a failing archived Syntax label and one JSX case). It also verifies the 100 zero scores for invalid or empty programs. The optional `--all` check uses strict six-decimal equality and stops at the first difference among 1,946 eligible outputs. A full comparison found 74 VM differences of 0.000001 each. All 22 CodeBLEU-R means agree at the paper's three-decimal precision. See [full-audit details](docs/REPRODUCING.md#strict-per-output-audit).

The Syntax check independently parses all 2,697 candidates before loading the archived labels. The expected summary is `Matched JADeBench 2046/2046 and JsDeObsBench 651/651`. These counts measure agreement with archived scores, including failed candidates.

### Score the released OpenHands predictions

Run this example from the repository root in the same environment. It reads the bundled JSO/full predictions and writes to a new temporary directory.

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

The first run writes 93 static scores. The scorer recognizes the bundled Table 2 prediction paths and uses the paper reconstruction for those runs. New prediction paths use uniform v4. The scorer resumes by prediction ID, so using the same output file twice adds zero rows on the second run. Use a fresh output path for each independent run. To score your own predictions, change `--predictions` to an existing JSONL file. Use `builds-vm.jsonl` for VM predictions.

The example reproduces 92 Syntax passes out of 93 and all 93 archived CodeBLEU-R and ROUGE-L pairs.

The [reproduction guide](docs/REPRODUCING.md) explains the reconstructed Syntax batches, stable data-flow ordering and the separate strict full-audit diagnostic.

Full execution scoring requires the project-specific oracle environments; see [reproduction details](docs/REPRODUCING.md). The released paper records are frozen outputs from the original experiment. Re-running models or an LLM judge can produce different results.

## Repository layout

- `benchmark/realworld93`: the 93 originals, 93 JSO/full builds, 93 VM builds, manifests, and licenses.
- `results/paper`: final-paper per-output metrics and the separate RQ1 cohort.
- `results/runs`: submitted candidates, historical diagnostics and [redacted run logs](results/README.md#run-logs).
- `evaluators` contains the scorer and the [readability judge](evaluators/readability/README.md).
- `baselines`, `sandbox`, `corpus`, `obfuscators`: adapters and construction/evaluation tooling.
- `samples/diverse6`: a six-subject integration fixture, not a performance result.

## Benchmark projects

The 93 `realworld93` modules (`adb-001` through `adb-093`) are drawn from 33 open-source GitHub repositories. Module-level paths, full 40-character commit hashes, and copied license texts are in [`benchmark/realworld93/attributions.jsonl`](benchmark/realworld93/attributions.jsonl) and [`benchmark/realworld93/THIRD_PARTY_NOTICES.md`](benchmark/realworld93/THIRD_PARTY_NOTICES.md).

| # | Project | GitHub | Modules | Sample IDs | Commit | License |
|---:|---|---|---:|---|---|---|
| 1 | `0xranx/OpenContext` | https://github.com/0xranx/OpenContext | 3 | `adb-001`–`adb-003` | `0649e7134346` | MIT |
| 2 | `CrazyTim/spin-wheel` | https://github.com/CrazyTim/spin-wheel | 3 | `adb-004`–`adb-006` | `819c1c10826c` | MIT |
| 3 | `LesterLyu/fast-formula-parser` | https://github.com/LesterLyu/fast-formula-parser | 2 | `adb-007`–`adb-008` | `ed38a50f759c` | MIT |
| 4 | `Midtrans/midtrans-nodejs-client` | https://github.com/Midtrans/midtrans-nodejs-client | 2 | `adb-009`–`adb-010` | `dc13b08d48fc` | MIT |
| 5 | `agent-sh/agentsys` | https://github.com/agent-sh/agentsys | 8 | `adb-011`–`adb-018` | `ea77fa141037` | MIT |
| 6 | `cli-table/cli-table3` | https://github.com/cli-table/cli-table3 | 3 | `adb-019`–`adb-021` | `80353512a331` | MIT |
| 7 | `confuser/graphql-constraint-directive` | https://github.com/confuser/graphql-constraint-directive | 1 | `adb-022` | `9e2c82164d36` | ISC |
| 8 | `depjs/dep` | https://github.com/depjs/dep | 5 | `adb-023`–`adb-027` | `0c9300864e8d` | MIT |
| 9 | `dropbox/dropbox-sdk-js` | https://github.com/dropbox/dropbox-sdk-js | 2 | `adb-028`–`adb-029` | `5597be0cf8fb` | MIT |
| 10 | `errsole/errsole.js` | https://github.com/errsole/errsole.js | 1 | `adb-030` | `f62cac167d07` | MIT |
| 11 | `eslint/markdown` | https://github.com/eslint/markdown | 2 | `adb-031`–`adb-032` | `dd42f9e90058` | MIT |
| 12 | `ferrislucas/promptr` | https://github.com/ferrislucas/promptr | 1 | `adb-033` | `1459f515ff27` | MIT |
| 13 | `gulpjs/liftoff` | https://github.com/gulpjs/liftoff | 1 | `adb-034` | `15da3b376355` | MIT |
| 14 | `iuccio/csvToJson` | https://github.com/iuccio/csvToJson | 3 | `adb-035`–`adb-037` | `7b7ae366aa48` | MIT |
| 15 | `jatinkrmalik/LLMFeeder` | https://github.com/jatinkrmalik/LLMFeeder | 1 | `adb-038` | `1993c4066e65` | MIT |
| 16 | `jonschlinkert/gray-matter` | https://github.com/jonschlinkert/gray-matter | 1 | `adb-039` | `310f93493817` | MIT |
| 17 | `klis87/redux-requests` | https://github.com/klis87/redux-requests | 1 | `adb-040` | `36eff89a778f` | MIT |
| 18 | `mapbox/pbf` | https://github.com/mapbox/pbf | 1 | `adb-041` | `4424eec59eff` | BSD-3-Clause |
| 19 | `marp-team/marpit` | https://github.com/marp-team/marpit | 8 | `adb-042`–`adb-049` | `2a51860799c1` | MIT |
| 20 | `metalsmith/metalsmith` | https://github.com/metalsmith/metalsmith | 1 | `adb-050` | `9190ff2b66f4` | MIT |
| 21 | `mtth/avsc` | https://github.com/mtth/avsc | 2 | `adb-051`–`adb-052` | `91d653f72906` | MIT |
| 22 | `octokatherine/readme.so` | https://github.com/octokatherine/readme.so | 7 | `adb-053`–`adb-059` | `90420ff0f33d` | MIT |
| 23 | `pchuri/confluence-cli` | https://github.com/pchuri/confluence-cli | 1 | `adb-060` | `5536e239aeb5` | MIT |
| 24 | `pompelmi/pompelmi` | https://github.com/pompelmi/pompelmi | 3 | `adb-061`–`adb-063` | `849ce1461157` | ISC |
| 25 | `posthtml/posthtml` | https://github.com/posthtml/posthtml | 1 | `adb-064` | `4e160d3c7a5a` | MIT |
| 26 | `protectwise/troika` | https://github.com/protectwise/troika | 3 | `adb-065`–`adb-067` | `a24a35964de2` | MIT |
| 27 | `repplus/rep-chrome` | https://github.com/repplus/rep-chrome | 4 | `adb-068`–`adb-071` | `fc0cea7e51f9` | MIT |
| 28 | `ryanlelek/Raneto` | https://github.com/ryanlelek/Raneto | 6 | `adb-072`–`adb-077` | `a42f280b7e49` | MIT |
| 29 | `seppevs/migrate-mongo` | https://github.com/seppevs/migrate-mongo | 3 | `adb-078`–`adb-080` | `1f5e5f953491` | MIT |
| 30 | `sockjs/sockjs-client` | https://github.com/sockjs/sockjs-client | 3 | `adb-081`–`adb-083` | `94b913d6b9ea` | MIT |
| 31 | `sonnyp/aria2.js` | https://github.com/sonnyp/aria2.js | 2 | `adb-084`–`adb-085` | `99fc140e4290` | ISC |
| 32 | `spite/ccapture.js` | https://github.com/spite/ccapture.js | 1 | `adb-086` | `f4e25a7fca62` | MIT |
| 33 | `websockets/ws` | https://github.com/websockets/ws | 7 | `adb-087`–`adb-093` | `787ebf22ce3d` | MIT |

The MIT license covers repository-authored code and documentation. Upstream programs and derivatives retain their own licenses; see [third-party notices](benchmark/realworld93/THIRD_PARTY_NOTICES.md). The [run logs](results/README.md#run-logs) include prompts and partial tool output. Read them as untrusted text. Citation metadata is in [CITATION.cff](CITATION.cff).
