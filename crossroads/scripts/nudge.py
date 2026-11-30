#!/usr/bin/env python3
"""PostToolUse hook. Reads the hook input on stdin and may add one note to Claude's context.

It never blocks and never fails the tool call: any problem ends in a silent exit 0.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path


def main() -> None:
    import _path  # noqa: F401
    from crossroads import nudge
    from crossroads.config import load_config

    event = json.load(sys.stdin)
    if event.get("agent_id") or os.environ.get("CROSSROADS_NUDGE", "").lower() == "off":
        return
    tool_input = event.get("tool_input") or {}
    file_path = tool_input.get("file_path")
    if not file_path:
        return
    path = Path(file_path).resolve()
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()).resolve()
    if project not in path.parents or not path.is_file() or path.stat().st_size > 400_000:
        return
    cfg = load_config(project)["nudge"]
    session = re.sub(r"[^A-Za-z0-9_-]", "", str(event.get("session_id", "")))[:64] or "session"
    home = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path(tempfile.gettempdir()) / "crossroads") / "nudges"
    seen_file = home / f"{session}.json"
    already = json.loads(seen_file.read_text(encoding="utf-8")) if seen_file.is_file() else []
    rel = path.relative_to(project).as_posix()
    found = nudge.pick(event.get("tool_name", ""), tool_input, rel, path.read_text(encoding="utf-8", errors="replace"), cfg, already)
    if not found:
        return
    key, note = found
    home.mkdir(parents=True, exist_ok=True)
    seen_file.write_text(json.dumps(already + [key]), encoding="utf-8")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        main()
    except SystemExit:
        pass
    except Exception:  # a hook that breaks editing is worse than a missing note
        pass
    sys.exit(0)
