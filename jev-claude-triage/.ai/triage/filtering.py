"""Stage 1: narrow the catalog to entries relevant for this task.

Code removes entries for other languages. Jev then judges relevance per remaining entry
(one noul each) and whether the task is a single focused change. Recall-oriented: it is
cheaper to carry an extra candidate into stage 2 than to lose the right one here.
"""
from __future__ import annotations

from .catalog import Catalog, Entry
from .jev import qkey


def candidates(ctx: dict, cat: Catalog) -> list[Entry]:
    forced = set(ctx["overrides"]["strategy"] + ctx["overrides"]["structure"])
    return [e for e in cat.entries.values() if e.fits(ctx["languages"]) or e.id in forced]


def questions(cands: list[Entry]) -> dict:
    q = {"atomic": {
        "type": "noul",
        "instructions": "Is this task one focused change that a single structural approach can "
                        "implement, rather than several unrelated changes bundled together?",
    }}
    for e in cands:
        q[qkey("rel", e.id)] = {
            "type": "noul",
            "instructions": f"Would '{e.name}' be a natural way to shape the code for this task? "
                            f"This {e.kind} fits when: {e.when}",
        }
    return q


def decide(ctx: dict, cands: list[Entry], answers: dict, cfg: dict, cat: Catalog) -> dict:
    fc = cfg["filter"]
    forced = set(ctx["overrides"]["strategy"] + ctx["overrides"]["structure"])
    atomic = float(answers["atomic"]["noul"])
    if atomic < fc["min_atomic"]:
        return {"status": "handback", "atomic": round(atomic, 3),
                "reason": f"the task looks like several changes (atomic={atomic:.2f}); split it into separate issues"}

    def rel(entry_id: str) -> float:
        a = answers.get(qkey("rel", entry_id))
        return float(a["noul"]) if a else 0.0

    kept: dict[str, list] = {"strategy": [], "structure": []}
    for e in sorted(cands, key=lambda e: (-rel(e.id), e.id)):
        bucket = kept[e.kind]
        if e.id in forced or (rel(e.id) >= fc["min_relevance"] and len(bucket) < fc["max_per_kind"]):
            bucket.append({"id": e.id, "relevance": round(rel(e.id), 3), "forced": e.id in forced})

    if not kept["structure"]:
        default = default_structure(ctx, cfg, cat)
        if default:
            kept["structure"].append({"id": default, "relevance": round(rel(default), 3), "default": True})
    if not kept["structure"]:
        return {"status": "handback", "atomic": round(atomic, 3),
                "reason": "no structure in the catalog fits this task or language"}

    return {"status": "proceed", "atomic": round(atomic, 3),
            "strategies": kept["strategy"], "structures": kept["structure"]}


def default_structure(ctx: dict, cfg: dict, cat: Catalog) -> str | None:
    for lang in ctx["languages"]:  # ordered by share, highest first
        sid = cfg["lang"].get(lang, {}).get("default_structure")
        if sid and cat.kind_of(sid) == "structure":
            return sid
    return None
