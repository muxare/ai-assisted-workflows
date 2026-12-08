"""The night run: which unit to take next, what the session is told, and what a draft pull request says. Pure.

The shell around it (git, gh, claude, the ledger and the lock) is scripts/night.py.
"""
from __future__ import annotations

import fnmatch
import re
from datetime import datetime, timedelta

from . import card, measure

BRANCH_PREFIX = "night/crossroads-"
DRY_PREFIX = "night-dry/crossroads-"   # a dry run's branch never collides with the live run that follows it
CI_PATTERNS = (".github/*", ".gitlab-ci.yml", ".circleci/*", "azure-pipelines.yml", ".husky/*", "Jenkinsfile",
               ".crossroads/*")
TITLE_MAX = 72


def slug(text: str, limit: int = 40) -> str:
    cut = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit].rstrip("-")
    return cut or "unit"


def unit_key(file: str, unit: str) -> str:
    return f"{file}::{unit}"


def branch_name(file: str, unit: str, dry_run: bool = False) -> str:
    stem = file.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return (DRY_PREFIX if dry_run else BRANCH_PREFIX) + slug(f"{stem}-{unit}")


def night_of(moment: datetime) -> str:
    """The night a moment belongs to, named by the evening it started: 03:00 on 9 December is the night of 8 December."""
    return (moment - timedelta(hours=12)).date().isoformat()


def decided_units(records: list[dict], now: datetime, cooldown_days: int) -> set[str]:
    """Units with a decision in the record within the cooldown. A unit left as it is counts too: someone looked."""
    since = now - timedelta(days=cooldown_days)
    out = set()
    for record in records:
        if record.get("type") != "decision" or not record.get("file") or not record.get("unit"):
            continue
        try:
            at = datetime.strptime(record.get("ts", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=now.tzinfo)
        except ValueError:
            at = now
        if at >= since:
            out.add(unit_key(record["file"], record["unit"]))
    return out


def candidates(hotspots: list[dict], units_by_file: dict[str, list[measure.Unit]], thresholds: dict,
               skip_units: set[str], skip_files: set[str], languages: list[str] | None = None,
               max_lines: int | None = None) -> list[dict]:
    """Hot units in hotspot files, best first.

    Files are taken in hotspot rank, the languages interleaved (every language's first file, then every second);
    within a file the units go by cognitive complexity. Test files never appear, since the survey keeps them out of
    the hotspots. A unit whose name `measure.find` cannot resolve back to it is left out, because the skill would
    not find it either, and so is a unit longer than `max_lines`, which `open_case` would refuse.
    """
    rows = [row for row in hotspots if not languages or row["lang"] in languages]
    rows.sort(key=lambda row: (row["rank"], -row["score"], row["path"]))
    out = []
    for row in rows:
        if row["path"] in skip_files:
            continue
        found = units_by_file.get(row["path"], [])
        hot = [u for u in found if measure.is_hot(u, thresholds) and measure.find(found, u.name) == u
               and (max_lines is None or u.lines <= max_lines)]
        for unit in sorted(hot, key=lambda u: (-u.cognitive, -u.nesting, u.start)):
            if unit_key(row["path"], unit.name) in skip_units:
                continue
            out.append({"file": row["path"], "unit": unit.name, "start": unit.start, "end": unit.end,
                        "cognitive": unit.cognitive, "nesting": unit.nesting, "lines": unit.lines,
                        "lang": row["lang"], "hotspot_rank": row["rank"], "churn": row["churn"]})
    return out


def prompt(file: str, unit: str) -> str:
    return f"/crossroads:smell {file}:{unit} --chooser agent"


def system_note(test_command: str, checks: list[str] | tuple = ()) -> str:
    extra = [c for c in checks if c != test_command]
    more = (" Before you call close_case, also run " + ", ".join(f"`{c}`" for c in extra) +
            "; the runner repeats them and rejects the change if one fails, so close as applied only when they pass."
            if extra else "")
    return (
        "You are running unattended in the crossroads night run. Nobody can be asked anything: never use "
        "AskUserQuestion, and choose as the agent chooser, giving your reason. The project's test command is "
        f"`{test_command}`; run exactly that command whenever the skill says to run the tests.{more} Change only the "
        "files the chosen proposal lists. Do not run git, do not commit, push, create branches or open pull requests: "
        "the runner does that after checking your work. Do not start a second case. If you see no smell, say so and stop."
    )


def allowed_tools(test_command: str, checks: list[str] | tuple = ()) -> list[str]:
    commands = [test_command] + [c for c in checks if c != test_command]
    return ["Read", "Grep", "Glob", "Edit", "Write", "Agent", "mcp__plugin_crossroads_core__*",
            *(rule for c in commands for rule in (f"Bash({c})", f"Bash({c} *)"))]


def forbidden_changes(paths: list[str]) -> list[str]:
    """Changed paths the night run may not put in a pull request."""
    return [p for p in paths if any(fnmatch.fnmatch(p, pattern) or p == pattern.rstrip("/*") for pattern in CI_PATTERNS)]


def result_of(case: dict | None) -> tuple[str, str]:
    """(status, reason) for a case after the session: pr-ready, leave, failed, or no-case when none was opened."""
    if case is None:
        return "no-case", "the session opened no case"
    choice = case.get("choice")
    if not choice:
        return "failed", "the case was never chosen"
    if choice.get("pick") == "leave":
        return "leave", choice.get("reason") or "left as it is"
    outcome = case.get("outcome")
    if not outcome:
        return "failed", "the case was chosen but never closed"
    if outcome.get("outcome") != "applied":
        return "failed", f"closed as {outcome.get('outcome')} with tests {outcome.get('tests')}"
    if outcome.get("tests") != "pass":
        return "failed", f"applied with tests {outcome.get('tests')}"
    return "pr-ready", ""


def _chosen(case: dict) -> dict:
    track = case.get("choice", {}).get("pick")
    proposals = case.get("proposals") or {}
    if track in ("catalog", "open"):
        return proposals.get(track) or {}
    if track == "agreed":
        return proposals.get("open") or proposals.get("catalog") or {}
    return {}


def title(case: dict) -> str:
    stem = case["file"].rsplit("/", 1)[-1].rsplit(".", 1)[0]
    text = f"refactor({stem}): {_chosen(case).get('title') or case['unit']}"
    if len(text) <= TITLE_MAX:
        return text
    cut = text[:TITLE_MAX - 1]
    return (cut.rsplit(" ", 1)[0] if " " in cut[len(stem) + 12:] else cut).rstrip(" ,;:") + "…"


def tail(text: str, lines: int = 60) -> str:
    return "\n".join(text.rstrip().splitlines()[-lines:])


def commit_message(case: dict) -> str:
    choice = case.get("choice", {})
    return (f"{title(case)}\n\nCrossroads night run, case {case['id']}: the {choice.get('pick')} proposal for "
            f"`{case['unit']}` in {case['file']}, chosen by the agent.\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n")


def pr_body(case: dict, pick: dict, test_command: str, test_exit: int, test_output: str, session: dict,
            checks: list[tuple[str, int, str]] | None = None) -> str:
    """`checks` is (command, exit code, output) for every command the runner ran; without it, the test command alone."""
    checks = checks or [(test_command, test_exit, test_output)]
    choice = case.get("choice", {})
    outcome = case.get("outcome", {})
    cost = session.get("total_cost_usd")
    spent = f", cost ${cost:.2f}" if isinstance(cost, (int, float)) else ""
    lines = [
        f"The crossroads night run picked `{case['unit']}` in {case['file']}: hotspot {pick['hotspot_rank']} for "
        f"{pick['lang']} ({pick['churn']} changes in the survey window), cognitive complexity {pick['cognitive']}, "
        f"nesting {pick['nesting']}, {pick['lines']} lines.",
        "",
        f"**Chosen by the agent:** `{choice.get('pick')}`. {choice.get('reason') or 'No reason given.'}",
        "",
        f"**Outcome:** {outcome.get('outcome')}, tests {outcome.get('tests')}. {outcome.get('note', '')}".rstrip(),
        "",
        card.render(case, case.get("proposals") or {}, case.get("verdict") or {}),
        "",
        "### Verification by the runner",
        "",
        *(line for command, code, output in checks for line in (
            f"`{command}` exited with {code}. The last lines:", "", "```", tail(output, 30), "```", "")),
        f"Case `{case['id']}`; session `{session.get('session_id', 'unknown')}`{spent}. The case file and the "
        "decision are in the night ledger, not in `.crossroads/decisions.jsonl`.",
        "",
        "Opened by the crossroads night run. Review before merging; close the pull request to reject the decision.",
        "",
        "🤖 Generated with [Claude Code](https://claude.com/claude-code)",
    ]
    return "\n".join(lines)


def log_row(entry: dict) -> str:
    unit = f"`{entry.get('unit', '')}` in {entry.get('file', '')}" if entry.get("unit") else "none"
    return (f"| {entry['ts']} | {unit} | {entry['status']} | {entry.get('reason', '').replace('|', '/')} "
            f"| {entry.get('pr') or entry.get('branch') or ''} |")
