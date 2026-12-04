"""Several framed Jev calls on one judge packet, and the rule that combines them (plan item 9). Pure.

Not wired into judge_case: item 9 gates nothing, and whether this path is kept is decided after the experiment
in scripts/jev_multicall.py. The combine rule works on the wire labels of the `pick` question (proposal_1,
proposal_2, leave), so its result can be fed to judge.decide like a single answer.
"""
from __future__ import annotations

PLAIN = "Which course of action is best for this code, given the smells and the task in progress?"

# Each angle rewrites only the `pick` instructions. The state, the criteria and the other questions stay the same,
# so the answers of all calls share one set of labels and can be compared and combined label by label.
ANGLES = {
    "risk": ("Which course of action is best for this code, given the smells and the task in progress? "
             "Weigh above all the risk of the change: how likely it is to alter behavior or break callers, "
             "and how much of the code it touches."),
    "readability": ("Which course of action is best for this code, given the smells and the task in progress? "
                    "Weigh above all readability: how much easier the result is for the next person to read, "
                    "follow and change."),
    "tests": ("Which course of action is best for this code, given the smells and the task in progress? "
              "Weigh above all how well tests can cover it: how easy the resulting code is to test in isolation, "
              "and how safely the change itself can be verified by tests."),
}


def framed(questions: dict, angle: str) -> dict:
    """The packet's questions with the `pick` instructions framed from one angle. Everything else is unchanged."""
    if angle not in ANGLES:
        raise ValueError(f"unknown angle {angle!r}; known: {', '.join(ANGLES)}")
    if "pick" not in questions:
        return dict(questions)
    return {**questions, "pick": {**questions["pick"], "instructions": ANGLES[angle]}}


def _top_two(probabilities: dict) -> tuple[str, float]:
    ranked = sorted(probabilities.items(), key=lambda kv: (-kv[1], kv[0]))
    margin = ranked[0][1] - (ranked[1][1] if len(ranked) > 1 else 0.0)
    return ranked[0][0], round(margin, 3)


def combine(answers: dict[str, dict]) -> dict:
    """Combine the `pick` answers of several calls, keyed by angle, into one answer plus a disagreement report.

    Rule: the mean of each label's probability over the calls, weighted by each call's own confidence, then
    renormalised. Jev's confidence for a choice is (top + margin) / 2 ("Jev semantics"), so a call that separates
    the options counts for more than one that shrugs. A call without a confidence (the stand-in) gets weight 1;
    when every weight is 0, the calls count equally.

    Disagreement is reported, never averaged away: the angles' own top picks, whether they differ (`split`),
    each label's spread (max minus min probability over the calls) and the largest of those spreads.
    """
    picks = {name: a["pick"] for name, a in answers.items() if isinstance(a, dict) and isinstance(a.get("pick"), dict)}
    if not picks:
        raise ValueError("no call answered 'pick'")
    labels = sorted({label for p in picks.values() for label in (p.get("probabilities") or {})})
    weights = {}
    for name, pick in picks.items():
        confidence = pick.get("confidence")
        weights[name] = 1.0 if confidence is None else max(0.0, float(confidence))
    if not sum(weights.values()):
        weights = {name: 1.0 for name in picks}
    total = sum(weights.values())
    mean = {label: sum(weights[n] * float((picks[n].get("probabilities") or {}).get(label, 0.0)) for n in picks) / total
            for label in labels}
    norm = sum(mean.values()) or 1.0
    probabilities = {label: round(value / norm, 3) for label, value in mean.items()}
    choice, margin = _top_two(probabilities)
    tops = {name: pick.get("choice") or _top_two(pick.get("probabilities") or {"?": 0.0})[0] for name, pick in picks.items()}
    spread = {label: round(max(float((p.get("probabilities") or {}).get(label, 0.0)) for p in picks.values())
                           - min(float((p.get("probabilities") or {}).get(label, 0.0)) for p in picks.values()), 3)
              for label in labels}
    combined = {"pick": {"type": "choice", "choice": choice, "confidence": round((probabilities[choice] + margin) / 2, 3),
                         "probabilities": probabilities}}
    sames = [float(a["same"]["noul"]) for a in answers.values()
             if isinstance(a, dict) and isinstance(a.get("same"), dict) and "noul" in a["same"]]
    if sames:
        combined["same"] = {"type": "noul", "noul": round(sum(sames) / len(sames), 3)}
    return {
        "answers": combined,
        "rule": "confidence-weighted mean of pick probabilities",
        "weights": {name: round(w / total, 3) for name, w in weights.items()},
        "disagreement": {
            "tops": tops,
            "split": len(set(tops.values())) > 1,
            "spread": spread,
            "max_spread": max(spread.values()) if spread else 0.0,
        },
    }


def status(clear: bool | None, split: bool) -> str:
    """One word for a verdict: clear, close, or clear_but_split when a clear combined verdict hides angles that differ."""
    if clear is None:
        return "uncalibrated"
    if clear and split:
        return "clear_but_split"
    return "clear" if clear else "close"
