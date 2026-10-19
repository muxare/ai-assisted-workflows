"""Stage 7: Jev scores how well the produced diff follows each selected entry.

Deterministic checks (build, tests, architecture tests, linters) already ran. This adds a
cheap judgment on the parts no analyzer can see; it decides ready-for-review vs draft.
"""
from __future__ import annotations

from .jev import qkey

LEVELS = [
    "Ignores these rules or mixes in conflicting patterns",
    "Mostly follows them, with some deviations",
    "Follows them cleanly and consistently",
]


def questions(sel: dict, cat) -> dict:
    q = {}
    for i in sel["structures"] + sel["strategies"]:
        q[qkey("conf", i)] = {
            "type": "score", "criteria": LEVELS,
            "instructions": f"How closely does the diff follow the '{cat.entries[i].name}' rules in state.rules['{i}']?",
        }
    q["scope_creep"] = {"type": "noul", "instructions": "Does the diff change code the task does not need "
                                                        "(unrelated refactors, renames, or formatting elsewhere)?"}
    return q


def state(ctx: dict, diff: str, rules_by_id: dict) -> dict:
    return {"task_title": ctx["title"], "rules": rules_by_id, "diff": diff}


def decide(sel: dict, answers: dict | None, cfg: dict, diff_len: int, verify_ok: bool) -> dict:
    cc = cfg["conform"]
    if diff_len == 0:
        return {"status": "empty", "ready": False, "reasons": ["no changes were produced"]}
    if answers is None:
        return {"status": "skipped", "ready": False,
                "reasons": [f"diff ({diff_len} chars) too large for the Jev conformance check"]}
    scores = {i: round(float(answers[qkey("conf", i)]["score"]), 2) for i in sel["structures"] + sel["strategies"]}
    creep = round(float(answers["scope_creep"]["noul"]), 2)
    reasons = []
    if not verify_ok:
        reasons.append("verification failed")
    reasons += [f"{i} conformance {s} < {cc['min_score']}" for i, s in scores.items() if s < cc["min_score"]]
    if creep > cc["max_scope_creep"]:
        reasons.append(f"scope creep {creep}")
    return {"status": "scored", "scores": scores, "scope_creep": creep, "ready": not reasons, "reasons": reasons}
