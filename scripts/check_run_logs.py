#!/usr/bin/env python3
"""Check the published run logs offline. Optionally verify source ZIP members."""
import argparse
from collections import Counter
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
MARKER = "\n/* [L0 input truncated: middle omitted by the driver] */\n"


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, item):
    if not condition:
        raise ValueError(f"Run log check failed for {item}")


def check_input(record, inputs):
    messages = record["messages"]
    data = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()
    check(digest(data) == record["prompt_sha256"], "static prompt")
    comparison = record["input_comparison"]
    path = inputs[record["subject_id"]]
    check(comparison["path"] == path.relative_to(ROOT).as_posix(), path)
    current = path.read_text(encoding="utf-8")
    head = "<obfuscated-javascript>\n"
    end = "\n</obfuscated-javascript>\n\nReturn the single deobfuscated JavaScript program now."
    text = messages[-1]["content"]
    check(text.startswith(head) and text.endswith(end), "static input format")
    shown = text[len(head):-len(end)]
    check(len(shown) == record["visible_source_chars"], path)
    check(digest(shown.encode()) == comparison["visible_source_sha256"], path)
    check(digest(current.encode()) == comparison["released_source_sha256"], path)
    if record["input_truncated"]:
        a, marker, b = shown.partition(MARKER)
        ok = marker and current.startswith(a) and current.endswith(b)
        tag = "matching_head_tail" if ok and len(current) == record["source_chars"] else "different"
    else:
        tag = "identical" if shown == current else "different"
    check(tag == comparison["comparison"], path)
    return tag


def verify_run(directory, run, inputs, archive):
    folder = directory / "logs"
    entries = rows(folder / "index.jsonl")
    names = {e["file"] for e in entries}
    check(len(names) == len(entries), folder)
    check({item.name for item in folder.iterdir()} == names | {"index.jsonl"}, folder)
    predictions = rows(directory / "predictions.jsonl")
    by_id = {p["prediction_id"]: p for p in predictions}
    check(len(predictions) == len(by_id) == run["prediction_count"], directory)
    counts = Counter()
    for entry in entries:
        name = entry["file"]
        path = folder / name
        check(path.is_file() and not path.is_symlink(), path)
        data = path.read_bytes().replace(b"\r\n", b"\n")
        check(digest(data) == entry["sha256"], path)
        if archive is not None:
            source = archive.read(entry["source_member"])
            check(digest(source) == entry["source_sha256"], entry["source_member"])
        kind = entry["kind"]
        counts[kind] += 1
        if kind == "batch":
            check(path.suffix == ".log" and data.strip(), path)
            continue
        pred = by_id.pop(entry["prediction_id"])
        record = json.loads(data)
        check(path.stem == Path(pred["path"]).stem and path.suffix == ".json", path)
        for field in ("prediction_id", "subject_id", "sample_id", "build_id"):
            check(record[field] == pred[field], path)
        check(entry["subject_id"] == pred["subject_id"], path)
        check(record["candidate_path"] == pred["path"], path)
        candidate = (directory / pred["path"]).read_bytes()
        check(digest(candidate) == entry["candidate_sha256"] == record["candidate_sha256"], path)
        if archive is not None:
            original = json.loads(source)
            for key in ("subject_id", "build_id", "prompt", "messages", "status"):
                check(original.get(key) == record.get(key), path)
        if kind == "agent":
            check(digest(record["prompt"].encode()) == record["prompt_sha256"], path)
            meta = record["metadata"]
            cut = False
            for stream in ("stdout", "stderr"):
                captured = meta[stream + "_captured_chars"]
                length = meta[stream + "_length"]
                check(0 <= captured <= length and isinstance(meta[stream + "_tail"], str), path)
                if archive is not None:
                    check(captured == len(original["metadata"][stream + "_tail"]), path)
                    check(length == original["metadata"][stream + "_length"], path)
                cut |= captured < length
            check(meta["truncated"] == cut, path)
            counts["truncated"] += cut
        elif kind == "static_model":
            counts[check_input(record, inputs)] += 1
        else:
            check(kind == "static_tool" and record["ok"] == pred["tool_ok"], path)
    check(not by_id and counts["batch"] > 0, directory)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="optional original results ZIP, read in place")
    args = parser.parse_args()
    results = ROOT / "results"
    with ZipFile(args.archive) if args.archive else nullcontext() as archive:
        for tree, expected in (
            (results, dict(agent=930, static_model=744, static_tool=558, batch=100,
                           identical=715, matching_head_tail=9, different=20, truncated=929)),
            (results / "codenet100", dict(agent=500, static_model=769, batch=32,
                                          identical=769, truncated=500)),
        ):
            manifest = json.loads((tree / "manifest.json").read_bytes())
            totals = Counter()
            for run in manifest["runs"]:
                folder = tree / "runs" / run["run_id"]
                corpus = ROOT / "benchmark" / run["benchmark"]
                mode = run["protection"]
                if run["benchmark"] == "realworld93":
                    mode = {"jsob-full": "jsob", "vm-l1": "vm"}[mode]
                builds = rows(corpus / f"builds-{mode}.jsonl")
                inputs = {b["subject_id"]: corpus / b["path"] for b in builds}
                totals.update(verify_run(folder, run, inputs, archive))
            check(totals == Counter(expected), (tree, totals))
            print(tree.relative_to(ROOT), dict(totals))
    print("Verified 3,501 sample logs and 132 batch logs across 37 runs.")


if __name__ == "__main__":
    main()
