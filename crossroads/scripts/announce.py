#!/usr/bin/env python3
"""PreToolUse and PostToolUse hook. Shows the user one line when crossroads asks Jev or a Claude agent something.

PreToolUse on Agent: a line before a crossroads agent starts. PostToolUse on the crossroads MCP tools: the
`asked` line the server put in its result after it called Jev. The line goes in `systemMessage`, which the user
sees and Claude does not. It never blocks and never fails the tool call: any problem ends in a silent exit 0.
"""
import json
import os
import sys
from pathlib import Path


def main() -> None:
    import _path  # noqa: F401
    from crossroads import announce

    if os.environ.get("CROSSROADS_ANNOUNCE", "").lower() == "off":
        return
    event = json.load(sys.stdin)
    if not isinstance(event, dict):
        return
    if event.get("hook_event_name") == "PreToolUse" and event.get("tool_name") == "Agent":
        line = announce.agent(event.get("tool_input") or {})
    elif event.get("hook_event_name") == "PostToolUse":
        line = announce.from_result(event.get("tool_response"))
    else:
        line = None
    if line:
        print(json.dumps({"systemMessage": line}))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        main()
    except SystemExit:
        pass
    except Exception:  # a hook that breaks a tool call is worse than a missing line
        pass
    sys.exit(0)
