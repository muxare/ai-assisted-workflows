"""Stage 3: choose which Claude model implements the task, and how many turns it gets.

Jev scores complexity (0..3) and the probability that the task is risky. Code maps that to a
tier from config, bumps risky or multi-pattern tasks up a tier, and hands back
architectural work unless a human approved it with a label.
"""
from __future__ import annotations

COMPLEXITY_LEVELS = [
    "Trivial: a few lines in one place, no new types or files",
    "Contained: one feature or slice, a handful of files",
    "Cross-cutting: several modules, or a new abstraction or integration",
    "Architectural: changes module boundaries, the data model, or many modules at once",
]


def questions() -> dict:
    return {
        "complexity": {"type": "score", "criteria": COMPLEXITY_LEVELS,
                       "instructions": "How large and complex is the code change this task requires?"},
        "risky": {"type": "noul",
                  "instructions": "Does this task touch security, authentication, payments, personal data, "
                                  "data migrations or concurrency, where a subtle mistake is costly?"},
    }


def decide(ctx: dict, sel: dict, answers: dict, cfg: dict) -> dict:
    rc = cfg["route"]
    tiers = rc["tiers"]
    models = [t["model"] for t in tiers]
    complexity = float(answers["complexity"]["score"])
    risk = float(answers["risky"]["noul"])
    flags = ctx["overrides"]["flags"]
    forced = [m for m in ctx["overrides"]["model"] if m in models]
    base = {"complexity": round(complexity, 2), "risk": round(risk, 2)}

    if complexity > rc["handback_above_complexity"] and "ai-allow-large" not in flags and not forced:
        return {"status": "handback", **base,
                "reason": f"complexity {complexity:.2f}/3 is architectural; add label `ai-allow-large` to run it anyway"}

    idx = next((i for i, t in enumerate(tiers) if complexity <= t["max_complexity"]), len(tiers) - 1)
    reasons = [f"complexity {complexity:.2f} -> {models[idx]}"]
    if risk >= rc["risk_bump_threshold"] and idx < len(tiers) - 1:
        idx += 1
        reasons.append(f"risk {risk:.2f} -> bumped to {models[idx]}")
    n_selected = len(sel["strategies"]) + len(sel["structures"])
    floor = models.index(rc["min_model_when_combined"])
    if n_selected >= 3 and idx < floor:
        idx = floor
        reasons.append(f"{n_selected} patterns combined -> at least {models[idx]}")
    if forced:
        idx = models.index(forced[0])
        reasons.append(f"label model:{forced[0]}")

    tier = tiers[idx]
    return {"status": "proceed", **base, "model": tier["model"], "max_turns": tier["max_turns"], "reasons": reasons}
