"""After an edit: is the unit that was touched hard enough to follow that a note is worth it? Pure."""
from __future__ import annotations

import fnmatch

from . import measure


def touched(tool_name: str, tool_input: dict, text: str) -> list[tuple[int, int]] | None:
    """Line ranges the edit wrote. None means the whole file."""
    if tool_name == "Write":
        return None
    if tool_name == "Edit":
        pieces = [tool_input.get("new_string", "")]
    else:
        pieces = [edit.get("new_string", "") for edit in tool_input.get("edits", []) if isinstance(edit, dict)]
    ranges = []
    for piece in pieces:
        at = text.find(piece) if isinstance(piece, str) and piece.strip() else -1
        if at >= 0:
            first = text.count("\n", 0, at) + 1
            ranges.append((first, first + piece.count("\n")))
    return ranges


def pick(tool_name: str, tool_input: dict, rel: str, text: str, cfg: dict, already: list[str]) -> tuple[str, str] | None:
    """(key, note) for the hottest touched unit that has not been mentioned yet, or None."""
    if cfg["mode"] != "context" or len(already) >= cfg["max_per_session"]:
        return None
    name = rel.rsplit("/", 1)[-1]
    if any(fnmatch.fnmatch(name, pattern) for pattern in cfg["skip"]):
        return None
    ranges = touched(tool_name, tool_input, text)
    if ranges == []:
        return None
    hot = []
    for unit in measure.units(rel, text):
        if ranges is not None and not any(unit.start <= last and first <= unit.end for first, last in ranges):
            continue
        key = f"{rel}::{unit.name}"
        if measure.is_hot(unit, cfg) and key not in already:
            hot.append((unit.cognitive, key, unit))
    if not hot:
        return None
    _, key, unit = max(hot, key=lambda item: item[0])
    note = (
        f"crossroads: `{unit.name}` in {rel} (lines {unit.start}-{unit.end}) measures as hard to follow: "
        f"cognitive complexity {unit.cognitive}, nesting {unit.nesting}, {unit.lines} lines. "
        "Do not refactor it on your own and do not interrupt the current step. If the task keeps you in this unit, "
        f"or once the task is done, offer the user /crossroads:smell {rel}:{unit.name}."
    )
    return key, note
