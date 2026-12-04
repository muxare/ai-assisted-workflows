"""The component graph, git history and the survey-facts orchestration, with crafted inputs and throwaway repositories."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from crossroads import graph, history  # noqa: E402
from crossroads.config import ConfigError, load_config  # noqa: E402

try:
    from crossroads.facts import Edge  # noqa: E402
    from crossroads import survey  # noqa: E402
except ImportError:  # facts.py not there yet; graph only reads the attributes
    survey = None

    @dataclass(frozen=True)
    class Edge:
        source: str
        target: str | None
        spec: str
        line: int
        kind: str

HAS_GIT = shutil.which("git") is not None
GIT_ID = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *GIT_ID, *args], check=True, capture_output=True)


def commit(repo: Path, files: dict[str, str], message: str = "change") -> None:
    for path, text in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


class Graph(unittest.TestCase):
    COMPONENT = {"a/x.py": "a", "a/y.py": "a", "b/z.py": "b", "c/w.py": "c"}

    def test_component_edges_count_internal_imports_and_drop_self_edges(self):
        edges = [Edge("a/x.py", "b/z.py", "b.z", 1, "internal"),
                 Edge("a/y.py", "b/z.py", "b.z", 2, "internal"),
                 Edge("a/x.py", "a/y.py", "a.y", 3, "internal"),
                 Edge("a/x.py", None, "os", 4, "external"),
                 Edge("b/z.py", None, "b.missing", 5, "unresolved"),
                 Edge("b/z.py", "c/w.py", "c.w", 6, "internal")]
        self.assertEqual(graph.component_edges(edges, self.COMPONENT), {("a", "b"): 2, ("b", "c"): 1})

    def test_cycles_are_sorted_strongly_connected_groups(self):
        edges = {("b", "a"): 1, ("a", "b"): 3, ("c", "d"): 1, ("d", "e"): 1, ("e", "c"): 1, ("e", "f"): 1, ("f", "f"): 1}
        self.assertEqual(graph.cycles(["a", "b", "c", "d", "e", "f", "g"], edges), [["a", "b"], ["c", "d", "e"]])
        self.assertEqual(graph.cycles(["g", "f", "e", "d", "c", "b", "a"], dict(reversed(list(edges.items())))),
                         [["a", "b"], ["c", "d", "e"]])
        self.assertEqual(graph.cycles(["a", "b"], {("a", "b"): 1}), [])

    def test_cycles_handle_a_long_chain_without_recursion(self):
        nodes = [f"n{i:04d}" for i in range(3000)]
        edges = {(nodes[i], nodes[i + 1]): 1 for i in range(len(nodes) - 1)}
        edges[(nodes[-1], nodes[0])] = 1
        self.assertEqual(graph.cycles(nodes, edges), [sorted(nodes)])

    def test_metrics_follow_martin(self):
        edges = {("web", "domain"): 4, ("web", "infra"): 1, ("infra", "domain"): 2}
        got = graph.metrics(["web", "domain", "infra", "alone"], edges, {"domain": 0.5})
        self.assertEqual((got["web"]["fan_in"], got["web"]["fan_out"], got["web"]["instability"]), (0, 2, 1.0))
        self.assertEqual((got["domain"]["fan_in"], got["domain"]["instability"]), (2, 0.0))
        self.assertEqual(got["domain"]["distance"], 0.5)
        self.assertEqual(got["infra"]["instability"], 0.5)
        self.assertEqual(got["alone"], {"fan_in": 0, "fan_out": 0, "instability": 0.0, "abstractness": 0.0, "distance": 1.0})

    def test_hotspot_ranks_are_per_language(self):
        """The measure contract: Python and text-based complexity are never ranked against each other."""
        churn = {"a.py": 10, "b.py": 2, "c.cs": 1, "d.cs": 3, "e.go": 5, "f.py": 0}
        complexity = {"a.py": 5, "b.py": 100, "c.cs": 1000, "d.cs": 1, "e.go": 0, "f.py": 50}
        lang = {"a.py": "python", "b.py": "python", "c.cs": "csharp", "d.cs": "csharp", "e.go": "go", "f.py": "python"}
        got = graph.hotspots(churn, complexity, lang, top=5)
        self.assertEqual([(row["lang"], row["rank"], row["path"]) for row in got],
                         [("csharp", 1, "c.cs"), ("csharp", 2, "d.cs"), ("python", 1, "b.py"), ("python", 2, "a.py")])
        self.assertEqual(got[0]["score"], 1000)
        self.assertEqual(len(graph.hotspots(churn, complexity, lang, top=1)), 2)


@unittest.skipUnless(HAS_GIT, "git is not installed")
class History(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")
        commit(self.repo, {"app/a.py": "1", "app/b.py": "1", "other.py": "1"})
        commit(self.repo, {"app/a.py": "2", "app/b.py": "2"})
        commit(self.repo, {"app/a.py": "3", "app/b.py": "3", "other.py": "3"})
        commit(self.repo, {"app/a.py": "4"})
        commit(self.repo, {f"bulk/{i}.py": "x" for i in range(5)} | {"app/a.py": "5", "app/b.py": "5"})

    def tearDown(self):
        self.tmp.cleanup()

    def test_churn_counts_commits_per_file(self):
        self.assertEqual(history.churn(self.repo, 30)["app/a.py"], 5)
        self.assertEqual(history.churn(self.repo, 30, {"other.py"}), {"other.py": 2})

    def test_co_change_skips_large_commits_and_weak_pairs(self):
        pairs = history.co_change(self.repo, 30, min_shared=2, max_files_per_commit=3)
        self.assertEqual(pairs[0], {"a": "app/a.py", "b": "app/b.py", "shared": 3, "degree": round(3 / 3.5, 3)})
        self.assertEqual([(p["a"], p["b"]) for p in pairs], [("app/a.py", "app/b.py"), ("app/b.py", "other.py"),
                                                             ("app/a.py", "other.py")])
        self.assertEqual(history.co_change(self.repo, 30, min_shared=3, max_files_per_commit=3)[0]["shared"], 3)
        wide = history.co_change(self.repo, 30, min_shared=4, max_files_per_commit=100)
        self.assertEqual(wide, [{"a": "app/a.py", "b": "app/b.py", "shared": 4, "degree": 0.889}])

    def test_paths_are_relative_to_a_subfolder(self):
        self.assertEqual(history.churn(self.repo / "app", 30), {"a.py": 5, "b.py": 4})

    def test_not_a_repository_gives_empty_results_and_a_note(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertIn("not inside a git work tree", history.note(Path(plain)))
            self.assertEqual(history.churn(Path(plain), 30), {})
            self.assertEqual(history.co_change(Path(plain), 30, 1, 10), [])
        self.assertEqual(history.note(self.repo), "")


SURVEY_REPO = {
    "pyproject.toml": '[project]\nname = "shop"\n',
    "shop/__init__.py": "",
    "shop/orders/__init__.py": "",
    "shop/orders/model.py": "from shop.billing.invoice import Invoice\n\n\nclass Order:\n    pass\n",
    "shop/billing/__init__.py": "",
    "shop/billing/invoice.py": ("import os\nfrom shop.orders.model import Order\n\n\nclass Invoice:\n"
                                "    def total(self, x):\n        if x:\n            for i in x:\n"
                                "                if i:\n                    return 1\n        return 0\n"),
    "tests/test_orders.py": "from shop.orders.model import Order\n",
    "node_modules/left/index.py": "import shop\n",
}


@unittest.skipIf(survey is None, "facts.py is not there yet")
class Survey(unittest.TestCase):
    def test_settings_name_every_bad_key(self):
        with self.assertRaises(ConfigError) as caught:
            survey.settings({"survey": {"exclude": "x", "component_depth": 0, "since_days": 30, "min_shared": True,
                                        "max_files_per_commit": 5, "top_hotspots": 5, "max_file_bytes": 10}})
        self.assertIn("component_depth", str(caught.exception))
        self.assertIn("min_shared", str(caught.exception))
        self.assertIn("exclude", str(caught.exception))
        self.assertIn("split_share", str(caught.exception))
        survey.settings(load_config(None))
        for bad in (0.5, 1.2, True, "0.7"):
            with self.assertRaises(ConfigError):
                survey.settings({"survey": {**load_config(None)["survey"], "split_share": bad}})

    def test_a_repository_sets_its_own_component_cut(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            files = {"Shop/Shop.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n",
                     "Shop/Domain/Order.cs": "namespace Shop.Domain;\npublic class Order {}\n",
                     "Shop/Billing/Invoice.cs": "namespace Shop.Billing;\nusing Shop.Domain;\npublic class Invoice {}\n"}
            for path, text in files.items():
                (repo / path).parent.mkdir(parents=True, exist_ok=True)
                (repo / path).write_text(text, encoding="utf-8")
            with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(repo.parent)}):
                default = survey.facts(repo, load_config(repo), write=False)
                (repo / ".crossroads").mkdir()
                (repo / ".crossroads" / "config.toml").write_text("[survey]\ncomponent_depth = 2\nsplit_share = 1.0\n")
                cfg = load_config(repo)
                finer = survey.facts(repo, cfg, write=False)
            self.assertEqual((cfg["survey"]["component_depth"], cfg["survey"]["split_share"]), (2, 1.0))
            self.assertEqual([row["name"] for row in default["L1"]["components"]], ["Shop"])
            self.assertEqual([row["name"] for row in finer["L1"]["components"]], ["Shop/Billing", "Shop/Domain"])
            self.assertEqual([row["id"] for row in finer["L1"]["edges"]], ["L1:edge:Shop/Billing->Shop/Domain"])

    def test_exclude_globs(self):
        patterns = ["node_modules", "*.g.cs", "docs/*.py"]
        self.assertTrue(survey.excluded("web/node_modules/x/index.js", patterns))
        self.assertTrue(survey.excluded("src/Form.g.cs", patterns))
        self.assertTrue(survey.excluded("docs/conf.py", patterns))
        self.assertFalse(survey.excluded("src/docs/conf.py", patterns))
        self.assertFalse(survey.excluded("src/node.ts", patterns))
        defaults = load_config(None)["survey"]["exclude"]
        self.assertTrue(survey.excluded("tests/fixtures/repos/go/main.go", defaults))
        self.assertFalse(survey.excluded("tests/test_survey.py", defaults))

    def test_fact_ids_are_unique(self):
        got = survey.fact_ids([{"name": "api"}, {"name": "api"}, {"name": "web"}], "L0:deployable:", lambda r: r["name"])
        self.assertEqual([row["id"] for row in got], ["L0:deployable:api", "L0:deployable:api#2", "L0:deployable:web"])

    def test_resolution_summary(self):
        edges = [Edge("a.py", "b.py", "b", 1, "internal"), Edge("a.py", None, "os", 2, "external"),
                 Edge("a.py", None, "c", 3, "unresolved"), Edge("x.go", None, "fmt", 1, "external")]
        got = survey.resolution(edges, {"a.py": "python", "x.go": "go"})
        self.assertEqual(got["python"], {"internal": 1, "external": 1, "unresolved": 1, "total": 3,
                                         "unresolved_pct": 33.3, "unresolved_of_internal_pct": 50.0})
        self.assertEqual(got["go"]["unresolved_pct"], 0.0)

    @unittest.skipUnless(HAS_GIT, "git is not installed")
    def test_end_to_end_on_a_small_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q")
            commit(repo, SURVEY_REPO)
            commit(repo, {"shop/billing/invoice.py": SURVEY_REPO["shop/billing/invoice.py"] + "\n"})
            cfg = load_config(repo)
            self.assertEqual(cfg["survey"]["component_depth"], 1)
            first = survey.facts(repo, cfg)
            second = survey.facts(repo, cfg, write=False)
            ids = lambda r: [row["id"] for level in ("L0", "L1", "L2") for rows in r[level].values()
                             if isinstance(rows, list) for row in rows if isinstance(row, dict) and "id" in row]
            self.assertEqual(ids(first), ids(second))
            self.assertNotIn("node_modules/left/index.py", json.dumps(first))
            cycles = [row["id"] for row in first["L1"]["cycles"]]
            self.assertEqual(len(cycles), 1, first["L1"])
            self.assertEqual(cycles[0], "L1:cycle:shop/billing+shop/orders")
            self.assertIn("python", first["L1"]["resolution"])
            hot = first["L2"]["hotspots"]
            self.assertEqual(hot[0]["path"], "shop/billing/invoice.py")
            self.assertEqual((hot[0]["rank"], hot[0]["churn"], hot[0]["id"]), (1, 2, "L2:hotspot:shop/billing/invoice.py"))
            self.assertNotIn("tests/test_orders.py", [row["path"] for row in hot])
            folder = Path(first["written"])
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["facts-L0.json", "facts-L1.json", "facts-L2.json"])
            self.assertEqual(json.loads((folder / "facts-L1.json").read_text())["level"], "L1")
            self.assertIn("level 1:", survey.summary(first))

    def test_without_git_the_folder_is_walked(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for path, text in SURVEY_REPO.items():
                (repo / path).parent.mkdir(parents=True, exist_ok=True)
                (repo / path).write_text(text, encoding="utf-8")
            with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(repo.parent)}):
                result = survey.facts(repo, load_config(repo), write=False)
            self.assertEqual(result["source"], "walk")
            self.assertEqual(result["history"]["commits"], 0)
            self.assertTrue(any("not inside a git work tree" in note for note in result["notes"]))
            self.assertEqual(result["L2"]["hotspots"], [])
            self.assertGreaterEqual(result["files"]["scanned"], 5)

    def test_command_line_prints_json_without_writing(self):
        if str(ROOT / "scripts") not in sys.path:
            sys.path.append(str(ROOT / "scripts"))  # for `_path`; lib/ stays first, so `crossroads` is the package
        spec = importlib.util.spec_from_file_location("crossroads_cli", ROOT / "scripts" / "crossroads.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "m.py").write_text("import os\n", encoding="utf-8")
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"CROSSROADS_PROJECT": tmp}), redirect_stdout(out):
                code = cli.main(["survey-facts", "--json", "--no-write"])
            self.assertEqual(code, 0)
            self.assertNotIn("written", json.loads(out.getvalue()))
            self.assertFalse((Path(tmp) / ".crossroads").exists())


if __name__ == "__main__":
    unittest.main()
