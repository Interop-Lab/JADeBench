"""Verify the archived CodeBLEU-R comparison without running the scorer."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def key(row):
    return row["system"], row["protection"], row["subject_id"]


def verify(root, report):
    folder = root / "results/paper"
    table = json.loads((folder / "manuscript_table.json").read_text(encoding="utf-8"),
                       parse_float=Decimal)["protections"]
    with (folder / "ja93.jsonl").open(encoding="utf-8") as stream:
        records = [json.loads(line, parse_float=Decimal) for line in stream if line.strip()]
    paper = {key(r): r for r in records}
    check(len(records) == len(paper) == 2046, "Unexpected paper cohort")

    groups = defaultdict(list)
    gaps = Counter()
    seen = set()
    zeros = 0
    with report.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            k = key(row)
            check(k in paper and k not in seen, f"Unexpected or duplicate record {k}")
            seen.add(k)
            stored = paper[k]
            check(stored["candidate_sha256"] == row["candidate_sha256"], f"Candidate mismatch {k}")
            check(stored["codebleu_scoring_status"] == row["status"], f"Status mismatch {k}")
            published = Decimal(row["published"])
            recomputed = Decimal(row["recomputed"])
            check(published == stored["codebleu_r"], f"Published score mismatch {k}")
            check(0 <= recomputed <= 1, f"Invalid score {k}")
            if row["status"] == "invalid_or_empty":
                check(published == recomputed == 0, f"Nonzero invalid output {k}")
                zeros += 1
            else:
                check(row["status"] in ("scored", "scored_valid_jsx"), f"Unknown status {k}")
            groups[k[:2]].append((published, recomputed))
            if published != recomputed:
                gaps[k[1], abs(published - recomputed)] += 1

    check(seen == paper.keys() and len(groups) == 22, "Incomplete comparison")
    equal = 0
    print("System\tProtection\tN\tPublished\tRecomputed\tMismatched rows")
    for (system, mode), values in sorted(groups.items()):
        n = len(values)
        check(n == 93, f"Unexpected denominator for {system}/{mode}")
        before, after = (sum(seq, Decimal(0)) / n for seq in zip(*values))
        changes = sum(a != b for a, b in values)
        printed = table[mode][system]["codebleu_r"]
        equal += int(round(before, 3) == round(after, 3) == printed)
        print(f"{system}\t{mode}\t{n}\t{before:.3f}\t{after:.3f}\t{changes}")

    print("Eligible", len(seen) - zeros, "archived zeros", zeros, "differences", sum(gaps.values()))
    for (mode, step), n in sorted(gaps.items()):
        print(f"{mode}: {n} absolute differences of {step:f}")
    print("Means agreeing with the paper at three decimals", equal, "of", len(groups))
    check(zeros == 100 and equal == 22 and gaps == {("vm-l1", Decimal("0.000001")): 74},
          "Stored comparison differs from the documented figures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--report", type=Path, help="CSV containing the archived comparison")
    args = parser.parse_args()
    verify(args.root, args.report or args.root / "results/audits/codebleu-comparison.csv")
