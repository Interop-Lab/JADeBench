"""Check model routes and historical test diagnostics against the paper cohort.

Read the public records and candidate files offline. Use --out to export
line numbers, identifiers, counts and verdicts without the raw log text.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean


AGENTS = ("openhands", "claude-code", "opencode", "kimi-code", "codex")
JSO, VM = "jsob-full", "vm-l1"
NAMED, ALIAS = "gpt-5.6-sol", "gpt-sol-latest"


def rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def counts(execution, verdict):
    ref = execution.get("tests_reference") or {}
    candidate = execution.get("tests_candidate") or {}
    n = ref.get("passed")
    passed, failed = candidate.get("passed"), candidate.get("failed")
    if (execution.get("reference_suite_green") is not True or not n
            or execution.get("exit_code_reference") != 0 or ref.get("failed") != 0):
        status = "reference_not_confirmed"
    elif passed is None or failed is None:
        status = "no_candidate_counts"
    elif passed + failed != n:
        status = "totals_differ"
    elif bool(verdict) != (failed == 0 and execution.get("exit_code_candidate") == 0):
        status = "verdict_conflict"
    else:
        status = "comparable_counts"
    # Equal totals alone cannot establish matching test IDs.
    return dict(reference_passes=n, candidate_passes=passed, candidate_failures=failed,
                count_status=status,
                fraction=round(passed / n, 8) if status == "comparable_counts" else None)


def joined_records(root, subjects, labels, agent, mode):
    folder = root / "results" / "runs" / agent / mode
    scores = rows(folder / "scores.jsonl")
    predictions = rows(folder / "predictions.jsonl")
    by_subject = {x["subject_id"]: x for x in predictions}
    check(len(scores) == len(predictions) == len(subjects)
          and {x["subject_id"] for x in scores} == by_subject.keys() == subjects.keys(),
          f"Unexpected subjects in {folder}")
    for line, score in enumerate(scores, 1):
        sid = score["subject_id"]
        pred = by_subject[sid]
        check(score["sample_id"] == subjects[sid] and all(
            pred[k] == score[k] for k in ("prediction_id", "system", "build_id", "sample_id")
        ), f"Prediction mismatch in {folder}/scores.jsonl line {line}")
        paper = labels[agent, mode, sid]
        candidate = folder / pred["path"]
        check(hashlib.sha256(candidate.read_bytes()).hexdigest() == paper["candidate_sha256"],
              f"Candidate mismatch for {agent}/{mode}/{sid}")
        meta = dict(agent=agent, protection=mode, sample_id=subjects[sid], subject_id=sid,
                    source_line=line, execution=int(paper["execution"]))
        yield meta, score, paper


def compare_models(models, samples):
    print("Recorded aliases (JSO/full, VM-L1, both)")
    aliases = Counter((x["agent"], x["protection"]) for x in models if x["is_latest"])
    for agent in AGENTS:
        jso, vm = aliases[agent, JSO], aliases[agent, VM]
        print(agent, jso, vm, jso + vm)
    print("Aliases", sum(aliases.values()), "of", len(models))
    print("Recorded model prefixes", dict(Counter(x["system"].split("@")[0] for x in models)))

    table = {(x["agent"], x["sample_id"]): x for x in models if x["protection"] == JSO}
    pairs = []
    for sample in sorted(samples):
        a, b = table["openhands", sample], table["kimi-code", sample]
        pairs.append(dict(sample_id=sample, subject_id=a["subject_id"],
                          openhands_identifier=a["identifier"], kimi_identifier=b["identifier"],
                          both_named=int(a["identifier"] == b["identifier"] == NAMED),
                          openhands_pass=a["execution"], kimi_pass=b["execution"]))
    named = [row for row in pairs if row["both_named"]]
    for title, subset in [("All", pairs), ("Same recorded identifier", named)]:
        check(subset, "No comparable model records")
        first = sum(x["openhands_pass"] for x in subset)
        second = sum(x["kimi_pass"] for x in subset)
        print(f"{title} {len(subset)} modules, OpenHands {first} Kimi Code {second} "
              f"gap {100 * (first - second) / len(subset):.1f} pp")
    print("A model label alone cannot verify the backend snapshot.")
    return pairs


def test_diagnostics(diagnostics):
    print("JSO/full diagnostic counts by availability")
    valid = {}
    for agent in AGENTS:
        records = [x for x in diagnostics if x["agent"] == agent]
        valid[agent] = {x["sample_id"]: x for x in records if x["fraction"] is not None}
        print(agent, dict(Counter(x["count_status"] for x in records)))
    common = sorted(set.intersection(*(set(items) for items in valid.values())))
    check(common, "No common modules with test counts")
    print("Equal-weight mean of module fractions on the common subset only, n =", len(common))
    for agent, records in valid.items():
        fraction = mean(records[i]["candidate_passes"] / records[i]["reference_passes"] for i in common)
        print(agent, f"{fraction:.1%}")

    failed = [x for x in diagnostics if x["agent"] == "openhands" and not x["execution"]]
    known = [x for x in failed if x["fraction"] is not None]
    print("OpenHands failed", len(failed), "comparable", len(known),
          "one miss", sum(x["candidate_failures"] == 1 for x in known),
          "zero passed", sum(x["candidate_passes"] == 0 for x in known),
          "unclassified", len(failed) - len(known))
    return failed


def export(out, files):
    out.mkdir(exist_ok=True, parents=True)
    check(not any((out / name).exists() for name in files), "Use a new output directory.")
    for name, items in files.items():
        with (out / name).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(items)


def main(root, out):
    paper = rows(root / "results/paper/ja93.jsonl")
    labels = {(x["system"], x["protection"], x["subject_id"]): x for x in paper}
    manifest = rows(root / "benchmark/realworld93/manifest.jsonl")
    subjects = {x["subject_id"]: x["sample_id"] for x in manifest}
    check(len(manifest) == len(subjects) == len(set(subjects.values())) == 93
          and len(labels) == len(paper) == 2046, "Unexpected paper cohort")

    models, diagnostics, glm = [], [], []
    for agent in AGENTS:
        for mode in (JSO, VM):
            for meta, score, row in joined_records(root, subjects, labels, agent, mode):
                # The client-side 'model' can contain a different alias.
                route = score["system"].split("@", 1)[0]
                identifier = route.rsplit("/", 1)[-1].lstrip("~")
                check(identifier in (ALIAS, NAMED), f"Unknown model route {route}")
                models.append(dict(**meta, system=score["system"], identifier=identifier,
                                   is_latest=int(identifier == ALIAS)))
                if mode == JSO:
                    diagnostics.append(dict(**meta, **counts(score["execution"], row["execution"])))
    pairs = compare_models(models, subjects.values())
    failures = test_diagnostics(diagnostics)

    for meta, _, row in joined_records(root, subjects, labels, "l0-glm", JSO):
        group = "pass" if row["execution"] else (
            "execution_failed_after_syntax" if row["syntax"] else "syntax_failed"
        )
        glm.append(dict(**meta, submitted_syntax=row["syntax"], group=group, rouge_l=row["rouge_l"]))
    print("GLM-5.2", dict(Counter(x["group"] for x in glm)))
    print("Syntax passes with execution failure and ROUGE-L >= 0.80",
          sum(x["group"] == "execution_failed_after_syntax" and x["rouge_l"] >= 0.8 for x in glm))
    if out:
        export(out, {"model-identifiers.csv": models, "paired-jsob.csv": pairs,
                     "test-counts.csv": diagnostics, "openhands-failures.csv": failures,
                     "glm-jsob.csv": glm})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path, help="Optional directory for new CSV files")
    args = parser.parse_args()
    main(args.root, args.out)
