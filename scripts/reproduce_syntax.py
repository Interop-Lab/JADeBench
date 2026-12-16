#!/usr/bin/env python3
"""Recompute the mixed-rule paper Syntax scores from released candidates.

Labels are read only after scoring. Use score.py's uniform default for new runs.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluators"))
from evallib import corpus, paper_syntax as replay, schema  # noqa: E402
from metrics import syntax  # noqa: E402

CFG = corpus.load_config()["syntax"]
PAPER = ROOT / "results" / "paper"


def inputs():
    ja = ROOT / "benchmark" / "realworld93"
    js = ROOT / "benchmark" / "codenet100"
    pending, excluded = replay.cohorts()
    refs = {s.id: s.bundle for s in corpus.load_manifest(root=ja)}
    programs = {r["subject_id"].split("::")[-1]: js / r["bundle_path"]
                for r in corpus.read_jsonl(js / "manifest.jsonl")}
    if len(refs) != 93 or not pending <= refs.keys():
        raise ValueError("inconsistent JADeBench subjects or batch list")
    if len(programs) != 100 or not excluded <= programs.keys():
        raise ValueError("inconsistent JsDeObsBench program list")
    for system in replay.SYSTEMS:
        for protection in replay.PROTECTIONS:
            run = ROOT / "results" / "runs" / system / protection
            predictions = schema.load_predictions(run / "predictions.jsonl")
            if len(predictions) != 93 or {p.subject_id for p in predictions} != refs.keys():
                raise ValueError(f"incomplete or duplicate predictions in {run}")
            for p in predictions:
                rule, batch = replay.policy(system, protection, p.subject_id)
                yield ("JADeBench", system, protection, p.subject_id, p.path,
                       refs[p.subject_id], rule, batch, "esm")
    for system in ("l0-gpt-sol", "l0-glm") + replay.AGENTS:
        run = ROOT / "results" / "codenet100" / "runs" / system / "jsob-full"
        predictions = schema.load_predictions(run / "predictions.jsonl")
        selected = [(p.subject_id.split("::")[-1], p.path) for p in predictions
                    if p.subject_id.split("::")[-1] not in excluded]
        if len(selected) != 93 or {s for s, _ in selected} != programs.keys() - excluded:
            raise ValueError(f"incomplete or duplicate predictions in {run}")
        for sid, path in selected:
            yield ("JsDeObsBench", system, "rq1", sid, path, programs[sid],
                   "v4", "rq1-commonjs", "cjs")


def score(task):
    dataset, system, protection, sid, path, reference, rule, batch, fmt = task
    raw = path.read_bytes()
    code = raw.decode("utf-8", errors="replace")
    verdict = syntax.evaluate(code, reference.read_text(encoding="utf-8", errors="replace"),
                              CFG, rule=rule, module_format=fmt)
    replay.annotate(verdict, rule, batch)
    return dict(dataset=dataset, system=system, protection=protection, subject_id=sid,
                candidate_sha256=hashlib.sha256(raw).hexdigest(),
                syntax=verdict["score"], policy=verdict["policy"], rule=rule, batch=batch,
                parses=verdict["parses"], node_check=verdict["node_check"],
                exports_missing=verdict["exports_missing"])


def verify(rows):
    """Compare every verdict and candidate hash, then check Table 2 rounding."""
    expected = {}
    for filename, count in (("ja93.jsonl", 2046), ("jsdeobsbench93.jsonl", 651)):
        source = corpus.read_jsonl(PAPER / filename)
        if len(source) != count:
            raise ValueError(f"wrong record count in {filename}")
        for r in source:
            k = r["system"], r.get("protection", "rq1"), r["subject_id"]
            if k in expected:
                raise ValueError(f"duplicate archived key {k}")
            expected[k] = r
    table = json.loads(
        (PAPER / "manuscript_table.json").read_text(encoding="utf-8"))["protections"]
    counts, passes, matches = Counter(), Counter(), Counter()
    errors = []
    for r in rows:
        s, p, sid = r["system"], r["protection"], r["subject_id"]
        old = expected.pop((s, p, sid), None)
        if old is None or old["candidate_sha256"] != r["candidate_sha256"]:
            raise ValueError(f"duplicate, unknown or changed candidate {s}/{p}/{sid}")
        counts[s, p] += 1
        passes[s, p] += r["syntax"]
        if old["syntax"] != r["syntax"]:
            errors.append(f"{s}/{p}/{sid} recomputed={r['syntax']} archive={old['syntax']}")
        else:
            matches[r["dataset"]] += 1
    if expected or len(counts) != 29 or set(counts.values()) != {93}:
        raise ValueError("missing candidates in the recomputation")
    for s, p in counts:
        percent = round(100 * passes[s, p] / counts[s, p], 1)
        print(f"{s:14s} {p:10s} {passes[s, p]:2d}/93  {percent:5.1f}%")
        if p != "rq1" and table[p][s]["syntax_percent"] != percent:
            errors.append(f"Table 2 differs for {s}/{p}")
    print(f"Matched JADeBench {matches['JADeBench']}/2046 and "
          f"JsDeObsBench {matches['JsDeObsBench']}/651")
    for message in errors[:20]:
        print(message, file=sys.stderr)
    return not errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--out", type=Path, help="new JSONL file for computed scores")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.out and args.out.exists():
        parser.error("use a new --out file to keep earlier scores intact")
    replay.check_tools()
    print("Paper reconstruction with mixed Syntax rules. JSimplifier v7 is an assumption.")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(score, inputs(), chunksize=4))
    if args.out:
        with args.out.open("x", encoding="utf-8") as out:
            for row in results:
                print(json.dumps(row), file=out)
    return 0 if verify(results) else 1


if __name__ == "__main__":
    sys.exit(main())
