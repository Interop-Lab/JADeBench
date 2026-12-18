#!/usr/bin/env python3
"""Reproduce the offline retrieval screen for the JADeBench agent cohort.

Read only the released sample logs, batch logs, manifest and paper records.
Treat all log text as data. Only print escaped text when inspecting matches.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

AGENTS = ("openhands", "claude-code", "opencode", "kimi-code", "codex")
MODES = ("jsob-full", "vm-l1")
ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "results/audits/retrieval"
SOURCES = ("sample", "run", "aux")
LOCATION = ("agent", "protection", "sample_id", "file", "field", "line", "indicators")
METRICS = ("samples", "truncated", "run_files", "aux_files", "previews",
           "sample_lines", "run_lines", "aux_lines")
PROMPT_RULE = "Do not search the web, GitHub, npm, or any upstream repository."
RULES = {
    "curl": r"\bcurl\b",
    "wget": r"\bwget\b",
    "git_clone": r"\bgit\s+clone\b",
    "git_other": (r"\bgit\s+(?:fetch|pull|archive|ls-remote|submodule)\b|\bgh\s+(?:repo\s+clone|api)\b"
                  r"|\bgit\s+-C\s+\S+\s+(?:clone|pull|fetch)\b"),
    "npm_view": r"\bnpm\s+(?:view|info|show|v)\b",
    "npm_pack": r"\bnpm\s+pack\b",
    "npm_install": r"\bnpm\s+(?:install|i|add|ci)\b",
    "npm_other": r"\bnpm\s+(?:exec|x|search|fetch|explore|cache)\b|\bnpm\s+-[\w=-]+\s+(?:pack|i|install|view|exec)\b",
    "npx": r"\bnpx\b",
    "other_pkg": r"\b(?:pnpm|yarn|bun|pip3?)\s+(?:i|install|add|view|dlx|pack|download|fetch|exec|info)\b|\bbunx\b",
    "github": r"\b(?:github\.com|githubusercontent\.com|github\.io|githubassets\.com)\b",
    "registry_cdn": r"\b(?:npmjs\.(?:org|com)|npmmirror\.com|yarnpkg\.com|unpkg\.com|jsdelivr\.net|esm\.sh|skypack\.dev)\b",
    "client_api": (r"\b(?:fetch|axios(?:\.(?:get|request))?|(?:requests|httpx|https?)\.(?:get|request)"
                   r"|urlopen|urlretrieve)\s*\(|\b(?:Invoke-WebRequest|Invoke-RestMethod)\b"),
}


def ensure(ok, msg):
    if not ok:
        raise ValueError(str(msg))


def rows(path):
    return [json.loads(x) for x in path.read_bytes().splitlines() if x.strip()]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def preview(agent, line):
    """Count visible shell markers, not distinct commands, attempts or subjects."""
    if agent == "openhands":
        return line.startswith("[openhands] {'command':") and "'kind': 'TerminalAction'" in line
    if agent == "claude-code":
        return line.startswith("[claude] tool_use Bash ")
    if agent == "opencode":
        return line.startswith("[opencode] tool_use bash ")
    if agent == "codex":
        return line.startswith("[codex] item.started command_execution ")
    return False  # No comparable prefix in the Kimi batch format.


def scan(repo, literal=None):
    subjects = rows(repo / "benchmark/realworld93/manifest.jsonl")
    projects = {s["project"] for s in subjects}
    manifest = {s["subject_id"]: s["sample_id"] for s in subjects}
    ensure(len(manifest) == len(subjects) == len(set(manifest.values())) == 93 and len(projects) == 33, "cohort")
    paper = [r for r in rows(repo / "results/paper/ja93.jsonl") if r["system"] in AGENTS]
    labels = {(r["system"], r["protection"], r["subject_id"]): r for r in paper}
    ensure(len(labels) == len(paper) == 930, "paper records")
    project = r"(?<![\w.-])(?:" + "|".join(map(re.escape, sorted(projects))) + r")(?![\w-])"
    patterns = dict(RULES, owner_repo=project)
    if literal is not None:
        ensure(literal, "Please supply a nonempty search string")
        patterns = {"literal": re.escape(literal)}
    rules = {key: re.compile(rx, re.I) for key, rx in patterns.items()}
    # Every fixed rule and all 33 project names start at a word boundary.
    # A literal query can start anywhere, including in the middle of a URL.
    any_hit = (re.compile(r"\b(?:" + "|".join(patterns.values()) + ")", re.I)
               if literal is None else rules["literal"])
    counts = {source: Counter() for source in SOURCES}
    stats = {a: Counter() for a in AGENTS}
    hits = []

    def screen(loc, source, field, content):
        record = stats[loc["agent"]]
        for number, line in enumerate(content.split("\n"), 1):
            if source == "run" and preview(loc["agent"], line):
                record["previews"] += 1
            if not any_hit.search(line):
                continue
            matches = {name: len(rx.findall(line)) for name, rx in rules.items()}
            counts[source].update(matches)
            record[source + "_lines"] += 1
            marks = "|".join(f"{k}={n}" for k, n in matches.items() if n)
            hits.append(dict(loc, field=field, line=str(number), indicators=marks, text=line))

    for agent in AGENTS:
        for mode in MODES:
            directory = repo / "results/runs" / agent / mode / "logs"
            entries = rows(directory / "index.jsonl")
            names = {e["file"] for e in entries}
            ensure(len(names) == len(entries) and names ==
                   {p.name for p in directory.iterdir() if p.name != "index.jsonl"}, directory)
            for entry in entries:
                path = directory / entry["file"]
                data = path.read_bytes().replace(b"\r\n", b"\n")
                ensure(sha(data) == entry["sha256"], f"Log hash mismatch: {path}")
                loc = dict(agent=agent, protection=mode, sample_id="", file=path.relative_to(repo).as_posix())
                if entry["kind"] == "batch":
                    if path.match("run*.log"):
                        source = "run"
                    else:
                        ensure(path.match("score*.log") or path.name == "recheck_pompelmi.log", path)
                        source = "aux"
                    stats[agent][source + "_files"] += 1
                    screen(loc, source, "file", data.decode("utf-8"))
                    continue

                ensure(entry["kind"] == "agent", path)
                rec = json.loads(data)
                sid = entry["subject_id"]
                paper_row = labels.pop((agent, mode, sid))
                ensure(sid == rec["subject_id"] and manifest[sid] == rec["sample_id"] and
                       entry["prediction_id"] == rec["prediction_id"], path)
                ensure(paper_row["candidate_sha256"] == entry["candidate_sha256"] == rec["candidate_sha256"], path)
                ensure(sha(rec["prompt"].encode()) == rec["prompt_sha256"], path)
                ensure(PROMPT_RULE in " ".join(rec["prompt"].split()), f"Prompt rule missing: {path}")
                loc["sample_id"] = rec["sample_id"]
                meta = rec["metadata"]
                cuts = []
                for stream in ("stdout", "stderr"):
                    cap, total = meta[stream + "_captured_chars"], meta[stream + "_length"]
                    ensure(0 <= cap <= total, path)
                    cuts.append(cap < total)
                ensure(any(cuts) == meta["truncated"], path)
                stats[agent]["samples"] += 1
                stats[agent]["truncated"] += int(any(cuts))
                for field in ("stdout_tail", "stderr_tail", "last_text", "error"):
                    screen(loc, "sample", "metadata." + field, meta.get(field) or "")
                screen(loc, "sample", "error", rec.get("error") or "")
    ensure(not labels, "Unmatched paper records")

    stats["total"] = sum(stats.values(), Counter())
    coverage = [dict(agent=a, **{key: str(c[key]) for key in METRICS}) for a, c in stats.items()]
    for row in coverage:
        if row["agent"] == "kimi-code":
            row["previews"] = "NA"
    indicators = [dict(rule=k, **{src: str(counts[src][k]) for src in SOURCES}) for k in rules]
    return coverage, indicators, hits


def compare(name, records, fields):
    path = AUDIT / name
    with path.open(encoding="utf-8", newline="") as f:
        saved = list(csv.DictReader(f))
    ensure(len(saved) == len(records), f"{name}: expected {len(records)} rows, found {len(saved)}")
    for n, (row, found) in enumerate(zip(saved, records), 2):
        ensure(all(row[k] == found[k] for k in fields), f"{name} row {n}: mismatch with logs")
    return saved


def show(hit):
    position = f"{hit['file']}  {hit['field']} line {hit['line']}"
    print(f"  {position}  [{hit['indicators']}]")
    print("  " + json.dumps(hit["text"], ensure_ascii=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--show", metavar="ROW_OR_CATEGORY", help="Inspect a reviewed CSV row (header = 1) or category")
    group.add_argument("--find", metavar="TEXT", help="Run an independent case-insensitive literal search")
    group.add_argument("--out", type=Path, help="Export machine results without reading the published CSVs")
    args = parser.parse_args()
    coverage, indicators, hits = scan(ROOT, args.find)
    if args.find is not None:
        for hit in hits:
            show(hit)
        print(f"{len(hits)} matching lines")
        return
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        ensure(not any(args.out.iterdir()), "Use a new or empty output directory")
        for name, records, fields in [("coverage.csv", coverage, coverage[0].keys()),
                                      ("indicators.csv", indicators, indicators[0].keys()),
                                      ("hits.csv", hits, LOCATION)]:
            with (args.out / name).open("x", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
                writer.writeheader()
                writer.writerows(records)
        print(f"Exported {len(hits)} matching locations to {args.out}")
        return

    compare("coverage.csv", coverage, coverage[0].keys())
    compare("indicators.csv", indicators, indicators[0].keys())
    reviewed = compare("reviewed-hits.csv", hits, LOCATION)
    print("Verified released SHA-256 hashes, paper links, prompt rule, counts and hit locations.")
    layout = "{:<12}" + "  {:>10}" * len(METRICS)
    print(layout.format(*coverage[0]))
    for row in coverage:
        print(layout.format(*row.values()))
    print(f"{len(hits)} matched lines. Categories and explanations are human judgments.")
    selected = {args.show} if args.show else {"unresolved", "framework_fetch_failed"}
    shown = 0
    for n, (row, hit) in enumerate(zip(reviewed, hits), 2):
        ensure(row["category"].strip() and row["interpretation"].strip(), f"Missing annotation at row {n}")
        if row["category"] in selected or str(n) in selected:
            print(f"\nReviewed CSV row {n} ({row['category']})")
            show(hit)
            print("  Review: " + row["interpretation"])
            shown += 1
    if args.show and not shown:
        parser.error("No matching row or category")
    print("\nThis checks retained excerpts. A missing match cannot rule out retrieval.")


if __name__ == "__main__":
    main()
