"""Escalation: when Jev is unsure in stage 2, a small Claude model chooses among the same candidates."""
from __future__ import annotations

import json
import subprocess


def escalation_prompt(template: str, ctx: dict, filt: dict, cat, cfg: dict) -> str:
    def lines(items):
        return "\n".join(f"- `{s['id']}`: {cat.entries[s['id']].name}. Fits when: {cat.entries[s['id']].when}"
                         for s in items) or "- (none)"
    ids = [s["id"] for s in filt["strategies"] + filt["structures"]]
    conflicts = [f"- `{a}` conflicts with `{b}`" for i, a in enumerate(ids) for b in ids[i + 1:] if cat.conflicts(a, b)]
    files = (ctx["changed_files"] or ctx["path_hints"])[:40]
    return (template
            .replace("{{MAX_STRATEGIES}}", str(cfg["select"]["max_strategies"]))
            .replace("{{MAX_STRUCTURES}}", str(cfg["select"]["max_structures"]))
            .replace("{{ERROR_STYLES}}", ", ".join(f"`{k}`" for k in cat.error_styles))
            .replace("{{LANGUAGES}}", ", ".join(ctx["languages"]))
            .replace("{{TITLE}}", ctx["title"])
            .replace("{{BODY}}", (ctx["body"] or "")[:12000])
            .replace("{{FILES}}", ", ".join(files))
            .replace("{{STRATEGY_CANDIDATES}}", lines(filt["strategies"]))
            .replace("{{STRUCTURE_CANDIDATES}}", lines(filt["structures"]))
            .replace("{{CONFLICTS}}", "\n".join(conflicts) or "- (none among these candidates)"))


def extract_json(text: str) -> dict | None:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def escalate(prompt: str, model: str, timeout: int = 180) -> dict | None:
    try:
        proc = subprocess.run(
            ["claude", "-p", prompt, "--model", model, "--output-format", "json", "--max-turns", "1"],
            capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    try:
        result = json.loads(proc.stdout).get("result", "")
    except json.JSONDecodeError:
        return None
    return extract_json(result)
