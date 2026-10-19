"""CLI (imperative shell). Run from the repo root with PYTHONPATH=.ai:

  python3 -m triage run        stages 0-4: context, filter, select, route, compose
  python3 -m triage conform    stage 7: score the staged diff (after Claude + verify)
  python3 -m triage report     write pr-body.md from the decision record
  python3 -m triage eval FILE  run stages 1-3 on labelled cases
  python3 -m triage validate   check catalog, instruction files and config
  python3 -m triage suggest PATH|- [--lang L] [--top N] [--judge] [--json]
                               local refactoring suggestions (needs .ai/requirements-suggest.txt)
"""
from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

from . import catalog, claude, compose, conform, context, evals, filtering, gh, jev, report, routing, selection


def ai_dir() -> Path:
    return Path(os.environ.get("AI_DIR", ".ai"))


def load_all():
    cfg = tomllib.loads((ai_dir() / "config.toml").read_text(encoding="utf-8"))
    return cfg, catalog.load(ai_dir() / "catalog")


# ------------------------------------------------------------------ run (triage job)

def _handback(rec: dict, stage: str, reason: str) -> int:
    rec["outcome"] = {"status": "handback", "stage": stage, "reason": reason}
    gh.save("decision.json", rec)
    (gh.work_dir() / "handback-comment.md").write_text(report.handback_comment(rec, stage, reason), encoding="utf-8")
    gh.set_outputs(status="handback", stage=stage, reason=reason)
    gh.summary(f"## Triage: handed back at {stage}\n\n{reason}\n\n{report.decision_table(rec)}")
    return 0


def cmd_run() -> int:
    cfg, cat = load_all()
    model = cfg["jev"]["model"]
    ctx = context.gather(cfg)
    rec = {"catalog_version": cat.version, "context": {k: v for k, v in ctx.items() if k != "diff_excerpt"}}
    if not ctx["languages"]:
        return _handback(rec, "context", "no supported language detected; add a `lang:<id>` label")
    state = context.jev_state(ctx, cfg["jev"]["max_state_chars"])

    try:
        # 1. filter
        cands = filtering.candidates(ctx, cat)
        answers = jev.ask(state, filtering.questions(cands), model)
        filt = filtering.decide(ctx, cands, answers, cfg, cat)
        rec["filter"] = filt | {"answers": answers}
        if filt["status"] != "proceed":
            return _handback(rec, "filter", filt["reason"])

        # 2. select (+ escalation)
        answers = jev.ask(state, selection.questions(filt, cat), model)
        sel = selection.decide(ctx, filt, answers, cfg, cat)
        if sel["status"] == "escalate":
            raw = None
            if cfg["select"]["escalate_with_claude"]:
                template = (ai_dir() / "prompts" / "select_escalation.md").read_text(encoding="utf-8")
                prompt = claude.escalation_prompt(template, ctx, filt, cat, cfg)
                raw = claude.escalate(prompt, cfg["select"]["escalation_model"])
            sel = selection.from_escalation(raw, filt, cat, cfg, sel)
        rec["select"] = sel
        if sel["status"] != "proceed":
            return _handback(rec, "select", sel["reason"])

        # 3. route
        answers = jev.ask(state, routing.questions(), model)
        route = routing.decide(ctx, sel, answers, cfg)
        rec["route"] = route | {"answers": answers}
        if route["status"] != "proceed":
            return _handback(rec, "route", route["reason"])
    except jev.JevError as e:
        return _handback(rec, "jev", str(e))

    # 4. compose
    template = (ai_dir() / "prompts" / "implement.md").read_text(encoding="utf-8")
    composed = compose.build(ctx, sel, route, cat, cfg, template, str(ai_dir() / "catalog"),
                             read=lambda p: Path(p).read_text(encoding="utf-8"), exists=lambda p: Path(p).is_file())
    rec["compose"] = compose.write(composed, gh.work_dir()) | {"rules_by_id": composed["rules_by_id"]}
    rec["outcome"] = {"status": "proceed"}
    gh.save("decision.json", rec)
    gh.set_outputs(status="proceed", model=route["model"], max_turns=route["max_turns"],
                   allowed_tools=composed["allowed_tools"], setups=composed["setups"],
                   labels=",".join([f"structure:{i}" for i in sel["structures"]]
                                   + [f"strategy:{i}" for i in sel["strategies"]]))
    gh.summary(f"## Triage: proceed\n\n{report.decision_table(rec)}")
    return 0


# ------------------------------------------------------------------ conform / report (implement job)

def cmd_conform() -> int:
    cfg, cat = load_all()
    rec = gh.load("decision.json")
    sel = rec["select"]
    verify_ok = os.environ.get("VERIFY_OK") == "true"
    base = os.environ.get("AI_DIFF_BASE", "HEAD")
    diff = subprocess.run(["git", "diff", "--cached", base], capture_output=True, text=True, check=True).stdout
    answers = None
    if diff and len(diff) <= cfg["conform"]["max_diff_chars"]:
        try:
            answers = jev.ask(conform.state(rec["context"], diff, rec["compose"]["rules_by_id"]),
                              conform.questions(sel, cat), cfg["jev"]["model"])
        except jev.JevError as e:
            print(f"Jev conformance check unavailable: {e}", file=sys.stderr)
    result = conform.decide(sel, answers, cfg, len(diff), verify_ok)
    rec["conform"], rec["verify_ok"] = result, verify_ok
    gh.save("decision.json", rec)
    gh.set_outputs(ready=str(result["ready"]).lower(), empty=str(result["status"] == "empty").lower())
    gh.summary(f"## Conformance\n\n{report.decision_table(rec)}")
    return 0


def cmd_report() -> int:
    rec = gh.load("decision.json")
    summary = ""
    result_file = gh.work_dir() / "claude-result.json"
    if result_file.is_file():
        try:
            summary = gh.load("claude-result.json").get("result", "")
        except ValueError:
            pass
    out = gh.work_dir() / "pr-body.md"
    out.write_text(report.pr_body(rec, summary), encoding="utf-8")
    gh.set_outputs(body_file=str(out))
    return 0


# ------------------------------------------------------------------ eval / validate

def cmd_eval(path: str) -> int:
    cfg, cat = load_all()
    results = []
    for case in evals.load_cases(path):
        try:
            results.append(evals.run_case(case, cfg, cat))
        except jev.JevError as e:
            results.append({"id": case["id"], "status": f"jev error: {e}", "expected_handback": False})
    gh.save("eval-results.json", {"catalog_version": cat.version, "results": results})
    gh.summary(evals.report(results))
    return 0


def cmd_validate() -> int:
    problems = []
    try:
        cfg, cat = load_all()
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    problems += [f"missing instruction file: {m}" for m in catalog.missing_instruction_files(cat, ai_dir() / "catalog")]
    for lang, lc in cfg["lang"].items():
        if cat.kind_of(lc.get("default_structure", "")) != "structure":
            problems.append(f"lang.{lang}.default_structure is not a catalog structure")
    for e in cat.entries.values():
        unknown = set(e.languages) - set(cfg["lang"]) - {"any"}
        if unknown:
            problems.append(f"{e.id}: languages not in config: {sorted(unknown)}")
    tiers = cfg["route"]["tiers"]
    if [t["max_complexity"] for t in tiers] != sorted(t["max_complexity"] for t in tiers):
        problems.append("route.tiers must be in ascending max_complexity")
    if cfg["route"]["min_model_when_combined"] not in [t["model"] for t in tiers]:
        problems.append("route.min_model_when_combined is not a tier model")
    if cfg["select"]["default_error_style"] not in cat.error_styles:
        problems.append("select.default_error_style is not a catalog error_style")
    for p in problems:
        print(p, file=sys.stderr)
    print(f"catalog {cat.version}: {len(cat.entries)} entries, {len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_suggest(argv: list[str]) -> int:
    import argparse
    import json

    ap = argparse.ArgumentParser(prog="triage suggest", description="Refactoring suggestions from the catalog.")
    ap.add_argument("path", help="folder, file, or - to read a snippet from stdin")
    ap.add_argument("--lang", choices=["csharp", "typescript", "python"],
                    help="required for a snippet; for a folder, only analyse this language")
    ap.add_argument("--top", type=int, help="how many units to report (default from config)")
    ap.add_argument("--judge", action="store_true", help="ask Jev to confirm each suggestion")
    ap.add_argument("--include-tests", action="store_true", help="also analyse test files")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--smells", action="store_true", help="list the smells the analyzer knows and exit")
    args = ap.parse_args(argv)

    try:
        from . import suggest
        suggest.discover  # noqa: B018
        import tree_sitter  # noqa: F401
    except ImportError:
        print("triage suggest needs tree-sitter: pip install -r .ai/requirements-suggest.txt", file=sys.stderr)
        return 2
    if args.smells:
        print(suggest.smell_help())
        return 0

    cfg, cat = load_all()
    if args.path == "-":
        if not args.lang:
            print("a snippet from stdin needs --lang", file=sys.stderr)
            return 2
        paths, snippet = [], (args.lang, sys.stdin.buffer.read())
    else:
        target = Path(args.path)
        if not target.exists():
            print(f"no such file or folder: {target}", file=sys.stderr)
            return 2
        paths, snippet = suggest.discover(target, cfg, args.lang, args.include_tests), None
        if not paths:
            print("no C#, TypeScript or Python files found", file=sys.stderr)
            return 1

    units = suggest.analyze(paths, cfg, snippet)
    ask = None
    if args.judge:
        ask = lambda state, questions: jev.ask(state, questions, cfg["jev"]["model"])  # noqa: E731
    try:
        results = suggest.run(units, cat, cfg, args.top or cfg["suggest"]["top"], args.judge, ask)
    except jev.JevError as e:
        print(f"Jev unavailable ({e}); rerun without --judge for signal-only suggestions", file=sys.stderr)
        return 1
    n_files = len(paths) + (1 if snippet else 0)
    if args.json:
        print(json.dumps({"catalog_version": cat.version, "files": n_files, "units": len(units),
                          "results": results}, indent=2, ensure_ascii=False))
    else:
        print(suggest.render_text(results, n_files, len(units), args.judge), end="")
    return 0


def main(argv: list[str]) -> int:
    commands = {"run": cmd_run, "conform": cmd_conform, "report": cmd_report, "validate": cmd_validate}
    if argv[:1] == ["suggest"]:
        return cmd_suggest(argv[1:])
    if argv[:1] == ["eval"] and len(argv) == 2:
        return cmd_eval(argv[1])
    if len(argv) == 1 and argv[0] in commands:
        return commands[argv[0]]()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
