"""`triage suggest`: refactoring suggestions for a folder, a file or a snippet.

  1 signals  (code)  measure every function/class, report smells with evidence
  2 rank     (code)  score = cognitive complexity + smell weights; keep the top N
  3 map      (code)  smells -> catalog entries via catalog.toml `signals`
  4 judge    (Jev)   optional: per unit, "would refactoring toward X help?" + "is it fine as is?"

Steps 1-3 need no API. Step 4 runs with --judge (TYPESAFE_API_KEY, or JEV_MOCK=1 offline).
"""
from __future__ import annotations

import fnmatch
import os
import subprocess
from pathlib import Path

from .jev import qkey
from .smells import GENERIC, SMELLS


# ------------------------------------------------------------------ discovery (shell)

def discover(path: Path, cfg: dict, lang: str | None, include_tests: bool) -> list[Path]:
    from .signals import EXT_GRAMMAR
    sc = cfg["suggest"]
    if path.is_file():
        return [path]
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=path,
                             capture_output=True, text=True, check=True).stdout.splitlines()
        files = [path / p for p in out]
    except (subprocess.CalledProcessError, FileNotFoundError):
        files = []
        for root, dirs, names in os.walk(path):
            dirs[:] = [d for d in dirs if d not in sc["skip_dirs"]]
            files += [Path(root) / n for n in names]
    keep = []
    for p in sorted(files):
        if p.suffix not in EXT_GRAMMAR or any(part in sc["skip_dirs"] for part in p.parts):
            continue
        if lang and EXT_GRAMMAR[p.suffix][0] != lang:
            continue
        if not include_tests and any(fnmatch.fnmatch(p.name, pat) for pat in sc["test_patterns"]):
            continue
        keep.append(p)
    return keep


def analyze(paths: list[Path], cfg: dict, snippet: tuple[str, bytes] | None = None) -> list[dict]:
    """Signals for every unit across all paths (or one snippet). Cross-file pass for class smells."""
    from . import signals
    th = cfg["suggest"]["thresholds"]
    units, writes = [], []
    sources = []
    if snippet is not None:
        lang, src = snippet
        sources.append(("<stdin>", src, lang, signals.LANG_GRAMMAR[lang]))
    for p in paths:
        lang, grammar = signals.EXT_GRAMMAR[p.suffix]
        try:
            sources.append((_display(p), p.read_bytes(), lang, grammar))
        except OSError:
            continue
    for display, src, lang, grammar in sources:
        u, w = signals.analyze_file(display, src, lang, grammar, th)
        units += u
        writes += w
    signals.add_class_smells(units, writes, th)
    return units


def _display(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(Path.cwd()))
    except ValueError:
        return str(p)


# ------------------------------------------------------------------ rank + map (pure)

def rank(units: list[dict], cfg: dict) -> list[dict]:
    sc = cfg["suggest"]
    w = sc["weights"]
    ranked = []
    for u in units:
        score = u["metrics"].get("cognitive", 0) + sum(w.get(s["id"], 0) for s in u["smells"])
        if u["smells"] or u["metrics"].get("cognitive", 0) >= sc["min_cognitive"]:
            ranked.append(u | {"score": score})
    ranked.sort(key=lambda u: (-u["score"], u["path"], u["line"]))
    return ranked


def map_to_catalog(unit: dict, cat) -> list[dict]:
    """Catalog entries whose `signals` match this unit's smells, strongest evidence first."""
    smell_ids = [s["id"] for s in unit["smells"] if s["id"] not in GENERIC]
    out = []
    for e in cat.entries.values():
        hits = [s for s in smell_ids if s in e.signals]
        if hits and e.fits([unit["language"]]):
            out.append({"id": e.id, "name": e.name, "because": hits})
    out.sort(key=lambda c: (-len(c["because"]), smell_ids.index(c["because"][0])))
    return out


# ------------------------------------------------------------------ judge (Jev, pure parts)

def judge_questions(unit: dict, candidates: list[dict], cat) -> dict:
    q = {}
    for c in candidates:
        e = cat.entries[c["id"]]
        q[qkey("help", c["id"])] = {
            "type": "noul",
            "instructions": f"Would refactoring this {unit['language']} code toward '{e.name}' make it clearly "
                            f"easier to read, test and change? It fits when: {e.when}",
        }
    q["fine"] = {"type": "noul",
                 "instructions": "Is this code already clear enough that a structural refactoring would not be "
                                 "worth the effort?"}
    return q


def judge_state(unit: dict, max_chars: int) -> dict:
    return {"language": unit["language"], "unit": unit["name"], "metrics": unit["metrics"],
            "signals": [f"{s['id']}: {s['evidence']}" for s in unit["smells"]],
            "code": unit["code"][:max_chars]}


def judge_decide(candidates: list[dict], answers: dict, cfg: dict) -> dict:
    sc = cfg["suggest"]
    fine = float(answers["fine"]["noul"])
    scored = [c | {"probability": round(float(answers[qkey("help", c["id"])]["noul"]), 2)} for c in candidates]
    scored.sort(key=lambda c: -c["probability"])
    if fine > sc["max_fine"]:
        return {"verdict": "fine", "fine": round(fine, 2), "suggestions": [], "rejected": scored}
    keep = [c for c in scored if c["probability"] >= sc["min_probability"]]
    return {"verdict": "suggest" if keep else "below_threshold", "fine": round(fine, 2),
            "suggestions": keep, "rejected": [c for c in scored if c not in keep]}


# ------------------------------------------------------------------ pipeline

def run(units: list[dict], cat, cfg: dict, top: int, judge: bool, ask=None) -> list[dict]:
    """Ranked, mapped (and optionally judged) units, without source code."""
    results = []
    for u in rank(units, cfg)[:top]:
        cands = map_to_catalog(u, cat)
        r = {k: v for k, v in u.items() if k not in ("code", "mutable_members")}
        r["suggestions"] = cands
        r["judged"] = False
        if judge and cands and ask is not None:
            verdict = judge_decide(cands, ask(judge_state(u, cfg["suggest"]["max_code_chars"]),
                                              judge_questions(u, cands, cat)), cfg)
            r.update(verdict, judged=True)
        results.append(r)
    return results


# ------------------------------------------------------------------ rendering

def render_text(results: list[dict], n_files: int, n_units: int, judged: bool) -> str:
    mode = "judged by Jev" if judged else "signals only, add --judge for Jev"
    lines = [f"Refactoring suggestions · {n_files} file(s) · {n_units} unit(s) analysed · {mode}", ""]
    if not results:
        return "\n".join(lines + ["Nothing stands out. Every unit is below the reporting threshold."]) + "\n"
    for r in results:
        m = r["metrics"]
        detail = f"cognitive {m['cognitive']}" if "cognitive" in m else f"{m['loc']} lines"
        lines.append(f"{r['path']}:{r['line']}  {r['name']}  ·  score {r['score']}  ·  {detail}")
        if r.get("verdict") == "fine":
            lines.append(f"  no suggestion: Jev rates it fine as is ({r['fine']:.2f})")
        elif r.get("verdict") == "below_threshold":
            best = r["rejected"][0]
            lines.append(f"  no suggestion passed the threshold (best: {best['id']} {best['probability']:.2f})")
        for s in r["suggestions"]:
            prob = f"  {s['probability']:.2f}" if "probability" in s else ""
            lines.append(f"  → {s['id']}{prob}  ({s['name']})")
        for s in r["smells"]:
            lines.append(f"      {s['id']}: {s['evidence']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def smell_help() -> str:
    return "\n".join(f"  {k:<26} {v}" for k, v in SMELLS.items())
