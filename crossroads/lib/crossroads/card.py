"""The decision card: what the chooser sees, and the options they can pick. Pure."""
from __future__ import annotations

TRACK_NAME = {"catalog": "Catalog track", "open": "Open track", "leave": "Leave as is"}
RUBRIC_ROWS = (("fix", "Removes the cause (0-3)"), ("fit", "Fits this code (0-3)"), ("risk", "Risk of breaking (0-3, lower is better)"))


def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip() or "-"


def _score(value) -> str:
    return "-" if value is None else f"{value:g}"


def _first_sentence(text: str, limit: int = 140) -> str:
    cut = text.find(". ")
    text = text if cut < 0 else text[:cut + 1]
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def follows_verdict(track: str, verdict: dict) -> bool | None:
    """Whether picking `track` follows the verdict; None when nothing was judged.

    A merged verdict counts either change track as followed, since both tracks propose the same change.
    """
    if verdict.get("decider") == "none":
        return None
    return track == verdict.get("pick") or bool(verdict.get("merged") and track != "leave" and verdict.get("pick") != "leave")


def overrides_clear_verdict(track: str, verdict: dict) -> bool:
    """True when the verdict was clear and picking `track` goes against it."""
    return bool(verdict.get("clear")) and follows_verdict(track, verdict) is False


def options(case: dict, proposals: dict, verdict: dict) -> list[dict]:
    """The choices, in a fixed order: catalog, open, leave. A merged pair becomes one option.

    Each option says whether picking it would go against a clear verdict, so the chooser can be asked why.
    """
    live = [t for t in ("catalog", "open") if proposals.get(t) and proposals[t]["action"] == "refactor"]
    p = verdict.get("p", {})
    shows_p = verdict.get("calibrated")

    def tail(key: str, prob: float | None) -> str:
        parts = []
        if shows_p and prob is not None:
            parts.append(f"p {prob:.2f}")
        if verdict.get("pick") == key and verdict.get("decider") != "none":
            parts.append("the judge's pick")
        return f" ({', '.join(parts)})" if parts else ""

    out: list[dict] = []
    if verdict.get("merged") and len(live) == 2:
        best = "open" if p.get("open", 0) > p.get("catalog", 0) else "catalog"
        both = round(p.get("open", 0) + p.get("catalog", 0), 3)
        judged = shows_p and verdict["pick"] != "leave"
        out.append({"id": "agreed", "track": best, "label": f"Both tracks: {proposals[best]['title']}"[:60],
                    "description": _first_sentence(proposals[best]["summary"]) +
                    (f" (p {both:.2f}, the judge's pick)" if judged else (" (the judge's pick)" if verdict["pick"] != "leave" else ""))})
    else:
        for track in live:
            head = "Catalog" if track == "catalog" else "Open"
            out.append({"id": track, "track": track, "label": f"{head}: {proposals[track]['title']}"[:60],
                        "description": _first_sentence(proposals[track]["summary"]) + tail(track, p.get(track))})
    out.append({"id": "leave", "track": "leave", "label": "Leave as is",
                "description": "Change nothing and record why." + tail("leave", p.get("leave"))})
    for option in out:
        option["overrides_clear_verdict"] = overrides_clear_verdict(option["track"], verdict)
    return out


def verdict_line(verdict: dict) -> str:
    who = {"jev": "Jev", "mock": "Mock decider", "claude": "Claude stand-in"}.get(verdict["decider"], verdict["decider"])
    if verdict["decider"] == "none":
        return "**No judgment needed:** neither track proposes a change."
    name = "both tracks (same change)" if verdict["merged"] and verdict["pick"] != "leave" else TRACK_NAME[verdict["pick"]].lower()
    if not verdict["calibrated"]:
        return f"**{who}'s verdict:** {name}. No probabilities: this decider is not calibrated, so read it as one opinion."
    p = verdict["p"]
    spread = ", ".join(f"{TRACK_NAME[k].lower()} {p[k]:.2f}" for k in ("catalog", "open", "leave") if k in p)
    firm = "clear" if verdict["clear"] else "a close call"
    margin = verdict.get("margin")
    detail = f"; margin {margin:.2f}" if margin is not None else ""
    line = f"**{who}'s verdict:** {name} ({spread}{detail}), {firm}."
    if verdict["same"] is not None:
        line += f" Same change? {verdict['same']:.2f}."
    return line


def render(case: dict, proposals: dict, verdict: dict) -> str:
    live = [t for t in ("catalog", "open") if proposals.get(t) and proposals[t]["action"] == "refactor"]
    out = [f"### Crossroads: `{case['unit']}` in {case['file']} (lines {case['start']}-{case['end']})", "", "**Smells**"]
    for smell in case["smells"]:
        note = f" - {smell['note']}" if smell["note"] else ""
        out.append(f"- `{smell['id']}`, line {smell['line']}: `{smell['quote']}`{note}")
    out.append("")
    if live:
        out.append("| | " + " | ".join(TRACK_NAME[t] for t in live) + " |")
        out.append("|---|" + "---|" * len(live))
        rows = (("Proposal", "title"), ("Technique", "technique"), ("What changes", "summary"), ("Risk", "risk"), ("Leaves", "leaves"))
        for label, field in rows:
            out.append(f"| {label} | " + " | ".join(_cell(proposals[t][field]) for t in live) + " |")
        out.append("| Files | " + " | ".join(_cell(", ".join(proposals[t]["files"])) for t in live) + " |")
        out.append("| Changes behavior | " + " | ".join("yes" if proposals[t]["behavior_change"] else "no" for t in live) + " |")
        for key, label in RUBRIC_ROWS:
            if any(key in verdict.get("scores", {}).get(t, {}) for t in live):
                out.append(f"| {label} | " + " | ".join(_cell(_score(verdict["scores"].get(t, {}).get(key))) for t in live) + " |")
        out.append("")
    for track in ("catalog", "open"):
        proposal = proposals.get(track)
        if proposal and proposal["action"] == "leave":
            out.append(f"**{TRACK_NAME[track]} says leave it:** {proposal['summary']}")
            out.append("")
    catalog = case.get("catalog", {})
    if not proposals.get("catalog"):
        out.append(f"**Catalog track:** no proposal ({catalog.get('reason', 'no entry picked')}).")
        out.append("")
    elif catalog.get("close"):
        runner = catalog.get("runner_up")
        rp = catalog.get("probabilities", {}).get(runner)
        other = f" over `{runner}` ({catalog['p']:.2f} against {rp:.2f})" if runner and rp is not None and catalog.get("p") is not None else ""
        out.append(f"**Catalog entry was a close call:** `{catalog['entry']}`{other}. The catalog proposal may rest on a weak pick.")
        out.append("")
    out.append(verdict_line(verdict))
    if len(verdict.get("order", [])) == 2:
        first = TRACK_NAME[verdict["order"][0]].lower()
        out.append(f"Judged blind: the proposals were shown as 1 and 2 with no source ({first} first).")
    if case.get("independent") is False:
        out.append("Both proposals were written in one context, so they are not independent.")
    for track in live:
        if proposals[track]["sketch"]:
            out += ["", f"**Sketch, {TRACK_NAME[track].lower()}**", "```", proposals[track]["sketch"], "```"]
    return "\n".join(out)


def apply_brief(case: dict, option: dict, proposal: dict) -> str:
    steps = "\n".join(f"{i}. {step}" for i, step in enumerate(proposal["steps"], 1))
    behavior = ("This proposal changes behavior. Confirm tests cover the change before you start."
                if proposal["behavior_change"] else "Behavior stays the same. If a test has to change, stop and say why.")
    sketch = f"\nSketch\n```\n{proposal['sketch']}\n```\n" if proposal["sketch"] else ""
    return (
        f"Carry out the {TRACK_NAME[option['track']].lower()} proposal for `{case['unit']}` in {case['file']}.\n\n"
        f"{proposal['title']} ({proposal['technique']})\n{proposal['summary']}\n\nSteps\n{steps}\n{sketch}\n"
        "Ground rules\n"
        f"- Change only: {', '.join(proposal['files'])}. If another file has to change, say so before you change it.\n"
        f"- {behavior}\n"
        "- Run the project's tests before the first edit and after the last one.\n"
        f"- Known risk: {proposal['risk'] or 'none stated'}\n"
        f"- Then call close_case with case_id {case['id']}, the outcome and the test result."
    )
