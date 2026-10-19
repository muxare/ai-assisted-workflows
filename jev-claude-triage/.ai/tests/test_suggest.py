"""`triage suggest`: signals on known-smelly fixtures, clean code stays quiet, ranking, mapping, judge, CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

AI = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(AI))

try:
    import tree_sitter  # noqa: F401
    HAVE_TS = True
except ImportError:
    HAVE_TS = False

from triage import catalog  # noqa: E402
from triage.jev import qkey  # noqa: E402

CFG = tomllib.loads((AI / "config.toml").read_text())
CAT = catalog.load(AI / "catalog")

# function -> smells it must have (a subset check; extra smells are reported separately)
EXPECTED = {
    "AlarmService.Escalate": {"if_ladder", "io_mixed_with_logic"},
    "AlarmService.HandleAck": {"state_dispatch"},
    "AlarmService.Notify": {"unstructured_concurrency", "vendor_call_in_logic"},
    "AlarmService.CriticalIds": {"manual_collection_loop"},
    "Alarm": {"anemic_model"},
    "placeOrder": {"interleaved_error_checks", "repeated_guards", "raw_input_types"},
    "describe": {"lookup_switch"},
    "syncAll": {"unstructured_concurrency", "vendor_call_in_logic"},
    "daily_report": {"manual_collection_loop", "raw_input_types", "deep_nesting"},
    "update_device": {"state_dispatch"},
    "poll": {"unstructured_concurrency"},
}
CLEAN = {"AlarmService.Add", "canCancel", "add", "fetch"}


@unittest.skipUnless(HAVE_TS, "pip install -r .ai/requirements-suggest.txt")
class SignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from triage import suggest
        cls.suggest = suggest
        cls.units = suggest.analyze(sorted(FIX.iterdir()), CFG)
        cls.by_name = {}
        for u in cls.units:
            cls.by_name.setdefault(u["name"], u)

    def smells(self, name):
        return {s["id"] for s in self.by_name[name]["smells"]}

    def test_expected_smells(self):
        for name, expected in EXPECTED.items():
            with self.subTest(name=name):
                self.assertLessEqual(expected, self.smells(name))

    def test_clean_code_is_quiet(self):
        for name in CLEAN:
            with self.subTest(name=name):
                self.assertEqual(self.smells(name), set())

    def test_cognitive_complexity(self):
        self.assertEqual(self.by_name["AlarmService.Escalate"]["metrics"]["cognitive"], 11)
        self.assertEqual(self.by_name["daily_report"]["metrics"]["max_nesting"], 4)

    def test_rank_and_map(self):
        ranked = self.suggest.rank(self.units, CFG)
        self.assertEqual(ranked[0]["name"], "AlarmService.Escalate")
        self.assertNotIn("canCancel", [u["name"] for u in ranked])
        ids = [c["id"] for c in self.suggest.map_to_catalog(self.by_name["placeOrder"], CAT)]
        self.assertEqual(set(ids), {"railway-workflow", "boundary-parsing"})
        py_anemic = dict(self.by_name["Alarm"], language="python")
        self.assertEqual(self.suggest.map_to_catalog(py_anemic, CAT), [])  # ddd-aggregate is C#/TS only

    def test_csharp_snippet_without_class(self):
        from triage import signals
        src = b"""void Ship(Order order) {
            switch (order.Status) {
                case "paid": order.Status = "shipped"; break;
                case "new": throw new InvalidOperationException("not paid");
                case "shipped": throw new InvalidOperationException("already shipped");
            }
        }"""
        units, _ = signals.analyze_file("<stdin>", src, "csharp", "csharp", CFG["suggest"]["thresholds"])
        self.assertIn("state_dispatch", {s["id"] for u in units for s in u["smells"]})


class JudgeTests(unittest.TestCase):
    cands = [{"id": "decision-table", "name": "Decision table", "because": ["if_ladder"]},
             {"id": "functional-core-shell", "name": "FC/IS", "because": ["io_mixed_with_logic"]}]

    def answers(self, dt, fcis, fine):
        return {qkey("help", "decision-table"): {"noul": dt}, qkey("help", "functional-core-shell"): {"noul": fcis},
                "fine": {"noul": fine}}

    def test_threshold_and_fine(self):
        from triage.suggest import judge_decide
        out = judge_decide(self.cands, self.answers(0.85, 0.4, 0.2), CFG)
        self.assertEqual((out["verdict"], [c["id"] for c in out["suggestions"]]), ("suggest", ["decision-table"]))
        self.assertEqual(judge_decide(self.cands, self.answers(0.9, 0.9, 0.7), CFG)["verdict"], "fine")
        self.assertEqual(judge_decide(self.cands, self.answers(0.3, 0.2, 0.1), CFG)["verdict"], "below_threshold")


@unittest.skipUnless(HAVE_TS, "pip install -r .ai/requirements-suggest.txt")
class CliTests(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        env = os.environ | {"PYTHONPATH": str(AI), "AI_DIR": str(AI), "JEV_MOCK": "1"}
        return subprocess.run([sys.executable, "-m", "triage", "suggest", *args], input=stdin, env=env,
                              capture_output=True, text=True)

    def test_folder_json_with_judge(self):
        proc = self.run_cli(str(FIX), "--json", "--judge", "--top", "3")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["files"], 3)
        self.assertTrue(all(r["judged"] for r in data["results"]))
        self.assertNotIn("code", data["results"][0])

    def test_snippet_needs_lang(self):
        self.assertEqual(self.run_cli("-", stdin="def f(): pass\n").returncode, 2)
        ok = self.run_cli("-", "--lang", "python", stdin="def f(x: dict):\n    return x\n")
        self.assertIn("raw_input_types", ok.stdout)


if __name__ == "__main__":
    unittest.main()
