"""Check model routes and historical test diagnostics against the paper cohort.

Check the published model tables offline. Use --out to regenerate them
and export diagnostic counts without reading any published tables.
"""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path
from statistics import mean


DISPLAY = {"openhands": "OpenHands", "claude-code": "Claude Code", "opencode": "OpenCode",
           "kimi-code": "Kimi Code", "codex": "Codex"}
AGENTS = tuple(DISPLAY)
JSO, VM = "jsob-full", "vm-l1"
NAMED, ALIAS = "gpt-5.6-sol", "gpt-sol-latest"


def numbered_rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                yield number, json.loads(line)


def rows(path):
    return [row for _, row in numbered_rows(path)]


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
    scores = list(numbered_rows(folder / "scores.jsonl"))
    predictions = list(numbered_rows(folder / "predictions.jsonl"))
    by_subject = {x["subject_id"]: (line, x) for line, x in predictions}
    check(len(scores) == len(predictions) == len(subjects)
          and {x["subject_id"] for _, x in scores} == by_subject.keys() == subjects.keys(),
          f"Unexpected subjects in {folder}")
    for line, score in scores:
        sid = score["subject_id"]
        pred_line, pred = by_subject[sid]
        check(score["sample_id"] == subjects[sid] and all(
            pred[k] == score[k] for k in ("prediction_id", "system", "build_id", "sample_id")
        ), f"Prediction mismatch in {folder}/scores.jsonl line {line}")
        paper = labels[agent, mode, sid]
        candidate = folder / pred["path"]
        check(hashlib.sha256(candidate.read_bytes()).hexdigest() == paper["candidate_sha256"],
              f"Candidate mismatch for {agent}/{mode}/{sid}")
        meta = dict(agent=agent, protection=mode, sample_id=subjects[sid], subject_id=sid,
                    source_line=line, execution=int(paper["execution"]))
        yield meta, score, paper, pred_line, pred


def model_rows(root, subjects, labels, agent, mode):
    directory = Path("results/runs") / agent / mode / "logs"
    entries = [r for r in rows(root / directory / "index.jsonl") if r["kind"] == "agent"]
    logs = {r["prediction_id"]: r for r in entries}
    check(len(entries) == len(logs) == len(subjects), f"Unexpected log index in {directory}")
    for meta, score, paper, pred_line, pred in joined_records(root, subjects, labels, agent, mode):
        entry = logs.pop(pred["prediction_id"])
        path = directory / entry["file"]
        data = (root / path).read_bytes().replace(b"\r\n", b"\n")
        check(hashlib.sha256(data).hexdigest() == entry["sha256"], f"Log hash mismatch in {path}")
        log = json.loads(data)
        check(log["candidate_sha256"] == entry["candidate_sha256"] == paper["candidate_sha256"]
              and all(log[k] == pred[k] == score[k] for k in
                      ("prediction_id", "subject_id", "sample_id", "system", "model")),
              f"Model or prediction mismatch in {path}")
        # Link directly to both top-level fields in the released JSON.
        lines = [n for n, line in enumerate(data.splitlines(), 1)
                 if line.startswith((b'  "system":', b'  "model":'))]
        check(len(lines) == 2, f"Cannot locate the model fields in {path}")
        # Only the recorded route determines this classification. A client may use its own alias.
        route = pred["system"].split("@", 1)[0]
        identifier = route.rsplit("/", 1)[-1].lstrip("~")
        check(identifier in (ALIAS, NAMED), f"Unknown model route {route}")
        model = dict(sample_id=meta["sample_id"], agent=agent, protection=mode,
                     identifier=identifier, is_latest=int(identifier == ALIAS),
                     system=pred["system"], client_model=pred["model"], subject_id=meta["subject_id"],
                     execution=meta["execution"], source_line=meta["source_line"], prediction_line=pred_line,
                     log_file=path.as_posix(), log_lines=f"L{lines[0]}-L{lines[1]}",
                     prediction_id=pred["prediction_id"])
        yield model, meta, score, paper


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


def model_page(models, manifest):
    lookup = {(r["protection"], r["sample_id"], r["agent"]): r for r in models}
    check(len(lookup) == len(models) == len({r["prediction_id"] for r in models}) == 930,
          "Expected 930 distinct agent runs")
    latest = sum(r["is_latest"] for r in models)
    lines = [
        "# Recorded model identifiers by run", "",
        "[JSO/full](#jso-full) · [VM](#vm) · [Downloadable CSV](model-identifiers.csv) · "
        "[Method and counts](../../docs/EVIDENCE.md#model-identifiers)", "",
        "Search for a sample ID or module name, then click an agent's cell to open that run's log. "
        "Each row covers the same module across five agents.", "",
        f"- **5.6** means `{NAMED}` ({len(models) - latest} runs).",
        f"- **latest** means `{ALIAS}` ({latest} runs). Filter the CSV on `is_latest = 1` to see these runs.", "",
        "The labels come from the recorded `system` route. The CSV keeps the original `system` and "
        "client-side `model` fields separately. These records cannot establish the provider's backend snapshot.", "",
        "Verify both tables from the repository root with `python3 scripts/audit_paper_evidence.py`.", "",
    ]
    for mode, title in [(JSO, "JSO full"), (VM, "VM")]:
        aliases = sum(r["is_latest"] for r in models if r["protection"] == mode)
        lines.extend([f"## {title}", "",
                      f"{aliases} of {len(manifest) * len(AGENTS)} runs recorded `{ALIAS}`.", "",
                      "| Sample | Project and module | " + " | ".join(DISPLAY.values()) + " |",
                      "|" + "---|" * (len(AGENTS) + 2)])
        for item in sorted(manifest, key=lambda x: x["sample_id"]):
            sample = item["sample_id"]
            cells = [sample, f"{item['project']}<br>{item['module']}"]
            for agent in AGENTS:
                row = lookup[mode, sample, agent]
                label = "**latest**" if row["is_latest"] else "5.6"
                link = Path(row["log_file"]).relative_to("results").as_posix()
                cells.append(f"[{label}](../{link}#{row['log_lines']})")
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


def csv_text(items):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(items)
    return stream.getvalue()


def export(out, files):
    out.mkdir(exist_ok=True, parents=True)
    check(not any((out / name).exists() for name in files), "Use a new output directory.")
    for name, content in files.items():
        with (out / name).open("x", encoding="utf-8", newline="") as stream:
            stream.write(content)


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
            for model, meta, score, row in model_rows(root, subjects, labels, agent, mode):
                models.append(model)
                if mode == JSO:
                    diagnostics.append(dict(**meta, **counts(score["execution"], row["execution"])))
    tables = {"model-identifiers.csv": csv_text(models),
              "model-identifiers.md": model_page(models, manifest)}
    if not out:
        for name, content in tables.items():
            path = root / "results/audits" / name
            check(path.read_text(encoding="utf-8") == content,
                  f"Stale model table {path}. Regenerate with --out in a new directory.")
        print(f"Verified {len(models)} model records against scores, predictions and sample logs.")
    pairs = compare_models(models, subjects.values())
    failures = test_diagnostics(diagnostics)

    for meta, _, row, _, _ in joined_records(root, subjects, labels, "l0-glm", JSO):
        group = "pass" if row["execution"] else (
            "execution_failed_after_syntax" if row["syntax"] else "syntax_failed"
        )
        glm.append(dict(**meta, submitted_syntax=row["syntax"], group=group, rouge_l=row["rouge_l"]))
    print("GLM-5.2", dict(Counter(x["group"] for x in glm)))
    print("Syntax passes with execution failure and ROUGE-L >= 0.80",
          sum(x["group"] == "execution_failed_after_syntax" and x["rouge_l"] >= 0.8 for x in glm))
    if out:
        export(out, {**tables, "paired-jsob.csv": csv_text(pairs),
                     "test-counts.csv": csv_text(diagnostics),
                     "openhands-failures.csv": csv_text(failures), "glm-jsob.csv": csv_text(glm)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path, help="Regenerate the model tables and diagnostic CSVs here")
    args = parser.parse_args()
    main(args.root, args.out)
