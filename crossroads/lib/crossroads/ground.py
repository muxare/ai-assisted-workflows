"""Grounding: an observed smell counts only if its quote is in the file, inside the unit. Pure."""
from __future__ import annotations

from .config import OTHER_RE, Catalog

LANG_BY_EXT = {
    ".py": "python", ".ts": "typescript", ".tsx": "typescript", ".js": "javascript", ".jsx": "javascript",
    ".mjs": "javascript", ".cs": "csharp", ".java": "java", ".go": "go", ".rs": "rust", ".kt": "kotlin",
    ".swift": "swift", ".c": "c", ".h": "c", ".cpp": "cpp", ".php": "php", ".rb": "ruby",
}


def language(path: str) -> str:
    dot = path.rfind(".")
    return LANG_BY_EXT.get(path[dot:].lower(), "unknown") if dot >= 0 else "unknown"


def norm(text: str) -> str:
    return " ".join(text.split())


def numbered(lines: list[str], start: int, end: int) -> str:
    """Lines start..end (1-based, inclusive) prefixed with their line numbers."""
    width = len(str(end))
    return "\n".join(f"{n:>{width}}  {lines[n - 1]}" for n in range(start, end + 1))


def find_quote(quote: str, lines: list[str], start: int, end: int) -> int | None:
    """Line number of the first line in the unit that contains the quote's first line, whitespace-normalised."""
    first = next((norm(part) for part in quote.splitlines() if norm(part)), "")
    if not first:
        return None
    for n in range(start, end + 1):
        if first in norm(lines[n - 1]):
            return n
    return None


def ground(observed: list, lines: list[str], start: int, end: int, catalog: Catalog, limits: dict) -> tuple[list[dict], list[dict]]:
    """Split observed smells into grounded (quote found in the unit) and dropped (with the reason)."""
    grounded: list[dict] = []
    dropped: list[dict] = []
    seen: set[str] = set()
    for raw in observed:
        if not isinstance(raw, dict):
            dropped.append({"id": str(raw)[:60], "reason": "not an object with id, quote and note"})
            continue
        smell_id = str(raw.get("id", "")).strip()
        quote = str(raw.get("quote", ""))
        note = norm(str(raw.get("note", "")))[:300]
        known = catalog.smells.get(smell_id)
        if not known and not OTHER_RE.match(smell_id):
            dropped.append({"id": smell_id, "reason": "not in the vocabulary; use a listed id or other:<kebab-name>"})
            continue
        if smell_id in seen:
            dropped.append({"id": smell_id, "reason": "reported twice; the first one is kept"})
            continue
        first = next((norm(part) for part in quote.splitlines() if norm(part)), "")
        if len(first) < limits["min_quote_chars"]:
            dropped.append({"id": smell_id, "reason": f"quote shorter than {limits['min_quote_chars']} characters"})
            continue
        line = find_quote(quote, lines, start, end)
        if line is None:
            dropped.append({"id": smell_id, "reason": f"quote not found in lines {start}-{end} of the file"})
            continue
        if len(grounded) >= limits["max_smells"]:
            dropped.append({"id": smell_id, "reason": f"more than {limits['max_smells']} smells; later ones are dropped"})
            continue
        seen.add(smell_id)
        grounded.append({
            "id": smell_id,
            "cue": known.cue if known else "outside the catalog vocabulary; named by the observer",
            "weight": known.weight if known else limits["other_weight"],
            "in_catalog": bool(known),
            "line": line,
            "quote": first[:200],
            "note": note,
        })
    grounded.sort(key=lambda smell: -smell["weight"])
    return grounded, dropped
