"""The blind judgment between the tracks: what is asked, and what the answers mean. Pure."""
from __future__ import annotations

import hashlib

from .tracks import parse_json

TRACKS = ("catalog", "open")
SHOWN = ("title", "technique", "summary", "steps", "sketch", "files", "behavior_change", "risk", "leaves")
FIX = ["None: the smells remain", "Some: the worst part is addressed", "Most: a minor part remains", "All: the cause is gone"]
FIT = ["Out of place: foreign to this code", "Heavy: more machinery than this unit warrants", "Fits", "Natural: the obvious shape for this code"]
RISK = ["Unlikely: local and mechanical", "Low: contained and easy to verify", "Moderate: touches callers or shared types", "High: wide or hard to verify"]
RUBRICS = {"fix": ("How much of the cause of the named smells does proposal {n} remove?", FIX),
           "fit": ("How well does proposal {n} fit the size of this unit and the way the code around it is written?", FIT),
           "risk": ("How likely is carrying out proposal {n} to change behavior or break callers?", RISK)}


class JudgeError(Exception):
    pass


def order(case_id: str, live: list[str]) -> list[str]:
    """Which track is shown first. Fixed per case, even across cases, so position cannot favour a track."""
    if len(live) < 2:
        return list(live)
    flip = hashlib.sha256(case_id.encode()).digest()[0] % 2 == 1
    return ["open", "catalog"] if flip else ["catalog", "open"]


def packet(case: dict, proposals: dict, code: str) -> dict:
    """State and questions for the decider. Proposals appear as 1 and 2 with no word about their source."""
    live = [t for t in TRACKS if proposals.get(t) and proposals[t]["action"] == "refactor"]
    shown = order(case["id"], live)
    slots = {f"proposal_{i}": track for i, track in enumerate(shown, 1)}
    state: dict = {
        "language": case["lang"],
        "unit": case["unit"],
        "task_in_progress": case["task"] or "none stated",
        "code": code,
        "smells": [{"smell": s["id"], "meaning": s["cue"], "line": s["line"], "quote": s["quote"]} for s in case["smells"]],
    }
    for slot, track in slots.items():
        state[slot] = {field: proposals[track][field] for field in SHOWN}
    leaving = [proposals[t]["summary"] for t in TRACKS if proposals.get(t) and proposals[t]["action"] == "leave"]
    if leaving:
        state["argument_for_leaving_it"] = leaving
    questions: dict = {}
    if slots:
        two = len(slots) == 2
        criteria = {slot: f"Carrying out proposal {i} leaves this unit easier to read and change than the alternatives"
                    for i, slot in enumerate(slots, 1)}
        criteria["leave"] = "The unit is better left as it is than changed by " + ("either proposal" if two else "the proposal")
        questions["pick"] = {
            "type": "choice",
            "instructions": "Which course of action is best for this code, given the smells and the task in progress?",
            "criteria": criteria,
        }
        if two:
            questions["same"] = {
                "type": "noul",
                "instructions": "Proposal 1 and proposal 2 describe the same change: carrying out either would produce essentially the same code.",
            }
        for i in range(1, len(slots) + 1):
            for key, (text, levels) in RUBRICS.items():
                questions[f"{key}_{i}"] = {"type": "score", "instructions": text.format(n=i), "criteria": levels}
    return {"state": state, "questions": questions, "slots": slots, "order": shown}


def standin_form(questions: dict) -> dict:
    """The flat answer form a model fills in when it stands in for Jev."""
    form = {}
    for name, question in questions.items():
        if question["type"] == "choice":
            form[name] = "one of: " + ", ".join(question["criteria"])
        elif question["type"] == "noul":
            form[name] = "true or false"
        else:
            form[name] = f"an integer 0-{len(question['criteria']) - 1}"
    return form


def normalize_standin(raw, questions: dict) -> tuple[dict | None, list[str]]:
    """Turn a model's flat answers into the wire shape Jev returns. No probabilities are invented."""
    obj, problem = parse_json(raw)
    if obj is None:
        return None, [f"answers: {problem}"]
    answers: dict = {}
    errors: list[str] = []
    for name, question in questions.items():
        value = obj.get(name)
        if question["type"] == "choice":
            if value not in question["criteria"]:
                errors.append(f"{name}: must be one of {', '.join(question['criteria'])}")
                continue
            answers[name] = {"type": "choice", "choice": value, "confidence": None,
                             "probabilities": {label: 1.0 if label == value else 0.0 for label in question["criteria"]}}
        elif question["type"] == "noul":
            if not isinstance(value, bool):
                errors.append(f"{name}: must be true or false")
                continue
            answers[name] = {"type": "noul", "noul": 1.0 if value else 0.0}
        else:
            top = len(question["criteria"]) - 1
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= top:
                errors.append(f"{name}: must be an integer 0-{top}")
                continue
            answers[name] = {"type": "score", "score": float(value), "confidence": None}
    return (None, errors) if errors else (answers, [])


def decide(pkt: dict, answers: dict | None, cfg: dict, decider: str, calibrated: bool) -> dict:
    """Map the answers back to tracks and say how firm the verdict is."""
    slots = pkt["slots"]
    if not slots:
        return {"decider": "none", "calibrated": False, "order": [], "pick": "leave", "p": {"leave": 1.0},
                "confidence": None, "clear": None, "same": None, "merged": False, "scores": {},
                "note": "neither track proposes a change"}
    if not answers or "pick" not in answers:
        raise JudgeError("the decider returned no answer to 'pick'")
    pick_answer = answers["pick"]
    probabilities = pick_answer.get("probabilities") or {}
    p = {track: round(float(probabilities.get(slot, 0.0)), 3) for slot, track in slots.items()}
    p["leave"] = round(float(probabilities.get("leave", 0.0)), 3)
    chosen = pick_answer.get("choice")
    if chosen not in slots and chosen != "leave":
        raise JudgeError(f"the decider chose {chosen!r}, which is not an option")
    pick = slots.get(chosen, "leave")
    same = answers.get("same", {}).get("noul") if len(slots) == 2 else None
    merged = same is not None and same >= cfg["same_threshold"]
    confidence = pick_answer.get("confidence")
    clear = None
    if calibrated and confidence is not None:
        ranked = sorted(p.values(), reverse=True)
        if merged:
            both = p.get("open", 0.0) + p.get("catalog", 0.0)
            ranked = sorted([both, p["leave"]], reverse=True)
        margin = ranked[0] - (ranked[1] if len(ranked) > 1 else 0.0)
        clear = confidence >= cfg["min_confidence"] and margin >= cfg["min_margin"]
    scores: dict = {}
    for i, track in enumerate(slots.values(), 1):
        scores[track] = {key: round(float(answers[f"{key}_{i}"]["score"]), 2)
                         for key in RUBRICS if isinstance(answers.get(f"{key}_{i}"), dict) and "score" in answers[f"{key}_{i}"]}
    return {"decider": decider, "calibrated": calibrated, "order": pkt["order"], "pick": pick, "p": p,
            "confidence": None if confidence is None else round(float(confidence), 3), "clear": clear,
            "same": None if same is None else round(float(same), 3), "merged": merged, "scores": scores}
