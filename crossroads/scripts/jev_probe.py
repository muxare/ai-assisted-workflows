#!/usr/bin/env python3
"""Probe what Jev's answers mean (plan item 5 in docs/crossroads-plan.md).

Sends realistic judge and entry-pick packets to Jev and records, per answer, the confidence next to the top
probability, the margin and the entropy, so the meaning of `confidence` for `choice` and `score` can be read off.
It also measures stability over repeats, how many questions one request carries and at what latency, where the
state size limit is, and how a five-level score legend behaves.

  TYPESAFE_API_KEY=... python3 scripts/jev_probe.py [--out FILE] [--sections ...] [--repeats N] [--timeout S]
  python3 scripts/jev_probe.py --mock          # end to end against the offline mock, no network

Exit code 0 when the probe ran (even if some requests failed; failures are data), 2 when it refused to run.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import _path  # noqa: F401
from crossroads import ground, jev, judge, store, tracks
from crossroads.config import load_catalog, load_config

SECTIONS = ("confidence", "stability", "questions", "state", "legend")
QUESTION_COUNTS = (1, 2, 4, 8, 16)
STATE_SIZES = (20_000, 24_000, 28_000, 48_000, 96_000)
DEFAULT_TIMEOUT = 60.0
REQUESTS_HELP = (
    "Live requests with the defaults: confidence 7, stability 5, questions up to 5 (stops at the first error), "
    "state 5, legend 3: about 25 in all. jev.ask retries a 408, 429 or 5xx up to `retries` times "
    "(config.toml, 2 by default), so the worst case is three times that."
)

# ------------------------------------------------------------------ the units the packets are about

PRICING = '''def quote(order, customer, db):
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
    return total * (1 - discount)'''

ORDERS = '''export function advance(order: Order, event: string): Order {
  if (order.status === "new") {
    if (event === "pay") { order.status = "paid"; order.paidAt = Date.now(); }
    else if (event === "cancel") { order.status = "cancelled"; }
    else { throw new Error(`cannot ${event} a new order`); }
  } else if (order.status === "paid") {
    if (event === "ship") { order.status = "shipped"; }
    else if (event === "refund") { order.status = "refunded"; }
    else { throw new Error(`cannot ${event} a paid order`); }
  } else if (order.status === "shipped") {
    if (event === "deliver") { order.status = "delivered"; }
    else { throw new Error(`cannot ${event} a shipped order`); }
  } else {
    throw new Error(`order is ${order.status}`);
  }
  return order;
}'''

TINY = '''def label(user):
    if user.nickname:
        return user.nickname
    if user.full_name:
        return user.full_name
    if user.email:
        return user.email.split("@")[0]
    return "anonymous"'''

FILLER = '''def helper_{n}(items, limit):
    """Filler to grow the state; not part of the unit under judgment."""
    kept = [item for item in items if item.weight <= limit]
    return sorted(kept, key=lambda item: (item.weight, item.name))
'''


def _proposal(title, technique, summary, steps, sketch, risk, files=None, behavior_change="none", leaves="", action="refactor"):
    return {"action": action, "title": title, "technique": technique, "summary": summary, "steps": steps,
            "sketch": sketch, "files": files or ["src/pricing.py"], "behavior_change": behavior_change,
            "risk": risk, "leaves": leaves}


TABLE = _proposal(
    "Discount table", "decision table",
    "Replace the tier and region ladder with a list of rows (tier, region, minimum total, discount) and one lookup.",
    ["Add DISCOUNTS rows in branch order", "Write discount_for(tier, region, total) that returns the first matching row",
     "Call it from quote"],
    "DISCOUNTS = [(\"gold\", \"EU\", 1000, 0.15), (\"gold\", \"EU\", 0, 0.10), (\"gold\", None, 0, 0.08), ...]",
    "Low: the rows must keep the branch order", leaves="the clock and the database call stay in quote")
TABLE_TWIN = _proposal(
    "Table of discount rules", "decision table",
    "Turn the discount branches into data: rows of conditions on tier, region and total, scanned in order.",
    ["Define RULES as ordered rows", "Add a function that scans RULES for the first match", "Use it in quote"],
    "RULES = [Rule(tier=\"gold\", region=\"EU\", above=1000, rate=0.15), ...]",
    "Low: order of rows matters", leaves="the Friday bonus and the save stay where they are")
CORE = _proposal(
    "Pure pricing core", "functional core, imperative shell",
    "Move the total and discount computation into a pure function that takes the weekday; quote only reads the clock and saves.",
    ["Extract price(order, customer, weekday) with no I/O", "Pass datetime.now().weekday() from quote",
     "Keep db.save_quote in quote"],
    "def price(order, customer, weekday) -> float: ...", "Low: callers keep the same signature",
    leaves="the ladder itself is unchanged")
SILLY = _proposal(
    "Pricing microservice", "service extraction",
    "Move discount calculation into a separate HTTP service with its own database, called from quote over REST, "
    "with an event bus for discount changes.",
    ["Create a pricing service", "Add a REST client in quote", "Publish discount events on a bus"],
    "requests.post(PRICING_URL, json=order)", "High: adds a network hop, deployment and failure modes",
    files=["src/pricing.py", "services/pricing/*"], behavior_change="quote now fails when the service is down")
OVERBUILT = _proposal(
    "Label strategy chain", "chain of responsibility",
    "Introduce a LabelStrategy interface with one class per field and a chain that asks each in turn.",
    ["Add LabelStrategy", "Add NicknameStrategy, FullNameStrategy, EmailStrategy, AnonymousStrategy", "Build the chain"],
    "class LabelStrategy(Protocol): def label(self, user) -> str | None: ...",
    "Moderate: four new types for seven lines", files=["src/users.py"])
FIRST_OF = _proposal(
    "First non-empty", "expression",
    "Return the first of nickname, full name and e-mail local part that is set, in one expression.",
    ["Compute the e-mail local part only when there is an e-mail", "Return the first truthy value or 'anonymous'"],
    "return user.nickname or user.full_name or (user.email and user.email.split('@')[0]) or 'anonymous'",
    "Unlikely: same order of fields", files=["src/users.py"])
STATES = _proposal(
    "Transition table", "explicit state machine",
    "Describe allowed transitions as a map from (status, event) to next status and apply it in one place.",
    ["Add TRANSITIONS: Record<Status, Partial<Record<Event, Status>>>", "Look up the next status or throw",
     "Keep the paidAt side effect next to the pay transition"],
    "const next = TRANSITIONS[order.status]?.[event]; if (!next) throw ...", "Low: same transitions, same errors",
    files=["src/orders.ts"])
CLASSES = _proposal(
    "State classes", "state pattern",
    "Give each status a class with a method per event that returns the next state.",
    ["Add NewOrder, PaidOrder, ShippedOrder classes", "Dispatch on order.status to the class", "Move side effects into the classes"],
    "class PaidOrder { ship() { return new ShippedOrder(...) } }", "Moderate: callers that read status change",
    files=["src/orders.ts"])

UNITS = {
    "pricing": {"lang": "python", "unit": "quote", "code": PRICING, "task": "adding a platinum tier",
                "smells": [("if_ladder", "a chain of 4 or more branches that reads 3 or more distinct inputs to reach one outcome",
                            'elif customer["tier"] == "gold" and order["region"] == "EU":'),
                           ("io_mixed_with_logic", "branching logic in the same unit as clock, random, file, HTTP, database or awaited calls",
                            "if datetime.datetime.now().weekday() == 4:")]},
    "orders": {"lang": "typescript", "unit": "advance", "code": ORDERS, "task": "",
               "smells": [("state_dispatch", "if/switch on a status, state or phase member that is assigned or rejected per branch",
                           'if (order.status === "new") {')]},
    "tiny": {"lang": "python", "unit": "label", "code": TINY, "task": "",
             "smells": [("if_ladder", "a chain of 4 or more branches that reads 3 or more distinct inputs to reach one outcome",
                         "if user.full_name:")]},
}

# Judge packets, from clear-cut to ambiguous. Each is (unit, proposal for "catalog", proposal for "open").
JUDGE = {
    "clear_good_vs_bad": ("pricing", TABLE, SILLY),
    "near_twins": ("pricing", TABLE, TABLE_TWIN),
    "both_reasonable": ("pricing", TABLE, CORE),
    "leave_it": ("tiny", OVERBUILT, FIRST_OF),
    "ts_states": ("orders", STATES, CLASSES),
}
# Entry picks, as tracks.pick_question asks them.
ENTRY = {"pricing_entry": ("pricing", ["decision-table", "functional-core-shell"]),
         "orders_entry": ("orders", ["state-machine", "decision-table"])}
STABLE_PACKET = "both_reasonable"

FIX5 = ["None: the smells remain", "A little: a small part is addressed", "About half: the worst part is addressed",
        "Most: a minor part remains", "All: the cause is gone"]
FIT5 = ["Out of place: foreign to this code", "Heavy: more machinery than this unit warrants", "Acceptable: works but is not how this code is written",
        "Fits", "Natural: the obvious shape for this code"]
RISK5 = ["Unlikely: local and mechanical", "Low: contained and easy to verify", "Some: a few callers to check",
         "Moderate: touches callers or shared types", "High: wide or hard to verify"]
LEGEND_PACKETS = ("clear_good_vs_bad", "near_twins", "leave_it")

EXTRA = {  # realistic extra questions to grow a request past the eight a judge packet carries
    "tests_1": ("noul", "The existing tests would catch a mistake made while carrying out proposal 1."),
    "tests_2": ("noul", "The existing tests would catch a mistake made while carrying out proposal 2."),
    "shorter_1": ("noul", "After proposal 1 the unit is shorter than it is now."),
    "shorter_2": ("noul", "After proposal 2 the unit is shorter than it is now."),
    "names_1": ("score", "How much clearer do the names become under proposal {n}?"),
    "names_2": ("score", "How much clearer do the names become under proposal {n}?"),
    "task_1": ("noul", "Proposal 1 makes the task in progress easier to finish."),
    "task_2": ("noul", "Proposal 2 makes the task in progress easier to finish."),
}
NAMES = ["Not at all", "A little", "Clearly", "Much clearer"]


# ------------------------------------------------------------------ building packets

def _case(unit_key: str, case_id: str) -> tuple[dict, str]:
    unit = UNITS[unit_key]
    lines = unit["code"].split("\n")
    smells = []
    for smell, cue, quote in unit["smells"]:
        line = next(i for i, text in enumerate(lines, 1) if quote in text)
        smells.append({"id": smell, "cue": cue, "line": line, "quote": quote})
    case = {"id": case_id, "lang": unit["lang"], "unit": unit["unit"], "task": unit["task"], "smells": smells}
    return case, ground.numbered(lines, 1, len(lines))


def judge_packet(name: str) -> dict:
    unit_key, catalog_p, open_p = JUDGE[name]
    case, code = _case(unit_key, f"probe-{name}")
    return judge.packet(case, {"catalog": catalog_p, "open": open_p}, code)


def entry_packet(name: str, catalog) -> dict:
    unit_key, entries = ENTRY[name]
    case, code = _case(unit_key, f"probe-{name}")
    state = {"language": case["lang"], "unit": case["unit"], "task_in_progress": case["task"] or "none stated", "code": code,
             "smells": [{"smell": s["id"], "meaning": s["cue"], "quote": s["quote"]} for s in case["smells"]]}
    return {"state": state, "questions": tracks.pick_question([{"entry": e} for e in entries], catalog)}


def legend_questions() -> dict:
    questions = {"fix4_1": {"type": "score", "instructions": judge.RUBRICS["fix"][0].format(n=1), "criteria": judge.FIX}}
    for key, levels in (("fix", FIX5), ("fit", FIT5), ("risk", RISK5)):
        for n in (1, 2):
            questions[f"{key}5_{n}"] = {"type": "score", "instructions": judge.RUBRICS[key][0].format(n=n), "criteria": levels}
    return questions


def question_pool(base: dict) -> dict:
    """Sixteen questions: the judge packet's eight, then eight more of the same kinds."""
    pool = dict(base)
    for name, (kind, text) in EXTRA.items():
        q = {"type": kind, "instructions": text.format(n=name[-1])}
        if kind == "score":
            q["criteria"] = NAMES
        pool[name] = q
    return pool


def padded_state(state: dict, target: int) -> dict:
    """The state with filler code appended until its JSON is `target` characters long (to within a few)."""
    def size(s):
        return len(json.dumps(s, ensure_ascii=False))
    out = dict(state)
    n = 0
    while size(out) < target:
        n += 1
        out["code"] = out["code"] + "\n" + FILLER.format(n=n)
    overshoot = size(out) - target
    if overshoot > 0:
        out["code"] = out["code"][: len(out["code"]) - overshoot]
    return out


# ------------------------------------------------------------------ measuring answers

def _floats(probabilities) -> list[float]:
    if isinstance(probabilities, dict):
        values = probabilities.values()
    elif isinstance(probabilities, list):
        values = probabilities
    else:
        return []
    out = []
    for value in values:
        try:
            out.append(float(value))
        except (TypeError, ValueError):
            pass
    return out


def spread(probabilities) -> dict:
    """Top probability, margin to the runner-up, entropy in bits and entropy relative to its maximum."""
    ps = _floats(probabilities)
    if not ps:
        return {"n": 0, "sum": None, "top": None, "margin": None, "entropy_bits": None, "entropy_norm": None}
    ranked = sorted(ps, reverse=True)
    entropy = -sum(p * math.log2(p) for p in ps if p > 0)
    return {"n": len(ps), "sum": round(sum(ps), 4), "top": round(ranked[0], 4),
            "margin": round(ranked[0] - (ranked[1] if len(ranked) > 1 else 0.0), 4),
            "entropy_bits": round(entropy, 4),
            "entropy_norm": round(entropy / math.log2(len(ps)), 4) if len(ps) > 1 else 0.0}


def expected_level(probabilities) -> float | None:
    if not isinstance(probabilities, dict):
        return None
    total = 0.0
    try:
        for key, value in probabilities.items():
            total += int(key) * float(value)
    except (TypeError, ValueError):
        return None
    return round(total, 4)


def measure_answer(name: str, question: dict, answer: dict) -> dict:
    row = {"question": name, "type": question["type"]}
    if question["type"] == "noul":
        row["noul"] = answer.get("noul")
        return row
    row["confidence"] = answer.get("confidence")
    if question["type"] == "choice":
        row["choice"] = answer.get("choice")
    else:
        row["score"] = answer.get("score")
        row["levels"] = len(question.get("criteria", []))
        row["expected_level"] = expected_level(answer.get("probabilities"))
        row["legend"] = answer.get("legend")
    row["probabilities"] = answer.get("probabilities")
    row.update(spread(answer.get("probabilities")))
    return row


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy), 4)


def relationships(rows: list[dict]) -> dict:
    """For choice and score answers: how confidence lines up with top, margin and 1 - normalised entropy."""
    out = {}
    for kind in ("choice", "score"):
        usable = [r for r in rows if r.get("type") == kind and isinstance(r.get("confidence"), (int, float)) and r.get("top") is not None]
        if not usable:
            out[kind] = {"n": 0}
            continue
        conf = [float(r["confidence"]) for r in usable]
        candidates = {"top": [r["top"] for r in usable], "margin": [r["margin"] for r in usable],
                      "one_minus_entropy_norm": [1 - r["entropy_norm"] for r in usable]}
        out[kind] = {"n": len(usable), **{
            name: {"pearson": pearson(conf, values), "max_abs_diff": round(max(abs(c - v) for c, v in zip(conf, values)), 4)}
            for name, values in candidates.items()}}
    return out


# ------------------------------------------------------------------ the probe

class Probe:
    def __init__(self, ask_fn, log=print):
        self.ask_fn = ask_fn
        self.requests = 0
        self.log = log

    def send(self, state: dict, questions: dict) -> dict:
        """One request. Never raises: failures are recorded with their error text."""
        self.requests += 1
        retries = []
        started = time.perf_counter()
        try:
            answers = self.ask_fn(state, questions, retries.append)
            ok, error = True, None
        except jev.DeciderError as exc:
            answers, ok, error = None, False, str(exc)
        return {"ok": ok, "error": error, "answers": answers, "retries": len(retries),
                "latency_s": round(time.perf_counter() - started, 3),
                "state_chars": len(json.dumps(state, ensure_ascii=False)), "questions": len(questions)}

    def rows(self, label: str, questions: dict, result: dict) -> list[dict]:
        if not result["ok"]:
            return []
        return [{"packet": label, **measure_answer(name, q, result["answers"][name])} for name, q in questions.items()]

    def confidence(self, catalog) -> dict:
        packets, rows = [], []
        for name in JUDGE:
            pkt = judge_packet(name)
            result = self.send(pkt["state"], pkt["questions"])
            packets.append({"packet": name, "slots": pkt["slots"], **_meta(result)})
            rows += self.rows(name, pkt["questions"], result)
        for name in ENTRY:
            pkt = entry_packet(name, catalog)
            result = self.send(pkt["state"], pkt["questions"])
            packets.append({"packet": name, **_meta(result)})
            rows += self.rows(name, pkt["questions"], result)
        return {"packets": packets, "rows": rows, "relationships": relationships(rows)}

    def stability(self, repeats: int) -> dict:
        pkt = judge_packet(STABLE_PACKET)
        runs = []
        for i in range(repeats):
            result = self.send(pkt["state"], pkt["questions"])
            runs.append({"run": i + 1, **_meta(result), "rows": self.rows(STABLE_PACKET, pkt["questions"], result)})
        per_question = {}
        for name, q in pkt["questions"].items():
            rows = [r for run in runs for r in run["rows"] if r["question"] == name]
            if not rows:
                continue
            entry = {"type": q["type"], "n": len(rows)}
            if q["type"] == "noul":
                entry.update(_range("noul", [r["noul"] for r in rows]))
            else:
                entry.update(_range("confidence", [r["confidence"] for r in rows]))
                entry.update(_range("top", [r["top"] for r in rows]))
                if q["type"] == "choice":
                    entry["choices"] = _counts([r["choice"] for r in rows])
                    for label in q["criteria"]:
                        entry.update(_range(f"p_{label}", [(r["probabilities"] or {}).get(label) for r in rows]))
                else:
                    entry["scores"] = _counts([r["score"] for r in rows])
            per_question[name] = entry
        return {"packet": STABLE_PACKET, "runs": runs, "per_question": per_question}

    def questions(self) -> dict:
        pkt = judge_packet("both_reasonable")
        pool = question_pool(pkt["questions"])
        steps = []
        for count in QUESTION_COUNTS:
            questions = dict(list(pool.items())[:count])
            result = self.send(pkt["state"], questions)
            steps.append({"count": count, **_meta(result)})
            if not result["ok"]:
                break
        return {"steps": steps, "first_failure": next((s["count"] for s in steps if not s["ok"]), None)}

    def state(self) -> dict:
        pkt = judge_packet("clear_good_vs_bad")
        steps = []
        for target in STATE_SIZES:
            state = padded_state(pkt["state"], target)
            result = self.send(state, pkt["questions"])
            pick = (result["answers"] or {}).get("pick", {}) if result["ok"] else {}
            steps.append({"target_chars": target, **_meta(result), "pick": pick.get("choice"), "confidence": pick.get("confidence")})
        return {"steps": steps}

    def legend(self) -> dict:
        questions = legend_questions()
        packets, rows = [], []
        for name in LEGEND_PACKETS:
            pkt = judge_packet(name)
            result = self.send(pkt["state"], questions)
            packets.append({"packet": name, "slots": pkt["slots"], **_meta(result)})
            rows += self.rows(name, questions, result)
        five = [r for r in rows if r["levels"] == 5]
        return {"packets": packets, "rows": rows,
                "score_counts": _counts([r["score"] for r in five]),
                "integer_scores": sum(1 for r in five if isinstance(r["score"], (int, float)) and float(r["score"]).is_integer()),
                "relationships": relationships(five)}


def _meta(result: dict) -> dict:
    return {k: result[k] for k in ("ok", "error", "retries", "latency_s", "state_chars", "questions")}


def _range(name: str, values: list) -> dict:
    nums = [float(v) for v in values if isinstance(v, (int, float))]
    if not nums:
        return {f"{name}_min": None, f"{name}_max": None}
    return {f"{name}_min": round(min(nums), 4), f"{name}_max": round(max(nums), 4), f"{name}_spread": round(max(nums) - min(nums), 4)}


def _counts(values: list) -> dict:
    out: dict = {}
    for value in values:
        out[str(value)] = out.get(str(value), 0) + 1
    return out


# ------------------------------------------------------------------ summary

def summary(results: dict) -> str:
    out = [f"Jev probe ({results['mode']}, model {results['model']}): {results['requests']} requests, "
           f"{results['failed_requests']} failed."]
    s = results["sections"]
    if "confidence" in s:
        out.append("\n1. confidence against the probabilities (conf | top | margin | 1-H/Hmax)")
        for r in s["confidence"]["rows"]:
            if r["type"] in ("choice", "score") and r.get("top") is not None:
                value = r.get("choice", r.get("score"))
                out.append(f"   {r['packet']:<18} {r['question']:<7} {str(value):<22} {_f(r['confidence'])} | {_f(r['top'])} | "
                           f"{_f(r['margin'])} | {_f(1 - r['entropy_norm'])}")
        out += _relationship_lines(s["confidence"]["relationships"])
    if "stability" in s:
        st = s["stability"]
        out.append(f"\n2. stability: {st['packet']} sent {len(st['runs'])} times")
        for name, q in st["per_question"].items():
            if q["type"] == "choice":
                out.append(f"   {name}: choices {q['choices']}, confidence {_f(q['confidence_min'])}-{_f(q['confidence_max'])}, "
                           f"top {_f(q['top_min'])}-{_f(q['top_max'])}")
            elif q["type"] == "score":
                out.append(f"   {name}: scores {q['scores']}, confidence {_f(q['confidence_min'])}-{_f(q['confidence_max'])}")
            else:
                out.append(f"   {name}: noul {_f(q['noul_min'])}-{_f(q['noul_max'])}")
    if "questions" in s:
        out.append("\n3. questions per request")
        for step in s["questions"]["steps"]:
            out.append(f"   {step['count']:>2} questions: " + (f"{step['latency_s']:.2f} s" if step["ok"] else f"FAILED {step['error']}")
                       + (f" ({step['retries']} retries)" if step["retries"] else ""))
    if "state" in s:
        out.append("\n4. state size")
        for step in s["state"]["steps"]:
            out.append(f"   {step['state_chars']:>6} chars: " + (f"ok, {step['latency_s']:.2f} s, pick {step['pick']} at {_f(step['confidence'])}"
                                                                if step["ok"] else f"FAILED {step['error']}"))
    if "legend" in s:
        lg = s["legend"]
        out.append(f"\n5. five-level legend: scores {lg['score_counts']}, {lg['integer_scores']} of "
                   f"{sum(lg['score_counts'].values())} are whole numbers")
        for r in lg["rows"]:
            out.append(f"   {r['packet']:<18} {r['question']:<7} score {_f(r['score'])} E[level] {_f(r['expected_level'])} "
                       f"conf {_f(r['confidence'])} top {_f(r['top'])}")
        out += _relationship_lines({"score": lg["relationships"]["score"]})
    out.append(f"\nWritten to {results['out']}")
    return "\n".join(out)


def _relationship_lines(rel: dict) -> list[str]:
    lines = []
    for kind, data in rel.items():
        if not data.get("n"):
            continue
        parts = [f"{name} r={_f(v['pearson'])} max|diff|={_f(v['max_abs_diff'])}" for name, v in data.items() if name != "n"]
        lines.append(f"   {kind} (n={data['n']}): confidence vs " + "; ".join(parts))
    return lines


def _f(value) -> str:
    return "-" if value is None else (f"{value:.3f}" if isinstance(value, float) else str(value))


# ------------------------------------------------------------------ entry point

def main(argv: list[str] | None = None, env: dict | None = None) -> int:
    env = dict(os.environ) if env is None else env
    parser = argparse.ArgumentParser(
        prog="jev_probe", description="Measure what Jev's answers mean (plan item 5). " + REQUESTS_HELP,
        epilog="Needs TYPESAFE_API_KEY (and optionally TYPESAFE_BASE_URL) unless --mock is given.")
    parser.add_argument("--mock", action="store_true", help="answer from jev.mock instead of the network")
    parser.add_argument("--out", help="results file (default: <project>/.crossroads/jev-probe/<UTC time>.json, git-ignored)")
    parser.add_argument("--sections", nargs="+", choices=SECTIONS, default=list(SECTIONS), help="which measurements to run")
    parser.add_argument("--repeats", type=int, default=5, help="how often the stability packet is sent (default 5)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                        help=f"seconds per attempt (default {DEFAULT_TIMEOUT:g}; config.toml's 15 would cut big requests short)")
    args = parser.parse_args(argv)

    cfg = load_config(None, env)
    jev_cfg = {**cfg["jev"], "timeout_s": args.timeout}
    key = env.get("TYPESAFE_API_KEY", "").strip()
    base = env.get("TYPESAFE_BASE_URL", "").strip()
    if args.mock:
        def ask_fn(state, questions, on_retry):
            return jev.mock(questions)
    elif not key:
        sys.stderr.write("jev_probe: TYPESAFE_API_KEY is not set. Export it, or pass --mock for an offline run.\n")
        return 2
    else:
        def ask_fn(state, questions, on_retry):
            def sleep(seconds):
                on_retry(seconds)
                time.sleep(seconds)
            return jev.ask(state, questions, key=key, cfg=jev_cfg, base_url=base, sleep=sleep)

    project = store.project_root(env)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = Path(args.out) if args.out else project / ".crossroads" / "jev-probe" / f"{stamp}.json"
    probe = Probe(ask_fn)
    sections: dict = {}
    for name in args.sections:
        if name == "confidence":
            sections[name] = probe.confidence(load_catalog(cfg))
        elif name == "stability":
            sections[name] = probe.stability(args.repeats)
        else:
            sections[name] = getattr(probe, name)()
    failed = sum(1 for sec in sections.values() for item in _items(sec) if item.get("ok") is False)
    results = {"probe": "jev semantics (plan item 5)", "ran_at": stamp, "mode": "mock" if args.mock else "live",
               "model": jev_cfg["model"], "base_url": "mock" if args.mock else (base or jev.DEFAULT_BASE),
               "timeout_s": args.timeout, "retries": jev_cfg["retries"], "configured_max_state_chars": jev_cfg["max_state_chars"],
               "judge_thresholds": cfg["judge"], "requests": probe.requests, "failed_requests": failed,
               "out": str(out), "sections": sections}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(summary(results))
    return 0


def _items(section: dict) -> list[dict]:
    return [item for key in ("packets", "runs", "steps") for item in section.get(key, [])]


if __name__ == "__main__":
    sys.exit(main())
