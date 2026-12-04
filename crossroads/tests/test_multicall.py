"""Plan item 9: the combine rule (lib/crossroads/multicall.py) and the experiment script's offline path."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "jev_multicall.py"
sys.path.insert(0, str(ROOT / "lib"))

from crossroads import api, jev, multicall  # noqa: E402

PRICING = '''import datetime


def quote(order, customer, db):
    if order is None:
        return None
    total = 0
    for line in order["lines"]:
        total += line["qty"] * line["price"]
    if customer["tier"] == "gold" and order["region"] == "EU" and total > 1000:
        discount = 0.15
    elif customer["tier"] == "gold" and order["region"] == "EU":
        discount = 0.10
    elif customer["tier"] == "gold":
        discount = 0.08
    elif customer["tier"] == "silver" and total > 1000:
        discount = 0.05
    else:
        discount = 0.0
    if datetime.datetime.now().weekday() == 4:
        discount += 0.01
    db.save_quote(order["id"], total * (1 - discount))
    return total * (1 - discount)
'''
LADDER = 'elif customer["tier"] == "gold" and order["region"] == "EU":'
CLOCK = "if datetime.datetime.now().weekday() == 4:"


def proposal(title):
    return {"action": "refactor", "title": title, "technique": "Extract Function", "summary": "Moves the rule out. Then more.",
            "steps": ["one", "two"], "sketch": "def f(): ...", "files": ["src/pricing.py"], "behavior_change": False,
            "risk": "low", "leaves": "nothing"}


def pick(probs, confidence=None):
    top = max(probs, key=probs.get)
    if confidence is None:
        ranked = sorted(probs.values(), reverse=True)
        confidence = round((ranked[0] + ranked[0] - ranked[1]) / 2, 3)
    return {"pick": {"type": "choice", "choice": top, "confidence": confidence, "probabilities": probs}}


def load_script():
    if str(ROOT / "scripts") not in sys.path:
        sys.path.append(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("jev_multicall", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CombineTests(unittest.TestCase):
    def test_framing_changes_only_the_pick_instructions(self):
        questions = {"pick": {"type": "choice", "instructions": multicall.PLAIN, "criteria": {"proposal_1": "a", "leave": "b"}},
                     "fix_1": {"type": "score", "instructions": "x", "criteria": ["0", "1"]}}
        framed = multicall.framed(questions, "risk")
        self.assertEqual(framed["pick"]["instructions"], multicall.ANGLES["risk"])
        self.assertEqual(framed["pick"]["criteria"], questions["pick"]["criteria"])
        self.assertEqual(framed["fix_1"], questions["fix_1"])
        self.assertEqual(questions["pick"]["instructions"], multicall.PLAIN)  # the input is not changed
        with self.assertRaises(ValueError):
            multicall.framed(questions, "vibes")

    def test_agreeing_angles_sharpen_a_close_call(self):
        result = multicall.combine({"risk": pick({"proposal_1": 0.7, "proposal_2": 0.28, "leave": 0.02}),
                                    "readability": pick({"proposal_1": 0.75, "proposal_2": 0.23, "leave": 0.02}),
                                    "tests": pick({"proposal_1": 0.72, "proposal_2": 0.26, "leave": 0.02})})
        p = result["answers"]["pick"]["probabilities"]
        self.assertEqual(result["answers"]["pick"]["choice"], "proposal_1")
        self.assertGreater(p["proposal_1"], 0.7)
        self.assertFalse(result["disagreement"]["split"])
        self.assertLess(result["disagreement"]["max_spread"], 0.1)

    def test_split_angles_are_reported_not_hidden(self):
        result = multicall.combine({"risk": pick({"proposal_1": 0.1, "proposal_2": 0.05, "leave": 0.85}),
                                    "readability": pick({"proposal_1": 0.9, "proposal_2": 0.05, "leave": 0.05}),
                                    "tests": pick({"proposal_1": 0.8, "proposal_2": 0.1, "leave": 0.1})})
        d = result["disagreement"]
        self.assertTrue(d["split"])
        self.assertEqual(d["tops"], {"risk": "leave", "readability": "proposal_1", "tests": "proposal_1"})
        self.assertAlmostEqual(d["spread"]["proposal_1"], 0.8, places=3)
        self.assertAlmostEqual(d["max_spread"], 0.8, places=3)
        self.assertEqual(multicall.status(True, d["split"]), "clear_but_split")
        self.assertEqual(multicall.status(False, d["split"]), "close")
        self.assertEqual(multicall.status(None, False), "uncalibrated")

    def test_weights_follow_confidence(self):
        sure = pick({"proposal_1": 0.95, "leave": 0.05}, confidence=0.9)
        shrug = pick({"proposal_1": 0.4, "leave": 0.6}, confidence=0.3)
        result = multicall.combine({"a": sure, "b": shrug})
        self.assertEqual(result["weights"], {"a": 0.75, "b": 0.25})
        # 0.75 * 0.95 + 0.25 * 0.4 = 0.8125
        self.assertAlmostEqual(result["answers"]["pick"]["probabilities"]["proposal_1"], 0.812, delta=0.002)
        self.assertAlmostEqual(sum(result["answers"]["pick"]["probabilities"].values()), 1.0, delta=0.002)

    def test_missing_confidence_counts_once_and_zero_weights_fall_back_to_equal(self):
        result = multicall.combine({"a": pick({"proposal_1": 0.9, "leave": 0.1}, confidence=0.5),
                                    "b": {"pick": {"type": "choice", "choice": "leave", "confidence": None,
                                                   "probabilities": {"proposal_1": 0.0, "leave": 1.0}}}})
        self.assertEqual(result["weights"], {"a": 0.333, "b": 0.667})  # no confidence: weight 1 against 0.5
        zero = multicall.combine({"a": pick({"proposal_1": 0.5, "leave": 0.5}, confidence=0.0),
                                  "b": pick({"proposal_1": 0.6, "leave": 0.4}, confidence=0.0)})
        self.assertEqual(zero["weights"], {"a": 0.5, "b": 0.5})
        with self.assertRaises(ValueError):
            multicall.combine({"a": {"same": {"type": "noul", "noul": 0.1}}})

    def test_same_is_averaged_over_the_calls(self):
        a = pick({"proposal_1": 0.6, "proposal_2": 0.4}) | {"same": {"type": "noul", "noul": 0.1}}
        b = pick({"proposal_1": 0.6, "proposal_2": 0.4}) | {"same": {"type": "noul", "noul": 0.3}}
        self.assertAlmostEqual(multicall.combine({"a": a, "b": b})["answers"]["same"]["noul"], 0.2)


class ScriptTests(unittest.TestCase):
    """The script against a real case file in a throwaway git repository, offline."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name).resolve() / "repo"
        (self.project / "src").mkdir(parents=True)
        (self.project / "src" / "pricing.py").write_text(PRICING)
        git_env = {**os.environ, "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
        for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "init"]):
            subprocess.run(["git", "-C", str(self.project), *args], check=True, env=git_env, capture_output=True)
        env = {"CROSSROADS_PROJECT": str(self.project), "CROSSROADS_MOCK": "1"}
        opened = api.open_case({"file": "src/pricing.py", "unit": "quote", "task": "add a tier",
                                "smells": [{"id": "if_ladder", "quote": LADDER}, {"id": "io_mixed_with_logic", "quote": CLOCK}]}, env)
        self.case_id = opened["case_id"]
        api.judge_case({"case_id": self.case_id, "open_proposal": proposal("Open idea"),
                        "catalog_proposal": proposal("Catalog idea")}, env)
        api.choose({"case_id": self.case_id, "pick": "catalog", "by": "human"}, env)
        self.case_file = self.project / ".crossroads" / "cases" / f"{self.case_id}.json"
        self.out = Path(self.tmp.name) / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *args, ask=None, env=None):
        script = load_script()
        with redirect_stdout(io.StringIO()) as printed:
            code = script.main([str(self.case_file), "--out", str(self.out), *args], env=env or {}, ask=ask)
        report = json.loads((self.out / "report.json").read_text(encoding="utf-8")) if code == 0 else None
        return code, report, printed.getvalue()

    def test_refuses_without_a_key(self):
        env = {k: v for k, v in os.environ.items() if k not in ("TYPESAFE_API_KEY", "CROSSROADS_MOCK")}
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.case_file)], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(result.returncode, 2)
        self.assertIn("TYPESAFE_API_KEY", result.stderr)

    def test_mock_run_end_to_end(self):
        env = {k: v for k, v in os.environ.items() if k not in ("TYPESAFE_API_KEY", "CROSSROADS_MOCK")}
        result = subprocess.run([sys.executable, str(SCRIPT), "--mock", "--out", str(self.out), str(self.case_file)],
                                capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        row = report["rows"][0]
        self.assertEqual((report["mode"], report["min_margin"]), ("mock", 0.45))
        self.assertEqual(len(row["code_from"]), 40)  # auto: the commit before the case was opened
        self.assertEqual(row["quotes_on_their_lines"], "2/2")
        self.assertEqual(set(row["angles"]), set(multicall.ANGLES))
        # The mock answers every call alike, so the angles agree and the combined verdict equals the single one.
        self.assertEqual(row["combined"]["pick"], row["single"]["pick"])
        self.assertFalse(row["combined"]["disagreement"]["split"])
        self.assertEqual(row["chooser_pick"], "catalog")
        self.assertTrue((self.out / "report.md").is_file())
        packet = json.loads(Path(row["standin_packet"]).read_text(encoding="utf-8"))
        self.assertEqual(set(packet), {"state", "questions", "answer_form"})
        self.assertEqual(set(packet["questions"]["pick"]["criteria"]), {"proposal_1", "proposal_2", "leave"})

    def test_split_angles_and_the_standin_on_the_same_packet(self):
        seen = []

        def ask(state, questions):
            seen.append(questions["pick"]["instructions"])
            angle = next((name for name, text in multicall.ANGLES.items() if text == questions["pick"]["instructions"]), "plain")
            probs = {"plain": {"proposal_1": 0.5, "proposal_2": 0.45, "leave": 0.05},
                     "risk": {"proposal_1": 0.1, "proposal_2": 0.1, "leave": 0.8},
                     "readability": {"proposal_1": 0.9, "proposal_2": 0.05, "leave": 0.05},
                     "tests": {"proposal_1": 0.85, "proposal_2": 0.1, "leave": 0.05}}[angle]
            return jev.mock(questions, pick(probs))

        answers = Path(self.tmp.name) / "standin.json"
        answers.write_text(json.dumps({self.case_id: {"pick": "proposal_2", "same": False, "fix_1": 2, "fit_1": 2, "risk_1": 1,
                                                      "fix_2": 3, "fit_2": 3, "risk_2": 0}}))
        code, report, printed = self.run_main("--standin-answers", str(answers), ask=ask)
        self.assertEqual(code, 0)
        self.assertEqual(seen[0], multicall.PLAIN)
        self.assertEqual(len(seen), 1 + len(multicall.ANGLES))
        row = report["rows"][0]
        self.assertEqual(row["single"]["status"], "close")
        self.assertTrue(row["combined"]["disagreement"]["split"])
        self.assertEqual(row["combined"]["disagreement"]["tops"]["risk"], "leave")
        self.assertIn(row["combined"]["status"], ("close", "clear_but_split"))
        self.assertIn("standin", row)
        self.assertFalse(row["standin"]["agrees_with_single"])
        s = report["summary"]
        self.assertEqual((s["judged"], s["single_close"], s["combined_split"], s["standin_compared"]), (1, 1, 1, 1))
        self.assertIn("angle risk: leave", printed)

    def test_a_failed_angle_is_data(self):
        def ask(state, questions):
            if questions["pick"]["instructions"] == multicall.ANGLES["tests"]:
                raise jev.DeciderError("Jev request failed (HTTP 503: busy)")
            return jev.mock(questions)

        code, report, _ = self.run_main(ask=ask)
        row = report["rows"][0]
        self.assertIn("HTTP 503", row["angles"]["tests"]["error"])
        self.assertEqual(set(row["combined"]["weights"]), {"risk", "readability"})

    def test_refactored_code_is_noticed(self):
        (self.project / "src" / "pricing.py").write_text("\n\n" + PRICING)
        _, report, _ = self.run_main("--mock", "--at", "worktree")
        self.assertIn("not what was judged", report["rows"][0]["skipped"])
        _, report, _ = self.run_main("--mock")  # auto still reads the commit
        self.assertNotIn("skipped", report["rows"][0])
        _, report, _ = self.run_main("--mock", "--at", "worktree", "--allow-stale")
        self.assertEqual(report["rows"][0]["quotes_on_their_lines"], "0/2")

    def test_a_path_outside_cases_is_skipped(self):
        script = load_script()
        stray = Path(self.tmp.name) / "stray.json"
        stray.write_text("{}")
        with redirect_stdout(io.StringIO()):
            code = script.main([str(stray), "--mock", "--out", str(self.out)], env={})
        report = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertIn("not under", report["rows"][0]["skipped"])


if __name__ == "__main__":
    unittest.main()
