"""One short line for the user each time crossroads asks someone something: Jev, or a Claude agent. Pure.

The line is for the person watching the session, not for Claude. The MCP server puts it in a result as `asked`
when it called Jev itself; the hook script shows it, and writes its own line before a crossroads agent starts.
"""
from __future__ import annotations

import json
import re

PREFIX = "crossroads"
AGENTS = {
    "crossroads:open-track": "asking Claude (open track) for a proposal on {unit}, from everything it knows",
    "crossroads:by-the-book": "asking Claude (by the book) to apply {entry} to {unit}",
    "crossroads:blind-judge": "asking Claude, standing in for Jev, which of the unnamed proposals for {unit} to carry out",
}
_UNIT = re.compile(r"unit `([^`\n]+)`")
_ENTRY = re.compile(r'Apply the catalog entry "([^"\n]+)"')


def _name(unit: str) -> str:
    return f"`{unit}`" if unit else "the unit"


def _jev(decider: str) -> str:
    return "Jev (mock)" if decider == "mock" else "Jev"


def jev_entry(unit: str, candidates: list[str], decider: str = "jev", failed: bool = False) -> str:
    """The line after open_case asked Jev for the catalog entry. `failed` when the call raised, so no answer came back."""
    question = f"which catalog entry ({', '.join(candidates)}, or none) would make {_name(unit)} easier to change"
    if failed:
        return f"{PREFIX}: tried to ask {_jev(decider)} {question}, but the call failed; the heaviest smell picked the entry instead."
    return f"{PREFIX}: asked {_jev(decider)} {question}."


def jev_judge(unit: str, proposals: int, decider: str = "jev", failed: bool = False) -> str:
    """The line after judge_case asked Jev for a verdict. `failed` when the call raised, so Claude must stand in."""
    what = "which of two unnamed proposals for {u} to carry out" if proposals == 2 else "whether to carry out the proposal for {u}"
    question = what.format(u=_name(unit)) + ", or to leave it as it is"
    if failed:
        return f"{PREFIX}: tried to ask {_jev(decider)} {question}, but the call failed; Claude will stand in for Jev."
    return f"{PREFIX}: asked {_jev(decider)} {question}."


def agent(tool_input: dict) -> str | None:
    """The line for an Agent call that starts a crossroads agent, or None for any other agent."""
    template = AGENTS.get(str(tool_input.get("subagent_type", "")))
    if template is None:
        return None
    prompt = str(tool_input.get("prompt", ""))
    unit = _UNIT.search(prompt)
    if unit is None:  # the blind judge gets the packet, which carries the unit as JSON
        try:
            unit_name = str(json.loads(prompt).get("state", {}).get("unit", ""))
        except (ValueError, AttributeError):
            unit_name = ""
    else:
        unit_name = unit.group(1)
    entry = _ENTRY.search(prompt)
    return f"{PREFIX}: " + template.format(unit=_name(unit_name), entry=f'"{entry.group(1)}"' if entry else "its catalog entry") + "."


def from_result(response) -> str | None:
    """The `asked` line from a crossroads tool result as PostToolUse carries it, or None.

    Captured from Claude Code 2.1.332 on 2026-11-30 (tests/fixtures/post_tool_use_open_case.json): for an MCP tool,
    `tool_response` is the result's content blocks, a list like [{"type": "text", "text": "<the JSON the server
    returned>"}]. The bare result object is also accepted, because it costs nothing. Anything else, including the
    error string Claude Code passes for a failed call, gives None, so the hook stays silent instead of failing.
    """
    if isinstance(response, list):
        for block in response:
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                try:
                    found = from_result(json.loads(block["text"]))
                except ValueError:
                    found = None
                if found:
                    return found
        return None
    if isinstance(response, dict):
        asked = response.get("asked")
        if isinstance(asked, str) and asked.startswith(PREFIX + ": "):
            return asked
    return None
