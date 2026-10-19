"""Tests for the pure core plus one mocked-Jev dry run of `triage run` in a scratch git repo."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

AI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI))

from triage import catalog, compose, conform, filtering, routing, selection  # noqa: E402
from triage.context import build, parse_labels, path_hints  # noqa: E402
from triage.jev import mock_answers, qkey  # noqa: E402
from triage.languages import detect_languages  # noqa: E402

CFG = tomllib.loads((AI / "config.toml").read_text())
CAT = catalog.load(AI / "catalog")


def ctx(languages=None, labels=(), **kw):
    c = build(mode="issue", number=7, title=kw.get("title", "Task"), body=kw.get("body", ""), labels=list(labels),
              repo_files=kw.get("files", []), changed_files=[], diff_text="", numstat=[], cfg=CFG, read=lambda _: "")
    if languages is not None:
        c["languages"] = languages
    return c


def choice(winner, probs, conf=0.8):
    return {"type": "choice", "choice": winner, "confidence": conf, "probabilities": probs}


class CatalogTests(unittest.TestCase):
    def test_catalog_is_valid_and_complete(self):
        self.assertEqual(catalog.missing_instruction_files(CAT, AI / "catalog"), [])
        self.assertTrue(CAT.conflicts("ddd-aggregate", "functional-core-shell"))
        self.assertTrue(CAT.conflicts("functional-core-shell", "ddd-aggregate"))

    def test_unknown_reference_is_rejected(self):
        bad = {"entry": [{"id": "a", "kind": "strategy", "name": "A", "when": "w", "languages": ["any"],
                          "pairs_with": ["ghost"]},
                         {"id": "s", "kind": "structure", "name": "S", "when": "w", "languages": ["any"]}],
               "error_style": [{"id": "x", "when": "w"}, {"id": "y", "when": "w"}]}
        with self.assertRaisesRegex(ValueError, "ghost"):
            catalog.parse(bad)


class ContextTests(unittest.TestCase):
    def test_language_shares_and_threshold(self):
        ext = CFG["detect"]["extensions"]
        langs = detect_languages(["a.cs", "b.cs", "c.cs", "d.cs", "e.cs", "f.cs", "g.cs", "x.ts", "README.md"], ext, 0.15)
        self.assertEqual(langs, {"csharp": 0.875})
        self.assertEqual(detect_languages(["a.cs"], ext, 0.15, forced=["python"]), {"python": 1.0})

    def test_path_hints_match_files_and_folders(self):
        files = ["src/Features/Orders/PlaceOrder.cs", "src/Features/Orders/GetOrder.cs", "src/Billing/Invoice.cs"]
        hits = path_hints("Change PlaceOrder.cs and everything under src/Features/Orders", files)
        self.assertEqual(hits, ["src/Features/Orders/GetOrder.cs", "src/Features/Orders/PlaceOrder.cs"])

    def test_labels(self):
        p = parse_labels(["ai-implement", "strategy:state-machine", "model:opus", "lang:python"])
        self.assertEqual((p["strategy"], p["model"], p["lang"], p["flags"]),
                         (["state-machine"], ["opus"], ["python"], ["ai-implement"]))


class FilterTests(unittest.TestCase):
    def answers(self, atomic=0.9, rel=None):
        rel = rel or {}
        a = {"atomic": {"noul": atomic}}
        for e in CAT.entries.values():
            a[qkey("rel", e.id)] = {"noul": rel.get(e.id, 0.1)}
        return a

    def test_not_atomic_hands_back(self):
        c = ctx({"csharp": 1.0})
        self.assertEqual(filtering.decide(c, filtering.candidates(c, CAT), self.answers(atomic=0.2), CFG, CAT)["status"],
                         "handback")

    def test_threshold_and_default_structure(self):
        c = ctx({"csharp": 1.0})
        out = filtering.decide(c, filtering.candidates(c, CAT), self.answers(rel={"railway-workflow": 0.9}), CFG, CAT)
        self.assertEqual([s["id"] for s in out["strategies"]], ["railway-workflow"])
        self.assertEqual(out["structures"], [{"id": "vertical-slice", "relevance": 0.1, "default": True}])

    def test_language_filter_excludes_entries(self):
        c = ctx({"python": 1.0})
        self.assertNotIn("ddd-aggregate", [e.id for e in filtering.candidates(c, CAT)])


class SelectTests(unittest.TestCase):
    filt = {"strategies": [{"id": "railway-workflow"}, {"id": "boundary-parsing"}, {"id": "decision-table"}],
            "structures": [{"id": "functional-core-shell"}, {"id": "ddd-aggregate"}, {"id": "vertical-slice"}]}

    def answers(self, strategy, structure, err_conf=0.9):
        return {"strategy": strategy, "structure": structure,
                "error_style": choice("result-types", {"result-types": 0.9, "exceptions": 0.1}, err_conf)}

    def test_secondary_pick_needs_mass_and_compatibility(self):
        a = self.answers(
            choice("railway-workflow", {"railway-workflow": 0.55, "boundary-parsing": 0.35, "decision-table": 0.05, "none": 0.05}),
            choice("functional-core-shell", {"functional-core-shell": 0.5, "ddd-aggregate": 0.4, "vertical-slice": 0.1}))
        out = selection.decide(ctx({"csharp": 1.0}), self.filt, a, CFG, CAT)
        self.assertEqual(out["status"], "proceed")
        self.assertEqual(out["strategies"], ["railway-workflow", "boundary-parsing"])
        self.assertEqual(out["structures"], ["functional-core-shell"])  # ddd-aggregate conflicts

    def test_low_confidence_escalates_and_escalation_is_validated(self):
        a = self.answers(choice("railway-workflow", {"railway-workflow": 0.4, "none": 0.3}, conf=0.4),
                         choice("vertical-slice", {"vertical-slice": 0.9}, conf=0.9))
        out = selection.decide(ctx({"csharp": 1.0}), self.filt, a, CFG, CAT)
        self.assertEqual(out["status"], "escalate")
        bad = selection.from_escalation({"strategies": ["rm-rf"], "structures": ["functional-core-shell", "ddd-aggregate"]},
                                        self.filt, CAT, CFG, out)
        self.assertEqual(bad["status"], "handback")
        good = selection.from_escalation({"strategies": ["railway-workflow", "made-up"], "structures": ["vertical-slice"],
                                          "error_style": "nope"}, self.filt, CAT, CFG, out)
        self.assertEqual((good["status"], good["strategies"], good["error_style"]),
                         ("proceed", ["railway-workflow"], "result-types"))

    def test_none_strategy_and_forced_label(self):
        a = self.answers(choice("none", {"none": 0.9, "railway-workflow": 0.1}),
                         choice("vertical-slice", {"vertical-slice": 0.9}))
        self.assertEqual(selection.decide(ctx({"csharp": 1.0}), self.filt, a, CFG, CAT)["strategies"], [])
        forced = ctx({"csharp": 1.0}, labels=["strategy:decision-table"])
        self.assertEqual(selection.decide(forced, self.filt, a, CFG, CAT)["strategies"], ["decision-table"])


class RouteTests(unittest.TestCase):
    sel = {"strategies": ["railway-workflow"], "structures": ["vertical-slice"]}

    def route(self, complexity, risk=0.1, labels=(), sel=None):
        a = {"complexity": {"score": complexity}, "risky": {"noul": risk}}
        return routing.decide(ctx({"csharp": 1.0}, labels=labels), sel or self.sel, a, CFG)

    def test_tiers_and_bumps(self):
        self.assertEqual(self.route(0.3)["model"], "haiku")
        self.assertEqual(self.route(1.2)["model"], "sonnet")
        self.assertEqual(self.route(1.2, risk=0.9)["model"], "opus")
        combined = {"strategies": ["railway-workflow", "boundary-parsing"], "structures": ["vertical-slice"]}
        self.assertEqual(self.route(0.3, sel=combined)["model"], "sonnet")

    def test_architectural_needs_approval(self):
        self.assertEqual(self.route(2.8)["status"], "handback")
        self.assertEqual(self.route(2.8, labels=["ai-allow-large"])["model"], "opus")
        self.assertEqual(self.route(0.2, labels=["model:opus"])["model"], "opus")


class ComposeAndConformTests(unittest.TestCase):
    def test_compose_uses_language_files_and_existing_examples(self):
        sel = {"strategies": ["railway-workflow"], "structures": ["vertical-slice"], "error_style": "result-types"}
        cat_dir = str(AI / "catalog")
        existing = {"src/Features/Orders/PlaceOrder.cs"}
        out = compose.build(ctx({"csharp": 1.0}), sel, {"model": "sonnet"}, CAT, CFG,
                            (AI / "prompts" / "implement.md").read_text(), cat_dir,
                            read=lambda p: Path(p).read_text(),
                            exists=lambda p: p in existing or Path(p).is_file())
        sp = out["system_prompt"]
        self.assertIn("Railway-oriented workflow", sp)
        self.assertIn("**C# / .NET**", sp)
        self.assertIn("Reference implementation: `src/Features/Orders/PlaceOrder.cs`", sp)
        self.assertNotIn("{{", sp)
        self.assertIn("Bash(dotnet test:*)", out["allowed_tools"])
        self.assertIn("dotnet build -warnaserror", out["verify_script"])
        self.assertEqual(out["setups"], "dotnet")

    def test_conform_decision(self):
        sel = {"strategies": ["railway-workflow"], "structures": ["vertical-slice"]}
        ans = {qkey("conf", "railway-workflow"): {"score": 1.8}, qkey("conf", "vertical-slice"): {"score": 1.2},
               "scope_creep": {"noul": 0.2}}
        out = conform.decide(sel, ans, CFG, 500, verify_ok=True)
        self.assertFalse(out["ready"])
        self.assertIn("vertical-slice conformance 1.2 < 1.5", out["reasons"])
        self.assertEqual(conform.decide(sel, None, CFG, 0, True)["status"], "empty")


class DryRunTest(unittest.TestCase):
    """`triage run` end to end with JEV_MOCK=1 in a scratch C# repo."""

    def test_run_produces_outputs_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, work = Path(tmp) / "repo", Path(tmp) / "work"
            (repo / "src/Features/Orders").mkdir(parents=True)
            (repo / "src/Features/Orders/PlaceOrder.cs").write_text("class PlaceOrder {}")
            (repo / "src/Api.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk.Web"></Project>')
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            outputs = Path(tmp) / "gh-output"
            env = os.environ | {
                "PYTHONPATH": str(AI), "AI_DIR": str(AI), "AI_WORK": str(work), "JEV_MOCK": "1",
                "GITHUB_OUTPUT": str(outputs), "GITHUB_STEP_SUMMARY": str(Path(tmp) / "summary.md"),
                "AI_EVENT": "issues", "AI_NUMBER": "12", "AI_TITLE": "Place order flow",
                "AI_BODY": "Update src/Features/Orders/PlaceOrder.cs to validate and price the order.",
                "AI_ISSUE_LABELS": "ai-implement",
            }
            proc = subprocess.run([sys.executable, "-m", "triage", "run"], cwd=repo, env=env,
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = outputs.read_text()
            self.assertIn("status=proceed", out)
            self.assertIn("model=", out)
            rec = json.loads((work / "decision.json").read_text())
            self.assertEqual(rec["context"]["languages"], {"csharp": 1.0})
            self.assertEqual(rec["context"]["frameworks"], ["aspnetcore"])
            for f in ("system-prompt.md", "user-prompt.md", "verify.sh"):
                self.assertTrue((work / f).is_file(), f)


if __name__ == "__main__":
    unittest.main()
