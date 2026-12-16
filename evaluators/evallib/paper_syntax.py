"""Explicit reconstruction of the mixed Syntax rules in the released study.

Use the uniform scorer for new systems. No target scores enter this module.
The JSimplifier assignment is a reconstruction, not a verified run version.
"""
from functools import lru_cache
from pathlib import Path

from evallib import corpus, nodeenv

AGENTS = ("openhands", "claude-code", "opencode", "kimi-code", "codex")
STATIC = ("l0-gpt-sol", "l0-glm", "l0-deepseek", "l0-kimi")
SYSTEMS = ("webcrack", "jsimplifier") + STATIC + AGENTS
PROTECTIONS = ("jsob-full", "vm-l1")


@lru_cache(maxsize=1)
def cohorts():
    data = corpus.load_config("syntax_batches.json")
    pending = frozenset(data["static_pending_subjects"])
    excluded = frozenset(data["rq1_excluded_subjects"])
    if len(pending) != 28 or len(excluded) != 7:
        raise ValueError("unexpected released Syntax cohort sizes")
    return pending, excluded


def policy(system, protection, subject_id):
    """Return a rule and the reason for it, independently of the candidate."""
    if system not in SYSTEMS or protection not in PROTECTIONS:
        raise ValueError("unknown released system or protection")
    if system == "jsimplifier":
        return "v7", "jsimplifier-reconstruction"
    if system in STATIC:
        if subject_id in cohorts()[0]:
            return "v4", "static-pending"
        if (system, protection) == ("l0-kimi", "jsob-full"):
            return "v4", "kimi-rescore"
        return "v7", "static-first"
    return "v4", "agent-or-webcrack"


def bundled_run(path):
    """Only the exact Table 2 paths select reconstruction automatically."""
    if not path:
        return None
    run = Path(path).resolve()
    system, protection = run.parent.parent.name, run.parent.name
    expected = corpus.ARTIFACTS / "results" / "runs" / system / protection / "predictions.jsonl"
    if run != expected or system not in SYSTEMS or protection not in PROTECTIONS:
        return None
    return system, protection


def released_run(path):
    run = bundled_run(path)
    if run is None:
        raise ValueError("paper mode requires a released Table 2 predictions.jsonl")
    return run


def check_tools():
    nodeenv.node_bin()
    nodeenv.esbuild_bin()


def annotate(verdict, rule, batch):
    if verdict["node_check"] is None:
        raise RuntimeError("paper Syntax requires an actual Node verdict")
    verdict.update(policy="paper", rule=rule, batch=batch)
    return verdict
