"""Rules and gates, with crafted inputs. No network, no model."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from crossroads import api, card, ground, jev, judge, stats, tracks  # noqa: E402
from crossroads.config import ConfigError, load_catalog, load_config, merge, parse_catalog  # noqa: E402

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
LIMITS = {"max_smells": 6, "min_quote_chars": 6, "other_weight": 2, "max_unit_lines": 250}
JUDGE = {"min_margin": 0.45, "same_threshold": 0.8}


def proposal(title="Do the thing", action="refactor", **over):
    base = {"action": action, "title": title, "technique": "Extract Function", "summary": "Moves the rule out. Then more.",
            "steps": ["one", "two"], "sketch": "def f(): ...", "files": ["src/pricing.py"], "behavior_change": False,
            "risk": "low", "leaves": "nothing"}
    return {**base, **over}


def case(case_id="20261128-080000-aaaaaa", entry="decision-table"):
    return {"id": case_id, "file": "src/pricing.py", "unit": "quote", "start": 4, "end": 23, "lang": "python", "task": "",
            "smells": [{"id": "if_ladder", "cue": "c", "weight": 3, "in_catalog": True, "line": 12, "quote": LADDER, "note": ""}],
            "catalog": {"entry": entry, "picked_by": "jev"}}


def choice(pick, probs, confidence=0.7):
    return {"type": "choice", "choice": pick, "confidence": confidence, "probabilities": probs}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(None, {})
        self.catalog = load_catalog(self.cfg)

    def test_bundled_catalog_is_valid_and_every_entry_reachable(self):
        self.assertEqual(len(self.catalog.entries), 15)
        self.assertEqual(len(self.catalog.smells), 20)
        for entry in self.catalog.entries.values():
            self.assertIn("**Fits when**", entry.card)
            self.assertIn("**Done when**", entry.card)

    def test_problems_are_reported_together(self):
        data = {"smells": {"a_b": {"cue": "", "points_to": ["nope"], "weight": 0}},
                "entries": {"lonely-one": {"kind": "strategy", "title": "T", "summary": "S"}}}
        with self.assertRaises(ConfigError) as caught:
            parse_catalog(data, {}, "test")
        text = str(caught.exception)
        for part in ("missing cue", "unknown entry 'nope'", "weight must be", "no card", "no smell points to it"):
            self.assertIn(part, text)

    def test_project_config_overrides_and_env_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / ".crossroads").mkdir()
            (project / ".crossroads" / "config.toml").write_text('chooser = "agent"\n[judge]\nmin_margin = 0.3\n')
            cfg = load_config(project, {})
            self.assertEqual((cfg["chooser"], cfg["judge"]["min_margin"], cfg["judge"]["same_threshold"]), ("agent", 0.3, 0.8))
            self.assertEqual(load_config(project, {"CROSSROADS_CHOOSER": "handoff"})["chooser"], "handoff")
            with self.assertRaises(ConfigError):
                load_config(project, {"CROSSROADS_DECIDER": "gpt"})

    def test_smell_languages_and_catalog_version_are_parsed(self):
        cards = {"one": "card"}
        data = {"version": "2026-12-03.1",
                "smells": {"go_less": {"cue": "c", "points_to": ["one"], "languages": ["python", "typescript"]},
                           "anywhere": {"cue": "c", "points_to": ["one"]}},
                "entries": {"one": {"kind": "idiom", "title": "T", "summary": "S", "languages": ["typescript"]}}}
        catalog = parse_catalog(data, cards, "test")
        self.assertEqual(catalog.version, "2026-12-03.1")
        self.assertEqual((catalog.smells["go_less"].languages, catalog.smells["anywhere"].languages), (("python", "typescript"), ()))
        self.assertEqual([catalog.smells["go_less"].offered(lang) for lang in ("python", "javascript", "go")], [True, True, False])
        self.assertTrue(catalog.smells["anywhere"].offered("go"))
        self.assertEqual(parse_catalog({k: v for k, v in data.items() if k != "version"}, cards, "test").version, "")
        bad = {**data, "version": 3, "smells": {**data["smells"], "x_y": {"cue": "c", "points_to": ["one"], "languages": ["javascript"]}}}
        bad["smells"]["anywhere"] = {"cue": "c", "points_to": ["one"], "languages": "go"}
        with self.assertRaises(ConfigError) as caught:
            parse_catalog(bad, cards, "test")
        for part in ("version must be a string", "smell anywhere: languages must be a list", "list 'typescript', not 'javascript'"):
            self.assertIn(part, str(caught.exception))

    def test_bundled_catalog_scopes_the_go_mismatches(self):
        self.assertTrue(self.catalog.version)
        for smell_id in ("interleaved_error_checks", "manual_collection_loop"):
            smell = self.catalog.smells[smell_id]
            self.assertFalse(smell.offered("go"))
            self.assertTrue(all(smell.offered(lang) for lang in ("python", "typescript", "javascript", "csharp")))

    def test_merge_is_deep_and_leaves_inputs_alone(self):
        base = {"a": {"x": 1, "y": 2}, "b": 1}
        self.assertEqual(merge(base, {"a": {"y": 3}}), {"a": {"x": 1, "y": 3}, "b": 1})
        self.assertEqual(base["a"]["y"], 2)


class GroundTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog(load_config(None, {}))
        self.lines = PRICING.split("\n")

    def run_ground(self, observed, start=4, end=23, lang="python"):
        return ground.ground(observed, self.lines, start, end, self.catalog, LIMITS, lang)

    def test_exact_quote_is_grounded_with_its_line(self):
        grounded, dropped = self.run_ground([{"id": "if_ladder", "quote": "   " + LADDER + "  ", "note": "n"}])
        self.assertEqual((grounded[0]["id"], grounded[0]["line"], dropped), ("if_ladder", 12, []))

    def test_invented_quote_is_dropped(self):
        grounded, dropped = self.run_ground([{"id": "if_ladder", "quote": "if customer.is_gold():", "note": ""}])
        self.assertEqual(grounded, [])
        self.assertIn("not found", dropped[0]["reason"])

    def test_quote_outside_the_unit_is_dropped(self):
        grounded, dropped = self.run_ground([{"id": "long_function", "quote": "import datetime", "note": ""}])
        self.assertEqual(grounded, [])

    def test_unknown_id_dropped_but_other_prefix_accepted(self):
        grounded, dropped = self.run_ground([
            {"id": "spaghetti", "quote": LADDER},
            {"id": "other:feature-envy", "quote": 'db.save_quote(order["id"], total * (1 - discount))'},
            {"id": "other:Bad Name", "quote": LADDER},
        ])
        self.assertEqual([s["id"] for s in grounded], ["other:feature-envy"])
        self.assertFalse(grounded[0]["in_catalog"])
        self.assertEqual(len(dropped), 2)

    def test_short_quote_duplicate_and_ranking(self):
        grounded, dropped = self.run_ground([
            {"id": "deep_nesting", "quote": "total = 0"},
            {"id": "if_ladder", "quote": LADDER},
            {"id": "if_ladder", "quote": LADDER},
            {"id": "long_function", "quote": "else:"},
        ])
        self.assertEqual([s["id"] for s in grounded], ["if_ladder", "deep_nesting"])
        self.assertEqual(sorted(d["id"] for d in dropped), ["if_ladder", "long_function"])

    def test_smell_from_another_language_becomes_other(self):
        quote = 'db.save_quote(order["id"], total * (1 - discount))'
        grounded, dropped = self.run_ground([{"id": "interleaved_error_checks", "quote": quote, "note": "n"},
                                             {"id": "if_ladder", "quote": LADDER}], lang="go")
        self.assertEqual(dropped, [])
        self.assertEqual([s["id"] for s in grounded], ["if_ladder", "other:interleaved-error-checks"])
        moved = grounded[1]
        self.assertEqual((moved["in_catalog"], moved["weight"], moved["outside_languages"]), (False, LIMITS["other_weight"], "interleaved_error_checks"))
        self.assertIn("not offered for go", moved["cue"])
        self.assertEqual(tracks.candidates(grounded, self.catalog, "go"), [{"entry": "decision-table", "title": "Decision table", "weight": 3, "via": ["if_ladder"]}])
        grounded, _ = self.run_ground([{"id": "interleaved_error_checks", "quote": quote}], lang="javascript")
        self.assertEqual((grounded[0]["id"], grounded[0]["in_catalog"]), ("interleaved_error_checks", True))
        self.assertNotIn("outside_languages", grounded[0])

    def test_language_and_numbering(self):
        self.assertEqual((ground.language("a/b.tsx"), ground.language("X.cs"), ground.language("Makefile")), ("typescript", "csharp", "unknown"))
        self.assertEqual([ground.language(f"a.{ext}") for ext in ("js", "jsx", "mjs", "cjs")], ["javascript"] * 4)
        self.assertEqual(ground.numbered(["a", "b", "c"], 2, 3), "2  b\n3  c")


class TrackTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog(load_config(None, {}))
        self.smells = [{"id": "if_ladder"}, {"id": "lookup_switch"}, {"id": "io_mixed_with_logic"}, {"id": "other:x"}, {"id": "deep_nesting"}]

    def test_candidates_sum_weights_across_smells(self):
        cands = tracks.candidates(self.smells, self.catalog, "python")
        self.assertEqual([(c["entry"], c["weight"]) for c in cands], [("decision-table", 5), ("functional-core-shell", 3)])

    def test_javascript_is_scoped_as_typescript(self):
        data = {"smells": {"loop": {"cue": "c", "points_to": ["ts-only", "py-only"], "languages": ["python", "typescript"]}},
                "entries": {"ts-only": {"kind": "idiom", "title": "TS", "summary": "S", "languages": ["typescript"]},
                            "py-only": {"kind": "idiom", "title": "PY", "summary": "S", "languages": ["python"]}}}
        catalog = parse_catalog(data, {"ts-only": "card", "py-only": "card"}, "test")
        entries = lambda lang: [c["entry"] for c in tracks.candidates([{"id": "loop"}], catalog, lang)]
        self.assertEqual((entries("javascript"), entries("typescript"), entries("python"), entries("go")),
                         (["ts-only"], ["ts-only"], ["py-only"], []))

    def test_pick_question_always_offers_none(self):
        cands = tracks.candidates(self.smells, self.catalog, "python")
        question = tracks.pick_question(cands, self.catalog)["entry"]
        self.assertEqual(list(question["criteria"]), ["decision-table", "functional-core-shell", "none"])

    def test_decide_pick(self):
        cands = tracks.candidates(self.smells, self.catalog, "python")
        jev_pick = tracks.decide_pick(cands, choice("functional-core-shell", {"functional-core-shell": 0.7, "decision-table": 0.2, "none": 0.1}), self.catalog)
        self.assertEqual((jev_pick["entry"], jev_pick["picked_by"], jev_pick["p"]), ("functional-core-shell", "jev", 0.7))
        self.assertEqual((jev_pick["margin"], jev_pick["runner_up"], jev_pick["close"]), (0.5, "decision-table", None))
        close = tracks.decide_pick(cands, choice("functional-core-shell", {"functional-core-shell": 0.57, "decision-table": 0.43, "none": 0.0}, 0.35), self.catalog, 0.45)
        self.assertEqual((close["entry"], close["margin"], close["close"]), ("functional-core-shell", 0.14, True))
        self.assertFalse(tracks.decide_pick(cands, choice("functional-core-shell", {"functional-core-shell": 0.8, "decision-table": 0.2}), self.catalog, 0.45)["close"])
        none = tracks.decide_pick(cands, choice("none", {"none": 0.8}), self.catalog)
        self.assertEqual((none["entry"], none["picked_by"]), (None, "jev"))
        injected = tracks.decide_pick(cands, choice("rewrite-in-rust", {}), self.catalog)
        self.assertIsNone(injected["entry"])
        rule = tracks.decide_pick(cands, None, self.catalog)
        self.assertEqual((rule["entry"], rule["picked_by"]), ("decision-table", "rule"))
        self.assertEqual(tracks.decide_pick([], None, self.catalog)["picked_by"], "none")

    def test_briefs_keep_the_tracks_apart(self):
        c = case()
        open_brief = tracks.brief_open(c)
        entry = self.catalog.entries["decision-table"]
        catalog_brief = tracks.brief_catalog(c, entry.card, entry.title)
        self.assertNotIn("Decision table", open_brief)
        self.assertNotIn("decision-table", open_brief)
        self.assertIn("Fits when", catalog_brief)
        for brief in (open_brief, catalog_brief):
            self.assertIn(LADDER, brief)
            self.assertIn('"behavior_change"', brief)

    def test_proposal_accepts_fenced_text_and_clips(self):
        text = "Here is my proposal:\n```json\n" + json.dumps(proposal(title="T" * 200)) + "\n```\nHope it helps."
        clean, errors = tracks.validate_proposal(text, "open")
        self.assertEqual(errors, [])
        self.assertEqual(len(clean["title"]), 80)

    def test_proposal_problems_are_listed(self):
        bad = proposal(title="", steps=[], files=["/etc/passwd", "../x.py"], behavior_change="no")
        clean, errors = tracks.validate_proposal(bad, "catalog")
        self.assertIsNone(clean)
        joined = " | ".join(errors)
        for part in ('"title" is empty', '"steps" needs 1 to 7', "'/etc/passwd' must be relative", "'../x.py' must be relative", '"behavior_change"'):
            self.assertIn(part, joined)
        self.assertEqual(tracks.validate_proposal("no json here", "open")[1], ["open proposal: no JSON object found"])

    def test_leave_needs_no_steps(self):
        clean, errors = tracks.validate_proposal({"action": "leave", "title": "Leave it", "summary": "Unit is deleted next sprint."}, "open")
        self.assertEqual((errors, clean["action"], clean["steps"]), ([], "leave", []))


class JudgeTests(unittest.TestCase):
    def packet(self, case_id="20261128-080000-aaaaaa", **proposals):
        proposals = proposals or {"open": proposal("Open idea"), "catalog": proposal("Catalog idea")}
        return judge.packet(case(case_id), proposals, "4  def quote(): ...")

    def test_packet_is_blind(self):
        pkt = self.packet()
        text = json.dumps({"state": pkt["state"], "questions": pkt["questions"]}).lower()
        for word in ("catalog", "open track", "by the book", "jev", '"open"'):
            self.assertNotIn(word, text.replace("catalog idea", "").replace("open idea", ""))
        self.assertEqual(sorted(pkt["slots"].values()), ["catalog", "open"])
        self.assertEqual(sorted(pkt["questions"]), ["fit_1", "fit_2", "fix_1", "fix_2", "pick", "risk_1", "risk_2", "same"])

    def test_order_is_fixed_per_case_and_both_orders_occur(self):
        seen = {tuple(judge.order(f"20261128-08000{i}-aaaaaa", ["catalog", "open"])) for i in range(10)}
        self.assertEqual(seen, {("catalog", "open"), ("open", "catalog")})
        self.assertEqual(judge.order("x", ["catalog", "open"]), judge.order("x", ["catalog", "open"]))
        self.assertEqual(judge.order("x", ["open"]), ["open"])

    def test_probabilities_map_back_to_tracks(self):
        pkt = self.packet()
        first, second = pkt["order"]
        answers = {"pick": choice("proposal_2", {"proposal_1": 0.2, "proposal_2": 0.7, "leave": 0.1}, 0.8),
                   "same": {"type": "noul", "noul": 0.1},
                   **{f"{k}_{i}": {"type": "score", "score": 1.0 + i, "confidence": 0.9} for k in ("fix", "fit", "risk") for i in (1, 2)}}
        verdict = judge.decide(pkt, answers, JUDGE, "jev", True)
        self.assertEqual(verdict["pick"], second)
        self.assertEqual((verdict["p"][first], verdict["p"][second], verdict["p"]["leave"]), (0.2, 0.7, 0.1))
        self.assertTrue(verdict["clear"])
        self.assertFalse(verdict["merged"])
        self.assertEqual(verdict["scores"][second], {"fix": 3.0, "fit": 3.0, "risk": 3.0})

    def test_clear_depends_on_the_margin_alone(self):
        pkt = self.packet()

        def verdict(probs, confidence):
            return judge.decide(pkt, {"pick": choice("proposal_1", probs, confidence), "same": {"type": "noul", "noul": 0.0}}, JUDGE, "jev", True)

        thin = verdict({"proposal_1": 0.70, "proposal_2": 0.30, "leave": 0.0}, 0.9)
        self.assertEqual((thin["margin"], thin["clear"]), (0.4, False))
        live = verdict({"proposal_1": 0.73, "proposal_2": 0.26, "leave": 0.01}, 0.1)
        self.assertEqual((live["margin"], live["clear"]), (0.47, True))

    def test_same_change_merges_and_margin_uses_the_sum(self):
        pkt = self.packet()
        answers = {"pick": choice("proposal_1", {"proposal_1": 0.45, "proposal_2": 0.40, "leave": 0.15}, 0.9), "same": {"type": "noul", "noul": 0.9}}
        verdict = judge.decide(pkt, answers, JUDGE, "jev", True)
        self.assertTrue(verdict["merged"])
        self.assertTrue(verdict["clear"])
        options = card.options(case(), {"open": proposal("Open idea"), "catalog": proposal("Catalog idea")}, verdict)
        self.assertEqual([o["id"] for o in options], ["agreed", "leave"])
        self.assertIn("p 0.85", options[0]["description"])

    def test_one_live_proposal_and_a_leave_argument(self):
        pkt = self.packet(open=proposal("Open idea"), catalog=proposal("No fit", action="leave", summary="Card does not fit."))
        self.assertEqual(pkt["slots"], {"proposal_1": "open"})
        self.assertNotIn("same", pkt["questions"])
        self.assertEqual(pkt["state"]["argument_for_leaving_it"], ["Card does not fit."])
        verdict = judge.decide(pkt, {"pick": choice("leave", {"proposal_1": 0.3, "leave": 0.7}, 0.7)}, JUDGE, "jev", True)
        self.assertEqual((verdict["pick"], verdict["p"]), ("leave", {"open": 0.3, "leave": 0.7}))

    def test_nothing_to_judge(self):
        pkt = self.packet(open=proposal(action="leave"))
        self.assertEqual(pkt["questions"], {})
        verdict = judge.decide(pkt, None, JUDGE, "jev", True)
        self.assertEqual((verdict["pick"], verdict["decider"]), ("leave", "none"))

    def test_answer_outside_the_options_is_refused(self):
        with self.assertRaises(judge.JudgeError):
            judge.decide(self.packet(), {"pick": choice("proposal_3", {})}, JUDGE, "jev", True)
        with self.assertRaises(judge.JudgeError):
            judge.decide(self.packet(), {}, JUDGE, "jev", True)

    def test_standin_answers_are_checked_and_carry_no_probability_claim(self):
        pkt = self.packet()
        good = {"pick": "proposal_1", "same": False, **{f"{k}_{i}": 2 for k in ("fix", "fit", "risk") for i in (1, 2)}}
        answers, errors = judge.normalize_standin("```json\n" + json.dumps(good) + "\n```", pkt["questions"])
        self.assertEqual(errors, [])
        verdict = judge.decide(pkt, answers, JUDGE, "claude", False)
        self.assertEqual((verdict["calibrated"], verdict["clear"], verdict["confidence"]), (False, None, None))
        bad = {**good, "pick": "the first one", "same": "no", "fix_1": 7, "fit_2": True}
        _, errors = judge.normalize_standin(bad, pkt["questions"])
        self.assertEqual(len(errors), 4)


class CardTests(unittest.TestCase):
    def test_card_shows_both_tracks_verdict_and_blindness(self):
        proposals = {"open": proposal("Open idea", sketch="open sketch"), "catalog": proposal("Catalog | idea")}
        pkt = judge.packet(case(), proposals, "code")
        answers = {"pick": choice("proposal_1", {"proposal_1": 0.75, "proposal_2": 0.2, "leave": 0.05}, 0.7), "same": {"type": "noul", "noul": 0.2},
                   "fix_1": {"type": "score", "score": 2.4}, "fix_2": {"type": "score", "score": 1.0}}
        verdict = judge.decide(pkt, answers, JUDGE, "jev", True)
        text = card.render(case(), proposals, verdict)
        for part in ("| Proposal | Catalog \\| idea | Open idea |", "**Jev's verdict:**", "margin 0.55), clear", "Judged blind", "open sketch", "Removes the cause"):
            self.assertIn(part, text)
        options = card.options(case(), proposals, verdict)
        self.assertEqual([o["id"] for o in options], ["catalog", "open", "leave"])
        marked = [o["id"] for o in options if "the judge's pick" in o["description"]]
        self.assertEqual(marked, [verdict["pick"]])

    def test_options_flag_a_clear_verdict_override(self):
        proposals = {"open": proposal("Open idea"), "catalog": proposal("Catalog idea")}

        def flags(**verdict):
            base = {"decider": "jev", "pick": "open", "clear": True, "merged": False, "calibrated": True, "p": {}}
            return {o["id"]: o["overrides_clear_verdict"] for o in card.options(case(), proposals, {**base, **verdict})}

        self.assertEqual(flags(), {"catalog": True, "open": False, "leave": True})
        self.assertEqual(flags(clear=False), {"catalog": False, "open": False, "leave": False})
        self.assertEqual(flags(clear=None, calibrated=False), {"catalog": False, "open": False, "leave": False})
        self.assertEqual(flags(merged=True, p={"open": 0.4, "catalog": 0.3, "leave": 0.3}), {"agreed": False, "leave": True})
        self.assertEqual(flags(pick="leave"), {"catalog": True, "open": True, "leave": False})
        self.assertEqual(flags(decider="none", pick="leave"), {"catalog": False, "open": False, "leave": False})
        # The flag and the logged followed_verdict come from one rule.
        self.assertIsNone(card.follows_verdict("open", {"decider": "none", "pick": "leave"}))
        self.assertTrue(card.follows_verdict("catalog", {"decider": "jev", "pick": "open", "merged": True}))

    def test_card_without_catalog_entry(self):
        c = case(entry=None)
        c["catalog"]["reason"] = "no catalog entry maps to these smells"
        proposals = {"open": proposal("Open idea")}
        verdict = judge.decide(judge.packet(c, proposals, "code"), {"pick": choice("proposal_1", {"proposal_1": 0.8, "leave": 0.2})}, JUDGE, "jev", True)
        text = card.render(c, proposals, verdict)
        self.assertIn("**Catalog track:** no proposal (no catalog entry maps to these smells).", text)
        self.assertNotIn("Judged blind", text)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name).resolve()
        (self.project / "src").mkdir()
        (self.project / "src" / "pricing.py").write_text(PRICING)
        self.env = {"CROSSROADS_PROJECT": str(self.project), "CROSSROADS_MOCK": "1"}
        self.smells = [{"id": "if_ladder", "quote": LADDER, "note": "five branches"}, {"id": "io_mixed_with_logic", "quote": CLOCK}]

    def tearDown(self):
        self.tmp.cleanup()

    def open(self, env=None, **over):
        args = {"file": "src/pricing.py", "unit": "quote", "smells": self.smells, "task": "add a tier", **over}
        return api.open_case(args, env or self.env)

    def test_full_run_with_scripted_decider(self):
        opened = self.open()
        self.assertEqual((opened["status"], opened["lines"], opened["catalog"]["entry"]), ("open", [4, 23], "decision-table"))
        self.assertIn("BY THE BOOK", opened["briefs"]["catalog"])
        judged = api.judge_case({"case_id": opened["case_id"], "open_proposal": json.dumps(proposal("Open idea")),
                                 "catalog_proposal": proposal("Catalog idea")}, self.env)
        self.assertEqual(judged["status"], "judged")
        self.assertEqual(judged["verdict"]["decider"], "mock")
        self.assertEqual(opened["asked"], "crossroads: asked Jev (mock) which catalog entry (decision-table, functional-core-shell, or none) would make `quote` easier to change.")
        self.assertEqual(judged["asked"], "crossroads: asked Jev (mock) which of two unnamed proposals for `quote` to carry out, or to leave it as it is.")
        self.assertIn("Mock decider's verdict", judged["card"])
        refused = api.choose({"case_id": opened["case_id"], "pick": "open", "by": "agent", "reason": "ok"}, self.env)
        self.assertIn("must give its reason", refused["error"])
        refused = api.choose({"case_id": opened["case_id"], "pick": "both", "by": "human"}, self.env)
        self.assertIn("pick must be one of: catalog, open, leave", refused["error"])
        chosen = api.choose({"case_id": opened["case_id"], "pick": "open", "by": "human"}, self.env)
        self.assertEqual(chosen["status"], "chosen")
        record = json.loads((self.project / ".crossroads" / "decisions.jsonl").read_text().splitlines()[0])
        self.assertEqual(record["catalog_version"], load_catalog(load_config(None, {})).version)
        flagged = next(o for o in judged["options"] if o["id"] == "open")["overrides_clear_verdict"]
        self.assertEqual(record["overrode_clear_verdict"], flagged)
        self.assertEqual(record["overrode_clear_verdict"], bool(record["clear"]) and record["followed_verdict"] is False)
        self.assertIn("Change only: src/pricing.py", chosen["brief"])
        self.assertIn("already has a choice", api.choose({"case_id": opened["case_id"], "pick": "leave", "by": "human"}, self.env)["error"])
        self.assertIn("outcome must be", api.close_case({"case_id": opened["case_id"], "outcome": "done", "tests": "pass"}, self.env)["error"])
        closed = api.close_case({"case_id": opened["case_id"], "outcome": "applied", "tests": "pass"}, self.env)
        self.assertEqual(closed["status"], "closed")
        log = api.decision_log({}, self.env)
        self.assertEqual(log["summary"]["decisions"], 1)
        self.assertEqual(log["summary"]["outcomes_by_pick"], {"open": {"applied/pass": 1}})
        self.assertEqual((self.project / ".crossroads" / ".gitignore").read_text().splitlines()[-1], "cases/")

    def test_without_key_the_pick_falls_to_the_rule_and_a_model_stands_in(self):
        env = {"CROSSROADS_PROJECT": str(self.project)}
        opened = self.open(env)
        self.assertEqual(opened["catalog"]["picked_by"], "rule")
        waiting = api.judge_case({"case_id": opened["case_id"], "open_proposal": proposal(), "catalog_proposal": proposal()}, env)
        self.assertEqual(waiting["status"], "needs_answers")
        self.assertEqual(set(waiting["packet"]), {"state", "questions", "answer_form"})
        bad = api.judge_case({"case_id": opened["case_id"], "answers": {"pick": "catalog"}}, env)
        self.assertEqual(bad["error"], "answers rejected")
        answers = {"pick": "leave", "same": False, **{f"{k}_{i}": 1 for k in ("fix", "fit", "risk") for i in (1, 2)}}
        judged = api.judge_case({"case_id": opened["case_id"], "answers": answers}, env)
        self.assertEqual((judged["verdict"]["decider"], judged["verdict"]["pick"]), ("claude", "leave"))
        done = api.choose({"case_id": opened["case_id"], "pick": "leave", "by": "agent", "reason": "Both proposals cost more than the tier change needs."}, env)
        self.assertEqual(done["status"], "closed")
        record = json.loads((self.project / ".crossroads" / "decisions.jsonl").read_text().splitlines()[0])
        self.assertEqual((record["pick"], record["by"], record["followed_verdict"], record["calibrated"]), ("leave", "agent", True, False))

    def test_jev_failure_does_not_lose_the_case(self):
        env = {"CROSSROADS_PROJECT": str(self.project), "TYPESAFE_API_KEY": "k", "TYPESAFE_BASE_URL": "http://127.0.0.1:9"}
        (self.project / ".crossroads").mkdir()
        (self.project / ".crossroads" / "config.toml").write_text("[jev]\nretries = 0\ntimeout_s = 2\n")
        opened = self.open(env)
        self.assertEqual(opened["catalog"]["picked_by"], "rule")
        self.assertIn("Jev request failed", opened["catalog"]["decider_error"])
        waiting = api.judge_case({"case_id": opened["case_id"], "open_proposal": proposal(), "catalog_proposal": proposal()}, env)
        self.assertEqual(waiting["status"], "needs_answers")
        self.assertIn("Jev request failed", waiting["reason"])
        # The line the user sees must not claim Jev answered when the call failed.
        self.assertEqual(opened["asked"], "crossroads: tried to ask Jev which catalog entry (decision-table, functional-core-shell, or none) would make "
                                          "`quote` easier to change, but the call failed; the heaviest smell picked the entry instead.")
        self.assertEqual(waiting["asked"], "crossroads: tried to ask Jev which of two unnamed proposals for `quote` to carry out, "
                                           "or to leave it as it is, but the call failed; Claude will stand in for Jev.")

    def test_gates(self):
        self.assertEqual(self.open(smells=[{"id": "if_ladder", "quote": "not in the file at all"}])["status"], "nothing_grounded")
        self.assertIn("outside the project root", self.open(file="/etc/hosts")["error"])
        self.assertIn("could not be located", self.open(unit="nope")["error"])
        self.assertIn("must satisfy", self.open(start_line=10, end_line=999)["error"])
        self.assertIn("vocabulary", self.open(smells=[]))
        (self.project / "src" / "main.go").write_text("package main\n\nfunc run() error {\n\treturn nil\n}\n")
        go_vocabulary = [s["id"] for s in self.open(file="src/main.go", unit="run", smells=[])["vocabulary"]]
        self.assertNotIn("interleaved_error_checks", go_vocabulary)
        self.assertIn("if_ladder", go_vocabulary)
        self.assertEqual(api.smell_vocabulary({"file": "src/main.go"}, self.env)["smells"],
                         api.vocabulary(load_catalog(load_config(self.project, self.env), self.project), "go"))
        (self.project / ".crossroads").mkdir(exist_ok=True)
        (self.project / ".crossroads" / "config.toml").write_text('[catalog]\ndir = "no-such-catalog"\n')
        broken = api.smell_vocabulary({}, self.env)
        self.assertEqual(broken["status"], "error")
        (self.project / ".crossroads" / "config.toml").unlink()
        opened = self.open(smells=[{"id": "other:flag-argument", "quote": "def quote(order, customer, db):"}])
        self.assertEqual((opened["catalog"]["entry"], opened["briefs"]["catalog"]), (None, None))
        extra = api.judge_case({"case_id": opened["case_id"], "open_proposal": proposal(), "catalog_proposal": proposal()}, self.env)
        self.assertIn("picked no entry", " ".join(extra["problems"]))
        self.assertIn("not a case id", api.judge_case({"case_id": "../../etc/passwd"}, self.env)["error"])
        self.assertIn("not been judged", api.choose({"case_id": opened["case_id"], "pick": "open", "by": "human"}, self.env)["error"])

    def test_doctor(self):
        result = api.doctor(self.env)
        self.assertEqual(result["status"], "ok")
        self.assertIn("scripted", next(c["detail"] for c in result["checks"] if c["check"] == "decider"))


class StatsTests(unittest.TestCase):
    def test_summary_reads_agreement_position_and_gaps(self):
        def decision(n, verdict, pick, order, clear=True, technique="X", smells=("if_ladder",), entry="decision-table"):
            return {"type": "decision", "case": str(n), "decider": "jev", "verdict": verdict, "pick": pick, "order": order, "clear": clear,
                    "by": "human", "open_technique": technique, "smells": list(smells), "catalog_entry": entry,
                    "followed_verdict": verdict == pick}
        records = [
            decision(1, "open", "open", ["open", "catalog"], technique="Split Phase"),
            decision(2, "open", "open", ["catalog", "open"], technique="Split Phase"),
            decision(3, "catalog", "open", ["catalog", "open"], clear=False, technique="Guard Clauses"),
            decision(4, "leave", "leave", ["open"], smells=("other:flag-argument",), entry=None),
            {"type": "outcome", "case": "1", "outcome": "applied", "tests": "pass"},
            {"garbage": True},
        ]
        s = stats.summarize(records)
        self.assertEqual(s["decisions"], 4)
        self.assertEqual(s["chooser_followed_verdict"], {"n": 4, "hits": 3, "rate": 0.75})
        self.assertEqual(s["chooser_followed_clear_verdict"]["rate"], 1.0)
        self.assertEqual(s["verdict_went_to_first_shown"], {"n": 3, "hits": 2, "rate": 0.67})
        self.assertEqual(s["open_track_wins_by_technique"], {"Split Phase": 2, "Guard Clauses": 1})
        self.assertEqual((s["smells_outside_catalog"], s["no_catalog_entry"]), ({"other:flag-argument": 1}, 1))
        self.assertIn("Split Phase 2", stats.render(s))
        self.assertEqual(stats.render(stats.summarize([])), "No decisions recorded yet.")

    def test_clear_overrides_count_reasons_and_read_old_records(self):
        def decision(n, verdict, pick, clear=True, reason="", **extra):
            return {"type": "decision", "case": str(n), "decider": "jev", "verdict": verdict, "pick": pick, "order": ["open", "catalog"],
                    "clear": clear, "by": "human", "reason": reason, "followed_verdict": verdict == pick} | extra
        records = [
            decision(1, "open", "leave"),  # an old record, written before overrode_clear_verdict existed
            decision(2, "open", "catalog", reason="The catalog change is smaller.", overrode_clear_verdict=True),
            decision(3, "open", "leave", reason="  ", overrode_clear_verdict=True),
            decision(4, "open", "open", overrode_clear_verdict=False),
            decision(5, "open", "catalog", clear=False, reason="close call", overrode_clear_verdict=False),
            decision(6, "open", "catalog", reason="An agent always gives a reason.", overrode_clear_verdict=True, by="agent"),
        ]
        s = stats.summarize(records)
        self.assertEqual(s["clear_overrides_with_reason"], {"n": 3, "hits": 1, "rate": 0.33})
        self.assertIn("Clear verdicts overridden by a person: 3; with a reason: 1 of 3 (33%)", stats.render(s))

    def test_decisions_split_by_catalog_version_and_old_records_read_fine(self):
        records = [
            {"type": "decision", "case": "1", "pick": "open"},  # written before the log recorded a catalog version
            {"type": "decision", "case": "2", "pick": "catalog", "catalog_version": "2026-12-03.1"},
            {"type": "decision", "case": "3", "pick": "open", "catalog_version": "2026-12-03.1"},
            {"type": "decision", "case": "4", "pick": "leave", "catalog_version": None},
        ]
        s = stats.summarize(records)
        self.assertEqual(s["picks_by_catalog_version"], {"2026-12-03.1": {"catalog": 1, "open": 1}, "unversioned": {"open": 1, "leave": 1}})
        self.assertIn("Picked with catalog unversioned: open 1, leave 1", stats.render(s))


class FitStateTests(unittest.TestCase):
    def test_long_code_is_cut_in_the_middle(self):
        state = {"code": "HEAD" + "x" * 5000 + "TAIL", "unit": "u"}
        fitted, cut = jev.fit_state(state, 1500)
        self.assertTrue(cut)
        self.assertLessEqual(len(json.dumps(fitted)), 1600)
        self.assertTrue(fitted["code"].startswith("HEAD") and fitted["code"].endswith("TAIL"))
        self.assertEqual(jev.fit_state({"code": "short"}, 1500), ({"code": "short"}, False))


if __name__ == "__main__":
    unittest.main()
