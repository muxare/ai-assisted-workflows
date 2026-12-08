#!/usr/bin/env python3
"""The crossroads night run: one smell an hour, decided and carried out by `claude -p`, offered as a draft pull request.

  night.py next-unit [--repo PATH] [--all]        # the unit a run would take now, read-only
  night.py run --config FILE [--repo NAME] [--dry-run]
  night.py launchd --config FILE                  # print a launchd agent that runs every hour from 01:05 to 06:05

`run` makes a worktree from the default branch, picks a unit, starts claude with /crossroads:smell and the agent
chooser, checks the result itself, and opens a draft pull request when everything passed. It never merges and never
pushes anything but its own night/crossroads-* branch. `--dry-run` does everything locally, the commit included, and
pushes nothing. Plan item 11 in docs/crossroads-plan.md says why it works this way.

Exit code 0 when the run ended as planned (a pull request, a leave, nothing to do), 1 when it failed, 2 on bad config.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import _path  # noqa: F401
from crossroads import measure, night, survey
from crossroads.config import load_config

DEFAULTS = {"home": "~/.crossroads/night", "budget_usd": 5.0, "max_turns": 200, "timeout_min": 50,
            "max_failures_in_a_row": 2, "cooldown_days": 90, "keep_days": 3, "lock_stale_hours": 3}
REPO_DEFAULTS = {"setup_command": "", "check_commands": [], "max_open_prs": 3, "max_per_night": 3, "languages": []}


class ConfigProblem(Exception):
    pass


# ------------------------------------------------------------------ small shell helpers

def sh(args: list[str], cwd: Path, check: bool = True, env: dict | None = None, timeout: int | None = None) -> str:
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=env, timeout=timeout)
    if check and done.returncode != 0:
        raise RuntimeError(f"{' '.join(args[:3])} failed ({done.returncode}): {(done.stderr or done.stdout).strip()[-800:]}")
    return done.stdout


def shell(command: str, cwd: Path, env: dict, timeout: int = 1800) -> tuple[int, str]:
    done = subprocess.run(["/bin/sh", "-c", command], cwd=cwd, capture_output=True, text=True, env=env, timeout=timeout)
    return done.returncode, (done.stdout + done.stderr)


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ config

def load(path: str) -> dict:
    file = Path(path).expanduser()
    if not file.is_file():
        raise ConfigProblem(f"{file} does not exist; copy night.example.toml from the plugin and edit it")
    try:
        raw = tomllib.loads(file.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ConfigProblem(f"{file}: {error}") from error
    cfg = {**DEFAULTS, **{k: v for k, v in raw.items() if k != "repos"}}
    cfg["home"] = Path(cfg["home"]).expanduser()
    repos = []
    for entry in raw.get("repos", []):
        repo = {**REPO_DEFAULTS, **entry}
        if not repo.get("path") or not repo.get("test_command"):
            raise ConfigProblem("every [[repos]] entry needs path and test_command")
        repo["path"] = Path(repo["path"]).expanduser().resolve()
        repo["name"] = repo.get("name") or repo["path"].name
        repo["checks"] = list(dict.fromkeys([*repo["check_commands"], repo["test_command"]]))
        repos.append(repo)
    if not repos:
        raise ConfigProblem("no [[repos]] entries: the night run is switched off")
    cfg["repos"] = repos
    return cfg


# ------------------------------------------------------------------ choosing a unit

def pick_units(worktree: Path, skip_units: set[str], skip_files: set[str], languages: list[str]) -> list[dict]:
    cfg = load_config(worktree)
    facts = survey.facts(worktree, cfg, write=False)
    hotspots = facts["L2"]["hotspots"]
    units_by_file = {}
    for row in hotspots:
        text = (worktree / row["path"]).read_text(encoding="utf-8", errors="replace")
        units_by_file[row["path"]] = measure.units(row["path"], text)
    return night.candidates(hotspots, units_by_file, cfg["nudge"], skip_units, skip_files, languages,
                            cfg["limits"]["max_unit_lines"])


def skip_sets(repo_record: list[dict], ledger: list[dict], open_heads: set[str], cooldown_days: int,
              dry_run: bool = False) -> tuple[set, set]:
    """Units and files to leave alone. A live run ignores dry runs, so the unit a dry run tried stays open to it."""
    now = datetime.now(timezone.utc)
    units = night.decided_units(repo_record, now, cooldown_days)
    units |= {night.unit_key(e["file"], e["unit"]) for e in ledger
              if e.get("file") and e.get("unit") and (dry_run or not e.get("dry_run"))}
    files = {e["file"] for e in ledger if e.get("branch") in open_heads and e.get("file")}
    return units, files


def cmd_next_unit(args) -> int:
    project = Path(args.repo).expanduser().resolve()
    found = pick_units(project, night.decided_units(read_jsonl(project / ".crossroads" / "decisions.jsonl"),
                                                    datetime.now(timezone.utc), DEFAULTS["cooldown_days"]), set(), [])
    if not found:
        print("no hot unit left in the hotspot files")
        return 0
    for row in found if args.all else found[:1]:
        print(f"{row['file']}:{row['unit']}  lines {row['start']}-{row['end']}  cognitive {row['cognitive']}  "
              f"nesting {row['nesting']}  hotspot {row['lang']} #{row['hotspot_rank']}  -> {night.branch_name(row['file'], row['unit'])}")
    return 0


# ------------------------------------------------------------------ the run

class Run:
    def __init__(self, cfg: dict, repo: dict, dry_run: bool):
        self.cfg, self.repo, self.dry = cfg, repo, dry_run
        self.home = cfg["home"] / repo["name"]
        for sub in ("cases", "runs", "work"):
            (self.home / sub).mkdir(parents=True, exist_ok=True)
        self.ledger_file = self.home / "ledger.jsonl"
        self.log_file = self.home / "runs" / f"{night.night_of(datetime.now().astimezone())}.md"
        self.env = {**os.environ, "CROSSROADS_CHOOSER": "agent", "CROSSROADS_NUDGE": "off", "CROSSROADS_ANNOUNCE": "off"}
        self.worktree: Path | None = None
        self.branch = ""

    def say(self, text: str) -> None:
        line = f"{utc()} {self.repo['name']}: {text}"
        print(line, flush=True)
        with (self.home / "runner.log").open("a", encoding="utf-8") as out:
            out.write(line + "\n")

    def record(self, **entry) -> dict:
        entry = {"ts": utc(), "night": night.night_of(datetime.now().astimezone()), "dry_run": self.dry, **entry}
        with self.ledger_file.open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry) + "\n")
        fresh = not self.log_file.exists()
        with self.log_file.open("a", encoding="utf-8") as out:
            if fresh:
                out.write(f"# Crossroads night run, {self.repo['name']}, night of {entry['night']}\n\n"
                          "| Time | Unit | Status | Reason | PR or branch |\n|---|---|---|---|---|\n")
            out.write(night.log_row(entry) + "\n")
        self.say(f"{entry['status']}: {entry.get('reason', '')} {entry.get('pr', '')}".rstrip())
        return entry

    # -- guards

    def lock(self) -> bool:
        lock = self.home / "lock"
        if lock.exists() and time.time() - lock.stat().st_mtime < self.cfg["lock_stale_hours"] * 3600:
            self.say(f"another run holds {lock}; stopping")
            return False
        lock.write_text(f"{os.getpid()} {utc()}\n", encoding="utf-8")
        return True

    def unlock(self) -> None:
        (self.home / "lock").unlink(missing_ok=True)

    def prune(self, path: Path) -> None:
        cutoff = time.time() - self.cfg["keep_days"] * 86400
        for old in (self.home / "work").iterdir():
            if old.is_dir() and old.stat().st_mtime < cutoff:
                sh(["git", "worktree", "remove", "--force", str(old)], path, check=False)
                shutil.rmtree(old, ignore_errors=True)
        sh(["git", "worktree", "prune"], path, check=False)
        in_use = {line.split(" ", 1)[1].removeprefix("refs/heads/")
                  for line in sh(["git", "worktree", "list", "--porcelain"], path).splitlines() if line.startswith("branch ")}
        for prefix in (night.BRANCH_PREFIX, night.DRY_PREFIX):
            for branch in sh(["git", "branch", "--list", f"{prefix}*", "--format=%(refname:short)"], path).split():
                if branch not in in_use:   # left by a run whose worktree is gone; a pushed branch lives on in origin
                    sh(["git", "branch", "-D", branch], path, check=False)

    def open_prs(self) -> tuple[set[str], set[str]]:
        """The night branches with an open pull request, and every file any open pull request touches."""
        out = sh(["gh", "pr", "list", "--state", "open", "--limit", "200", "--json", "headRefName,files"], self.repo["path"])
        prs = json.loads(out or "[]")
        heads = {pr["headRefName"] for pr in prs if pr["headRefName"].startswith(night.BRANCH_PREFIX)}
        files = {f["path"] for pr in prs for f in (pr.get("files") or []) if f.get("path")}
        return heads, files

    def stop_reason(self, ledger: list[dict], open_heads: set[str]) -> str:
        tonight = night.night_of(datetime.now().astimezone())
        mine = [e for e in ledger if e.get("night") == tonight and e.get("dry_run") == self.dry]
        streak = 0
        for entry in reversed(mine):
            if entry["status"] != "failed":
                break
            streak += 1
        if streak >= self.cfg["max_failures_in_a_row"]:
            return f"{streak} failed runs in a row tonight"
        if sum(e["status"] in ("pr", "committed") for e in mine) >= self.repo["max_per_night"]:
            return f"max_per_night ({self.repo['max_per_night']}) reached"
        if not self.dry and len(open_heads) >= self.repo["max_open_prs"]:
            return f"{len(open_heads)} night pull requests are open (max_open_prs {self.repo['max_open_prs']})"
        return ""

    # -- the steps

    def go(self) -> int:
        path = self.repo["path"]
        if not self.lock():
            return 0
        try:
            self.prune(path)
            sh(["git", "fetch", "--quiet", "origin"], path)
            base = sh(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], path).strip()
            ledger = read_jsonl(self.ledger_file)
            heads, busy = self.open_prs()
            reason = self.stop_reason(ledger, heads)
            if reason:
                self.say(f"nothing to do: {reason}")
                return 0
            stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            self.worktree = self.home / "work" / stamp
            sh(["git", "worktree", "add", "--quiet", "--detach", str(self.worktree), base], path)
            return self.work(base, ledger, heads, busy)
        except Exception as error:  # every failure ends up in the ledger, never as a silent exit
            self.record(status="failed", reason=f"runner: {error}"[:500], worktree=str(self.worktree or ""))
            return 1
        finally:
            self.unlock()

    def work(self, base: str, ledger: list[dict], heads: set[str], busy: set[str]) -> int:
        wt, repo = self.worktree, self.repo
        record = read_jsonl(wt / ".crossroads" / "decisions.jsonl")
        skip_units, skip_files = skip_sets(record, ledger, heads, self.cfg["cooldown_days"], self.dry)
        skip_files |= busy
        found = pick_units(wt, skip_units, skip_files, repo["languages"])
        found = [row for row in found if not sh(["git", "ls-remote", "--heads", "origin",
                                                  night.branch_name(row["file"], row["unit"], self.dry)], wt).strip()][:1]
        if not found:
            self.record(status="idle", reason="no hot unit left in the hotspot files")
            self.drop_worktree()
            return 0
        pick = found[0]
        branch = night.branch_name(pick["file"], pick["unit"], self.dry)
        self.branch = branch
        base_entry = {"file": pick["file"], "unit": pick["unit"], "branch": branch, "worktree": str(wt)}
        self.say(f"took {pick['file']}:{pick['unit']} (cognitive {pick['cognitive']}) on {branch} from {base}")
        sh(["git", "switch", "--quiet", "-c", branch], wt)

        if repo["setup_command"]:
            code, out = shell(repo["setup_command"], wt, self.env)
            if code != 0:
                self.record(status="failed", reason=f"setup exited with {code}: {night.tail(out, 5)}"[:500], **base_entry)
                return 1

        session = self.claude(pick)
        case = self.case_file()
        status, reason = night.result_of(case)
        if case:
            shutil.copy2(wt / ".crossroads" / "cases" / f"{case['id']}.json", self.home / "cases" / f"{case['id']}.json")
            base_entry["case"] = case["id"]
        base_entry["session"] = session.get("session_id", "")
        base_entry["cost_usd"] = session.get("total_cost_usd")
        if session.get("subtype") not in (None, "success"):
            reason = f"session ended with {session.get('subtype')}; {reason}"
        if status == "no-case":
            self.record(status="no-smell" if session.get("subtype") == "success" else "failed",
                        reason=(session.get("result") or reason)[:300], **base_entry)
            self.drop_worktree()
            return 0 if session.get("subtype") == "success" else 1
        if status == "leave":
            self.record(status="leave", reason=reason[:300], **base_entry)
            self.drop_worktree()
            return 0
        if status == "failed":
            self.record(status="failed", reason=reason[:300], **base_entry)
            return 1

        # The case says applied and passing. Check that independently before anything leaves the machine.
        sh(["git", "checkout", "--quiet", "--", ".crossroads"], wt, check=False)
        sh(["git", "clean", "-fdq", "--", ".crossroads"], wt, check=False)
        changed = [line[3:].split(" -> ")[-1].strip('"') for line in sh(["git", "status", "--porcelain"], wt).splitlines()]
        if not changed:
            self.record(status="failed", reason="the case says applied, but nothing changed", **base_entry)
            return 1
        bad = night.forbidden_changes(changed)
        if bad:
            self.record(status="failed", reason=f"forbidden changes: {', '.join(bad)}", **base_entry)
            return 1
        checks = []
        for command in repo["checks"]:
            code, output = shell(command, wt, self.env)
            checks.append((command, code, output))
            if code != 0:
                self.record(status="failed", reason=f"the runner's `{command}` exited with {code}", **base_entry)
                return 1

        sh(["git", "add", "-A"], wt)
        self.commit(case)
        if self.dry:
            self.record(status="committed", reason="dry run: committed locally, not pushed", **base_entry)
            (self.home / "work" / f"{wt.name}.pr.md").write_text(
                night.pr_body(case, pick, repo["test_command"], code, output, session, checks), encoding="utf-8")
            return 0
        sh(["git", "push", "--quiet", "-u", "origin", branch], wt)
        body = self.home / "work" / f"{wt.name}.pr.md"
        body.write_text(night.pr_body(case, pick, repo["test_command"], code, output, session, checks), encoding="utf-8")
        url = sh(["gh", "pr", "create", "--draft", "--base", base.split("/", 1)[1], "--head", branch,
                  "--title", night.title(case), "--body-file", str(body)], wt).strip().splitlines()[-1]
        self.record(status="pr", pr=url, **base_entry)
        self.drop_worktree()
        return 0

    def commit(self, case: dict) -> None:
        done = subprocess.run(["git", "commit", "--quiet", "-F", "-"], cwd=self.worktree, input=night.commit_message(case),
                              capture_output=True, text=True, env=self.env)
        if done.returncode != 0:
            raise RuntimeError(f"git commit failed: {(done.stderr or done.stdout).strip()[-800:]}")

    def claude(self, pick: dict) -> dict:
        args = ["claude", "-p", night.prompt(pick["file"], pick["unit"]),
                "--append-system-prompt", night.system_note(self.repo["test_command"], self.repo["checks"]),
                "--permission-mode", "dontAsk",
                "--allowedTools", *night.allowed_tools(self.repo["test_command"], self.repo["checks"]),
                "--max-budget-usd", str(self.cfg["budget_usd"]), "--max-turns", str(self.cfg["max_turns"]),
                "--output-format", "json"]
        self.say(f"claude -p {shlex.quote(night.prompt(pick['file'], pick['unit']))}")
        try:
            done = subprocess.run(args, cwd=self.worktree, capture_output=True, text=True, env=self.env,
                                  timeout=self.cfg["timeout_min"] * 60)
        except subprocess.TimeoutExpired:
            return {"subtype": "error_timeout"}
        (self.home / "work" / f"{self.worktree.name}.session.json").write_text(done.stdout + done.stderr, encoding="utf-8")
        try:
            return json.loads(done.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            return {"subtype": f"error_exit_{done.returncode}", "result": (done.stderr or done.stdout)[-300:]}

    def case_file(self) -> dict | None:
        cases = sorted((self.worktree / ".crossroads" / "cases").glob("*.json"))
        return json.loads(cases[-1].read_text(encoding="utf-8")) if cases else None

    def drop_worktree(self) -> None:
        """Remove the worktree and its local branch; a pushed branch lives on in origin. Dry runs keep both to read."""
        if self.worktree and not self.dry:
            sh(["git", "worktree", "remove", "--force", str(self.worktree)], self.repo["path"], check=False)
            if self.branch:
                sh(["git", "branch", "-D", self.branch], self.repo["path"], check=False)


def cmd_run(args) -> int:
    cfg = load(args.config)
    repos = [r for r in cfg["repos"] if not args.repo or r["name"] == args.repo]
    if not repos:
        raise ConfigProblem(f"no repository named {args.repo} in {args.config}")
    worst = 0
    for repo in repos:
        worst = max(worst, Run(cfg, repo, args.dry_run).go())
    return worst


def cmd_launchd(args) -> int:
    config = Path(args.config).expanduser().resolve()
    home = load(args.config)["home"]
    script = Path(__file__).resolve()
    hours = "".join(f"<dict><key>Hour</key><integer>{h}</integer><key>Minute</key><integer>5</integer></dict>"
                    for h in range(1, 7))
    path = os.environ.get("PATH", "/usr/bin:/bin")
    print(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>local.crossroads.night</string>
  <key>ProgramArguments</key><array>
    <string>{sys.executable}</string><string>{script}</string><string>run</string><string>--config</string><string>{config}</string>
  </array>
  <key>StartCalendarInterval</key><array>{hours}</array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>{path}</string></dict>
  <key>StandardOutPath</key><string>{home}/launchd.out.log</string>
  <key>StandardErrorPath</key><string>{home}/launchd.err.log</string>
</dict></plist>""")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="night", description="The crossroads night run.")
    sub = parser.add_subparsers(dest="command", required=True)
    nxt = sub.add_parser("next-unit")
    nxt.add_argument("--repo", default=".")
    nxt.add_argument("--all", action="store_true")
    run = sub.add_parser("run")
    run.add_argument("--config", default="~/.crossroads/night.toml")
    run.add_argument("--repo")
    run.add_argument("--dry-run", action="store_true")
    sub.add_parser("launchd").add_argument("--config", default="~/.crossroads/night.toml")
    args = parser.parse_args(argv)
    try:
        return {"next-unit": cmd_next_unit, "run": cmd_run, "launchd": cmd_launchd}[args.command](args)
    except ConfigProblem as problem:
        print(f"night: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
