#!/usr/bin/env python3
"""Command line for crossroads. The same calls the MCP server exposes, for shells, CI and other agents.

  crossroads.py doctor
  crossroads.py vocab
  crossroads.py open   [--json FILE]      # {file, unit, start_line, end_line, smells, task}; stdin by default
  crossroads.py judge  [--json FILE]      # {case_id, open_proposal, catalog_proposal} or {case_id, answers}
  crossroads.py choose --case ID --pick catalog|open|agreed|leave --by human|agent [--reason TEXT]
  crossroads.py close  --case ID --outcome applied|reverted|abandoned --tests pass|fail|none [--note TEXT]
  crossroads.py log    [--last N] [--json]
  crossroads.py measure FILE
  crossroads.py survey-facts [--json] [--no-write]   # level 0-2 facts for the project; writes .crossroads/survey/<id>/

Exit code 0 when the call succeeded, 1 when it returned an error, 3 on an unsupported Python.
"""
import argparse
import json
import sys
from pathlib import Path

import _path  # noqa: F401
from crossroads import api, measure, store, survey
from crossroads.config import ConfigError, load_catalog, load_config


def _payload(source: str | None) -> dict:
    text = Path(source).read_text(encoding="utf-8") if source else sys.stdin.read()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("the input must be one JSON object")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crossroads", description="Two refactoring proposals, a blind judge, and a chooser.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    sub.add_parser("vocab")
    for name in ("open", "judge"):
        sub.add_parser(name).add_argument("--json", dest="source")
    pick = sub.add_parser("choose")
    pick.add_argument("--case", required=True)
    pick.add_argument("--pick", required=True)
    pick.add_argument("--by", required=True, choices=("human", "agent"))
    pick.add_argument("--reason", default="")
    close = sub.add_parser("close")
    close.add_argument("--case", required=True)
    close.add_argument("--outcome", required=True)
    close.add_argument("--tests", required=True)
    close.add_argument("--note", default="")
    log = sub.add_parser("log")
    log.add_argument("--last", type=int, default=5)
    log.add_argument("--json", dest="as_json", action="store_true")
    sub.add_parser("measure").add_argument("file")
    facts = sub.add_parser("survey-facts")
    facts.add_argument("--json", dest="as_json", action="store_true")
    facts.add_argument("--no-write", dest="write", action="store_false")
    args = parser.parse_args(argv)

    try:
        if args.command == "doctor":
            result = api.doctor()
            for check in result["checks"]:
                print(f"{'ok  ' if check['ok'] else 'FAIL'} {check['check']}: {check['detail']}")
            return 0 if result["status"] == "ok" else 1
        if args.command == "vocab":
            project = store.project_root()
            for smell in api.vocabulary(load_catalog(load_config(project), project)):
                scope = f" ({', '.join(smell['languages'])} only)" if "languages" in smell else ""
                print(f"{smell['id']}{scope}: {smell['cue']}")
            print("other:<kebab-name>: a smell outside this list; it reaches the open track only")
            return 0
        if args.command == "measure":
            text = Path(args.file).read_text(encoding="utf-8", errors="replace")
            for unit in measure.units(args.file, text):
                print(f"{unit.start:>5}-{unit.end:<5} cognitive {unit.cognitive:>3}  nesting {unit.nesting}  {unit.name}")
            return 0
        if args.command == "survey-facts":
            project = store.project_root()
            result = survey.facts(project, load_config(project), write=args.write)
            print(json.dumps(result, indent=1, ensure_ascii=False) if args.as_json else survey.summary(result))
            return 0
        if args.command == "log":
            result = api.decision_log({"last": args.last})
            print(json.dumps(result, indent=1) if args.as_json or result["status"] != "ok" else result["text"])
            return 0 if result["status"] == "ok" else 1
        if args.command == "open":
            result = api.open_case(_payload(args.source))
        elif args.command == "judge":
            result = api.judge_case(_payload(args.source))
        elif args.command == "choose":
            result = api.choose({"case_id": args.case, "pick": args.pick, "by": args.by, "reason": args.reason})
        else:
            result = api.close_case({"case_id": args.case, "outcome": args.outcome, "tests": args.tests, "note": args.note})
    except (ConfigError, OSError, ValueError) as error:
        result = {"status": "error", "error": str(error)}
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 1 if result.get("status") == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
