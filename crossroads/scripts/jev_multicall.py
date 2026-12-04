#!/usr/bin/env python3
"""Send one case's judge packet to Jev once plain and once per angle, and combine the angles (plan item 9).

For each case file (<repo>/.crossroads/cases/<id>.json) the judge packet is rebuilt the way judge_case builds it:
the stored proposals, the case's own order of proposals, and the unit's code read from git at the last commit
before the case was opened (or --at REV, or --at worktree). The smells' quotes are checked against their recorded
lines, so a unit that has since been refactored is noticed and skipped instead of judged as different code.

The packet goes to Jev once with the plain `pick` question and once per angle (risk, readability, tests). The
angle answers are combined by multicall.combine, and every verdict is read with judge.decide and the current
judge.min_margin. Nothing is written to the case or the decision log.

The keyless stand-in is the crossroads:blind-judge agent, which a script cannot start. For each case the packet is
written in the exact form the agent receives from judge_case (state, questions, answer_form), so a person can hand
it to the agent and pass its JSON reply back with --standin-answers; the stand-in is then read on the same packet
as Jev, which paired runs could not do (item 6 note).

  TYPESAFE_API_KEY=... python3 scripts/jev_multicall.py CASE.json [CASE.json ...] [--out DIR] [--angles ...]
  python3 scripts/jev_multicall.py --mock CASE.json     # offline, against jev.mock

Exit code 0 when the run finished (failed calls and skipped cases are data), 2 when it refused to run.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import _path  # noqa: F401
from crossroads import ground, jev, judge, multicall, store
from crossroads.config import load_config

DEFAULT_TIMEOUT = 60.0


class CaseError(Exception):
    pass


# ------------------------------------------------------------------ the packet

def project_of(case_path: Path) -> Path:
    """<project>/.crossroads/cases/<id>.json -> <project>."""
    if case_path.parent.name != "cases" or case_path.parent.parent.name != store.DIR:
        raise CaseError(f"{case_path} is not under <project>/{store.DIR}/cases/")
    return case_path.parent.parent.parent


def _git(project: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True)
    if result.returncode:
        raise CaseError(f"git {' '.join(args)}: {result.stderr.strip() or 'failed'}")
    return result.stdout


def read_unit_file(project: Path, case: dict, at: str) -> tuple[list[str], str]:
    """The lines of the case's file and where they came from: a commit, or the working tree."""
    if at == "worktree":
        path = project / case["file"]
        if not path.is_file():
            raise CaseError(f"{case['file']} is not in the working tree")
        return path.read_text(encoding="utf-8", errors="replace").split("\n"), "worktree"
    rev = at
    if at == "auto":
        rev = _git(project, "log", "-1", "--format=%H", f"--before={case['created']}", "HEAD").strip()
        if not rev:
            raise CaseError(f"no commit before {case['created']}")
    text = _git(project, "show", f"{rev}:{case['file']}")
    return text.split("\n"), rev


def quotes_on_their_lines(case: dict, lines: list[str]) -> tuple[int, int]:
    """How many of the case's smells still quote the line they were grounded on."""
    end = min(case["end"], len(lines))
    found = sum(1 for s in case["smells"] if ground.find_quote(s["quote"], lines, case["start"], end) == s["line"])
    return found, len(case["smells"])


def standin_packet(pkt: dict) -> dict:
    """What judge_case hands the blind-judge agent when no key is set."""
    return {"state": pkt["state"], "questions": pkt["questions"], "answer_form": judge.standin_form(pkt["questions"])}


# ------------------------------------------------------------------ one case

def _brief(verdict: dict | None) -> dict | None:
    if verdict is None:
        return None
    return {k: verdict.get(k) for k in ("pick", "p", "margin", "clear", "confidence", "same", "merged")}


def _margin(p: dict) -> float | None:
    ranked = sorted(p.values(), reverse=True)
    return round(ranked[0] - ranked[1], 3) if len(ranked) > 1 else None


def run_case(case_path: Path, ask, cfg: dict, *, angles: list[str], at: str, allow_stale: bool,
             decider: str, standin_answers: dict | None, standin_dir: Path) -> dict:
    case = json.loads(case_path.read_text(encoding="utf-8"))
    project = project_of(case_path)
    row: dict = {"case": case["id"], "case_file": str(case_path), "project": str(project), "file": case["file"],
                 "unit": case["unit"], "lang": case.get("lang")}
    original = case.get("verdict")
    if original:
        row["original"] = {**_brief(original), "decider": original.get("decider")}
        if original.get("margin") is None and original.get("calibrated"):
            row["original"]["margin"] = _margin(original["p"])
    row["chooser_pick"] = (case.get("choice") or {}).get("pick")
    proposals = case.get("proposals")
    if not proposals:
        return {**row, "skipped": "the case has no proposals (never judged)"}
    lines, source = read_unit_file(project, case, at)
    row["code_from"] = source
    found, total = quotes_on_their_lines(case, lines)
    row["quotes_on_their_lines"] = f"{found}/{total}"
    if found < total and not allow_stale:
        return {**row, "skipped": f"only {found} of {total} smell quotes are on their recorded lines in {source}; "
                                  "the code is not what was judged (try --at REV, or --allow-stale)"}
    end = min(case["end"], len(lines))
    pkt = judge.packet(case, proposals, ground.numbered(lines, case["start"], end))
    if not pkt["questions"]:
        return {**row, "skipped": "neither track proposes a change, so there is nothing to judge"}
    row["slots"] = pkt["slots"]

    sp = standin_dir / f"{case['id']}.packet.json"
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(standin_packet(pkt), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    row["standin_packet"] = str(sp)

    def call(questions: dict) -> tuple[dict | None, str]:
        try:
            return ask(pkt["state"], questions), ""
        except jev.DeciderError as error:
            return None, str(error) or "the Jev call failed"

    def read(answers: dict) -> dict:
        return _brief(judge.decide(pkt, answers, cfg["judge"], decider, True))

    plain, error = call(pkt["questions"])
    row["single"] = read(plain) if plain else {"error": error}
    per_angle: dict = {}
    angle_answers: dict = {}
    for angle in angles:
        answers, error = call(multicall.framed(pkt["questions"], angle))
        if answers:
            angle_answers[angle] = answers
            per_angle[angle] = read(answers)
        else:
            per_angle[angle] = {"error": error}
    row["angles"] = per_angle
    if len(angle_answers) >= 2:
        combined = multicall.combine(angle_answers)
        verdict = read(combined["answers"])
        row["combined"] = {**verdict, "weights": combined["weights"], "disagreement": combined["disagreement"],
                           "status": multicall.status(verdict["clear"], combined["disagreement"]["split"])}
    else:
        row["combined"] = {"error": f"only {len(angle_answers)} angle(s) answered; combining needs 2"}
    if plain:
        row["single"]["status"] = multicall.status(row["single"]["clear"], False)

    raw = (standin_answers or {}).get(case["id"])
    if raw is not None:
        answers, problems = judge.normalize_standin(raw, pkt["questions"])
        if problems:
            row["standin"] = {"error": "; ".join(problems)}
        else:
            row["standin"] = _brief(judge.decide(pkt, answers, cfg["judge"], "claude", False))
            if plain:
                row["standin"]["agrees_with_single"] = row["standin"]["pick"] == row["single"]["pick"]
    if row["chooser_pick"]:
        for key in ("single", "combined"):
            if "pick" in row[key]:
                row[key]["agrees_with_chooser"] = row[key]["pick"] == row["chooser_pick"]
    return row


# ------------------------------------------------------------------ summary

def summarize(rows: list[dict]) -> dict:
    judged = [r for r in rows if "single" in r and "pick" in r["single"]]
    both = [r for r in judged if "pick" in r.get("combined", {})]
    chosen = [r for r in both if r["chooser_pick"]]
    standin = [r for r in judged if "agrees_with_single" in r.get("standin", {})]
    return {
        "cases": len(rows), "skipped": sum(1 for r in rows if "skipped" in r), "judged": len(judged),
        "single_close": sum(1 for r in judged if not r["single"]["clear"]),
        "combined_close": sum(1 for r in both if not r["combined"]["clear"]),
        "combined_split": sum(1 for r in both if r["combined"]["disagreement"]["split"]),
        "combined_clear_but_split": sum(1 for r in both if r["combined"]["status"] == "clear_but_split"),
        "pick_changed": sum(1 for r in both if r["combined"]["pick"] != r["single"]["pick"]),
        "with_chooser": len(chosen),
        "single_agrees_with_chooser": sum(1 for r in chosen if r["single"].get("agrees_with_chooser")),
        "combined_agrees_with_chooser": sum(1 for r in chosen if r["combined"].get("agrees_with_chooser")),
        "standin_compared": len(standin),
        "standin_agrees_with_single": sum(1 for r in standin if r["standin"]["agrees_with_single"]),
    }


def _p(p: dict | None) -> str:
    return ", ".join(f"{k} {v:.2f}" for k, v in sorted((p or {}).items(), key=lambda kv: -kv[1]))


def _v(v: dict | None) -> str:
    if not v:
        return "-"
    if "error" in v:
        return f"FAILED {v['error']}"
    margin = "-" if v.get("margin") is None else f"{v['margin']:.2f}"
    return f"{v['pick']} ({_p(v['p'])}; margin {margin}, {v.get('status') or multicall.status(v.get('clear'), False)})"


def markdown(results: dict) -> str:
    s = results["summary"]
    out = [f"# Jev multi-call experiment ({results['mode']}, {results['ran_at']})", "",
           f"Model {results['model']}, angles {', '.join(results['angles'])}, min_margin {results['min_margin']}, "
           f"rule: {results['rule']}.", "",
           f"{s['judged']} of {s['cases']} cases judged ({s['skipped']} skipped). Close calls: single {s['single_close']}, "
           f"combined {s['combined_close']}. Angles split on {s['combined_split']}, of which {s['combined_clear_but_split']} "
           f"came out clear when combined. The combined pick differs from the single pick in {s['pick_changed']}. "
           f"Agreement with the chooser over {s['with_chooser']} chosen cases: single {s['single_agrees_with_chooser']}, "
           f"combined {s['combined_agrees_with_chooser']}. Stand-in on the same packet: {s['standin_agrees_with_single']} "
           f"of {s['standin_compared']} agree with the single call.", ""]
    for r in results["rows"]:
        out.append(f"## {r['case']} {r['file']}:{r['unit']}")
        out.append("")
        if "skipped" in r:
            out += [f"Skipped: {r['skipped']}", ""]
            continue
        out.append(f"- code from {r['code_from']}, quotes on their lines {r['quotes_on_their_lines']}, slots {r['slots']}")
        out.append(f"- original verdict: {_v(r.get('original'))}; chooser picked {r['chooser_pick'] or '-'}")
        out.append(f"- single call: {_v(r['single'])}")
        for angle, v in r["angles"].items():
            out.append(f"- angle {angle}: {_v(v)}")
        c = r["combined"]
        out.append(f"- combined: {_v(c)}")
        if "disagreement" in c:
            d = c["disagreement"]
            out.append(f"- disagreement: tops {d['tops']}, split {d['split']}, max spread {d['max_spread']:.2f}, weights {c['weights']}")
        if "standin" in r:
            out.append(f"- stand-in on this packet: {_v(r['standin'])}")
        out.append(f"- stand-in packet for crossroads:blind-judge: {r['standin_packet']}")
        out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------ entry point

def main(argv: list[str] | None = None, env: dict | None = None, ask=None) -> int:
    env = dict(os.environ) if env is None else env
    parser = argparse.ArgumentParser(
        prog="jev_multicall", description="Plan item 9: one judge packet, sent plain and once per angle, combined.",
        epilog="Needs TYPESAFE_API_KEY (and optionally TYPESAFE_BASE_URL) unless --mock is given. "
               f"Live requests: (1 + number of angles) per case, each retried up to `retries` times on 408, 429 or 5xx.")
    parser.add_argument("cases", nargs="+", help="case files, <repo>/.crossroads/cases/<id>.json")
    parser.add_argument("--mock", action="store_true", help="answer from jev.mock instead of the network")
    parser.add_argument("--angles", nargs="+", choices=list(multicall.ANGLES), default=list(multicall.ANGLES))
    parser.add_argument("--at", default="auto",
                        help="where the unit's code comes from: auto (last commit before the case was opened, the default), "
                             "worktree, or a git revision")
    parser.add_argument("--allow-stale", action="store_true", help="judge even when the smell quotes are off their lines")
    parser.add_argument("--standin-answers", help="JSON file {case_id: answers} with the blind-judge agent's replies")
    parser.add_argument("--out", help="output folder (default: <project>/.crossroads/jev-multicall/<UTC time>/, git-ignored)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help=f"seconds per attempt (default {DEFAULT_TIMEOUT:g})")
    args = parser.parse_args(argv)

    cfg = load_config(None, env)
    jev_cfg = {**cfg["jev"], "timeout_s": args.timeout}
    key = env.get("TYPESAFE_API_KEY", "").strip()
    base = env.get("TYPESAFE_BASE_URL", "").strip()
    mode = "mock" if args.mock else "live"
    if ask is None:
        if args.mock:
            def ask(state, questions):
                return jev.mock(questions)
        elif not key:
            sys.stderr.write("jev_multicall: TYPESAFE_API_KEY is not set. Export it, or pass --mock for an offline run.\n")
            return 2
        else:
            def ask(state, questions):
                fitted, _ = jev.fit_state(state, jev_cfg["max_state_chars"])
                return jev.ask(fitted, questions, key=key, cfg=jev_cfg, base_url=base)
    standin_answers = None
    if args.standin_answers:
        try:
            standin_answers = json.loads(Path(args.standin_answers).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            sys.stderr.write(f"jev_multicall: --standin-answers: {error}\n")
            return 2

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = Path(args.out) if args.out else store.project_root(env) / store.DIR / "jev-multicall" / stamp
    rows = []
    for name in args.cases:
        path = Path(name).expanduser().resolve()
        try:
            rows.append(run_case(path, ask, cfg, angles=args.angles, at=args.at, allow_stale=args.allow_stale,
                                 decider="mock" if args.mock else "jev", standin_answers=standin_answers,
                                 standin_dir=out / "standin"))
        except (CaseError, OSError, json.JSONDecodeError, KeyError) as error:
            rows.append({"case": path.stem, "case_file": str(path), "file": "?", "unit": "?", "skipped": f"{type(error).__name__}: {error}"})
    results = {"experiment": "several Jev calls on one packet (plan item 9)", "ran_at": stamp, "mode": mode,
               "model": jev_cfg["model"], "angles": args.angles, "min_margin": cfg["judge"]["min_margin"],
               "rule": "confidence-weighted mean of pick probabilities over the angles", "at": args.at,
               "summary": summarize(rows), "rows": rows}
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    text = markdown(results)
    (out / "report.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"Written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
