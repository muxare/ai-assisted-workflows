"""What the decision log says about the judge, the tracks and the catalog. Pure."""
from __future__ import annotations

from collections import Counter

from .config import UNVERSIONED


def _rate(hits: int, total: int) -> dict:
    return {"n": total, "hits": hits, "rate": round(hits / total, 2) if total else None}


def _overrode(d: dict) -> bool:
    """Records written before the field existed derive it from clear and followed_verdict."""
    if "overrode_clear_verdict" in d:
        return bool(d["overrode_clear_verdict"])
    return bool(d.get("clear")) and d.get("followed_verdict") is False


def summarize(records: list[dict]) -> dict:
    decisions = [r for r in records if r.get("type") == "decision"]
    outcomes = {r["case"]: r for r in records if r.get("type") == "outcome" and "case" in r}
    judged = [d for d in decisions if d.get("decider") not in (None, "none")]
    clear = [d for d in judged if d.get("clear")]
    overrides = [d for d in clear if _overrode(d) and d.get("by") == "human"]  # an agent must always give a reason
    two = [d for d in judged if len(d.get("order", [])) == 2 and d.get("verdict") in ("catalog", "open")]
    open_wins = Counter()
    gaps = Counter()
    for d in decisions:
        if d.get("pick") == "open":
            open_wins[d.get("open_technique") or "unnamed"] += 1
        for smell in d.get("smells", []):
            if smell.startswith("other:"):
                gaps[smell] += 1
    by_version: dict = {}
    for d in decisions:  # records written before 2026-12-03 have no catalog_version
        by_version.setdefault(d.get("catalog_version") or UNVERSIONED, Counter())[d.get("pick")] += 1
    tests: dict = {}
    for d in decisions:
        outcome = outcomes.get(d.get("case"))
        if outcome and d.get("pick") in ("catalog", "open"):
            bucket = tests.setdefault(d["pick"], Counter())
            bucket[f"{outcome.get('outcome')}/{outcome.get('tests')}"] += 1
    return {
        "decisions": len(decisions),
        "picks": dict(Counter(d.get("pick") for d in decisions)),
        "chosen_by": dict(Counter(d.get("by") for d in decisions)),
        "verdicts": dict(Counter(d.get("verdict") for d in judged)),
        "deciders": dict(Counter(d.get("decider") for d in judged)),
        "chooser_followed_verdict": _rate(sum(1 for d in judged if d.get("followed_verdict")), len(judged)),
        "chooser_followed_clear_verdict": _rate(sum(1 for d in clear if d.get("followed_verdict")), len(clear)),
        "clear_overrides_with_reason": _rate(sum(1 for d in overrides if str(d.get("reason") or "").strip()), len(overrides)),
        "verdict_went_to_first_shown": _rate(sum(1 for d in two if d["verdict"] == d["order"][0]), len(two)),
        "no_catalog_entry": sum(1 for d in decisions if not d.get("catalog_entry")),
        "open_track_wins_by_technique": dict(open_wins.most_common()),
        "smells_outside_catalog": dict(gaps.most_common()),
        "outcomes_by_pick": {track: dict(counter) for track, counter in tests.items()},
        "picks_by_catalog_version": {version: dict(counter) for version, counter in sorted(by_version.items())},
    }


def render(summary: dict) -> str:
    if not summary["decisions"]:
        return "No decisions recorded yet."

    def rate(key: str) -> str:
        r = summary[key]
        return "no data" if not r["n"] else f"{r['hits']} of {r['n']} ({r['rate']:.0%})"

    def pairs(counts: dict) -> str:
        return ", ".join(f"{k} {v}" for k, v in counts.items()) or "none"

    lines = [
        f"Decisions: {summary['decisions']}",
        f"Picked: {pairs(summary['picks'])}",
        f"Chosen by: {pairs(summary['chosen_by'])}",
        f"Verdicts: {pairs(summary['verdicts'])} (deciders: {pairs(summary['deciders'])})",
        f"Chooser followed the verdict: {rate('chooser_followed_verdict')}; when the verdict was clear: {rate('chooser_followed_clear_verdict')}",
        f"Clear verdicts overridden by a person: {summary['clear_overrides_with_reason']['n']}; with a reason: {rate('clear_overrides_with_reason')}",
        f"Verdict went to the proposal shown first: {rate('verdict_went_to_first_shown')} (50% means no position bias)",
        f"Cases with no catalog entry: {summary['no_catalog_entry']}",
        f"Open-track wins, by technique: {pairs(summary['open_track_wins_by_technique'])}",
        f"Smells outside the catalog: {pairs(summary['smells_outside_catalog'])}",
    ]
    for track, counts in summary["outcomes_by_pick"].items():
        lines.append(f"Outcomes after {track}: {pairs(counts)}")
    for version, counts in summary.get("picks_by_catalog_version", {}).items():
        lines.append(f"Picked with catalog {version}: {pairs(counts)}")
    return "\n".join(lines)
