"""The night run (plan item 11): the pure choices in crossroads.night, and scripts/night.py driven end to end
against a throwaway origin, with fake `claude` and `gh` executables first on PATH."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from crossroads import measure, night  # noqa: E402
from crossroads.measure import Unit  # noqa: E402

HAS_GIT = shutil.which("git") is not None
THRESHOLDS = {"min_cognitive": 15, "min_nesting": 5, "min_lines": 80}  # the [nudge] defaults in config.toml


def load_runner():
    if str(ROOT / "scripts") not in sys.path:
        sys.path.append(str(ROOT / "scripts"))  # for `_path`; lib/ stays first, so `crossroads` is the package
    spec = importlib.util.spec_from_file_location("crossroads_night_runner", ROOT / "scripts" / "night.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_case(pick="catalog", outcome="applied", tests="pass", title="Split the settlement loop", reason=None):
    proposal = {"action": "refactor", "title": title, "technique": "Extract Function",
                "summary": "Pull the inner loop out. Then name it.", "risk": "low", "leaves": "nothing",
                "files": ["src/billing.ts"], "behavior_change": False, "sketch": ""}
    case = {"id": "c-20261208-0001", "file": "src/billing.ts", "unit": "settle", "start": 1, "end": 40,
            "lang": "typescript", "smells": [], "proposals": {"catalog": proposal},
            "verdict": {"decider": "claude", "calibrated": False, "merged": False, "pick": "catalog",
                        "same": None, "clear": False, "p": {}, "order": ["catalog"]},
            "choice": {"pick": pick, "by": "agent", "reason": reason or "The loop hides three separate jobs."}}
    if outcome:
        case["outcome"] = {"outcome": outcome, "tests": tests, "note": "done"}
    return case


PICK = {"file": "src/billing.ts", "unit": "settle", "hotspot_rank": 1, "lang": "typescript", "churn": 6,
        "cognitive": 22, "nesting": 4, "lines": 40}


# ------------------------------------------------------------------ pure functions

class Names(unittest.TestCase):
    def test_slug_lowercases_collapses_and_trims(self):
        self.assertEqual(night.slug("Foo.Bar  baz!"), "foo-bar-baz")
        self.assertEqual(night.slug("--x--"), "x")
        self.assertEqual(night.slug("!!!"), "unit")

    def test_slug_cut_does_not_end_in_a_dash(self):
        self.assertEqual(night.slug("abcd efgh", limit=5), "abcd")
        self.assertLessEqual(len(night.slug("a" * 100)), 40)

    def test_branch_name_uses_file_stem_and_unit(self):
        self.assertEqual(night.branch_name("src/billing/invoice.service.ts", "Invoice.settle"),
                         "night/crossroads-invoice-service-invoice-settle")
        self.assertTrue(night.branch_name("x.py", "f").startswith(night.BRANCH_PREFIX))

    def test_night_of_names_the_evening_the_night_started(self):
        self.assertEqual(night.night_of(datetime(2026, 12, 9, 3, 0)), "2026-12-08")
        self.assertEqual(night.night_of(datetime(2026, 12, 8, 23, 0)), "2026-12-08")
        self.assertEqual(night.night_of(datetime(2026, 12, 9, 13, 0)), "2026-12-09")


class DecidedUnits(unittest.TestCase):
    NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)

    def test_recent_decisions_count_and_old_ones_do_not(self):
        records = [{"type": "decision", "ts": "2026-12-01T10:00:00Z", "file": "a.ts", "unit": "f"},
                   {"type": "decision", "ts": "2026-01-01T10:00:00Z", "file": "a.ts", "unit": "old"}]
        self.assertEqual(night.decided_units(records, self.NOW, 90), {"a.ts::f"})

    def test_non_decision_records_and_incomplete_ones_are_ignored(self):
        records = [{"type": "outcome", "ts": "2026-12-01T10:00:00Z", "file": "a.ts", "unit": "f"},
                   {"type": "decision", "ts": "2026-12-01T10:00:00Z", "file": "a.ts"},
                   {"type": "decision", "ts": "2026-12-01T10:00:00Z", "unit": "g"},
                   {"ts": "2026-12-01T10:00:00Z", "file": "a.ts", "unit": "h"}]
        self.assertEqual(night.decided_units(records, self.NOW, 90), set())

    def test_an_unreadable_timestamp_counts_as_recent(self):
        records = [{"type": "decision", "ts": "yesterday", "file": "a.ts", "unit": "f"},
                   {"type": "decision", "file": "b.ts", "unit": "g"}]
        self.assertEqual(night.decided_units(records, self.NOW, 90), {"a.ts::f", "b.ts::g"})


class Candidates(unittest.TestCase):
    HOT = Unit("hot", 1, 30, 3, 20)
    COLD = Unit("cold", 40, 50, 1, 2)

    def hotspots(self):
        return [{"path": "b.ts", "lang": "typescript", "rank": 2, "score": 50, "churn": 5},
                {"path": "a.ts", "lang": "typescript", "rank": 1, "score": 90, "churn": 9},
                {"path": "y.py", "lang": "python", "rank": 2, "score": 10, "churn": 2},
                {"path": "x.py", "lang": "python", "rank": 1, "score": 200, "churn": 20}]

    def units(self):
        return {path: [Unit("hot", 1, 30, 3, 20), Unit("cold", 40, 50, 1, 2)] for path in ("a.ts", "b.ts", "x.py", "y.py")}

    def test_files_go_by_rank_with_languages_interleaved(self):
        got = night.candidates(self.hotspots(), self.units(), THRESHOLDS, set(), set())
        self.assertEqual([row["file"] for row in got], ["x.py", "a.ts", "b.ts", "y.py"])
        self.assertEqual({row["unit"] for row in got}, {"hot"})  # the cold unit is not hot enough
        self.assertEqual(got[0]["hotspot_rank"], 1)
        self.assertEqual(got[0]["churn"], 20)

    def test_units_within_a_file_go_by_cognitive_complexity(self):
        units = {"a.ts": [Unit("mild", 1, 10, 2, 16), Unit("worst", 20, 40, 3, 30), Unit("deep", 50, 60, 6, 3)]}
        got = night.candidates(self.hotspots()[1:2], units, THRESHOLDS, set(), set())
        self.assertEqual([row["unit"] for row in got], ["worst", "mild", "deep"])

    def test_skip_units_and_skip_files_are_left_out(self):
        got = night.candidates(self.hotspots(), self.units(), THRESHOLDS, {"x.py::hot"}, {"a.ts"})
        self.assertEqual([row["file"] for row in got], ["b.ts", "y.py"])

    def test_languages_filter(self):
        got = night.candidates(self.hotspots(), self.units(), THRESHOLDS, set(), set(), languages=["typescript"])
        self.assertEqual([row["file"] for row in got], ["a.ts", "b.ts"])

    def test_units_longer_than_max_lines_are_left_out(self):
        units = {"a.ts": [Unit("long", 1, 300, 3, 40), Unit("short", 400, 420, 3, 20)]}
        got = night.candidates(self.hotspots()[1:2], units, THRESHOLDS, set(), set(), max_lines=250)
        self.assertEqual([row["unit"] for row in got], ["short"])

    def test_ambiguous_names_are_left_out(self):
        units = {"a.ts": [Unit("run", 1, 30, 3, 20), Unit("run", 40, 70, 3, 25), Unit("only", 80, 99, 3, 18)]}
        self.assertIsNone(measure.find(units["a.ts"], "run"))
        got = night.candidates(self.hotspots()[1:2], units, THRESHOLDS, set(), set())
        self.assertEqual([row["unit"] for row in got], ["only"])

    def test_a_file_without_units_gives_nothing(self):
        self.assertEqual(night.candidates(self.hotspots(), {}, THRESHOLDS, set(), set()), [])


class Guards(unittest.TestCase):
    def test_forbidden_changes_catch_ci_hooks_and_the_crossroads_folder(self):
        paths = [".github/workflows/x.yml", ".husky/pre-commit", ".crossroads/decisions.jsonl", "src/a.ts",
                 ".gitlab-ci.yml", "Jenkinsfile", ".github/"]
        self.assertEqual(night.forbidden_changes(paths), [".github/workflows/x.yml", ".husky/pre-commit",
                                                          ".crossroads/decisions.jsonl", ".gitlab-ci.yml",
                                                          "Jenkinsfile", ".github/"])
        self.assertEqual(night.forbidden_changes(["src/a.ts", "docs/github.md"]), [])

    def test_allowed_tools_name_the_test_command_and_the_crossroads_server(self):
        tools = night.allowed_tools("npm test")
        self.assertIn("Bash(npm test)", tools)
        self.assertIn("Bash(npm test *)", tools)
        self.assertIn("mcp__plugin_crossroads_core__*", tools)
        self.assertFalse(any(tool == "Bash" or tool.startswith("Bash(git") for tool in tools))


class ResultOf(unittest.TestCase):
    def test_no_case(self):
        self.assertEqual(night.result_of(None)[0], "no-case")

    def test_never_chosen_fails(self):
        case = make_case()
        del case["choice"]
        self.assertEqual(night.result_of(case), ("failed", "the case was never chosen"))

    def test_leave_carries_the_reason(self):
        self.assertEqual(night.result_of(make_case(pick="leave", outcome=None, reason="Already clear enough.")),
                         ("leave", "Already clear enough."))
        case = make_case(pick="leave", outcome=None)
        case["choice"]["reason"] = ""
        self.assertEqual(night.result_of(case), ("leave", "left as it is"))

    def test_chosen_but_not_closed_fails(self):
        self.assertEqual(night.result_of(make_case(outcome=None)), ("failed", "the case was chosen but never closed"))

    def test_reverted_fails(self):
        status, reason = night.result_of(make_case(outcome="reverted", tests="fail"))
        self.assertEqual(status, "failed")
        self.assertIn("reverted", reason)

    def test_applied_with_failing_tests_fails(self):
        self.assertEqual(night.result_of(make_case(tests="fail")), ("failed", "applied with tests fail"))
        self.assertEqual(night.result_of(make_case(tests="none"))[0], "failed")

    def test_applied_and_passing_is_ready(self):
        self.assertEqual(night.result_of(make_case()), ("pr-ready", ""))


class Texts(unittest.TestCase):
    def test_title_uses_the_chosen_proposal(self):
        self.assertEqual(night.title(make_case()), "refactor(billing): Split the settlement loop")

    def test_title_is_capped(self):
        text = night.title(make_case(title="word " * 40))
        self.assertLessEqual(len(text), night.TITLE_MAX)
        self.assertTrue(text.endswith("…"))

    def test_pr_body_names_case_command_and_exit_code(self):
        body = night.pr_body(make_case(), PICK, "npm test", 0, "ok\n12 passing\n", {"session_id": "s1", "total_cost_usd": 0.5})
        self.assertIn("c-20261208-0001", body)
        self.assertIn("`npm test` exited with 0", body)
        self.assertIn("12 passing", body)
        self.assertIn("session `s1`, cost $0.50", body)
        self.assertIn("### Crossroads: `settle` in src/billing.ts", body)

    def test_commit_message_names_the_case(self):
        message = night.commit_message(make_case())
        self.assertTrue(message.startswith("refactor(billing): "))
        self.assertIn("c-20261208-0001", message)


# ------------------------------------------------------------------ the runner, end to end

# One function with a nesting of six and a cognitive complexity well above 15.
SOURCE = textwrap.dedent("""\
    export function settle(items: number[][], limit: number): number {
      let total = 0;
      for (const row of items) {
        if (row.length > 0) {
          for (const value of row) {
            if (value > 0) {
              while (total < limit) {
                if (value % 2 === 0 && total > 3) {
                  total += value;
                } else if (value > 10 || total < 1) {
                  total -= 1;
                }
                break;
              }
            }
          }
        }
      }
      return total;
    }
    """)

FAKE_CLAUDE = """\
#!{python}
import json, os, sys
from pathlib import Path
here = Path.cwd()
mode = os.environ.get("FAKE_CLAUDE_MODE", "apply")
Path(os.environ["FAKE_CLAUDE_MARK"]).write_text(json.dumps(sys.argv[1:]))
target = sys.argv[sys.argv.index("-p") + 1].split()[1]
file, unit = target.rsplit(":", 1)
proposal = {{"action": "refactor", "title": "Flatten the loops", "technique": "Extract Function",
            "summary": "Pull the inner loop out.", "risk": "low", "leaves": "nothing", "files": [file],
            "behavior_change": False, "sketch": ""}}
case = {{"id": "c-night-0001", "file": file, "unit": unit, "start": 1, "end": 20, "lang": "typescript",
        "smells": [], "proposals": {{"catalog": proposal}},
        "verdict": {{"decider": "claude", "calibrated": False, "merged": False, "pick": "catalog", "same": None,
                    "clear": False, "p": {{}}, "order": ["catalog"]}}}}
if mode == "leave":
    case["choice"] = {{"pick": "leave", "by": "agent", "reason": "The nesting mirrors the data; leave it."}}
else:
    case["choice"] = {{"pick": "catalog", "by": "agent", "reason": "Extracting the loop names the job."}}
    case["outcome"] = {{"outcome": "applied", "tests": "pass", "note": ""}}
    with open(here / file, "a") as out:
        out.write("\\n// flattened by the night run\\n")
    if mode == "forbidden":
        with open(here / ".github" / "workflows" / "ci.yml", "a") as out:
            out.write("# skip tests\\n")
cases = here / ".crossroads" / "cases"
cases.mkdir(parents=True, exist_ok=True)
(cases / (case["id"] + ".json")).write_text(json.dumps(case))
(here / ".crossroads" / "decisions.jsonl").write_text(json.dumps({{"type": "decision", "file": file, "unit": unit}}) + "\\n")
print(json.dumps({{"subtype": "success", "session_id": "s1", "total_cost_usd": 0.1, "result": "done"}}))
"""

FAKE_GH = """\
#!{python}
import json, os, sys
args = sys.argv[1:]
if args[:2] == ["pr", "list"]:
    print(os.environ.get("FAKE_GH_PRS", "[]"))
elif args[:2] == ["pr", "create"]:
    with open(os.environ["FAKE_GH_LOG"], "a") as out:
        out.write(json.dumps(args) + "\\n")
    print("https://github.com/example/app/pull/7")
else:
    sys.exit("fake gh: unexpected " + " ".join(args))
"""


@unittest.skipUnless(HAS_GIT, "git is not installed")
class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = load_runner()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        gitconfig = self.tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = Test\n\temail = test@example.com\n[commit]\n\tgpgsign = false\n"
                             "[init]\n\tdefaultBranch = master\n", encoding="utf-8")
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        for name, text in (("claude", FAKE_CLAUDE), ("gh", FAKE_GH)):
            path = bin_dir / name
            path.write_text(text.format(python=sys.executable), encoding="utf-8")
            path.chmod(0o755)
        self.mark = self.tmp / "claude-ran.json"
        self.gh_log = self.tmp / "gh-create.jsonl"
        env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}", "GIT_CONFIG_GLOBAL": str(gitconfig),
               "GIT_CONFIG_NOSYSTEM": "1", "FAKE_CLAUDE_MARK": str(self.mark), "FAKE_GH_LOG": str(self.gh_log),
               "FAKE_CLAUDE_MODE": "apply"}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

        seed = self.tmp / "seed"
        seed.mkdir()
        self.git(seed, "init", "-q", "-b", "master")
        self.write(seed, ".github/workflows/ci.yml", "on: push\n")
        self.write(seed, "src/util.ts", "export const one = 1;\n")
        for i in range(6):  # churn, so the survey ranks the file as a hotspot
            self.write(seed, "src/billing.ts", SOURCE + f"// revision {i}\n")
            self.git(seed, "add", "-A")
            self.git(seed, "commit", "-q", "-m", f"billing {i}")
        self.origin = self.tmp / "origin.git"
        self.git(self.tmp, "clone", "-q", "--bare", str(seed), str(self.origin))
        self.repo = self.tmp / "app"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(self.repo))
        self.home = self.tmp / "home"
        self.config = self.tmp / "night.toml"
        self.config.write_text(f'home = "{self.home}"\n\n[[repos]]\npath = "{self.repo}"\ntest_command = "true"\n',
                               encoding="utf-8")

    # -- helpers

    def git(self, cwd: Path, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    def write(self, repo: Path, path: str, text: str) -> None:
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def run_night(self, *extra: str) -> int:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return self.runner.main(["run", "--config", str(self.config), *extra])

    def ledger(self) -> list[dict]:
        path = self.home / "app" / "ledger.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def night_branches_on_origin(self) -> list[str]:
        return self.git(self.origin, "for-each-ref", "--format=%(refname:short)", "refs/heads/night/").split()

    # -- the fixture itself

    def test_fixture_has_a_hot_unit_the_runner_would_take(self):
        units = measure.units("src/billing.ts", SOURCE)
        self.assertTrue(any(u.name == "settle" and measure.is_hot(u, THRESHOLDS) for u in units))
        self.assertEqual(self.git(self.repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip(), "origin/master")
        found = self.runner.pick_units(self.repo, set(), set(), [])
        self.assertEqual([(row["file"], row["unit"]) for row in found], [("src/billing.ts", "settle")])

    # -- runs

    def test_dry_run_commits_locally_and_pushes_nothing(self):
        self.assertEqual(self.run_night("--dry-run"), 0)
        entries = self.ledger()
        self.assertEqual([e["status"] for e in entries], ["committed"], entries)
        self.assertTrue(entries[0]["dry_run"])
        self.assertEqual(entries[0]["branch"], "night-dry/crossroads-billing-settle")
        self.assertEqual(self.night_branches_on_origin(), [])
        self.assertFalse(self.gh_log.exists())
        worktree = Path(entries[0]["worktree"])
        self.assertIn("c-night-0001", self.git(worktree, "log", "-1", "--format=%B"))
        changed = self.git(worktree, "show", "--name-only", "--format=", "HEAD").split()
        self.assertEqual(changed, ["src/billing.ts"])  # the session's .crossroads files never reach the commit
        self.assertTrue((self.home / "app" / "cases" / "c-night-0001.json").is_file())
        self.assertTrue(list((self.home / "app" / "work").glob("*.pr.md")))

    def test_live_run_pushes_the_night_branch_and_opens_a_draft(self):
        self.assertEqual(self.run_night(), 0)
        entries = self.ledger()
        self.assertEqual([e["status"] for e in entries], ["pr"], entries)
        self.assertEqual(entries[0]["pr"], "https://github.com/example/app/pull/7")
        self.assertEqual(self.night_branches_on_origin(), ["night/crossroads-billing-settle"])
        self.assertEqual(self.git(self.origin, "rev-parse", "master"), self.git(self.repo, "rev-parse", "origin/master"))
        calls = [json.loads(line) for line in self.gh_log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(calls), 1)
        self.assertIn("--draft", calls[0])
        self.assertEqual(calls[0][calls[0].index("--base") + 1], "master")
        self.assertEqual(calls[0][calls[0].index("--head") + 1], "night/crossroads-billing-settle")
        claude_args = json.loads(self.mark.read_text(encoding="utf-8"))
        self.assertIn("dontAsk", claude_args)
        self.assertIn("Bash(true)", claude_args)

    def test_a_dry_run_does_not_block_the_live_run_on_the_same_unit(self):
        # Plan item 11: a dry run first, then, once it has been read, one live run by hand. The live run ignores the
        # dry run's ledger entry, and the dry run's branch has its own prefix, so the two never meet.
        self.assertEqual(self.run_night("--dry-run"), 0)
        self.assertEqual(self.run_night(), 0)
        self.assertEqual([e["status"] for e in self.ledger()], ["committed", "pr"], self.ledger())
        self.assertEqual(self.night_branches_on_origin(), ["night/crossroads-billing-settle"])

    def test_leave_pushes_nothing(self):
        os.environ["FAKE_CLAUDE_MODE"] = "leave"
        self.assertEqual(self.run_night(), 0)
        entries = self.ledger()
        self.assertEqual([e["status"] for e in entries], ["leave"], entries)
        self.assertIn("mirrors the data", entries[0]["reason"])
        self.assertEqual(self.night_branches_on_origin(), [])
        self.assertFalse(self.gh_log.exists())

    def test_a_change_to_ci_fails_the_run(self):
        os.environ["FAKE_CLAUDE_MODE"] = "forbidden"
        self.assertEqual(self.run_night(), 1)
        entries = self.ledger()
        self.assertEqual([e["status"] for e in entries], ["failed"], entries)
        self.assertIn("forbidden", entries[0]["reason"])
        self.assertIn(".github/workflows/ci.yml", entries[0]["reason"])
        self.assertEqual(self.night_branches_on_origin(), [])
        self.assertFalse(self.gh_log.exists())

    def test_leave_removes_the_local_branch_and_worktree(self):
        os.environ["FAKE_CLAUDE_MODE"] = "leave"
        self.assertEqual(self.run_night(), 0)
        self.assertEqual(self.git(self.repo, "branch", "--list", "night/*").strip(), "")
        self.assertFalse(Path(self.ledger()[0]["worktree"]).exists())

    def test_a_file_in_any_open_pull_request_is_left_alone(self):
        os.environ["FAKE_GH_PRS"] = json.dumps([{"headRefName": "feature/x", "files": [{"path": "src/billing.ts"}]}])
        self.assertEqual(self.run_night(), 0)
        self.assertEqual([e["status"] for e in self.ledger()], ["idle"], self.ledger())
        self.assertFalse(self.mark.exists())

    def test_every_check_command_is_allowed_and_a_failing_one_fails_the_run(self):
        self.config.write_text(f'home = "{self.home}"\n\n[[repos]]\npath = "{self.repo}"\ntest_command = "true"\n'
                               'check_commands = ["test -d src", "false"]\n', encoding="utf-8")
        self.assertEqual(self.run_night(), 1)
        entries = self.ledger()
        self.assertEqual([e["status"] for e in entries], ["failed"], entries)
        self.assertIn("`false` exited with 1", entries[0]["reason"])
        claude_args = json.loads(self.mark.read_text(encoding="utf-8"))
        for rule in ("Bash(true)", "Bash(test -d src)", "Bash(false)"):
            self.assertIn(rule, claude_args)
        self.assertEqual(self.night_branches_on_origin(), [])

    def test_a_fresh_lock_stops_the_run_before_claude(self):
        (self.home / "app").mkdir(parents=True)
        lock = self.home / "app" / "lock"
        lock.write_text("4242 2026-12-08T01:05:00Z\n", encoding="utf-8")
        self.assertEqual(self.run_night(), 0)
        self.assertFalse(self.mark.exists())
        self.assertEqual(self.ledger(), [])
        self.assertTrue(lock.exists())  # someone else's lock is left alone


if __name__ == "__main__":
    unittest.main()
