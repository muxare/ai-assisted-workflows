#!/usr/bin/env python3
"""MCP server for crossroads over stdio, standard library only.

Speaks the tools part of the Model Context Protocol: initialize, ping, tools/list, tools/call.
One JSON-RPC message per line on stdin and stdout. Diagnostics go to stderr.
"""
import json
import sys

import _path  # noqa: F401
from crossroads import __version__, api, store
from crossroads.config import ConfigError, load_catalog, load_config

FALLBACK_PROTOCOL = "2025-06-18"

PROPOSAL = {
    "description": "One proposal: the JSON object the track's agent returned, as an object or as its text.",
    "anyOf": [{"type": "object"}, {"type": "string"}],
}


def _vocabulary() -> str:
    try:
        project = store.project_root()
        smells = api.vocabulary(load_catalog(load_config(project), project))
    except (ConfigError, OSError) as error:
        return f"(the catalog could not be loaded: {error})"
    return "\n".join(f"- {s['id']}" + (f" ({', '.join(s['languages'])} only)" if "languages" in s else "") for s in smells)


def tools() -> list[dict]:
    return [
        {
            "name": "open_case",
            "description": (
                "Step 1 of a crossroads decision. Call it after you have read one function or class and seen smells in it. "
                "It checks each quote against the file, picks the catalog entry for the catalog track, and returns one brief "
                "per track. A smell whose quote is not in the unit is dropped.\n\n"
                "Smell ids (closed vocabulary; the vocabulary tool returns the cue that says when each applies):\n" + _vocabulary() + "\n"
                "- other:<kebab-name>: a smell outside this list, for example other:feature-envy. It reaches the open track only, "
                "as does a smell marked for other languages than the unit's."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "file": {"type": "string", "description": "Path of the file, absolute or relative to the project root."},
                    "unit": {"type": "string", "description": "Name of the function, method or class."},
                    "start_line": {"type": "integer", "description": "First line of the unit, 1-based. Optional when the unit can be found by name."},
                    "end_line": {"type": "integer", "description": "Last line of the unit, inclusive."},
                    "smells": {
                        "type": "array", "minItems": 1,
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string", "description": "A vocabulary id, or other:<kebab-name>."},
                                "quote": {"type": "string", "description": "One line copied exactly from the unit that shows the smell."},
                                "note": {"type": "string", "description": "What the smell costs here, in one sentence."},
                            },
                            "required": ["id", "quote"],
                        },
                    },
                    "task": {"type": "string", "description": "What the session is working on, in one sentence. Optional."},
                },
                "required": ["file", "unit", "smells"],
            },
        },
        {
            "name": "vocabulary",
            "description": "The smell ids open_case accepts, each with the cue that says when it applies, from this repository's catalog.",
            "inputSchema": {
                "type": "object",
                "properties": {"file": {"type": "string", "description": "Path of the unit's file. Optional: limits the list to the smells offered for its language."}},
            },
        },
        {
            "name": "judge_case",
            "description": (
                "Step 2. Hand in the proposals from the two tracks. The decider (Jev) sees them as proposal 1 and 2, with no "
                "source, and answers which to carry out, whether they are the same change, and three rubric scores each. "
                "Returns the decision card and the option ids. When the result is needs_answers, no Jev key is set: give the "
                "packet to the blind-judge agent and call again with case_id and answers."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "open_proposal": PROPOSAL,
                    "catalog_proposal": PROPOSAL,
                    "independent": {"type": "boolean", "description": "False when one context wrote both proposals. Default true."},
                    "answers": {"description": "Only after needs_answers: the blind judge's answer object.", "anyOf": [{"type": "object"}, {"type": "string"}]},
                },
                "required": ["case_id"],
            },
        },
        {
            "name": "choose",
            "description": (
                "Step 3. Record the chooser's pick and get the brief for carrying it out. The verdict is advice: the chooser, "
                "a person or an agent, decides. An agent that chooses must give its reason."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "pick": {"type": "string", "description": "An option id from judge_case: catalog, open, agreed or leave."},
                    "by": {"type": "string", "enum": ["human", "agent"]},
                    "reason": {"type": "string", "description": "Why this option. Required when by is agent. Optional for a person: when they go against a clear verdict, ask for one line and pass what they say, or empty."},
                },
                "required": ["case_id", "pick", "by"],
            },
        },
        {
            "name": "close_case",
            "description": "Step 4. After carrying out the chosen proposal, record how it went.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "outcome": {"type": "string", "enum": ["applied", "reverted", "abandoned"]},
                    "tests": {"type": "string", "enum": ["pass", "fail", "none"]},
                    "note": {"type": "string"},
                },
                "required": ["case_id", "outcome", "tests"],
            },
        },
        {
            "name": "decision_log",
            "description": (
                "What the recorded decisions show: which track gets picked, how often the chooser follows the verdict, "
                "whether the verdict favours the proposal shown first, and where the open track wins (gaps in the catalog)."
            ),
            "inputSchema": {"type": "object", "properties": {"last": {"type": "integer", "description": "How many recent decisions to list. Default 5."}}},
        },
    ]


CALLS = {"open_case": api.open_case, "vocabulary": api.smell_vocabulary, "judge_case": api.judge_case, "choose": api.choose,
         "close_case": api.close_case, "decision_log": api.decision_log}


def handle(message: dict) -> dict | None:
    method = message.get("method")
    if "id" not in message:
        return None  # a notification: nothing to answer
    ident = message["id"]

    def ok(result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": ident, "result": result}

    def err(code: int, text: str) -> dict:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": text}}

    params = message.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return ok({
            "protocolVersion": asked if isinstance(asked, str) and asked else FALLBACK_PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "crossroads", "version": __version__},
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tools()})
    if method == "tools/call":
        call = CALLS.get(params.get("name"))
        if call is None:
            return err(-32602, f"unknown tool {params.get('name')!r}")
        arguments = params.get("arguments") or {}
        try:
            result = call(arguments if isinstance(arguments, dict) else {})
        except Exception as error:  # a tool must answer, not kill the server
            sys.stderr.write(f"crossroads: {params.get('name')} failed: {error!r}\n")
            result = {"status": "error", "error": f"internal error: {error}"}
        text = json.dumps(result, indent=1, ensure_ascii=False)
        return ok({"content": [{"type": "text", "text": text}], "isError": result.get("status") == "error"})
    return err(-32601, f"method {method!r} is not supported")


def main() -> int:
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(message) if isinstance(message, dict) else {
                "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "expected one JSON-RPC object per line"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
