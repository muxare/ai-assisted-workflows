"""The two tracks: catalog candidates and pick, the briefs, and the proposal form. Pure."""
from __future__ import annotations

import json
import re

from .config import Catalog

LIMITS = {"title": 80, "technique": 80, "summary": 400, "risk": 300, "leaves": 300, "sketch": 2000, "step": 240}
MAX_STEPS = 7

PROPOSAL_FORM = """{
  "action": "refactor" or "leave",
  "title": "what you would do, at most 80 characters",
  "technique": "the name this technique goes by, or \\"none\\"",
  "summary": "what changes and why that removes the cause of the smells, at most 400 characters",
  "steps": ["1 to 7 ordered steps, each small enough to verify on its own"],
  "sketch": "the shape of the code afterwards: signatures and the key lines, not the whole implementation",
  "files": ["every file the change touches, relative to the repository root"],
  "behavior_change": false,
  "risk": "what could break and what it costs, at most 300 characters",
  "leaves": "what this does not fix, at most 300 characters"
}"""


# ------------------------------------------------------------------ catalog track: which entry?

def candidates(smells: list[dict], catalog: Catalog, lang: str) -> list[dict]:
    """Catalog entries the grounded smells point to, heaviest first."""
    weight: dict[str, int] = {}
    via: dict[str, list[str]] = {}
    for smell in smells:
        known = catalog.smells.get(smell["id"])
        for entry_id in known.points_to if known else ():
            entry = catalog.entries[entry_id]
            if entry.languages and lang not in entry.languages:
                continue
            weight[entry_id] = weight.get(entry_id, 0) + known.weight
            via.setdefault(entry_id, []).append(smell["id"])
    ranked = sorted(weight, key=lambda entry_id: -weight[entry_id])
    return [{"entry": e, "title": catalog.entries[e].title, "weight": weight[e], "via": via[e]} for e in ranked]


def pick_question(cands: list[dict], catalog: Catalog) -> dict:
    criteria = {c["entry"]: catalog.entries[c["entry"]].summary for c in cands}
    criteria["none"] = "None of these fits: forcing one onto this unit would not make it easier to read and change."
    return {"entry": {
        "type": "choice",
        "instructions": "Which of these ways of structuring code would make this unit easier to read and change?",
        "criteria": criteria,
    }}


def decide_pick(cands: list[dict], answer: dict | None, catalog: Catalog, min_margin: float | None = None) -> dict:
    """The catalog track's entry. Jev's choice when there is one; the heaviest candidate otherwise.

    A thin margin over the runner-up does not reject Jev's entry, since the blind judgment is the real gate;
    it marks the pick `close` and names the runner-up, so the card can say so and the log can count it.
    """
    if not cands:
        return {"entry": None, "picked_by": "none", "reason": "no catalog entry maps to these smells"}
    ids = [c["entry"] for c in cands]
    if answer is None:
        top = ids[0]
        return {"entry": top, "title": catalog.entries[top].title, "picked_by": "rule",
                "reason": "no decider answer; heaviest smell mapping used", "candidates": ids}
    choice = answer.get("choice")
    probabilities = {k: round(float(v), 3) for k, v in answer.get("probabilities", {}).items()}
    if choice not in ids:
        return {"entry": None, "picked_by": "jev", "candidates": ids, "probabilities": probabilities,
                "reason": "Jev chose none of the candidates" if choice == "none" else f"answer {choice!r} is not a candidate"}
    others = sorted(((v, k) for k, v in probabilities.items() if k != choice), reverse=True)
    runner_up = others[0][1] if others else None
    margin = round(probabilities.get(choice, 0.0) - (others[0][0] if others else 0.0), 3)
    return {"entry": choice, "title": catalog.entries[choice].title, "picked_by": "jev", "candidates": ids,
            "p": probabilities.get(choice), "confidence": answer.get("confidence"), "probabilities": probabilities,
            "margin": margin, "runner_up": runner_up, "close": None if min_margin is None else margin < min_margin}


# ------------------------------------------------------------------ briefs

def _facts(case: dict) -> str:
    smells = "\n".join(
        f"- {s['id']}: {s['cue']}\n  line {s['line']}: `{s['quote']}`" + (f"\n  note: {s['note']}" if s["note"] else "")
        for s in case["smells"]
    )
    return (
        f"File: {case['file']} (lines {case['start']}-{case['end']}), unit `{case['unit']}`, language {case['lang']}\n"
        f"Task in progress: {case['task'] or 'none stated'}\n\n"
        f"Smells seen in this unit (each quote was checked against the file):\n{smells}\n"
    )


_TAIL = (
    "\nRead the unit and whatever it calls or is called by before you answer. Do not edit anything.\n"
    'If the right answer is to change nothing, say so with "action": "leave" and put the reason in "summary".\n\n'
    "Return exactly one JSON object and no other text:\n" + PROPOSAL_FORM + "\n"
)


def brief_open(case: dict) -> str:
    return (
        "Write one proposal for what to do about the smells below.\n\n" + _facts(case) +
        "\nYour track: OPEN. You are not limited to any catalog. Use everything you know: named refactorings, "
        "language idioms, domain modelling, deleting code, or leaving it alone. Propose the smallest change that "
        "removes the cause, not the symptom, and name the technique if it has a name.\n" + _TAIL
    )


def brief_catalog(case: dict, card: str, title: str) -> str:
    return (
        "Write one proposal for what to do about the smells below.\n\n" + _facts(case) +
        f"\nYour track: BY THE BOOK. Apply the catalog entry \"{title}\" and nothing else. Follow the card's steps, "
        f"avoid its traps, and aim at its done-when list. Set \"technique\" to \"{title}\". If the card's "
        "\"Fits when\" does not hold for this unit, answer with \"action\": \"leave\" and say which condition fails.\n\n"
        "The card:\n-----\n" + card.strip() + "\n-----\n" + _TAIL
    )


# ------------------------------------------------------------------ proposal form

def parse_json(raw) -> tuple[dict | None, str]:
    """Accept an object, or text holding one JSON object (with or without a code fence)."""
    if isinstance(raw, dict):
        return raw, ""
    if not isinstance(raw, str):
        return None, "expected a JSON object"
    text = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    elif not text.startswith("{"):
        first, last = text.find("{"), text.rfind("}")
        if first < 0 or last < first:
            return None, "no JSON object found"
        text = text[first:last + 1]
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        return None, f"not valid JSON: {error.msg} at character {error.pos}"
    return (value, "") if isinstance(value, dict) else (None, "expected a JSON object")


def _clip(value, limit: int) -> str:
    text = str(value).strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def validate_proposal(raw, track: str) -> tuple[dict | None, list[str]]:
    """Normalise a proposal, or list what is wrong with it."""
    obj, problem = parse_json(raw)
    if obj is None:
        return None, [f"{track} proposal: {problem}"]
    errors: list[str] = []
    action = str(obj.get("action", "refactor")).strip().lower()
    if action not in ("refactor", "leave"):
        errors.append(f'{track} proposal: "action" must be "refactor" or "leave"')
    for field in ("title", "summary"):
        if not str(obj.get(field, "")).strip():
            errors.append(f'{track} proposal: "{field}" is empty')
    steps = obj.get("steps", [])
    files = obj.get("files", [])
    if not isinstance(steps, list) or not isinstance(files, list):
        errors.append(f'{track} proposal: "steps" and "files" must be lists')
        steps, files = [], []
    steps = [_clip(step, LIMITS["step"]) for step in steps if str(step).strip()]
    files = [str(path).strip() for path in files if str(path).strip()]
    if action == "refactor":
        if not 1 <= len(steps) <= MAX_STEPS:
            errors.append(f'{track} proposal: "steps" needs 1 to {MAX_STEPS} entries, got {len(steps)}')
        if not files:
            errors.append(f'{track} proposal: "files" is empty')
        if not str(obj.get("technique", "")).strip():
            errors.append(f'{track} proposal: "technique" is empty (use "none" if it has no name)')
    for path in files:
        if path.startswith(("/", "~")) or ".." in path.replace("\\", "/").split("/"):
            errors.append(f"{track} proposal: file {path!r} must be relative to the repository root")
    behavior = obj.get("behavior_change", False)
    if not isinstance(behavior, bool):
        errors.append(f'{track} proposal: "behavior_change" must be true or false')
    if errors:
        return None, errors
    return {
        "action": action,
        "title": _clip(obj.get("title", ""), LIMITS["title"]),
        "technique": _clip(obj.get("technique", "") or "none", LIMITS["technique"]),
        "summary": _clip(obj.get("summary", ""), LIMITS["summary"]),
        "steps": steps,
        "sketch": _clip(obj.get("sketch", ""), LIMITS["sketch"]),
        "files": files,
        "behavior_change": behavior,
        "risk": _clip(obj.get("risk", ""), LIMITS["risk"]),
        "leaves": _clip(obj.get("leaves", ""), LIMITS["leaves"]),
    }, []
