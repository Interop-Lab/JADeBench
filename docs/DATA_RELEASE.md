# Data release

## Included in this repository

The complete v0.1 performance benchmark is versioned directly in Git:

- 93 original bundles: `benchmark/realworld93/original/`
- 93 JavaScript Obfuscator builds: `benchmark/realworld93/jsob_corpus_full/`
- 93 VM L1 builds: `benchmark/realworld93/vm_corpus/`
- 22 final-paper runs and 2,046 per-output records: `results/paper/`; 24 historical output directories: `results/runs/`
- subject provenance and 33 upstream license texts:
  `benchmark/realworld93/THIRD_PARTY_NOTICES.md`
- CodeNet100 reference data: 100 originals, 100 JS-OB/full builds, 100 C77-0
  builds, and stdin/stdout tests under `benchmark/codenet100/`
- 13 historical CodeNet100 runs with 1,269 outputs and scores under
  `results/codenet100/`

No download is required to inspect the benchmark, reproduce the leaderboard, or
run static scoring.

## Execution environments

Full execution re-scoring requires project test environments and generated
sandboxes. They are not committed because installed dependency trees are large,
platform-dependent, and unsafe to execute without isolation.

An immutable execution-environment archive has not yet been published. Until a
URL and checksum are added here, users can inspect the released execution
records but cannot reproduce every execution score from a clean clone alone.

A future archive must provide:

1. A stable URL and version or DOI.
2. SHA-256 checksums.
3. The source repository revision.
4. The `realworld93` manifest checksum and evaluator schema version.
5. License notes for bundled project tests and dependencies.

## Broader construction artifacts

`corpus/manifest.jsonl` describes the 93 screened subjects and
`obfuscators/builds/builds.jsonl` describes 805 admitted open-source builds
across configurations for 85 of them. The generated programs referenced by
that broader registry are not all present; the leaderboard inputs are the 186
materialized programs under `benchmark/realworld93`.

The canonical publishable performance denominator is the materialized,
license-attributed 93-subject paired dataset under `benchmark/realworld93`.
The fully materialized CodeNet100 data is a historical reference archive,
not an addition to that denominator or the paper's fixed 93-program RQ1 cohort.

Never publish credentials, raw logs, raw transcripts, temporary checkpoints, package
environments, provider request identifiers, or machine-specific absolute paths
as an artifact. See [run logs](../results/README.md#run-logs) for the fields
released after redaction and how to verify them.
