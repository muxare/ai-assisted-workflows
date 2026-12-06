"""The four calls a chooser makes: open_case, judge_case, choose, close_case. Plus the vocabulary, the log and a self-check.

Shell: this module reads files, calls the decider and writes the case and the log. Every rule it applies
lives in a pure module (ground, tracks, judge, card, stats).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import __version__, announce, card, ground, jev, judge, measure, stats, store, tracks
from .config import ConfigError, load_catalog, load_config

Fail = (ConfigError, store.StoreError, judge.JudgeError)


def _fail(message: str, **extra) -> dict:
    return {"status": "error", "error": message, **extra}


def _decider(cfg: dict, env: dict):
    """(name, ask) where ask(state, questions) returns wire answers. ask is None when a model must stand in."""
    mock = env.get("CROSSROADS_MOCK", "").strip()
    if mock:
        scripted = None
        if mock not in ("1", "true"):
            try:
                scripted = json.loads(Path(mock).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                raise ConfigError(f"CROSSROADS_MOCK={mock}: {error}") from error
        return "mock", lambda state, questions: jev.mock(questions, scripted)
    key = env.get("TYPESAFE_API_KEY", "").strip()
    if cfg["decider"] == "claude" or (cfg["decider"] == "auto" and not key):
        return "claude", None
    if not key:
        raise ConfigError("decider is set to jev but TYPESAFE_API_KEY is not set")
    base = env.get("TYPESAFE_BASE_URL", "").strip()

    def ask(state: dict, questions: dict) -> dict:
        fitted, _ = jev.fit_state(state, cfg["jev"]["max_state_chars"])
        return jev.ask(fitted, questions, key=key, cfg=cfg["jev"], base_url=base)

    return "jev", ask


def _setup(env: dict | None):
    env = dict(os.environ) if env is None else env
    project = store.project_root(env)
    cfg = load_config(project, env)
    return env, project, cfg


def _unit_range(args: dict, path: Path, text: str) -> tuple[int, int] | str:
    start, end = args.get("start_line"), args.get("end_line")
    total = text.count("\n") + 1
    if start is None or end is None:
        unit = measure.find(measure.units(path.name, text), str(args.get("unit", "")))
        if unit is None:
            return "give start_line and end_line: the unit could not be located by name in this file"
        return unit.start, unit.end
    if not (isinstance(start, int) and isinstance(end, int)) or not 1 <= start <= end <= total:
        return f"start_line and end_line must satisfy 1 <= start <= end <= {total}"
    return start, end


def open_case(args: dict, env: dict | None = None) -> dict:
    """Ground the observed smells, pick the catalog entry, and return a brief for each track."""
    try:
        env, project, cfg = _setup(env)
        catalog = load_catalog(cfg, project)
        path = store.resolve_file(project, str(args.get("file", "")))
        text = path.read_text(encoding="utf-8", errors="replace")
        span = _unit_range(args, path, text)
        if isinstance(span, str):
            return _fail(span)
        start, end = span
        limits = cfg["limits"]
        if end - start + 1 > limits["max_unit_lines"]:
            return _fail(f"the unit is {end - start + 1} lines; the limit is {limits['max_unit_lines']}. Point at one function inside it.")
        lines = text.split("\n")
        rel = path.relative_to(project).as_posix()
        lang = ground.language(rel)
        observed = args.get("smells")
        if not isinstance(observed, list) or not observed:
            return _fail("smells must be a non-empty list of {id, quote, note}", vocabulary=vocabulary(catalog, lang))
        grounded, dropped = ground.ground(observed, lines, start, end, catalog, limits, lang)
        if not grounded:
            return {"status": "nothing_grounded", "file": rel, "dropped": dropped,
                    "next": "No observed smell could be verified against the file. Tell the user; do not open a case."}
        stamp = store.now()
        case = {
            "id": store.new_case_id(stamp, rel, str(args.get("unit", ""))),
            "created": stamp, "version": __version__, "catalog_version": catalog.version or None, "file": rel,
            "unit": str(args.get("unit") or f"lines {start}-{end}")[:120],
            "start": start, "end": end, "lang": lang,
            "task": ground.norm(str(args.get("task") or ""))[:300],
            "smells": grounded, "dropped": dropped,
        }
        cands = tracks.candidates(grounded, catalog, case["lang"])
        name, ask = _decider(cfg, env)
        answer = None
        note = ""
        asked = ""
        if cands and ask:
            state = {"language": case["lang"], "unit": case["unit"], "task_in_progress": case["task"] or "none stated",
                     "code": ground.numbered(lines, start, end),
                     "smells": [{"smell": s["id"], "meaning": s["cue"], "quote": s["quote"]} for s in grounded]}
            try:
                answer = ask(state, tracks.pick_question(cands, catalog)).get("entry")
            except jev.DeciderError as error:
                note = str(error) or "the Jev call failed"
            asked = announce.jev_entry(case["unit"], [c["entry"] for c in cands], name, failed=bool(note))
        pick = tracks.decide_pick(cands, answer, catalog, cfg["judge"]["min_margin"])
        if pick["picked_by"] == "jev" and name == "mock":
            pick["picked_by"] = "mock"
        if note:
            pick["decider_error"] = note
        case["catalog"] = pick
        store.save_case(project, case)
        entry = catalog.entries.get(pick["entry"]) if pick["entry"] else None
        briefs = {"open": tracks.brief_open(case),
                  "catalog": tracks.brief_catalog(case, entry.card, entry.title) if entry else None}
        return {
            "status": "open", "case_id": case["id"], **({"asked": asked} if asked else {}),
            "file": rel, "unit": case["unit"],
            "lines": [start, end], "smells": grounded, "dropped": dropped, "catalog": pick,
            "chooser": cfg["chooser"], "briefs": briefs,
            "next": ("Give briefs.open to the open-track agent and briefs.catalog to the by-the-book agent, in parallel, "
                     "each verbatim and without mentioning the other. Then call judge_case with both results."
                     if entry else
                     "No catalog entry applies. Give briefs.open to the open-track agent, then call judge_case with its result."),
        }
    except Fail as error:
        return _fail(str(error))


def vocabulary(catalog, lang: str | None = None) -> list[dict]:
    """The smell ids an observer may report: every one, or only those offered for `lang`."""
    return [{"id": s.id, "cue": s.cue, **({"languages": list(s.languages)} if s.languages else {})}
            for s in catalog.smells.values() if lang is None or s.offered(lang)]


def smell_vocabulary(args: dict | None = None, env: dict | None = None) -> dict:
    """The vocabulary with its cues, from the catalog this repository loads; only the smells for `file`'s language when given."""
    try:
        env, project, cfg = _setup(env)
        catalog = load_catalog(cfg, project)
        file = str((args or {}).get("file") or "")
        lang = ground.language(file) if file else None
        return {"status": "ok", "catalog_version": catalog.version or None, "language": lang,
                "smells": vocabulary(catalog, lang),
                "other": "other:<kebab-name> names a smell outside this list; it reaches the open track only, "
                         "as does a smell marked for other languages than the unit's."}
    except Fail as error:
        return _fail(str(error))
    except OSError as error:
        return _fail(f"the catalog could not be loaded: {error}")


def judge_case(args: dict, env: dict | None = None) -> dict:
    """Validate the proposals, have the decider judge them blind, and return the decision card."""
    try:
        env, project, cfg = _setup(env)
        case = store.load_case(project, str(args.get("case_id", "")))
        if case.get("choice"):
            return _fail(f"case {case['id']} already has a choice ({case['choice']['pick']})")
        if "proposals" not in case or args.get("open_proposal") is not None or args.get("catalog_proposal") is not None:
            errors: list[str] = []
            proposals: dict = {}
            for track in ("open", "catalog"):
                raw = args.get(f"{track}_proposal")
                if raw is None:
                    continue
                proposals[track], problems = tracks.validate_proposal(raw, track)
                errors += problems
            if "open" not in proposals:
                errors.append("open_proposal is required")
            if case["catalog"]["entry"] and "catalog" not in proposals:
                errors.append(f"catalog_proposal is required: the catalog track picked {case['catalog']['entry']}")
            if not case["catalog"]["entry"] and "catalog" in proposals:
                errors.append("catalog_proposal given, but the catalog track picked no entry for this case")
            if errors:
                return _fail("proposals rejected", problems=errors, form=tracks.PROPOSAL_FORM)
            case["proposals"] = proposals
            case["independent"] = bool(args.get("independent", True))
        proposals = case["proposals"]
        path = store.resolve_file(project, case["file"])
        lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
        end = min(case["end"], len(lines))
        pkt = judge.packet(case, proposals, ground.numbered(lines, case["start"], end))
        name, ask = _decider(cfg, env)
        answers = None
        calibrated = name in ("jev", "mock")
        jev_error = ""
        asked = ""
        if pkt["questions"]:
            if args.get("answers") is not None:
                answers, problems = judge.normalize_standin(args["answers"], pkt["questions"])
                if problems:
                    return _fail("answers rejected", problems=problems, form=judge.standin_form(pkt["questions"]))
                name, calibrated = "claude", False
            elif ask:
                try:
                    answers = ask(pkt["state"], pkt["questions"])
                except jev.DeciderError as error:
                    jev_error = str(error) or "the Jev call failed"
                asked = announce.jev_judge(case["unit"], len(pkt["slots"]), name, failed=bool(jev_error))
            if answers is None:
                store.save_case(project, case)
                return {
                    "status": "needs_answers", "case_id": case["id"], **({"asked": asked} if asked else {}),
                    "reason": jev_error or "no TYPESAFE_API_KEY, so a model stands in for Jev",
                    "packet": {"state": pkt["state"], "questions": pkt["questions"],
                               "answer_form": judge.standin_form(pkt["questions"])},
                    "next": ("Give packet to the blind-judge agent verbatim. Do not tell it which proposal came from which track. "
                             "Then call judge_case again with case_id and its answers."),
                }
        verdict = judge.decide(pkt, answers, cfg["judge"], name, calibrated)
        opts = card.options(case, proposals, verdict)
        case.update({"slots": pkt["slots"], "verdict": verdict, "options": opts})
        store.save_case(project, case)
        return {
            "status": "judged", "case_id": case["id"], **({"asked": asked} if asked else {}), "verdict": verdict, "options": opts,
            "card": card.render(case, proposals, verdict), "chooser": cfg["chooser"],
            "next": ("Show the card as it is. Then let the chooser pick one option id and call choose. Change no code before that. "
                     "If a person picks an option with overrides_clear_verdict, ask them for an optional one-line reason first."),
        }
    except Fail as error:
        return _fail(str(error))


def choose(args: dict, env: dict | None = None) -> dict:
    """Record who chose what and why, and return the brief for carrying it out."""
    try:
        env, project, cfg = _setup(env)
        case = store.load_case(project, str(args.get("case_id", "")))
        if "options" not in case:
            return _fail("this case has not been judged yet; call judge_case first")
        if case.get("choice"):
            return _fail(f"case {case['id']} already has a choice ({case['choice']['pick']})")
        option = next((o for o in case["options"] if o["id"] == args.get("pick")), None)
        if option is None:
            return _fail("pick must be one of: " + ", ".join(o["id"] for o in case["options"]))
        by = args.get("by")
        if by not in ("human", "agent"):
            return _fail('by must be "human" or "agent"')
        reason = ground.norm(str(args.get("reason") or ""))[:400]
        if by == "agent" and len(reason) < 12:
            return _fail("an agent that chooses must give its reason in a sentence")
        verdict = case["verdict"]
        track = option["track"]
        proposals = case["proposals"]
        stamp = store.now()
        case["choice"] = {"pick": track, "option": option["id"], "by": by, "reason": reason, "at": stamp}
        store.save_case(project, case)
        store.append_log(project, {
            "type": "decision", "ts": stamp, "case": case["id"], "catalog_version": case.get("catalog_version"),
            "file": case["file"], "unit": case["unit"],
            "lang": case["lang"], "smells": [s["id"] for s in case["smells"]],
            "catalog_entry": case["catalog"]["entry"], "catalog_picked_by": case["catalog"]["picked_by"],
            "catalog_p": case["catalog"].get("p"), "catalog_pick_close": case["catalog"].get("close"),
            "open_action": proposals["open"]["action"], "open_technique": proposals["open"]["technique"],
            "independent": case.get("independent", True),
            "decider": verdict["decider"], "calibrated": verdict["calibrated"], "order": verdict["order"],
            "verdict": verdict["pick"], "p": verdict["p"], "confidence": verdict["confidence"],
            "margin": verdict.get("margin"), "clear": verdict["clear"], "same": verdict["same"], "merged": verdict["merged"], "scores": verdict["scores"],
            "pick": track, "by": by, "reason": reason,
            "followed_verdict": card.follows_verdict(track, verdict),
            "overrode_clear_verdict": card.overrides_clear_verdict(track, verdict),
        })
        if track == "leave":
            return {"status": "closed", "case_id": case["id"], "pick": "leave",
                    "next": "Nothing to change. Tell the chooser it is recorded and carry on with the task."}
        return {"status": "chosen", "case_id": case["id"], "pick": track,
                "brief": card.apply_brief(case, option, proposals[track]),
                "next": "Carry out the brief, run the tests, then call close_case."}
    except Fail as error:
        return _fail(str(error))


def close_case(args: dict, env: dict | None = None) -> dict:
    """Record how the chosen change went."""
    try:
        env, project, cfg = _setup(env)
        case = store.load_case(project, str(args.get("case_id", "")))
        if not case.get("choice"):
            return _fail("this case has no choice yet; call choose first")
        if case.get("outcome"):
            return _fail(f"case {case['id']} is already closed ({case['outcome']['outcome']})")
        outcome, tests = args.get("outcome"), args.get("tests")
        if outcome not in ("applied", "reverted", "abandoned"):
            return _fail('outcome must be "applied", "reverted" or "abandoned"')
        if tests not in ("pass", "fail", "none"):
            return _fail('tests must be "pass", "fail" or "none"')
        stamp = store.now()
        record = {"outcome": outcome, "tests": tests, "note": ground.norm(str(args.get("note") or ""))[:400], "at": stamp}
        case["outcome"] = record
        store.save_case(project, case)
        store.append_log(project, {"type": "outcome", "ts": stamp, "case": case["id"], **{k: record[k] for k in ("outcome", "tests", "note")}})
        return {"status": "closed", "case_id": case["id"], **record}
    except Fail as error:
        return _fail(str(error))


def decision_log(args: dict | None = None, env: dict | None = None) -> dict:
    try:
        env, project, cfg = _setup(env)
        records = store.read_log(project)
        summary = stats.summarize(records)
        last = int((args or {}).get("last", 5) or 0)
        recent = [r for r in records if r.get("type") == "decision"][-last:] if last > 0 else []
        return {"status": "ok", "project": str(project), "summary": summary, "text": stats.render(summary),
                "recent": [{k: r.get(k) for k in ("ts", "file", "unit", "verdict", "pick", "by", "reason")} for r in recent]}
    except Fail as error:
        return _fail(str(error))


def doctor(env: dict | None = None) -> dict:
    """What works and what does not, without changing anything."""
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": ok, "detail": detail})

    check("python", sys.version_info >= (3, 11), sys.version.split()[0] + " (3.11 or later is required)")
    try:
        env, project, cfg = _setup(env)
        check("project", True, str(project))
        catalog = load_catalog(cfg, project)
        check("catalog", True, f"{len(catalog.smells)} smells, {len(catalog.entries)} entries, version "
                               f"{catalog.version or 'not set'}, from {catalog.source}")
        name, ask = _decider(cfg, env)
        detail = {"jev": f"Jev ({cfg['jev']['model']}) with TYPESAFE_API_KEY",
                  "mock": "CROSSROADS_MOCK is set: answers are scripted, not judged",
                  "claude": "no TYPESAFE_API_KEY: the blind-judge agent stands in, without probabilities"}[name]
        check("decider", True, detail)
        check("chooser", True, cfg["chooser"])
        check("nudge", True, cfg["nudge"]["mode"])
    except Fail as error:
        check("setup", False, str(error))
    return {"status": "ok" if all(c["ok"] for c in checks) else "error", "version": __version__, "checks": checks}
