"""Stage 2: choose the final 0-2 strategies and 1-2 structures (+ error style).

Jev answers one choice per kind. The winner is the primary pick; a runner-up becomes a
secondary pick only if it carries real probability mass and is compatible with what is
already picked. Low confidence or a conflict escalates to Claude, whose answer is
validated against the same candidate set.
"""
from __future__ import annotations

from .catalog import Catalog

STRATEGY_NONE = "none"
STRUCTURE_OTHER = "other"


def _criterion(cat: Catalog, entry_id: str) -> str:
    e = cat.entries[entry_id]
    return f"{e.name}. Fits when: {e.when}"


def questions(filt: dict, cat: Catalog) -> dict:
    strategies = {s["id"]: _criterion(cat, s["id"]) for s in filt["strategies"]}
    strategies[STRATEGY_NONE] = "No specific code-level strategy is needed; plain code inside the chosen structure is enough."
    structures = {s["id"]: _criterion(cat, s["id"]) for s in filt["structures"]}
    structures[STRUCTURE_OTHER] = "None of these structures fits this task."
    return {
        "strategy": {"type": "choice", "criteria": strategies,
                     "instructions": "Which code-level strategy should the implementation of this task follow?"},
        "structure": {"type": "choice", "criteria": structures,
                      "instructions": "Which structure should organise where the code for this task lives and how it is separated?"},
        "error_style": {"type": "choice", "criteria": dict(cat.error_styles),
                        "instructions": "How should failures in this change be modelled?"},
    }


def pick(answer: dict, sentinel: str, max_n: int, already: list, cat: Catalog, sc: dict) -> tuple[list, float, bool]:
    """Returns (picked ids, confidence, sentinel_won)."""
    choice = answer["choice"]
    conf = float(answer.get("confidence", 0.0))
    probs = answer.get("probabilities", {}) or {}
    if choice == sentinel:
        return [], conf, True
    picked = [choice]
    top = float(probs.get(choice, conf))
    for oid, p in sorted(probs.items(), key=lambda kv: (-kv[1], kv[0])):
        if oid in (choice, sentinel):
            continue
        if len(picked) >= max_n or p < sc["secondary_min_prob"] or p < top * sc["secondary_min_ratio"]:
            break
        if not any(cat.conflicts(oid, x) for x in picked + already):
            picked.append(oid)
    return picked, conf, False


def _forced(ctx: dict, cat: Catalog, kind: str) -> list:
    return [x for x in ctx["overrides"][kind] if cat.kind_of(x) == kind]


def decide(ctx: dict, filt: dict, answers: dict, cfg: dict, cat: Catalog) -> dict:
    sc = cfg["select"]
    forced_s, forced_t = _forced(ctx, cat, "strategy"), _forced(ctx, cat, "structure")

    if forced_s:
        strategies, s_conf = forced_s[: sc["max_strategies"]], 1.0
    else:
        strategies, s_conf, _ = pick(answers["strategy"], STRATEGY_NONE, sc["max_strategies"], [], cat, sc)

    if forced_t:
        structures, t_conf = forced_t[: sc["max_structures"]], 1.0
    else:
        structures, t_conf, other = pick(answers["structure"], STRUCTURE_OTHER, sc["max_structures"], strategies, cat, sc)
        if other:
            t_conf = 0.0

    err = answers["error_style"]
    error_style = (err["choice"] if float(err.get("confidence", 0)) >= sc["min_error_confidence"]
                   else sc["default_error_style"])

    result = {
        "strategies": strategies, "structures": structures, "error_style": error_style, "source": "jev",
        "confidence": {"strategy": round(s_conf, 3), "structure": round(t_conf, 3),
                       "error_style": round(float(err.get("confidence", 0)), 3)},
        "probabilities": {"strategy": answers["strategy"].get("probabilities", {}),
                          "structure": answers["structure"].get("probabilities", {})},
    }
    conflict = cat.any_conflict(strategies + structures)
    reasons = []
    if not structures:
        reasons.append("no structure fits")
    if conflict:
        reasons.append(f"'{conflict[0]}' conflicts with '{conflict[1]}'")
    if min(s_conf, t_conf) < sc["min_confidence"]:
        reasons.append(f"low confidence (strategy {s_conf:.2f}, structure {t_conf:.2f})")
    if reasons:
        return {"status": "escalate", "reason": "; ".join(reasons), **result}
    return {"status": "proceed", **result}


def from_escalation(raw: dict | None, filt: dict, cat: Catalog, cfg: dict, jev_result: dict) -> dict:
    """Validate Claude's answer against the candidate set. Text in the task cannot widen the choices."""
    sc = cfg["select"]
    base = {"jev": {k: jev_result.get(k) for k in ("strategies", "structures", "confidence", "reason")}}
    if not isinstance(raw, dict):
        return {"status": "handback", **base,
                "reason": f"selection was uncertain ({jev_result.get('reason')}) and escalation gave no valid answer"}
    cand_s = {s["id"] for s in filt["strategies"]}
    cand_t = {s["id"] for s in filt["structures"]}
    strategies = [x for x in raw.get("strategies", []) if x in cand_s][: sc["max_strategies"]]
    structures = [x for x in raw.get("structures", []) if x in cand_t][: sc["max_structures"]]
    if not structures:
        return {"status": "handback", **base, "reason": "escalation picked no valid structure"}
    conflict = cat.any_conflict(strategies + structures)
    if conflict:
        return {"status": "handback", **base, "reason": f"escalation picked conflicting '{conflict[0]}' and '{conflict[1]}'"}
    error_style = raw.get("error_style")
    if error_style not in cat.error_styles:
        error_style = jev_result["error_style"]
    return {"status": "proceed", "source": "claude-escalation", "strategies": strategies,
            "structures": structures, "error_style": error_style,
            "rationale": str(raw.get("rationale", ""))[:500], **base}
